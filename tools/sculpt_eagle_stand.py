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
from room3d_sculpt import Sculpt, ellipsoid, loft, prism, ring, rot_y, rot_z, tube  # noqa: E402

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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-eagle-stand-v2")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = build().validate()
    HD = Path(__file__).resolve().parents[4] / "assets/hd-backgrounds"
    s.save_bundle(out, args.name, [HD / "Stage1/RC1110.webp", HD / "Stage1/RC1111.webp"], "tools/sculpt_eagle_stand.py", args.notes)
    print(args.name, s.stats())
    if args.preview:
        c = (0, 1500, 0)
        s.preview(out / f"{args.name}-preview.png", views=[((0, 1500, 5200), c), ((-5200, 1500, 0), c),
                                                            ((3600, 2800, 3600), c), ((0, 4200, 2600), (0, 2400, 0))], size=(800, 1100))


if __name__ == "__main__":
    main()
