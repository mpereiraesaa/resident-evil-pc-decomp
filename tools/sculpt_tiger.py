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
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, revolve, ring, rot_y, rot_z, tube  # noqa: E402

STONE = "stone"
EYES = [np.array([510.0, 2300.0, 130.0]), np.array([510.0, 2310.0, -110.0])]


def frame_x(forward=(1, 0, 0)):
    """Rotation taking +Z-forward sculpting to +X-forward."""
    return rot_y(math.radians(90))


def pedestal(s):
    s.add(*revolve([(0, 0), (876, 0), (876, 120), (820, 140), (820, 330), (760, 360), (700, 520), (700, 560), (0, 560)], 36),
          STONE, "pedestal")


def body(s):
    # Sculpted with the tiger facing +Z, then turned to +X.
    parts = Sculpt()
    # Haunches and back: a loft from the rump up over the shoulders to the chest.
    ctrl = [(0, 760, -560), (0, 900, -420), (0, 1240, -200), (0, 1500, 60), (0, 1620, 300), (0, 1560, 460)]
    path = catmull_rom(ctrl, 16)
    t = np.linspace(0, 1, 16)
    rx = np.interp(t, [0, 0.2, 0.5, 0.8, 1.0], [380, 400, 330, 300, 230])
    ry = np.interp(t, [0, 0.2, 0.5, 0.8, 1.0], [300, 420, 400, 360, 260])
    a = np.linspace(0, 2 * math.pi, 22, endpoint=False)
    tang = np.gradient(path, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    secs = []
    for i in range(len(path)):
        side = np.array([1.0, 0, 0])
        up = np.cross(side, tang[i])
        up /= np.linalg.norm(up)
        secs.append(path[i] + rx[i] * np.cos(a)[:, None] * side + ry[i] * np.sin(a)[:, None] * up)
    parts.add(*loft(secs), STONE, "body")
    for side in (-1, 1):
        parts.add(*ellipsoid((side * 330, 900, -330), (210, 330, 320), 8, 14), STONE, f"haunch{side}")   # seated hind legs
        parts.add(*tube(np.array([[side * 300, 760, -120], [side * 310, 640, 60], [side * 320, 600, 240]]),
                        [120, 110, 90], 10), STONE, f"hindfoot{side}")
        parts.add(*ellipsoid((side * 330, 590, 260), (110, 60, 150), 5, 10), STONE, f"hindpaw{side}")
        # straight forelegs from the shoulder down to the paws
        parts.add(*tube(np.array([[side * 250, 1500, 300], [side * 260, 1100, 340], [side * 260, 700, 360], [side * 262, 600, 370]]),
                        [150, 120, 108, 118], 12), STONE, f"foreleg{side}")
        parts.add(*ellipsoid((side * 262, 590, 470), (120, 62, 170), 5, 10), STONE, f"forepaw{side}")
    # Neck and head, raised and looking ahead; the eyes at y 2300 ahead at z ~ +120.
    neck = np.array([[0, 1580, 300], [0, 1800, 330], [0, 2020, 330]])
    parts.add(*tube(neck, [230, 220, 200], 16), STONE, "neck")
    parts.add(*ellipsoid((0, 2250, 300), (290, 250, 280), 10, 18), STONE, "skull")
    parts.add(*ellipsoid((0, 2160, 560), (180, 150, 200), 8, 14), STONE, "muzzle")
    parts.add(*ellipsoid((0, 2040, 560), (150, 80, 170), 6, 12), STONE, "jaw")
    parts.add(*ellipsoid((0, 2210, 740), (70, 46, 50), 5, 10), STONE, "nose")
    for side in (-1, 1):
        parts.add(*ellipsoid((side * 210, 2600, 160), (90, 200, 60), 6, 10), STONE, f"ear{side}")
        parts.add(*ellipsoid((side * 190, 2170, 500), (90, 70, 90), 5, 10), STONE, f"cheek{side}")
    # Brow ridges over the sockets: the sockets themselves are left open.
    for side in (-1, 1):
        parts.add(*tube(np.array([[side * 60, 2390, 520], [side * 150, 2410, 510], [side * 230, 2370, 460]]), [40, 50, 36], 8),
                  STONE, f"brow{side}")
    # Tail curling round the right haunch onto the base.
    tail = catmull_rom([(0, 760, -600), (320, 700, -600), (560, 640, -380), (600, 600, -60), (420, 580, 160)], 18)
    parts.add(*tube(tail, np.linspace(70, 40, 18), 10), STONE, "tail")
    V, F, G = parts.arrays()
    R = frame_x()
    V = V @ R.T
    # turned about Y: sculpt +Z -> world +X; the eyes then sit at x ~ +500
    s.add(V, F, STONE, "tiger")


def build():
    s = Sculpt()
    pedestal(s)
    body(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-tiger-statue")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = build().validate()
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
