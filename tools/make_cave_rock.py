#!/usr/bin/env python3
"""Draws the raw rock pictures of the caves: broken faces and cracks, no courses.

    make_cave_rock.py [--out DIR] [--size 2048]

Writes cave-raw (yellow-olive), cave-raw-green and cave-raw-grey into the
texture library. All repeat without a seam. The rock is a height field
of tilted, broken planes at four sizes; its light comes from that height, so
the picture and the relief cut from it (tools/room3d_relief.py) agree.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from texture_library import QUALITY, texture_library  # noqa: E402


def wrapped_noise(size, cells, rng):
    """Smooth noise, about 0 with deviation 1, `cells` across, without a seam."""
    n = ndimage.zoom(rng.standard_normal((cells, cells)), size / cells, order=3, mode="grid-wrap", grid_mode=True)
    return (n - n.mean()) / n.std()


def broken_planes(size, count, tilt, step, stretch, warp, rng):
    """Each cell is a plane of its own height and slant. Returns the height and
    how far a point lies from the next cell (0 on a crack)."""
    y, x = np.mgrid[0:size, 0:size] / size
    x, y = (x + warp[0]) % 1, (y + warp[1]) % 1
    seeds = rng.random((count, 2))
    around = np.concatenate([seeds + (i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    scale = np.array([1.0, stretch])
    distance, near = cKDTree(around * scale).query(np.stack([x.ravel(), y.ravel()], 1) * scale, k=2, workers=2)
    cell = near[:, 0] % count
    slant = rng.normal(0, tilt, (count, 2)) + [0, tilt * 0.5]    # they lean out over the ones below
    level = rng.normal(0, step, count)      # small ones bend into each other more than they break
    offset = np.stack([x.ravel(), y.ravel()], 1) - around[near[:, 0]]
    height = level[cell] + (offset * slant[cell]).sum(1) * np.sqrt(count)
    return height.reshape(size, size), ((distance[:, 1] - distance[:, 0]) * np.sqrt(count)).reshape(size, size)


def rock(size, seed, stretch=1.5):
    """(height, shade 0..1) of one face of raw rock."""
    rng = np.random.default_rng(seed)
    warp = [wrapped_noise(size, 6, rng) * 0.013 + wrapped_noise(size, 24, rng) * 0.0045 for _ in range(2)]
    height, cracks = np.zeros((size, size)), np.ones((size, size))
    for count, amount, tilt, step in ((9, 1.0, 1.5, 1.0), (46, 0.52, 1.5, 0.7), (260, 0.24, 1.6, 0.16), (1500, 0.09, 1.5, 0.06)):
        planes, edge = broken_planes(size, count, tilt, step, stretch, warp, rng)
        height += planes * amount
        if count < 100:                      # some of the borders have opened
            open_ = np.clip(wrapped_noise(size, 9, rng) * 0.8 - 0.05, 0, 1)
            cracks = np.minimum(cracks, 1 - open_ * np.clip(1 - edge / 0.055, 0, 1))
    height += 0.020 * wrapped_noise(size, 170, rng) + 0.009 * wrapped_noise(size, 512, rng)
    height -= 0.25 * (1 - cracks)
    soft = ndimage.gaussian_filter(height, size / 1400, mode="wrap")
    unit = size / 2048
    dx = (np.roll(soft, -1, 1) - np.roll(soft, 1, 1)) / 2 / unit
    dy = (np.roll(soft, -1, 0) - np.roll(soft, 1, 0)) / 2 / unit
    # Light from above, a little from the left; steps would else be lines of black.
    dx, dy = np.tanh(dx * 26) * 1.2, np.tanh(dy * 26) * 1.2
    light = (0.62 + 0.22 * dx + 0.52 * dy) / np.sqrt(1 + dx * dx + dy * dy)
    hollow = sum(np.clip(ndimage.gaussian_filter(height, s * unit, mode="wrap") - height, 0, 1.0) for s in (14, 45, 120)) / 3
    shade = np.clip(light, 0.10, 1) * (1 - 0.85 * np.clip(hollow * 1.7, 0, 0.95)) * (0.22 + 0.78 * cracks)
    return height, np.clip(shade, 0, 1)


def paint(height, shade, base, stain, moss, seed):
    """Colours: `base` mottled towards `stain`; `moss` (colour, amount) on ledges."""
    size = len(shade)
    rng = np.random.default_rng(seed + 1)
    patches = np.clip(0.5 + 0.32 * wrapped_noise(size, 5, rng) + 0.22 * wrapped_noise(size, 19, rng), 0, 1)[..., None]
    grain = 1 + 0.045 * wrapped_noise(size, 700, rng) + 0.06 * wrapped_noise(size, 90, rng)
    colour = np.array(base) * (1 - patches) + np.array(stain) * patches
    if moss:
        up = np.clip((np.roll(height, -6, 0) - np.roll(height, 6, 0)) * 4, 0, 1)
        grow = np.clip(0.55 * wrapped_noise(size, 8, rng) + 0.35 * wrapped_noise(size, 60, rng) + up - 0.35, 0, 1) * moss[1]
        colour = colour * (1 - grow[..., None]) + np.array(moss[0]) * grow[..., None]
    picture = colour * (shade * grain)[..., None] ** 0.9
    return Image.fromarray((np.clip(picture, 0, 1) * 255).astype(np.uint8))


def pictures(size):
    """{name: picture}"""
    height, shade = rock(size, 307)
    olive = ((0.62, 0.57, 0.43), (0.42, 0.41, 0.30), ((0.40, 0.46, 0.18), 0.30))
    green = ((0.47, 0.52, 0.42), (0.30, 0.37, 0.29), ((0.24, 0.40, 0.18), 0.5))
    grey = ((0.56, 0.56, 0.57), (0.36, 0.36, 0.38), None)
    found = {name: paint(height, shade, *colours, 307)
             for name, colours in (("cave-raw", olive), ("cave-raw-green", green), ("cave-raw-grey", grey))}
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--size", type=int, default=2048)
    args = parser.parse_args()
    out = args.out or texture_library()
    for name, picture in pictures(args.size).items():
        picture.save(out / f"{name}.webp", quality=QUALITY, method=5)
        print(out / f"{name}.webp")


if __name__ == "__main__":
    main()
