#!/usr/bin/env python3
"""Sculpted round carved medallion for the armour room's end wall (ROOM2050,
7050; RC2051 shows two of them high on the west wall, ~1100 across).

A deep moulded rim (two steps and a half-round), a dished field carrying a
low relief of a mounted knight (horse and rider as raised lobes, the
ground as a ridge) and a central boss. One material group (stone).

Asset axes: the wall is z = 0 (the back), the relief faces +Z, Y up.
Diameter 1100.

    sculpt_medallion.py --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, ellipsoid, loft, plate, revolve, revolve_loop, ring, rot_x, tube  # noqa: E402

STONE = "stone"
R0 = 550.0


def rim(s):
    # Revolved about the z axis: build about y then turn it to face +Z.
    prof = [(0, 0), (R0, 0), (R0, 60), (R0 - 30, 70), (R0 - 30, 110), (R0 - 70, 150), (R0 - 120, 150), (R0 - 150, 110),
            (R0 - 180, 95), (0, 95)]
    V, F = revolve(prof, 48)
    V = V @ rot_x(math.radians(90)).T          # y up -> z out
    V[:, 1] *= -1                               # keep it right-handed after the turn: mirror back
    s.add(V, F, STONE, "rim")


def field(s):
    """Dished field with its low relief, as one closed loft: a front apex,
    rings of growing radius whose z follows the relief, the edge, then the
    back face. No square-to-disc clipping, so no degenerate triangles."""
    m, n = 22, 64
    r_edge = R0 - 180

    def g(x, y, cx, cy, sx, sy, a=0.0):
        xx = (x - cx) * math.cos(a) + (y - cy) * math.sin(a)
        yy = -(x - cx) * math.sin(a) + (y - cy) * math.cos(a)
        return np.exp(-((xx / sx) ** 2 + (yy / sy) ** 2))

    def height(x, y):
        rr = np.sqrt(x ** 2 + y ** 2)
        relief = (26 * g(x, y, 0.02, -0.08, 0.34, 0.2, 0.5) + 22 * g(x, y, 0.3, 0.22, 0.12, 0.26, -0.3)
                  + 18 * g(x, y, 0.42, 0.46, 0.12, 0.09, 0.2) + 20 * g(x, y, -0.08, 0.3, 0.12, 0.2)
                  + 16 * g(x, y, -0.06, 0.56, 0.09, 0.09) + 12 * g(x, y, -0.4, -0.3, 0.14, 0.3, 0.4)
                  + 12 * g(x, y, 0.25, -0.48, 0.12, 0.24, -0.4) + 10 * g(x, y, 0, -0.72, 0.7, 0.08))
        return 95 + 28 * (1 - rr ** 2) + 2.2 * relief * np.sqrt(np.clip(1 - rr, 0, 1))

    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    secs = [np.array([[0, 0, float(height(np.zeros(1), np.zeros(1))[0])]])]
    for i in range(1, m + 1):
        t = i / m
        x, y = t * np.cos(a), t * np.sin(a)
        secs.append(np.column_stack([x * r_edge, y * r_edge, height(x, y)]))
    secs.append(np.column_stack([np.cos(a) * r_edge, np.sin(a) * r_edge, np.full(n, 40.0)]))
    secs.append(np.column_stack([np.cos(a) * r_edge * 0.5, np.sin(a) * r_edge * 0.5, np.full(n, 40.0)]))
    secs.append(np.array([[0, 0, 40.0]]))
    s.add(*loft(secs, cap_start=False, cap_end=False), STONE, "field")


def build():
    s = Sculpt()
    rim(s)
    field(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-medallion-knight")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = build().validate()
    HD = Path(__file__).resolve().parents[4] / "assets/hd-backgrounds"
    s.save_bundle(out, args.name, [HD / "Stage2/RC2051.webp"], "tools/sculpt_medallion.py", args.notes)
    print(args.name, s.stats())
    if args.preview:
        c = (0, 0, 60)
        s.preview(out / f"{args.name}-preview.png", views=[((0, 0, 2400), c), ((-1800, 300, 1400), c),
                                                            ((1600, -900, 1500), c), ((0, 2000, 800), c)], size=(800, 800))


if __name__ == "__main__":
    main()
