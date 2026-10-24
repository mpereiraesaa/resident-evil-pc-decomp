#!/usr/bin/env python3
"""Sculpted eagle-and-globe stand for ROOM1110 (6110), the dressing room.

From the HD art RC1110 (east) and RC1111 (west): a cubist stylised eagle in
dark faceted stone, wings raised to cradle the globe: an octagonal two-step
plinth, a diamond-faceted stem flaring into the body, a hooded head under
the globe, and two feather-notched wing blades sweeping up and round the
sphere. The globe itself is not part of the asset: the reading's one-globe
chandelier (radius 560 at y -2720) already draws and lights it; this stand
is shaped round that sphere. One material group (stone).

Asset axes: Y up from the floor, the eagle's chest towards +Z (the wings
flank the globe seen from the front), 3010 tall to the wing tips.

    sculpt_eagle_stand.py --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, frames_along, loft, prism, ring, rot_y, rot_z, smoothstep, tube  # noqa: E402

STONE = "stone"
GLOBE_C = np.array([0.0, 2720.0, 0.0])
GLOBE_R = 560.0


def octagon(r, phase=0.0):
    return [(r * math.cos(phase + k * math.pi / 4), r * math.sin(phase + k * math.pi / 4)) for k in range(8)]


def plinth(s):
    for r, y0, h, ph in ((740, 0, 150, 0), (700, 150, 110, 0), (620, 260, 160, math.pi / 8), (540, 420, 110, 0)):
        s.add(*prism(octagon(r, ph), (0, y0, 0), (1, 0, 0), (0, 0, -1), h, centred=False), STONE, f"plinth{y0}")


def stem(s):
    # Diamond facets: octagonal rings whose phase alternates every section.
    spec = [(520, 330), (640, 250), (820, 182), (1000, 152), (1180, 150), (1360, 172), (1520, 222), (1680, 290), (1780, 330)]
    secs = [ring((0, y, 0), r, r * 0.9, 8, phase=(k % 2) * math.pi / 8) for k, (y, r) in enumerate(spec)]
    s.add(*loft(secs), STONE, "stem")
    # Four shallow flutes / root ridges spreading onto the plinth.
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        path = np.array([[330 * math.cos(a), 530, 330 * math.sin(a)], [230 * math.cos(a), 760, 230 * math.sin(a)],
                         [170 * math.cos(a), 1000, 170 * math.sin(a)]])
        s.add(*tube(path, [70, 48, 0], 6), STONE, f"root{k}")


def body(s):
    # Faceted breast and shoulders, rising to a hooded head under the globe.
    # The globe (centre y 2720, radius 560) hangs down to y 2160: the body's
    # shoulders stop under it and the small head sits below its south pole,
    # visible, its crown just touching the sphere (Codex, eagle contact).
    spec = [(1760, 300, 230, 0), (1860, 360, 270, 0.5), (1960, 400, 290, 0), (2040, 360, 270, 0.5),
            (2100, 260, 210, 0), (2140, 150, 150, 0.5)]
    secs = [ring((0, y, 20), rx, rz, 8, phase=ph * math.pi / 4) for y, rx, rz, ph in spec]
    s.add(*loft(secs), STONE, "body")
    # Head: a faceted hood forward of the shoulders, with a hooked beak,
    # under and in front of the globe's south pole.
    secs = [ring((0, 1900, 180), 120, 120, 6), ring((0, 2000, 200), 150, 140, 6, phase=math.pi / 6),
            ring((0, 2090, 180), 110, 110, 6), np.array([[0, 2140, 160]])]
    s.add(*loft(secs), STONE, "head")
    beak = np.array([[0, 2040, 300], [0, 1980, 390], [0, 1900, 430]])
    s.add(*tube(beak, [60, 42, 0], 6), STONE, "beak")


def wing(s, side):
    """One wing blade: inner edge an arc round the globe, outer edge a
    larger arc notched into feather tips; a thick slab tilted outward."""
    inner, outer = [], []
    for t in np.linspace(-0.3, 1.75, 12):              # angle from below the globe up past its equator
        inner.append((side * (GLOBE_R + 40) * math.sin(t), GLOBE_C[1] - (GLOBE_R + 40) * math.cos(t)))
    tips = np.linspace(-0.15, 1.9, 7)
    for i, t in enumerate(tips):
        r = GLOBE_R + 250 + (90 if i % 2 else 0)        # alternate tips and notches
        outer.append((side * r * math.sin(t), GLOBE_C[1] - r * math.cos(t)))
    outline = inner + outer[::-1]
    V, F = prism(outline, (0, 0, 0), (1, 0, 0), (0, 1, 0), 130)
    # tilt the blade outward about the vertical and lean it back a little
    R = rot_y(math.radians(side * 22))
    s.add(V @ R.T, F, STONE, f"wing{side}")
    # A second, shorter feather layer behind the first, offset back.
    inner2 = [(side * (GLOBE_R + 120) * math.sin(t), GLOBE_C[1] - (GLOBE_R + 120) * math.cos(t)) for t in np.linspace(-0.2, 1.3, 8)]
    outer2 = [(side * (GLOBE_R + 330 + (70 if i % 2 else 0)) * math.sin(t), GLOBE_C[1] - (GLOBE_R + 330 + (70 if i % 2 else 0)) * math.cos(t))
              for i, t in enumerate(np.linspace(-0.1, 1.4, 5))]
    V, F = prism(inner2 + outer2[::-1], (0, 0, -150), (1, 0, 0), (0, 1, 0), 110)
    s.add(V @ R.T, F, STONE, f"wing-back{side}")
    # Feather ridges: raised quills radiating from the wing root to each tip,
    # on the front face of the main blade.
    for i, t in enumerate(tips):
        if i % 2:
            continue
        r_tip = GLOBE_R + 250 + 90 * 0 - 10
        root = np.array([side * (GLOBE_R + 120) * math.sin(t * 0.9 + 0.05), GLOBE_C[1] - (GLOBE_R + 120) * math.cos(t * 0.9 + 0.05), 68.0])
        tip = np.array([side * r_tip * math.sin(t), GLOBE_C[1] - r_tip * math.cos(t), 68.0])
        path = np.array([root, (root + tip) / 2 + np.array([0, 0, 10]), tip])
        V, F = tube(path, [22, 18, 0], 6, ellipse=(1.0, 0.5))
        s.add(V @ R.T, F, STONE, f"quill{side}{i}")


def build():
    s = Sculpt()
    plinth(s)
    stem(s)
    body(s)
    for side in (-1, 1):
        wing(s, side)
    return s


# ------------------------------------------------------------------ V3 --
# Codex's V2 critique (room3d/qa/EAGLE_V2_SOURCE_CRITIQUE_20261024.json in
# its eagle worktree): in both original USA cameras the carved wings cradle
# only the globe's LOWER hemisphere (cam0 tips at native y 104..110, right
# edge ~150; cam1 y 93..102, right edge ~219), so V2's blades rising past the
# equator were too tall and too wide. V3 rebuilds the bird as a goblet of
# layered feathers: a smooth carved bowl (the body) on a fluted stem with six
# talon roots, primaries rising round the sphere to a rim below its equator,
# shorter coverts overlapping them outside, a tail of three long feathers
# down the back of the stem, and a bowed head with a hooked beak in front of
# the sphere's south pole. The globe stays the reading's chandelier (centre
# y 2720, radius 560); every triangle keeps >= CLEAR from it. Fine carving
# (feather count, brow, breast lappets, tail) is inferred: the 320x240
# originals do not resolve it.

CLEAR = 30.0                      # minimum gap from the globe, asset units


def sphere_radius_at(y, extra=0.0):
    """Horizontal radius of the globe (plus `extra`) at height y, 0 outside it."""
    d = (GLOBE_R + extra) ** 2 - (y - GLOBE_C[1]) ** 2
    return math.sqrt(d) if d > 0 else 0.0


def soft_max(a, b, k=40.0):
    return k * math.log(math.exp(a / k) + math.exp(b / k)) if abs(a - b) < 30 * k else max(a, b)


def feather(s, name, phi, half_angle, y0, y_tip, r0, r_lip, thick, ridge, lift=0.0, skew=0.0, n=18, flare=60.0, across=5):
    """One carved feather on the goblet: a curved blade following the circle
    of radius r(u) round the vertical axis at azimuth `phi` (0 = the chest,
    +Z), from (y0, r0) up to its apex at `y_tip`, kept outside the globe by
    CLEAR. The section is a lens: flat inside, a raised rachis ridge outside,
    widest two thirds up, pointed tip skewed by `skew` (fraction of the half
    width). `lift` pushes the whole blade outward (an outer layer)."""
    secs = []
    for i in range(n):
        u = i / (n - 1)
        y = y0 + (y_tip - y0) * u
        goblet = r0 + (r_lip - r0) * math.sin(u * math.pi / 2)
        r_in = soft_max(goblet, sphere_radius_at(y, CLEAR + 12) + 4) + lift + flare * smoothstep((u - 0.7) / 0.3)
        if i == n - 1:
            a = phi + skew * half_angle
            secs.append(np.array([[r_in * math.sin(a), y, r_in * math.cos(a)]]) + np.array([math.sin(a), 0, math.cos(a)]) * thick * 0.5)
            break
        w = half_angle * (0.42 + 0.58 * math.sin(min(1.0, u / 0.68) * math.pi / 2)) * (1 - 0.82 * smoothstep((u - 0.68) / 0.32))
        c = phi + skew * half_angle * smoothstep((u - 0.5) / 0.5)
        t = thick * (1 - 0.45 * u)
        rid = ridge * (1 - 0.6 * u)
        pts = []
        if across == 5:                                   # V3: faceted lens
            inner = (-1, -0.5, 0, 0.5, 1)
            outer = ((1, 0.0), (0.55, 0.55), (0, 1.0), (-0.55, 0.55), (-1, 0.0))
            edge = lambda v: 0.35 if abs(v) == 1 else 1.0
        else:                                             # V4: rounded lens, curved vanes either side of the rachis
            inner = tuple(np.linspace(-1, 1, across))
            outer = tuple((v, (1 - abs(v)) ** 1.6) for v in np.linspace(1, -1, across + 2))
            edge = lambda v: 0.3 + 0.7 * math.sqrt(max(0.0, 1 - v * v))
        for v in inner:                                   # inner face
            a = c + v * w
            pts.append((r_in * math.sin(a), y, r_in * math.cos(a)))
        for v, extra in outer:                            # outer face, ridge at the rachis
            a = c + v * w
            rr = r_in + t * edge(v) + rid * extra
            pts.append((rr * math.sin(a), y, rr * math.cos(a)))
        secs.append(np.array(pts))
    s.add(*loft(secs, cap_start=True, cap_end=False), STONE, name)


def plinth_v3(s):
    for r, y0, h, ph in ((740, 0, 150, 0), (700, 150, 110, 0), (620, 260, 160, math.pi / 8), (540, 420, 110, 0)):
        s.add(*prism(octagon(r, ph), (0, y0, 0), (1, 0, 0), (0, 0, -1), h, centred=False), STONE, f"plinth{y0}")


def fluted_ring(y, r, n=24, flutes=8, depth=0.07, cz=0.0, rz_scale=1.0):
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    rr = r * (1 + depth * np.cos(flutes * a))
    return np.column_stack([rr * np.sin(a), np.full(n, y), cz + rr * rz_scale * np.cos(a)])


def stem_v3(s):
    spec = [(525, 300), (620, 235), (780, 180), (960, 150), (1160, 140), (1340, 158), (1500, 205), (1640, 270)]
    s.add(*loft([fluted_ring(y, r) for y, r in spec]), STONE, "stem")
    # Six talon roots gripping the plinth top (y 530), curving out and down.
    for k in range(6):
        a = k * math.pi / 3 + math.pi / 6
        d = np.array([math.sin(a), 0.0, math.cos(a)])
        pts = [d * 130 + [0, 1080, 0], d * 210 + [0, 860, 0], d * 320 + [0, 680, 0], d * 420 + [0, 560, 0], d * 470 + [0, 522, 0]]
        path = catmull_rom(np.array(pts), 10)
        s.add(*tube(path, np.interp(np.linspace(0, 1, 10), [0, 0.5, 0.85, 1], [62, 52, 34, 0]), 7, ellipse=(1.0, 0.65)),
              STONE, f"talon{k}")


def body_v3(s):
    """The bowl: breast deeper in front (+Z), shoulders under the wings, a
    flat-ish top under the globe's south pole (y 2160) kept CLEAR below it."""
    top = GLOBE_C[1] - GLOBE_R - CLEAR - 6
    spec = [(1580, 250, 1.10), (1720, 315, 1.16), (1860, 372, 1.2), (1980, 405, 1.22), (2070, 410, 1.2),
            (top - 25, 370, 1.12), (top, 300, 1.05)]
    secs = [fluted_ring(y, r, n=32, flutes=16, depth=0.025, cz=30 * (y - 1580) / 600, rz_scale=sz) for y, r, sz in spec]
    s.add(*loft(secs), STONE, "body")
    # Breast feathers: four staggered rows of overlapping pointed lappets,
    # half sunk into the chest so they read as carved scales.
    ys, rs = [y_ for y_, _, _ in spec], [r_ * sz for _, r_, sz in spec]
    for row, (y, count) in enumerate(((1740, 4), (1830, 5), (1920, 4), (2010, 5))):
        r = np.interp(y, ys, rs) + 30 * (y - 1580) / 600
        for j in range(count):
            a = (j - (count - 1) / 2) * 0.24
            d = np.array([math.sin(a), 0, math.cos(a)])
            base = d * (r - 34) + [0, y + 60, 0]
            mid = d * (r + 6) + [0, y - 5, 0]
            tip = d * (r - 6) + [0, y - 70, 0]
            s.add(*tube(np.array([base, mid, tip]), [52, 44, 0], 8, ellipse=(1.0, 0.34)), STONE, f"lappet{row}{j}")


def head_v3(s):
    """A bowed eagle head on a short neck in front of the globe's south pole,
    looking forward and down: cranium, heavy brow ridges over the eyes, a
    hooked upper mandible and a short lower one. Inferred carving."""
    neck = np.array([[0, 2010, 330], [0, 2090, 390], [0, 2150, 450]])
    s.add(*tube(neck, [150, 135, 118], 12), STONE, "neck")
    # Cranium: sections along the head's axis (forward and slightly down).
    axis_o = np.array([0.0, 2170.0, 440.0])
    fwd = np.array([0.0, -0.25, 1.0]); fwd /= np.linalg.norm(fwd)
    up = np.cross(fwd, [1.0, 0, 0]); up = -up / np.linalg.norm(up)
    side = np.array([1.0, 0, 0])
    a = np.linspace(0, 2 * math.pi, 16, endpoint=False)
    secs = []
    for t, rx, ry in ((-70, 70, 70), (-30, 112, 108), (30, 128, 118), (95, 118, 104), (150, 92, 86), (190, 64, 70)):
        c = axis_o + fwd * t
        secs.append(c + rx * np.cos(a)[:, None] * side + ry * np.sin(a)[:, None] * up)
    secs.append((axis_o + fwd * 210)[None])
    s.add(*loft(secs), STONE, "cranium")
    # Upper mandible: lofted along a curve that runs forward and hooks down.
    base = axis_o + fwd * 165
    ctrl = np.array([base, base + fwd * 70 + up * 6, base + fwd * 125 - up * 18, base + fwd * 150 - up * 70, base + fwd * 138 - up * 125])
    path = catmull_rom(ctrl, 12)
    T, N, B = frames_along(path)
    widths = np.interp(np.linspace(0, 1, 12), [0, 0.4, 0.75, 1], [60, 48, 26, 0])
    heights = np.interp(np.linspace(0, 1, 12), [0, 0.4, 0.75, 1], [62, 50, 30, 0])
    secs = []
    for i in range(12):
        if widths[i] <= 0:
            secs.append(path[i][None])
            continue
        # keep the section's "width" axis on world X so the beak stays upright
        wx = side - T[i] * (side @ T[i]); wx /= np.linalg.norm(wx)
        wy = np.cross(T[i], wx)
        secs.append(path[i] + widths[i] * np.cos(a)[:, None] * wx + heights[i] * np.sin(a)[:, None] * wy)
    s.add(*loft(secs), STONE, "beak")
    lower = np.array([base - up * 40 + fwd * 10, base - up * 58 + fwd * 70, base - up * 66 + fwd * 112])
    s.add(*tube(lower, [40, 28, 0], 8, ellipse=(1.0, 0.6)), STONE, "jaw")
    # Brow ridges and eyes (one each side).
    for sd in (-1, 1):
        brow = np.array([axis_o + fwd * 150 + up * 52 + side * sd * 40, axis_o + fwd * 100 + up * 82 + side * sd * 92,
                         axis_o + fwd * 30 + up * 74 + side * sd * 112])
        s.add(*tube(brow, [26, 30, 0], 7, ellipse=(1.0, 0.6)), STONE, f"brow{sd}")
        eye = axis_o + fwd * 92 + up * 36 + side * sd * 104
        s.add(*ellipsoid(eye, (22, 20, 22), 5, 10), STONE, f"eye{sd}")


def wings_v3(s, tip_y=2380, lip=500, flare=15.0):
    """Per side: four primaries (the inner, longer layer) round the bowl
    from the shoulder (55 deg from the chest) to the back, three shorter
    coverts overlapping them outside, a scapular row lower still."""
    for sd in (-1, 1):
        for k, (deg, half, dy) in enumerate(((52, 0.36, -30), (88, 0.40, 0), (124, 0.40, -10), (160, 0.36, -45))):
            feather(s, f"primary{sd}{k}", sd * math.radians(deg), half, 1640, tip_y + dy, 255, lip, 62, 26,
                    skew=sd * 0.35, flare=flare)
        for k, (deg, half, dy) in enumerate(((70, 0.34, 0), (106, 0.36, 0), (142, 0.36, -15))):
            feather(s, f"covert{sd}{k}", sd * math.radians(deg), half, 1700, tip_y - 170 + dy, 285, lip - 40, 50, 20,
                    lift=48, skew=sd * 0.3, n=14, flare=flare * 0.6)
        for k, deg in enumerate((62, 92, 122, 152)):
            feather(s, f"scapular{sd}{k}", sd * math.radians(deg), 0.30, 1620, 2050, 270, 430, 40, 14,
                    lift=88, skew=sd * 0.25, n=10, flare=0.0)


def tail_v3(s):
    """Three long tail feathers down the back of the stem (-Z), fanned."""
    for k, a in enumerate((-0.32, 0.0, 0.32)):
        d = np.array([math.sin(math.pi + a), 0.0, math.cos(math.pi + a)])
        pts = [d * 360 + [0, 1720, 0], d * 300 + [0, 1480, 0], d * 245 + [0, 1220, 0], d * 225 + [0, 1020 + 40 * abs(k - 1), 0]]
        path = catmull_rom(np.array(pts), 12)
        s.add(*tube(path, np.interp(np.linspace(0, 1, 12), [0, 0.25, 0.8, 1], [70, 82, 60, 0]), 8, ellipse=(1.0, 0.32)),
              STONE, f"tail{k}")


def build_v3(tip_y=2380, lip=500, flare=15.0):
    s = Sculpt()
    plinth_v3(s)
    stem_v3(s)
    tail_v3(s)
    body_v3(s)
    wings_v3(s, tip_y, lip, flare)
    head_v3(s)
    return s


# ------------------------------------------------------------------ V4 --
# Codex's V3 component review (EAGLE_V3_COMPONENT_REVIEW_20261024.md):
# (1) head_v3 built its "up" as -cross(fwd, X), which points DOWN, so the
#     beak hooked upward and the brow/eyes/jaw sat on the wrong side;
# (2) library_mesh centres the x/z footprint bounds, and the V3 beak (z 789)
#     pushed them 24.7 off the foot. V4 fixes the basis and keeps every part
#     inside the plinth's +-740 footprint, so `at` is the foot centre again.
#     It also rounds the feather sections (less faceting), same frame/globe.

def head_v4(s, axis_o=(0.0, 2150.0, 420.0)):
    """Bowed head on a short neck in front of the globe's south pole,
    looking forward and down; hooked upper mandible curling DOWN, short lower
    jaw, brow ridges over the eyes. Inferred carving."""
    axis_o = np.asarray(axis_o, float)
    fwd = np.array([0.0, -0.25, 1.0]); fwd /= np.linalg.norm(fwd)
    side = np.array([1.0, 0, 0])
    up = np.cross(fwd, side); up /= np.linalg.norm(up)          # (0, 0.97, 0.24): really up
    assert up[1] > 0.9
    neck = np.array([[0, axis_o[1] - 150, axis_o[2] - 110], [0, axis_o[1] - 70, axis_o[2] - 50], [0, axis_o[1] - 15, axis_o[2] + 5]])
    s.add(*tube(neck, [150, 136, 118], 16), STONE, "neck")
    a = np.linspace(0, 2 * math.pi, 20, endpoint=False)
    secs = []
    for t, rx, ry in ((-60, 70, 66), (-25, 108, 100), (25, 124, 112), (85, 116, 100), (140, 90, 80), (178, 62, 62)):
        c = axis_o + fwd * t
        secs.append(c + rx * np.cos(a)[:, None] * side + ry * np.sin(a)[:, None] * up)
    secs.append((axis_o + fwd * 198)[None])
    s.add(*loft(secs), STONE, "cranium")
    # Upper mandible: forward from the cere, then curling down and back.
    base = axis_o + fwd * 150 - up * 8
    ctrl = np.array([base, base + fwd * 60 + up * 4, base + fwd * 105 - up * 22, base + fwd * 122 - up * 72, base + fwd * 102 - up * 122])
    path = catmull_rom(ctrl, 14)
    T, _, _ = frames_along(path)
    u = np.linspace(0, 1, 14)
    widths = np.interp(u, [0, 0.4, 0.75, 1], [58, 46, 24, 0])
    heights = np.interp(u, [0, 0.4, 0.75, 1], [64, 50, 28, 0])
    secs = []
    for i in range(14):
        if widths[i] <= 0:
            secs.append(path[i][None])
            continue
        wx = side - T[i] * (side @ T[i]); wx /= np.linalg.norm(wx)
        wy = np.cross(T[i], wx)
        secs.append(path[i] + widths[i] * np.cos(a)[:, None] * wx + heights[i] * np.sin(a)[:, None] * wy)
    s.add(*loft(secs), STONE, "beak")
    lower = np.array([base - up * 46 + fwd * 4, base - up * 62 + fwd * 52, base - up * 70 + fwd * 88])
    s.add(*tube(lower, [40, 28, 0], 10, ellipse=(1.0, 0.6)), STONE, "jaw")
    for sd in (-1, 1):
        brow = np.array([axis_o + fwd * 140 + up * 50 + side * sd * 36, axis_o + fwd * 92 + up * 78 + side * sd * 84,
                         axis_o + fwd * 25 + up * 72 + side * sd * 104])
        s.add(*tube(brow, [26, 30, 0], 10, ellipse=(1.0, 0.6)), STONE, f"brow{sd}")
        eye = axis_o + fwd * 86 + up * 34 + side * sd * 98
        s.add(*ellipsoid(eye, (22, 20, 22), 6, 12), STONE, f"eye{sd}")


def wings_v4(s, tip_y=2380, lip=500, flare=15.0):
    for sd in (-1, 1):
        for k, (deg, half, dy) in enumerate(((52, 0.36, -30), (88, 0.40, 0), (124, 0.40, -10), (160, 0.36, -45))):
            feather(s, f"primary{sd}{k}", sd * math.radians(deg), half, 1640, tip_y + dy, 255, lip, 62, 26,
                    skew=sd * 0.35, flare=flare, n=22, across=7)
        for k, (deg, half, dy) in enumerate(((70, 0.34, 0), (106, 0.36, 0), (142, 0.36, -15))):
            feather(s, f"covert{sd}{k}", sd * math.radians(deg), half, 1700, tip_y - 170 + dy, 285, lip - 40, 50, 20,
                    lift=48, skew=sd * 0.3, n=16, flare=flare * 0.6, across=7)
        for k, deg in enumerate((62, 92, 122, 152)):
            feather(s, f"scapular{sd}{k}", sd * math.radians(deg), 0.30, 1620, 2050, 270, 430, 40, 14,
                    lift=88, skew=sd * 0.25, n=12, flare=0.0, across=7)


def build_v4(tip_y=2380, lip=500, flare=15.0, head_at=(0.0, 2150.0, 420.0)):
    s = Sculpt()
    plinth_v3(s)
    stem_v3(s)
    tail_v3(s)
    body_v3(s)
    wings_v4(s, tip_y, lip, flare)
    head_v4(s, head_at)
    return s


def globe_clearance(V, F):
    """Exact minimum distance from the globe's surface to every triangle
    (negative = penetration), asset units."""
    P = GLOBE_C
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    best = np.full(len(F), np.inf)
    # closest point on each triangle to P (Ericson's region test, vectorised)
    ab, ac, ap = B - A, C - A, P - A
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = P - B; d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = P - C; d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    denom = np.where(np.abs(va + vb + vc) < 1e-12, 1e-12, va + vb + vc)
    v = vb / denom; w = vc / denom
    Q = A + ab * v[:, None] + ac * w[:, None]
    def seg(X, Y):
        d = Y - X
        t = np.clip(((P - X) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
        return X + d * t[:, None]
    cands = [Q, seg(A, B), seg(B, C), seg(C, A)]
    inside = (va >= 0) & (vb >= 0) & (vc >= 0)
    for i, X in enumerate(cands):
        dist = np.linalg.norm(X - P, axis=1)
        best = np.minimum(best, np.where(inside | (i > 0), dist, np.inf))
    return float(best.min() - GLOBE_R)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--version", type=int, choices=(2, 3, 4), default=4)
    ap.add_argument("--name")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = {2: build, 3: build_v3, 4: build_v4}[args.version]().validate()
    name = args.name or f"sculpt-eagle-stand-v{args.version}"
    if args.version >= 3:
        V, F, _ = s.arrays()
        print("globe clearance", round(globe_clearance(V, F), 2), "maxY", float(V[:, 1].max()))
    HD = Path(__file__).resolve().parents[4] / "assets/hd-backgrounds"
    s.save_bundle(out, name, [HD / "Stage1/RC1110.webp", HD / "Stage1/RC1111.webp"], "tools/sculpt_eagle_stand.py", args.notes)
    print(name, s.stats())
    if args.preview:
        c = (0, 1500, 0)
        s.preview(out / f"{name}-preview.png", views=[((0, 1500, 5200), c), ((-5200, 1500, 0), c),
                                                       ((0, 1500, -5200), c), ((0, -2600, 1400), (0, 1600, 0))], size=(800, 1100))


if __name__ == "__main__":
    main()
