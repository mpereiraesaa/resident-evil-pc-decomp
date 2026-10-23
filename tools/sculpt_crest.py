#!/usr/bin/env python3
"""Sculpted fireplace crest for the dining room (ROOM1050/6050, seen from the
gallery 2020/7020): RC1056 (close-up), RC1053, RC2022. Above the mantel: a
hanging shield (square top, pointed foot, slightly cambered, a dark field
with a lighter border) over two crossed swords (blades up-and-out, cross
guards, wrapped grips, pommels), and below it a scroll cartouche: two
mirrored C-scrolls of pale plaster framing a small dark shield.

Groups: shield, border, steel, wood, scroll, small. Back plane z = 0 (the
chimney breast), Y up from the cartouche's foot; 2400 tall, 1500 wide.

    sculpt_crest.py --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, prism, revolve, ring, rot_z, tube  # noqa: E402


def shield(s):
    cy = 1700.0                    # the shield's centre height
    corners = [(0, -620), (240, -470), (380, -230), (380, 520), (-380, 520), (-380, -230), (-240, -470)]
    out = []
    for i in range(len(corners)):
        a, b = np.array(corners[i], float), np.array(corners[(i + 1) % len(corners)], float)
        k = 8 if np.linalg.norm(b - a) > 400 else 3
        for t in np.linspace(0, 1, k, endpoint=False):
            out.append(a + (b - a) * t)
    out = np.array(out)
    m = len(out)
    centre = np.array([0.0, 0.0])
    secs = [np.column_stack([out[:, 0], out[:, 1] + cy, np.full(m, 60.0)])]      # hangs 60 off the wall
    for i in range(5):
        t = 1 - i / 5
        p = centre + (out - centre) * t
        secs.append(np.column_stack([p[:, 0], p[:, 1] + cy, np.full(m, 60 + 24 + 40 * (1 - t ** 2))]))
    secs.append(np.array([[0, cy, 130.0]]))
    s.add(*loft(secs, cap_start=True, cap_end=False), "shield", "shield")
    # Border: a raised rim just inside the edge.
    rim = centre + (out - centre) * 0.93
    path = np.column_stack([rim[:, 0], rim[:, 1] + cy, np.full(m, 92.0)])
    path = np.vstack([path, path[:1]])
    s.add(*tube(path, 14, 7), "border", "border")
    # Hanging ring and nail above the shield.
    s.add(*tube(np.array([[0, cy + 560, 40], [0, cy + 640, 40]]), [12, 12], 6), "steel", "nail")


def sword(s, side):
    """One sword behind the shield, hilt down at the outer bottom, point up
    and out: the blade a thin double-edged slab, a straight cross guard, a
    wrapped grip, a disc pommel. `side` +1 right."""
    ang = math.radians(side * 38)                  # from vertical
    d = np.array([math.sin(ang), math.cos(ang), 0.0])
    across = np.array([math.cos(ang), -math.sin(ang), 0.0])
    hilt = np.array([side * 120, 1180, 30.0])
    # Blade: outline in the sword's own (across, along) frame.
    L = 1250
    blade = [(-28, 0), (28, 0), (28, L - 140), (0, L), (-28, L - 140)]
    ex, ey = across, d
    V, F = prism(blade, hilt + d * 180, ex, ey, 10)
    s.add(V, F, "steel", f"blade{side}")
    # Fuller: a shallow ridge down the middle.
    s.add(*tube(np.array([hilt + d * 220 + np.array([0, 0, 6]), hilt + d * 900 + np.array([0, 0, 6])]), [8, 8], 5), "steel", f"fuller{side}")
    # Cross guard.
    V, F = prism([(-150, -14), (150, -14), (150, 14), (-150, 14)], hilt + d * 180, ex, ey, 24)
    s.add(V, F, "steel", f"guard{side}")
    # Grip and pommel.
    s.add(*tube(np.array([hilt + d * 180, hilt + d * 90, hilt]), [22, 20, 22], 8), "wood", f"grip{side}")
    s.add(*ellipsoid(hilt - d * 10, (34, 34, 20), 5, 10), "steel", f"pommel{side}")


def cartouche(s):
    """Two mirrored C-scrolls of pale plaster, their volutes turning in at
    the top and out at the foot, framing a small dark shield."""
    for side in (-1, 1):
        ctrl = [(side * 60, 780), (side * 170, 720), (side * 250, 580), (side * 230, 420), (side * 180, 300),
                (side * 200, 180), (side * 260, 90), (side * 180, 30)]
        p2 = catmull_rom(ctrl, 30)
        path = np.column_stack([p2[:, 0], p2[:, 1], np.full(30, 40.0)])
        s.add(*tube(path, np.interp(np.linspace(0, 1, 30), [0, 0.3, 0.7, 1], [20, 30, 26, 14]), 8), "scroll", f"cscroll{side}")
        for cx, cy_, r, turn in ((side * 70, 790, 56, 1.4), (side * 170, 40, 46, 1.3)):
            pts = []
            for t in np.linspace(0, turn * 2 * math.pi, 14):
                rr = r * (1 - 0.75 * t / (turn * 2 * math.pi))
                pts.append([cx + side * rr * math.cos(t), cy_ + rr * math.sin(t), 40.0])
            s.add(*tube(np.array(pts), np.linspace(16, 5, 14), 7), "scroll", f"volute{side}{int(cy_)}")
        leaf = np.array([[side * 40, 820, 40], [side * 20, 870, 44], [0, 900, 46]])
        s.add(*tube(leaf, [12, 10, 0], 6), "scroll", f"topleaf{side}")
    small = [(0, 180), (110, 260), (130, 420), (130, 600), (-130, 600), (-130, 420), (-110, 260)]
    s.add(*prism(small, (0, 0, 0), (1, 0, 0), (0, 1, 0), 34, centred=False), "small", "small-shield")
    s.add(*prism([(x * 0.85, 390 + (y - 390) * 0.85) for x, y in small], (0, 0, 34), (1, 0, 0), (0, 1, 0), 14, centred=False),
          "small", "small-field")


def build():
    s = Sculpt()
    for side in (-1, 1):
        sword(s, side)
    shield(s)
    cartouche(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-dining-crest")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = build().validate()
    HD = Path(__file__).resolve().parents[4] / "assets/hd-backgrounds"
    s.save_bundle(out, args.name, [HD / "Stage1/RC1056.webp", HD / "Stage1/RC1053.webp", HD / "Stage2/RC2022.webp"],
                  "tools/sculpt_crest.py", args.notes)
    print(args.name, s.stats())
    if args.preview:
        c = (0, 1300, 60)
        s.preview(out / f"{args.name}-preview.png", views=[((0, 1300, 4200), c), ((-3000, 1500, 2600), c),
                                                            ((2400, -400, 3000), c), ((600, 1800, 1500), (0, 1700, 80))],
                  size=(800, 1000), colours={"shield": (40, 60, 50), "border": (120, 125, 110), "scroll": (225, 220, 200),
                                             "small": (70, 50, 36)})


if __name__ == "__main__":
    main()
