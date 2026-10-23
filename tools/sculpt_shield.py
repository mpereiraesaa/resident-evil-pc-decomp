#!/usr/bin/env python3
"""Sculpted suspended shield for the greenhouse aquarium (ROOM10C0/60C0,
Codex's room; inventory #16). From RC10C5 (the close-up) and RC10C2/3: a
heater shield, broad and slightly cambered, drawn to a point below, its
field carrying a raised scrolling vine ornament, and an octagonal plaque
at the centre ringed by a raised laurel wreath. Groups: field (the green
shield with its ornament), plaque (the pale centre), wreath.

The ornament is modelled as real relief: thick vine stems winding over the
field, each a closed swept tube, plus leaf lobes. Asset axes: the back is
z = 0 (hangs flat on the wall/glass), relief towards +Z, Y up, 900 tall.

    sculpt_shield.py --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, plate, prism, ring, tube  # noqa: E402


def outline_shield(n=40):
    """Heater shield outline (x, y): flat-ish top with a shallow dip, sides
    curving in to a point at the bottom. Height 900, width 700."""
    pts = []
    for t in np.linspace(0, 1, n):
        # right side from the top corner down to the point
        a = t * math.pi / 2
        x = 350 * math.cos(a) ** 0.8
        y = 420 - 840 * math.sin(a) ** 1.3
        pts.append((x, y))
    right = pts
    left = [(-x, y) for x, y in reversed(pts[1:-1])]
    top = [(-350 + 700 * k / 8, 420 + 12 * math.sin(k / 8 * math.pi) - (14 if k == 4 else 0)) for k in range(1, 8)]
    return right + left + top


def field(s):
    # The cambered field: a plate whose z bulges in the middle, cut to the
    # shield outline via a polar grid (angle round the outline, radius in).
    out = np.array(outline_shield(36))
    m = len(out)
    rings = 7
    grid = np.zeros((rings, m, 3))
    for i in range(rings):
        t = 1 - i / (rings - 1)                    # 1 at the rim, 0 at the centre
        for j in range(m):
            x, y = out[j] * t
            z = 40 * (1 - t ** 2) * (1 - 0.3 * abs(y) / 480)
            grid[i, j] = (x, y, 20 + z)
    # close the loop by appending the first column, then build as a loft of rings
    secs = [grid[i] for i in range(rings - 1)] + [np.array([[0, 0, 60.0]])]
    V, F = loft([np.column_stack([out[:, 0], out[:, 1], np.zeros(m)])] + secs, cap_start=True, cap_end=False)
    s.add(V, F, "field", "field")


def vines(s):
    rng = np.random.default_rng(11)
    # Two mirrored scroll stems from the top corners winding down round the
    # plaque to the point, with side scrolls and leaves.
    for side in (-1, 1):
        ctrl = [(side * 290, 330), (side * 250, 200), (side * 300, 60), (side * 220, -80), (side * 140, -200),
                (side * 90, -310), (side * 30, -400)]
        path2 = catmull_rom(ctrl, 30)
        path = np.column_stack([path2[:, 0], path2[:, 1], np.full(len(path2), 62.0)])
        s.add(*tube(path, np.linspace(16, 8, 30), 7), "field", f"stem{side}")
        for k, (t0, sgn) in enumerate(((0.12, 1), (0.3, -1), (0.5, 1), (0.68, -1), (0.84, 1))):
            i = int(t0 * 29)
            p = path[i]
            d = path[min(i + 1, 29)] - path[max(i - 1, 0)]
            d /= np.linalg.norm(d)
            nrm = np.array([-d[1] * sgn, d[0] * sgn, 0.0])
            scroll = [p, p + nrm * 40 + d * 20, p + nrm * 70 + d * 60, p + nrm * 60 + d * 100, p + nrm * 30 + d * 110]
            sp = catmull_rom(scroll, 12)
            sp[:, 2] = 60
            s.add(*tube(sp, np.linspace(11, 4, 12), 6), "field", f"scroll{side}{k}")
            leaf = p + nrm * 55 + d * 60
            V, F = ellipsoid((0, 0, 0), (34, 18, 9), 4, 10)
            ang = math.atan2(nrm[1], nrm[0])
            Rz = np.array([[math.cos(ang), -math.sin(ang), 0], [math.sin(ang), math.cos(ang), 0], [0, 0, 1]])
            s.add(V @ Rz.T + leaf + np.array([0, 0, 66]), F, "field", f"leaf{side}{k}")
    # Border bead along the rim.
    out = np.array(outline_shield(60))
    path = np.column_stack([out[:, 0] * 0.96, out[:, 1] * 0.96, np.full(len(out), 46.0)])
    path = np.vstack([path, path[:1]])
    s.add(*tube(path, 10, 6, cap_start=True, cap_end=True), "field", "bead")


def plaque(s):
    oct_ = [(150 * math.cos(k * math.pi / 4 + math.pi / 8), 150 * math.sin(k * math.pi / 4 + math.pi / 8)) for k in range(8)]
    s.add(*prism(oct_, (0, -40, 60), (1, 0, 0), (0, 1, 0), 24, centred=False), "plaque", "plaque")
    # Laurel wreath: a ring of overlapping leaf lobes round the plaque.
    for k in range(18):
        a = k * 2 * math.pi / 18
        c = np.array([178 * math.cos(a), -40 + 178 * math.sin(a), 86])
        V, F = ellipsoid((0, 0, 0), (30, 13, 9), 4, 8)
        Rz = np.array([[math.cos(a + 0.6), -math.sin(a + 0.6), 0], [math.sin(a + 0.6), math.cos(a + 0.6), 0], [0, 0, 1]])
        s.add(V @ Rz.T + c, F, "wreath", f"laurel{k}")


def build():
    s = Sculpt()
    field(s)
    vines(s)
    plaque(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-greenhouse-shield")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = build().validate()
    HD = Path(__file__).resolve().parents[4] / "assets/hd-backgrounds"
    s.save_bundle(out, args.name, [HD / f"Stage1/RC10C{c}.webp" for c in "235"], "tools/sculpt_shield.py", args.notes)
    print(args.name, s.stats())
    if args.preview:
        c = (0, 0, 40)
        s.preview(out / f"{args.name}-preview.png", views=[((0, 0, 2000), c), ((-1500, 200, 1300), c),
                                                            ((1200, -1000, 1400), c), ((300, 600, 700), (0, 0, 60))],
                  size=(800, 900), colours={"field": (46, 92, 70), "plaque": (210, 205, 180), "wreath": (120, 150, 90)})


if __name__ == "__main__":
    main()
