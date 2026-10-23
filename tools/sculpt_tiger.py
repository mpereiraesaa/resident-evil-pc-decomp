#!/usr/bin/env python3
"""Sculpted tiger statue for ROOM10D0 (60D0), the rotating puzzle object.

Not a reading object: a local-coordinate proposal for Codex's room-object
adapter, in the source TMD frame Codex posted (to-sculptor.md, tiger #15):
Y up, root origin fixed at the base centre, bounds [-876, 0, -876] ..
[876, 2912, 876], no centring or scaling; the eyes are separate source
models anchored at (510, 2300, 130) and (510, 2310, -110), so the head
faces +X with its eye sockets there (radius ~65). The statue: a round
stepped pedestal, a seated tiger (haunches, straight forelegs, deep chest,
the head raised, ears, muzzle with an open snarl, the tail curled round the
base). One material group (stone); the eyes are left as hollow sockets.

    sculpt_tiger.py --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, prism, revolve, ring, rot_y, rot_z, tube  # noqa: E402

STONE = "tiger_stone"
CABINET = "cabinet"
TRIM = "trim"
EYES = [np.array([510.0, 2300.0, 130.0]), np.array([510.0, 2310.0, -110.0])]


def frame_x(forward=(1, 0, 0)):
    """Rotation taking +Z-forward sculpting to +X-forward."""
    return rot_y(math.radians(90))


EYES = [np.array([510.0, 2300.0, 130.0]), np.array([510.0, 2310.0, -110.0])]
EYE_R = 65.0          # each eye model's half extent
EYE_CLEAR = 20.0      # required gap between the eye model and the socket


def arc(a0, a1, r, n):
    return [(r * math.cos(math.radians(t)), r * math.sin(math.radians(t))) for t in np.linspace(a0, a1, n)]


def pedestal(s):
    """The source cabinet (Codex, ROOM10D0_TIGER_V3_CONSTRAINTS_20261023.md):
    foot radius 876 to the moulding at y 375, drum radius 826 to the pocket
    floor at y 1456; above it two rear reward pockets, OPEN on their outer
    arcs (100..170 deg either side), bounded by the central spine (|z| <= 146,
    x -146..-826), the inner back wall (x -146..56, the block the tiger sits
    against), the floor (the drum top) and the half-disc moulding from 2765
    to 2912 over the rear half (x <= 56). Thin moulded strips line the open
    arcs' floor and ceiling edges. Nothing closes the pockets."""
    s.add(*revolve([(0, 0), (876, 0), (876, 370), (836, 376), (826, 380), (826, 1420), (875, 1430), (875, 1456), (0, 1456)], 16),
          CABINET, "drum")
    s.add(*revolve([(0, 362), (870, 364), (876, 386), (0, 388)], 16), TRIM, "moulding-ring")
    up = (1, 0, 0), (0, 0, -1)                                   # eu x ev = +y
    h = 2765 - 1456
    s.add(*prism([(-146, -146), (-795, -146), (-826, 0), (-796, 146), (-146, 146)], (0, 1456, 0), *up, h, centred=False), CABINET, "spine")
    s.add(*prism([(-146, -797), (56, -765), (56, 765), (-146, 797)], (0, 1456, 0), *up, h, centred=False), CABINET, "back-wall")
    s.add(*prism(arc(86, 274, 826, 24) + [(56, -765), (56, 765)][::-1], (0, 2765, 0), *up, 2912 - 2765, centred=False), CABINET, "top-moulding")
    s.add(*prism(arc(86, 274, 840, 24) + [(56, -780)] + [(56, 780)] if False else
                 arc(86, 274, 840, 24) + [(56, -780), (56, 780)][::-1], (0, 2880, 0), *up, 32, centred=False), TRIM, "top-lip")
    for a0, a1 in ((100, 170), (190, 260)):                      # moulded strips on the open arcs' edges
        ring_ = arc(a0, a1, 826, 10) + arc(a1, a0, 796, 10)
        s.add(*prism(ring_, (0, 1456, 0), *up, 34, centred=False), TRIM, f"floor-strip{a0}")
        s.add(*prism(ring_, (0, 2731, 0), *up, 34, centred=False), TRIM, f"ceiling-strip{a0}")


def body(s):
    """The tiger's forequarters on the block's front (x >= 56), facing +X,
    within the source envelope (x 84..738, y 1456..2549, |z| <= 464): angular
    chest and shoulders, short forelegs with the paws forward, thick neck,
    the head with its brow, cheeks, nose bridge, muzzle and a deep open
    snarl (lower jaw dropped, four fangs). The eye models (radius ~65 about
    EYES) sit in OPEN sockets between brow, cheek and nose bridge: no shell
    comes within EYE_R + EYE_CLEAR of an eye centre (checked in main)."""
    parts = Sculpt()
    secs = [ring((300, 1460, 0), 250, 440, 12), ring((320, 1600, 0), 260, 430, 12), ring((340, 1800, 0), 250, 370, 12),
            ring((360, 1960, 0), 220, 290, 12), ring((380, 2060, 0), 170, 200, 12)]
    V, F = loft([np.array([[300, 1456, 0]])] + secs)
    parts.add(V, F, STONE, "chest")
    for side in (-1, 1):
        parts.add(*tube(np.array([[380, 1900, side * 300], [500, 1700, side * 320], [580, 1500, side * 330]]), [115, 105, 95], 10), STONE, f"leg{side}")
        parts.add(*ellipsoid((640, 1500, side * 330), (110, 44, 100), 5, 10), STONE, f"paw{side}")
        parts.add(*ellipsoid((310, 1800, side * 410), (140, 250, 110), 6, 10), STONE, f"shoulder{side}")
    parts.add(*tube(np.array([[370, 2040, 0], [380, 2150, 0], [388, 2225, 0]]), [180, 178, 158], 12), STONE, "neck")
    parts.add(*ellipsoid((274, 2345, 10), (150, 185, 232), 10, 16), STONE, "skull")
    parts.add(*ellipsoid((705, 2335, 0), (150, 88, 115), 8, 14), STONE, "muzzle")
    parts.add(*tube(np.array([[430, 2372, 0], [500, 2378, 0], [570, 2366, 0]]), [32, 36, 42], 8), STONE, "nose-bridge")
    parts.add(*ellipsoid((815, 2335, 0), (44, 32, 46), 5, 10), STONE, "nose")
    parts.add(*ellipsoid((650, 2125, 0), (140, 44, 130), 6, 12), STONE, "lower-jaw")
    parts.add(*ellipsoid((530, 2185, 0), (95, 66, 88), 6, 12), STONE, "throat")
    for side in (-1, 1):
        parts.add(*tube(np.array([[760, 2280, side * 95], [770, 2200, side * 85]]), [24, 0], 6), STONE, f"fang-up{side}")
        parts.add(*tube(np.array([[735, 2160, side * 75], [745, 2225, side * 70]]), [20, 0], 6), STONE, f"fang-low{side}")
        parts.add(*ellipsoid((360, 2520, side * 200), (60, 55, 45), 5, 8), STONE, f"ear{side}")
        parts.add(*ellipsoid((575, 2110, side * 190), (100, 60, 95), 5, 10), STONE, f"cheek{side}")
        parts.add(*tube(np.array([[400, 2450, side * 30], [470, 2455, side * 130], [540, 2425, side * 225]]), [44, 48, 36], 8), STONE, f"brow{side}")
    V, F, G = parts.arrays()
    s.add(V, F, STONE, "tiger")


def eye_clearance(V, F):
    """Minimum distance from each eye centre to any triangle of the asset."""
    out = []
    for e in EYES:
        best = 1e9
        for tri in V[F]:
            a, b, c = tri
            ab, ac, ap = b - a, c - a, e - a
            d1, d2 = ab @ ap, ac @ ap
            if d1 <= 0 and d2 <= 0:
                q = a
            else:
                bp = e - b; d3, d4 = ab @ bp, ac @ bp
                if d3 >= 0 and d4 <= d3:
                    q = b
                else:
                    vc = d1 * d4 - d3 * d2
                    if vc <= 0 and d1 >= 0 and d3 <= 0:
                        q = a + ab * (d1 / (d1 - d3))
                    else:
                        cp = e - c; d5, d6 = ab @ cp, ac @ cp
                        if d6 >= 0 and d5 <= d6:
                            q = c
                        else:
                            vb = d5 * d2 - d1 * d6
                            if vb <= 0 and d2 >= 0 and d6 <= 0:
                                q = a + ac * (d2 / (d2 - d6))
                            else:
                                va = d3 * d6 - d5 * d4
                                if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
                                    q = b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))
                                else:
                                    n = np.cross(ab, ac); n /= np.linalg.norm(n)
                                    q = e - n * (n @ ap)
            best = min(best, float(np.linalg.norm(e - q)))
        out.append(best)
    return out


def build():
    s = Sculpt()
    pedestal(s)
    body(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-tiger-statue-v3")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = build().validate()
    V, F, _ = s.arrays()
    clear = eye_clearance(V, F)
    if os.environ.get("TIGER_PARTS"):
        for name, group, first, count in s.parts:
            pass
    print("eye clearance (triangle distance from each eye centre):", [round(c, 1) for c in clear], "need >=", EYE_R + EYE_CLEAR)
    V = s.arrays()[0]
    lo, hi = V.min(0), V.max(0)
    print("bounds", lo.round(), hi.round(), "(source frame bounds [-876,0,-876]..[876,2912,876])")
    s.save_bundle(out, args.name, [], "tools/sculpt_tiger.py",
                  args.notes + " Source frame per Codex tiger #15 handoff: Y up, root origin at the base centre, no "
                  "centring/scaling; eyes are separate source models at (510,2300,130)/(510,2310,-110), left as sockets.")
    print(args.name, s.stats())
    if args.preview:
        c = (0, 1400, 0)
        s.preview(out / f"{args.name}-preview.png", views=[((4200, 1400, 0), c), ((0, 1400, 4200), c),
                                                            ((3000, 2600, 3000), c), ((2400, 3400, -600), (300, 2200, 0))], size=(800, 1000))


if __name__ == "__main__":
    main()
