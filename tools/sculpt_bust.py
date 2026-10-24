#!/usr/bin/env python3
"""Sculpted classical bust: ROOM10F0's niche bust (a man with long wavy hair
and a draped mantle over a truncated chest, RC10F4 close-up), and the white
busts of 7170 and the 1070 storeroom by its `--style` variants.

Built from closed shells: a square moulded socle, a truncated chest with
arm stumps and a draped mantle, the neck, a skull, a sculpted face (a thick
relief plate whose height field carries brow, eye sockets, nose, lips and
chin) and the hair as a cap with falling locks. One material group (stone).

Asset axes: Y up from the socle's foot, the face towards +Z. Modelled at a
natural bust size, 1400 tall; the reading's `height` rescales it.

    sculpt_bust.py --out DIR [--style long-hair|short-hair|woman] [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, plate, prism, revolve, ring, rot_x, rot_y, tube  # noqa: E402

STONE = "stone"
DETAIL = 1.0


def D(n):
    return int(round(n * DETAIL))


def gauss(x, y, cx, cy, sx, sy):
    return np.exp(-(((x - cx) / sx) ** 2 + ((y - cy) / sy) ** 2))


def socle(s):
    s.add(*prism([(-200, -200), (200, -200), (200, 200), (-200, 200)], (0, 0, 0), (1, 0, 0), (0, 0, -1), 60, centred=False), STONE, "foot")
    s.add(*prism([(-170, -170), (170, -170), (170, 170), (-170, 170)], (0, 60, 0), (1, 0, 0), (0, 0, -1), 70, centred=False), STONE, "socle")
    s.add(*prism([(-190, -190), (190, -190), (190, 190), (-190, 190)], (0, 130, 0), (1, 0, 0), (0, 0, -1), 30, centred=False), STONE, "socle-cap")
    s.add(*revolve([(0, 158), (110, 160), (96, 200), (120, 240), (0, 242)], 16), STONE, "stem")


def chest(s, style):
    # Truncated chest, wider than deep, the cut flat and slightly convex.
    # RC10F4: a broad flat chest cut square at the shoulders, not an egg.
    spec = [(236, 250, 110, 0, 0), (300, 320, 140, 0, 0), (420, 390, 160, 0, 6), (540, 430, 172, 0, 10), (640, 440, 172, 0, 8),
            (700, 420, 164, 0, 6), (740, 320, 140, 0, 8), (770, 170, 110, 0, 10)]
    a = np.linspace(0, 2 * math.pi, D(24), endpoint=False)
    secs = []
    for y, rx, rz, cx, cz in spec:
        f = 1 + 0.08 * np.clip(np.sin(a), 0, 1) ** 2          # a slightly fuller chest in front
        secs.append(np.column_stack([cx + rx * np.cos(a), np.full(D(24), float(y)), cz + rz * f * np.sin(a)]))
    s.add(*loft(secs), STONE, "chest")
    for side in (-1, 1):                                       # arm stumps
        s.add(*ellipsoid((side * 410, 610, 0), (70, 100, 150), D(6), D(12)), STONE, f"stump{side}")
    if style in ("curls", "woman"):
        s.add(*ellipsoid((0, 560, 110), (230, 110, 120), 6, 14), STONE, "bodice")
    # Mantle: a draped sash from the left shoulder across the chest, with folds.
    # Mantle: a broad drape from the right shoulder across the chest to the
    # left side, with folds running with it.
    u = np.linspace(0, 1, D(15))
    v = np.linspace(0, 1, D(7))
    U, Vv = np.meshgrid(u, v, indexing="ij")
    ang = -1.0 + U * 2.7
    # the band hugs the chest's own ellipse (rx ~430, rz ~172 at the shoulders)
    rx = 420 + 24 * Vv
    rz = 168 + 24 * Vv
    x = rx * np.sin(ang) * (1.0 - 0.1 * U)
    y = 700 - 300 * U ** 1.2 - 150 * Vv
    z = rz * np.cos(ang) + 14 * np.cos(U * 16 + Vv * 2) * (0.4 + 0.6 * Vv)
    s.add(*plate(np.stack([x, y, z], -1), 22), STONE, "mantle")


def head(s, style):
    neck = np.array([[0, 700, 10], [0, 800, 14], [0, 900, 20]])
    s.add(*tube(neck, [118, 108, 112], D(14)), STONE, "neck")
    c = np.array([0.0, 1060.0, 0.0])
    s.add(*ellipsoid(c, (128, 162, 142), D(10), D(20)), STONE, "skull")
    # Face: a relief plate over the front of the skull. u across (-1 left ..
    # +1 right), v down (0 brow line .. 1 chin); the height field is the
    # forward depth over an ellipsoidal base.
    u = np.linspace(-1, 1, D(23))
    v = np.linspace(-0.15, 1.05, D(27))
    U, Vv = np.meshgrid(u, v, indexing="ij")
    x = U * 112 * (1 - 0.22 * np.clip(Vv - 0.55, 0, 1))        # the jaw narrows
    y = 1180 - Vv * 300
    base = np.sqrt(np.clip(1 - (U * 0.92) ** 2 - ((Vv - 0.45) / 0.85) ** 2, 0, 1)) * 128
    relief = (18 * gauss(U, Vv, 0, 0.05, 0.9, 0.12)                       # brow ridge
              - 14 * (gauss(U, Vv, -0.42, 0.22, 0.24, 0.12) + gauss(U, Vv, 0.42, 0.22, 0.24, 0.12))   # eye sockets
              + 10 * (gauss(U, Vv, -0.42, 0.24, 0.16, 0.07) + gauss(U, Vv, 0.42, 0.24, 0.16, 0.07))    # eyeballs
              + 42 * gauss(U, Vv, 0, 0.42, 0.14, 0.24) * (0.4 + 0.6 * Vv)                            # nose ridge
              + 16 * (gauss(U, Vv, -0.16, 0.56, 0.1, 0.07) + gauss(U, Vv, 0.16, 0.56, 0.1, 0.07))    # nostrils
              + 12 * gauss(U, Vv, 0, 0.72, 0.3, 0.05) + 10 * gauss(U, Vv, 0, 0.82, 0.26, 0.05)       # lips
              - 8 * gauss(U, Vv, 0, 0.77, 0.3, 0.025)                                                # the mouth line
              + 18 * gauss(U, Vv, 0, 0.98, 0.3, 0.1)                                                 # chin
              + 10 * (gauss(U, Vv, -0.6, 0.45, 0.25, 0.2) + gauss(U, Vv, 0.6, 0.45, 0.25, 0.2)))     # cheekbones
    z = 10 + base + relief
    s.add(*plate(np.stack([x, y, z], -1), 30), STONE, "face")
    # Hair: a cap over the crown and back, parted; locks falling to the shoulders.
    if style == "bald":
        return
    s.add(*ellipsoid(c + np.array([0, 30, -34]), (150, 166, 156), D(10), D(20)), STONE, "hair-cap")
    if style == "curls":
        # Short curly hair: a cap of knobbly curls over the crown, temples and nape,
        # laid on a grid round the head above the brow line.
        rng = np.random.default_rng(3)
        k = 0
        for lat in (0.1, 0.4, 0.7, 1.0):
            n = {0.1: 12, 0.4: 10, 0.7: 7, 1.0: 3}[lat]
            for j in range(n):
                ang = math.pi / 2 + (j + 0.5) / n * 2 * math.pi + rng.uniform(-0.1, 0.1)
                front = abs(((ang - 3 * math.pi / 2 + math.pi) % (2 * math.pi)) - math.pi)   # 0 at the face
                if lat < 0.55 and front < 0.9:
                    continue                                # leave the face open below the hairline
                la = lat * 1.2 - 0.1 + rng.uniform(-0.05, 0.05)
                r = 150 + (22 if front < 1.3 else 0)        # the front curls stand proud of the brow
                x = r * math.cos(ang) * math.cos(la)
                z = -r * math.sin(ang) * math.cos(la) * 0.95 - 26
                y = 24 + r * math.sin(la)
                rad = rng.uniform(34, 48)
                s.add(*ellipsoid(c + np.array([x, y, z]), (rad, rad * 0.75, rad), D(4), D(8)), STONE, f"curl{k}")
                k += 1
        return
    # the fringe: a thick wave over the brow, parted in the middle
    for side in (-1, 1):
        path = np.array([[0, 1236, 118], [side * 60, 1226, 126], [side * 112, 1200, 104], [side * 146, 1150, 66], [side * 158, 1080, 30]])
        s.add(*tube(catmull_rom(path, D(5)), np.interp(np.linspace(0, 1, D(5)), [0, .25, .5, .75, 1], [30, 42, 44, 36, 0]), D(8), ellipse=(1.0, 0.65)), STONE, f"fringe{side}")
    if style in ("long-hair", "woman"):
        rng = np.random.default_rng(7)
        for k in range(20):
            a = -0.56 + k * 1.12 / 19                         # round the head, front-left to front-right via the back
            ang = math.pi * (0.5 + a)                          # 0.5 pi = front
            sx, sz = math.cos(ang), -math.sin(ang)
            top = c + np.array([sx * 140, 60, sz * 150 - 20])
            drop = 470 + 80 * abs(a) + rng.uniform(-30, 30)
            mid = top + np.array([sx * 60, -drop * 0.5, sz * 50 + 20 * math.sin(k)])
            end = top + np.array([sx * 95, -drop, sz * 70])
            path = catmull_rom([top, mid, end], D(9))
            wave = np.sin(np.linspace(0, 7, D(9)) + k)
            path[:, 0] += 22 * wave * (1 - abs(sx))
            path[:, 2] += 22 * wave * (1 - abs(sz))
            s.add(*tube(path, np.interp(np.linspace(0, 1, D(9)), np.linspace(0, 1, 9), [54, 58, 56, 52, 46, 40, 32, 22, 0]), D(8), ellipse=(1.0, 0.75)), STONE, f"lock{k}")
    else:
        for k in range(10):
            ang = math.pi * (0.55 + k * 0.9 / 9)
            sx, sz = math.cos(ang), -math.sin(ang)
            top = c + np.array([sx * 140, 50, sz * 150 - 20])
            end = top + np.array([sx * 40, -200, sz * 30])
            s.add(*tube(np.array([top, (top + end) / 2, end]), [40, 36, 0], D(7)), STONE, f"lock{k}")


def face_relief(U, Vv):
    """Height field of a classical face over (u across, v down the face)."""
    return (18 * gauss(U, Vv, 0, 0.05, 0.9, 0.12)
            - 12 * (gauss(U, Vv, -0.4, 0.22, 0.24, 0.12) + gauss(U, Vv, 0.4, 0.22, 0.24, 0.12))
            + 11 * (gauss(U, Vv, -0.4, 0.24, 0.16, 0.07) + gauss(U, Vv, 0.4, 0.24, 0.16, 0.07))
            + 40 * gauss(U, Vv, 0, 0.42, 0.14, 0.24) * (0.4 + 0.6 * Vv)
            + 15 * (gauss(U, Vv, -0.16, 0.56, 0.1, 0.07) + gauss(U, Vv, 0.16, 0.56, 0.1, 0.07))
            + 12 * gauss(U, Vv, 0, 0.72, 0.3, 0.05) + 10 * gauss(U, Vv, 0, 0.82, 0.26, 0.05)
            - 8 * gauss(U, Vv, 0, 0.77, 0.3, 0.025)
            + 18 * gauss(U, Vv, 0, 0.98, 0.3, 0.1)
            + 12 * (gauss(U, Vv, -0.6, 0.45, 0.25, 0.2) + gauss(U, Vv, 0.6, 0.45, 0.25, 0.2)))


def build_10f0():
    """ROOM10F0's niche bust (RC10F4), as connected shells: square socle;
    ONE chest loft (truncated chest flaring to broad square shoulders, the
    top narrowing into a short wide neck); the mantle as a diagonal fold
    seated on the chest; ONE hair-and-head loft (a lofted shell whose rings
    hug the neck in front below the chin, spread wide on the shoulders at
    the sides and back, and carry wave relief), with a compact face plate
    in front of it. 1256 tall."""
    s = Sculpt()
    socle(s)
    n = D(28)
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    front = np.clip(np.sin(a), 0, 1)                     # 1 at the front (+z)
    # --- chest + shoulders + neck + mantle, ONE shell: the drape is modelled
    # into the chest's own rings as a raised diagonal band (30 proud, with
    # three fold ridges) that stays inside the chest silhouette.
    spec = [(232, 150, 90), (290, 330, 118), (360, 405, 132), (480, 432, 140), (620, 442, 144), (715, 446, 144),
            (745, 430, 138), (765, 330, 124), (785, 160, 110), (815, 112, 100), (870, 108, 96), (905, 120, 106)]
    ys = [t[0] for t in spec]
    secs = []
    for y in np.linspace(232, 905, D(36)):
        rx = np.interp(y, ys, [t[1] for t in spec]); rz = np.interp(y, ys, [t[2] for t in spec])
        f = 1 + 0.06 * front ** 2
        # the band: for each ring point, its "band coordinate" is the signed distance from the
        # diagonal (from the right shoulder, front, at y 690 to the left side at y 360)
        ang = np.arctan2(np.sin(a), np.cos(a))                   # -pi..pi, 0 at +x (the right)
        band_y = 690 - 330 * np.clip((math.pi / 2 - ang) / (math.pi * 0.8), 0, 1)   # the band's centre height at this angle
        dist = (y - band_y) / 95.0
        in_front = np.clip(np.sin(a) + 0.15, 0, 1) ** 0.5           # only over the front and right shoulder
        band = np.exp(-dist * dist) * in_front * (1 if 300 < y < 760 else 0.0)
        ridges = 1 + 0.35 * np.cos(dist * 7.0)
        proud = 1 + 0.07 * band * ridges
        secs.append(np.column_stack([rx * proud * np.cos(a), np.full(n, float(y)), rz * f * proud * np.sin(a)]))
    s.add(*loft(secs), STONE, "chest")

    # --- hair + head, one shell: rings from the hem on the shoulders to the crown
    c_y = 1040.0
    secs = [np.array([[0, 700, -20]])]
    for y in np.linspace(705, 1245, D(24)):
        t_head = (y - c_y) / 215.0
        skull = 140 * math.sqrt(max(0.0, 1 - t_head * t_head))      # the skull's radius at this height
        hair_depth = 0.0 if y > 1200 else min(1.0, (1200 - y) / 220)
        below_chin = max(0.0, (880 - y) / 180)                       # 0 at the chin, 1 at the hem
        r = np.full(n, max(skull, 20.0))
        # at the back and sides the hair stands off the skull and spreads down to the shoulders
        side_back = 1 - front
        crown = max(0.0, (y - 1000) / 250)                             # volume over the crown and back of the head
        r = r + side_back * (40 + 90 * hair_depth * (0.6 + 0.4 * side_back) + 38 * crown) + side_back * below_chin * 95
        # in front, below the chin, the ring hugs the neck; above it, the face plate stands proud
        neck = 108 + 10 * below_chin
        r = np.where(front > 0.15, r * (1 - front * below_chin) + neck * front * below_chin, r)
        locks = (20 * np.sin(7 * a + y / 90.0 + 0.5 * np.sin(y / 55.0)) + 9 * np.sin(13 * a - y / 40.0)) * (0.25 + 0.75 * side_back)
        parting = -16 * np.exp(-((a - math.pi / 2) / 0.25) ** 2) * max(0.0, (y - 1100) / 150)   # parted at the crown, front
        r = r + (locks + parting) * (0.35 + 0.65 * hair_depth)
        rz = r * (1.04 if y > 880 else 1.0)
        secs.append(np.column_stack([r * np.cos(a), np.full(n, float(y)), -20 + rz * np.sin(a)]))
    secs.append(np.array([[0, 1256, -20]]))
    s.add(*loft(secs), STONE, "hair-head")
    # --- face plate over the front of the head
    u = np.linspace(-1, 1, D(23)); v = np.linspace(-0.12, 1.05, D(27))
    U, Vv = np.meshgrid(u, v, indexing="ij")
    x = U * 128 * (1 - 0.2 * np.clip(Vv - 0.55, 0, 1))
    y = 1178 - Vv * 320
    base = np.sqrt(np.clip(1 - (U * 0.9) ** 2 - ((Vv - 0.45) / 0.9) ** 2, 0, 1)) * 140
    z = -20 + 6 + base + 1.15 * face_relief(U, Vv)
    s.add(*plate(np.stack([x, y, z], -1), 40), STONE, "face")
    # ears tucked into the hair
    for side in (-1, 1):
        s.add(*ellipsoid((side * 150, 1030, -10), (16, 40, 28), D(4), D(8)), STONE, f"ear{side}")
    return s


def build(style="long-hair"):
    if style == "10f0":
        return build_10f0()
    s = Sculpt()
    socle(s)
    chest(s, style)
    head(s, style)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--style", default="long-hair", choices=["long-hair", "short-hair", "woman", "curls", "bald", "10f0"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default=None)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    ap.add_argument("--detail", type=float, default=1.0)
    args = ap.parse_args()
    out = Path(args.out)
    global DETAIL
    DETAIL = args.detail
    name = args.name or (f"sculpt-bust-10f0-v4" if args.style == "10f0" else f"sculpt-bust-{args.style}" + ("-v2" if args.detail != 1.0 else ""))
    s = build(args.style).validate()
    HD = Path(__file__).resolve().parents[4] / "assets/hd-backgrounds"
    EV = Path(__file__).resolve().parents[3] / "room3d-readings-final/evidence"
    s.save_bundle(out, name, [HD / "Stage1/RC10F4.webp", HD / "Stage1/RC1076.webp", EV / "room7170/camera1-original.png",
                              EV / "room7170/camera2-original.png"], "tools/sculpt_bust.py", args.notes)
    print(name, s.stats())
    if args.preview:
        c = (0, 800, 0)
        s.preview(out / f"{name}-preview.png", views=[((0, 800, 2600), c), ((-2600, 800, 0), c), ((1800, 1500, 1800), c),
                                                      ((600, 1100, 1300), (0, 1050, 0))], size=(800, 1000))


if __name__ == "__main__":
    main()
