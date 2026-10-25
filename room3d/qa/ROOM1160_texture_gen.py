#!/usr/bin/env python3
"""Rebuild the living-room's faded diamond wallpaper at 4K.

RC1160/RC1161 supply the cream/olive colour and broad soft diamond scale.
Their pre-rendered wall pixels include directional light and perspective, so
the repeatable grain and diamond are reconstructed in texture space instead
of enlarging a small photograph patch.
"""
from pathlib import Path
import argparse

import numpy as np
from PIL import Image


SIZE = 4096


def periodic_noise(rng, cells):
    grid = rng.normal(0, 32, (cells + 1, cells + 1)).astype(np.float32)
    grid[-1, :-1] = grid[0, :-1]
    grid[:-1, -1] = grid[:-1, 0]
    grid[-1, -1] = grid[0, 0]
    return np.asarray(Image.fromarray(grid, "F").resize((SIZE, SIZE), Image.Resampling.BICUBIC), np.float32)


def build(reference, output):
    source = np.asarray(Image.open(reference).convert("RGB"), np.float32)
    # An unobstructed upper wall patch in RC1161, away from the pictures.
    colour = np.median(source[95:180, 430:570].reshape(-1, 3), axis=0)
    base = colour * 1.48 + np.array([0, 12, 29], np.float32)
    rng = np.random.default_rng(1160)
    broad = periodic_noise(rng, 17)
    medium = periodic_noise(rng, 65)
    fine = periodic_noise(rng, 257)
    # The photographed diamonds have diffuse, worn edges, not solid rules.
    axis = np.arange(SIZE, dtype=np.float32)
    x, y = np.meshgrid(axis, axis)
    warp = broad * 1.5
    period = SIZE / 2.0
    first = np.mod(x + y + warp * SIZE / 4096.0, period)
    second = np.mod(x - y - warp * SIZE / 4096.0, period)
    first = np.minimum(first, period - first)
    second = np.minimum(second, period - second)
    rim = np.exp(-np.square(np.minimum(first, second) / (125.0 * SIZE / 4096.0)))
    grain = broad * 0.20 + medium * 0.12 + fine * 0.055 + rng.normal(0, 1.1, (SIZE, SIZE)).astype(np.float32)
    tone = grain - rim * 30.0
    rgb = np.empty((SIZE, SIZE, 3), np.uint8)
    for channel, shade in enumerate((1.0, 0.96, 0.88)):
        rgb[..., channel] = np.clip(base[channel] + tone * shade, 0, 255).astype(np.uint8)
    output.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb, "RGB").save(output, optimize=True)
    print(f"{output}: source median {colour.round().astype(int).tolist()}, {SIZE}px periodic diamond")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", type=Path, default=Path("assets/hd-backgrounds/Stage1/RC1161.webp"))
    ap.add_argument("--out", type=Path, default=Path("assets/room3d-textures/r1160-cream-diamond-v2.png"))
    args = ap.parse_args()
    build(args.reference, args.out)
