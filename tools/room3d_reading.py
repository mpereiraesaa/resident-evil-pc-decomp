#!/usr/bin/env python3
"""Build a Room3D mesh from a human-written room reading.

A reading (room3d/readings/ROOMxxxx.toml) records what a person read from the
evidence for one room: walkable zones with floor and ceiling heights, wall
finishes, doors, windows, galleries, stairs, arcades, furniture, lights and
per-camera hides. The shell geometry is derived from those zones; everything
else is a named kind from the library below, rendered through
tools/room3d_handmade.py with procedural textures and baked vertex lighting.

    room3d_reading.py survey ROOM1180.RDT --originals DIR   # evidence dump
    room3d_reading.py build room3d/readings/ROOM1180.toml --rdt ... --out DIR

Coordinates are RE1 room units with negative Y up.
"""
import argparse
import math
import os
import re
import struct
import sys
import tomllib
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_handmade import (  # noqa: E402
    Mesh,
    balustrade,
    sloped_bar,
    stair_rail,
    compare_sheet,
    cross,
    door,
    edge_agreement,
    preview,
    tint,
    to_image,
    value_noise,
    write_mtl,
    material_opacity,
    validate_surface,
)
from survey_room3d import survey  # noqa: E402
import room3d_furniture as furniture  # noqa: E402
import room3d_foliage as foliage  # noqa: E402
import room3d_details as details  # noqa: E402
import room3d_images as images  # noqa: E402
from room3d_relief import Relief, height_map, settings as relief_settings  # noqa: E402
from texture_library import load as load_picture, texture_library  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SIDES = {"west": (1, 0, 0), "east": (-1, 0, 0), "south": (0, 0, 1), "north": (0, 0, -1)}


# ---------------------------------------------------------------- materials --
# Procedural texture generators keyed by material family. A reading picks a
# family per surface and may tint it; the texture is generated per room.
def _grain(rng, size):
    yy, _ = np.mgrid[0:size, 0:size] / size
    warp = value_noise((size, size), rng, octaves=3, base_freq=3)
    grain = 0.5 + 0.5 * np.sin((yy * 36 + warp * 5) * math.pi)
    streak = value_noise((size, size), rng, octaves=2, base_freq=48, persistence=0.4)
    return grain, streak


def tex_plaster(rng, size, color, stains=0.0, peel=0.0, ivy=0.0, under=(0.42, 0.28, 0.16)):
    yy, xx = np.mgrid[0:size, 0:size] / size
    mottle = value_noise((size, size), rng, octaves=4, base_freq=3)
    fine = value_noise((size, size), rng, octaves=2, base_freq=64, persistence=0.5)
    level = 0.82 + 0.20 * mottle + 0.07 * fine
    if stains:
        level -= stains * np.clip(value_noise((size, size), rng, octaves=3, base_freq=2) - 0.55, 0, 1) * 2.0
    image = np.array(color)[None, None, :] * level[..., None]
    if peel:
        # Flaked-off patches showing the ochre render beneath, with dark rims.
        field = value_noise((size, size), rng, octaves=5, base_freq=4)
        cut = 1.0 - 0.5 * peel
        bare = field > cut
        rim = (field > cut - 0.025) & ~bare
        image = np.where(bare[..., None], np.array(under)[None, None, :] * (0.8 + 0.3 * fine)[..., None], image)
        image = tint(rim.astype(float) * 0.8, image, (0.10, 0.08, 0.06))
    if ivy:
        trail = value_noise((size, size), rng, octaves=5, base_freq=6)
        hang = np.clip(1.2 - yy * 1.6, 0, 1)  # ivy creeps down from the top of the tile
        leaves = (trail * hang) > (0.62 - 0.25 * ivy)
        image = tint(leaves.astype(float) * 0.9, image, (0.20, 0.28, 0.10))
    return image


def tex_wood(rng, size, color):
    grain, streak = _grain(rng, size)
    level = 0.70 + 0.30 * grain + 0.20 * streak
    return np.array(color)[None, None, :] * level[..., None]


def tex_planks(rng, size, color, count=6, gap=(0.07, 0.05, 0.03)):
    yy, _ = np.mgrid[0:size, 0:size] / size
    grain, streak = _grain(rng, size)
    boards = np.floor(yy * count)
    shade = (np.sin(boards * 12.9898 + 7.1) * 43758.5453) % 1
    level = 0.75 + 0.30 * shade + 0.15 * grain + 0.12 * streak
    image = np.array(color)[None, None, :] * level[..., None]
    return tint(((yy * count) % 1 < 0.02).astype(float), image, gap)


def tex_panel(rng, size, color):
    yy, xx = np.mgrid[0:size, 0:size] / size
    wood = tex_wood(rng, size, color)
    frame, bevel = 0.08, 0.03
    inner = (xx > frame) & (xx < 1 - frame) & (yy > frame) & (yy < 1 - frame)
    field = (xx > frame + bevel) & (xx < 1 - frame - bevel) & (yy > frame + bevel) & (yy < 1 - frame - bevel)
    light = inner & ~field & ((yy < frame + bevel) | (xx < frame + bevel))
    panel = tint(((inner & ~field) & ~light).astype(float) * 0.5, wood, (0.05, 0.03, 0.02))
    panel = tint(light.astype(float) * 0.45, panel, tuple(min(1, c * 1.8) for c in color))
    return tint(field.astype(float) * 0.25, panel, tuple(c * 0.5 for c in color))


def tex_marble(rng, size, color):
    yy, xx = np.mgrid[0:size, 0:size] / size
    veins = value_noise((size, size), rng, octaves=5, base_freq=3)
    lines = np.abs(np.sin((xx * 3 + yy * 2 + veins * 4) * math.pi * 1.5))
    level = 0.92 + 0.10 * veins - 0.22 * np.clip(1 - lines * 6, 0, 1)
    image = np.array(color)[None, None, :] * level[..., None]
    grout = ((xx * 2) % 1 < 0.012) | ((yy * 2) % 1 < 0.012)
    return tint(grout.astype(float) * 0.8, image, (0.35, 0.33, 0.30))


def tex_stone(rng, size, color):
    yy, xx = np.mgrid[0:size, 0:size] / size
    mottle = value_noise((size, size), rng, octaves=4, base_freq=4)
    image = np.array(color)[None, None, :] * (0.88 + 0.16 * mottle)[..., None]
    joints = ((yy * 3) % 1 < 0.01) | (((xx + 0.5 * np.floor(yy * 3)) * 2) % 1 < 0.008)
    return tint(joints.astype(float) * 0.6, image, (0.30, 0.27, 0.22))


def tex_parquet(rng, size, color):
    yy, xx = np.mgrid[0:size, 0:size] / size
    columns, plank_w = 6, 1 / 12
    col = np.floor(xx * columns).astype(int)
    band = np.where(col % 2 == 0, np.floor((xx + yy) / plank_w), np.floor((xx - yy + 2) / plank_w))
    shade = (np.sin((band * 31 + col * 17) * 12.9898) * 43758.5453) % 1
    grain = value_noise((size, size), rng, octaves=3, base_freq=32, persistence=0.6)
    edge = np.where(col % 2 == 0, ((xx + yy) % plank_w) < 0.004, ((xx - yy + 2) % plank_w) < 0.004) | ((xx * columns) % 1 < 0.012)
    image = np.array(color)[None, None, :] * (0.72 + 0.36 * shade + 0.16 * grain)[..., None]
    return tint(edge.astype(float) * 0.8, image, (0.10, 0.07, 0.04))


def tex_carpet(rng, size, color, motif=(0.78, 0.62, 0.30)):
    yy, xx = np.mgrid[0:size, 0:size] / size
    weave = value_noise((size, size), rng, octaves=3, base_freq=48, persistence=0.5)
    carpet = np.array(color)[None, None, :] * (0.85 + 0.25 * weave)[..., None]
    r = np.hypot(xx - 0.5, yy - 0.5)
    ang = np.arctan2(yy - 0.5, xx - 0.5)
    petal = 0.5 + 0.5 * np.cos(ang * 8)
    medallion = (r < 0.16 + 0.07 * petal) & (r > 0.06 + 0.04 * petal)
    corners = np.zeros_like(r, dtype=bool)
    for cxr, cyr in ((0.08, 0.08), (0.92, 0.08), (0.08, 0.92), (0.92, 0.92)):
        corners |= np.hypot(xx - cxr, yy - cyr) < 0.06
    carpet = tint(medallion.astype(float) * 0.9, carpet, motif)
    carpet = tint((r < 0.05).astype(float), carpet, (0.85, 0.78, 0.60))
    carpet = tint((np.abs(r - 0.30) < 0.012).astype(float) * 0.8, carpet, (0.85, 0.78, 0.60))
    return tint(corners.astype(float) * 0.8, carpet, motif)


def tex_runner(rng, size, color, motif=(0.78, 0.62, 0.30)):
    yy, xx = np.mgrid[0:size, 0:size] / size
    weave = value_noise((size, size), rng, octaves=3, base_freq=48, persistence=0.5)
    runner = np.array(color)[None, None, :] * (0.85 + 0.25 * weave)[..., None]
    edge = (np.abs(xx - 0.08) < 0.015) | (np.abs(xx - 0.92) < 0.015)
    scroll = (np.abs(xx - 0.5) < 0.06) & (np.abs(np.sin(yy * math.pi * 6)) > 0.8)
    return tint((edge | scroll).astype(float) * 0.85, runner, motif)


def tex_border(rng, size, color, motif=(0.78, 0.62, 0.30)):
    by, bx = np.mgrid[0:size // 2, 0:size] / np.array([size // 2, size])[:, None, None]
    weave = value_noise((size // 2, size), rng, octaves=3, base_freq=48, persistence=0.5)
    border = np.array(color)[None, None, :] * (0.85 + 0.25 * weave)[..., None]
    return tint(((np.abs(by - 0.25) < 0.03) | (np.abs(by - 0.75) < 0.03)).astype(float), border, motif)


def tex_coffer(rng, size, color):
    yy, xx = np.mgrid[0:size, 0:size] / size
    mottle = value_noise((size, size), rng, octaves=3, base_freq=3)
    coffer = np.array(color)[None, None, :] * (0.85 + 0.2 * mottle)[..., None]
    grid = ((xx * 2) % 1 < 0.08) | ((yy * 2) % 1 < 0.08) | ((xx * 2) % 1 > 0.92) | ((yy * 2) % 1 > 0.92)
    coffer = tint(grid.astype(float), coffer, tuple(c * 0.55 for c in color))
    inset = (((xx * 2) % 1 > 0.2) & ((xx * 2) % 1 < 0.8) & ((yy * 2) % 1 > 0.2) & ((yy * 2) % 1 < 0.8))
    return tint(inset.astype(float) * 0.5, coffer, tuple(min(1, c * 1.6) for c in color))


def tex_door(rng, size, color, rows=2, knob=True):
    ground = tuple(int(c * 255) for c in color)
    line = tuple(int(c * 0.55 * 255) for c in color)
    dark = tuple(int(c * 0.38 * 255) for c in color)
    image = Image.new("RGB", (256, 512), ground)
    draw = ImageDraw.Draw(image)
    cell = 460 // rows
    for row in range(rows):
        for col in range(2):
            x0, y0 = 22 + col * 112, 24 + row * cell
            draw.rectangle((x0, y0, x0 + 90, y0 + cell - 24), outline=line, width=4)
            draw.rectangle((x0 + 8, y0 + 8, x0 + 82, y0 + cell - 32), outline=dark, width=2)
    draw.rectangle((0, 0, 255, 511), outline=dark, width=3)
    if knob:
        draw.ellipse((214, 262, 232, 280), fill=(170, 140, 70))
    return np.asarray(image).astype(float) / 255


def tex_double_door(rng, size, color):
    ground = tuple(int(c * 255) for c in color)
    image = Image.new("RGB", (512, 512), ground)
    draw = ImageDraw.Draw(image)
    dark = tuple(int(c * 0.45 * 255) for c in color)
    light = tuple(min(255, int(c * 1.4 * 255)) for c in color)
    for leaf in range(2):
        lx = leaf * 256
        for row in range(3):
            y0 = 20 + row * 160
            draw.rectangle((lx + 24, y0, lx + 232, y0 + 140), outline=dark, width=5)
            draw.rectangle((lx + 36, y0 + 12, lx + 220, y0 + 128), outline=light, width=2)
        draw.line((lx, 0, lx, 511), fill=(20, 12, 6), width=4)
    draw.ellipse((236, 250, 252, 266), fill=(170, 140, 70))
    draw.ellipse((260, 250, 276, 266), fill=(170, 140, 70))
    return np.asarray(image).astype(float) / 255


def tex_painting(rng, size, color):
    w, h = 512, 384
    py, px = np.mgrid[0:h, 0:w] / np.array([h, w])[:, None, None]
    sky = np.stack([0.22 + 0.25 * (1 - py), 0.26 + 0.22 * (1 - py), 0.36 + 0.18 * (1 - py)], axis=-1)
    clouds = value_noise((h, w), rng, octaves=4, base_freq=3)
    sky = tint(np.clip(clouds - 0.45, 0, 1) * 1.6 * (py < 0.55), sky, (0.55, 0.52, 0.50))
    ridge = 0.48 + 0.12 * value_noise((1, w), rng, octaves=3, base_freq=2)[0]
    hills = py > ridge[None, :]
    land = np.array([0.12, 0.14, 0.10]) + 0.08 * value_noise((h, w), rng, octaves=4, base_freq=6)[..., None]
    scene = np.where(hills[..., None], land, sky)
    frame_w = 0.08
    frame_mask = (px < frame_w) | (px > 1 - frame_w) | (py < frame_w * w / h) | (py > 1 - frame_w * w / h)
    gilt = np.array(color)[None, None, :] * (0.85 + 0.3 * value_noise((h, w), rng, octaves=2, base_freq=48))[..., None]
    scene = np.where(frame_mask[..., None], gilt, scene)
    return scene


def tex_fanlight(rng, size, color):
    """Semicircular stained glass with the chord at the bottom; plaster outside."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    ang = np.arctan2(1.0 - yy, xx - 0.5)
    r = np.hypot(xx - 0.5, 1.0 - yy)
    hue = (np.floor((ang + math.pi) / (math.pi / 8)) + np.floor(r * 4)) % 4
    # The deep cobalt, crimson, amber and green of the mansion's stained glass
    # (the main hall's landing window), not pastel primaries.
    palette = np.array([(0.16, 0.30, 0.66), (0.80, 0.56, 0.16), (0.62, 0.14, 0.14), (0.18, 0.44, 0.30)])
    glass = palette[hue.astype(int)] * (0.65 + 0.35 * value_noise((size, size), rng, octaves=2, base_freq=16))[..., None]
    tracery = (np.abs(np.sin(ang * 8)) < 0.10) | (np.abs((r * 4) % 1) < 0.07) | (r > 0.95)
    plaster = tex_plaster(rng, size, color)
    rose = np.where((r <= 1)[..., None], glass, plaster)
    return tint((tracery & (r <= 1)).astype(float), rose, (0.10, 0.08, 0.06))


def tex_glass(rng, size, color):
    gy, gx = np.mgrid[0:512, 0:256] / np.array([512, 256])[:, None, None]
    lattice = ((gx * 6) % 1 < 0.06) | ((gy * 12) % 1 < 0.04)
    hue = (np.floor(gx * 6) + np.floor(gy * 12)) % 3
    pal = np.array([(0.80, 0.85, 1.0), (0.95, 0.90, 0.70), (0.70, 0.85, 0.80)])
    return tint(lattice.astype(float), pal[hue.astype(int)] * 0.85, (0.12, 0.10, 0.08))


def tex_window_fan(rng, size, color):
    """Round-arched window with radial mullions in a plaster surround (10B style)."""
    w, h = 512, 256
    py, px = np.mgrid[0:h, 0:w] / np.array([h, w])[:, None, None]
    r = np.hypot((px - 0.5) * 2, (py - 1.0))
    glow = np.stack([0.70 + 0.25 * (1 - r), 0.80 + 0.18 * (1 - r), 0.98 - 0.02 * r], axis=-1)
    plaster = tex_plaster(rng, size, color)[:h, :w]
    window = np.where((r < 0.9)[..., None], glow, plaster)
    angle = np.arctan2(1.0 - py, (px - 0.5) * 2)
    mullion = np.zeros_like(r, dtype=bool)
    for k in range(1, 6):
        mullion |= np.abs(angle - k * math.pi / 6) < 0.025
    mullion |= np.abs(r - 0.55) < 0.015
    mullion |= (r > 0.86) & (r < 0.9)
    window = tint((mullion & (r < 0.9)).astype(float), window, (0.12, 0.08, 0.05))
    return tint(((r >= 0.9) & (r < 0.98)).astype(float), window, (0.22, 0.14, 0.08))


def tex_chest(rng, size, color):
    yy, xx = np.mgrid[0:size, 0:size] / size
    chest = tex_planks(rng, size, color, count=4, gap=(0.04, 0.03, 0.02))
    straps = ((xx > 0.10) & (xx < 0.16)) | ((xx > 0.84) & (xx < 0.90)) | (yy < 0.06) | (yy > 0.94)
    return tint(straps.astype(float), chest, (0.10, 0.10, 0.11))


def tex_crate(rng, size, color):
    yy, xx = np.mgrid[0:size, 0:size] / size
    crate = tex_planks(rng, size, color, count=6, gap=(0.10, 0.07, 0.04))
    frame = (xx < 0.08) | (xx > 0.92) | (yy < 0.08) | (yy > 0.92)
    return tint(frame.astype(float) * 0.8, crate, tuple(min(1, c * 1.5) for c in color))


def tex_wallpaper(rng, size, color, motif=(0.30, 0.28, 0.20), repeats=8):
    """Damask-style wallpaper: a lattice of lobed motifs on a toned ground."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    grain = value_noise((size, size), rng, octaves=3, base_freq=24, persistence=0.5)
    paper = np.array(color)[None, None, :] * (0.88 + 0.18 * grain)[..., None]
    u, v = (xx * repeats) % 1, (yy * repeats) % 1
    lobes = (np.abs(np.sin(u * math.pi * 2) * np.sin(v * math.pi * 2)) > 0.72)
    u2, v2 = ((xx * repeats) + 0.5) % 1, ((yy * repeats) + 0.5) % 1
    diamonds = (np.abs(u2 - 0.5) + np.abs(v2 - 0.5)) < 0.08
    pattern = lobes | diamonds
    return tint(pattern.astype(float) * 0.55, paper, motif)


def tex_concrete(rng, size, color, stains=0.5, panels=2):
    """Poured concrete with stains and panel joints."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    mottle = value_noise((size, size), rng, octaves=5, base_freq=4)
    fine = value_noise((size, size), rng, octaves=3, base_freq=48, persistence=0.5)
    level = 0.78 + 0.22 * mottle + 0.08 * fine
    level -= stains * np.clip(value_noise((size, size), rng, octaves=3, base_freq=3) - 0.5, 0, 1) * 1.6
    image = np.array(color)[None, None, :] * level[..., None]
    joints = ((xx * panels) % 1 < 0.008) | ((yy * panels) % 1 < 0.008)
    return tint(joints.astype(float) * 0.5, image, tuple(c * 0.5 for c in color))


def tex_grating(rng, size, color):
    """Steel mesh grating."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    bars = ((xx * 16) % 1 < 0.25) | ((yy * 16) % 1 < 0.25)
    dark = np.array((0.06, 0.06, 0.06))[None, None, :] * np.ones((size, size, 1))
    return np.where(bars[..., None], np.array(color)[None, None, :] * np.ones((size, size, 1)), dark)


def tex_rock(rng, size, color, slabs=34, moss=0.6):
    """Irregular rock slabs (Voronoi cells) with dark joints and moss tint."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    points = rng.random((slabs, 2))
    best = np.full((size, size), 9.0)
    second = np.full((size, size), 9.0)
    owner = np.zeros((size, size), dtype=int)
    for i, (px, py) in enumerate(points):
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                d = np.hypot(xx - px - ox, yy - py - oy)
                closer = d < best
                second = np.where(closer, best, np.minimum(second, d))
                owner = np.where(closer, i, owner)
                best = np.where(closer, d, best)
    shade = 0.70 + 0.45 * ((np.sin(owner * 12.9898) * 43758.5453) % 1)
    grain = value_noise((size, size), rng, octaves=4, base_freq=16, persistence=0.5)
    level = shade * (0.85 + 0.3 * grain)
    image = np.array(color)[None, None, :] * level[..., None]
    joint = np.clip(1 - (second - best) * 40, 0, 1)
    image = tint(joint * 0.92, image, tuple(c * 0.12 for c in color))
    green = value_noise((size, size), rng, octaves=3, base_freq=4)
    return tint(np.clip(green - 0.45, 0, 1) * 2 * moss, image, (0.26, 0.34, 0.08))


def tex_forest(rng, size, color, sky=(0.08, 0.12, 0.14)):
    """Night forest backdrop: layered rounded tree crowns under a dark sky.

    Used for the open sides of outdoor rooms, where the originals show trees
    beyond the walls. The texture runs top (sky) to bottom (undergrowth).
    """
    yy, xx = np.mgrid[0:size, 0:size] / size
    image = np.array(sky)[None, None, :] * (0.8 + 0.4 * (1 - yy))[..., None]
    for layer, (base, height, density, shade) in enumerate(((0.58, 0.30, 6, 0.5), (0.66, 0.30, 8, 0.75), (0.74, 0.30, 10, 1.0))):
        line = np.full(size, 1.0)
        for i in range(density):
            cx = (i + rng.random() * 0.8) / density
            w = 0.14 + rng.random() * 0.08
            tip = base + rng.random() * 0.12
            ragged = 0.03 * np.sin(np.arange(size) / size * math.tau * 60 + rng.random() * 6)
            d = np.abs(((xx[0] - cx + 0.5) % 1.0) - 0.5) / w
            crown = 1 - np.sqrt(np.clip(1 - d * d, 0, 1))  # round broadleaf crowns
            prof = tip + (np.where(d < 1, crown, 1 + (d - 1) * 2) + ragged) * height * 0.5
            line = np.minimum(line, prof)
        trees = yy > line[None, :]
        leaf = value_noise((size, size), rng, octaves=3, base_freq=24 + layer * 8)
        col = np.array(color)[None, None, :] * (shade * (0.55 + 0.6 * leaf))[..., None]
        image = np.where(trees[..., None], col, image)
    return image


def tex_leaves(rng, size, color):
    """Dense foliage for hedges and planted beds."""
    blobs = value_noise((size, size), rng, octaves=5, base_freq=20, persistence=0.6)
    fine = value_noise((size, size), rng, octaves=2, base_freq=96, persistence=0.5)
    level = 0.35 + 0.9 * np.clip(blobs - 0.3, 0, 1) + 0.25 * fine
    return np.array(color)[None, None, :] * level[..., None]


def tex_helipad(rng, size, color, mark=(0.76, 0.46, 0.20)):
    """Asphalt with the orange circled H of a helipad."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    base = tex_concrete(rng, size, color, stains=0.8, panels=1)
    r = np.hypot(xx - 0.5, yy - 0.5)
    ring = np.abs(r - 0.36) < 0.035
    h = ((np.abs(xx - 0.40) < 0.03) | (np.abs(xx - 0.60) < 0.03)) & (np.abs(yy - 0.5) < 0.22)
    h |= (np.abs(yy - 0.5) < 0.03) & (np.abs(xx - 0.5) < 0.10)
    wear = value_noise((size, size), rng, octaves=3, base_freq=12)
    return tint((ring | h).astype(float) * np.clip(0.4 + wear, 0, 1), base, mark)


def tex_checker(rng, size, color, dark=(0.22, 0.17, 0.13)):
    """Two-tone marble tiles, two by two per texture."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    veins = value_noise((size, size), rng, octaves=5, base_freq=3)
    level = 0.92 + 0.10 * veins
    light = np.array(color)[None, None, :] * level[..., None]
    shade = np.array(dark)[None, None, :] * level[..., None]
    check = ((np.floor(xx * 2) + np.floor(yy * 2)) % 2) == 0
    image = np.where(check[..., None], light, shade)
    grout = ((xx * 2) % 1 < 0.01) | ((yy * 2) % 1 < 0.01)
    return tint(grout.astype(float) * 0.7, image, (0.30, 0.28, 0.25))


def tex_stripes(rng, size, color, stripe=(0.72, 0.40, 0.34), count=10):
    """Vertical striped wallpaper with a fine floral band on each stripe."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    grain = value_noise((size, size), rng, octaves=3, base_freq=24, persistence=0.5)
    paper = np.array(color)[None, None, :] * (0.90 + 0.14 * grain)[..., None]
    u = (xx * count) % 1
    band = (u > 0.30) & (u < 0.70)
    paper = tint(band.astype(float) * 0.6, paper, stripe)
    dots = ((u > 0.44) & (u < 0.56)) & (np.abs(np.sin(yy * math.pi * count * 2)) > 0.85)
    return tint(dots.astype(float) * 0.7, paper, tuple(c * 0.7 for c in stripe))


def tex_hazard(rng, size, color, stripe=(0.70, 0.58, 0.12), count=4):
    """Diagonal industrial warning paint, at equal world-scale UV axes."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    grain = value_noise((size, size), rng, octaves=3, base_freq=24, persistence=0.5)
    bands = np.floor((xx + yy) * count).astype(int) % 2
    paint = np.where(bands[..., None], np.array(stripe), np.array(color))
    return paint * (0.90 + 0.14 * grain)[..., None]


def tex_books(rng, size, color, shelves=4):
    """Bookcase front: wooden shelf boards with rows of coloured spines."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    grain, streak = _grain(rng, size)
    wood = np.array(color)[None, None, :] * (0.70 + 0.25 * grain + 0.15 * streak)[..., None]
    image = wood * 0.35
    palette = np.array([(0.42, 0.10, 0.08), (0.14, 0.20, 0.32), (0.18, 0.26, 0.14),
                        (0.46, 0.34, 0.18), (0.30, 0.22, 0.14), (0.52, 0.46, 0.34), (0.12, 0.10, 0.09)])
    row_h = size // shelves
    board = max(4, row_h // 9)
    for row in range(shelves):
        y0, y1 = row * row_h + board, (row + 1) * row_h
        x = int(rng.integers(0, 6))
        while x < size - 4:
            w = int(rng.integers(size // 64, size // 26))
            top = y0 + int(rng.integers(0, row_h // 4))
            if rng.random() < 0.08:  # gap or leaning book
                x += w
                continue
            spine = palette[rng.integers(len(palette))] * (0.75 + 0.5 * rng.random())
            image[top:y1, x:x + w - 1] = spine
            band = top + (y1 - top) // 5
            image[band:band + 2, x:x + w - 1] = spine * 1.6
            x += w
        image[row * row_h:row * row_h + board] = wood[row * row_h:row * row_h + board]
    frame = (xx < 0.03) | (xx > 0.97)
    return np.where(frame[..., None], wood, image)


def tex_tiles(rng, size, color, count=6, grout=(0.30, 0.30, 0.28), grime=0.4):
    """Square ceramic tiles with dark grout and grime running down."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    mottle = value_noise((size, size), rng, octaves=3, base_freq=4)
    cell = (np.sin((np.floor(xx * count) * 7.1 + np.floor(yy * count) * 13.3) * 12.9898) * 43758.5453) % 1
    level = 0.90 + 0.08 * cell + 0.06 * mottle
    if grime:
        streaks = value_noise((size, size), rng, octaves=3, base_freq=6)
        drip = np.clip(value_noise((size, size), rng, octaves=2, base_freq=2) - 0.45, 0, 1) * (0.6 + 0.4 * streaks)
        level -= grime * drip * 1.6
    image = np.array(color)[None, None, :] * level[..., None]
    lines = ((xx * count) % 1 < 0.035) | ((yy * count) % 1 < 0.035)
    return tint(lines.astype(float) * 0.85, image, grout)


def tex_brick(rng, size, color, rows=8, per_row=4, mortar=(0.20, 0.19, 0.16), ivy=0.0, stains=0.3):
    """Running-bond brick with per-brick tone, mortar joints and optional ivy."""
    yy, xx = np.mgrid[0:size, 0:size] / size
    row = np.floor(yy * rows)
    u = xx * per_row + 0.5 * (row % 2)
    brick = np.floor(u) + row * 17
    tone = (np.sin(brick * 12.9898 + 3.7) * 43758.5453) % 1
    fine = value_noise((size, size), rng, octaves=3, base_freq=48, persistence=0.5)
    level = 0.72 + 0.34 * tone + 0.12 * fine
    if stains:
        level -= stains * np.clip(value_noise((size, size), rng, octaves=3, base_freq=3) - 0.5, 0, 1) * 1.6
    image = np.array(color)[None, None, :] * level[..., None]
    joint = ((yy * rows) % 1 < 0.10) | ((u % 1) < 0.045)
    image = tint(joint.astype(float) * 0.9, image, mortar)
    if ivy:
        trail = value_noise((size, size), rng, octaves=5, base_freq=6)
        leaves = trail > (0.70 - 0.30 * ivy)
        image = tint(leaves.astype(float) * 0.85, image, (0.18, 0.26, 0.10))
    return image


# family -> (generator, default colour, default tile)
FAMILIES = {
    "plaster": (tex_plaster, (0.70, 0.60, 0.46), (1400, 1400)),
    "wood": (tex_wood, (0.30, 0.20, 0.13), (900, 900)),
    "planks": (tex_planks, (0.42, 0.30, 0.19), (1600, 1600)),
    "panel": (tex_panel, (0.26, 0.17, 0.10), (1200, 2400)),
    "marble": (tex_marble, (0.80, 0.78, 0.75), (2400, 2400)),
    "stone": (tex_stone, (0.70, 0.66, 0.58), (1600, 1600)),
    "parquet": (tex_parquet, (0.48, 0.28, 0.13), (1200, 1200)),
    "carpet": (tex_carpet, (0.50, 0.12, 0.10), (4333, 4475)),
    "runner": (tex_runner, (0.48, 0.11, 0.09), (2400, 1200)),
    "border": (tex_border, (0.32, 0.08, 0.07), (1200, 600)),
    "coffer": (tex_coffer, (0.22, 0.16, 0.10), (3000, 3000)),
    "door": (tex_door, (0.28, 0.19, 0.11), None),
    # A door leaf textured from the art (room3d_door_art); the procedural door
    # is its fallback where no camera sees it.
    "doorart": (tex_door, (0.28, 0.19, 0.11), None),
    # A rug textured whole from the art (static paint), the procedural carpet
    # its fallback.
    "flatart": (tex_carpet, (0.50, 0.12, 0.10), None),
    "double_door": (tex_double_door, (0.24, 0.16, 0.09), None),
    "painting": (tex_painting, (0.60, 0.48, 0.22), None),
    "fanlight": (tex_fanlight, (0.70, 0.60, 0.46), None),
    "glass": (tex_glass, (1, 1, 1), None),
    "window_fan": (tex_window_fan, (0.70, 0.60, 0.46), None),
    "chest": (tex_chest, (0.22, 0.14, 0.08), None),
    "wallpaper": (tex_wallpaper, (0.55, 0.52, 0.38), (1200, 1200)),
    "hazard": (tex_hazard, (0.10, 0.10, 0.09), (1600, 1600)),
    "stripes": (tex_stripes, (0.86, 0.80, 0.68), (1600, 1600)),
    "concrete": (tex_concrete, (0.58, 0.58, 0.54), (3000, 3000)),
    "rock": (tex_rock, (0.62, 0.60, 0.40), (2200, 2200)),
    "forest": (tex_forest, (0.10, 0.17, 0.10), (10000, 18000)),
    "leaves": (tex_leaves, (0.16, 0.30, 0.12), (1200, 1200)),
    "helipad": (tex_helipad, (0.34, 0.35, 0.36), None),
    "grating": (tex_grating, (0.50, 0.52, 0.52), (1200, 1200)),
    "checker": (tex_checker, (0.78, 0.72, 0.62), (2400, 2400)),
    "crate": (tex_crate, (0.40, 0.28, 0.16), None),
    "brick": (tex_brick, (0.46, 0.30, 0.20), (2000, 1200)),
    "books": (tex_books, (0.26, 0.15, 0.09), (1800, 2400)),
    "tiles": (tex_tiles, (0.74, 0.74, 0.70), (1200, 1200)),
}
SOLIDS = {
    "glow": {"kd": (1.0, 0.96, 0.84), "emissive": True},
    "iron": {"kd": (0.16, 0.16, 0.17)},
    "brass": {"kd": (0.52, 0.42, 0.21)},
    "paper": {"kd": (0.92, 0.90, 0.82)},
    "enamel": {"kd": (0.12, 0.12, 0.13)},
    "drum": {"kd": (0.62, 0.55, 0.22)},
    "velvet": {"kd": (0.45, 0.10, 0.12)},
    "soot": {"kd": (0.06, 0.05, 0.05)},
    "water": {"kd": (0.18, 0.32, 0.28)},
    "night": {"kd": (0.05, 0.08, 0.06), "emissive": True},
    "sky": {"kd": (0.06, 0.09, 0.12), "emissive": True},
    "hedge": {"kd": (0.16, 0.26, 0.12)},
    "foliage": {"kd": (0.16, 0.26, 0.12)},     # leaf cards: needs a cut-out picture (tools/foliage_cards.py)
    "porcelain": {"kd": (0.52, 0.58, 0.46)},
    "steel": {"kd": (0.60, 0.62, 0.64)},
    "glass_dark": {"kd": (0.18, 0.24, 0.24)},
    "rust": {"kd": (0.52, 0.28, 0.14)},
    "tank": {"kd": (0.72, 1.0, 0.80), "emissive": True},
    "mirror": {"kd": (0.34, 0.38, 0.42)},
    "shade": {"kd": (0.86, 0.80, 0.62), "emissive": True},
    "armor": {"kd": (0.46, 0.48, 0.50)},
    "statue": {"kd": (0.30, 0.52, 0.44)},
    "plastic": {"kd": (0.78, 0.78, 0.72)},
    "copper": {"kd": (0.48, 0.26, 0.16)},
    "lacquer": {"kd": (0.05, 0.05, 0.06)},
    "linen": {"kd": (0.62, 0.62, 0.56)},
    "marble_dark": {"kd": (0.16, 0.15, 0.14)},
}


class Palette:
    """Materials used by one reading: solids plus textured families with tints."""

    def __init__(self, reading):
        self.spec = dict(SOLIDS)
        # Every solid is named in a room's companion files; leaf cards only where used.
        del self.spec["foliage"]
        self.tints = {}
        self.opacities = {}
        self.surfaces = {}
        self.extra = {}
        self.static = {}    # material -> brightness, tiles cut from the art (static paint)
        self.static_frames = {}  # optional continuous UV frame, independent of face normals
        self.box_frames = {}     # optional rotated frame for the normal-based box UVs (sloped timber)
        self.static_gain = None   # static paint: every lit surface's brightness (the rig's shading kept)
        for name, value in reading.get("materials", {}).items():
            if name in self.spec and "kd" in self.spec[name] and not isinstance(value, dict):
                self.spec[name] = dict(self.spec[name], kd=tuple(value))
                continue
            if isinstance(value, dict):
                value = dict(value)
                if "surface" in value:
                    self.surfaces[name] = validate_surface(value.pop("surface"))
                    # A solid's explicit surface dictionary retains its colour-list Kd.
                    if name in SOLIDS and "color" in value:
                        self.spec[name] = dict(self.spec[name], kd=tuple(value["color"]))
                if "opacity" in value:
                    self.opacities[name] = material_opacity(value.pop("opacity"))
                if "color" in value:
                    self.tints[name] = value.pop("color")
                self.extra[name] = value
            else:
                self.tints[name] = value

    def use(self, name):
        result = self._use(name)
        opacity = self.opacities.get(name, self.opacities.get(name.split(".")[0]))
        if opacity is not None:
            # SOLIDS is shared process-wide; never attach metadata in place.
            self.spec[result] = dict(self.spec[result], opacity=opacity)
        surface = self.surfaces.get(name, self.surfaces.get(name.split(".")[0]))
        if surface is not None:
            self.spec[result] = dict(self.spec[result], surface=surface)
        return result

    def _use(self, name):
        """Register `name` (family or family.variant) and return the material id."""
        family = name.split(".")[0]
        if name in self.static and family in SOLIDS:
            # Explicit HD squares also apply to metal, glass and other kinds
            # that normally have only a flat Kd. The picture supplies colour;
            # multiplying it by the old Kd would darken/tint it a second time.
            self.spec[name] = dict(SOLIDS[family], kd=(1, 1, 1),
                                   map=name.replace(".", "-") + ".png",
                                   tile=tuple(self.extra[name]["tile"]),
                                   static_light=self.static[name], sampler="linear_wrap")
            if name in self.static_frames:
                self.spec[name]["leaf"] = self.static_frames[name]
            if name in self.box_frames:
                self.spec[name]["box_frame"] = self.box_frames[name]
            return name
        if name in self.spec:
            return name
        if family in SOLIDS:  # a tinted variant of a flat solid, e.g. "iron.tread"
            tint_ = self.tints.get(name)
            self.spec[name] = dict(SOLIDS[family], kd=tuple(tint_) if tint_ else SOLIDS[family]["kd"])
            return name
        if family not in FAMILIES:
            raise KeyError(f"unknown material {name}")
        _, _, tile = FAMILIES[family]
        extra = self.extra.get(name, {})
        self.spec[name] = {"map": name.replace(".", "-") + ".png", "tile": tuple(extra.get("tile", tile)) if (extra.get("tile", tile)) else None}
        if family in ("fanlight", "glass", "window_fan", "forest"):
            self.spec[name]["emissive"] = True
        if name in self.static:
            self.spec[name]["static_light"] = self.static[name]
            self.spec[name]["sampler"] = "linear_wrap"
        elif self.static_gain is not None and not self.spec[name].get("emissive"):
            self.spec[name]["static_light"] = self.static_gain    # procedural, lit as the tiles
        if name in self.static_frames:
            self.spec[name]["leaf"] = self.static_frames[name]
        if name in self.box_frames:
            self.spec[name]["box_frame"] = self.box_frames[name]
        return name

    def write_textures(self, out, seed):
        rng = np.random.default_rng(seed)
        for name, spec in self.spec.items():
            if "map" not in spec:
                continue
            family = name.split(".")[0]
            if family in SOLIDS and name in self.static:
                # cut_static_tiles writes this map from the explicit source.
                # Do not generate a plain substitute that could mask a failure.
                continue
            generator, default, _ = FAMILIES[family]
            color = tuple(self.tints.get(name, self.tints.get(family, default)))
            kwargs = {k: v for k, v in self.extra.get(name, {}).items() if k not in ("tile",)}
            image = generator(rng, 512, color, **kwargs)
            images.save(to_image(image), out / spec["map"])


# ------------------------------------------------------------------ lights --
class Rig:
    def __init__(self, reading):
        lighting = reading.get("lighting", {})
        unknown = set(lighting) - {"ambient", "up_boost", "key"}
        if unknown:
            raise ValueError(f"unknown [lighting] keys {sorted(unknown)} (materials placed after [lighting]?)")
        self.ambient = tuple(lighting.get("ambient", (0.14, 0.12, 0.10)))
        self.up_boost = lighting.get("up_boost", 0.35)
        # Opt-in `key = { toward = [x, y, z], strength = s }`: a directional
        # light (toward: the way it shines, room y down), so relief reads -
        # a panel's top bevel lit, its bottom bevel in shade - where the
        # lamps' pools are too soft and far to separate faces.
        key = lighting.get("key")
        if key is not None:
            t = [float(v) for v in key["toward"]]
            length = math.sqrt(sum(v * v for v in t))
            if length < 1e-6:
                raise ValueError("[lighting] key needs a non-zero direction")
            self.key = (tuple(v / length for v in t), float(key.get("strength", 0.3)))
        else:
            self.key = None
        self.lights = []
        for light in reading.get("light", []):
            self.add(light["at"], light.get("color", (1.0, 0.9, 0.72)), light.get("strength", 0.3), light.get("reach", 5000))

    def add(self, at, color, strength, reach, wall=None, spill=0.0):
        """A point light. `wall` (a unit vector from the light toward the wall
        it hangs on) makes it a wall lamp's pool: points behind the light
        (toward its wall) take it fully, points out in front fade to nothing
        over `spill` units, so it does not light the opposite wall of a
        corridor as brightly as its own; its falloff is also steeper
        (1 / (1 + (d/reach)^4)), so the pool has an edge: lit within about
        `reach` of the lamp, dark beyond, as the art's lamp-lit corridors."""
        self.lights.append((tuple(float(v) for v in at), tuple(color), float(strength), float(reach),
                            tuple(float(v) for v in wall) if wall is not None else None, float(spill)))

    def __call__(self, point, normal):
        nx, ny, nz = normal
        up = max(0.0, -ny)
        color = [a * (0.8 + self.up_boost * up) for a in self.ambient]
        if self.key is not None:
            (tx, ty, tz), strength = self.key
            facing = max(0.0, -(nx * tx + ny * ty + nz * tz))
            color = [c + strength * facing for c in color]
        for (lx, ly, lz), tint_, strength, reach, wall, spill in self.lights:
            dx, dy, dz = lx - point[0], ly - point[1], lz - point[2]
            dist = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
            lambert = (nx * dx + ny * dy + nz * dz) / dist
            wrap = max(0.0, lambert + 0.35) / 1.35
            falloff = 1.0 / (1.0 + (dist / reach) ** (4 if wall is not None else 2))
            if wall is not None:
                ahead = dx * wall[0] + dy * wall[1] + dz * wall[2]   # distance in front of the light
                if ahead > 0:
                    falloff *= max(0.0, 1.0 - ahead / spill) if spill > 0 else 0.0
            for k in range(3):
                color[k] += tint_[k] * strength * wrap * falloff
        return tuple(min(1.0, max(0.0, c)) for c in color)


# ------------------------------------------------------------------- shell --
def exposed_edges(zones):
    """Wall segments of a union of axis-aligned zones: (side, fixed, a, b, zone)."""
    walls = []
    for i, zone in enumerate(zones):
        x0, z0, x1, z1 = zone["box"]
        for side in ("west", "east", "south", "north"):
            if side in ("west", "east"):
                fixed = x0 if side == "west" else x1
                span = [(z0, z1)]
                for j, other in enumerate(zones):
                    if i == j or other.get("level", 0) != zone.get("level", 0):
                        continue
                    ox0, oz0, ox1, oz1 = other["box"]
                    touching = (ox1 == fixed) if side == "west" else (ox0 == fixed)
                    if touching:
                        span = _subtract(span, (oz0, oz1))
            else:
                fixed = z0 if side == "south" else z1
                span = [(x0, x1)]
                for j, other in enumerate(zones):
                    if i == j or other.get("level", 0) != zone.get("level", 0):
                        continue
                    ox0, oz0, ox1, oz1 = other["box"]
                    touching = (oz1 == fixed) if side == "south" else (oz0 == fixed)
                    if touching:
                        span = _subtract(span, (ox0, ox1))
            for a, b in span:
                if b - a > 1:
                    walls.append((side, fixed, a, b, zone))
    return walls


def _subtract(intervals, cut):
    c0, c1 = cut
    result = []
    for a, b in intervals:
        if c1 <= a or c0 >= b:
            result.append((a, b))
            continue
        if c0 > a:
            result.append((a, c0))
        if c1 < b:
            result.append((c1, b))
    return result


class _SwapXZ:
    """A view of a Mesh with x and z exchanged, for builders written for
    walls running along x (arch_ring) used on walls running along z. Only
    calls that keep their facing under the mirror are offered."""

    def __init__(self, mesh):
        self.mesh = mesh

    def poly_away(self, points, material, inside):
        self.mesh.poly_away([(p[2], p[1], p[0]) for p in points], material, (inside[2], inside[1], inside[0]))

    def box(self, lo, hi, material, omit=()):
        self.mesh.box((lo[2], lo[1], lo[0]), (hi[2], hi[1], hi[0]), material, omit=omit)


def arch_ring(mesh, along, centre_y, r_in, r_out, z_wall, z_front, material, segments=16, closed=False):
    """A semicircular frame in a wall running along x (a fanlight's or an
    arched window's head): the ring between radii `r_in` and `r_out` about
    (along, centre_y), standing out of the wall plane z_wall to z_front, with
    its face, its inner and outer edges (the back lies on the wall)."""
    for t in range(segments):
        a0, a1 = t * math.pi / segments, (t + 1) * math.pi / segments
        pts = {}
        for name, r in (("i", r_in), ("o", r_out)):
            pts[name] = [(along + r * math.cos(a), centre_y - r * math.sin(a)) for a in (a0, a1)]
        mid_a = (a0 + a1) / 2
        rm = (r_in + r_out) / 2
        inside = (along + rm * math.cos(mid_a), centre_y - rm * math.sin(mid_a), (z_wall + z_front) / 2)
        (i0, i1), (o0, o1) = pts["i"], pts["o"]
        mesh.poly_away([(i0[0], i0[1], z_front), (o0[0], o0[1], z_front), (o1[0], o1[1], z_front), (i1[0], i1[1], z_front)],
                       material, inside)
        mesh.poly_away([(i0[0], i0[1], z_wall), (i0[0], i0[1], z_front), (i1[0], i1[1], z_front), (i1[0], i1[1], z_wall)],
                       material, inside)
        mesh.poly_away([(o0[0], o0[1], z_wall), (o0[0], o0[1], z_front), (o1[0], o1[1], z_front), (o1[0], o1[1], z_wall)],
                       material, inside)
        if closed and t in (0, segments - 1):
            # The ring's ends at the springing: closed, they sit on the jambs.
            k = 0 if t == 0 else 1
            i_, o_ = pts["i"][k], pts["o"][k]
            mesh.poly_away([(i_[0], i_[1], z_wall), (o_[0], o_[1], z_wall), (o_[0], o_[1], z_front), (i_[0], i_[1], z_front)],
                           material, inside)


def pointed_curve(along, spring_y, half, radius, segments=16):
    """A pointed (two-centred) arch's curve over the span along +- half,
    springing at spring_y, each side an arc of `radius` (>= half) centred on
    the springing line: (x, y) from the right springing over the apex to the
    left one. Concentric curves (a casing's outer edge) keep the centres:
    pass half and radius both grown by the same width."""
    inner = radius - half                         # each centre's distance from the axis, opposite side
    apex = math.acos(min(1.0, inner / radius))    # angle at which the arcs meet over the axis
    k = segments // 2
    right = [(along - inner + radius * math.cos(apex * t / k), spring_y - radius * math.sin(apex * t / k)) for t in range(k + 1)]
    return right + [(2 * along - x, y) for x, y in reversed(right[:-1])]


def pointed_ring(mesh, along, spring_y, half, radius, width, z_wall, z_front, material, segments=16):
    """The pointed arch's casing: the band `width` wide outside its curve,
    standing from the wall plane z_wall to z_front (face, inner and outer
    edges, ends closed on the jambs), like arch_ring for a round head."""
    inner = pointed_curve(along, spring_y, half, radius, segments)
    outer = pointed_curve(along, spring_y, half + width, radius + width, segments)
    for t in range(len(inner) - 1):
        (i0, i1), (o0, o1) = inner[t:t + 2], outer[t:t + 2]
        mid = ((i0[0] + o1[0]) / 2, (i0[1] + o1[1]) / 2, (z_wall + z_front) / 2)
        mesh.poly_away([(i0[0], i0[1], z_front), (o0[0], o0[1], z_front), (o1[0], o1[1], z_front), (i1[0], i1[1], z_front)],
                       material, mid)
        mesh.poly_away([(i0[0], i0[1], z_wall), (i0[0], i0[1], z_front), (i1[0], i1[1], z_front), (i1[0], i1[1], z_wall)],
                       material, mid)
        mesh.poly_away([(o0[0], o0[1], z_wall), (o0[0], o0[1], z_front), (o1[0], o1[1], z_front), (o1[0], o1[1], z_wall)],
                       material, mid)
    for i_, o_ in ((inner[0], outer[0]), (inner[-1], outer[-1])):
        mid = ((i_[0] + o_[0]) / 2, i_[1] - 50, (z_wall + z_front) / 2)
        mesh.poly_away([(i_[0], i_[1], z_wall), (o_[0], o_[1], z_wall), (o_[0], o_[1], z_front), (i_[0], i_[1], z_front)],
                       material, mid)


def _hollow_lathe_inner(profile, raw, wall=2.0):
    """Check a lathe's `inner_profile` (the bore of a bowl or a shade, open
    at the top) against its outer `profile`: [radius, y] pairs from the
    bottom up (y strictly descending); the bore's floor above the outer base
    (its first radius may be 0, a point on the axis); its last point the
    mouth, at the outer top's height with a radius > 0 and smaller than the
    outer top's; everywhere at least `wall` inside the outer surface."""
    inner = np.asarray(raw, dtype=float)
    if (inner.ndim != 2 or inner.shape[1] != 2 or len(inner) < 2 or not np.isfinite(inner).all()
            or (inner[:, 0] < 0).any() or not (np.diff(inner[:, 1]) < 0).all()):
        raise ValueError("lathe inner_profile needs finite nonnegative radii ordered from bottom to top")
    if inner[-1, 1] != profile[-1, 1] or not 0 < inner[-1, 0] < profile[-1, 0] - wall:
        raise ValueError("lathe inner_profile must open at the outer top's height, inside its rim")
    if not inner[0, 1] < profile[0, 1]:
        raise ValueError("lathe inner_profile's floor must stand above the outer base")
    # The outer radius at every height of the bore (and the bore's at every
    # outer point within its range) leaves a wall.
    ys_out, rs_out = profile[::-1, 1], profile[::-1, 0]          # ascending y for interp
    ys_in, rs_in = inner[::-1, 1], inner[::-1, 0]
    for y in np.concatenate([inner[:, 1], profile[(profile[:, 1] <= inner[0, 1]) & (profile[:, 1] >= inner[-1, 1]), 1]]):
        if np.interp(y, ys_out, rs_out) - np.interp(y, ys_in, rs_in) < wall:
            raise ValueError("lathe inner_profile comes through the outer surface")
    return inner


def hollow_lathe(mesh, x, z, outer, inner, material, inner_material, segments):
    """A closed hollow solid of revolution: the outer surface with its base
    capped, the bore's wall facing the axis with its floor facing up, and the
    mouth's flat rim joining them at the top (profiles as _hollow_lathe_inner
    checks them)."""
    mesh.lathe(x, z, outer, material, segments=segments, caps=False)
    def ring(radius, y):
        return [(x + radius * math.cos(i * math.tau / segments), y, z + radius * math.sin(i * math.tau / segments))
                for i in range(segments)]
    if outer[0][0] > 0:
        mesh.poly_away(list(reversed(ring(*outer[0]))), material, (x, outer[0][1] - 1, z))
    for (r0, y0), (r1, y1) in zip(inner, inner[1:]):
        lower, upper = ring(r0, y0), ring(r1, y1)
        for i in range(segments):
            j = (i + 1) % segments
            pts = [lower[i], upper[i], upper[j]] if r0 <= 0 else [lower[i], upper[i], upper[j], lower[j]]
            # The solid lies just outside the bore at this facet.
            a = (i + 0.5) * math.tau / segments
            r = (r0 + r1) / 2 + 1.0
            mesh.poly_away(pts, inner_material, (x + r * math.cos(a), (y0 + y1) / 2, z + r * math.sin(a)))
    if inner[0][0] > 0:                                   # the bore's flat floor, facing up into it
        mesh.poly_away(ring(*inner[0]), inner_material, (x, inner[0][1] + 1, z))
    (ro, y), (ri, _) = outer[-1], inner[-1]
    outside, bore = ring(ro, y), ring(ri, y)
    for i in range(segments):
        j = (i + 1) % segments
        a = (i + 0.5) * math.tau / segments
        r = (ro + ri) / 2
        mesh.poly_away([outside[i], outside[j], bore[j], bore[i]], material,
                       (x + r * math.cos(a), y + 1, z + r * math.sin(a)))


def closed_string(mesh, steps, plane, inward, thickness, along_x, material):
    """A stair's side board as one closed solid (stair `string_thickness`):
    `steps` is [(a0, a1, nose0, nose1, soffit0, soffit1), ...] in order up
    the flight (a: the run coordinate, x for an east/west flight, z for a
    north/south one; nose/soffit: the board's top and bottom heights at a0
    and a1); its outer face lies in `plane` (z, or x), the board standing
    `thickness` from it toward `inward` (+1/-1). Each step is a prism whose
    joints its neighbours share; the flight's two ends are capped."""
    def P(a, y, d):
        return (a, y, plane + inward * d) if along_x else (plane + inward * d, y, a)
    for k, (a0, a1, n0, n1, s0, s1) in enumerate(steps):
        inside = P((a0 + a1) / 2, (n0 + n1 + s0 + s1) / 4, thickness / 2)
        for d in (0, thickness):
            mesh.poly_away([P(a0, s0, d), P(a0, n0, d), P(a1, n1, d), P(a1, s1, d)], material, inside)
        mesh.poly_away([P(a0, n0, 0), P(a1, n1, 0), P(a1, n1, thickness), P(a0, n0, thickness)], material, inside)
        mesh.poly_away([P(a0, s0, 0), P(a1, s1, 0), P(a1, s1, thickness), P(a0, s0, thickness)], material, inside)
        for end, a, n, sf in ((0, a0, n0, s0), (len(steps) - 1, a1, n1, s1)):
            if k == end and abs(sf - n) > 1e-6:
                mesh.poly_away([P(a, sf, 0), P(a, n, 0), P(a, n, thickness), P(a, sf, thickness)], material, inside)


def ear_clip(outline):
    """Triangles [(i, j, k), ...] of a simple 2D polygon (any winding),
    by clipping ears: a concave outline's fan would cross its own edges."""
    pts = [tuple(map(float, p)) for p in outline]
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    sign = 1.0 if area > 0 else -1.0

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def inside(p, a, b, c):
        return sign * cross(a, b, p) >= 0 and sign * cross(b, c, p) >= 0 and sign * cross(c, a, p) >= 0
    left, tris = list(range(len(pts))), []
    while len(left) > 3:
        for n in range(len(left)):
            i, j, k = left[n - 1], left[n], left[(n + 1) % len(left)]
            if sign * cross(pts[i], pts[j], pts[k]) <= 0:
                continue                                    # a reflex corner is no ear
            if any(inside(pts[m], pts[i], pts[j], pts[k]) for m in left if m not in (i, j, k)):
                continue
            tris.append((i, j, k))
            left.pop(n)
            break
        else:
            raise ValueError("outline is not a simple polygon")
    tris.append(tuple(left))
    return tris


def wall_cutout(mesh, side, front, depth, outline, face, body, front_only=False):
    """A flat thing hanging on a wall with an irregular outline [(along, y),
    ...] (ROOM20A0's coat): its front at wall coordinate `front` in `face`,
    a back `depth` nearer the wall and the edges between in `body`."""
    d = SIDES[side]
    n = d[0] + d[2]                                         # +1 when the room lies at larger coordinates
    back = front - n * depth

    def P(along, y, w):
        return (w, y, along) if side in ("west", "east") else (along, y, w)
    pts = [tuple(map(float, p)) for p in outline]
    for i, j, k in ear_clip(pts):
        cx, cy = (pts[i][0] + pts[j][0] + pts[k][0]) / 3, (pts[i][1] + pts[j][1] + pts[k][1]) / 3
        mesh.poly_away([P(*pts[m], front) for m in (i, j, k)], face, P(cx, cy, front - n))
        if front_only:
            continue
        mesh.poly_away([P(*pts[m], back) for m in (i, j, k)], body, P(cx, cy, back + n))
    if front_only:
        return
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    for i in range(len(pts)):
        (a0, y0), (a1, y1) = pts[i], pts[(i + 1) % len(pts)]
        length = math.hypot(a1 - a0, y1 - y0) or 1.0
        # The edge's inward side: left of it for a counter-clockwise outline.
        ia, iy = (-(y1 - y0), a1 - a0) if area > 0 else (y1 - y0, -(a1 - a0))
        mid = ((a0 + a1) / 2 + ia / length, (y0 + y1) / 2 + iy / length, (front + back) / 2)
        mesh.poly_away([P(a0, y0, front), P(a1, y1, front), P(a1, y1, back), P(a0, y0, back)], body, P(*mid))


def wall_quad(mesh, side, fixed, a, b, ends_a, ends_b, material, piece=900):
    """A band on a zone edge (facing into the zone, like wall_rect) whose
    bottom and top run straight from (bottom, top) = ends_a at `a` to ends_b
    at `b`: the raked wainscot beside a flight. Cut into pieces at most
    `piece` long so the projection gets small faces."""
    n = max(1, math.ceil((b - a) / piece))

    def ends(s):
        f = (s - a) / (b - a)
        return tuple(ea + (eb - ea) * f for ea, eb in zip(ends_a, ends_b))

    def point(s, y):
        return {"west": (fixed, y, s), "east": (fixed, y, s), "south": (s, y, fixed), "north": (s, y, fixed)}[side]

    for k in range(n):
        s0, s1 = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
        if side in ("east", "south"):   # wall_rect runs these from b back to a
            s0, s1 = s1, s0
        (b0, t0), (b1, t1) = ends(s0), ends(s1)
        if b0 - t0 <= 0 and b1 - t1 <= 0:
            continue
        mesh.poly([point(s0, b0), point(s1, b1), point(s1, t1), point(s0, t0)], material)


def wall_rect(mesh, side, fixed, a, b, bottom, top, material, flip=False):
    """Vertical rectangle on a zone edge facing into the zone."""
    height = bottom - top
    if height <= 0:
        return
    if side == "west":
        mesh.rect((fixed, bottom, a), (0, 0, 1), (0, -1, 0), b - a, height, material, flip)
    elif side == "east":
        mesh.rect((fixed, bottom, b), (0, 0, -1), (0, -1, 0), b - a, height, material, flip)
    elif side == "south":
        mesh.rect((b, bottom, fixed), (-1, 0, 0), (0, -1, 0), b - a, height, material, flip)
    else:
        mesh.rect((a, bottom, fixed), (1, 0, 0), (0, -1, 0), b - a, height, material, flip)


def raised_panels(mesh, side, fixed, a, b, bottom, top, spec, material, mesh_use=None):
    """A dado's raised fields between stiles along a wall strip [a, b]
    (heights bottom..top): each a frustum standing `depth` off the wall, its
    face `bevel` smaller than its back, spaced evenly at about `width` with
    `gap` of stile between and at the ends (shell `dado_panels`)."""
    width, gap = spec.get("width", 900), spec.get("gap", 140)
    depth, bevel = spec.get("depth", 40), spec.get("bevel", 60)
    mould, field = spec.get("moulding"), spec.get("field")
    if field is not None:
        field = mesh_use(field)
    span = b - a
    n = max(1, int(round((span - gap) / (width + gap))))
    w = (span - gap * (n + 1)) / n
    if w < 3 * bevel or bottom - top < 3 * bevel:
        return
    d = SIDES[side]
    inside = (d[0], 0, d[2])

    def P(u, y, out):
        if side in ("west", "east"):
            return (fixed + d[0] * out, y, u)
        return (u, y, fixed + d[2] * out)
    for k in range(n):
        u0 = a + gap + k * (w + gap)
        u1 = u0 + w
        back = [P(u0, bottom, 0), P(u1, bottom, 0), P(u1, top, 0), P(u0, top, 0)]
        face = [P(u0 + bevel, bottom - bevel, depth), P(u1 - bevel, bottom - bevel, depth),
                P(u1 - bevel, top + bevel, depth), P(u0 + bevel, top + bevel, depth)]
        centre = P((u0 + u1) / 2, (bottom + top) / 2, depth / 2)
        behind = tuple(centre[i] - inside[i] * depth for i in range(3))
        mesh.poly_away(face, field or material, behind)
        for i in range(4):
            j = (i + 1) % 4
            mesh.poly_away([back[i], back[j], face[j], face[i]], material, behind)
        if mould:
            # A bolection moulding round the field (opt-in `moulding = {width,
            # depth}`): a closed ring on the wall, a square outer edge, a flat
            # top and a bevel falling to the field's foot, mitred at the corners.
            mw, md = mould.get("width", 70), mould.get("depth", 30)
            rings = [(-mw, 0), (-mw, md), (-mw * 0.35, md), (0, 0)]   # (offset outward of the field, out of the wall)
            loops = [[P(u0 + o, bottom - o, h), P(u1 - o, bottom - o, h), P(u1 - o, top + o, h), P(u0 + o, top + o, h)]
                     for o, h in rings]
            mid = P((u0 + u1) / 2, (bottom + top) / 2, 0)
            for band, (ra, rb) in enumerate(zip(loops, loops[1:])):
                for i in range(4):
                    j = (i + 1) % 4
                    quad = [ra[i], ra[j], rb[j], rb[i]]
                    c = [sum(q[k] for q in quad) / 4 for k in range(3)]
                    if band == 0:     # the outer edge: faces away from the field
                        ref = [c[k] + (mid[k] - c[k]) * 0.05 for k in range(3)]
                    else:             # the top and the bevel: face out of the wall
                        ref = [c[k] - inside[k] * 50 for k in range(3)]
                    mesh.poly_away(quad, material, tuple(ref))


def dentils(mesh, side, fixed, a, b, spec, material, floor=0):
    """A row of small blocks along a wall's foot (shell `dentils`): each
    `width` wide, `height` tall from `bottom` above the floor, standing
    `depth` off the wall, `gap` apart and centred on the strip [a, b]."""
    width, gap = spec.get("width", 100), spec.get("gap", 100)
    height, depth, bottom = spec.get("height", 90), spec.get("depth", 80), spec.get("bottom", 30)
    n = int((b - a - gap) // (width + gap))
    if n < 1:
        return
    start = a + (b - a - n * width - (n - 1) * gap) / 2
    y0, y1 = floor - bottom - height, floor - bottom
    back = {"west": ("west",), "east": ("east",), "south": ("south",), "north": ("north",)}[side]
    for k in range(n):
        u0 = start + k * (width + gap)
        u1 = u0 + width
        if side == "west":
            mesh.box((fixed, y0, u0), (fixed + depth, y1, u1), material, omit=back)
        elif side == "east":
            mesh.box((fixed - depth, y0, u0), (fixed, y1, u1), material, omit=back)
        elif side == "south":
            mesh.box((u0, y0, fixed), (u1, y1, fixed + depth), material, omit=back)
        else:
            mesh.box((u0, y0, fixed - depth), (u1, y1, fixed), material, omit=back)


def skirting_box(mesh, side, fixed, a, b, height, depth, material, floor=0, raised=False):
    """A moulding along a wall: on the floor (`raised` False) its underside
    is left out; a chair rail, cornice or wainscot rail higher up is closed
    underneath, where the eye sees it from below."""
    omit = ("west",) if side == "west" else ("east",) if side == "east" else ("south",) if side == "south" else ("north",)
    if not raised:
        omit += ("bottom",)
    if side == "west":
        mesh.box((fixed, floor - height, a), (fixed + depth, floor, b), material, omit=omit)
    elif side == "east":
        mesh.box((fixed - depth, floor - height, a), (fixed, floor, b), material, omit=omit)
    elif side == "south":
        mesh.box((a, floor - height, fixed), (b, floor, fixed + depth), material, omit=omit)
    else:
        mesh.box((a, floor - height, fixed - depth), (b, floor, fixed), material, omit=omit)


# ------------------------------------------------------------------- kinds --
def art_source_mode(reading):
    """Explicit source selection; legacy readings retain the HD path."""
    mode = reading.get("art_source", "hd")
    if not isinstance(mode, str) or mode not in ("hd", "original"):
        raise ValueError("art_source must be hd or original")
    return mode


class Builder:
    def __init__(self, reading, rdt):
        art_source_mode(reading)
        self.rdt_path = Path(rdt)
        self.reading = reading
        self.room = survey(rdt)
        self.palette = Palette(reading)
        self.rig = Rig(reading)
        self.zones = reading["zone"]
        self._raise_ceilings()
        self.floor = reading.get("shell", {}).get("floor", 0)
        for door in reading.get("door", []):
            if not isinstance(door.get("frame_cuts_skirting", False), bool):
                raise ValueError("door frame_cuts_skirting must be a boolean")
        if not reading.get("static_paint") and any(
                {"flatten_light", "uv_origin", "uv_axes", "uv_period", "uv_box_frame"} & set(e)
                for e in reading.get("exemplar", [])):
            raise ValueError("exemplar flatten_light/UV frames require static_paint")
        header = (
            "# Built by tools/room3d_reading.py from a room reading; RE1 room units, -Y up.",
            f"# {reading.get('title', reading['room'])}: shell from the reading's zones, kinds from the library.",
        )
        self.mesh = Mesh(reading["room"].lower(), self.palette.spec, self.rig, header=header, cell=reading.get("shell", {}).get("cell", 900.0))
        self.mesh.headroom = bool(reading.get("vertex_headroom"))
        self.mesh.phase = (0.0, -float(reading.get("frame_dy", 0)), 0.0)   # a storey repeats its base exactly
        options = relief_settings(reading)
        if options:
            self.mesh.relief = Relief(options, int(reading.get("seed", 1)))
            self.mesh.floor_material = reading.get("shell", {}).get("floor_material")
        self.hides = []
        self.auto_hides = []   # (camera, group) pairs derived from camera positions
        self.door_leaves = []  # leaves textured from the art (room3d_door_art)
        self.cameras = self.room["cameras"]
        self.static_tiles = self._static_tiles() if reading.get("static_paint") else {}
        self._lights_from_kinds()

    def _static_tiles(self):
        """Static paint: {material: exemplar} with `like` resolved. Each
        material's texture is its square cut once from the art (a mirrored
        repeat of 2 * side, as the runtime cuts it), so a room no longer
        depends on its own cameras: the 1F and 2F halls share one model."""
        given = {e["material"]: e for e in self.reading.get("exemplar", [])}
        for e in given.values():
            if "uv_period" in e:
                if "like" in e:
                    raise ValueError("exemplar uv_period cannot override a like exemplar; define its own camera/UV frame")
                if "camera" not in e and "texture" not in e:
                    raise ValueError("exemplar uv_period requires its own camera and UV frame")
            if "uv_box_frame" in e and "like" in e:
                raise ValueError("exemplar uv_box_frame cannot override a like exemplar")
        tiles = {}
        for name, e in given.items():
            seen = set()
            while "like" in e and e["like"] in given and e["like"] not in seen:
                seen.add(e["like"])
                e = given[e["like"]]
            if "camera" in e or "texture" in e:
                tiles[name] = e
        brightness = self.reading.get("static_brightness", {})
        gain = self.reading.get("static_gain", 1.0)
        self.palette.static_gain = gain
        for name, e in tiles.items():
            # A generated library texture (`texture`) covers `tile` room units,
            # or [across, up] for a pattern whose repeat is not square (a
            # wallpaper's stripe width and motif height); a square of art
            # repeats mirrored, every 2 * side.
            if "texture" in e and isinstance(e["tile"], (list, tuple)):
                if (len(e["tile"]) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float))
                                               or not math.isfinite(v) or v <= 0 for v in e["tile"])):
                    raise ValueError("exemplar tile needs one size or two finite positive sizes [across, up]")
                if "grout" in e:
                    _library_grout_sizes(e)
                tile = tuple(float(v) for v in e["tile"])
                side = tile[0]
            else:
                side = e["tile"] if "texture" in e else 2 * e["side"]
                tile = (side, side)
            self.palette.extra.setdefault(name, {})["tile"] = tile
            self.palette.static[name] = brightness.get(name, 1.0) * gain
            if "uv_box_frame" in e:
                if {"uv_origin", "uv_axes", "uv_period"} & set(e):
                    raise ValueError("exemplar uv_box_frame cannot be combined with uv_origin/uv_axes/uv_period")
                self.palette.box_frames[name] = box_frame(e["uv_box_frame"])
            elif {"uv_origin", "uv_axes", "uv_period"} & set(e):
                origin, axes = e.get("uv_origin"), e.get("uv_axes")
                if (not isinstance(origin, (list, tuple)) or len(origin) != 3
                        or any(isinstance(v, bool) or not isinstance(v, (int, float))
                               or not math.isfinite(v) for v in origin)
                        or axes not in ("xy", "xz", "yx", "yz", "zx", "zy")
                        or isinstance(e["side"], bool) or not isinstance(e["side"], (int, float))
                        or not math.isfinite(side) or side <= 0):
                    raise ValueError("exemplar UV frame needs finite XYZ uv_origin, two distinct uv_axes and positive side")
                period = e.get("uv_period", (side, side))
                if (not isinstance(period, (list, tuple)) or len(period) != 2
                        or any(isinstance(v, bool) or not isinstance(v, (int, float))
                               or not math.isfinite(v) or v <= 0 for v in period)):
                    raise ValueError("exemplar uv_period needs two finite positive full tile periods")
                unit = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}
                self.palette.static_frames[name] = (tuple(origin), unit[axes[0]], unit[axes[1]], *period)
        return tiles

    def _cameras_behind(self, side, fixed, a, b, margin=None):
        """Cameras on the outside of a wall plane: they would see its back.

        The fixed cameras of the original often sit behind walls, sometimes
        far away; a single-room mesh never wants a wall seen from outside, so
        this is per-camera back-face culling done through the .cameras hides.
        """
        behind = []
        for cam in self.cameras:
            ox, oy, oz = cam["origin"]
            across = ox if side in ("west", "east") else oz
            outside = (across < fixed) if side in ("west", "south") else (across > fixed)
            if outside:
                behind.append(cam["index"])
        return behind

    def _cameras_above(self, zone, ceiling):
        return [cam["index"] for cam in self.cameras if cam["origin"][1] < ceiling]

    def _raise_ceilings(self):
        """Lift a zone's ceiling above any camera standing over it.

        The original views from such cameras show walls rising toward the
        lens; a ceiling below the camera would be hidden and leave the upper
        frame black. A reading opts out per zone with fixed_ceiling = true.
        """
        shell = self.reading.get("shell", {})
        if shell.get("auto_ceiling", True) is False:
            return
        default = shell.get("ceiling", -6000)
        for zone in self.zones:
            if zone.get("fixed_ceiling") or zone.get("open_floor"):
                continue
            ceiling = zone.get("ceiling", default)
            if ceiling is None:
                continue
            x0, z0, x1, z1 = zone["box"]
            highest = min((cam["origin"][1] for cam in self.room["cameras"]
                           if x0 - 1500 <= cam["origin"][0] <= x1 + 1500
                           and z0 - 1500 <= cam["origin"][2] <= z1 + 1500), default=0)
            if highest < ceiling + 400:
                zone["ceiling"] = int(highest - 900)

    # Lights that fixtures imply are added before any geometry is lit.
    def _lights_from_kinds(self):
        for sconce in self.reading.get("sconce", []):
            x, y, z = self._wall_point(sconce["wall"], sconce["at"], sconce.get("line"))
            d = SIDES[sconce["wall"]]
            pool = sconce.get("pool")   # spill distance: light mainly its own wall
            self.rig.add((x + d[0] * 420, y, z + d[2] * 420), sconce.get("color", (1.0, 0.90, 0.72)),
                         sconce.get("strength", 0.28), sconce.get("reach", 5000),
                         wall=(-d[0], -d[1], -d[2]) if pool else None, spill=pool or 0.0)
        for lamp in self.reading.get("wall_lamp", []):
            x, y, z = self._wall_point(lamp["wall"], lamp["at"], lamp.get("line"))
            d = SIDES[lamp["wall"]]
            pool = lamp.get("pool")     # spill distance: a pool on its own wall and the floor under it
            self.rig.add((x + d[0] * 260, y + 150, z + d[2] * 260), lamp.get("color", (1.0, 0.86, 0.62)),
                         lamp.get("strength", 0.9), lamp.get("reach", 4200),
                         wall=(-d[0], -d[1], -d[2]) if pool else None, spill=pool or 0.0)
        for ch in self.reading.get("chandelier", []):
            for gx, gy, gz in self._globes(ch):
                self.rig.add((gx, gy, gz), ch.get("color", (1.0, 0.92, 0.74)), ch.get("strength", 0.19), ch.get("reach", 6000))
        for o in self.reading.get("object", []):
            if o.get("kind") == "lamp":
                x, z = o["at"]
                self.rig.add((x, o.get("base", self.floor) - o.get("height", 650) + 100, z), (1.0, 0.92, 0.75),
                             o.get("strength", 0.35), o.get("reach", 3500))
        for post in self.reading.get("lamp_post", []):
            self.rig.add((post["at"][0], post.get("top", -4600), post["at"][1]), (1.0, 0.92, 0.75), post.get("strength", 0.4), post.get("reach", 7000))
        for win in self.reading.get("window", []):
            x, y, z = self._wall_point(win["wall"], (win.get("sill", -8000) - win.get("height", 3000) / 2, win["at"]), win.get("line"))
            d = SIDES[win["wall"]]
            self.rig.add((x + d[0] * 400, y, z + d[2] * 400), win.get("color", (0.75, 0.80, 1.0)), win.get("strength", 0.3), win.get("reach", 9000))

    # Helpers -------------------------------------------------------------
    def _openings(self):
        """(side, line, a, b, bottom, top) of every door: the holes the walls
        go round (computed once, on each door's own level)."""
        if getattr(self, "_door_openings", None) is None:
            self._door_openings = []
            for d in self.reading.get("door", []):
                self._level = d.get("level", 0)
                side, (a, b) = d["wall"], d["span"]
                line = d.get("line", self._wall_line(side, (a + b) / 2))
                self._door_openings.append((side, line, a, b, d.get("bottom", self._level_floor()), d.get("top", -3300)))
            for w in self.reading.get("window", []):
                if w.get("kind") == "recessed_arch":
                    from room3d_recessed_window import opening
                    self._level = w.get("level", 0)
                    self._door_openings.append(opening(self, w))
                    continue
                # A recessed window is an opening too: the wall goes round it.
                if w.get("kind") != "rect" or not w.get("recess"):
                    continue
                self._level = w.get("level", 0)
                side, along, half = w["wall"], w["at"], w.get("half", 1200)
                line = w.get("line", self._wall_line(side, along))
                self._door_openings.append((side, line, along - half, along + half, w["sill"],
                                            w["sill"] - w.get("height", 2400)))
            self._level = 0
        return self._door_openings

    def _openings_on(self, side, line, a, b, low, high, tolerance=200):
        """The door openings in a wall segment [a, b] at `line` between heights
        `low` (its floor, larger y) and `high`: [(a, b, bottom, top)], sorted."""
        holes = []
        for s_, l_, h0, h1, bottom, top in self._openings():
            if s_ != side or abs(l_ - line) > tolerance:
                continue
            h0, h1 = max(a, h0), min(b, h1)
            if h1 - h0 < 1 or bottom <= (high if high is not None else -1e9) or top >= low:
                continue
            holes.append((h0, h1, min(bottom, low), top))
        return sorted(holes)

    def _skirting_spans(self, side, line, a, b, floor):
        """Stop baseboards and dentils at opted-in floor-level casing footprints.

        The leaf/wall opening stays unchanged. A raised frame, or one on
        another storey, does not remove this floor's baseboard.
        """
        spans = [(a, b)]
        for door, (wall, plane, lo, hi, bottom, top) in zip(
                self.reading.get("door", []), self._openings()):
            if (not door.get("frame_cuts_skirting", False) or wall != side
                    or abs(plane - line) > 200 or abs(bottom - floor) > 1e-6 or top >= floor):
                continue
            width = door.get("frame_width", 170)
            if (isinstance(width, bool) or not isinstance(width, (int, float))
                    or not math.isfinite(width) or width <= 0):
                raise ValueError("door frame_width must be a finite positive number")
            lo -= width
            hi += width
            spans = [part for x, y in spans
                     for part in ((x, min(y, lo)), (max(x, hi), y)) if part[1] > part[0]]
        return spans

    def _level_floor(self):
        """The floor of the level the item being built stands on: an upper
        level's zones give theirs (`floor`), the ground level the room's."""
        level = getattr(self, "_level", 0)
        floors = [z["floor"] for z in self.zones if z.get("level", 0) == level and "floor" in z]
        return floors[0] if floors and level else self.floor

    def _wall_line(self, side, along=None):
        """Wall coordinate for a named side, from the zone that spans `along`
        (on the level of the item being built, when the room has two)."""
        candidates = []
        level = getattr(self, "_level", 0)
        zones = [z for z in self.zones if z.get("level", 0) == level] or self.zones
        for zone in zones:
            x0, z0, x1, z1 = zone["box"]
            if side in ("west", "east"):
                if along is None or z0 <= along <= z1:
                    candidates.append(x0 if side == "west" else x1)
            else:
                if along is None or x0 <= along <= x1:
                    candidates.append(z0 if side == "south" else z1)
        if not candidates:
            raise ValueError(f"no zone has a {side} wall at {along}")
        return min(candidates) if side in ("west", "south") else max(candidates)

    def _wall_point(self, side, at, line=None):
        """(x, y, z) on a wall: `at` is (y, coordinate along the wall); `line`
        names the wall's coordinate when the outermost wall is not the one."""
        y, along = at
        if line is None:
            line = self._wall_line(side, along)
        if side in ("west", "east"):
            return (line, y, along)
        return (along, y, line)

    def _wall_box(self, side, line, u0, u1, v0, v1, out0, out1, material, along=0):
        """Box on a wall: u along the wall, v heights, out = distance into the room."""
        d = SIDES[side]
        if side in ("west", "east"):
            xa, xb = sorted((line + d[0] * out0, line + d[0] * out1))
            self.mesh.box((xa, min(v0, v1), along + u0), (xb, max(v0, v1), along + u1), material)
        else:
            za, zb = sorted((line + d[2] * out0, line + d[2] * out1))
            self.mesh.box((along + u0, min(v0, v1), za), (along + u1, max(v0, v1), zb), material)

    def _globes(self, ch):
        cx, cz = ch["at"]
        r, phase, n = ch.get("radius", 650), ch.get("phase", 0.0), ch.get("globes", 4)
        return [(cx + r * math.cos(phase + k * math.tau / n), ch["y"], cz + r * math.sin(phase + k * math.tau / n)) for k in range(n)]

    def use(self, name):
        return self.palette.use(name)

    # Shell ---------------------------------------------------------------
    def shell(self):
        mesh, floor = self.mesh, self.floor
        shell = self.reading.get("shell", {})
        skirt = shell.get("skirting", 240)
        dado = shell.get("dado", 0)
        dado_material = self.use(shell.get("dado_material", "panel")) if dado else None
        rail = shell.get("chair_rail", False)
        trim = self.use(shell.get("trim", "wood"))
        skirt_mat = self.use(shell["skirting_material"]) if shell.get("skirting_material") else trim
        for zone in self.zones:
            self.mark(f"zone.{self.zones.index(zone)}", "floor")
            x0, z0, x1, z1 = zone["box"]
            # A zone of an upper level stands on its own `floor` (a gallery).
            floor = zone.get("floor", self.floor)
            group = zone.get("group", "floor")
            below = [cam["index"] for cam in self.cameras if cam["origin"][1] > floor]
            if below and "group" not in zone:
                group = f"floor_{self.zones.index(zone)}"
                self.auto_hides += [(c, group) for c in below]
            mesh.set_group(group)
            fm = self.use(zone.get("floor_material", shell.get("floor_material", "planks")))
            if zone.get("open_floor"):
                pass  # a void or stairwell: walls still stop at its edges, a slab or stair fills it
            elif zone.get("floor_along") == "z":
                mesh.rect((x0, floor, z0), (0, 0, 1), (1, 0, 0), z1 - z0, x1 - x0, fm, flip=True)
            else:
                mesh.rect((x0, floor, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0, fm)
            ceiling = zone.get("ceiling", shell.get("ceiling", -6000))
            # `open_ceiling`: its walls stop at `ceiling`, nothing closes it
            # (a lower level open to the level above over a void, or a yard
            # open to the sky: [shell] open_ceiling sets every zone's default).
            if ceiling is not None and not zone.get("open_ceiling", shell.get("open_ceiling", False)):
                group = zone.get("ceiling_group", "ceiling")
                above = self._cameras_above(zone, ceiling)
                if above and "ceiling_group" not in zone:
                    group = f"ceiling_{self.zones.index(zone)}"
                    self.auto_hides += [(c, group) for c in above]
                mesh.set_group(group)
                cm = self.use(zone.get("ceiling_material", shell.get("ceiling_material", "plaster")))
                if self.reading.get("static_paint") and zone.get("ceiling_art"):
                    # A painted ceiling panel: one picture rectified from the art.
                    # Seen at a grazing angle from cameras looking across the room:
                    # coarse art is still the ceiling's own picture.
                    cm = self._art_leaf((x0, ceiling, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0,
                                        dict(zone, mirror=False, min_density=0.004), zone.get("ceiling_material", "plaster"))
                if zone.get("domes"):
                    self._domed_ceiling(zone, ceiling, cm)
                else:
                    mesh.rect((x0, ceiling, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0, cm, flip=True)
        mesh.set_group("walls")
        wm_default = shell.get("wall_material", "plaster")
        for index, (side, fixed, a, b, zone) in enumerate(exposed_edges(self.zones)):
            self.mark(f"wall.{index}", f"wall-{side}")
            if side in zone.get("open_sides", ()):  # no wall on that side (machinery, drops)
                continue
            ceiling = zone.get("ceiling", shell.get("ceiling", -6000))
            wm = self.use(zone.get("wall_materials", {}).get(side, zone.get("wall_material", wm_default)))
            group = zone.get("wall_groups", {}).get(side, zone.get("wall_group"))
            behind = self._cameras_behind(side, fixed, a, b)
            if behind and not group:
                group = f"wall_{index}"
                self.auto_hides += [(c, group) for c in behind]
            if group:
                mesh.set_group(group)
            floor = zone.get("floor", self.floor)
            # Per-zone dado: `dado = 0` turns it off for a zone's walls,
            # `dado_material` changes its finish there.
            zdado = zone.get("dado", dado)
            if "dado_sides" in zone and side not in zone["dado_sides"]:
                zdado = 0     # a wainscot on some walls only; the others keep their skirting
            zdado_mat = self.use(zone["dado_material"]) if zone.get("dado_material") else dado_material
            if zdado and zdado_mat is None:
                zdado_mat = self.use("panel")
            cornice = zone.get("cornice", shell.get("cornice", 200 if skirt else 0))

            def wall(p0, p1, upto):
                """The wall from the floor up to `upto` (the ceiling, or a
                door's sill above the floor), with its dado, rail and skirting."""
                base = floor
                if zdado and floor - zdado > upto:
                    wall_rect(mesh, side, fixed, p0, p1, floor, floor - zdado, zdado_mat)
                    base = floor - zdado
                    panels = zone.get("dado_panels", shell.get("dado_panels"))
                    if panels:
                        raised_panels(mesh, side, fixed, p0, p1, floor - skirt - panels.get("margin", 90),
                                      floor - zdado + 80 + panels.get("margin", 90), panels, zdado_mat, self.use)
                    zrail = zone.get("chair_rail", rail)
                    if isinstance(zrail, list):
                        # A profiled rail, [[height, depth], ...] from its foot
                        # up, standing on the dado's top; depth 0 is a gap of
                        # bare wall (a band between a low trim and a top rail).
                        y = floor - zdado
                        for height, depth in zrail:
                            if depth > 0:
                                skirting_box(mesh, side, fixed, p0, p1, height, depth, trim, floor=y, raised=True)
                            y -= height
                    elif zrail:
                        skirting_box(mesh, side, fixed, p0, p1, 80, 40, trim, floor=floor - zdado + 80, raised=True)
                wall_rect(mesh, side, fixed, p0, p1, base, upto, wm)
                if skirt:
                    for s0, s1 in self._skirting_spans(side, fixed, p0, p1, floor):
                        skirting_box(mesh, side, fixed, s0, s1, skirt, 55, skirt_mat, floor)
                teeth = zone.get("dentils", shell.get("dentils"))
                if teeth:
                    for s0, s1 in self._skirting_spans(side, fixed, p0, p1, floor):
                        dentils(mesh, side, fixed, s0, s1, teeth, skirt_mat, floor)
            # Doors are openings: the wall goes round them (beside, above, and
            # below a door set higher than this wall's floor).
            holes = self._openings_on(side, fixed, a, b, floor, ceiling)
            # Strips between every opening's edges; in each, the wall runs up
            # between the openings stacked in it (a 2F door above a 1F door).
            cuts = sorted({a, b} | {u for h0, h1, _, _ in holes for u in (h0, h1)})
            for u0, u1 in zip(cuts, cuts[1:]):
                stacked = sorted(((bottom, top) for h0, h1, bottom, top in holes if h0 <= u0 and h1 >= u1),
                                 reverse=True)            # lowest (largest y) first
                level = floor
                for bottom, top in stacked:
                    if bottom < level - 10:
                        if level == floor:
                            wall(u0, u1, bottom)
                        else:
                            wall_rect(mesh, side, fixed, u0, u1, level, bottom, wm)
                    level = min(level, top)
                if ceiling is None or level > ceiling:
                    if level == floor:
                        wall(u0, u1, ceiling)
                    else:
                        wall_rect(mesh, side, fixed, u0, u1, level, ceiling, wm)
            # Cornice where the wall meets the ceiling (interiors: skirting set).
            if cornice and ceiling is not None:
                steps = zone.get("cornice_steps", shell.get("cornice_steps"))
                # A painted cornice need not be the trim's wood (ROOM1080: olive
                # paint over dark wood skirting).
                cm = zone.get("cornice_material", shell.get("cornice_material"))
                ctrim = self.use(cm) if cm else trim
                if steps:
                    # A stepped moulding, [[height, depth], ...] from its foot up:
                    # each step stands farther out, the top one meets the ceiling.
                    y = ceiling + cornice
                    for height, depth in steps:
                        skirting_box(mesh, side, fixed, a, b, height, depth, ctrim, floor=y, raised=True)
                        y -= height
                else:
                    skirting_box(mesh, side, fixed, a, b, cornice, 70, ctrim, floor=ceiling + cornice, raised=True)
            if group:
                mesh.set_group("walls")
        # Shaft walls of voids and wells: from the floor down to the level below.
        for zone in self.zones:
            if not zone.get("open_floor") or not zone.get("depth"):
                continue
            x0, z0, x1, z1 = zone["box"]
            depth = zone["depth"]
            sm = self.use(zone.get("shaft_material", zone.get("wall_material", wm_default)))
            mesh.set_group(zone.get("shaft_group", "walls"))
            for side, fixed, a, b in (("west", x0, z0, z1), ("east", x1, z0, z1),
                                      ("south", z0, x0, x1), ("north", z1, x0, x1)):
                wall_rect(mesh, side, fixed, a, b, depth, floor, sm)
        mesh.set_group(None)

        # Soffits between zones with different ceilings.
        for i, zone in enumerate(self.zones):
            ci = zone.get("ceiling", shell.get("ceiling", -6000))
            x0, z0, x1, z1 = zone["box"]
            for other in self.zones[i + 1:]:
                cj = other.get("ceiling", shell.get("ceiling", -6000))
                if ci == cj or other.get("level", 0) != zone.get("level", 0):
                    continue
                # An open lower ceiling is a wall-height limit, not a
                # ceiling edge: there is no soffit to close up to its neighbour.
                lower = zone if ci > cj else other
                if lower.get("open_ceiling", shell.get("open_ceiling", False)):
                    continue
                ox0, oz0, ox1, oz1 = other["box"]
                lo, hi = (ci, cj) if ci > cj else (cj, ci)  # lo is the lower ceiling (less negative)
                cm = self.use(shell.get("ceiling_material", "plaster"))
                if x1 == ox0 or x0 == ox1:
                    fixed = x1 if x1 == ox0 else x0
                    a, b = max(z0, oz0), min(z1, oz1)
                    if b > a:
                        side = "east" if (ci > cj) == (x1 == ox0) else "west"
                        wall_rect(mesh, side, fixed, a, b, lo, hi, cm, flip=True)
                if z1 == oz0 or z0 == oz1:
                    fixed = z1 if z1 == oz0 else z0
                    a, b = max(x0, ox0), min(x1, ox1)
                    if b > a:
                        side = "north" if (ci > cj) == (z1 == oz0) else "south"
                        wall_rect(mesh, side, fixed, a, b, lo, hi, cm, flip=True)
        mesh.set_group(None)

    # Kinds -----------------------------------------------------------------
    def doors(self):
        for index, d in enumerate(self.items("door")):
            side = d["wall"]
            a, b = d["span"]
            line = d.get("line", self._wall_line(side, (a + b) / 2))
            material = self.use(d.get("material", "door"))
            frame = self.use(d.get("frame", "wood"))
            profile = d.get("frame_profile")
            if profile is None and any(k in d for k in ("frame_jamb", "frame_head")):
                raise ValueError("door frame_jamb/frame_head require frame_profile")
            top = d.get("top", -3300)
            if d.get("art", self.reading.get("door_art", False)):
                material = self._door_art_leaf(index, d, side, line, a, b, top, material)
            group = d.get("group")
            behind = self._cameras_behind(side, line, a, b)
            if behind and not group:
                self.auto_hides += [(c, f"door_{index}") for c in behind]
            # Every closed leaf belongs to the physical shell. A camera-hide
            # alias is additional metadata, not the condition for collision.
            shell_group = f"door_{index}"
            self.mesh.set_group(shell_group + (f" {group}" if group and group != shell_group else ""))
            self._real_door(side, line, a, b, d.get("bottom", self._level_floor()), top, material, frame,
                            casing=d.get("frame_depth", 90), width=d.get("frame_width", 170),
                            recess=d.get("leaf_recess", 160), panels=d.get("leaf_panels"),
                            thickness=d.get("leaf_thickness"), cap=d.get("frame_cap", True),
                            head_height=d.get("frame_head_height"), profile=profile,
                            jamb_material=self.use(d["frame_jamb"]) if "frame_jamb" in d else frame,
                            head_material=self.use(d["frame_head"]) if "frame_head" in d else frame)
            if d.get("knob"):
                self._door_knobs(side, line, a, b, d.get("bottom", self._level_floor()), top,
                                 d.get("leaf_recess", 160), d["knob"])
            self.mesh.set_group(None)

    def _door_knobs(self, side, line, a, b, bottom, top, recess, knob):
        """Brass knobs on a leaf's room face (opt-in door `knob = {at = [[u, v], ...],
        material}`): u, v in the leaf's picture (u along it as painted, v down
        from its head), each a turned rose and a round knob standing off it."""
        d = SIDES[side]
        face = d[0] + d[2]
        plane = line - face * recess
        if side in ("south", "north"):
            origin, eu = ((b, bottom, plane), (-1, 0, 0)) if face > 0 else ((a, bottom, plane), (1, 0, 0))
        else:
            origin, eu = ((plane, bottom, a), (0, 0, 1)) if face > 0 else ((plane, bottom, b), (0, 0, -1))
        normal = (eu[1] * 0 - eu[2] * -1, eu[2] * 0 - eu[0] * 0, eu[0] * -1 - eu[1] * 0)   # eu x (0, -1, 0)
        lu, lv = b - a, bottom - top
        brass = self.use(knob.get("material", "brass"))
        for u, v in knob.get("at", [[0.08, 0.53]]):
            start = tuple(origin[k] + eu[k] * u * lu for k in range(3))
            start = (start[0], top + v * lv, start[2])
            furniture.axis_lathe(self.mesh, start, normal,
                                 [(52, 0), (52, 7), (40, 16), (16, 22), (13, 42), (26, 48), (38, 60), (40, 74),
                                  (32, 88), (16, 96)], brass, segments=16)

    def _real_door(self, side, line, a, b, bottom, top, material, frame, casing=90, recess=160, width=170,
                   panels=None, thickness=None, cap=True, head_height=None, profile=None,
                   jamb_material=None, head_material=None):
        """A door as it stands in the wall: its leaf `recess` behind the wall's
        face in an opening (the walls go round it), jambs and head lining the
        reveal, an architrave `width` wide standing `casing` proud of the wall
        on three sides with a moulded cap, and a threshold over the recess."""
        if (isinstance(width, bool) or not isinstance(width, (int, float))
                or not math.isfinite(width) or width <= 0):
            raise ValueError("door frame_width must be a finite positive number")
        if (isinstance(recess, bool) or not isinstance(recess, (int, float))
                or not math.isfinite(recess) or recess <= 0):
            raise ValueError("door leaf_recess must be a finite positive number")
        if not isinstance(cap, bool):
            raise ValueError("door frame_cap must be a boolean")
        if profile is not None and cap:
            raise ValueError("door frame_profile requires frame_cap=false")
        head = width if head_height is None else head_height
        if (isinstance(head, bool) or not isinstance(head, (int, float))
                or not math.isfinite(head) or head <= 0):
            raise ValueError("door frame_head_height must be a finite positive number")
        mesh = self.mesh
        d = SIDES[side]
        face = d[0] + d[2]                          # +1: the room is on the +axis side
        along_x = side in ("south", "north")
        leaf_plane = line - face * recess

        def at(u, y, w):                            # u along the wall, w across it
            return (u, y, w) if along_x else (w, y, u)
        # The leaf (UVs over the whole leaf, as room3d_door_art paints it).
        if along_x:
            origin, eu = ((b, bottom, leaf_plane), (-1, 0, 0)) if face > 0 else ((a, bottom, leaf_plane), (1, 0, 0))
        else:
            origin, eu = ((leaf_plane, bottom, a), (0, 0, 1)) if face > 0 else ((leaf_plane, bottom, b), (0, 0, -1))
        if panels is not None or thickness is not None:
            if not material.startswith("doorart."):
                raise ValueError("leaf_panels/leaf_thickness require door_art = true")
            from room3d_door_leaf import emit_closed_leaf
            emit_closed_leaf(mesh, origin, eu, (0, -1, 0), b-a, bottom-top, material,
                             [] if panels is None else panels, 80 if thickness is None else thickness)
        else:
            mesh.rect(origin, eu, (0, -1, 0), b - a, bottom - top, material)
        # Reveal: jambs facing into the opening, the head facing down.
        mid = (line + leaf_plane) / 2
        for u, out in ((a, a - 50), (b, b + 50)):
            mesh.poly_away([at(u, bottom, line), at(u, bottom, leaf_plane), at(u, top, leaf_plane), at(u, top, line)],
                           frame, at(out, (bottom + top) / 2, mid))
        mesh.poly_away([at(a, top, line), at(b, top, line), at(b, top, leaf_plane), at(a, top, leaf_plane)],
                       frame, at((a + b) / 2, top - 50, mid))
        # Threshold over the recess's floor, a step proud of the wall.
        w0, w1 = sorted((leaf_plane, line + face * 40))
        lo, hi = (at(a, bottom - 30, w0), at(b, bottom, w1)) if along_x else (at(a, bottom - 30, w0), at(b, bottom, w1))
        mesh.box(tuple(min(p, q) for p, q in zip(lo, hi)), tuple(max(p, q) for p, q in zip(lo, hi)), frame, omit=("bottom",))
        # Architrave: two stiles, a head, a cap; their backs lie on the wall.
        if profile is not None:
            from room3d_door_frame import emit_profiled_frame
            emit_profiled_frame(mesh, side, line, a, b, bottom, top, width, head, casing,
                                profile, jamb_material or frame, head_material or frame)
            return
        back = side
        c0, c1 = sorted((line, line + face * casing))
        k0, k1 = sorted((line, line + face * (casing + 40)))

        def block(u0, u1, y0, y1, w0, w1, omit=()):
            p, q = at(u0, y0, w0), at(u1, y1, w1)
            mesh.box(tuple(min(m, n) for m, n in zip(p, q)), tuple(max(m, n) for m, n in zip(p, q)), frame,
                     omit=(back,) + omit)
        block(a - width, a, top - head, bottom, c0, c1, ("bottom",))
        block(b, b + width, top - head, bottom, c0, c1, ("bottom",))
        block(a - width, b + width, top - head, top, c0, c1)
        if cap:
            block(a - width - 50, b + width + 50, top - head - 70, top - head, k0, k1)

    def _wall_art(self, side, line, a, b, bottom, top, spec, tint_of):
        """A `flatart` material for a flat thing on a wall (a painting's
        canvas, a tapestry), its leaf from (a, bottom) along the wall and up."""
        eu = (0, 0, 1) if side in ("west", "east") else (1, 0, 0)
        origin = (line, bottom, a) if side in ("west", "east") else (a, bottom, line)
        return self._art_leaf(origin, eu, (0, -1, 0), b - a, bottom - top, dict(spec, mirror=False), tint_of)

    def _level_material(self, level):
        """The material a [[level]] moves: named, or the leaf showing its `picture`."""
        if "picture" not in level:
            return level["material"]
        for leaf in self.door_leaves:
            if leaf.get("picture") == level["picture"]:
                return leaf["material"]
        raise ValueError(f"level: no leaf shows the picture {level['picture']!r}")

    def _art_leaf(self, origin, eu, ev, lu, lv, spec, tint_of):
        """A `flatart.N` material whose faces all take UVs from one leaf frame
        (origin, eu, ev, lu, lv), painted from the art by room3d_door_art."""
        name = f"flatart.{len(self.door_leaves)}"
        family = tint_of.split(".")[0]
        tint_ = self.palette.tints.get(tint_of, self.palette.tints.get(family))
        if tint_ is None and family in FAMILIES:
            tint_ = FAMILIES[family][1]
        if tint_ is not None:
            self.palette.tints[name] = tint_
        self.use(name)
        opacity = self.palette.opacities.get(tint_of, self.palette.opacities.get(family))
        if opacity is not None:
            self.palette.spec[name]["opacity"] = opacity
        if spec.get("art_alpha"):
            # The existing runtime alpha path requires MTL dissolve < 1;
            # the actual per-pixel coverage comes from the leaf PNG.
            self.palette.spec[name]["opacity"] = 0.999
        surface = self.palette.surfaces.get(tint_of, self.palette.surfaces.get(family))
        if surface is not None:
            self.palette.spec[name]["surface"] = surface
        self.palette.spec[name].update(emissive=True, sampler="linear", leaf=(origin, eu, ev, lu, lv))
        light = spec.get("art_light")
        if light is not None and light is not False:
            # Opt-in: a picture that carries the wall's own texture (cracks,
            # a stencil, a poster over the wall) is lit like the wall round
            # it (`true`: at the room's static gain, as the static tiles are;
            # a number: at that brightness) instead of emissive.
            if light is not True and (isinstance(light, bool) or not isinstance(light, (int, float))
                                      or not math.isfinite(light) or light <= 0):
                raise ValueError("art_light must be true or a finite positive brightness")
            self.palette.spec[name].pop("emissive", None)
            self.palette.spec[name]["static_light"] = self.palette.static_gain if light is True else float(light)
        self.door_leaves.append(dict(material=name, map=self.palette.spec[name]["map"], origin=origin, eu=eu,
                                     ev=ev, lu=lu, lv=lv, art_room=spec.get("art_room"),
                                     art_dy=spec.get("art_dy", 0), double=False, mirror=spec.get("mirror", True),
                                     min_density=spec.get("min_density"), art_camera=spec.get("art_camera"),
                                     margin=spec.get("art_margin", 400), occlusion=spec.get("art_occlusion", True),
                                     art_exclusive=spec.get("art_exclusive", False), gain=spec.get("art_gain", 1),
                                     preserve_light=spec.get("art_preserve_light"),
                                     repairs=spec.get("art_repairs", []), picture=spec.get("picture"),
                                     picture_mirror=spec.get("picture_mirror", False),
                                     alpha_mask=spec.get("art_alpha"),
                                     alpha_feather=spec.get("art_alpha_feather", 12.0)))
        return name

    def _art_faces(self, lo, hi, faces, spec, tint_of):
        """Pictures from the art on the named faces of the box lo..hi (an
        item box's front and lid), each a `flatart` leaf standing 2 off the
        face so it covers the face it replaces."""
        (x0, y0, z0), (x1, y1, z1) = lo, hi
        e, up = 2.0, (0, -1, 0)
        frames = {
            "north": ((x1, y1, z1 + e), (-1, 0, 0), up, x1 - x0, y1 - y0),
            "south": ((x0, y1, z0 - e), (1, 0, 0), up, x1 - x0, y1 - y0),
            "east": ((x1 + e, y1, z0), (0, 0, 1), up, z1 - z0, y1 - y0),
            "west": ((x0 - e, y1, z1), (0, 0, -1), up, z1 - z0, y1 - y0),
            "top": ((x0, y0 - e, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0),
        }
        for face in faces:
            origin, eu, ev, lu, lv = frames[face]
            key = spec.get("art_share")
            shared = getattr(self, "_shared_art", {}).get((key, face)) if key else None
            if shared:
                # The same picture as an earlier face of this key (one clean
                # view of a set of identical things: every placemat painted
                # from the one a camera sees well), stretched over this face
                # by its own leaf frame.
                name = f"{shared}.{len(self._shared_art_uses)}"
                self._shared_art_uses.append(name)
                if self.palette.tints.get(shared) is not None:
                    self.palette.tints[name] = self.palette.tints[shared]
                if spec.get("art_turn") and face == "top":
                    # The same picture turned half round (a placemat at the
                    # table's other side faces its own chair).
                    origin, eu, ev = (x1, y0 - e, z1), (-1, 0, 0), (0, 0, -1)
                self.palette.spec[name] = dict(self.palette.spec[shared], leaf=(origin, eu, ev, lu, lv))
            else:
                name = self._art_leaf(origin, eu, ev, lu, lv, dict(spec, mirror=False), tint_of)
                if key:
                    if not hasattr(self, "_shared_art"):
                        self._shared_art, self._shared_art_uses = {}, []
                    self._shared_art[(key, face)] = name
            self.mesh.rect(origin, eu, ev, lu, lv, name)

    def _door_art_leaf(self, index, d, side, line, a, b, top, material):
        """A `doorart.N` material for door `index`, tinted like its own
        material (the fallback), and the leaf's rectangle as door()/
        _door_on_x_wall emit it, for room3d_door_art to paint from the art."""
        name = f"doorart.{index}"
        family = material.split(".")[0]
        tint_ = self.palette.tints.get(material, self.palette.tints.get(family))
        if tint_ is None and family in FAMILIES:
            tint_ = FAMILIES[family][1]
        if tint_ is not None:
            self.palette.tints[name] = tint_
        self.use(name)
        if self.reading.get("door_light"):
            # Opt-in: the leaf lit like the room (its panels, mouldings and
            # the lamps' pools shade it), at this brightness over the art's.
            self.palette.spec[name].pop("emissive", None)
            self.palette.spec[name]["static_light"] = self.reading["door_light"]
        else:
            self.palette.spec[name]["emissive"] = True      # the art is lit already
        self.palette.spec[name]["sampler"] = "linear"
        floor = d.get("bottom", self._level_floor())
        if self.reading.get("stretch_x") or self.reading.get("shift_x"):
            # Painted where the cameras saw the door: its wall line before the widening.
            undo = stretch_function(self.reading.get("stretch_x", []), inverse=True, shifts=self.reading.get("shift_x", []))
            if side in ("west", "east"):
                line = undo(line)
        depth = d.get("art_depth", 140)
        if (isinstance(depth, bool) or not isinstance(depth, (int, float))
                or not math.isfinite(depth)):
            raise ValueError("art_depth must be a finite number")
        if side in ("south", "north"):
            face = +1 if side == "south" else -1
            inner = line + face * depth      # default: in front of architrave; negative: recessed
            origin, eu = ((b, floor, inner), (-1, 0, 0)) if face > 0 else ((a, floor, inner), (1, 0, 0))
        else:
            face = 1 if side == "west" else -1
            inner = line + face * depth
            origin, eu = ((inner, floor, a), (0, 0, 1)) if face > 0 else ((inner, floor, b), (0, 0, -1))
        self.door_leaves.append(dict(material=name, map=self.palette.spec[name]["map"], origin=origin, eu=eu,
                                     ev=(0, -1, 0), lu=b - a, lv=floor - top,
                                     art_room=d.get("art_room"), art_dy=d.get("art_dy", 0),
                                     art_from=_art_from(d.get("art_from")),
                                     margin=d.get("art_margin", 400), leaf_crop=d.get("art_leaf"),
                                     art_camera=d.get("art_camera"), rebuild_below=d.get("art_rebuild_below"),
                                     art_exclusive=d.get("art_exclusive", False), occlusion=d.get("art_occlusion", True)))
        if isinstance(d.get("art_from"), dict):
            target = self.door_leaves[-1]
            source = self._sample_door(d["art_from"])
            self.door_leaves[-1] = dict(source, material=name, map=target["map"], art_from=None)
        self.door_leaves[-1]["gain"] = d.get("art_gain", 1)
        self.door_leaves[-1]["repairs"] = d.get("art_repairs", self.door_leaves[-1].get("repairs", []))
        self.door_leaves[-1]["preserve_light"] = d.get("art_preserve_light", self.door_leaves[-1].get("preserve_light"))
        if d.get("art_picture"):
            # A generated leaf from the texture library (a door redrawn from
            # its art at 2K x 4K, its black lower half and photographed seams
            # gone), mapped once over the leaf.
            self.door_leaves[-1]["picture"] = d["art_picture"]
            self.door_leaves[-1]["picture_mirror"] = d.get("picture_mirror", False)
        return name

    def _sample_door(self, spec):
        """Sample the original HD art at another reading's door, without
        rebuilding/installing that room or depending on its output textures."""
        room, index = spec.get("room"), spec.get("door")
        fields = {"span", "top", "bottom"}
        if (not {"room", "door"} <= set(spec) or set(spec) - {"room", "door"} - fields
                or not isinstance(room, str)
                or not re.fullmatch(r"ROOM[1-7][0-9A-F]{2}[01]", room)
                or not isinstance(index, int) or isinstance(index, bool) or index < 0):
            raise ValueError("art_from sampling needs { room = 'ROOMxxxx', door = N }")
        overrides = {k: spec[k] for k in fields if k in spec}
        for key, value in overrides.items():
            values = value if key == "span" and isinstance(value, list) else [value]
            if (key == "span" and len(values) != 2
                    or any(not isinstance(v, (float, int)) or isinstance(v, bool)
                           or not math.isfinite(v) for v in values)):
                raise ValueError(f"art_from: invalid source {key}")
            if key == "span" and values[0] >= values[1]:
                raise ValueError("art_from: invalid source span")
        cache_key = (room, index, repr(overrides))
        cached = getattr(self, "_door_sources", {})
        if cache_key not in cached:
            reading = load_reading(ROOT / "room3d" / "readings" / f"{room}.toml", stretch=False)
            if index >= len(reading.get("door", [])):
                raise ValueError(f"{room}: no source door {index}")
            # The image shows the original geometry. Do not undo a widening
            # again when constructing this already-unwidened sample frame.
            for key in ("stretch_x", "shift_x", "stretched"):
                reading.pop(key, None)
            reading["door_art"] = True
            for door in reading.get("door", []):
                door["art"] = True
                door.pop("art_from", None)  # sample the original, not a borrowing chain
            reading["door"][index].update(overrides)
            rdt = self.rdt_path.parents[1] / f"Stage{room[4]}" / f"{room}.RDT"
            donor = Builder(reading, rdt)
            donor.build()
            cached[cache_key] = donor
            self._door_sources = cached
        donor = cached[cache_key]
        leaf = next((l for l in donor.door_leaves if l["material"] == f"doorart.{index}"), None)
        if leaf is None:
            raise ValueError(f"{room}: no source door {index}")
        return dict(leaf, art_room=leaf.get("art_room") or room, source_mesh_lines=donor.mesh.lines)

    def _door_on_x_wall(self, side, line, z0, z1, top, material, frame, floor):
        mesh = self.mesh
        d = 1 if side == "west" else -1
        inner = line + d * 70
        if d > 0:
            mesh.rect((inner, floor, z0), (0, 0, 1), (0, -1, 0), z1 - z0, floor - top, material)
        else:
            mesh.rect((inner, floor, z1), (0, 0, -1), (0, -1, 0), z1 - z0, floor - top, material)
        xa, xb = (line, line + 110) if d > 0 else (line - 110, line)
        for za in (z0 - 90, z1):
            mesh.box((xa, top - 110, za), (xb, floor, za + 90), frame, omit=("bottom", "west" if d > 0 else "east"))
        mesh.box((xa, top - 110, z0 - 90), (xb, top, z1 + 90), frame, omit=("west" if d > 0 else "east",))

    def windows(self):
        mesh = self.mesh
        for w in self.items("window"):
            side, kind = w["wall"], w.get("kind", "arch")
            along = w["at"]
            line = w.get("line", self._wall_line(side, along))
            d = SIDES[side]
            if kind == "recessed_arch":
                from room3d_recessed_window import build
                build(self, w)
                continue
            stone = self.use(w.get("frame", "stone"))
            if kind == "fanlight":
                glass = self.use(w.get("glass", "fanlight"))
                r, sill = w["radius"], w["sill"]
                z = line + d[2] * 60
                n = 16
                if self.reading.get("static_paint") and w.get("art"):
                    # The half disc, tracery and all, one picture from the art.
                    origin = (along + r, sill, z) if d[2] > 0 else (along - r, sill, z)
                    eu = (-1, 0, 0) if d[2] > 0 else (1, 0, 0)
                    glass = self._art_leaf(origin, eu, (0, -1, 0), 2 * r, r, dict(w, mirror=False), "fanlight")
                arc = [(along + r * math.cos(t * math.pi / n), sill - r * math.sin(t * math.pi / n), z) for t in range(n + 1)]
                mesh.poly(list(reversed(arc)) if d[2] > 0 else arc, glass)
                mesh.box((along - r - 380, sill, min(line, z)), (along + r + 380, sill + 300, max(line, z) + 200), stone)
                arch_ring(mesh, along, sill, r, r + 380, line, z + d[2] * 40, stone)
            elif kind == "fan":  # 10B-style round arched window drawn in one texture
                glass = self.use("window_fan")
                r, sill = w["radius"], w["sill"]
                if side in ("north", "south"):
                    z = line + d[2] * 40
                    origin = (along - r - 150, sill, z) if d[2] < 0 else (along + r + 150, sill, z)
                    eu = (1, 0, 0) if d[2] < 0 else (-1, 0, 0)
                    mesh.rect(origin, eu, (0, -1, 0), 2 * r + 300, r + 150, glass)
                    mesh.box((along - r - 150, sill, min(line, z) - 50), (along + r + 150, sill + 90, max(line, z)), self.use("wood"))
            elif kind == "rect" and w.get("recess"):
                # Set into the wall's thickness: the wall is cut round the
                # opening (_openings), reveals line it, and the sash (frame,
                # mullions, transom, glass) stands at the back; a sill board
                # projects into the room under it.
                glass = self.use(w.get("glass", "glass"))
                frame = self.use(w.get("frame", "wood"))
                reveal = self.use(w.get("reveal", w.get("frame", "wood")))
                half, sill, height = w.get("half", 1200), w["sill"], w.get("height", 2400)
                top, depth, t = sill - height, w["recess"], 30
                self._wall_box(side, line, -half - t, -half, top - t, sill + t, -depth, 0, reveal, along=along)
                self._wall_box(side, line, half, half + t, top - t, sill + t, -depth, 0, reveal, along=along)
                self._wall_box(side, line, -half, half, top - t, top, -depth, 0, reveal, along=along)
                self._wall_box(side, line, -half, half, sill, sill + t, -depth, 0, reveal, along=along)
                if w.get("sill_board", True):     # false: a bare hatch (ROOM1170's)
                    self._wall_box(side, line, -half - 90, half + 90, sill, sill + 70, -depth + t, 150, frame, along=along)
                back = -depth + 60
                if self.reading.get("static_paint") and w.get("art"):
                    # The glass and what shows through it, one picture from the art.
                    glass = self._wall_art(side, line + (d[0] + d[2]) * (back - 20), along - half, along + half,
                                           sill, top, w, w.get("glass", "glass"))
                wall_rect(mesh, side, line + (d[0] + d[2]) * (back - 20), along - half, along + half, sill, top, glass)
                bar = w.get("bar", 90)
                for u0, u1 in ((-half, -half + bar), (half - bar, half)):
                    self._wall_box(side, line, u0, u1, top, sill, back, back + 80, frame, along=along)
                self._wall_box(side, line, -half, half, top, top + bar, back, back + 80, frame, along=along)
                self._wall_box(side, line, -half, half, sill - bar, sill, back, back + 80, frame, along=along)
                panes = w.get("panes", 3)
                for k in range(1, panes):
                    u = -half + 2 * half * k / panes
                    self._wall_box(side, line, u - 30, u + 30, top, sill, back, back + 60, frame, along=along)
                if w.get("transom"):
                    self._wall_box(side, line, -half, half, w["transom"] - 30, w["transom"] + 30, back, back + 60, frame, along=along)
            elif kind == "rect":  # square-headed window with mullions and a deep frame
                glass = self.use(w.get("glass", "glass"))
                frame = self.use(w.get("frame", "wood"))
                half, sill, height = w.get("half", 1200), w["sill"], w.get("height", 2400)
                top = sill - height
                wall_rect(mesh, side, line + (d[0] + d[2]) * 30, along - half, along + half, sill, top, glass)
                bar = w.get("bar", 110)
                deep = w.get("frame_depth", 160)          # how far the casing stands into the room
                self._wall_box(side, line, -half - bar, half + bar, top - bar, top, 0, deep, frame, along=along)
                self._wall_box(side, line, -half - bar - 60, half + bar + 60, sill, sill + 140, 0, deep + 100, frame, along=along)
                for u in (-half - bar, half):
                    self._wall_box(side, line, u, u + bar, top, sill, 0, deep, frame, along=along)
                panes = w.get("panes", 3)
                for k in range(1, panes):
                    u = -half + 2 * half * k / panes
                    self._wall_box(side, line, u - 40, u + 40, top, sill, 0, 90, frame, along=along)
                if w.get("transom"):
                    self._wall_box(side, line, -half, half, w["transom"] - 40, w["transom"] + 40, 0, 90, frame, along=along)
            else:  # tall arched window (glass: any material, e.g. "night" for a dark arch)
                glass = self.use(w.get("glass", "glass"))
                half, sill, height = w.get("half", 1200), w["sill"], w.get("height", 4200)
                top = sill - height
                z = line + d[2] * 50 if side in ("north", "south") else None
                if side in ("north", "south"):
                    origin = (along + half, sill, z) if d[2] < 0 else (along - half, sill, z)
                    eu = (-1, 0, 0) if d[2] < 0 else (1, 0, 0)
                    if self.reading.get("static_paint") and w.get("art"):
                        # Static paint: the whole window, one picture from the art.
                        glass = self._art_leaf(origin, eu, (0, -1, 0), 2 * half, height, w, "glass")
                    mesh.rect(origin, eu, (0, -1, 0), 2 * half, height - half, glass)
                    n = 10
                    arch = [(along + half * math.cos(math.pi * t / n), top + half - half * math.sin(math.pi * t / n), z) for t in range(n + 1)]
                    mesh.poly(list(reversed(arch)) if d[2] < 0 else arch, glass)
                    for xa in (along - half - 160, along + half):
                        mesh.box((xa, top + half, min(line, z) - 90), (xa + 160, sill, max(line, z)), stone)
                    arch_ring(mesh, along, top + half, half, half + 160, line, z + d[2] * 90, stone, segments=n, closed=True)
                    mesh.box((along - half - 260, sill, min(line, z) - 170), (along + half + 260, sill + 180, max(line, z)), stone)
                elif w.get("arched"):
                    # The north/south head on a west/east wall: built with x and z
                    # swapped (poly_away and box keep their facing).
                    x = line + d[0] * 50
                    origin = (x, sill, along - half) if d[0] > 0 else (x, sill, along + half)
                    eu = (0, 0, 1) if d[0] > 0 else (0, 0, -1)
                    if self.reading.get("static_paint") and w.get("art"):
                        glass = self._art_leaf(origin, eu, (0, -1, 0), 2 * half, height, w, "glass")
                    if w.get("pointed"):
                        self._pointed_side_window(w, side, line, along, half, sill, height, x, d, glass, stone)
                        continue
                    mesh.rect(origin, eu, (0, -1, 0), 2 * half, height - half, glass)
                    n = 10
                    arch = [(x, top + half - half * math.sin(math.pi * t / n), along + half * math.cos(math.pi * t / n))
                            for t in range(n + 1)]
                    mesh.poly_away(arch, glass, (x - d[0] * 50, top + half - half / 2, along))
                    swapped = _SwapXZ(mesh)
                    for za in (along - half - 160, along + half):
                        swapped.box((za, top + half, min(line, x) - 90), (za + 160, sill, max(line, x) + 90), stone)
                    arch_ring(swapped, along, top + half, half, half + 160, line, x + d[0] * 90, stone, segments=n, closed=True)
                    swapped.box((along - half - 260, sill, min(line, x) - 170), (along + half + 260, sill + 180, max(line, x) + 170),
                                stone)
                else:
                    x = line + d[0] * 40
                    origin = (x, sill, along - half) if d[0] > 0 else (x, sill, along + half)
                    eu = (0, 0, 1) if d[0] > 0 else (0, 0, -1)
                    mesh.rect(origin, eu, (0, -1, 0), 2 * half, height, glass)
                    for za in (along - half - 120, along + half):
                        mesh.box((min(line, x) - 100, top - 120, za), (max(line, x) + 100, sill, za + 120), stone)

    def _pointed_side_window(self, w, side, line, along, half, sill, height, x, d, glass, casing):
        """A pointed arched window on a west/east wall (ROOM1040's lounge):
        the glass under a two-centred head (`pointed` = the arcs' radius over
        the half-span, 1.4 a little sharper than equilateral's 2), the casing
        `casing_width` wide round it on two jambs and a sill, and with
        `glazing = {rows, bar, depth}` modelled bars in front of the glass: a
        centre mullion, transoms dividing the straight part in `rows`, and a
        Y of two bars from the springing to the head."""
        mesh, n = self.mesh, 16
        radius = half * w["pointed"]
        rise = math.sqrt(radius ** 2 - (radius - half) ** 2)
        spring = sill - height + rise
        cw = w.get("casing_width", 160)
        curve = pointed_curve(along, spring, half, radius, n)
        mesh.poly_away([(x, sill, along + half)] + [(x, y, z) for z, y in curve] + [(x, sill, along - half)], glass,
                       (x - d[0] * 50, spring, along))
        swapped = _SwapXZ(mesh)
        for za in (along - half - cw, along + half):
            swapped.box((za, spring, min(line, x) - 90), (za + cw, sill, max(line, x) + 90), casing)
        pointed_ring(swapped, along, spring, half, radius, cw, line, x + d[0] * 90, casing, segments=n)
        swapped.box((along - half - cw - 100, sill, min(line, x) - 170), (along + half + cw + 100, sill + 180, max(line, x) + 170),
                    casing)
        g = w.get("glazing")
        if not g:
            return
        bar, depth = g.get("bar", 44), g.get("depth", 50)
        bx = x + d[0] * (depth / 2 + 4)

        def bar_box(z0, z1, y0, y1):
            mesh.box((bx - depth / 2, y0, z0), (bx + depth / 2, y1, z1), casing)
        bar_box(along - bar / 2, along + bar / 2, spring, sill)                  # centre mullion
        rows = g.get("rows", 4)
        for k in range(1, rows + 1):                                            # transoms, the top one at the springing
            y = sill - (sill - spring) * k / rows
            bar_box(along - half, along + half, y - bar / 2, y + bar / 2)
        # The Y: two bars from the mullion's head out to the arch.
        for sgn in (-1, 1):
            tip = min(curve, key=lambda p: abs(p[0] - (along + sgn * half * 0.62)))
            furniture.polyline_tube(mesh, [(bx, spring, along), (bx, (spring + tip[1]) / 2 - 60, along + sgn * half * 0.35),
                                           (bx, tip[1], tip[0])], bar / 2, casing, segments=6)

    def _paper_leaf(self, foot, head, width, paper):
        """A typewriter's sheet: a closed leaf six thick from `foot` (its
        lower left corner, in the roller) up to `head`, `width` along +x.
        Two coincident opposite-winding quads fought in two-sided draws
        (white stippling, Codex #519)."""
        foot, head = np.array(foot, float), np.array(head, float)
        rise = np.linalg.norm(head - foot)
        furniture.prism(self.mesh, [(0, 0), (width, 0), (width, rise), (0, rise)],
                        tuple(foot), (1, 0, 0), tuple((head - foot) / rise), 6, paper)

    def paintings(self):
        for p in self.items("painting"):
            side = p["wall"]
            a, b = p["span"]
            top, bottom = p["y"]
            line = p.get("line", self._wall_line(side, (a + b) / 2))
            d = SIDES[side]
            self.mesh.set_group(p.get("group"))
            canvas = self.use(p.get("material", "painting"))
            frame = self.use(p.get("frame", "brass"))
            tilted = bool(p.get("lean") or p.get("rotate") or "frame_bar" in p)
            if self.reading.get("static_paint") and p.get("art", True) and not tilted:
                # The leaf lies on the canvas, 70 in front of the wall.
                canvas = self._wall_art(side, line + (d[0] + d[2]) * 70, a, b, bottom, top, p,
                                        p.get("material", "painting"))
            if tilted:
                self._leaning_painting(side, line, a, b, top, bottom, p.get("lean", 0), canvas, frame, p)
            elif p.get("oval"):
                self._oval_painting(side, line, a, b, top, bottom, canvas, frame, p)
            elif side in ("west", "east"):
                x = line + d[0] * 70
                origin = (x, bottom, a) if d[0] > 0 else (x, bottom, b)
                eu = (0, 0, 1) if d[0] > 0 else (0, 0, -1)
                self.mesh.rect(origin, eu, (0, -1, 0), b - a, bottom - top, canvas)
                xa, xb = (line, line + 110) if d[0] > 0 else (line - 110, line)
                for za, zb in ((a - 110, a), (b, b + 110)):
                    self.mesh.box((xa, top - 110, za), (xb, bottom + 110, zb), frame)
                for ya, yb in ((top - 110, top), (bottom, bottom + 110)):
                    self.mesh.box((xa, ya, a - 110), (xb, yb, b + 110), frame)
            else:
                z = line + d[2] * 70
                origin = (b, bottom, z) if d[2] > 0 else (a, bottom, z)
                eu = (-1, 0, 0) if d[2] > 0 else (1, 0, 0)
                self.mesh.rect(origin, eu, (0, -1, 0), b - a, bottom - top, canvas)
                za, zb = (line, line + 110) if d[2] > 0 else (line - 110, line)
                for xa, xb in ((a - 110, a), (b, b + 110)):
                    self.mesh.box((xa, top - 110, za), (xb, bottom + 110, zb), frame)
                for ya, yb in ((top - 110, top), (bottom, bottom + 110)):
                    self.mesh.box((a - 110, ya, za), (b + 110, yb, zb), frame)
            self.mesh.set_group(None)

    def _domed_ceiling(self, zone, ceiling, plate):
        """A zone's ceiling with oval domes recessed into it (ROOM1170's
        gallery, `domes = [{at, radii, rise, material, rim, rim_material}]`):
        the plate in `plate`, cut round each oval in columns along x; in each
        hole a half-ellipsoid `rise` deep in `material` (its UVs from that
        material's exemplar frame, so one picture covers it), and a moulded
        ring `rim` thick round its edge."""
        mesh = self.mesh
        x0, z0, x1, z1 = zone["box"]
        domes = []
        for d in zone["domes"]:
            (cx, cz), (rx, rz) = d["at"], d["radii"]
            rise = d.get("rise", 800)
            if not (x0 < cx - rx and cx + rx < x1 and z0 < cz - rz and cz + rz < z1) or min(rx, rz, rise) <= 0:
                raise ValueError("a dome needs positive radii and rise and must lie inside its zone")
            domes.append((cx, cz, rx, rz, rise, d))
        domes.sort(key=lambda d: d[0])
        for k in range(1, len(domes)):
            if domes[k - 1][0] + domes[k - 1][2] >= domes[k][0] - domes[k][2]:
                raise ValueError("domes must not overlap along x")
        cell = self.mesh.cell
        above = lambda x, z: (x, ceiling - 1000, z)   # faces turn away from above: down

        def strip(xa, xb, za_a, za_b, zb_a, zb_b):
            """The plate between z = za(x) and zb(x), linear from xa to xb,
            cut every `cell` along z."""
            n = max(1, math.ceil(max(zb_a - za_a, zb_b - za_b) / cell))
            for i in range(n):
                f0, f1 = i / n, (i + 1) / n
                q = [(xa, ceiling, za_a + (zb_a - za_a) * f0), (xb, ceiling, za_b + (zb_b - za_b) * f0),
                     (xb, ceiling, za_b + (zb_b - za_b) * f1), (xa, ceiling, za_a + (zb_a - za_a) * f1)]
                if q[0][2] < q[3][2] - 1e-6 or q[1][2] < q[2][2] - 1e-6:
                    mesh.poly_away(q, plate, above((xa + xb) / 2, (q[0][2] + q[3][2]) / 2))

        cursor = x0
        for cx, cz, rx, rz, rise, d in domes:
            if cx - rx > cursor:
                mesh.rect((cursor, ceiling, z0), (1, 0, 0), (0, 0, 1), cx - rx - cursor, z1 - z0, plate, flip=True)
            segments = d.get("segments", 48)
            half = lambda x: rz * math.sqrt(max(0.0, 1 - ((x - cx) / rx) ** 2))
            cols = [cx - rx + 2 * rx * (1 - math.cos(math.pi * i / (segments // 2))) / 2 for i in range(segments // 2 + 1)]
            for xa, xb in zip(cols, cols[1:]):
                ha, hb = half(xa), half(xb)
                strip(xa, xb, z0, z0, cz - ha, cz - hb)
                strip(xa, xb, cz + ha, cz + hb, z1, z1)
            cursor = cx + rx
            # The dome: rings from the rim up to its crown, facing down.
            material = self.use(d.get("material", "plaster"))
            rings = d.get("rings", 8)
            ring = []
            for k in range(rings):
                phi = math.pi / 2 * k / rings
                r, y = math.cos(phi), ceiling - rise * math.sin(phi)
                ring.append([(cx + rx * r * math.cos(t), y, cz + rz * r * math.sin(t))
                             for t in (j * math.tau / segments for j in range(segments))])
            ring.append([(cx, ceiling - rise, cz)] * segments)    # the crown

            def beyond(face):
                """A point past the face, in the ceiling's mass: the face turns
                away from it, towards the room under the dome."""
                c = [sum(p[i] for p in face) / len(face) for i in range(3)]
                return (2 * c[0] - cx, 2 * c[1] - ceiling, 2 * c[2] - cz)
            for k in range(rings):
                for j in range(segments):
                    jj = (j + 1) % segments
                    face = [ring[k][j], ring[k][jj], ring[k + 1][jj]] + ([ring[k + 1][j]] if k < rings - 1 else [])
                    mesh.poly_away(face, material, beyond(face))
            rim = d.get("rim", 0)
            if rim:
                # The moulding: a closed elliptical tube round the hole, half
                # below the plate, swept as one ring (no joints).
                rm = self.use(d.get("rim_material", "brass"))
                sides = 8
                centres = [(cx + (rx + rim / 2) * math.cos(t), ceiling + rim / 4, cz + (rz + rim / 2) * math.sin(t))
                           for t in (j * math.tau / segments for j in range(segments))]
                sections = []
                for (px, py, pz), t in zip(centres, (j * math.tau / segments for j in range(segments))):
                    nx, nz = math.cos(t) / rx, math.sin(t) / rz
                    nl = math.hypot(nx, nz)
                    nx, nz = nx / nl, nz / nl
                    sections.append([(px + nx * rim / 2 * math.cos(a), py + rim / 2 * math.sin(a), pz + nz * rim / 2 * math.cos(a))
                                     for a in (i * math.tau / sides for i in range(sides))])
                for j in range(segments):
                    jj = (j + 1) % segments
                    for i in range(sides):
                        ii = (i + 1) % sides
                        mesh.poly_away([sections[j][i], sections[jj][i], sections[jj][ii], sections[j][ii]], rm,
                                       tuple((centres[j][k] + centres[jj][k]) / 2 for k in range(3)))
        if x1 > cursor:
            mesh.rect((cursor, ceiling, z0), (1, 0, 0), (0, 0, 1), x1 - cursor, z1 - z0, plate, flip=True)

    def _oval_painting(self, side, line, a, b, top, bottom, canvas, frame, spec):
        """An oval portrait (`oval = true`): the canvas an ellipse filling
        the span 70 off the wall (its picture, gilt frame and all, from the
        art), and a moulded oval ring of `frame` round it standing out of
        the wall to the canvas's face."""
        d = SIDES[side]
        n = (d[0], 0.0, d[2])
        cu, cy = (a + b) / 2, (top + bottom) / 2
        ru, ry = (b - a) / 2, (bottom - top) / 2
        segments = spec.get("segments", 32)

        def P(u, y, out):
            if side in ("west", "east"):
                return (line + n[0] * out, y, u)
            return (u, y, line + n[2] * out)
        rim = [P(cu + ru * math.cos(t), cy + ry * math.sin(t), 70)
               for t in (k * math.tau / segments for k in range(segments))]
        self.mesh.poly_away(rim, canvas, P(cu, cy, 0))
        # The ring: an elliptical tube along the canvas's edge, half sunk
        # into it, and a backing board behind the canvas so it is closed.
        ring = [P(cu + (ru + 25) * math.cos(t), cy + (ry + 25) * math.sin(t), 55)
                for t in (k * math.tau / segments for k in range(segments + 1))]
        furniture.polyline_tube(self.mesh, ring, 45, frame, segments=8)
        back = [P(cu + ru * math.cos(t), cy + ry * math.sin(t), 2)
                for t in (k * math.tau / segments for k in range(segments))]
        self.mesh.poly_away(back, frame, P(cu, cy, 70))
        for i in range(segments):
            j = (i + 1) % segments
            self.mesh.poly_away([rim[i], rim[j], back[j], back[i]], frame, P(cu, cy, 36))

    def _oriented_box(self, origin, eu, ev, en, lu, lv, ln, material):
        """A box spanned by orthonormal eu, ev, en from `origin`, faces outward."""
        corner = [origin[k] + eu[k] * lu + ev[k] * lv + en[k] * ln for k in range(3)]
        for start, a, b, la, lb, out in (
                (origin, eu, ev, lu, lv, [-x for x in en]), (origin, eu, en, lu, ln, [-x for x in ev]),
                (origin, ev, en, lv, ln, [-x for x in eu])):
            far = [corner[k] - a[k] * la - b[k] * lb for k in range(3)]
            for o, outward in ((start, out), (far, [-x for x in out])):
                normal = cross(a, b)
                flip = sum(normal[k] * outward[k] for k in range(3)) < 0
                self.mesh.rect(tuple(o), tuple(a), tuple(b), la, lb, material, flip)

    def _leaning_painting(self, side, line, a, b, top, bottom, lean, canvas, frame, spec=None):
        """A painting hung forward on its cord: the bottom 70 off the wall,
        the top `lean` further into the room (the gallery's tilted frames).
        `rotate` turns it in the wall's plane round its centre (degrees,
        anticlockwise as seen from the room: ROOM1170's crooked frames);
        `frame_bar` is the frame's width (110)."""
        d = SIDES[side]
        n = (d[0], 0.0, d[2])
        if side in ("west", "east"):
            eu = (0.0, 0.0, 1.0) if d[0] > 0 else (0.0, 0.0, -1.0)
            start = (line + d[0] * 70, bottom, a if d[0] > 0 else b)
        else:
            eu = (-1.0, 0.0, 0.0) if d[2] > 0 else (1.0, 0.0, 0.0)
            start = (b if d[2] > 0 else a, bottom, line + d[2] * 70)
        height = bottom - top
        length = math.hypot(height, lean)
        ev = (n[0] * lean / length, -height / length, n[2] * lean / length)
        en = cross(eu, ev)
        width = b - a
        turn = math.radians((spec or {}).get("rotate", 0))
        if turn:
            c, s_ = math.cos(turn), math.sin(turn)
            centre = [start[k] + eu[k] * width / 2 + ev[k] * length / 2 for k in range(3)]
            eu, ev = (tuple(c * eu[k] + s_ * ev[k] for k in range(3)),
                      tuple(-s_ * eu[k] + c * ev[k] for k in range(3)))
            start = tuple(centre[k] - eu[k] * width / 2 - ev[k] * length / 2 for k in range(3))
        if self.reading.get("static_paint") and (spec or {}).get("art", True):
            # The canvas is tilted, so its picture must be cut on this plane,
            # not the wall behind it. Keep the same frame for its baked UVs.
            canvas = self._art_leaf(start, eu, ev, width, length, spec or {}, canvas)
        self.mesh.rect(start, eu, ev, width, length, canvas)
        bar, back, front = (spec or {}).get("frame_bar", 110), 70, 40

        def at(u, v, w):
            return tuple(start[k] + eu[k] * u + ev[k] * v + en[k] * w for k in range(3))
        for u0, v0, lu, lv in ((-bar, -bar, bar, length + 2 * bar), (width, -bar, bar, length + 2 * bar),
                               (0, -bar, width, bar), (0, length, width, bar)):
            self._oriented_box(at(u0, v0, -back), eu, ev, en, lu, lv, back + front, frame)

    def sconces(self):
        mesh = self.mesh
        brass, glow = self.use("brass"), self.use("glow")
        for s in self.items("sconce"):
            glow = self.use(s.get("glass", "glow"))
            x, y, z = self._wall_point(s["wall"], s["at"], s.get("line"))
            dx, dz = SIDES[s["wall"]][0], SIDES[s["wall"]][2]
            if s.get("style") == "swan":
                furniture.swan_lamp(mesh, (x, y, z), (dx, dz), self.use, glass=s.get("glass", "shade"))
                continue
            if s.get("style") == "twin_bell":
                furniture.twin_bell_lamp(mesh, (x, y, z), (dx, dz), self.use, glass=s.get("glass", "shade"),
                                         metal=s.get("material", "brass"))
                continue
            if s.get("style") == "twin_globe":
                # Two opal globes on bowed brass arms from a turned rosette (the
                # hall's gallery lamps; room3d_details).
                details.emit_twin_globe_lamp(mesh, (x, y, z), (float(dx), float(dz)), self.use,
                                             glass=s.get("glass", "glow"), metal=s.get("metal", "brass"),
                                             scale=s.get("scale", 1.0))
                continue
            if s.get("style") == "bare_candles":
                # Original tiger-alcove fixture: bare wax candles, no shade.
                if (isinstance(s.get("candles", 3), bool) or not isinstance(s.get("candles", 3), int)
                        or s.get("candles", 3) not in (1, 3)):
                    raise ValueError("bare_candles requires one or three candles")
                wax, wick = self.use(s.get("wax", "paper")), self.use(s.get("wick", "iron"))
                mesh.tube((x, y, z), (x + dx * 24, y, z + dz * 24), 100, brass, segments=16)
                hub = (x + dx * 110, y + 120, z + dz * 110)
                mesh.tube((x + dx * 24, y + 80, z + dz * 24), hub, 24, brass, segments=16)
                for side in ((-1, 0, 1) if s.get("candles", 3) == 3 else (0,)):
                    ax, az = x + dx * 300 - dz * side * 240, z + dz * 300 + dx * side * 240
                    cup_y = y - (120 if side == 0 else 0)
                    elbow = (ax, y + 120, az)
                    mesh.tube(hub, elbow, 18, brass, segments=16)
                    mesh.tube(elbow, (ax, cup_y + 10, az), 18, brass, segments=16)
                    mesh.lathe(ax, az, [(20, cup_y + 25), (58, cup_y - 5),
                               (58, cup_y - 25), (22, cup_y - 30)], brass, segments=16)
                    mesh.cylinder(ax, az, 20, cup_y - 180, cup_y - 30, wax, segments=16)
                    mesh.cylinder(ax, az, 4, cup_y - 200, cup_y - 175, wick, segments=16)
                    mesh.sphere((ax, cup_y - 220, az), 18, glow,
                                rings=8, segments=16, stretch=1.5, precision=2)
                continue
            candles = s.get("candles", 3)
            # "brass.lamp" and "paper.lamp": a material named *.lamp casts no
            # shadow of its own lamp on the wall behind it (Room3D.cpp).
            brass, wax = self.use(s.get("metal", "brass")), self.use(s.get("wax", "paper"))
            # Brass backplate on the wall, an arm from it to each candle cup
            # (the arms connect: a cup never floats), a candle in each cup
            # and a turned tulip glass shade over it, all closed.
            mesh.box((x + min(0, dx * 50) - 70 * abs(dz), y - 260, z + min(0, dz * 50) - 70 * abs(dx)),
                     (x + max(0, dx * 50) + 70 * abs(dz), y + 260, z + max(0, dz * 50) + 70 * abs(dx)), brass)
            hub = (x + dx * 110, y + 120, z + dz * 110)
            mesh.tube((x + dx * 40, hub[1], z + dz * 40), hub, 40, brass, segments=8)
            offsets = (-1, 0, 1) if candles == 3 else (0,)
            for side in offsets:
                ax, az = x + dx * 300 - dz * side * 240, z + dz * 300 + dx * side * 240
                cup_y = y - (120 if side == 0 else 0)
                elbow = (ax, y + 120, az) if side else (x + dx * 300, y + 120, z + dz * 300)
                mesh.tube(hub, elbow, 22, brass, segments=6)
                mesh.tube(elbow, (ax, cup_y + 10, az), 22, brass, segments=6)
                mesh.lathe(ax, az, [(28, cup_y + 40), (70, cup_y - 10), (70, cup_y - 40), (20, cup_y - 40)], brass, segments=10)
                mesh.cylinder(ax, az, 22, cup_y - 180, cup_y - 40, wax, segments=8)
                mesh.lathe(ax, az, [(40, cup_y - 60), (95, cup_y - 130), (105, cup_y - 220), (80, cup_y - 300), (55, cup_y - 320)],
                           glow, segments=10)
        for lamp in self.items("wall_lamp"):
            x, y, z = self._wall_point(lamp["wall"], lamp["at"], lamp.get("line"))
            dx, dz = SIDES[lamp["wall"]][0], SIDES[lamp["wall"]][2]
            if lamp.get("style") == "half_dome":
                # A small hood over a recessed glass bead, set into the wall
                # rather than mounted on the long arm of the gas-globe style.
                # The wall clips the rear of the closed dome naturally.
                scale = lamp.get("scale", 1.0)
                cx, cz = x + dx * 115 * scale, z + dz * 115 * scale
                hood = self.use(lamp.get("material", "iron"))
                glass = self.use(lamp.get("glass", "glass_dark"))
                mesh.lathe(cx, cz, [(0, y - 130 * scale), (60 * scale, y - 118 * scale),
                                    (125 * scale, y - 72 * scale), (165 * scale, y - 5 * scale),
                                    (165 * scale, y + 20 * scale), (0, y + 20 * scale)],
                           hood, segments=24)
                mesh.sphere((cx + dx * 105 * scale, y + 26 * scale,
                             cz + dz * 105 * scale), 44 * scale, glass,
                            rings=8, segments=16, stretch=(1.3, 0.45, 0.85))
                continue
            if lamp.get("style") == "gas_globe":
                # An opal globe sitting upright in a cup on a swan-neck arm
                # (room3d_furniture.globe_lamp; "globe" hangs one from a scroll).
                furniture.globe_lamp(mesh, (x, y, z), (dx, dz), self.use, glass=lamp.get("glass", "glow"),
                                     metal=lamp.get("material", "brass"), scale=lamp.get("scale", 1.0))
                continue
            if lamp.get("style") in ("bell", "globe"):
                furniture.bell_lamp(mesh, (x, y, z), (dx, dz), self.use, glass=lamp.get("glass", "shade"),
                                    arm=lamp.get("arm", "iron"), shape=lamp["style"])
                continue
            if lamp.get("style") == "lantern":
                furniture.hurricane_lantern(mesh, (x, y, z), (dx, dz), self.use, glass=lamp.get("glass", "glow"),
                                            metal=lamp.get("arm", "iron"))
                continue
            if lamp.get("style") == "tulip":
                furniture.tulip_lamp(mesh, (x, y, z), (dx, dz), self.use, glass=lamp.get("glass", "glow"))
                continue
            if lamp.get("style") == "globe":
                furniture.globe_lamp(mesh, (x, y, z), (dx, dz), self.use, glass=lamp.get("glass", "glow"))
                continue
            iron = self.use("iron")
            mesh.box((x + min(0, dx * 110) - 100 * abs(dz), y - 60, z + min(0, dz * 110) - 100 * abs(dx)),
                     (x + max(0, dx * 110) + 100 * abs(dz), y + 60, z + max(0, dz * 110) + 100 * abs(dx)), iron)
            ax, az = x + dx * 260, z + dz * 260
            mesh.cylinder(ax, az, 160, y - 20, y + 120, iron, segments=10, caps=False)
            mesh.cylinder(ax, az, 160, y - 20, y, iron, segments=10)
            mesh.sphere((ax, y + 60, az), 95, glow, rings=4, segments=8)

    def chandeliers(self):
        mesh = self.mesh
        iron, brass, glow = self.use("iron"), self.use("brass"), self.use("glow")
        for ch in self.items("chandelier"):
            cx, cz = ch["at"]
            ceiling = ch["ceiling"]
            gy = ch["y"]
            if ch.get("style") == "candle":
                furniture.candle_chandelier(mesh, ch, self.use)
                continue
            if ch.get("style") == "globes":
                furniture.globe_chandelier(mesh, ch, self.use)
                continue
            if ch.get("style") == "petal":
                furniture.petal_chandelier(mesh, ch, self.use)
                continue
            # Port addition: a fixture may have its own orb material/density.
            # Defaults retain the old mesh bytes; this never changes the rig.
            globe_name = ch.get("globe_material", "glow")
            globe_rings = ch.get("globe_rings", 6)
            globe_segments = ch.get("globe_segments", 10)
            if not isinstance(globe_name, str) or not globe_name:
                raise ValueError("globe_material must name a room material")
            for key, value, minimum, maximum in (("globe_rings", globe_rings, 2, 128),
                                                  ("globe_segments", globe_segments, 3, 256)):
                if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                    raise ValueError(f"{key} must be an integer in {minimum}..{maximum}")
            globe_material = self.use(globe_name)
            globe_uv = ch.get("globe_uv")
            if globe_uv not in (None, "angular"):
                raise ValueError("globe_uv must be angular or absent")
            if ch.get("style") == "orb":
                # A source orb has no invented ceiling hub or arms. The
                # independent _lights_from_kinds path retains the exact rig.
                for gx, _, gz in self._globes(ch):
                    mesh.sphere((gx, gy, gz), ch.get("globe_radius", 230), globe_material,
                                rings=globe_rings, segments=globe_segments, uv=globe_uv)
                continue
            mesh.cylinder(cx, cz, 22, ceiling, gy - 700, iron, segments=6, caps=False)
            mesh.cylinder(cx, cz, 180, ceiling, ceiling + 60, iron, segments=10)
            hub_top, hub_bottom = gy - 700, gy - 420
            mesh.cylinder(cx, cz, 120, hub_top, hub_bottom, iron, segments=8)
            mesh.sphere((cx, hub_bottom + 90, cz), 110, brass, rings=4, segments=8)
            for gx, _, gz in self._globes(ch):
                ax, az = gx - cx, gz - cz
                for i in range(5):
                    f0, f1 = i / 5, (i + 1) / 5
                    drop0 = 260 * math.sin(math.pi * f0) - 120 * f0
                    drop1 = 260 * math.sin(math.pi * f1) - 120 * f1
                    a = (cx + ax * f0, hub_bottom - 60 + drop0, cz + az * f0)
                    b = (cx + ax * f1, hub_bottom - 60 + drop1, cz + az * f1)
                    mesh.box((min(a[0], b[0]) - 18, min(a[1], b[1]) - 18, min(a[2], b[2]) - 18),
                             (max(a[0], b[0]) + 18, max(a[1], b[1]) + 18, max(a[2], b[2]) + 18), iron)
                mesh.cylinder(gx, gz, 70, gy + 180, gy + 300, brass, segments=8)
                mesh.sphere((gx, gy, gz), ch.get("globe_radius", 230), globe_material,
                            rings=globe_rings, segments=globe_segments, uv=globe_uv)

    def column(self, x, z, top, base=None, radius=520, material="stone", square=False,
               pedestal=None, capital="tuscan", recess=None):
        """A closed column from `base` (floor by default) to `top`.

        Round columns are turned (one closed lathe): a torus and fillet base,
        a shaft with a slight entasis, an astragal, and a capital (`tuscan`:
        an echinus; `bell`: a flared bell for the Corinthian columns the art
        paints the leaves on), under a square abacus. A square plinth stands
        under it, or a `pedestal` = {height, size} (a dado-high square block,
        as under the hall's two great columns). `square` = true gives a plain
        square shaft, "pier" a plinth, square shaft and moulded capital."""
        stone = self.use(material)
        mesh = self.mesh
        base = self._level_floor() if base is None else base
        if square == "pier":
            mesh.box((x - radius - 180, base - 300, z - radius - 180), (x + radius + 180, base, z + radius + 180), stone, omit=("bottom",))
            mesh.box((x - radius, top + 450, z - radius), (x + radius, base - 300, z + radius), stone)
            mesh.box((x - radius - 60, top + 300, z - radius - 60), (x + radius + 60, top + 450, z + radius + 60), stone)
            mesh.box((x - radius - 120, top, z - radius - 120), (x + radius + 120, top + 300, z + radius + 120), stone)
            return
        if square:
            mesh.box((x - radius, top, z - radius), (x + radius, base, z + radius), stone)
            return
        foot = base
        if pedestal and pedestal.get("round"):
            # A turned drum (the 1F left stairs' wooden column foot): a plinth
            # ring, the drum, a moulded cap ring, in its own material.
            drum = self.use(pedestal.get("material", material))
            size = pedestal.get("size", 2 * radius + 300) / 2
            height = pedestal.get("height", 1100)
            mesh.lathe(x, z, [(size + 70, foot), (size + 70, foot - 120), (size, foot - 160), (size, foot - height + 140),
                              (size + 50, foot - height + 100), (size + 50, foot - height + 40), (size - 40, foot - height)],
                       drum, segments=24)
            foot = foot - height
        elif pedestal:
            size = pedestal.get("size", 2 * radius + 600) / 2
            height = pedestal.get("height", 1400)
            mesh.box((x - size - 80, foot - 220, z - size - 80), (x + size + 80, foot, z + size + 80), stone, omit=("bottom",))
            mesh.box((x - size, foot - height + 160, z - size), (x + size, foot - 220, z + size), stone)
            mesh.box((x - size - 80, foot - height, z - size - 80), (x + size + 80, foot - height + 160, z + size + 80), stone)
            if pedestal.get("panelled"):
                furniture.raised_panels(mesh, x, z, size, foot - height + 260, foot - 320, stone,
                                        margin=min(140, size * 0.15), bar=45, depth=22)
            foot = foot - height
        else:
            mesh.box((x - radius - 180, foot - 300, z - radius - 180), (x + radius + 180, foot, z + radius + 180), stone, omit=("bottom",))
            foot = foot - 300
        r = radius
        neck = r * 0.88
        abacus = {"tuscan": 160, "corinthian": 300}.get(capital, 220)
        cap_h = {"tuscan": 300, "corinthian": 760}.get(capital, 900)
        shaft_top = top + abacus + cap_h + 60
        profile = [(r + 120, foot), (r + 150, foot - 70), (r + 120, foot - 150), (r + 40, foot - 170), (r, foot - 230)]
        mid = (foot - 230 + shaft_top) / 2
        profile += [(r * 1.01, foot - 230 + (mid - foot + 230) * 0.35), (r * 0.96, mid), (neck, shaft_top)]
        profile += [(neck + 45, shaft_top), (neck + 45, shaft_top - 60), (neck, shaft_top - 60)]
        if capital == "tuscan":
            profile += [(neck, top + abacus + cap_h * 0.8), (r + 110, top + abacus)]
        elif capital == "corinthian":
            # A slender bell under the leaves, which give it its flare: its
            # own lathe, in the `recess` material (a darker stone, so the
            # leaves read against it as the art's carving does).
            bell = [(neck + 10, top + abacus + cap_h * 0.95), (neck + 50, top + abacus + cap_h * 0.5),
                    (neck + 140, top + abacus + 30)]
            mesh.lathe(x, z, [(neck, shaft_top - 60)] + bell + [(neck + 140, top + abacus)],
                       self.use(recess) if recess else stone, segments=24)
        else:
            bell = [(neck + 10, top + abacus + cap_h * 0.85), (neck + 120, top + abacus + cap_h * 0.45),
                    (r + 200, top + abacus + 40)]
            profile += bell + [(r + 200, top + abacus)]
        mesh.lathe(x, z, profile, stone, segments=24)
        half = (r + 170) if capital == "tuscan" else (r + 260)
        if capital == "corinthian":
            # A deep moulded abacus flaring up in three steps (camera 2).
            for inset, y0, y1 in ((0, top, top + 110), (60, top + 110, top + 200), (130, top + 200, top + abacus)):
                mesh.box((x - half + inset, y0, z - half + inset), (x + half - inset, y1, z + half - inset), stone)
        else:
            mesh.box((x - half, top, z - half), (x + half, top + abacus, z + half), stone)
        if capital == "corinthian":
            furniture.corinthian_leaves(mesh, x, z, [(neck, shaft_top - 60)] + bell, top, abacus, half, stone)

    def arcade_bay(self, axis, line, a, b, spring, top, thickness=300, segments=16, material="stone"):
        """One arch between springers at `a` and `b` along the arcade: a solid
        block from the springing line to `top` with the round arch cut out of
        it (both faces, the intrados, the top and the two end faces)."""
        stone = self.use(material)
        mesh = self.mesh
        radius, centre = (b - a) / 2, (a + b) / 2
        rise = min(radius, spring - top - 120)
        arc = [(centre - radius * math.cos(t * math.pi / segments), spring - rise * math.sin(t * math.pi / segments))
               for t in range(segments + 1)]
        lo, hi = line - thickness / 2, line + thickness / 2

        def at(s_, y, off):
            return (off, y, s_) if axis == "z" else (s_, y, off)
        for off in (lo, hi):
            for (s0, y0), (s1, y1) in zip(arc, arc[1:]):
                pts = [at(s0, y0, off), at(s1, y1, off), at(s1, top, off), at(s0, top, off)]
                mesh.poly_away(pts, stone, at((s0 + s1) / 2, (y0 + y1 + 2 * top) / 4, line))
        for (s0, y0), (s1, y1) in zip(arc, arc[1:]):
            mesh.poly_away([at(s0, y0, lo), at(s0, y0, hi), at(s1, y1, hi), at(s1, y1, lo)], stone,
                           at((s0 + s1) / 2, min(y0, y1) - 60, line))
        mesh.poly_away([at(a, top, lo), at(b, top, lo), at(b, top, hi), at(a, top, hi)], stone,
                       at(centre, top + 60, line))
        for end, inward in ((a, a + 60), (b, b - 60)):
            mesh.poly_away([at(end, spring, lo), at(end, spring, hi), at(end, top, hi), at(end, top, lo)], stone,
                           at(inward, (spring + top) / 2, line))

    def _sloped_wall(self, axis, line, thick, a, b, bottom, top_a, top_b, material):
        """A closed wall block along the arcade from a to b, `thick` deep, from
        `bottom` up to a top sloping from top_a (at a) to top_b (at b)."""
        lo, hi = line - thick / 2, line + thick / 2

        def at(s_, y, off):
            return (off, y, s_) if axis == "z" else (s_, y, off)
        inside = at((a + b) / 2, (bottom + (top_a + top_b) / 2) / 2, line)
        mesh = self.mesh
        for off in (lo, hi):
            mesh.poly_away([at(a, bottom, off), at(b, bottom, off), at(b, top_b, off), at(a, top_a, off)], material, inside)
        mesh.poly_away([at(a, top_a, lo), at(b, top_b, lo), at(b, top_b, hi), at(a, top_a, hi)], material, inside)
        mesh.poly_away([at(a, bottom, lo), at(a, top_a, lo), at(a, top_a, hi), at(a, bottom, hi)], material, inside)
        mesh.poly_away([at(b, bottom, lo), at(b, top_b, lo), at(b, top_b, hi), at(b, bottom, hi)], material, inside)

    def arcades(self):
        mesh = self.mesh
        for index, arc in enumerate(self.items("arcade")):
            label = f"arcade.{index}"
            # `material` for the arcade's stone; `base` for columns standing on
            # a gallery or ledge rather than the floor.
            stone = self.use(arc.get("material", "stone"))
            axis, line = arc["axis"], arc["line"]
            cols = arc["columns"]
            spring, top, r = arc.get("spring", -3500), arc["top"], arc.get("radius", 520)
            mesh.set_group(arc.get("group", "gallery"))
            thick = arc.get("thickness", 300)
            pedestals = arc.get("pedestals", {})
            for k, c in enumerate(cols):
                # The audit's column kind is round.  A deliberately square
                # arcade pier must not be measured as a four-sided cylinder.
                self.mark(f"{label}.column{k}", "pier" if arc.get("square") else "column")
                ped = pedestals.get(str(c)) if isinstance(pedestals, dict) else None
                ped = ped or arc.get("pedestal")      # every column on a pedestal (the hall's)
                # A great column on a pedestal may rise past the springing to
                # carry the gallery itself (`top`), the arches meeting its shaft.
                col_top = ped.get("top", spring) if ped else spring
                self.column(*((line, c) if axis == "z" else (c, line)), col_top, base=arc.get("base"),
                            radius=ped.get("radius", r) if ped else r,
                            material=arc.get("material", "stone"), square=arc.get("square", False),
                            pedestal=ped, capital=arc.get("capital", "tuscan") if not ped else ped.get("capital", "bell"))
                if col_top != spring:
                    continue
                # The springer block over the capital, between the arches.
                if axis == "z":
                    mesh.box((line - thick / 2, top, c - r), (line + thick / 2, spring, c + r), stone)
                else:
                    mesh.box((c - r, top, line - thick / 2), (c + r, spring, line + thick / 2), stone)
            ends = arc.get("ends")
            bays = [tuple(b) for b in arc.get("bays", [])]
            if not bays:
                if ends and ends[0] is not None:
                    bays.append((ends[0], cols[0] - r))
                bays += [(p + r, q - r) for p, q in zip(cols, cols[1:])]
                if ends and ends[1] is not None:
                    bays.append((cols[-1] + r, ends[1]))
            for k, (a, b) in enumerate(bays):
                self.mark(f"{label}.arch{k}", "arch")
                if b - a > 2 * r:
                    self.arcade_bay(axis, line, a, b, spring, top, arc.get("thickness", 300), material=arc.get("material", "stone"))
            # Solid stone between the arch tops and the gallery above them.
            frieze = arc.get("frieze")
            spans = []
            if "frieze_spans" in arc:
                # An arcaded wall: the wall over the arches and the piers between
                # them, each span [a, b, height] up to its own height (a gallery's
                # underside, a stair's side), from the springing over the piers.
                # [a, b, level_a, level_b] slopes from one to the other (under a
                # stair's side, its top following the flight).
                for span in arc["frieze_spans"]:
                    a, b, level = span[0], span[1], span[2]
                    if len(span) > 3:
                        self.mark(f"{label}.frieze{len(spans)}", "frieze")
                        self._sloped_wall(axis, line, thick, a, b, top, span[2], span[3], stone)
                    else:
                        spans.append((a, b, level, top))
                    for p, q in zip([s for _, s in bays], [s for s, _ in bays[1:]]):
                        lo, hi = max(a, p), min(b, q)
                        if hi > lo:
                            spans.append((lo, hi, top, spring))
            elif frieze is not None and frieze < top:
                # Over each run of arches and columns only: a gap in the
                # arcade (a stair well) stays open.
                runs = []
                for a, b in sorted(list(bays) + [(c - r, c + r) for c in cols]):
                    if runs and a <= runs[-1][1] + 50:
                        runs[-1][1] = max(runs[-1][1], b)
                    else:
                        runs.append([a, b])
                spans = [(a, b, frieze, top) for a, b in runs]
            for k, (a, b, upper, lower) in enumerate(spans):
                if upper >= lower:
                    continue
                self.mark(f"{label}.frieze{k}", "frieze")
                if axis == "z":
                    mesh.box((line - thick / 2, upper, a), (line + thick / 2, lower, b), stone)
                else:
                    mesh.box((a, upper, line - thick / 2), (b, lower, line + thick / 2), stone)
            # Pilasters: square piers from the floor to the arcade top where
            # an arcade ends against a wall or a gallery edge.
            for k, pil in enumerate(arc.get("pilasters", [])):
                # A square pier (600 along the arcade, up to 600 deep) with a
                # capital, where an arcade ends against a wall, a gallery edge
                # or the stair's side: a thin slab here read as a cardboard pillar.
                # An entry may be {at, material} (a pier of the stair's wood).
                spec = pil if isinstance(pil, dict) else {"at": pil}
                pil = spec["at"]
                stone = self.use(spec.get("material", arc.get("material", "stone")))
                self.mark(f"{label}.pilaster{k}", "pilaster")
                depth = min(thick, 600) / 2
                for half, y0, y1 in ((300, top + 300, self.floor), (360, top, top + 300)):
                    d = depth + (half - 300)
                    if axis == "z":
                        mesh.box((line - d, y0, pil - half), (line + d, y1, pil + half), stone,
                                 omit=("bottom",) if y1 == self.floor else ())
                    else:
                        mesh.box((pil - half, y0, line - d), (pil + half, y1, line + d), stone,
                                 omit=("bottom",) if y1 == self.floor else ())
            mesh.set_group(None)
        for col in self.items("column"):
            mesh.set_group(col.get("group"))
            self.column(col["at"][0], col["at"][1], col.get("top", -3500), col.get("base"), col.get("radius", 520),
                        col.get("material", "stone"), col.get("square", False), col.get("pedestal"),
                        col.get("capital", "tuscan"), col.get("recess"))
            mesh.set_group(None)

    def slabs(self):
        """Galleries and landings: a floor plate at a height with edges and rails."""
        mesh = self.mesh
        for s in self.items("slab"):
            x0, z0, x1, z1 = s["box"]
            top, thick = s["top"], s.get("thickness", 400)
            mesh.set_group(s.get("group", "gallery"))
            mesh.rect((x0, top, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0, self.use(s.get("top_material", "planks")))
            mesh.rect((x0, top + thick, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0, self.use(s.get("bottom_material", "plaster")), flip=True)
            edge = self.use(s.get("edge_material", "stone"))
            for side in s.get("edges", []):
                fixed = {"west": x0, "east": x1, "south": z0, "north": z1}[side]
                a, b = (z0, z1) if side in ("west", "east") else (x0, x1)
                # edge faces outward: away from the slab
                outward = {"west": "east", "east": "west", "south": "north", "north": "south"}[side]
                wall_rect(mesh, outward, fixed, a, b, top + thick, top, edge)
            for band in s.get("edge_band", []):
                side, width = band["side"], band.get("width", 450)
                mat = self.use(band.get("material", "stone"))
                if side == "west":
                    mesh.rect((x0, top - 8, z0), (1, 0, 0), (0, 0, 1), width, z1 - z0, mat)
                elif side == "east":
                    mesh.rect((x1 - width, top - 8, z0), (1, 0, 0), (0, 0, 1), width, z1 - z0, mat)
                elif side == "south":
                    mesh.rect((x0, top - 8, z0), (1, 0, 0), (0, 0, 1), x1 - x0, width, mat)
                else:
                    mesh.rect((x0, top - 8, z1 - width), (1, 0, 0), (0, 0, 1), x1 - x0, width, mat)
            for rail in s.get("rails", []):
                side = rail["side"]
                inset = rail.get("inset", 90)
                a, b = rail.get("span", (z0, z1) if side in ("west", "east") else (x0, x1))
                pad = rail.get("pad", 100)
                if side == "west":
                    start, end = (x0 + inset, top, a + pad), (x0 + inset, top, b - pad)
                elif side == "east":
                    start, end = (x1 - inset, top, a + pad), (x1 - inset, top, b - pad)
                elif side == "south":
                    start, end = (a + pad, top, z0 + inset), (b - pad, top, z0 + inset)
                else:
                    start, end = (a + pad, top, z1 - inset), (b - pad, top, z1 - inset)
                balustrade(mesh, start, end, height=rail.get("height", 950), spacing=rail.get("spacing", 420),
                           newels=tuple(rail.get("newels", (True, True))), material=self.use(rail.get("material", "wood")),
                           style=rail.get("baluster"))
            mesh.set_group(None)

    def _flight(self, st):
        """A flight along its climb: (foot, head, base, top, steps), the first
        two on the axis it climbs."""
        lo, hi = st["z"] if st.get("direction", "north") in ("north", "south") else st["x"]
        foot, head = (lo, hi) if st.get("direction", "north") in ("north", "east") else (hi, lo)
        return foot, head, st.get("base", self.floor), st["top"], st.get("steps", 20)

    def _next_flight(self, st, side, up=True):
        """The flight that carries on from this one's head (or, not `up`, ends
        at its foot) with a rail on the same side: one flight built in pieces."""
        across = "x" if st.get("direction", "north") in ("north", "south") else "z"
        foot, head, base, top, _ = self._flight(st)
        for other in self.items("stair"):
            if other is st or other.get("direction", "north") != st.get("direction", "north") or other[across] != st[across]:
                continue
            ofoot, ohead, obase, otop, _ = self._flight(other)
            meets = (abs(ofoot - head) < 2 and abs(obase - top) < 2) if up else (abs(ohead - foot) < 2 and abs(otop - base) < 2)
            if meets:
                for rail in other.get("rails", []):
                    if rail["side"] == side:
                        return other, rail
        return None

    def _tread_dress(self, st, s0, s1, t, b):
        """What makes a step read as one: `nosing`, the tread's lip that far
        over its riser, and `rod`, the brass bar holding the carpet in the
        corner between riser and tread (in that material)."""
        direction, runner = st.get("direction", "north"), st.get("runner")
        north_south = direction in ("north", "south")
        a, c = st["x"] if north_south else st["z"]
        front, out = (s0, -1) if direction in ("north", "east") else (s1, 1)

        def bar(near, far, top, bottom, lo, hi, material):
            u0, u1 = sorted((front + out * near, front + out * far))
            if north_south:
                self.mesh.box((lo, top, u0), (hi, bottom, u1), material)
            else:
                self.mesh.box((u0, top, lo), (u1, bottom, hi), material)
        lip = st.get("nosing")
        if lip:
            tread = self.use(st.get("tread_material", "stone"))
            spans = [(a, c, tread)] if not runner else [
                (a, runner[0], tread), (runner[0], runner[1], self.use(st.get("runner_material", "runner"))), (runner[1], c, tread)]
            for lo, hi, material in spans:
                bar(0, lip, t, t + 45, lo, hi, material)
        if st.get("rod"):
            lo, hi = (runner[0] - 60, runner[1] + 60) if runner else (a + 200, c - 200)
            bar(2, 24, b - 34, b - 12, lo, hi, self.use(st["rod"]))

    def _stair_rail(self, st, rail):
        """A rail along one side of a flight (south/north side of an east/west
        one, west/east side of a north/south one), on the line of the noses
        from newel to newel; flights that run on carry one rail."""
        side = rail["side"]
        if self._next_flight(st, side, up=False):
            return                                    # part of the rail that starts lower down
        chain = [(st, rail)]
        while self._next_flight(chain[-1][0], side):
            chain.append(self._next_flight(chain[-1][0], side))
        foot, head, base, _, _ = self._flight(st)
        way = 1 if head > foot else -1
        last_foot, last_head, _, top, _ = self._flight(chain[-1][0])
        noses = []
        for flight, _ in chain:
            f, h, b, t, n = self._flight(flight)
            run, rise = (h - f) / n, (b - t) / n
            noses += [(f, b - rise), (h - run, t)]
        start = foot + way * rail.get("foot", 60)
        end = last_head - way * chain[-1][1].get("head", 60)
        (s0, y0), (s1, y1) = noses[0], noses[1]
        slope = (y1 - y0) / (s1 - s0) if s1 != s0 else 0.0
        line = [(start, y0 + (start - s0) * slope)]
        for s, y in noses:
            if (s - line[-1][0]) * way > 1 and (end - s) * way > 1:
                line.append((s, y))
        line.append((end, top))
        inset = rail.get("inset", 60)
        if st.get("direction", "north") in ("east", "west"):
            across = st["z"][0] + inset if side == "south" else st["z"][1] - inset
            line = [(s, y, across) for s, y in line]
        else:
            across = st["x"][0] + inset if side == "west" else st["x"][1] - inset
            line = [(across, y, s) for s, y in line]
        rise = (st.get("base", self.floor) - st["top"]) / st.get("steps", 20)
        board = st.get("string") and st.get("direction", "north") in ("east", "west", "north", "south")
        stair_rail(self.mesh, line, rail.get("height", 950), self.use(rail.get("material", "wood")),
                   newels=(rail.get("newels", (True, True))[0], chain[-1][1].get("newels", (True, True))[1]),
                   feet=(base, top), spacing=rail.get("spacing", 320), style=rail.get("baluster"),
                   # a flight with string boards of its own: the rail stands on the board
                   string=None if board else rise + 140,
                   clear=max(20, st.get("string_height", 250) - rise) if board else 60,
                   string_material=self.use(rail["string_material"]) if "string_material" in rail else None)

    def stairs(self):
        mesh, floor = self.mesh, self.floor
        for st in self.items("stair"):
            x0, x1 = st["x"]
            z0, z1 = st["z"]
            top = st["top"]
            base = st.get("base", floor)             # height of the foot (landing flights start higher)
            steps = st.get("steps", 20)
            direction = st.get("direction", "north")  # climbing direction
            rise = (base - top) / steps
            tread_mat = self.use(st.get("tread_material", "stone"))
            runner = st.get("runner")
            runner_mat = self.use(st.get("runner_material", "runner")) if runner else None
            parapet = st.get("parapet", 0)
            stone = self.use(st.get("parapet_material", "stone"))
            mesh.set_group(st.get("group", "stairs"))
            along = (z0, z1) if direction in ("north", "south") else (x0, x1)
            run = (along[1] - along[0]) / steps
            # A solid flight: each step is its tread over a block of the
            # stair's side material filled down to what the flight stands on
            # (the floor, or for a flight climbing from a landing, the
            # landing), so it reads as one mass from the side, from behind
            # and from below; `fill` overrides the level.
            fill = st.get("fill", base if direction in ("east", "west") else floor)
            if st.get("string") or st.get("open"):
                fill = -math.inf          # an open-string flight shows its soffit; `open` keeps it open
            body = self.use(st.get("body_material", st.get("under_material", st.get("parapet_material", "panel"))))
            for i in range(steps):
                s0 = along[0] + i * run if direction in ("north", "east") else along[1] - (i + 1) * run
                s1 = s0 + run
                t, b = base - (i + 1) * rise, base - i * rise
                solid = fill > b + 1
                # The tread and its riser in the tread material; on a solid
                # flight its ends are the body's side, in the body material
                # (the art's stairs are carpeted on top, wood at the sides).
                # The block's front and back are hidden by the steps either
                # side, and would fight the risers in the same plane: only the
                # bottom step shows its front below its riser and the top step
                # its back, each from the tread's underside down.
                first, last = i == 0, i == steps - 1
                self._tread_dress(st, s0, s1, t, b)
                if direction in ("north", "south"):
                    spans = [(x0, x1, tread_mat)] if not runner else [(x0, runner[0], tread_mat), (runner[0], runner[1], runner_mat), (runner[1], x1, tread_mat)]
                    for a, c, m in spans:
                        back = ("north" if direction == "north" else "south") if i < steps - 1 else None
                        mesh.box((a, t, s0), (c, b, s1), m, omit=("bottom", "west", "east", back) if solid else ("bottom",))
                    if solid:
                        mesh.box((x0, t + 4, s0), (x1, fill, s1), body, omit=("top", "bottom", "south", "north"))
                        front, back = (("north", s0), ("south", s1)) if direction == "north" else (("south", s1), ("north", s0))
                        if first:
                            wall_rect(mesh, front[0], front[1], x0, x1, fill, b, body)
                        if last:
                            wall_rect(mesh, back[0], back[1], x0, x1, fill, b, body)
                else:
                    spans = [(z0, z1, tread_mat)] if not runner else [(z0, runner[0], tread_mat), (runner[0], runner[1], runner_mat), (runner[1], z1, tread_mat)]
                    for a, c, m in spans:
                        back = ("east" if direction == "east" else "west") if i < steps - 1 else None
                        mesh.box((s0, t, a), (s1, b, c), m, omit=("bottom", "south", "north", back) if solid else ("bottom",))
                    if solid:
                        mesh.box((s0, t + 4, z0), (s1, fill, z1), body, omit=("top", "bottom", "west", "east"))
                        front, back = (("east", s0), ("west", s1)) if direction == "east" else (("west", s1), ("east", s0))
                        if first:
                            wall_rect(mesh, front[0], front[1], z0, z1, fill, b, body)
                        if last:
                            wall_rect(mesh, back[0], back[1], z0, z1, fill, b, body)
            if parapet and direction in ("north", "south"):
                for px0, px1 in ((x0 - parapet, x0), (x1, x1 + parapet)):
                    for i in range(steps):
                        s0 = z0 + i * run if direction == "north" else z1 - (i + 1) * run
                        mesh.box((px0, base - (i + 1) * rise - 350, s0), (px1, floor, s0 + run), stone, omit=("bottom",))
                    rail_x = (px0 + px1) / 2
                    foot, head = (z0 + 150, z1 - 150) if direction == "north" else (z1 - 150, z0 + 150)
                    balustrade(mesh, (rail_x, base - rise - 350, foot), (rail_x, top - 350, head), height=800,
                               material=self.use(st.get("rail_material", "wood")))
                if st.get("under", True) and not (math.isfinite(fill) and fill >= floor - 1):
                    panel = self.use(st.get("under_material", "panel"))
                    # 6 units outside the parapet boxes' faces, which share the
                    # plane: coplanar faces z-fight into a blotchy pattern.
                    for px, flip in ((x0 - parapet - 6, True), (x1 + parapet + 6, False)):
                        pts = [(px, floor, z0), (px, floor, z1), (px, top + 400, z1), (px, floor, z0)]
                        mesh.poly(list(reversed(pts)) if flip else pts, panel)
                    back = z1 if direction == "north" else z0
                    wall_rect(mesh, "south" if direction == "north" else "north", back, x0 - parapet, x1 + parapet, floor, top + 400, panel, flip=True)
            # The sides of an east/west flight closed down to its foot's
            # level (a flight standing on a landing slab), stepped with the treads.
            if direction in ("east", "west"):
                under = self.use(st.get("under_material", "panel"))
                for side in st.get("under_sides", []):
                    for i in range(steps):
                        s0 = along[0] + i * run if direction == "east" else along[1] - (i + 1) * run
                        t = base - (i + 1) * rise
                        if side == "south":
                            wall_rect(mesh, "north", z0, s0, s0 + run, base, t, under)
                        else:
                            wall_rect(mesh, "south", z1, s0, s0 + run, base, t, under)
            for rail in st.get("rails", []):
                self._stair_rail(st, rail)
            # Sloped string boards and soffit for open east/west flights.
            thick = st.get("string_thickness")
            if thick is not None and (isinstance(thick, bool) or not isinstance(thick, (int, float))
                                      or not math.isfinite(thick) or thick <= 0
                                      or thick * 2 >= ((z1 - z0) if direction in ("east", "west") else (x1 - x0))):
                raise ValueError("stair string_thickness must be positive and under half the flight's width")
            if st.get("string") and direction in ("east", "west"):
                wood = self.use(st.get("string_material", "wood"))
                plaster = self.use(st.get("soffit_material", "plaster"))
                if thick:
                    # Closed side boards: per-step prisms in climbing order.
                    def nose_x(x):
                        f = (x - x0) / (x1 - x0) if direction == "east" else (x1 - x) / (x1 - x0)
                        return base - f * (base - top) - st.get("string_height", 250)

                    def soffit_x(x):
                        f = (x - x0) / (x1 - x0) if direction == "east" else (x1 - x) / (x1 - x0)
                        return min(floor, base - f * (base - top) + rise + 20)
                    edges = [x0 + i * run for i in range(steps + 1)]
                    pieces = [(a, b, nose_x(a), nose_x(b), soffit_x(a), soffit_x(b)) for a, b in zip(edges, edges[1:])]
                    for plane, inward in ((z0, 1), (z1, -1)):
                        closed_string(mesh, pieces, plane, inward, thick, True, wood)
                for i in range(steps if not thick else 0):
                    xa = x0 + i * run if direction == "east" else x1 - (i + 1) * run
                    xb = xa + run
                    def nose(x):
                        f = (x - x0) / (x1 - x0) if direction == "east" else (x1 - x) / (x1 - x0)
                        return base - f * (base - top) - st.get("string_height", 250)
                    def soffit(x):
                        f = (x - x0) / (x1 - x0) if direction == "east" else (x1 - x) / (x1 - x0)
                        return min(floor, base - f * (base - top) + rise + 20)
                    for zs, flip in ((z0, True), (z1, False)):    # outward: -z at z0, +z at z1
                        pts = [(xa, soffit(xa), zs), (xa, nose(xa), zs), (xb, nose(xb), zs), (xb, soffit(xb), zs)]
                        mesh.poly(list(reversed(pts)) if flip else pts, wood)
                    if st.get("wall_string") in ("south", "north"):
                        # The string on the wall side: a board 30 proud of the wall, its face
                        # looking into the flight over the treads, and its top edge.
                        zw, zb_ = (z0, z0 + 30) if st["wall_string"] == "south" else (z1, z1 - 30)
                        face = [(xa, soffit(xa), zb_), (xa, nose(xa), zb_), (xb, nose(xb), zb_), (xb, soffit(xb), zb_)]
                        mesh.poly_away(face, wood, ((xa + xb) / 2, (nose(xa) + soffit(xa)) / 2, zw))
                        edge = [(xa, nose(xa), zw), (xb, nose(xb), zw), (xb, nose(xb), zb_), (xa, nose(xa), zb_)]
                        mesh.poly_away(edge, wood, ((xa + xb) / 2, (nose(xa) + soffit(xa)) / 2, (zw + zb_) / 2))
                    mesh.poly([(xa, soffit(xa), z0), (xa, soffit(xa), z1), (xb, soffit(xb), z1), (xb, soffit(xb), z0)], plaster)
                if thick:
                    for a, b, _, _, sa, sb in pieces:      # the soffit between the boards
                        za, zb = z0 + thick, z1 - thick
                        pts = [(a, sa, za), (a, sa, zb), (b, sb, zb), (b, sb, za)]
                        mesh.poly(pts if direction == "east" else pts, plaster)
            elif st.get("string"):  # the same for open north/south flights
                wood = self.use(st.get("string_material", "wood"))
                plaster = self.use(st.get("soffit_material", "plaster"))
                if thick:
                    def climbed_z(z):
                        return (z - z0) / (z1 - z0) if direction == "north" else (z1 - z) / (z1 - z0)
                    edges = [z0 + i * run for i in range(steps + 1)]
                    pieces = [(a, b, base - climbed_z(a) * (base - top) - st.get("string_height", 250),
                               base - climbed_z(b) * (base - top) - st.get("string_height", 250),
                               min(floor, base - climbed_z(a) * (base - top) + rise + 20),
                               min(floor, base - climbed_z(b) * (base - top) + rise + 20)) for a, b in zip(edges, edges[1:])]
                    for plane, inward in ((x0, 1), (x1, -1)):
                        closed_string(mesh, pieces, plane, inward, thick, False, wood)
                    for a, b, _, _, sa, sb in pieces:
                        mesh.poly([(x0 + thick, sa, a), (x0 + thick, sb, b), (x1 - thick, sb, b), (x1 - thick, sa, a)], plaster)

                def climbed(z):
                    return (z - z0) / (z1 - z0) if direction == "north" else (z1 - z) / (z1 - z0)
                for i in range(steps if not thick else 0):
                    za = z0 + i * run if direction == "north" else z1 - (i + 1) * run
                    zb = za + run
                    nose = [base - climbed(z) * (base - top) - st.get("string_height", 250) for z in (za, zb)]
                    soffit = [min(floor, base - climbed(z) * (base - top) + rise + 20) for z in (za, zb)]
                    for xs, flip in ((x0, False), (x1, True)):  # outward: -x at x0, +x at x1
                        pts = [(xs, soffit[0], za), (xs, nose[0], za), (xs, nose[1], zb), (xs, soffit[1], zb)]
                        mesh.poly(list(reversed(pts)) if flip else pts, wood)
                    mesh.poly([(x0, soffit[0], za), (x0, soffit[1], zb), (x1, soffit[1], zb), (x1, soffit[0], za)], plaster)
            mesh.set_group(None)

    def objects(self):
        mesh, floor = self.mesh, self.floor
        mesh.foliage_cameras = []
        for c in self.cameras:
            origin = np.array(c["origin"], float)
            way = np.array(c["target"], float) - origin
            mesh.foliage_cameras.append((origin, way / max(np.linalg.norm(way), 1e-6)))
        for o in self.items("object"):
            kind = o["kind"]
            floor = o.get("floor", self._level_floor())    # an upper level's things stand on its floor
            # (`floor`: a thing on a gallery slab, which is no zone level)
            group = o.get("group")
            if group is None and kind in ("box", "bookcase") and \
                    o.get("bottom", floor) - o.get("top", 0) >= 2400:
                # Tall solid blocks (lift shafts, building blocks, wardrobes)
                # behave like walls for the modern camera: it collides with
                # them and culls their faces from inside (Room3D "solid").
                group = "solid"
            mesh.set_group(group)
            if kind == "box" and o.get("style") == "display_case":
                furniture.display_case(mesh, o, floor, self.use)
            elif kind == "box" and o.get("style") == "fronted":
                furniture.fronted_box(mesh, o, floor, self.use)
            elif kind == "box" and o.get("style") == "hood":
                furniture.range_hood(mesh, o, floor, self.use)
            elif kind == "box" and o.get("style") == "pallet":
                furniture.leaning_pallet(mesh, o, floor, self.use)
            elif kind == "table" and o.get("style") == "frame":
                furniture.frame_table(mesh, o, floor, self.use)
            elif kind == "box":
                x0, z0, x1, z1 = o["box"]
                faces = tuple(o.get("art_faces", ())) if self.reading.get("static_paint") else ()
                mesh.box((x0, o["top"], z0), (x1, o.get("bottom", floor), z1), self.use(o.get("material", "crate")),
                         omit=tuple(o.get("omit", ("bottom",))) + faces)
                # More boxes of the same part (a door's plank grooves, a row of posts):
                # [[x0, z0, x1, z1, top, bottom], ...], same material and omit.
                for extra in o.get("boxes", []):
                    if len(extra) != 6:
                        raise ValueError("box boxes entries need [x0, z0, x1, z1, top, bottom]")
                    ex0, ez0, ex1, ez1, etop, ebottom = extra
                    mesh.box((ex0, etop, ez0), (ex1, ebottom, ez1), self.use(o.get("material", "crate")),
                             omit=tuple(o.get("omit", ("bottom",))))
                for face in faces:     # pictures from the art on named faces (a keypad's front)
                    self._art_faces((x0, o["top"], z0), (x1, o.get("bottom", floor), z1), [face], o, o.get("material", "crate"))
            elif kind == "panel":
                corners = np.asarray(o["corners"], dtype=float)
                if corners.shape != (4, 3) or not np.isfinite(corners).all():
                    raise ValueError("panel needs four finite xyz corners")
                normal = np.cross(corners[1] - corners[0], corners[2] - corners[0])
                length = np.linalg.norm(normal)
                if length < 1e-8:
                    raise ValueError("panel corners must define a plane")
                normal /= length
                if abs((corners[3] - corners[0]) @ normal) > 1e-5:
                    raise ValueError("panel corners must be coplanar")
                thickness = o.get("thickness", 80)
                if not np.isfinite(thickness) or thickness <= 0:
                    raise ValueError("panel thickness must be finite and positive")
                back = corners - normal * thickness
                mat = self.use(o.get("material", "paper"))
                mesh.poly(corners.tolist(), mat)
                mesh.poly(back[::-1].tolist(), self.use(o.get("back_material", o.get("material", "paper"))))
                edge = self.use(o.get("edge_material", "iron"))
                for i in range(4):
                    j = (i + 1) % 4
                    mesh.poly([corners[i].tolist(), back[i].tolist(), back[j].tolist(), corners[j].tolist()], edge)
            elif kind == "lathe":
                x, z = o["at"]
                profile = np.asarray(o["profile"], dtype=float)
                if (profile.ndim != 2 or profile.shape[1] != 2 or len(profile) < 2
                        or not np.isfinite(profile).all() or (profile[:, 0] < 0).any()
                        or not (profile[:, 0] > 0).any() or not (np.diff(profile[:, 1]) < 0).all()):
                    raise ValueError("lathe needs finite nonnegative radii ordered from bottom to top")
                segments = o.get("segments", 24)
                if not isinstance(segments, int) or isinstance(segments, bool) or segments < 16:
                    raise ValueError("lathe needs at least 16 segments")
                material = self.use(o.get("material", "wood"))
                if "inner_profile" not in o:
                    mesh.lathe(x, z, profile.tolist(), material, segments=segments)
                else:
                    inner = _hollow_lathe_inner(profile, o["inner_profile"])
                    hollow_lathe(mesh, x, z, profile.tolist(), inner.tolist(), material,
                                 self.use(o.get("inner_material", o.get("material", "wood"))), segments)
            elif kind == "cylinder":
                x, z = o["at"]
                material = self.use(o.get("material", "drum"))
                segments = o.get("segments", 14)
                sides, cap = None, None
                if "art_arc" in o:
                    start, end = o["art_arc"]
                    if not 0 <= start < end <= 360:
                        raise ValueError("cylinder art_arc must ascend within 0..360 degrees")
                    cap = self.use(o["side_material"])
                    arc = material
                    if o.get("picture") and self.reading.get("static_paint"):
                        # A library picture across the arc (ROOM5000's tank
                        # lettering): planar on the arc's chord, read from
                        # outside, its frame from the foot up as every leaf's
                        # (start to end angle runs the picture's left to right
                        # for an arc facing +z); picture_mirror flips it.
                        a0, a1 = math.radians(start), math.radians(end)
                        r = o["radius"]
                        p0 = (x + r * math.cos(a0), z + r * math.sin(a0))
                        p1 = (x + r * math.cos(a1), z + r * math.sin(a1))
                        lu = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                        eu = ((p1[0] - p0[0]) / lu, 0, (p1[1] - p0[1]) / lu)
                        lv = o.get("bottom", floor) - o["top"]
                        arc = self._art_leaf((p0[0], o.get("bottom", floor), p0[1]), eu, (0, -1, 0), lu, lv,
                                             dict(o, mirror=False), o.get("material", "drum"))
                    # Angle zero points +x, 90 points +z; use each facet's centre.
                    sides = [arc if start <= (i + 0.5) * 360 / segments <= end else cap
                             for i in range(segments)]
                mesh.cylinder(x, z, o["radius"], o["top"], o.get("bottom", floor), material,
                              segments=segments, side_materials=sides, cap_material=cap)
                for hoop in o.get("hoops", []):
                    mesh.cylinder(x, z, o["radius"] + 16, hoop, hoop + 70, self.use(o.get("hoop_material", "iron")), segments=o.get("segments", 14), caps=False)
            elif kind == "chest" and o.get("style") == "item_box":
                faces = tuple(o.get("art_faces", ()))
                front = furniture.item_box(mesh, o, floor, self.use, omit=tuple(f for f in faces if f != "top"))
                x0, z0, x1, z1 = o["box"]
                rim = o.get("rim", 50)
                for face in faces:
                    lo = (x0, o["top"] + (rim if face == "top" else 0), z0)
                    self._art_faces(lo, (x1, floor, z1), [face], o, o.get("material", "chest"))
                furniture.front_fittings(mesh, o, floor, self.use, front)
            elif kind == "chest":
                self._chest(o)
            elif kind == "bottle":
                furniture.bottle(mesh, o, floor, self.use)
            elif kind == "table_round" and o.get("style") == "pedestal":
                furniture.pedestal_table(mesh, o, floor, self.use)
                if o.get("with") == "typewriter":
                    tx, tz = o.get("typewriter_at", o["at"])
                    furniture.typewriter(mesh, tx, tz, o.get("top", floor - 1550) - 12, self.use,
                                         facing=o.get("keys", "south"))
            elif kind == "table_round":
                self._table(o)
            elif kind == "lamp_post":
                self._lamp_post(o)
            elif kind == "rug" and self.reading.get("static_paint") and o.get("art", True):
                # The whole rug, border and all, one picture rectified from the art.
                x0, z0, x1, z1 = o["box"]
                bw = o.get("border", 0)
                origin = (x0 - bw, floor - 12, z0 - bw)
                lu, lv = x1 - x0 + 2 * bw, z1 - z0 + 2 * bw
                thickness = o.get("thickness", 0)
                if (isinstance(thickness, bool) or not isinstance(thickness, (int, float))
                        or not math.isfinite(thickness) or thickness < 0):
                    raise ValueError("rug thickness must be a finite nonnegative number")
                # `angle` (degrees, +x toward +z) turns a flat rug about its box's
                # centre: one lying askew (ROOM40B0).
                turn = math.radians(o.get("angle", 0))
                eu, ev = (1, 0, 0), (0, 0, 1)
                if turn:
                    if thickness:
                        raise ValueError("a turned rug must be flat (thickness 0)")
                    c, s_ = math.cos(turn), math.sin(turn)
                    eu, ev = (c, 0, s_), (-s_, 0, c)
                    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
                    origin = (cx - (eu[0] * lu + ev[0] * lv) / 2, floor - 12, cz - (eu[2] * lu + ev[2] * lv) / 2)
                name = self._art_leaf(origin, eu, ev, lu, lv, o, o.get("material", "carpet"))
                mesh.rect(origin, eu, ev, lu, lv, name)
                if thickness:
                    mesh.box(origin, (x1 + bw, floor - 12 + thickness, z1 + bw),
                             self.use(o.get("edge_material", o.get("material", "carpet"))), omit=("top",))
            elif kind == "rug":
                x0, z0, x1, z1 = o["box"]
                mat = self.use(o.get("material", "carpet"))
                if o.get("whole_texture"):
                    # A finished rug picture has its border at the outside.
                    # World-phased tiling would cut that border at arbitrary
                    # room coordinates and repeat it inside the field.
                    y = floor - 12
                    mesh.poly([(x0, y, z0), (x1, y, z0),
                               (x1, y, z1), (x0, y, z1)], mat,
                              authored_uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
                else:
                    mesh.rect((x0, floor - 12, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0, mat)
                bw = o.get("border", 0)
                if bw:
                    bm = self.use(o.get("border_material", "border"))
                    mesh.rect((x0 - bw, floor - 12, z0 - bw), (1, 0, 0), (0, 0, 1), x1 - x0 + 2 * bw, bw, bm)
                    mesh.rect((x0 - bw, floor - 12, z1), (1, 0, 0), (0, 0, 1), x1 - x0 + 2 * bw, bw, bm)
                    mesh.rect((x0 - bw, floor - 12, z0), (0, 0, 1), (1, 0, 0), z1 - z0, bw, bm, flip=True)
                    mesh.rect((x1, floor - 12, z0), (0, 0, 1), (1, 0, 0), z1 - z0, bw, bm, flip=True)
            elif kind == "floor_cutout":
                # A one-off stain/mark traced on a tiled floor or rug. Only
                # its tight polygon receives source art; the repeating
                # surface underneath keeps its library material.
                outline = [tuple(map(float, p)) for p in o["outline"]]
                expand = float(o.get("outline_expand", 1.0))
                if not math.isfinite(expand) or expand < 1.0:
                    raise ValueError("floor_cutout outline_expand must be finite and at least one")
                if expand > 1.0:
                    cx = sum(p[0] for p in outline) / len(outline)
                    cz = sum(p[1] for p in outline) / len(outline)
                    outline = [(cx + (x - cx) * expand, cz + (z - cz) * expand) for x, z in outline]
                x0, x1 = min(p[0] for p in outline), max(p[0] for p in outline)
                z0, z1 = min(p[1] for p in outline), max(p[1] for p in outline)
                if len(outline) < 3 or x1 <= x0 or z1 <= z0:
                    raise ValueError("floor_cutout requires a nondegenerate floor outline")
                y = floor - o.get("standoff", o.get("lift", 16))
                face = self._art_leaf((x0, y, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0,
                                      o, o.get("material", "carpet"))
                if o.get("art_alpha"):
                    # Image row zero is v=1; the mesh ends at this polygon,
                    # not at its rectangular UV frame. Fade alpha to zero at
                    # the actual cut edge so an oblique view cannot reveal it.
                    self.door_leaves[-1]["alpha_outline"] = [
                        ((x - x0) / (x1 - x0), 1.0 - (z - z0) / (z1 - z0))
                        for x, z in outline
                    ]
                for i, j, k in ear_clip(outline):
                    pts = [(outline[m][0], y, outline[m][1]) for m in (i, j, k)]
                    cx = sum(p[0] for p in pts) / 3
                    cz = sum(p[2] for p in pts) / 3
                    mesh.poly_away(pts, face, (cx, y + 1, cz))
            elif kind == "cutout":
                # A flat thing on a wall that is not a rectangle (ROOM20A0's
                # coat on its rack): its front cut to `outline` [[along, y],
                # ...] and painted from the art, `standoff` off the wall and
                # `depth` thick, its edges and back `material`.
                side, outline = o["wall"], o["outline"]
                a, b = min(p[0] for p in outline), max(p[0] for p in outline)
                top, bottom = min(p[1] for p in outline), max(p[1] for p in outline)
                line = o.get("line", self._wall_line(side, (a + b) / 2))
                d = SIDES[side]
                front = line + (d[0] + d[2]) * (o.get("standoff", 60) + o.get("depth", 50))
                body = self.use(o.get("material", "linen"))
                face = body
                alpha_decal = bool(self.reading.get("static_paint") and o.get("art", True)
                                   and o.get("art_alpha"))
                if self.reading.get("static_paint") and o.get("art", True):
                    face = self._wall_art(side, front, a, b, bottom, top, o, o.get("material", "linen"))
                    if alpha_decal:
                        # A wall decal ends at its shaped outline, too. Fade
                        # the actual polygon edge instead of the texture box.
                        self.door_leaves[-1]["alpha_outline"] = [
                            ((along - a) / (b - a), (y - top) / (bottom - top))
                            for along, y in outline
                        ]
                wall_cutout(mesh, side, front, o.get("depth", 50), outline, face, body,
                            front_only=alpha_decal)
            elif kind == "arcade":
                # A free-standing parapet pierced by a row of pointed arches
                # (ROOM3010's west path): `bays` equal bays along `span` on the
                # plane `line` (facing `wall`, both faces alike), each a pier
                # `pier` wide either side of an opening from `sill` up to its
                # springing `spring` and a pointed head under the cap `top`;
                # `round = true` gives a semicircular head instead (ROOM3020's
                # culvert), and `pier = 0` lets the opening fill the bay.
                side = o["wall"]
                a, b = o["span"]
                base, top = o.get("base", floor), o["top"]
                sill, spring = o.get("sill", base), o["spring"]
                bays, pier = o.get("bays", 3), o.get("pier", 250)
                depth = o.get("depth", 300)
                material = self.use(o.get("material", "stone"))
                bay = (b - a) / bays
                for k in range(bays):
                    u0, u1 = a + bay * k, a + bay * (k + 1)
                    l, r = u0 + pier / 2, u1 - pier / 2
                    half = (r - l) / 2
                    # Two circular arcs of radius = the opening's width,
                    # meeting at the apex (an equilateral pointed arch).
                    if o.get("round"):
                        steps = 24
                        head = [(l + half * (1 - math.cos(math.pi * i / steps)),
                                 spring - half * math.sin(math.pi * i / steps)) for i in range(steps + 1)]
                        apex = (l + half, spring - half)
                    else:
                        arch = []
                        steps = 8
                        for i in range(steps + 1):
                            t = math.radians(60) * i / steps
                            arch.append((l + 2 * half * (1 - math.cos(t)), spring - 2 * half * math.sin(t)))
                        apex = arch[-1]
                        head = arch + [(r - (x - l), y) for x, y in reversed(arch[:-1])]
                    if apex[1] <= top:
                        raise ValueError("arcade arch rises above its cap")
                    if sill != base:   # a solid course under the whole bay
                        wall_cutout(mesh, side, o["line"], depth, [(u0, base), (u1, base), (u1, sill), (u0, sill)],
                                    material, material)
                    outline = [(u0, sill), (l, sill), (l, spring)] + head[1:-1] + \
                        [(r, spring), (r, sill), (u1, sill), (u1, top), (u0, top)]
                    # Without piers (or with the springing at the sill) some
                    # corners coincide: an outline must not repeat a point.
                    outline = [p for i, p in enumerate(outline) if p != outline[i - 1]]
                    wall_cutout(mesh, side, o["line"], depth, outline, material, material)
            elif kind == "wall_band":
                side = o["wall"]
                a, b = o["span"]
                top, bottom = o["y"]
                line = o.get("line", self._wall_line(side, (a + b) / 2))
                d = SIDES[side]
                inset = o.get("inset", 20)
                if "y_to" in o:   # raked: (top, bottom) at the span's end, beside a flight
                    top_b, bottom_b = o["y_to"]
                    wall_quad(mesh, side, line + (d[0] + d[2]) * inset, a, b, (bottom, top), (bottom_b, top_b),
                              self.use(o.get("material", "panel")))
                    if o.get("rail"):
                        # the moulded cap climbing with the band: a deep bead under a wider lip
                        for out, lift, deep in ((45, 0, 90), (70, 25, 45)):
                            w = line + (d[0] + d[2]) * out / 2
                            ends = [(w, y, s) if side in ("west", "east") else (s, y, w) for s, y in ((a, top), (b, top_b))]
                            sloped_bar(mesh, ends[0], ends[1], out / 2, lift, deep, self.use(o.get("rail_material", "wood")))
                    continue
                material = self.use(o.get("material", "panel"))
                if self.reading.get("static_paint") and o.get("art"):
                    material = self._wall_art(side, line + (d[0] + d[2]) * inset, a, b, bottom, top, o, o.get("material", "panel"))
                # A band crossing a door stops at its opening.
                pieces, cursor = [], a
                for h0, h1, _, _ in self._openings_on(side, line, a, b, bottom, top):
                    if h0 > cursor:
                        pieces.append((cursor, h0))
                    cursor = max(cursor, h1)
                if cursor < b:
                    pieces.append((cursor, b))
                for p0, p1 in pieces:
                    if o.get("folds"):
                        furniture.hanging(mesh, side, line + (d[0] + d[2]) * inset, d[0] + d[2], p0, p1, bottom, top, o,
                                          material, self.use)
                        continue
                    wall_rect(mesh, side, line + (d[0] + d[2]) * inset, p0, p1, bottom, top, material)
                    if o.get("panels"):
                        # Raised fields on the band (a gallery's wainscot), as the shell's dado_panels.
                        spec = o["panels"]
                        raised_panels(mesh, side, line + (d[0] + d[2]) * inset, p0, p1,
                                      bottom - spec.get("margin", 90), top + 90 + spec.get("margin", 90), spec, material,
                                      self.use)
                    if o.get("rail", True):
                        skirting_box(mesh, side, line, p0, p1, 90, 60, self.use(o.get("rail_material", "wood")),
                                     floor=top + 90, raised=True)
            elif kind == "table" and o.get("style") == "writing":
                furniture.writing_desk(mesh, o, floor, self.use)
            elif kind == "table" and o.get("style") == "desk":
                furniture.desk(mesh, o, floor, self.use)
                if o.get("with") == "typewriter":
                    x0, z0, x1, z1 = o["box"]
                    tx, tz = o.get("typewriter_at", ((x0 + x1) / 2, (z0 + z1) / 2))
                    furniture.typewriter(mesh, tx, tz, o["top"], self.use, facing=o.get("keys", "south"),
                                         keycap=o.get("keycap"))
            elif kind == "table":
                x0, z0, x1, z1 = o["box"]
                top, thick = o["top"], o.get("thickness", 120)
                mat = self.use(o.get("material", "wood"))
                mesh.box((x0, top, z0), (x1, top + thick, z1), mat)
                leg = o.get("leg", 160)
                for lx, lz in ((x0 + 200, z0 + 200), (x1 - 200 - leg, z0 + 200), (x0 + 200, z1 - 200 - leg), (x1 - 200 - leg, z1 - 200 - leg)):
                    mesh.box((lx, top + thick, lz), (lx + leg, floor, lz + leg), mat, omit=("bottom", "top"))
                if o.get("with") == "typewriter":
                    tx, tz = o.get("typewriter_at", ((x0 + x1) / 2, (z0 + z1) / 2))
                    enamel, paper, iron = self.use("enamel"), self.use("paper"), self.use("iron")
                    mesh.box((tx - 300, top - 90, tz - 260), (tx + 290, top, tz + 200), enamel)
                    mesh.box((tx - 280, top - 220, tz + 10), (tx + 270, top - 90, tz + 190), enamel)
                    for row in range(3):
                        for column in range(9):
                            mesh.cylinder(tx - 230 + column * 55 + (row % 2) * 14, tz - 230 + row * 70, 18, top - 115 - row * 12, top - 90, paper, segments=6)
                    mesh.box((tx - 300, top - 250, tz + 90), (tx + 300, top - 195, tz + 160), self.use("wood"))
                    self._paper_leaf((tx - 190, top - 180, tz + 40), (tx - 190, top - 560, tz + 80), 350, paper)
            elif kind == "chair" and o.get("style") == "dining":
                furniture.dining_chair(mesh, o, floor, self.use)
            elif kind == "chair" and o.get("style") == "splat":
                furniture.splat_chair(mesh, o, floor, self.use)
            elif kind == "chair" and o.get("style") == "bentwood":
                furniture.bentwood_chair(mesh, o, floor, self.use)
            elif kind == "chair" and o.get("style") == "bentwood_fallen":
                furniture.fallen_bentwood_chair(mesh, o, floor, self.use)
            elif kind == "chair":
                x, z = o["at"]
                facing = o.get("facing", "north")
                wood, seat = self.use(o.get("material", "wood")), self.use(o.get("seat", "velvet"))
                half, seat_y = o.get("half", 240), o.get("seat_y", -480)
                mesh.box((x - half, seat_y, z - half), (x + half, seat_y + 60, z + half), seat)
                for lx, lz in ((x - half + 20, z - half + 20), (x + half - 60, z - half + 20), (x - half + 20, z + half - 60), (x + half - 60, z + half - 60)):
                    mesh.box((lx, seat_y + 60, lz), (lx + 40, floor, lz + 40), wood, omit=("bottom", "top"))
                back_top = o.get("back", -1050)
                if facing == "north":
                    mesh.box((x - half, back_top, z - half), (x + half, seat_y, z - half + 50), wood)
                elif facing == "south":
                    mesh.box((x - half, back_top, z + half - 50), (x + half, seat_y, z + half), wood)
                elif facing == "east":
                    mesh.box((x - half, back_top, z - half), (x - half + 50, seat_y, z + half), wood)
                else:
                    mesh.box((x + half - 50, back_top, z - half), (x + half, seat_y, z + half), wood)
            elif kind == "fireplace" and o.get("style") == "arched":
                furniture.arched_fireplace(mesh, o, floor, self.use)
            elif kind == "arch_panel":
                side = o["wall"]
                a_, b_ = o["span"]
                line = o.get("line", self._wall_line(side, (a_ + b_) / 2))
                d = SIDES[side]
                along = (1.0, 0.0) if side in ("north", "south") else (0.0, 1.0)
                point = (line, 0.0, 0.0) if side in ("west", "east") else (0.0, 0.0, line)
                furniture.arch_panel(mesh, point, along, (d[0], d[2]), a_, b_, o["bottom"], o["spring"], o["crown"],
                                     self.use, o.get("material", "plaster"), rim=o.get("rim", "wood"),
                                     depth=o.get("depth", 30), pointed=bool(o.get("pointed", False)))
            elif kind == "vase":
                furniture.vase_on_stand(mesh, o, floor, self.use)
            elif kind == "fireplace" and o.get("firebox"):
                d = SIDES[o["wall"]]
                furniture.firebox_fireplace(mesh, o, floor, o.get("line", self._wall_line(o["wall"], sum(o["span"]) / 2)),
                                            d[0] if o["wall"] in ("west", "east") else d[2], self.use)
            elif kind == "fireplace":
                side = o["wall"]
                a, b = o["span"]
                depth, mantel = o.get("depth", 700), o.get("mantel", -1500)
                line = o.get("line", self._wall_line(side, (a + b) / 2))
                d = SIDES[side]
                stone, soot = self.use(o.get("material", "stone")), self.use("soot")
                ow, oh = o.get("opening", (1400, 1100))
                if side in ("west", "east"):
                    x0, x1 = (line, line + depth) if d[0] > 0 else (line - depth, line)
                    mesh.box((x0, mantel, a), (x1, floor, b), stone, omit=("bottom", side))
                    mesh.box((x0 - 60 * (d[0] < 0), mantel - 150, a - 120), (x1 + 60 * (d[0] > 0), mantel, b + 120), stone)
                    cz = (a + b) / 2
                    fx = x1 if d[0] > 0 else x0
                    mesh.box((min(fx, fx + d[0] * 8), floor - oh, cz - ow / 2), (max(fx, fx + d[0] * 8), floor, cz + ow / 2), soot)
                else:
                    z0, z1 = (line, line + depth) if d[2] > 0 else (line - depth, line)
                    mesh.box((a, mantel, z0), (b, floor, z1), stone, omit=("bottom", side))
                    mesh.box((a - 120, mantel - 150, z0 - 60 * (d[2] < 0)), (b + 120, mantel, z1 + 60 * (d[2] > 0)), stone)
                    cx = (a + b) / 2
                    fz = z1 if d[2] > 0 else z0
                    mesh.box((cx - ow / 2, floor - oh, min(fz, fz + d[2] * 8)), (cx + ow / 2, floor, max(fz, fz + d[2] * 8)), soot)
            elif kind == "urn":
                x, z = o["at"]
                r, top = o.get("radius", 500), o.get("top", -1600)
                ped = o.get("pedestal", 600)
                stone, mat = self.use("stone"), self.use(o.get("material", "iron"))
                ped_top = o.get("pedestal_top", -900)
                mesh.box((x - ped / 2, ped_top, z - ped / 2), (x + ped / 2, floor, z + ped / 2), stone, omit=("bottom",))
                mesh.cylinder(x, z, r * 0.55, ped_top - 120, ped_top, mat, segments=10)
                mesh.cylinder(x, z, r, top + (ped_top - top) * 0.35, ped_top - 120, mat, segments=12)
                mesh.cylinder(x, z, r * 0.6, top, top + (ped_top - top) * 0.35, mat, segments=12)
            elif kind == "sofa" and o.get("style") == "camelback":
                furniture.camelback_sofa(mesh, o, floor, self.use)
            elif kind == "sofa":
                x0, z0, x1, z1 = o["box"]
                back = o.get("back", "north")
                seat_y, back_top = o.get("seat_y", -480), o.get("back_top", -1000)
                fabric, wood = self.use(o.get("material", "velvet")), self.use("wood")
                mesh.box((x0, seat_y, z0), (x1, floor, z1), fabric, omit=("bottom",))
                t = 160
                if back == "north":
                    mesh.box((x0, back_top, z1 - t), (x1, seat_y, z1), fabric)
                elif back == "south":
                    mesh.box((x0, back_top, z0), (x1, seat_y, z0 + t), fabric)
                elif back == "west":
                    mesh.box((x0, back_top, z0), (x0 + t, seat_y, z1), fabric)
                else:
                    mesh.box((x1 - t, back_top, z0), (x1, seat_y, z1), fabric)
                for ax0, ax1 in ((x0, x0 + t), (x1 - t, x1)):
                    if back in ("north", "south"):
                        mesh.box((ax0, seat_y - 250, z0), (ax1, seat_y, z1), wood)
            elif kind == "pendant":
                furniture.pendant(mesh, o, self.use)
            elif kind == "spotlight":
                furniture.spotlight(mesh, o, self.use)
            elif kind == "bust":
                furniture.bust(mesh, o, floor, self.use)
            elif kind == "library_mesh":
                from room3d_mesh_assets import library_mesh
                library_mesh(mesh, o, floor, self.use)
            elif kind == "garment":
                furniture.garment(mesh, o, self.use)
            elif kind == "drape":
                furniture.drape(mesh, o, floor, self.use)
            elif kind == "statue" and o.get("style") == "vase_bearer":
                furniture.vase_bearer(mesh, o, self.use)
            elif kind == "lamp" and o.get("style") == "gooseneck":
                furniture.gooseneck_lamp(mesh, o, o.get("base", floor), self.use)
            elif kind == "lamp" and o.get("style") == "table":
                furniture.table_lamp(mesh, o, o.get("base", floor), self.use)
            elif kind == "lamp":
                x, z = o["at"]
                base = o.get("base", floor)
                h = o.get("height", 650)
                brass, shade = self.use("brass"), self.use("shade")
                mesh.cylinder(x, z, 90, base - 40, base, brass, segments=8)
                mesh.cylinder(x, z, 18, base - h + 180, base - 40, brass, segments=6, caps=False)
                mesh.cylinder(x, z, o.get("shade_radius", 150), base - h, base - h + 200, shade, segments=10)
            elif kind == "armor" and o.get("style") == "plate":
                furniture.plate_armour(mesh, o, o.get("base", self.floor), self.use)
            elif kind == "armor":
                self._armor(o)
            elif kind == "strip":
                # Ceiling strip light: sits on the (possibly raised) ceiling of
                # the zone that contains it.
                x, z = o["at"]
                ceiling = self.reading.get("shell", {}).get("ceiling", -6000)
                for zone in self.zones:
                    x0, z0, x1, z1 = zone["box"]
                    if x0 <= x <= x1 and z0 <= z <= z1 and zone.get("ceiling") is not None:
                        ceiling = zone["ceiling"]
                        break
                half = o.get("length", 1400) / 2
                if o.get("style") == "twin":
                    # Opt-in recessed two-tube fitting (the lab's): a dark steel
                    # tray on the ceiling and two lit tubes along it; `along`
                    # "x" (default) or "z" turns it, `width` is the tray's.
                    along = o.get("along", "x")
                    if along not in ("x", "z"):
                        raise ValueError('strip along must be "x" or "z"')
                    hw = o.get("width", 420) / 2
                    tray = self.use(o.get("housing", "steel.fitting"))
                    glow = self.use("glow")
                    def at(u, v):      # (along, across) -> (x, z)
                        return (x + u, z + v) if along == "x" else (x + v, z + u)
                    (ax, az), (bx, bz) = at(-half - 50, -hw), at(half + 50, hw)
                    mesh.box((min(ax, bx), ceiling, min(az, bz)), (max(ax, bx), ceiling + 70, max(az, bz)), tray,
                             omit=("top",))
                    for v in (-hw / 2, hw / 2):
                        (ax, az), (bx, bz) = at(-half, v), at(half, v)
                        mesh.tube((ax, ceiling + 100, az), (bx, ceiling + 100, bz), 30, glow, segments=16)
                else:
                    mesh.box((x - half, ceiling, z - 60), (x + half, ceiling + 60, z + 60), self.use("glow"), omit=("top",))
            elif kind == "taper":
                # A body that narrows in height (a chimney's hood): its plan
                # [x0, z0, x1, z1] at each of its `levels` [y, x0, z0, x1, z1],
                # joined by flat faces. `omit` names the sides on a wall.
                levels = sorted(([float(v) for v in level] for level in o["levels"]), reverse=True)
                if len(levels) < 2 or any(len(level) != 5 for level in levels):
                    raise ValueError("taper needs two or more levels of [y, x0, z0, x1, z1]")
                material, omit = self.use(o.get("material", "stone")), o.get("omit", [])
                corners = [[(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)] for y, x0, z0, x1, z1 in levels]
                for low, high in zip(corners, corners[1:]):
                    inside = tuple(sum(p[k] for p in low + high) / 8 for k in range(3))
                    for i, side in enumerate(("south", "east", "north", "west")):
                        if side not in omit:
                            j = (i + 1) % 4
                            mesh.poly_away([low[i], low[j], high[j], high[i]], material, inside)
                inside = tuple(sum(p[k] for p in corners[0] + corners[-1]) / 8 for k in range(3))
                if "bottom" not in omit:
                    mesh.poly_away(corners[0], material, inside)
                if "top" not in omit:
                    mesh.poly_away(corners[-1], material, inside)
            elif kind == "quad":
                # Planar rectangle at any slope (a pitched ceiling, a ramp):
                # corner `at`, then the corners at the ends of its two
                # perpendicular edges, `u` and `v`. It faces along u x v
                # (`flip` turns it round); lit and tiled like a wall.
                o_, u_, v_ = (np.array(o[k], float) for k in ("at", "u", "v"))
                eu, ev = u_ - o_, v_ - o_
                material = self.use(o.get("material", "plaster"))
                mesh.rect(tuple(o_), tuple(eu), tuple(ev), float(np.linalg.norm(eu)), float(np.linalg.norm(ev)),
                          material, flip=o.get("flip", False))
                if o.get("thickness"):
                    # A slab, not a sheet: its back and edges `thickness` behind
                    # the face (a trough's sloped boards seen from above).
                    n = np.cross(eu, ev)
                    n = n / np.linalg.norm(n) * (-1 if o.get("flip", False) else 1)
                    back = -n * o["thickness"]
                    front = [o_, o_ + eu, o_ + eu + ev, o_ + ev]
                    rear = [p + back for p in front]
                    inside = tuple(o_ + (eu + ev) / 2 + back / 2)
                    mesh.poly_away([tuple(p) for p in rear], material, inside)
                    for i in range(4):
                        j = (i + 1) % 4
                        mesh.poly_away([tuple(front[i]), tuple(front[j]), tuple(rear[j]), tuple(rear[i])], material, inside)
            elif kind == "rail":
                (ax, az), (bx, bz) = o["from"], o["to"]
                y = o.get("y", floor)
                balustrade(mesh, (ax, y, az), (bx, o.get("to_y", y), bz), height=o.get("height", 950), spacing=o.get("spacing", 420),
                           newels=tuple(o.get("newels", (True, True))), material=self.use(o.get("material", "wood")),
                           style=o.get("baluster"))
            elif kind == "bed" and o.get("style") == "wooden":
                furniture.wooden_bed(mesh, o, floor, self.use)
            elif kind == "bed" and o.get("style") == "iron":
                furniture.iron_bed(mesh, o, floor, self.use)
            elif kind == "bed":
                x0, z0, x1, z1 = o["box"]
                top = o.get("top", -620)
                head = o.get("head", "north")
                linen, frame = self.use(o.get("material", "linen")), self.use(o.get("frame", "iron"))
                mesh.box((x0, top, z0), (x1, floor, z1), linen, omit=("bottom", head))
                hb = o.get("headboard", -1100)
                if head == "north":
                    mesh.box((x0, hb, z1 - 60), (x1, top, z1), frame)
                elif head == "south":
                    mesh.box((x0, hb, z0), (x1, top, z0 + 60), frame)
                elif head == "west":
                    mesh.box((x0, hb, z0), (x0 + 60, top, z1), frame)
                else:
                    mesh.box((x1 - 60, hb, z0), (x1, top, z1), frame)
            elif kind == "canopy_bed":
                x0, z0, x1, z1 = o["box"]
                top = o.get("top", -700)
                linen, wood, cloth = self.use("linen"), self.use("wood"), self.use(o.get("drape", "velvet"))
                mesh.box((x0, top, z0), (x1, floor, z1), linen, omit=("bottom",))
                canopy = o.get("canopy", -3200)
                for px, pz in ((x0, z0), (x1 - 120, z0), (x0, z1 - 120), (x1 - 120, z1 - 120)):
                    mesh.box((px, canopy, pz), (px + 120, floor, pz + 120), wood, omit=("bottom",))
                mesh.box((x0 - 60, canopy - 200, z0 - 60), (x1 + 60, canopy, z1 + 60), cloth)
                for px in (x0, x1 - 120):
                    mesh.box((px - 40, canopy, z0 - 60), (px + 160, top - 200, z0 + 260), cloth)
                    mesh.box((px - 40, canopy, z1 - 260), (px + 160, top - 200, z1 + 60), cloth)
            elif kind == "newel" and o.get("style") == "panelled":
                x, z = o["at"]
                furniture.panelled_newel(mesh, x, floor, z, floor - o.get("top", -1500), self.use(o.get("material", "wood")),
                                         size=o.get("size", 420) / 2, finial=o.get("finial", "ball"))
            elif kind == "newel":
                # Square post, a cap block a little wider than it (the larger
                # posts at a stair foot), and a ball finial.
                x, z = o["at"]
                top = o.get("top", -1200)
                half = o.get("size", 200) / 2
                wood = self.use(o.get("material", "wood"))
                # One centred stack: plinth, panelled post, moulded cap, a
                # turned neck and the ball finial.
                mesh.box((x - half - 40, floor - 220, z - half - 40), (x + half + 40, floor, z + half + 40), wood, omit=("bottom",))
                mesh.box((x - half, top + 160, z - half), (x + half, floor - 220, z + half), wood)
                if o.get("cap", True):
                    mesh.box((x - half - 50, top + 60, z - half - 50), (x + half + 50, top + 160, z + half + 50), wood)
                    mesh.box((x - half - 20, top, z - half - 20), (x + half + 20, top + 60, z + half + 20), wood)
                ball = max(110, half * 0.6)
                mesh.lathe(x, z, [(half * 0.5, top), (half * 0.3, top - 60), (half * 0.35, top - 90)], wood, segments=12)
                mesh.sphere((x, top - 90 - ball, z), ball, wood, rings=6, segments=12)
            elif kind == "tub" and o.get("style") == "rolltop":
                furniture.rolltop_tub(mesh, o, floor, self.use)
            elif kind == "tub":
                # Free-standing roll-top bath: hollow basin with a rounded rim
                # on four feet, its inside the same enamel a little darker.
                x0, z0, x1, z1 = o["box"]
                top = o.get("top", -750)
                shell_m = self.use(o.get("material", "porcelain"))
                inside = self.use(o.get("inside", o.get("material", "porcelain")))
                rim = o.get("rim", 110)
                feet = self.use(o.get("feet", "iron"))
                for fx, fz in ((x0 + 200, z0 + 200), (x1 - 200, z0 + 200), (x0 + 200, z1 - 200), (x1 - 200, z1 - 200)):
                    mesh.cylinder(fx, fz, 70, -180, floor, feet, segments=6)
                mesh.box((x0 + 60, top + 60, z0 + 60), (x1 - 60, -180, z1 - 60), shell_m, omit=("top",))
                for bx in ((x0, z0, x1, z0 + rim), (x0, z1 - rim, x1, z1), (x0, z0, x0 + rim, z1), (x1 - rim, z0, x1, z1)):
                    mesh.box((bx[0], top, bx[1]), (bx[2], top + 90, bx[3]), shell_m)
                mesh.box((x0 + rim, top + 420, z0 + rim), (x1 - rim, top + 440, z1 - rim), inside, omit=("bottom",))
                for side_box in ((x0 + rim, z0 + rim, x1 - rim, z0 + rim + 1), (x0 + rim, z1 - rim - 1, x1 - rim, z1 - rim),
                                 (x0 + rim, z0 + rim, x0 + rim + 1, z1 - rim), (x1 - rim - 1, z0 + rim, x1 - rim, z1 - rim)):
                    mesh.box((side_box[0], top + 90, side_box[1]), (side_box[2], top + 420, side_box[3]), inside)
                if o.get("water"):
                    w = self.use(o["water"])
                    mesh.box((x0 + rim, top + 300, z0 + rim), (x1 - rim, top + 310, z1 - rim), w, omit=("bottom",))
            elif kind == "toilet":
                # Pedestal bowl with a seat, a cistern against the wall behind.
                x, z = o["at"]
                back = o.get("back", "north")
                d = SIDES[back]  # points into the room from that wall
                k = o.get("scale", 1.0)
                p = self.use(o.get("material", "porcelain"))
                n = o.get("segments")          # opt-in: rooms that pass the >= 16-sided gate
                mesh.cylinder(x, z, 200 * k, -350 * k, floor, p, segments=n or 10)
                mesh.cylinder(x, z, 330 * k, -480 * k, -350 * k, p, segments=n or 12)
                mesh.cylinder(x, z, 350 * k, -520 * k, -480 * k, self.use(o.get("seat", "wood")), segments=n or 12)
                tx, tz = x - d[0] * 380 * k, z - d[2] * 380 * k
                hw, hd = 380 * k, 140 * k
                if back in ("north", "south"):
                    mesh.box((tx - hw, -1150 * k, tz - hd), (tx + hw, -520 * k, tz + hd), p)
                else:
                    mesh.box((tx - hd, -1150 * k, tz - hw), (tx + hd, -520 * k, tz + hw), p)
            elif kind == "sink":
                # Wall basin on two legs, with a mirror above when asked.
                side = o["wall"]
                along = o["at"]
                top = o.get("top", -900)
                k = o.get("scale", 1.0)
                line = o.get("line", self._wall_line(side, along))
                p = self.use(o.get("material", "porcelain"))
                half, depth = 450 * k, 560 * k
                self._wall_box(side, line, -half, half, top, top + 240, 0, depth, p, along=along)
                for u in (-half + 60, half - 120):
                    self._wall_box(side, line, u, u + 60, top + 240, floor, depth - 120, depth - 60, self.use("iron"), along=along)
                self._wall_box(side, line, -80, 80, top - 260, top, 0, 120, self.use("steel"), along=along)
                if o.get("mirror"):
                    self._wall_box(side, line, -half + 60, half - 60, top - 1500, top - 500, 0, 30, self.use("mirror"), along=along)
            elif kind == "keyhole_plate":
                from room3d_keyhole import emit_keyhole_plate
                well = o.get("well_material")
                emit_keyhole_plate(mesh, o, self.use(o.get("material", "steel")),
                                   self.use(well) if isinstance(well, str) and well else well)
            elif kind == "globe":
                # Sphere or egg (stretch > 1): lamp globes, nests, statue balls.
                x, z = o["at"]
                mesh.sphere((x, o["y"], z), o.get("radius", 300), self.use(o.get("material", "stone")),
                            rings=o.get("rings", 8), segments=o.get("segments", 12), stretch=o.get("stretch", 1.0),
                            precision=o.get("precision", 0))
            elif kind == "pipe":
                # Straight pipe, lying tank or rolled carpet between two points.
                sweep = o.get("sweep", False)
                if not isinstance(sweep, bool):
                    raise ValueError("pipe sweep must be a boolean")
                if not sweep and any(k in o for k in ("radii", "sweep_up")):
                    raise ValueError("pipe radii/sweep_up require sweep=true")
                if sweep:
                    from room3d_pipe import emit_swept_pipe
                    emit_swept_pipe(mesh, o, self.use(o.get("material", "steel")))
                else:
                    points = [tuple(o["from"])] + [tuple(p) for p in o.get("via", [])] + [tuple(o["to"])]
                    mat = self.use(o.get("material", "steel"))
                    for a, b in zip(points, points[1:]):
                        mesh.tube(a, b, o.get("radius", 120), mat, segments=o.get("segments", 10),
                                  caps=o.get("caps", True))
            elif kind == "ring":
                # Annular wall: fountain rims, raised edges round water, well heads.
                # `gap` = [degrees, width]: a parallel-sided opening cut through it
                # (0 points +x, 90 points +z), closed by its two end faces.
                x, z = o["at"]
                inner, outer = o["inner"], o["outer"]
                top, bottom = o.get("top", -500), o.get("bottom", floor)
                mat = self.use(o.get("material", "stone"))
                n = o.get("segments", 24)
                if o.get("gap"):
                    at, width = math.radians(o["gap"][0]), o["gap"][1]
                    if not 0 < width < 2 * inner:
                        raise ValueError("ring gap width must lie within the inner diameter")

                    def angles(r):
                        half = math.asin(width / 2 / r)
                        return [at + half + (math.tau - 2 * half) * i / n for i in range(n + 1)]
                else:
                    def angles(r):
                        return [i * math.tau / n for i in range(n + 1)]
                rim_in = [(x + inner * math.cos(a), z + inner * math.sin(a)) for a in angles(inner)]
                rim_out = [(x + outer * math.cos(a), z + outer * math.sin(a)) for a in angles(outer)]
                for i in range(n):
                    a, b, c, d = rim_in[i], rim_in[i + 1], rim_out[i + 1], rim_out[i]
                    centre = (sum(p[0] for p in (a, b, c, d)) / 4, (top + bottom) / 2, sum(p[1] for p in (a, b, c, d)) / 4)
                    mesh.poly_away([(d[0], bottom, d[1]), (d[0], top, d[1]), (c[0], top, c[1]), (c[0], bottom, c[1])], mat, centre)
                    mesh.poly_away([(b[0], bottom, b[1]), (b[0], top, b[1]), (a[0], top, a[1]), (a[0], bottom, a[1])], mat, centre)
                    mesh.poly_away([(p[0], top, p[1]) for p in (a, b, c, d)], mat, centre)
                    if o.get("closed"):  # its underside too (a rim standing on a step, not the floor)
                        mesh.poly_away([(p[0], bottom, p[1]) for p in (d, c, b, a)], mat, centre)
                    if o.get("gap") and i in (0, n - 1):
                        p, q = (a, d) if i == 0 else (b, c)
                        mesh.poly_away([(p[0], bottom, p[1]), (q[0], bottom, q[1]), (q[0], top, q[1]), (p[0], top, p[1])], mat, centre)
                if o.get("fill"):  # water or soil inside the ring
                    fy = o.get("fill_y", top + 120)
                    mesh.poly([(p[0], fy, p[1]) for p in rim_in[:-1]], self.use(o["fill"]))
            elif kind == "winding_stair":
                # Solid masonry steps winding down round a well: every step a
                # wedge between `inner` and `outer`, standing on `base`. It goes
                # down from `top` at `start` degrees through `turn` (either way),
                # its last riser ending at `foot` (`base` unless a flight goes on).
                x, z = o["at"]
                steps, base, top = o.get("steps", 10), o.get("base", floor), o["top"]
                start, turn = math.radians(o["start"]), math.radians(o["turn"])
                tread, side = self.use(o.get("material", "stone")), self.use(o.get("side_material", o.get("material", "stone")))
                last = o.get("foot", base)
                for i in range(steps):
                    y = top + (last - top) * i / steps
                    a, b = start + turn * i / steps, start + turn * (i + 1) / steps
                    p = [(x + r * math.cos(t), z + r * math.sin(t))
                         for r, t in ((o["inner"], a), (o["outer"], a), (o["outer"], b), (o["inner"], b))]
                    centre = (sum(q[0] for q in p) / 4, (y + base) / 2, sum(q[1] for q in p) / 4)
                    mesh.poly_away([(q[0], y, q[1]) for q in p], tread, centre)
                    foot = top + (last - top) * (i + 1) / steps
                    for j in range(4):
                        q, r = p[j], p[(j + 1) % 4]
                        if j == 0 and i:
                            continue  # against the step above
                        low = foot if j == 2 else base
                        mesh.poly_away([(q[0], low, q[1]), (q[0], y, q[1]), (r[0], y, r[1]), (r[0], low, r[1])],
                                       tread if j == 2 else side, centre)
            elif kind == "spiral_stair":
                # Wedge treads winding round a central newel.
                x, z = o["at"]
                r_out, r_in = o.get("radius", 1500), o.get("newel", 200)
                base, top = o.get("base", floor), o["top"]
                steps = o.get("steps", 16)
                turn = math.radians(o.get("turn", 360))
                a0 = math.radians(o.get("start", 0))
                rise = (base - top) / steps
                tread = self.use(o.get("tread_material", "stone"))
                mesh.cylinder(x, z, r_in, top - o.get("newel_above", 900), base, self.use(o.get("newel_material", "stone")), segments=10)
                for i in range(steps):
                    a, b = a0 + turn * i / steps, a0 + turn * (i + 1) / steps
                    y = base - (i + 1) * rise
                    pts = [(x + r_in * math.cos(a), y, z + r_in * math.sin(a)),
                           (x + r_out * math.cos(a), y, z + r_out * math.sin(a)),
                           (x + r_out * math.cos(b), y, z + r_out * math.sin(b)),
                           (x + r_in * math.cos(b), y, z + r_in * math.sin(b))]
                    mesh.poly(pts, tread)
                    riser = [(x + r_in * math.cos(a), y + rise, z + r_in * math.sin(a)),
                             (x + r_out * math.cos(a), y + rise, z + r_out * math.sin(a)),
                             (x + r_out * math.cos(a), y, z + r_out * math.sin(a)),
                             (x + r_in * math.cos(a), y, z + r_in * math.sin(a))]
                    mesh.poly(riser, tread)
                    # outer edge face so the stair reads as solid from the side
                    mesh.poly([(x + r_out * math.cos(a), y, z + r_out * math.sin(a)),
                               (x + r_out * math.cos(b), y, z + r_out * math.sin(b)),
                               (x + r_out * math.cos(b), y + rise + 120, z + r_out * math.sin(b)),
                               (x + r_out * math.cos(a), y + rise + 120, z + r_out * math.sin(a))], tread)
            elif kind == "wire_fence":
                furniture.wire_fence(mesh, o, floor, self.use)
            elif kind == "post_fence":
                furniture.post_fence(mesh, o, floor, self.use)
            elif kind == "garden_gate":
                furniture.garden_gate(mesh, o, floor, self.use)
            elif kind == "tree" and o.get("style") == "cards":
                foliage.tree(mesh, o, floor, self.use)
            elif kind == "planting" and str(o.get("material")).startswith("foliage"):
                foliage.bed(mesh, o, floor, self.use)
            elif kind == "plant" and str(o.get("material")).startswith("foliage"):
                styles = {"ivy": foliage.vine, "sword": foliage.clump, "leafy": foliage.potted, "sapling": foliage.potted}
                if o.get("style") not in styles:
                    raise ValueError(f"no leaf cards for a plant of style {o.get('style')!r}")
                styles[o["style"]](mesh, o, floor, self.use)
            elif kind == "hedge":
                foliage.hedge(mesh, o, floor, self.use)
            elif kind == "grass":
                foliage.grass(mesh, o, floor, self.use)
            elif kind == "litter":
                foliage.litter(mesh, o, floor, self.use)
            elif kind == "tree":
                from room3d_botanical import tree
                tree(mesh, o, floor, self.use)
            elif kind == "planting":
                from room3d_botanical import planting
                planting(mesh, o, floor, self.use)
            elif kind == "plant" and o.get("style") == "sword":
                from room3d_botanical import sword_plant
                sword_plant(mesh, o, floor, self.use)
            elif kind == "plant" and o.get("style") == "ivy":
                from room3d_botanical import ivy_trail
                ivy_trail(mesh, o, floor, self.use)
            elif kind == "plant" and o.get("style") == "sapling":
                from room3d_botanical import potted_sapling
                potted_sapling(mesh, o, floor, self.use)
            elif kind == "plant" and o.get("style") == "leafy":
                furniture.leafy_plant(mesh, o, o.get("base", floor), self.use)
            elif kind == "plant":
                # Potted plant: a pot and a crown of overlapping leaf clumps.
                x, z = o["at"]
                base = o.get("base", floor)
                pot_r, pot_h = o.get("pot_radius", 300), o.get("pot_height", 500)
                height = o.get("height", 1600)
                spread = o.get("spread", 700)
                mesh.cylinder(x, z, pot_r, base - pot_h, base, self.use(o.get("pot", "porcelain")), segments=10)
                leaves = self.use(o.get("material", "hedge"))
                rng = np.random.default_rng(int(x * 7 + z * 13) % 2**32)
                for k in range(o.get("clumps", 7)):
                    t = k / max(1, o.get("clumps", 7) - 1)
                    ang = rng.random() * math.tau
                    rad = spread * (0.25 + 0.75 * rng.random()) * (0.6 + 0.4 * t)
                    cy = base - pot_h - height * (0.25 + 0.75 * t)
                    mesh.sphere((x + rad * math.cos(ang), cy, z + rad * math.sin(ang)),
                                spread * (0.45 - 0.15 * t), leaves, rings=4, segments=7)
            elif kind == "bookcase" and o.get("style") == "curio":
                furniture.curio(mesh, o, floor, self.use)
            elif kind == "bookcase" and o.get("style") == "hutch":
                furniture.hutch(mesh, o, floor, self.use)
            elif kind == "bookcase":
                # Wooden carcass whose open face shows shelves of books.
                x0, z0, x1, z1 = o["box"]
                fronts = o.get("front", "south")
                fronts = [fronts] if isinstance(fronts, str) else list(fronts)
                top, bottom = o.get("top", -2400), o.get("bottom", floor)
                wood, books = self.use(o.get("material", "wood")), self.use(o.get("books", "books"))
                mesh.box((x0, top, z0), (x1, bottom, z1), wood, omit=("bottom", *fronts))
                faces = ("top", "bottom", "south", "north", "west", "east")
                mesh.box((x0, top, z0), (x1, bottom, z1), books, omit=tuple(f for f in faces if f not in fronts))
            elif kind == "ladder":
                # Two rails along the footprint's long horizontal axis with rungs between.
                x0, z0, x1, z1 = o["box"]
                top, bottom = o["top"], o.get("bottom", floor)
                metal = self.use(o.get("material", "rust"))
                rail = o.get("rail", 70)
                along_x = (x1 - x0) >= (z1 - z0)
                mid = (z0 + z1) / 2 if along_x else (x0 + x1) / 2
                if along_x:
                    for rx in (x0, x1 - rail):
                        mesh.box((rx, top, mid - rail / 2), (rx + rail, bottom, mid + rail / 2), metal, omit=("bottom",))
                else:
                    for rz in (z0, z1 - rail):
                        mesh.box((mid - rail / 2, top, rz), (mid + rail / 2, bottom, rz + rail), metal, omit=("bottom",))
                y = bottom - o.get("first", 300)
                while y > top + 100:
                    if along_x:
                        mesh.box((x0 + rail, y - 40, mid - 25), (x1 - rail, y, mid + 25), metal)
                    else:
                        mesh.box((mid - 25, y - 40, z0 + rail), (mid + 25, y, z1 - rail), metal)
                    y -= o.get("spacing", 330)
            elif kind == "trophy" and o.get("style") == "deer":
                wx, _, wz = self._wall_point(o["wall"], tuple(o["at"]), o.get("line"))
                d = SIDES[o["wall"]]
                furniture.deer_trophy(mesh, (wx, o["at"][0], wz), (d[0], d[2]), self.use, scale=o.get("scale", 1.0),
                                      fur=o.get("material", "rust"), antler=o.get("antler", "paper"),
                                      plaque=o.get("plaque", "wood"), antler_rise=o.get("antler_rise", 1.0))
            elif kind == "trophy":
                # Mounted deer head: wooden plaque, neck, head and muzzle, ears and
                # two branching antlers.
                side = o["wall"]
                y, along = o["at"]
                d = SIDES[side]
                wx, _, wz = self._wall_point(side, (y, along), o.get("line"))
                wood, fur, horn = self.use("wood"), self.use(o.get("material", "rust")), self.use("paper")

                k = o.get("scale", 1.0)

                def block(u0, u1, v0, v1, out0, out1, material):
                    # u along the wall, v height offset from y, out = distance from the wall; all scaled by k
                    u0, u1, out0, out1 = u0 * k, u1 * k, out0 * k, out1 * k
                    v0, v1 = y + v0 * k, y + v1 * k
                    if side in ("west", "east"):
                        xa, xb = sorted((wx + d[0] * out0, wx + d[0] * out1))
                        mesh.box((xa, v0, along + u0), (xb, v1, along + u1), material)
                    else:
                        za, zb = sorted((wz + d[2] * out0, wz + d[2] * out1))
                        mesh.box((along + u0, v0, za), (along + u1, v1, zb), material)
                block(-260, 260, -330, 330, 0, 60, wood)

                def pt(u, v, out):
                    # same frame as block(), as a point
                    if side in ("west", "east"):
                        return (wx + d[0] * out * k, y + v * k, along + u * k)
                    return (along + u * k, y + v * k, wz + d[2] * out * k)
                mesh.tube(pt(0, 60, 60), pt(0, -60, 340), 125 * k, fur, segments=8)                  # neck
                mesh.tube(pt(0, -90, 330), pt(0, -20, 500), 105 * k, fur, segments=8)                # head
                mesh.tube(pt(0, -20, 500), pt(0, 30, 660), 62 * k, fur, segments=8)                  # muzzle
                for sgn in (-1, 1):
                    mesh.tube(pt(sgn * 80, -150, 370), pt(sgn * 210, -200, 340), 32 * k, fur, segments=5)   # ear
                    # antler: a beam sweeping out to the side and forward, rising
                    # gently, with tines standing up from it
                    beam = [pt(sgn * 70, -170, 400), pt(sgn * 260, -340, 470), pt(sgn * 470, -450, 560),
                            pt(sgn * 620, -500, 700)]
                    for p0, p1 in zip(beam, beam[1:]):
                        mesh.tube(p0, p1, 30 * k, horn, segments=5)
                    for root, tip in ((beam[1], pt(sgn * 230, -600, 520)), (beam[2], pt(sgn * 450, -650, 640)),
                                      (beam[2], pt(sgn * 560, -620, 520)), (beam[0], pt(sgn * 150, -230, 580))):
                        mesh.tube(root, tip, 22 * k, horn, segments=5)
            else:
                raise ValueError(f"unknown object kind {kind}")
            mesh.set_group(None)
        for post in self.items("lamp_post"):
            mesh.set_group(post.get("group"))
            self._lamp_post(post)
            mesh.set_group(None)

    def _armor(self, o):
        """Suit of armour standing at `at` on `base`, facing a side of the
        room: pointed sabatons, greaves, knees, cuisses, a banded fauld, a
        bulbous breastplate, pauldrons, arms (the right hand on the weapon),
        gorget and a beaked helmet. `height` is the helmet top above the
        base (2000 by default); `weapon` is "halberd" (shaft, axe blade,
        spike), "lance" (a tall cone of a vamplate on a shaft) or "none"."""
        mesh = self.mesh
        x, z = o["at"]
        base = o.get("base", self.floor)
        k = o.get("height", 2000) / 3500.0
        fx, fz = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0)}[o.get("facing", "north")]
        sx, sz = -fz, fx          # the suit's right hand side

        def at(side, fwd, up):
            return (x + (sx * side + fx * fwd) * k, base - up * k, z + (sz * side + fz * fwd) * k)

        steel = self.use(o.get("material", "armor"))
        shaft = self.use(o.get("shaft", "wood"))
        seg = 8
        for side in (-200, 200):
            mesh.tube(at(side, -120, 75), at(side, 430, 72), 72 * k, steel, segments=6)          # sabaton
            mesh.tube(at(side, 0, 60), at(side, 0, 900), 110 * k, steel, segments=seg)             # greave
            mesh.sphere(at(side, 20, 960), 135 * k, steel, rings=4, segments=seg)                  # knee
            mesh.tube(at(side, 0, 1000), at(side * 0.9, 0, 1700), 145 * k, steel, segments=seg)    # cuisse
        for r, lo, hi in ((330, 1650, 1800), (355, 1800, 1930), (370, 1930, 2050)):                # fauld
            mesh.tube(at(0, 0, lo), at(0, 0, hi), r * k, steel, segments=12)
        mesh.sphere(at(0, 30, 2420), 370 * k, steel, rings=6, segments=12, stretch=1.25)          # breastplate
        mesh.tube(at(0, 0, 2860), at(0, 0, 3010), 190 * k, steel, segments=seg)                     # gorget
        for side in (-1, 1):
            mesh.sphere(at(side * 420, 0, 2760), 240 * k, steel, rings=4, segments=seg, stretch=0.85)  # pauldron
            elbow = at(side * 470, 90, 2080)
            mesh.tube(at(side * 450, 0, 2700), elbow, 105 * k, steel, segments=6)
            hand = at(side * 400, 300, 1850) if side > 0 else at(-430, 120, 1480)
            mesh.tube(elbow, hand, 95 * k, steel, segments=6)
            mesh.sphere(hand, 110 * k, steel, rings=4, segments=6)                                 # gauntlet
        mesh.sphere(at(0, 0, 3200), 250 * k, steel, rings=6, segments=10, stretch=1.2)            # helmet
        mesh.tube(at(0, 60, 3170), at(0, 330, 3140), 120 * k, steel, segments=6)                   # visor beak
        mesh.tube(at(0, -40, 3430), at(0, -40, 3520), 60 * k, steel, segments=6)                   # crest
        weapon = o.get("weapon", "halberd")
        if weapon == "none":
            return
        foot, top = at(400, 300, 0), at(400, 300, 4600 if weapon == "halberd" else 4900)
        mesh.tube(foot, top, 38 * k, shaft, segments=6)
        if weapon == "halberd":
            blade_lo, blade_hi = at(400, 300, 3650), at(400, 300, 4150)
            tip = at(400, 300, 5000)
            mesh.tube(top, tip, 22 * k, steel, segments=4)                                         # spike
            # axe blade: a thin slab out to the suit's right of the shaft
            out = at(400 + 380, 300, 0)
            lo = (min(blade_lo[0], out[0]) - 18 * abs(fx), blade_hi[1], min(blade_lo[2], out[2]) - 18 * abs(fz))
            hi = (max(blade_lo[0], out[0]) + 18 * abs(fx), blade_lo[1], max(blade_lo[2], out[2]) + 18 * abs(fz))
            mesh.box(lo, hi, steel)
        else:
            for r, a, b in ((230, 1500, 1900), (175, 1900, 2400), (125, 2400, 3000), (75, 3000, 3700), (35, 3700, 4500)):
                mesh.tube(at(400, 300, a), at(400, 300, b), r * k, steel, segments=8)              # vamplate cone

    def _chest(self, o):
        mesh, floor = self.mesh, self.floor
        x0, z0, x1, z1 = o["box"]
        top = o["top"]
        back = o.get("back", "south")
        chest, iron, brass = self.use(o.get("material", "chest")), self.use("iron"), self.use("brass")
        mesh.box((x0, top, z0), (x1, floor, z1), chest, omit=("bottom", back))
        front_z = z1 if back == "south" else z0
        dz = 25 if back == "south" else -25
        for y in (top + 40, -120):
            mesh.box((x0 - 10, y, min(front_z, front_z + dz)), (x1 + 10, y + 70, max(front_z, front_z + dz)), iron)
            for x in (x0 - 10, x1 - 20):
                mesh.box((x, y, z0), (x + 30, y + 70, z1), iron)
        for x in (x0 + 260, x1 - 320):
            mesh.box((x, top, min(front_z, front_z + dz)), (x + 60, floor, max(front_z, front_z + dz)), iron)
        cx = (x0 + x1) / 2
        mesh.box((cx - 120, -1000, min(front_z, front_z + 1.6 * dz)), (cx + 120, -760, max(front_z, front_z + 1.6 * dz)), brass)

    def _table(self, o):
        mesh, floor = self.mesh, self.floor
        x, z = o["at"]
        r, top = o.get("radius", 450), o.get("top", floor - 1550)   # default height above its own floor
        wood = self.use(o.get("material", "wood"))
        if o.get("cloth"):  # skirted table: the cloth falls to the floor
            mesh.cylinder(x, z, r, top, floor, self.use(o["cloth"]), segments=16)
        else:
            mesh.cylinder(x, z, 330, floor - 110, floor, wood, segments=12)
            mesh.cylinder(x, z, 60, top + 70, floor - 110, wood, segments=8, caps=False)
            mesh.cylinder(x, z, r, top, top + 70, wood, segments=14)
        if o.get("with") == "typewriter":
            enamel, paper, iron = self.use("enamel"), self.use("paper"), self.use("iron")
            mesh.box((x - 300, top - 90, z - 260), (x + 290, top, z + 200), enamel)
            mesh.box((x - 280, top - 220, z + 10), (x + 270, top - 90, z + 190), enamel)
            for row in range(3):
                for column in range(9):
                    mesh.cylinder(x - 230 + column * 55 + (row % 2) * 14, z - 230 + row * 70, 18, top - 115 - row * 12, top - 90, paper, segments=6)
            mesh.box((x - 160, top - 115, z - 258), (x + 140, top - 90, z - 232), paper)
            mesh.box((x - 300, top - 250, z + 90), (x + 300, top - 195, z + 160), wood)
            for kx in (x - 340, x + 300):
                mesh.box((kx, top - 258, z + 80), (kx + 40, top - 187, z + 170), iron)
            self._paper_leaf((x - 190, top - 180, z + 40), (x - 190, top - 560, z + 80), 350, paper)

    def _lamp_post(self, o):
        mesh, floor = self.mesh, self.floor
        x, z = o["at"]
        top = o.get("top", floor - 4600)
        stone, brass, glow = self.use("stone"), self.use("brass"), self.use("glow")
        mesh.box((x - 330, floor - 500, z - 330), (x + 330, floor, z + 330), stone, omit=("bottom",))
        mesh.box((x - 220, top + 1000, z - 220), (x + 220, floor - 500, z + 220), stone)
        mesh.box((x - 300, top + 800, z - 300), (x + 300, top + 1000, z + 300), stone)
        mesh.cylinder(x, z, 40, top + 300, top + 800, brass, segments=6)
        mesh.sphere((x, top, z), 230, glow, rings=4, segments=8)

    def beams(self):
        wood = self.use("wood")
        for b in self.items("beam"):
            x0, z0, x1, z1 = b["box"]
            self.mesh.set_group(b.get("group", "ceiling"))
            self.mesh.box((x0, b["top"], z0), (x1, b["top"] + b.get("depth", 170), z1), wood, omit=("top",))
            self.mesh.set_group(None)

    def hides_text(self):
        lines = [f"hide {c} {g}" for c, g in self.auto_hides]
        for h in self.reading.get("hide", []):
            for g in h["groups"]:
                lines.append(f"hide {h['camera']} {g}")
        # Cameras that keep the original background (cutscene/aerial views).
        lines += [f"backdrop {c}" for c in self.reading.get("backdrop", [])]
        # Room object models (RDT omodels) the mesh models itself: the game
        # stops drawing its low-poly copy (src/game/Room3D.cpp, TmdRenderer.cpp).
        lines += [f"hideomodel {i}" for i in self.reading.get("hide_omodels", [])]
        # A surface that sinks by `drop` once a scenario flag is set (water
        # that drains): Room3D.cpp glides it. `bank` 1 is ScenarioFlags2; with
        # `until` it is down until the flag is set; `stone` = gone at once when
        # the room's rolling stone breaks through.
        lines += [f"level {self._level_material(q)} {float(q['drop']):g} {int(q['flag']) + 128 * q.get('bank', 0) + 256 * bool(q.get('until')) + 512 * bool(q.get('stone'))}" for q in self.reading.get("level", [])]
        # Materials that keep their procedural texture where no camera paints
        # them (the projection tool cuts no tile from the art for them).
        lines += [f"notile {m}" for m in self.reading.get("untiled", [])]
        # Projection-tool settings for this room ("projset key value"), e.g. a
        # higher min_sharpness where rough rock seen end-on should be tiled.
        lines += [f"projset {k} {v}" for k, v in self.reading.get("projection", {}).items()]
        for material, cameras in self.reading.get("projection_cameras", {}).items():
            lines.append(f"# paintfrom {material}" + "".join(f" {int(c)}" for c in cameras))
        for material, sharpness in self.reading.get("projection_sharpness", {}).items():
            lines.append(f"# minsharp {material} {float(sharpness):g}")
        for material in self.reading.get("projection_edge_exempt", []):
            lines.append(f"# noedge {material}")
        for material, facing in self.reading.get("projection_facing", {}).items():
            lines.append(f"# minface {material} {float(facing):g}")
        for material, fade in self.reading.get("projection_fade", {}).items():
            lines.append(f"# tilefade {material} {float(fade):g}")
        # A named square's brightness where no art lights it (1 = the square
        # as cut; the dark wainscot of a hall lit from a bright square).
        for material, value in self.reading.get("tile_brightness", {}).items():
            lines.append(f"# tilebright {material} {float(value):g}")
        # Materials no camera paints (seen only through a balustrade, say),
        # and the square of art each tiles from instead: a floor square
        # `side` across from its corner `at` (or a wall square with both
        # adjacent corners `a` and `b` given), cut from `camera`'s background,
        # or `like` another material, sharing the tile that one gets.
        lines += [f"nopaint {m}" for m in self.reading.get("unpainted", [])]
        # Door leaves with their own art (room3d_door_art): neither painted nor tiled.
        lines += [f"{rule} {leaf['material']}" for leaf in getattr(self, "door_leaves", []) for rule in ("nopaint", "notile")]
        if self.reading.get("static_paint"):
            # Static paint: every surface keeps the texture the builder gave it
            # (its square of art, or its own picture); the tiles are art.
            leaves = {leaf["material"] for leaf in getattr(self, "door_leaves", [])}
            for name in sorted(set(self.palette.spec) - leaves):
                lines += [f"nopaint {name}", f"notile {name}"]
            lines += [f"# statictile {name}" for name in sorted(getattr(self, "static_tiles", {})) if name in self.palette.spec]
        # Polished metal (armour): its tiled facets are shaded as steel.
        lines += [f"projset shine.{m} 1" for m in self.reading.get("shiny", [])]
        # Static paint cuts the squares itself (cut_static_tiles): the runtime
        # must not cut them again from whichever room it is in.
        for e in ([] if self.reading.get("static_paint") else self.reading.get("exemplar", [])):
            if "like" in e:
                lines.append(f"tilelike {e['material']} {e['like']}")
                continue
            x, y, z = e["at"]
            side = e["side"]
            if ("a" in e) != ("b" in e):
                raise ValueError("an exemplar needs both adjacent corners a and b")
            a = e.get("a", [x + side, y, z])
            b = e.get("b", [x, y, z + side])
            if len(a) != 3 or len(b) != 3:
                raise ValueError("exemplar corners must have three coordinates")
            lines.append(f"exemplar {e['material']} {e['camera']} {side:g} {x:g} {y:g} {z:g} "
                         + " ".join(f"{v:g}" for v in (*a, *b)))
        # Where a room's art was rendered from a camera moved off the RDT's
        # (ROOM2030: 3000 units lower), "artcam C dx dy dz": the projection
        # tool and the runtime paint through the moved camera. A list moves
        # every camera; a table names cameras.
        offsets = self.reading.get("art_offset")
        if isinstance(offsets, list):
            offsets = {c["index"]: offsets for c in self.room["cameras"]}
        for camera, (dx, dy, dz) in sorted((int(k), v) for k, v in (offsets or {}).items()):
            lines.append(f"artcam {camera} {dx:g} {dy:g} {dz:g}")
        # Lights-off camera sets: the runtime scales the baked colours.
        lines += [f"shade {int(c)} {f:g}" for c, f in sorted(self.reading.get("shade", {}).items(), key=lambda kv: int(kv[0]))]
        return "\n".join(lines) + ("\n" if lines else "")

    def mark(self, label, kind):
        """An OBJ comment naming the object whose faces follow ("# obj LABEL
        KIND"; "# obj -" ends it). The runtime and the projection split pass
        comments through, so the audits and orbit renders can tell objects
        apart in the final mesh."""
        self.mesh.lines.append(f"# obj {label} {kind}" if label else "# obj -")

    def items(self, key):
        """The reading's `key` list, marking each item's faces in the mesh."""
        for index, item in enumerate(self.reading.get(key, [])):
            kind = item.get("kind", key) if isinstance(item, dict) else key
            if key == "column" and isinstance(item, dict) and item.get("square"):
                kind = "pier"
            self.mark(f"{key}.{index}", kind)
            # A room on two levels: the item's walls are its level's zones.
            self._level = item.get("level", 0) if isinstance(item, dict) else 0
            yield item
        self.mark(None, None)
        self._level = 0

    def build(self):
        self.shell()
        self.beams()
        self.doors()
        self.windows()
        self.paintings()
        self.arcades()
        self.slabs()
        self.stairs()
        self.objects()
        self.sconces()
        self.chandeliers()
        self.relief()
        self.enclosure()
        return self.mesh

    def relief(self):
        """Displace the rock kept back by [relief] (room3d_relief.py)."""
        relief, self.mesh.relief = self.mesh.relief, None
        if relief:
            heights = {name: height_map(load_picture(self.static_tiles[name]["texture"], TEXTURE_LIBRARY))
                       for name in relief.materials if "texture" in self.static_tiles.get(name, {})}
            relief.finish(self.mesh, heights, self.floor)

    def enclosure(self, margin=3000):
        """A dark box around the whole room, faces inward: where a camera sees
        past the end of a wall or over its top (the wide sides of a fixed
        camera, a high camera, a gap), it sees unlit space instead of a hole."""
        if self.reading.get("enclosure", True) is False:
            return
        xs, ys, zs = [], [], []
        for line in self.mesh.lines:
            if line.startswith("v "):
                x, y, z = (float(v) for v in line.split()[1:4])
                xs.append(x)
                ys.append(y)
                zs.append(z)
        if not xs:
            return
        x0, x1 = min(xs) - margin, max(xs) + margin
        y0, y1 = min(ys) - margin, max(ys) + margin
        z0, z1 = min(zs) - margin, max(zs) + margin
        # Under an open sky the box must not stand between the moon and the
        # room: "soot.open" casts no shadow (the engine's and the packer's bake).
        shell = self.reading.get("shell", {})
        outdoors = shell.get("open_ceiling") and shell.get("ceiling_material") == "sky"
        dark = self.use("soot.open" if outdoors else "soot")
        self.mark("enclosure", "void")
        self.mesh.set_group("void")
        corners = {
            "west": [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)],
            "east": [(x1, y0, z1), (x1, y1, z1), (x1, y1, z0), (x1, y0, z0)],
            "south": [(x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z0)],
            "north": [(x0, y0, z1), (x0, y1, z1), (x1, y1, z1), (x1, y0, z1)],
            "top": [(x0, y0, z0), (x0, y0, z1), (x1, y0, z1), (x1, y0, z0)],
            "bottom": [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],
        }
        centre = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        for pts in corners.values():
            # Face inward: flip when the polygon's normal points away from the centre.
            p0, p1, p2 = pts[0], pts[1], pts[-1]
            n = cross(tuple(p1[k] - p0[k] for k in range(3)), tuple(p2[k] - p0[k] for k in range(3)))
            mid = tuple(sum(p[k] for p in pts) / 4 for k in range(3))
            inward = sum(n[k] * (centre[k] - mid[k]) for k in range(3)) > 0
            self.mesh.poly(pts if inward else list(reversed(pts)), dark)
        self.mesh.set_group(None)


# ------------------------------------------------------------------ survey --
def survey_report(rdt, originals=None):
    """Evidence dump for writing a reading: cameras, collision, doors, masks."""
    from room3d_preview import camera_basis
    room = survey(rdt)
    data = rdt.read_bytes()
    print(f"# {rdt.name}: {len(room['cameras'])} cameras")
    for c in room["cameras"]:
        print(f"camera {c['index']}: origin {c['origin']} target {c['target']} fov {c['fov']}")
    for b in room["boundaries"]:
        kind = {1: "block", 3: "circle", 4: "stair?", 5: "slope?"}.get(b["type"], str(b["type"]))
        extra = f" centre ({(b['xmin'] + b['xmax']) // 2}, {(b['zmin'] + b['zmax']) // 2}) r~{(b['xmax'] - b['xmin']) // 2}" if b["type"] == 3 else ""
        print(f"collision {b['index']:2d} {kind:7s} x[{b['xmin']},{b['xmax']}] z[{b['zmin']},{b['zmax']}] flags {b['flags']}{extra}")
    # mask sprites floor-cast
    for c, cam in enumerate(room["cameras"]):
        base = 0x94 + c * 0x2C
        mask_ptr = struct.unpack_from("<i", data, base)[0]
        if not mask_ptr:
            continue
        count = struct.unpack_from("<i", data, mask_ptr)[0]
        g = mask_ptr + 4
        groups = []
        for _ in range(count):
            groups.append(struct.unpack_from("<HHhh", data, g))
            g += 8
        rec = g
        B = camera_basis(cam)
        o = np.array(cam["origin"], float)
        inv = np.linalg.inv(B)
        f = cam["fov"]
        for gi, (sc, bits, ox, oy) in enumerate(groups):
            rows = []
            for _ in range(sc):
                w0, w1, posdata, flags = struct.unpack_from("<HHHH", data, rec)
                rec += 8
                if (flags & 0xF000) == 0:
                    w, h = struct.unpack_from("<HH", data, rec)
                    rec += 4
                else:
                    w = h = (flags & 0xF1FF) >> 9
                rows.append(((w1 & 0xFF) + ox - 160, (w1 >> 8) + oy - 120, w, h))
            xs0, xs1 = min(r[0] for r in rows), max(r[0] + r[2] for r in rows)
            ys0, ys1 = min(r[1] for r in rows), max(r[1] + r[3] for r in rows)
            bottom = [r for r in rows if r[1] + r[3] == ys1]
            bx = (min(r[0] for r in bottom) + max(r[0] + r[2] for r in bottom)) / 2
            ray = inv @ np.array([bx / f, ys1 / f, 1.0])
            where = ""
            if ray[1] > 1e-6:
                p = o + ray * (-o[1] / ray[1])
                depth = (B @ (p - o))[2]
                where = f" -> floor ({p[0]:.0f}, {p[2]:.0f}) width~{(xs1 - xs0) / f * depth:.0f} top~{-(ys1 - ys0) / f * depth:.0f}"
            print(f"mask cam{c} grp{gi + 1} px x[{xs0 + 160},{xs1 + 160}] y[{ys0 + 120},{ys1 + 120}]{where}")
    if originals:
        from batch_room3d import background
        originals = Path(originals)
        originals.mkdir(parents=True, exist_ok=True)
        stage_dir = rdt.parent
        stage = int(rdt.stem[4])
        # Return stages 6/7 ship no backgrounds; the game reads stage 1/2's
        # (same room number, first digit minus five).
        sources = [(stage_dir, rdt.stem[4:7])]
        if stage in (6, 7):
            sources.append((stage_dir.parent / f"Stage{stage - 5}", f"{stage - 5}{rdt.stem[5:7]}"))
        for c in room["cameras"]:
            hits = []
            for folder, key in sources:
                name = f"rc{key.lower()}{c['index']}.pak"
                hits = [p for p in folder.iterdir() if p.name.lower() == name]
                if hits:
                    break
            if hits:
                image = background(hits[0]).resize((960, 720), Image.NEAREST)
                draw = ImageDraw.Draw(image)
                for x in range(0, 320, 20):
                    draw.line((x * 3, 0, x * 3, 719), fill=(0, 90, 90), width=1)
                    draw.text((x * 3 + 2, 2), str(x), fill=(255, 255, 0))
                for y in range(0, 240, 20):
                    draw.line((0, y * 3, 959, y * 3), fill=(0, 90, 90), width=1)
                    draw.text((2, y * 3 + 2), str(y), fill=(255, 255, 0))
                image.save(originals / f"camera{c['index']}-grid.png")
                background(hits[0]).save(originals / f"camera{c['index']}-original.png")
        print(f"originals and grids written to {originals}")


# Vertical keys per section, for readings that inherit another reading
# shifted up or down (a 2F room looking into a two-storey 1F hall).
_Y_KEYS = {
    "shell": ("floor", "ceiling"), "zone": ("ceiling", "depth", "floor"), "door": ("top", "bottom"),
    "window": ("sill",), "chandelier": ("y", "ceiling"), "arcade": ("spring", "top", "frieze", "base"),
    "column": ("top", "base"), "slab": ("top",), "stair": ("top", "base", "fill"), "beam": ("top",),
    "lamp_post": ("top",),
    "object": ("top", "bottom", "floor", "base", "y", "ceiling", "y_to", "to_y", "mantel", "seat_y", "back", "back_top",
               "headboard", "canopy", "pedestal_top", "corners", "surround_top", "spring", "crown", "cabinet",
               "shelves"),
    "painting": ("y",),
}
_Y_AT_INDEX = {"sconce": 0, "wall_lamp": 0, "light": 1}


def _shift_y(entry, keys, dy):
    if entry.get("kind") == "plant" and entry.get("style") == "ivy":
        entry["points"] = [[x, y + dy, z] for x, y, z in entry["points"]]
    if entry.get("kind") == "lathe":
        entry["profile"] = [[r, y + dy] for r, y in entry["profile"]]
        if "inner_profile" in entry:
            entry["inner_profile"] = [[r, y + dy] for r, y in entry["inner_profile"]]
    if entry.get("kind") == "taper":
        entry["levels"] = [[level[0] + dy] + list(level[1:]) for level in entry["levels"]]
    if entry.get("kind") == "pipe":
        # Pipe endpoints/bends are absolute XYZ points, unlike a rail's XZ
        # endpoints (whose height is the separate y/to_y field).
        for key in ("from", "to"):
            point = entry[key]
            entry[key] = [point[0], point[1] + dy, point[2]]
        if "via" in entry:
            entry["via"] = [[x, y + dy, z] for x, y, z in entry["via"]]
    # A great column's pedestal may give its own top (absolute height).
    if isinstance(entry.get("pedestals"), dict):
        entry["pedestals"] = {k: ({**v, "top": v["top"] + dy} if isinstance(v, dict) and "top" in v else v)
                              for k, v in entry["pedestals"].items()}
    # A quad's corners (at, u, v) are 3D points: their heights move.
    if entry.get("kind") == "quad":
        for key in ("at", "u", "v"):
            if isinstance(entry.get(key), list) and len(entry[key]) == 3:
                entry[key] = [entry[key][0], entry[key][1] + dy, entry[key][2]]
    # An arcaded wall's spans [a, b, level(s)]: the levels are heights.
    if isinstance(entry.get("frieze_spans"), list):
        entry["frieze_spans"] = [list(span[:2]) + [v + dy for v in span[2:]] for span in entry["frieze_spans"]]
    for key in keys:
        value = entry.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            entry[key] = value + dy
        elif key == "corners" and isinstance(value, list):
            entry[key] = [[v[0], v[1] + dy, v[2]] for v in value]
        elif key == "shelves" and isinstance(value, list):        # a hutch's shelf heights per bay
            entry[key] = [[y + dy for y in bay] for bay in value]
        elif isinstance(value, list) and all(isinstance(v, (int, float)) for v in value):
            entry[key] = [v + dy for v in value]


def stretch_function(rules, inverse=False, shifts=()):
    """x -> x moved by `stretch_x` rules [[at, delta], ...]: a positive delta
    moves everything at or beyond `at` outward (+x), a negative one everything
    at or below `at` (-x). `shift_x` bands [[lo, hi, delta], ...] move what
    lies inside them (lo < x < hi) by delta (a colonnade drawn in from its
    wall). The inverse maps a moved x back."""
    def f(x):
        for lo, hi, delta in shifts:
            if (lo + delta < x < hi + delta) if inverse else (lo < x < hi):
                return x - delta if inverse else x + delta
        for at, delta in rules:
            if delta > 0 and x >= (at + delta if inverse else at):
                return x - delta if inverse else x + delta
            if delta < 0 and x <= (at + delta if inverse else at):
                return x - delta if inverse else x + delta
        return x
    return f


def box_frame(spec):
    """An exemplar's `uv_box_frame = { origin = [x, y, z], x = [...], y = [...],
    z = [...] }` (Codex #220): a finite, orthonormal, right-handed frame the
    material's box UVs are taken in. Faces pick their box side by their
    normal in that frame, so the tile's vertical runs along local y on every
    side of a sloped beam. Returns (origin, x, y, z) as tuples."""
    if not isinstance(spec, dict) or set(spec) != {"origin", "x", "y", "z"}:
        raise ValueError("uv_box_frame needs exactly origin, x, y and z")
    rows = []
    for key in ("origin", "x", "y", "z"):
        row = spec[key]
        if (not isinstance(row, (list, tuple)) or len(row) != 3
                or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in row)):
            raise ValueError(f"uv_box_frame {key} needs three finite numbers")
        rows.append(tuple(float(v) for v in row))
    origin, x, y, z = rows

    def dot(a, b):
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
    cross = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
    if (any(abs(dot(a, a) - 1.0) > 1e-4 for a in (x, y, z))
            or any(abs(dot(a, b)) > 1e-4 for a, b in ((x, y), (y, z), (x, z)))):
        raise ValueError("uv_box_frame x, y and z must be orthonormal")
    if dot(cross, z) < 0:
        raise ValueError("uv_box_frame must be right-handed (x cross y = z)")
    return origin, x, y, z


def _stretch_reading(reading):
    """Widen a room (`stretch_x`): the walls beyond the thresholds and what
    hangs on them move out; the colonnades and piers inside keep their place
    (ModernLayout moves the collision and door zones the same way). Exemplar
    squares keep the original coordinates: they point at the art."""
    f = stretch_function(reading.get("stretch_x", []), shifts=reading.get("shift_x", []))
    # The frame anchors paint on the widened mesh; its source square still
    # points into the original art and must not move horizontally.
    for e in reading.get("exemplar", []):
        if isinstance(e.get("uv_origin"), list) and len(e["uv_origin"]) == 3:
            e["uv_origin"] = [f(e["uv_origin"][0]), *e["uv_origin"][1:]]
        frame = e.get("uv_box_frame")
        if isinstance(frame, dict) and isinstance(frame.get("origin"), list) and len(frame["origin"]) == 3:
            frame["origin"] = [f(frame["origin"][0]), *frame["origin"][1:]]

    def xs(values, idx):
        return [f(v) if k in idx else v for k, v in enumerate(values)]
    for z in reading.get("zone", []):
        z["box"] = xs(z["box"], (0, 2))
    for sl in reading.get("slab", []):
        sl["box"] = xs(sl["box"], (0, 2))
    for st in reading.get("stair", []):
        st["x"] = [f(v) for v in st["x"]]
    for o in reading.get("object", []) + reading.get("column", []):
        if o.get("kind") == "plant" and o.get("style") == "ivy":
            o["points"] = [[f(x), y, z] for x, y, z in o["points"]]
        if "box" in o:
            o["box"] = xs(o["box"], (0, 2))
        if isinstance(o.get("at"), list) and len(o["at"]) == 2:
            o["at"] = xs(o["at"], (0,))
        if o.get("wall") in ("east", "west") and "line" in o:
            o["line"] = f(o["line"])
        if o.get("wall") in ("north", "south") and "span" in o:
            o["span"] = [f(v) for v in o["span"]]
    for a in reading.get("arcade", []):
        if a["axis"] == "z":
            a["line"] = f(a["line"])
        else:
            a["columns"] = [f(v) for v in a.get("columns", [])]
            if "bays" in a:
                a["bays"] = [[f(p), f(q)] for p, q in a["bays"]]
            if "frieze_spans" in a:
                a["frieze_spans"] = [[f(s[0]), f(s[1])] + list(s[2:]) for s in a["frieze_spans"]]
            a["pilasters"] = [{**p, "at": f(p["at"])} if isinstance(p, dict) else f(p) for p in a.get("pilasters", [])]
    for kind in ("door", "window", "painting"):
        for d in reading.get(kind, []):
            if d.get("wall") in ("north", "south"):
                if "span" in d:
                    d["span"] = [f(v) for v in d["span"]]
                if "at" in d and not isinstance(d["at"], list):
                    d["at"] = f(d["at"])
            elif "line" in d:
                d["line"] = f(d["line"])
    for kind in ("sconce", "wall_lamp"):
        for s_ in reading.get(kind, []):
            if s_.get("wall") in ("north", "south") and isinstance(s_.get("at"), list):
                s_["at"] = [s_["at"][0], f(s_["at"][1])]
            elif "line" in s_:
                s_["line"] = f(s_["line"])
    for light in reading.get("light", []):
        light["at"] = [f(light["at"][0])] + list(light["at"][1:])
    reading["stretched"] = True
    return reading


def load_reading(path, stretch=True):
    """Parse a reading; `base = { reading = "ROOMxxxx", y = dy }` inherits that
    reading moved down by dy (its hides and backdrops are dropped), then this
    reading's sections override (tables) or extend (lists) it."""
    path = Path(path)
    reading = tomllib.loads(path.read_text())
    base_spec = reading.pop("base", None)
    if not base_spec:
        widened = stretch and (reading.get("stretch_x") or reading.get("shift_x"))
        return _stretch_reading(reading) if widened else reading
    base = load_reading(path.with_name(f"{base_spec['reading']}.toml"), stretch)
    dy = base_spec.get("y", 0)
    paint_keys = ("projection", "projection_cameras", "projection_sharpness", "projection_edge_exempt",
                  "projection_fade", "projection_facing", "tile_brightness", "untiled", "unpainted", "shiny", "vertex_headroom",
                  "exemplar")
    static = base.get("static_paint")
    # action_zone, camera_cut: slots and cameras belong to one RDT room, never to a reading built on it.
    for key in ("hide", "backdrop", "room", "title", "seed", "art_offset", "action_zone", "camera_cut", "camera_shot") + (() if static else paint_keys):
        base.pop(key, None)
    for e in base.get("exemplar", []):
        # Static paint: the base's squares, moved with it, cut from its room's art.
        e.setdefault("room", base_spec["reading"])
        e["dy"] = e.get("dy", 0) + dy
        for key in ("at", "a", "b", "uv_origin"):
            if isinstance(e.get(key), list):
                e[key] = [e[key][0], e[key][1] + dy, e[key][2]]
        frame = e.get("uv_box_frame")
        if isinstance(frame, dict) and isinstance(frame.get("origin"), list) and len(frame["origin"]) == 3:
            frame["origin"] = [frame["origin"][0], frame["origin"][1] + dy, frame["origin"][2]]
    # Things painted from the art as one picture (doors, rugs, a window marked
    # `art`): their art is the base room's, through its cameras moved with it.
    pictures = (base.get("door", []) + [w for w in base.get("window", []) if w.get("art")]
                + base.get("painting", [])
                + [o for o in base.get("object", []) if o.get("kind") == "rug" or o.get("art")]
                + [z for z in base.get("zone", []) if z.get("ceiling_art")])
    for entry in pictures:
        entry.setdefault("art_room", base_spec["reading"])
        entry["art_dy"] = entry.get("art_dy", 0) + dy
    for section, value in base.items():
        if isinstance(value, dict) and section in _Y_KEYS:
            _shift_y(value, _Y_KEYS[section], dy)
        elif isinstance(value, list):
            for entry in value:
                if section in _Y_KEYS:
                    _shift_y(entry, _Y_KEYS[section], dy)
                if section in _Y_AT_INDEX and isinstance(entry.get("at"), list):
                    entry["at"] = list(entry["at"])
                    entry["at"][_Y_AT_INDEX[section]] += dy
    merged = base
    merged["frame_dy"] = base.get("frame_dy", 0) + dy   # the storey's shift from the first reading
    for section, value in reading.items():
        if isinstance(value, dict) and isinstance(merged.get(section), dict):
            merged[section] = {**merged[section], **value}
        elif isinstance(value, list) and isinstance(merged.get(section), list):
            merged[section] = merged[section] + value
        else:
            merged[section] = value
    return merged


def _art_from(value):
    """A door's borrowed picture: `N` is door N of this room, "ROOMxxxx:N"
    door N of another room's build (built beside this one, before it)."""
    if value is None or isinstance(value, dict):
        return None
    if isinstance(value, str) and ":" in value:
        room, index = value.split(":")
        return f"../{room.lower()}/doorart-{int(index)}.png"
    return f"doorart-{int(value)}.png"


class ArtSource:
    """The cameras and HD backgrounds of this room or another (a door or a
    square written in this reading but seen best by another room's cameras),
    in this reading's frame: that room's `art_offset`, then the shift `dy`."""

    def __init__(self, builder, rdt):
        from room3d_render import default_hd_root
        self.mode = art_source_mode(builder.reading)
        self.builder, self.rdt = builder, Path(rdt)
        self.hd_root = default_hd_root() if self.mode == "hd" else None
        self.own = builder.reading["room"]
        self.art = {}

    def cameras(self, room=None, dy=0):
        room = room or self.own
        if room == self.own:
            cams, offset = self.builder.cameras, self.builder.reading.get("art_offset")
        else:
            cams = survey(self.rdt.parents[1] / f"Stage{room[4]}" / f"{room}.RDT")["cameras"]
            offset = load_reading(Path(__file__).resolve().parents[1] / "room3d" / "readings" / f"{room}.toml").get("art_offset")
        out = {}
        for c in cams:
            c = dict(c)
            shift = [o + (dy if k == 1 else 0) for k, o in enumerate(offset or (0, 0, 0))]
            c["origin"] = [v + d for v, d in zip(c["origin"], shift)]
            c["target"] = [v + d for v, d in zip(c["target"], shift)]
            out[c["index"]] = c
        return out

    def image(self, room, index):
        from room3d_render import art_path, load_rgb
        room = room or self.own
        if self.mode == "original" and (
                not isinstance(room, str) or not re.fullmatch(r"ROOM[1-7][0-9A-F]{3}", room)
                or isinstance(index, bool) or not isinstance(index, (int, np.integer))
                or not 0 <= index <= 255):
            raise ValueError("original art needs a room identity and integer camera index")
        if (room, index) not in self.art:
            if self.mode == "original":
                from pak_view import PakDecoder, parse_tim
                stage = int(room[4])
                file_stage = stage - 5 if stage > 5 else stage
                path = self.rdt.parents[1] / f"Stage{file_stage}" / f"RC{file_stage}{room[5:7]}{index:X}.pak"
                if path.is_file():
                    raw = path.read_bytes()
                    if raw[:4] != b'\x10\x00\x00\x00':
                        raw = PakDecoder(raw).run()
                    pixels, width, height, _, _ = parse_tim(raw, 0)
                    if width <= 0 or height <= 0 or len(pixels) != width * height:
                        raise ValueError("incomplete original background")
                    # Preserve native pixels and dimensions. Sampling already
                    # maps image dimensions onto the logical camera viewport.
                    self.art[(room, index)] = np.asarray([p[:3] for p in pixels], dtype=np.float32).reshape(height, width, 3)
                else:
                    self.art[(room, index)] = None
            else:
                path = art_path(int(room[4]), int(room[5:7], 16), index, self.hd_root, None)
                self.art[(room, index)] = load_rgb(path) if path else None
        return self.art[(room, index)]


def paint_door_leaves(builder, rdt, out, path=None):
    """Texture the `doorart`/`flatart` leaves from the HD art of the cameras
    that see them (room3d_door_art): a leaf inherited from a base reading, or
    given another room, uses that room's cameras and art."""
    if not builder.door_leaves:
        return
    # A leaf with a `picture` takes a generated image from the texture library
    # (a whole rug redrawn at 4K from its art), not a rectified view.
    for leaf in [leaf for leaf in builder.door_leaves if leaf.get("picture")]:
        picture = load_picture(leaf["picture"], TEXTURE_LIBRARY)
        if leaf.get("picture_mirror"):
            # A library picture's leaf runs along +x or +z whatever way the wall
            # faces, so on a south or east wall it reads mirrored; opt-in so the
            # pictures already authored for that (or symmetric) stay as they are.
            picture = picture.transpose(Image.FLIP_LEFT_RIGHT)
        images.save(picture, out / leaf["map"])
        print(f"{leaf['material']}: library picture {leaf['picture']}")
    leaves = [leaf for leaf in builder.door_leaves if not leaf.get("picture")]
    if not leaves:
        return
    import room3d_door_art
    source = ArtSource(builder, rdt)
    occluders = builder.mesh.lines
    if path and (builder.reading.get("stretch_x") or builder.reading.get("shift_x")):
        # A widened room: what hides a door in the art (a column) stands where
        # the cameras saw it, so occlusion is tested in the room as it was.
        original = Builder(load_reading(path, stretch=False), rdt)
        occluders = original.build().lines
    shares = room3d_door_art.paint(
        out, leaves, occluders,
        lambda leaf: source.cameras(leaf.get("art_room"), leaf.get("art_dy", 0)),
        lambda leaf, index: source.image(leaf.get("art_room"), index))
    for material, share in shares.items():
        print(f"{material}: {share:.0%} of the leaf from the art")


# Seamless material textures generated from the HD art for the new meshes
# (build/texgen/make_texture.py), outside git like the HD backgrounds: kept
# in the repository's ignored assets/ folder (assets/room3d-textures) beside
# the game data, out of build/ where scratch output is cleaned. Format and
# lookup: tools/texture_library.py.
TEXTURE_LIBRARY = texture_library()


def _checker_tile(tile, e, source, cameras, build_patch_texture, namespace):
    """A two-tone tiled floor (exemplar `checker`): the exemplar's own
    rectangle (at, a, b) is one tile, `checker = {camera, at, a, b, gain}` a
    tile of the other tone (`gain` sets its light against the first's). The texture is 2 x 2 tiles, the first tone at the UV
    frame's origin cell and diagonally opposite, the other tone in the two
    other cells; each repeat is a mirror of its tile so no two neighbours
    are the same picture. Needs a UV frame whose uv_period is 2 tiles."""
    other = e["checker"]
    if not isinstance(other, dict) or not {"at", "a", "b"} <= set(other):
        raise ValueError("exemplar checker needs at, a and b of the other tile")
    if "uv_period" not in e:
        raise ValueError("exemplar checker needs a UV frame with uv_period of two tiles")
    camera = other.get("camera", e["camera"])
    image = source.image(e.get("room"), camera)
    patch = namespace(origin=np.array(other["at"], float), a=np.array(other["a"], float), b=np.array(other["b"], float))
    second, _ = build_patch_texture(patch, cameras[camera], image, flatten_light=e.get("flatten_light", True))
    if second is None:
        raise ValueError(f"{e['material']}: its checker tile is behind camera {camera}")
    n = tile.shape[0] // 2
    first = tile[:n, :n]
    m = second.shape[0] // 2
    flat = second[:m, :m] * other.get("gain", 1.0)   # the other tone relative to the first
    if m != n:
        flat = np.asarray(Image.fromarray(np.clip(flat, 0, 255).astype(np.uint8)).resize((n, n), Image.BILINEAR), float)
    top = np.concatenate([first, flat[:, ::-1]], axis=1)
    bottom = np.concatenate([flat[::-1], first[::-1, ::-1]], axis=1)
    return np.concatenate([top, bottom], axis=0)


def _scalar_library_grout(pixels, e):
    """Joints on a library texture (exemplar `grout = {width, color,
    every}`): one slab per texture, its joint round the edge (half on each
    side as it wraps); with `every` (room units) the texture holds
    tile / every slabs a side, each a different piece of the stone, so
    neighbouring slabs do not repeat. With `boards = true` the joints run
    only down the texture (floorboards, `every` apart, along its grain)
    and each board has one butt joint across it, staggered from its
    neighbours'. `butts` puts that many butt joints on each board (shorter
    boards), and `tones` (0..1) gives every piece between them its own
    brightness, scattered that much about the texture's, as boards cut from
    different planks are."""
    out = np.asarray(pixels, np.float32).copy()
    n = out.shape[0]
    g = e["grout"]
    color = g.get("color", (30, 30, 30))
    half = max(1, int(round(g["width"] / e["tile"] * n / 2)))
    count = max(1, int(round(e["tile"] / g.get("every", e["tile"]))))
    lines = sorted({(k * n // count + i) % n for k in range(count) for i in range(-half, half)})
    out[:, lines] = color
    if not g.get("boards"):
        out[lines, :] = color
        return out.astype(np.uint8)
    butts, tones = g.get("butts", 1), g.get("tones", 0.0)
    rng = np.random.default_rng(count * 7919 + butts)
    for k in range(count):
        cols = range(k * n // count + half, (k + 1) * n // count - half)
        starts = sorted(int(((k * 0.618 + 0.21) % 1.0 + m / butts + (rng.uniform(-0.12, 0.12) / butts if butts > 1 else 0.0)) % 1.0 * n)
                        for m in range(butts))
        if tones:
            for m, y0 in enumerate(starts):
                y1 = starts[(m + 1) % butts] + (n if m + 1 == butts else 0)
                rows = [(y0 + i) % n for i in range(y1 - y0)]
                out[np.ix_(rows, cols)] *= 1.0 + tones * rng.uniform(-1.0, 1.0)
        for y in starts:
            rows = [(y + i) % n for i in range(-half, half)]
            out[np.ix_(rows, cols)] = color
    return np.clip(out, 0, 255).astype(np.uint8)



def _library_grout_sizes(e):
    """Validate physical [across, up] periods and optional per-axis widths."""
    def pair(value, name):
        values = value if isinstance(value, (list, tuple)) else [value, value]
        if (len(values) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float))
                                  or not math.isfinite(v) or v <= 0 for v in values)):
            raise ValueError(f"library grout {name} needs one or two finite positive numbers")
        return tuple(float(v) for v in values)
    g = e.get("grout")
    if not isinstance(g, dict) or "width" not in g:
        raise ValueError("library grout needs {width, color}")
    tile = pair(e.get("tile"), "tile")
    width = pair(g["width"], "width")
    every = pair(g.get("every", tile), "every")
    if any(w >= min(t, step) for w, t, step in zip(width, tile, every)):
        raise ValueError("library grout width must be smaller than its tile and joint spacing")
    color = g.get("color", (30, 30, 30))
    if (not isinstance(color, (list, tuple)) or len(color) != 3
            or any(isinstance(v, bool) or not isinstance(v, (int, float))
                   or not math.isfinite(v) or not 0 <= v <= 255 for v in color)):
        raise ValueError("library grout color needs three finite 0..255 values")
    if not isinstance(g.get("boards", False), bool):
        raise ValueError("library grout boards must be boolean")
    butts, tones = g.get("butts", 1), g.get("tones", 0.0)
    if isinstance(butts, bool) or not isinstance(butts, int) or not 1 <= butts <= 256:
        raise ValueError("library grout butts must be an integer in 1..256")
    if isinstance(tones, bool) or not isinstance(tones, (int, float)) or not math.isfinite(tones) or not 0 <= tones <= 1:
        raise ValueError("library grout tones must be finite in 0..1")
    if "source_joint" in g:
        joint = g["source_joint"]
        if (not isinstance(joint, (list, tuple)) or len(joint) != 2
                or any(isinstance(v, bool) or not isinstance(v, (int, float))
                       or not math.isfinite(v) or not 0 < v < 1 for v in joint)):
            raise ValueError("library grout source_joint needs normalized interior [u, v]")
        if "color" in g or g.get("boards") or g.get("butts", 1) != 1 or g.get("tones", 0):
            raise ValueError("source_joint copies source pixels; omit color, boards, butts and tones")
        if every != tile:
            raise ValueError("source_joint only supports one wrapped joint per tile")
    return tile, width, every, color



def _source_joint_grout(pixels, e, tile, width):
    """Copy a body's existing joint and weathered shoulders to its wrap.
    source_joint=[u,v] locates the interior vertical/horizontal cross.
    width is the complete copied weathering band in room units, not just
    the narrow dark core. No resampling or generative pixels are used.
    """
    source = np.asarray(pixels)
    if source.ndim != 3 or source.shape[2] != 3 or not min(source.shape[:2]):
        raise ValueError("source_joint needs a nonempty RGB image")
    height, across = source.shape[:2]
    hx = max(1, int(round(width[0] / tile[0] * across / 2)))
    hy = max(1, int(round(width[1] / tile[1] * height / 2)))
    u, v = e["grout"]["source_joint"]
    cx, cy = int(round(u * across)), int(round(v * height))
    if cx - hx < 0 or cx + hx > across or cy - hy < 0 or cy + hy > height:
        raise ValueError("source_joint weathering band extends outside the source image")
    dx, dy = np.arange(-hx, hx), np.arange(-hy, hy)
    tx, ty = dx % across, dy % height
    sx, sy = cx + dx, cy + dy
    out = source.copy()
    out[:, tx] = source[:, sx]
    out[ty, :] = source[sy, :]
    # All four wrap-corner quadrants meet as the actual source cross.
    out[np.ix_(ty, tx)] = source[np.ix_(sy, sx)]
    return out.astype(np.uint8)

def _library_grout(pixels, e):
    """World-unit grout, including rectangular periods and per-axis width.
    Existing scalar cases retain the original computation byte-for-byte.
    Width is the full joint: half is placed at each side of a wrap boundary.
    """
    tile, width, every, color = _library_grout_sizes(e)
    g = e["grout"]
    if "source_joint" in g:
        return _source_joint_grout(pixels, e, tile, width)
    if not any(isinstance(v, (list, tuple)) for v in (e["tile"], g["width"], g.get("every", e["tile"]))):
        return _scalar_library_grout(pixels, e)
    out = np.asarray(pixels, np.float32).copy()
    if out.ndim != 3 or out.shape[2] != 3 or not min(out.shape[:2]):
        raise ValueError("library grout pixels must be a nonempty RGB image")
    height, across = out.shape[:2]
    hx = max(1, int(round(width[0] / tile[0] * across / 2)))
    hy = max(1, int(round(width[1] / tile[1] * height / 2)))
    ratios = [t / step for t, step in zip(tile, every)]
    if any(not math.isfinite(ratio) or ratio > resolution
           for ratio, resolution in zip(ratios, (across, height))):
        raise ValueError("library grout spacing is finer than the image can represent")
    nx, ny = (max(1, int(round(ratio))) for ratio in ratios)
    xs = sorted({(k * across // nx + i) % across for k in range(nx) for i in range(-hx, hx)})
    out[:, xs] = color
    if not g.get("boards"):
        ys = sorted({(k * height // ny + i) % height for k in range(ny) for i in range(-hy, hy)})
        out[ys, :] = color
        return out.astype(np.uint8)
    butts, tones = g.get("butts", 1), g.get("tones", 0.0)
    rng = np.random.default_rng(nx * 7919 + butts)
    for k in range(nx):
        cols = range(k * across // nx + hx, (k + 1) * across // nx - hx)
        starts = sorted(int(((k * 0.618 + 0.21) % 1.0 + m / butts + (rng.uniform(-0.12, 0.12) / butts if butts > 1 else 0.0)) % 1.0 * height)
                        for m in range(butts))
        if tones:
            for m, y0 in enumerate(starts):
                y1 = starts[(m + 1) % butts] + (height if m + 1 == butts else 0)
                rows = [(y0 + i) % height for i in range(y1 - y0)]
                out[np.ix_(rows, cols)] *= 1.0 + tones * rng.uniform(-1.0, 1.0)
        for y in starts:
            rows = [(y + i) % height for i in range(-hy, hy)]
            out[np.ix_(rows, cols)] = color
    return np.clip(out, 0, 255).astype(np.uint8)


def _grout_tile(tile, e):
    """Joints round every tile of a static texture (exemplar `grout = {width,
    color}`): the texture is a 2 x 2 mirror of the square, each quadrant one
    tile, so a line `width` room units wide (half on each side of the edge)
    goes round each quadrant. For a joint-free square of a tiled floor whose
    joints the art's camera does not place on a grid."""
    g = e["grout"]
    if not isinstance(g, dict) or "width" not in g:
        raise ValueError("exemplar grout needs {width, color}")
    n = tile.shape[0]
    half = max(1, int(round(g["width"] / (2 * e["side"]) * (n / 2))))
    colour = np.asarray(g.get("color", (30, 30, 30)), float)
    out = tile.copy()
    lines = [i % n for k in (0, n // 2) for i in range(k - half, k + half)]
    out[lines, :] = colour
    out[:, lines] = colour
    return out


def cut_static_tiles(builder, rdt, out):
    """Static paint: each tiled material's texture is its square of art, cut
    the way the runtime cuts it (room3d_render.build_patch_texture)."""
    if not builder.static_tiles:
        return
    from types import SimpleNamespace
    from room3d_render import build_patch_texture, screen_of
    source = ArtSource(builder, rdt)
    written = {}
    for name, e in builder.static_tiles.items():
        spec = builder.palette.spec.get(name)
        if not spec or "map" not in spec:
            continue
        if "texture" in e:
            # A seamless high-resolution texture made for the new mesh from
            # the HD art (build/texgen). Materials that take the same one
            # (a `like` alias) share its file: the runtime uploads it once.
            key = (e["texture"], e.get("texture_size"), repr(e.get("grout")), e.get("contrast"), e.get("gain"))
            if key in written:
                images.discard(out / spec["map"])   # its own procedural copy, now unused
                spec["map"] = written[key]
                print(f"{name}: shares {written[key]}")
                continue
            written[key] = spec["map"]
            image = load_picture(e["texture"], TEXTURE_LIBRARY)
            if e.get("texture_size") and image.size[0] != e["texture_size"]:
                ts = e["texture_size"]   # keep the picture's aspect: a [across, up] tile need not be square
                image = image.resize((ts, max(1, round(ts * image.size[1] / image.size[0]))), Image.LANCZOS)
            if "grout" in e:
                image = Image.fromarray(_library_grout(np.asarray(image), e))
            if "contrast" in e or "gain" in e:
                alpha = image.getchannel("A") if image.mode == "RGBA" else None    # leaf cards
                image = image.convert("RGB")
                a_ = np.asarray(image, np.float32)
                mean = a_.reshape(-1, 3).mean(axis=0)
                levels = np.repeat(np.arange(256, dtype=np.float32)[:, None], 3, axis=1)   # every 8-bit value once
                levels = (mean + (levels - mean) * e.get("contrast", 1.0)) * e.get("gain", 1.0)
                image = image.point(np.clip(levels, 0, 255).astype(np.uint8).T.ravel().tolist())
                if alpha is not None:
                    image.putalpha(alpha)
            images.save(image, out / spec["map"])
            print(f"{name}: library texture {e['texture']} ({image.size[0]} px over {e['tile']} units)")
            continue
        cameras = source.cameras(e.get("room"), e.get("dy", 0))
        image = source.image(e.get("room"), e["camera"])
        if image is None or e["camera"] not in cameras:
            if name.split(".")[0] in SOLIDS:
                raise ValueError(f"{name}: no art for its explicit static square")
            print(f"{name}: no art for its square, procedural kept")
            continue
        x, y, z = e["at"]
        side = e["side"]
        patch = SimpleNamespace(origin=np.array([x, y, z], float),
                                a=np.array(e.get("a", [x + side, y, z]), float),
                                b=np.array(e.get("b", [x, y, z + side]), float))
        tile, density = build_patch_texture(patch, cameras[e["camera"]], image,
                                            flatten_light=e.get("flatten_light", True))
        if tile is None:
            if name.split(".")[0] in SOLIDS:
                raise ValueError(f"{name}: its explicit static square is behind camera {e['camera']}")
            print(f"{name}: its square is behind camera {e['camera']}, procedural kept")
            continue
        if "checker" in e:
            tile = _checker_tile(tile, e, source, cameras, build_patch_texture, SimpleNamespace)
        if "gain" in e:
            # A square cut from shade, the material lighter in the art elsewhere.
            tile = np.minimum(tile * e["gain"], 255.0)
        if "grout" in e:
            tile = _grout_tile(tile, e)
        if "contrast" in e:
            # Calm a square whose light still varies across it (bands repeating).
            mean = tile.reshape(-1, 3).mean(axis=0)
            tile = mean + (tile - mean) * e["contrast"]
        images.save(Image.fromarray(np.clip(tile, 0, 255).astype(np.uint8)), out / spec["map"])
        print(f"{name}: tile cut from {e.get('room') or builder.reading['room']} camera {e['camera']} ({density:.2f} px/unit)")


def apply_headroom_gains(mesh, spec, out, clip=0.02):
    """`vertex_headroom`: move each static material's brightness from its
    vertex colours into its texture (Mesh.headroom_gains), the gain capped
    so no more than `clip` of the texture's texels saturate, in a file of
    its own per material (materials can share a library map)."""
    caps = {}
    for material in {m for _, m, _ in mesh.raw_light}:
        entry = spec.get(material)
        if entry and "map" in entry and images.exists(out / entry["map"]):
            red, green, blue = images.load(out / entry["map"]).convert("RGB").split()
            peak = np.asarray(ImageChops.lighter(ImageChops.lighter(red, green), blue), np.float32)
            caps[material] = max(1.0, 255.0 / max(float(np.percentile(peak, 100 * (1 - clip))), 1.0))
    gains = mesh.headroom_gains(caps=caps)
    for material, gain in sorted(gains.items()):
        entry = spec[material]
        levels = np.clip(np.arange(256, dtype=np.float32) * gain, 0, 255).astype(np.uint8)   # every 8-bit value once
        name = material.replace(".", "-") + "-lit.png"
        images.save(images.load(out / entry["map"]).convert("RGB").point(levels.tolist() * 3), out / name)
        entry["map"] = name
        print(f"{material}: vertex headroom x{gain:.2f} moved into its texture")


def action_zone_lines(reading):
    """`[[action_zone]]` { slot, x, z, width, depth }: the zone of the room's
    action record in that runtime slot (door or action, g_RoomActionTable
    index) replaced on its loaded copy, in the original room's coordinates
    (ModernLayout then widens it like any other zone); its lock, destination
    and type stay as the RDT has them. For a door the art makes wider than
    the original zone. Optional `modern_only = true` emits a separate scoped
    directive; absent/false preserves the exact legacy line. Lines of .layout."""
    lines, slots, modern_count = [], set(), 0
    for z in reading.get("action_zone", []):
        if not isinstance(z, dict):
            raise ValueError("action_zone must contain tables")
        modern_only = z.get("modern_only", False)
        if not isinstance(modern_only, bool):
            raise ValueError("action_zone modern_only must be true or false")
        values = [z.get(k) for k in ("slot", "x", "z", "width", "depth")]
        if (set(z) - {"slot", "x", "z", "width", "depth", "modern_only"}
                or any(isinstance(v, bool) or not isinstance(v, int) for v in values)):
            raise ValueError("action_zone needs integer slot, x, z, width and depth")
        slot, x, zz, w, d = values
        if not (0 <= slot < 24) or slot in slots:
            raise ValueError("action_zone slot must be 0..23 and given once")
        if x < 0 or zz < 0 or w < 1 or d < 1 or x + w > 32767 or zz + d > 32767:
            raise ValueError("action_zone must lie within 0..32767 and have a size")
        slots.add(slot)
        if modern_only:
            modern_count += 1
            if modern_count > 8:
                raise ValueError("action_zone allows at most eight modern-only slots")
        directive = "zone_modern" if modern_only else "zone"
        lines.append(f"{directive} {slot} {x} {zz} {w} {d}\n")
    return lines


def camera_cut_lines(reading):
    """`[[camera_cut]]` { camera, x, z, width, depth }: in modern world mode
    the fixed camera counts as active in this floor area. Room scripts start
    scenes on a camera cut; the free camera can see the scene before it."""
    lines = []
    for c in reading.get("camera_cut", []):
        keys = ("camera", "x", "z", "width", "depth")
        if not isinstance(c, dict) or set(c) != set(keys) or any(type(c[k]) is not int for k in keys):
            raise ValueError("camera_cut needs integer camera, x, z, width and depth")
        camera, x, z, w, d = (c[k] for k in keys)
        if not 0 <= camera < 32 or x < 0 or z < 0 or w < 1 or d < 1:
            raise ValueError("camera_cut needs a camera 0..31 and an area with a size")
        lines.append(f"cut {camera} {x} {z} {w} {d}\n")
    if len(lines) > 8:
        raise ValueError("camera_cut allows at most eight areas")
    return lines


def camera_shot_lines(reading):
    """`[[camera_shot]]` { camera, from, to }: in modern world mode a scripted
    scene on this fixed camera is framed from here instead. For close-ups whose
    art was drawn to a scale of its own. A second one of the same camera
    is used while somebody other than the player speaks."""
    lines = []
    for c in reading.get("camera_shot", []):
        ok = isinstance(c, dict) and set(c) == {"camera", "from", "to"} and type(c["camera"]) is int
        if not ok or any(len(c[k]) != 3 or any(type(v) is not int for v in c[k]) for k in ("from", "to")):
            raise ValueError("camera_shot needs an integer camera and integer from and to points")
        if not 0 <= c["camera"] < 32 or c["from"] == c["to"]:
            raise ValueError("camera_shot needs a camera 0..31 and two different points")
        lines.append("shot " + " ".join(str(v) for v in (c["camera"], *c["from"], *c["to"])) + "\n")
    if len(lines) > 8:
        raise ValueError("camera_shot allows at most eight shots")
    return lines


def compact_obj_lines(lines):
    """Lossless indexed OBJ (reading `compact_obj = true`, Codex #226): each
    distinct serialized `v` line (position and vertex colour, exactly as
    written) and each distinct `vt` line is kept once, at its first use, and
    the faces' references are remapped to them in the same order. Every
    other line keeps its place; faces decode to exactly the same positions,
    colours and UVs. Returns (lines, vertices, uvs)."""
    out, v_index, vt_index, v_map, vt_map = [], {}, {}, [], []
    for line in lines:
        if line.startswith("v "):
            if line not in v_index:
                v_index[line] = len(v_index) + 1
                out.append(line)
            v_map.append(v_index[line])
        elif line.startswith("vt "):
            if line not in vt_index:
                vt_index[line] = len(vt_index) + 1
                out.append(line)
            vt_map.append(vt_index[line])
        elif line.startswith("f "):
            refs = []
            for token in line.split()[1:]:
                parts = token.split("/")
                if not parts[0].isdigit() or (len(parts) > 1 and parts[1] and not parts[1].isdigit()):
                    raise ValueError("compact_obj needs positive face indices")
                ref = str(v_map[int(parts[0]) - 1])
                if len(parts) > 1:
                    ref += "/" + (str(vt_map[int(parts[1]) - 1]) if parts[1] else "")
                    if len(parts) > 2:
                        ref += "/" + parts[2]
                refs.append(ref)
            out.append("f " + " ".join(refs))
        else:
            out.append(line)
    return out, len(v_index), len(vt_index)


def build_reading(path, rdt, out, originals=None, previews=True, companions=True):
    """previews: camera pictures, the compare sheet and the edge scores.
    companions: .r1p files, which only an unpacked OBJ install reads."""
    with images.deferred():
        return _build_reading(path, rdt, out, originals, previews, companions)


def _build_reading(path, rdt, out, originals, previews, companions):
    reading = load_reading(path)
    builder = Builder(reading, rdt)
    mesh = builder.build()
    out.mkdir(parents=True, exist_ok=True)
    name = reading["room"].lower()
    (out / f"{name}.cameras").write_text(builder.hides_text())
    layout = out / f"{name}.layout"
    zones = action_zone_lines(reading) + camera_cut_lines(reading) + camera_shot_lines(reading)
    if reading.get("stretch_x") or reading.get("shift_x") or zones:
        # ModernLayout (src/game/ModernLayout.cpp): the same widening for the
        # room's collision, its door zones and the arrivals of doors into it;
        # and the action zones the reading redraws.
        layout.write_text("RE1LAYOUT 1\n"
                          + "".join(f"shift_x {int(lo)} {int(hi)} {int(d)}\n" for lo, hi, d in reading.get("shift_x", []))
                          + "".join(f"stretch_x {int(at)} {int(d)}\n" for at, d in reading.get("stretch_x", []))
                          + "".join(zones))
    elif layout.exists():
        layout.unlink()
    write_mtl(out, name, builder.palette.spec)
    builder.palette.write_textures(out, reading.get("seed", 1))
    paint_door_leaves(builder, rdt, out, path)
    cut_static_tiles(builder, rdt, out)
    started = {entry["map"] for entry in builder.palette.spec.values() if "map" in entry}
    if mesh.headroom:
        apply_headroom_gains(mesh, builder.palette.spec, out)
    write_mtl(out, name, builder.palette.spec)   # again: shared library maps renamed some materials' files
    compact = reading.get("compact_obj", False)
    if not isinstance(compact, bool):
        raise ValueError("compact_obj must be true or false")
    lines, vertex_count = mesh.lines, mesh.vertex_count
    if compact:
        # After the headroom gains (they address mesh.lines by index): the
        # vertex colours are final.
        lines, vertex_count, _ = compact_obj_lines(mesh.lines)
    # The runtime keeps a texture of at most 4096 x 4096 pixels
    # (Room3D.cpp kMaxTexturePixels); a bigger one stays a blurred preview.
    for entry in builder.palette.spec.values():
        if "map" in entry and images.exists(out / entry["map"]):
            im = images.load(out / entry["map"])
            if im.width * im.height > 4096 * 4096:
                raise SystemExit(f"{entry['map']} is {im.width} x {im.height}: over the Room3D texture limit")
    # A map replaced by a later step is not written; door and picture leaves
    # are, because another room's reading can borrow them (art_from).
    final = {entry["map"] for entry in builder.palette.spec.values() if "map" in entry}
    images.flush(out, {name for name in started if name not in final and not name.startswith(("doorart", "flatart"))})
    # The runtime can present source-keyed 512px previews on a cold install
    # while full 4K materials stream in the background. Reused map names only
    # need one companion. Small maps already decode quickly in the loader.
    from room3d_texture_preview import write_preview_companion
    for texture_name in {} if not companions else {entry["map"] for entry in builder.palette.spec.values() if "map" in entry}:
        picture = out / texture_name
        if picture.exists():
            write_preview_companion(picture)
    (out / f"{name}.obj").write_text("\n".join(lines) + "\n", encoding="ascii")
    size = (out / f"{name}.obj").stat().st_size
    print(f"{out / (name + '.obj')}: {mesh.triangles} triangles, {vertex_count} vertices, {size} bytes")
    # The runtime takes 200000 triangles and 400000 vertices after the
    # projection split, which roughly doubles a mesh. A static-paint room is
    # never split (nothing is projected): it may use the loader's whole budget.
    split = 1 if reading.get("static_paint") else 2
    if (size > 24 * 1024 * 1024 * (2 // split) or mesh.triangles * split > 190000
            or vertex_count * split > 380000):
        raise SystemExit("exceeds the Room3D loader limits")
    # Port addition: one authored physical rig for gameplay and scripted shots.
    # Profiles are opt-in; unrelated room exports keep their existing bytes.
    from room3d_mansion_lighting import export_profile, profile_path
    profiles = Path(__file__).resolve().parents[1] / "room3d" / "lighting"
    profile = profile_path(profiles, reading["room"])
    if profile.exists():
        export_profile(profile, Path(path).parent, Path(rdt).resolve().parents[2],
                       out / f"{name}.lights")
    if not previews:
        return out / f"{name}.obj"
    cameras = len(builder.room["cameras"])
    preview(out, name, rdt)
    for camera, factor in reading.get("shade", {}).items():
        shot = out / f"preview-camera{int(camera)}.png"
        if shot.exists():
            pixels = np.asarray(Image.open(shot).convert("RGB"), dtype=float) * factor
            Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8)).save(shot)
    if originals:
        print(compare_sheet(out, name, originals, cameras))
        for camera, precision, recall in edge_agreement(out, name, originals, cameras):
            print(f"camera {camera}: edge precision {precision:.2f} recall {recall:.2f}")
    return out / f"{name}.obj"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("survey", help="print the evidence for a room and write gridded originals")
    s.add_argument("rdt", type=Path)
    s.add_argument("--originals", type=Path, help="write camera*-original.png and camera*-grid.png here")
    b = sub.add_parser("build", help="build a mesh from a reading")
    b.add_argument("reading", type=Path)
    b.add_argument("--rdt", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--originals", type=Path, help="camera*-original.png for compare.png and edge scores")
    args = parser.parse_args()
    if args.command == "survey":
        survey_report(args.rdt, args.originals)
    else:
        build_reading(args.reading, args.rdt, args.out, args.originals)


if __name__ == "__main__":
    main()
