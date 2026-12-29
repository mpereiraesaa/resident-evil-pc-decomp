#!/usr/bin/env python3
"""Sculpted stuffed birds of prey for the trophy room 7150 (west wall).

From the 7150 originals (cams 1, 5, 6): a gnarled bough mounted on the wall
with a perched hawk at its end, a smaller perched bird on a hanging branch,
and a swooping hawk below with its wings spread. Groups: wood (the bough
and branch), plumage (bodies, wings, tails), dark (beaks, eyes, talons).

Asset axes: the wall is z = 0 (the mount), the room +Z, Y up from the
lowest wing tip. Modelled at the reading's box size (2300 tall, ~1200 out
from the wall).

    sculpt_birds.py --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, plate, ring, rot_x, rot_y, rot_z, tube  # noqa: E402


def frame(forward, up=(0, 1, 0)):
    f = np.asarray(forward, float)
    f /= np.linalg.norm(f)
    u = np.asarray(up, float)
    u = u - f * (u @ f)
    u /= np.linalg.norm(u)
    r = np.cross(f, u)
    return np.column_stack([r, u, f])        # columns: right, up, forward


def hawk(s, at, forward, size=1.0, spread=False, name="hawk"):
    """A bird of prey at `at` (its breast's centre) looking along `forward`.
    `spread`: wings open wide (swooping); else folded along the back."""
    R = frame(forward)
    at = np.asarray(at, float)

    def put(V, F, group, part):
        s.add(V @ R.T * 1 + at, F, group, f"{name}-{part}")

    k = size
    # Body: breast fuller below, tapering to the tail root.
    secs = [ring((0, 0, -170 * k), 40 * k, 36 * k, 12), ring((0, -10 * k, -90 * k), 78 * k, 70 * k, 12),
            ring((0, -14 * k, 0), 96 * k, 90 * k, 12), ring((0, 0, 90 * k), 84 * k, 80 * k, 12),
            ring((0, 20 * k, 160 * k), 50 * k, 46 * k, 12), np.array([[0, 30 * k, 190 * k]])]
    secs = [sec @ rot_x(math.radians(90)).T if sec.shape[0] > 1 else sec for sec in secs]
    V, F = loft([np.array([[0, 0, -200 * k]])] + secs)
    put(V, F, "plumage", "body")
    put(*ellipsoid((0, 70 * k, 200 * k), (54 * k, 56 * k, 64 * k), 8, 12), "plumage", "head")
    put(*tube(np.array([[0, 60 * k, 250 * k], [0, 50 * k, 285 * k], [0, 30 * k, 300 * k]]), [20 * k, 14 * k, 0], 6), "dark", "beak")
    for side in (-1, 1):
        put(*ellipsoid((side * 40 * k, 84 * k, 236 * k), (10 * k, 10 * k, 10 * k), 4, 8), "dark", f"eye{side}")
    # Tail: a fan of feathers behind, a thick plate.
    u = np.linspace(-1, 1, 7)
    v = np.linspace(0, 1, 4)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    tail = np.stack([U * (30 + 70 * Vv) * k, (-10 - 60 * Vv) * k, (-180 - 190 * Vv) * k], -1)
    put(*plate(tail, 10 * k), "plumage", "tail")
    # Wings.
    for side in (-1, 1):
        u = np.linspace(0, 1, 9)
        v = np.linspace(0, 1, 5)
        U, Vv = np.meshgrid(u, v, indexing="ij")
        if spread:
            span = 520 * k
            notch = 1 + 0.25 * (np.cos(U * 7 * math.pi) * (U > 0.55)) * Vv
            x = side * (70 + U * span) * k
            y = (30 + 40 * np.sin(U * math.pi)) * k
            z = (90 - U * 60) * k - Vv * (170 + 120 * U) * k * notch
        else:
            x = side * (60 + 48 * np.sin(U * math.pi) + 10 * Vv) * k
            y = (40 - 20 * U - 60 * Vv) * k
            z = (140 - 400 * U) * k
        put(*plate(np.stack([x, y, z], -1), 14 * k), "plumage", f"wing{side}")
    # Legs and talons gripping below the breast.
    for side in (-1, 1):
        leg = np.array([[side * 34 * k, -60 * k, 20 * k], [side * 40 * k, -120 * k, 10 * k], [side * 44 * k, -150 * k, 30 * k]])
        put(*tube(leg, [14 * k, 12 * k, 10 * k], 6), "plumage", f"leg{side}")
        for t in (-1, 0, 1):
            toe = np.array([[side * 44 * k, -150 * k, 30 * k], [side * (44 + 20 * t) * k, -170 * k, (60 + 10 * abs(t)) * k],
                            [side * (44 + 30 * t) * k, -160 * k, (80 + 10 * abs(t)) * k]])
            put(*tube(toe, [7 * k, 6 * k, 0], 5), "dark", f"toe{side}{t}")


def bough(s):
    # Main bough from the wall mount out into the room, rising, then a fork.
    main = catmull_rom([(0, 1420, 0), (140, 1380, 300), (300, 1330, 620), (360, 1300, 900), (330, 1360, 1100)], 14)
    s.add(*tube(main, np.interp(np.linspace(0, 1, 14), [0, 0.5, 1], [58, 44, 26]), 8), "wood", "bough")
    s.add(*ellipsoid((0, 1420, 10), (130, 150, 40), 6, 12), "wood", "mount")
    fork = catmull_rom([(300, 1330, 620), (120, 1520, 660), (-120, 1650, 640), (-260, 1700, 620)], 10)
    s.add(*tube(fork, np.interp(np.linspace(0, 1, 10), [0, 1], [34, 16]), 7), "wood", "fork")
    twig = catmull_rom([(300, 1330, 620), (420, 1150, 760), (520, 980, 840)], 8)
    s.add(*tube(twig, np.interp(np.linspace(0, 1, 8), [0, 1], [26, 0]), 6), "wood", "twig")
    # Hanging branch for the second bird: a short perch under two cords.
    perch = np.array([[-380, 1760, 560], [-250, 1780, 640], [-120, 1740, 700]])
    s.add(*tube(perch, [18, 22, 14], 7), "wood", "perch")
    for x, z in ((-330, 580), (-150, 690)):
        s.add(*tube(np.array([[x, 1770, z], [x, 2300, z]]), [4, 4], 4), "dark", f"cord{x}")


def build():
    s = Sculpt()
    bough(s)
    hawk(s, (330, 1560, 1100), (0.2, -0.1, 1.0), 1.0, False, "hawk")
    hawk(s, (-250, 1960, 640), (-0.6, -0.2, 0.8), 0.72, False, "falcon")
    hawk(s, (180, 760, 700), (0.3, -0.5, 0.8), 1.05, True, "swoop")
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-birds-of-prey")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = build().validate()
    EV = Path(__file__).resolve().parents[3] / "room3d-readings-final/evidence"
    s.save_bundle(out, args.name, [EV / f"room7150/camera{c}-original.png" for c in (1, 5, 6)], "tools/sculpt_birds.py", args.notes)
    print(args.name, s.stats())
    if args.preview:
        c = (50, 1300, 600)
        s.preview(out / f"{args.name}-preview.png", views=[((50, 1300, 3600), c), ((-3000, 1300, 700), c),
                                                            ((2400, 2200, 2600), c), ((50, -300, 2400), (50, 900, 600))], size=(800, 1000))


if __name__ == "__main__":
    main()
