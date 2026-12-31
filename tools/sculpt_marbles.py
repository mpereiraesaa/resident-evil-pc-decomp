#!/usr/bin/env python3
"""The art room's sculpture (ROOM1070, 6070; the curly bust also stands in
7170): two marble busts on one body, and the jade vase bearer. Each figure
is one blended skin (tools/room3d_blend.py) on a turned socle.

From the HD art RC1071 (the bearer: head bent aside under the urn she holds on
her right shoulder, one hand over its top) and RC1076 (the busts).

Asset axes: Y up from the foot, front +Z.

    sculpt_marbles.py --figure bald|curls|bearer --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_blend import Blend, Pose  # noqa: E402
from room3d_sculpt import Sculpt, catmull_rom, prism, revolve, rot_x, rot_y, rot_z, tube  # noqa: E402

NAMES = {"bald": "sculpt-marble-bald", "curls": "sculpt-marble-curls",
         "bearer": "sculpt-jade-bearer"}


def head(b, woman=False):
    """A head in its own frame: the chin at y -140, the crown at 165, the
    face looking along +z."""
    f = 0.92 if woman else 1.0
    b.ball((0, 45, -20), (112, 122, 140), 0)                                   # skull
    b.ball((0, -28, 26), (86 * f, 118, 96), 40)                                # face
    b.ball((0, -98, 44), (66 * f, 44, 66), 34)                                 # jaw
    b.ball((0, -122, 92), (25 * f, 19, 22), 26)                                # chin
    for s in (-1, 1):
        b.ball((s * 52 * f, -66, 66), (32, 38, 36), 34)                              # cheek
        b.ball((s * 62 * f, -36, 80), (26, 20, 26), 34)                        # cheekbone
        b.limb([(s * 14, 26, 121), (s * 44, 33, 114), (s * 76, 20, 88)], [8, 10, 7] if woman else [11, 13, 9], 22)
        b.ball((s * 43, 2, 128), (27, 15, 21), 16, cut=True)                   # eye socket
        b.ball((s * 42, 0, 92), (24, 19, 21), 5)                               # eyeball
        b.limb([(s * 19, 1, 110), (s * 32, 12, 116), (s * 50, 12, 113), (s * 67, 1, 100)], [3, 4.5, 4.5, 3], 4)   # lids
        b.limb([(s * 20, -3, 109), (s * 34, -13, 111), (s * 52, -12, 108), (s * 66, -2, 100)], [2.5, 3.5, 3.5, 2.5], 4)
        b.ball((s * 15, -57, 132), (10, 9, 13), 9)                             # nostril wing
        ear = rot_z(s * -0.12) @ rot_y(s * 0.35)
        b.ball((s * 110, -8, -14), (10, 33, 21), 8, rotation=ear)
        b.ball((s * 118, -4, -10), (6, 19, 11), 5, cut=True, rotation=ear)
        b.ball((s * 108, -36, -4), (8, 11, 9), 6)
    b.limb([(0, 24, 116), (0, -14, 131), (0, -48, 148)], [8, 10, 12] if woman else [10, 12, 14], 13)   # nose
    b.ball((0, -52, 146), (12, 11, 13), 8)
    b.limb([(-27, -86, 110), (-10, -79, 126), (0, -81, 128), (10, -79, 126), (27, -86, 110)], [4, 7, 6, 7, 4], 9)   # lips
    b.limb([(-22, -91, 110), (0, -97, 124), (22, -91, 110)], [5, 9, 5], 9)
    b.limb([(-30, -87, 117), (-12, -87, 133), (0, -88, 136), (12, -87, 133), (30, -87, 117)], 2.6, 4, cut=True)


def hairline(d):
    """Whether the direction `d` from the middle of the skull is under hair."""
    x, y, z = d
    if z > 0.15:
        return y > 0.52 + 0.10 * (1 - min(1.0, abs(x) * 1.5)) - max(0.0, abs(x) - 0.62) * 1.5
    return y > (-0.02 if z > -0.22 else -0.52)


def over_skull(count):
    """Even directions round a ball (a sunflower spiral), those under hair."""
    out = []
    for i in range(count):
        y = 1 - 2 * (i + 0.5) / count
        r, a = math.sqrt(1 - y * y), i * math.pi * (3 - math.sqrt(5))
        d = np.array((r * math.cos(a), y, r * math.sin(a)))
        if hairline(d):
            out.append(d)
    return out


def hair(b, style):
    centre, r = np.array((0.0, 45.0, -20.0)), np.array((114.0, 124.0, 142.0))
    if style == "curls":
        rng = np.random.default_rng(5)
        for d in over_skull(300):
            p, n = centre + d * r, d / r
            size = rng.uniform(0.85, 1.2)
            b.curl(p + d * 5, n, 11 * size, 8.5 * size, 4)
            b.ball(p + d * 2, 8 * size, 5)


def neck(b, base, lean=0.0):
    b.limb(catmull_rom([(0, 975, -24), (0, 905, -27), (0, 845, -30), (0, 770, -34)], 12), np.interp(np.linspace(0, 1, 12), [0, .4, .7, 1], [66, 68, 76, 96]), 36)
    for s in (-1, 1):
        b.limb([(s * 78, 1010, -40), (s * 48, 890, 14), (s * 16, 806, 40)], [13, 15, 10], 22)


def turned_socle(s, group, height):
    """A square plinth and a turned foot, `height` tall."""
    k = height / 330.0
    side = 172
    for y, h, w in ((0, 58, side), (58, 14, side - 14)):
        s.add(*prism([(-w, -w), (w, -w), (w, w), (-w, w)], (0, y, 0), (1, 0, 0), (0, 0, -1), h, centred=False), group, f"plinth{y}")
    prof = [(0, 70), (142, 70), (152, 80), (154, 92), (148, 104), (134, 110), (128, 118), (106, 138), (88, 170), (80, 210), (84, 246),
            (98, 270), (112, 280), (118, 290), (116, 302), (104, 312), (98, 330), (92, 372), (0, 378)]
    s.add(*revolve([(r, y if y < 100 else 100 + (y - 100) * k) for r, y in prof], 40), group, "foot")


def bust(style):
    s = Sculpt()
    turned_socle(s, "stone", 330)
    b = Blend((-400, 300, -230), (400, 1262, 250), 4.6)
    # The body, cut to the curve a classical bust has at the arms and breast.
    b.ball((0, 640, -4), (262, 210, 140), 0)
    b.ball((0, 470, -4), (215, 260, 125), 60)
    for side in (-1, 1):
        b.limb([(side * 40, 860, -44), (side * 150, 800, -44), (side * 262, 756, -30)], [44, 52, 52], 46)     # trapezius
        b.ball((side * 285, 690, -14), (92, 118, 100), 44)                                                   # shoulder
        b.ball((side * 112, 640, 92), (128, 92, 52), 44)                                                     # breast muscle
        b.limb([(side * 26, 792, 66), (side * 110, 800, 70), (side * 226, 792, 24)], [12, 11, 10], 24)       # collarbone
    b.ball((0, 806, 88), (26, 24, 26), 34, cut=True)
    neck(b, 800)
    b.pose = Pose((0, 1098, 4), rot_x(math.radians(4)) @ rot_y(math.radians(-14)), 1.08)
    head(b)
    hair(b, style)
    b.pose = Pose()
    # Only the body is trimmed: the head keeps its shape, the neck passes from one to the other.
    whole = b.field.copy()
    b.keep_within((0, 800, 0), (336, 470, 250), 12)
    y = b.lo[1] + b.step * np.arange(b.shape[1])
    share = np.clip((y - 850) / 110, 0, 1).astype(np.float32)[None, :, None]
    b.field = whole * share + b.field * (1 - share)
    s.add(*b.skin({"bald": 13000, "curls": 24000}[style]), "stone", "bust")
    return s


def hand(b, wrist, fingers, palm, spread=1.0, bend=1.0):
    """A hand from `wrist`, its fingers running along `fingers` and its palm
    facing along `palm`."""
    d = np.asarray(fingers, float) / np.linalg.norm(fingers)
    n = np.asarray(palm, float)
    n = n - d * (n @ d)
    n /= np.linalg.norm(n)
    w = np.cross(n, d)
    R = np.column_stack([w, n, d])
    wrist = np.asarray(wrist, float)

    def at(a, c, e):
        return wrist + w * a + n * c + d * e
    b.ball(at(0, 2, 62), (50, 23, 62), 26, rotation=R)
    for k, (a, length) in enumerate(((-37, 82), (-12, 98), (13, 92), (36, 74))):
        a2 = a * (1 + 0.22 * spread)
        b.limb([at(a, 0, 96), at(a2, 5 * bend, 104 + length * 0.42), at(a2 * 1.05, 20 * bend, 104 + length * 0.78),
                at(a2 * 1.05, 40 * bend, 104 + length)], [15, 13.5, 12, 9.5], 7)
    b.limb([at(-40, 6, 40), at(-68, 14, 74), at(-74, 28, 108)], [17, 14, 10], 12)


def bearer():
    s = Sculpt()
    turned = [(0, 0), (300, 0), (318, 14), (318, 44), (300, 62), (262, 78), (212, 112), (178, 170), (164, 236), (170, 292),
              (196, 330), (226, 346), (238, 368), (226, 392), (190, 404), (182, 420), (196, 440), (206, 462), (192, 486), (168, 498), (0, 505)]
    s.add(*revolve(turned, 48), "jade", "socle")
    b = Blend((-700, 470, -330), (640, 2560, 420), 8.6)
    # Body: rising from the socle to broad shoulders, wrapped in cloth.
    b.limb([(0, 520, 0), (0, 760, 0)], [150, 172], 0)
    b.ball((0, 900, 0), (232, 300, 168), 90)
    b.ball((0, 1130, 14), (292, 230, 178), 90)
    for side in (-1, 1):
        b.ball((side * 116, 1130, 116), (140, 120, 76), 80)
        b.limb([(side * 46, 1440, -30), (side * 170, 1376, -34), (side * 280, 1330, -20)], [50, 66, 78], 56)
        b.limb([(side * 28, 1366, 96), (side * 130, 1384, 92), (side * 250, 1376, 36)], [11, 11, 10], 26)
    # The wrap: folds from the left shoulder round to the right hip.
    girth = ([520, 760, 900, 1000, 1130, 1250, 1340], [150, 172, 222, 246, 284, 286, 250], [150, 168, 168, 178, 198, 186, 130])
    for i in range(7):
        path = []
        for u in np.linspace(0, 1, 14):
            y, a = 1338 - 52 * i - u * (330 + 14 * i), 1.35 - 3.1 * u
            path.append((np.interp(y, girth[0], girth[1]) * math.sin(a), y, 6 + np.interp(y, girth[0], girth[2]) * math.cos(a)))
        b.limb(path, np.interp(np.linspace(0, 1, 14), [0, .2, .8, 1], [5, 13 + 3 * math.sin(2 * i), 13 + 3 * math.cos(3 * i), 4]), 20)
    # Neck and a head bent towards her left, looking down past the urn.
    b.limb([(0, 1360, -20), (24, 1480, -8), (52, 1580, 6)], [96, 74, 76], 50)
    b.pose = Pose((92, 1716, 40), rot_z(math.radians(-13)) @ rot_x(math.radians(17)), 1.22)
    head(b, woman=True)
    # Smooth hair, parted, drawn over the ears into a knot at the nape.
    b.ball((0, 58, -34), (124, 122, 144), 6)
    for side in (-1, 1):
        b.limb([(side * 14, 158, 74), (side * 66, 122, 82), (side * 104, 52, 44), (side * 106, -10, -30), (side * 60, -52, -112)],
               [14, 20, 24, 24, 20], 14)
        b.limb([(side * 12, 178, 30), (side * 84, 134, 34), (side * 122, 50, -14), (side * 96, -20, -84)], [10, 16, 18, 16], 12)
    b.limb([(0, 166, 98), (0, 184, 20), (0, 160, -90)], 5, 8, cut=True)
    b.ball((0, -34, -160), (56, 50, 44), 16)
    b.ripple((0, 60, -40), 210, lambda x, y, z: np.where((y > 40) | (z < -20), 1.0, 0.0) * 1.6 * np.sin(np.arctan2(x, y + 60) * 46)
             * np.clip((np.sqrt(x * x + (y - 45) ** 2 + (z + 20) ** 2) - 112) / 14, 0, 1))
    b.pose = Pose()
    # Her right arm goes out and up under the urn; the left passes over her head to its top.
    b.limb([(-280, 1312, -6), (-470, 1318, 60), (-566, 1356, 96)], [100, 86, 78], 60)
    b.limb([(-566, 1356, 96), (-606, 1480, 122), (-600, 1600, 126)], [78, 72, 52], 24)
    hand(b, (-598, 1610, 126), (0.12, 1.0, 0.0), (0.95, -0.1, -0.30), bend=1.3)
    b.limb([(280, 1326, -10), (392, 1600, -10), (426, 1770, 0)], [102, 86, 78], 60)
    b.limb([(426, 1770, 0), (330, 1950, 26), (150, 2062, 40)], [78, 72, 52], 24)
    hand(b, (140, 2066, 41), (-1.0, -0.10, 0.0), (0.10, -1.0, 0.0), bend=1.4)
    s.add(*b.skin(26000), "jade", "figure")
    # The urn on her right shoulder, its mouth turned up and out.
    prof = [(0, 0), (84, 0), (94, 10), (92, 26), (80, 38), (150, 76), (214, 146), (246, 232), (244, 312), (206, 392), (146, 446),
            (122, 474), (120, 500), (146, 526), (176, 540), (180, 552), (170, 558), (140, 548), (108, 520), (98, 480), (120, 440), (0, 420)]
    R = rot_z(math.radians(22)) @ rot_x(math.radians(6))
    foot = np.array((-196.0, 1420.0, 26.0))
    V, F = revolve(prof, 48)
    s.add(V @ R.T + foot, F, "jade", "urn")
    for y, r in ((300, 251), (318, 249)):                     # two lines cut round the belly read as beads
        ringed = [(r * math.cos(t), y, r * math.sin(t)) for t in np.linspace(0, math.tau, 49)[:-1]]
        pts = np.array(ringed + ringed[:1])
        V, F = tube(pts, 5, 6)
        s.add(V @ R.T + foot, F, "jade", f"bead{y}")
    for side in (-1, 1):
        pts = catmull_rom([(0, 492, side * 118), (0, 520, side * 200), (0, 450, side * 262), (0, 350, side * 236)], 14)
        V, F = tube(np.asarray(pts), 17, 10)
        s.add(V @ R.T + foot, F, "jade", f"handle{side}")
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--figure", required=True, choices=sorted(NAMES))
    ap.add_argument("--out", required=True)
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()
    out = Path(args.out)
    s = (bearer() if args.figure == "bearer" else bust(args.figure)).validate()
    art = Path(__file__).resolve().parents[1] / "assets/hd-backgrounds/Stage1"
    name = NAMES[args.figure]
    s.save_bundle(out, name, [art / ("RC1071.webp" if args.figure == "bearer" else "RC1076.webp")], "tools/sculpt_marbles.py",
                  "one blended skin on a turned socle")
    print(name, s.stats())
    if args.preview:
        if args.figure == "bearer":
            c, d, h = (-20, 1300, 40), 3300, (60, 1850, 60)
            s.preview(out / f"{name}.png", views=[((0, 1400, d), c), ((-d * .75, 1700, d * .65), c), ((0, 1500, -d), c),
                                                  ((200, 1750, 1500), h)], size=(600, 800))
        else:
            c, h = (0, 680, 0), (0, 1080, 0)
            s.preview(out / f"{name}.png", views=[((0, 760, 1750), c), ((-1250, 900, 1200), c), ((300, 900, -1700), c),
                                                  ((-160, 1090, 640), h)], size=(600, 800))


if __name__ == "__main__":
    main()
