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
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, prism, revolve, ring, rot_y, rot_z, tube  # noqa: E402

STONE = "tiger_stone"
CABINET = "cabinet"
TRIM = "trim"
EYES = [np.array([510.0, 2300.0, 130.0]), np.array([510.0, 2310.0, -110.0])]


def frame_x(forward=(1, 0, 0)):
    """Rotation taking +Z-forward sculpting to +X-forward."""
    return rot_y(math.radians(90))


def pedestal(s):
    """The source's structure (Codex's reference-room10d0-object0.npz): a
    16-sided foot (radius 876) with moulding rings at y 375, a drum to y 1456
    (radius 826, a slightly wider ring at its top), and a curved rear niche
    panel (x <= 56, radius 826, moulded sides) rising to y 2912 behind the
    tiger."""
    s.add(*revolve([(0, 0), (876, 0), (876, 370), (836, 376), (826, 380), (826, 1420), (875, 1430), (875, 1456), (0, 1456)], 16),
          CABINET, "drum")
    s.add(*revolve([(0, 362), (870, 364), (876, 386), (0, 388)], 16), TRIM, "moulding-ring")
    s.add(*revolve([(0, 1428), (870, 1430), (876, 1458), (0, 1460)], 16), TRIM, "drum-cap-ring")
    # Rear panel: the segment of a cylinder (radius 826) over the back half,
    # 90 thick, from the drum top to y 2912, with a moulded lip on its front edges.
    a = np.linspace(math.radians(96), math.radians(264), 14)      # the back half, x <= 56 (cos 96 deg * 826 = -86)
    outer = np.column_stack([826 * np.cos(a), 826 * np.sin(a)])
    inner = np.column_stack([736 * np.cos(a), 736 * np.sin(a)])
    outline = [(x, z) for x, z in outer] + [(x, z) for x, z in inner[::-1]]
    V, F = prism(outline, (0, 1456, 0), (1, 0, 0), (0, 0, -1), 2912 - 1456, centred=False)      # eu x ev = +y: extrude up
    s.add(V, F, CABINET, "panel")
    for sign in (-1, 1):                                             # moulded side lips
        s.add(*prism([(-40, -40), (40, -40), (40, 40), (-40, 40)], (56 - 40, 1456, sign * 790), (1, 0, 0), (0, 0, -1), 2912 - 1456 - 60, centred=False),
              TRIM, f"lip{sign}")
    s.add(*prism([(x, z) for x, z in (826 * np.column_stack([np.cos(a), np.sin(a)]))] + [(56, 826), (56, -826)][::-1],
                 (0, 2852, 0), (1, 0, 0), (0, 0, -1), 60, centred=False), TRIM, "panel-cap")


def body(s):
    """The tiger's forequarters on the drum, facing +X: a broad chest from
    the drum top, short forelegs with paws forward, a thick neck, the head
    with an open snarling mouth (upper muzzle, bared teeth, lower jaw),
    small rounded ears, open eye sockets at the source anchors. Envelope per
    the source: x 84..738, y 1456..2549, z within +-464."""
    parts = Sculpt()
    # Chest/shoulders: a loft rising from a wide base on the drum to the neck.
    secs = [ring((300, 1460, 0), 290, 450, 20), ring((330, 1600, 0), 300, 440, 20), ring((360, 1800, 0), 290, 380, 20),
            ring((390, 1960, 0), 250, 300, 20), ring((420, 2080, 0), 190, 220, 20)]
    secs = [sec @ rot_y(0).T for sec in secs]
    V, F = loft([np.array([[300, 1456, 0]])] + secs)
    parts.add(V, F, STONE, "chest")
    for side in (-1, 1):                                             # short forelegs and paws, forward
        parts.add(*tube(np.array([[400, 1900, side * 300], [520, 1700, side * 320], [600, 1500, side * 330]]), [120, 110, 100], 12), STONE, f"leg{side}")
        parts.add(*ellipsoid((660, 1500, side * 330), (120, 50, 110), 5, 10), STONE, f"paw{side}")
        parts.add(*ellipsoid((330, 1800, side * 420), (150, 260, 120), 7, 12), STONE, f"shoulder{side}")
    # Neck and head.
    parts.add(*tube(np.array([[420, 2060, 0], [470, 2180, 0], [520, 2280, 0]]), [200, 210, 200], 16), STONE, "neck")
    parts.add(*ellipsoid((490, 2340, 0), (250, 200, 280), 10, 18), STONE, "skull")
    # Muzzle: upper jaw forward with the open mouth below it.
    parts.add(*ellipsoid((680, 2340, 0), (150, 85, 170), 8, 14), STONE, "muzzle")
    parts.add(*ellipsoid((800, 2330, 0), (46, 34, 48), 5, 10), STONE, "nose")
    parts.add(*ellipsoid((640, 2130, 0), (130, 45, 150), 6, 12), STONE, "lower-jaw")
    parts.add(*ellipsoid((560, 2200, 0), (120, 90, 150), 6, 12), STONE, "throat")
    for side in (-1, 1):
        parts.add(*tube(np.array([[760, 2280, side * 100], [770, 2200, side * 90]]), [24, 0], 6), STONE, f"fang-up{side}")
        parts.add(*tube(np.array([[740, 2150, side * 80], [750, 2215, side * 75]]), [20, 0], 6), STONE, f"fang-low{side}")
        parts.add(*ellipsoid((430, 2500, side * 200), (60, 50, 45), 5, 8), STONE, f"ear{side}")
        parts.add(*ellipsoid((610, 2330, side * 150), (80, 70, 70), 5, 10), STONE, f"cheek{side}")
        parts.add(*tube(np.array([[560, 2380, side * 60], [600, 2400, side * 130], [620, 2360, side * 190]]), [34, 40, 30], 8), STONE, f"brow{side}")
    V, F, G = parts.arrays()
    s.add(V, F, STONE, "tiger")


def build():
    s = Sculpt()
    pedestal(s)
    body(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-tiger-statue-v2")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = build().validate()
    V = s.arrays()[0]
    eyes = np.array([[510, 2300, 130], [510, 2310, -110]], float)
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
