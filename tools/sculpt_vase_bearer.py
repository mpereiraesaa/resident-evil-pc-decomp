#!/usr/bin/env python3
"""Sculpted jade vase-bearer for ROOM1070 (6070), the art room's statue.

From the HD art RC1070 (from above, east), RC1071 (cam 1, west, the face)
and RC1072 (over the urn): an Art Deco female bust rising from a turned,
ringed socle; head bowed under a draped hood; both arms raised, the left
hand cupping the belly of a round urn, the right hand on its rim; the urn
tilted to her right with its wide mouth up and out. One material (jade).

Asset axes: Y up from the pedestal top (y 0) to the urn's lip, front +Z (she
faces +Z; the reading turns her to face west). Modelled at her true size:
2390 tall.

    sculpt_vase_bearer.py --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, plate, revolve, revolve_loop, ring, rot_x, rot_y, rot_z, tube  # noqa: E402

JADE = "jade"
DETAIL = 1.0


def D(n):
    return int(round(n * DETAIL))


def sections(spec, n=28):
    n = D(n)
    """Loft of elliptical rings: [(y, rx, rz, cx, cz, front_bulge), ...]; a
    positive bulge pushes the +z half out (a chest), negative the -z half."""
    secs = []
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    for y, rx, rz, cx, cz, bulge in spec:
        f = 1 + bulge * np.clip(np.sin(a), 0, 1) ** 1.5
        secs.append(np.column_stack([cx + rx * np.cos(a), np.full(n, float(y)), cz + rz * f * np.sin(a)]))
    return loft(secs)


def socle(s):
    # Turned base: a flared foot, a waist, the thick ring, a shoulder.
    prof = [(0, 0), (330, 0), (336, 40), (300, 90), (230, 150), (170, 240), (150, 330), (158, 400), (190, 450),
            (215, 490), (205, 540), (0, 560)]
    s.add(*revolve(prof, D(36)), JADE, "socle")
    s.add(*revolve_loop([(250, 410), (262, 440), (250, 470), (226, 470), (216, 440), (226, 410)], 32), JADE, "ring-big")
    s.add(*revolve_loop([(214, 330), (222, 348), (214, 366), (196, 366), (190, 348), (196, 330)], 28), JADE, "ring-small")


def torso(s):
    # Art Deco: a broad smooth chest and massive rounded shoulders rising
    # from the socle's waist, no modelled anatomy below the collarbones.
    spec = [(520, 196, 150, 0, 0, 0.0), (640, 216, 160, 0, 0, 0.05), (780, 236, 170, 0, 4, 0.12),
            (920, 280, 196, 0, 10, 0.3), (1040, 330, 224, 0, 16, 0.36), (1140, 372, 240, 0, 18, 0.3),
            (1240, 410, 236, 0, 14, 0.16), (1320, 430, 220, 0, 8, 0.04), (1390, 380, 190, 0, 4, 0.0),
            (1440, 220, 140, 0, 10, 0.0), (1500, 128, 112, 0, 16, 0.0), (1580, 118, 106, 0, 30, 0.0),
            (1640, 124, 112, 0, 44, 0.0)]
    s.add(*sections(spec, 32), JADE, "torso")
    for side in (-1, 1):
        s.add(*ellipsoid((side * 330, 1330, 10), (170, 130, 150), D(8), D(14)), JADE, f"shoulder{side}")


def head(s):
    # Bowed head: the skull tilted forward, the face a shallower loft under the hood.
    c = np.array([0, 1760, 70])
    R = rot_x(math.radians(28))
    V, F = ellipsoid((0, 0, 0), (150, 176, 158), D(10), D(20))
    s.add(V @ R.T + c, F, JADE, "skull")
    # Face mask: brow, cheekbones, nose, chin, projected forward of the skull.
    V, F = ellipsoid((0, -30, 84), (112, 126, 80), D(8), D(16))
    s.add(V @ R.T + c, F, JADE, "face")
    nose = np.array([[0, 20, 120], [0, -30, 150], [0, -58, 150]]) @ R.T + c
    s.add(*tube(nose, [20, 24, 0], 8), JADE, "nose")
    V, F = ellipsoid((0, -96, 108), (34, 14, 24), 5, 10)
    s.add(V @ R.T + c, F, JADE, "lips")
    V, F = ellipsoid((0, -140, 86), (46, 32, 40), 6, 12)
    s.add(V @ R.T + c, F, JADE, "chin")
    # Hood: a draped cowl as one closed shell round the head, a little larger
    # than the skull, flaring down to the shoulders behind; at the face the
    # section is drawn in under the face mask so the features emerge from it.
    n = D(28)
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    secs = [np.array([[0, 200, -20]])]
    for y, rx, rz, cz, open_ in ((176, 90, 90, -20, 0.0), (120, 160, 150, -24, 0.0), (40, 192, 176, -30, 0.55),
                                 (-60, 200, 182, -36, 0.8), (-160, 206, 190, -50, 0.85), (-270, 226, 206, -80, 0.7),
                                 (-380, 262, 230, -120, 0.45), (-440, 280, 236, -140, 0.2)):
        x = rx * np.cos(a)
        z = cz + rz * np.sin(a)
        front = np.clip(np.sin(a), 0, 1) ** 2 * open_        # 1 straight ahead
        x = x * (1 - 0.35 * front)
        z = np.where(np.sin(a) > 0, z - front * (rz * 0.55), z)
        secs.append(np.column_stack([x, np.full(n, float(y)), z]))
    secs.append(np.array([[0, -450, -120]]))
    V, F = loft(secs)
    s.add(V @ R.T + c, F, JADE, "hood")


def arm(s, side, shoulder, elbow, wrist, hand_dir, palm_up):
    shoulder, elbow, wrist = (np.asarray(p, float) for p in (shoulder, elbow, wrist))
    path = catmull_rom([shoulder, shoulder + (elbow - shoulder) * 0.5 + np.array([side * 20, 0, 0]), elbow,
                        elbow + (wrist - elbow) * 0.5, wrist], D(14))
    radii = np.interp(np.linspace(0, 1, D(14)), [0, 0.15, 0.5, 0.55, 0.85, 1.0], [136, 124, 108, 104, 84, 70])
    s.add(*tube(path, radii, D(14), ellipse=(1.0, 0.92)), JADE, f"arm{side}")
    s.add(*ellipsoid(elbow, (112, 116, 112), D(6), D(12)), JADE, f"elbow{side}")
    # Hand: a palm plate in the hand's frame, four fingers and a thumb.
    d = np.asarray(hand_dir, float)
    d /= np.linalg.norm(d)
    up = np.asarray(palm_up, float)
    up -= d * (up @ d)
    up /= np.linalg.norm(up)
    sidev = np.cross(d, up)
    Rh = np.column_stack([sidev, up, d])
    V, F = ellipsoid((0, 0, 52), (74, 30, 92), D(6), D(12))
    s.add(V @ Rh.T + wrist, F, JADE, f"palm{side}")
    for k, (off, length, bend) in enumerate(((-45, 86, 0.9), (-15, 102, 1.0), (15, 98, 1.0), (44, 80, 0.9))):
        base = np.array([off, 6, 100])
        p1 = base + np.array([0, -18 * bend, 44])
        p2 = p1 + np.array([0, -34 * bend, 36])
        p3 = p2 + np.array([0, -30 * bend, 20])
        pts = np.array([base, p1, p2, p3]) * (length / 100)
        V, F = tube(catmull_rom(pts * 1.25, D(5)), np.interp(np.linspace(0, 1, D(5)), [0, 0.33, 0.66, 1], [22, 20, 17, 0]), D(8))
        s.add(V @ Rh.T + wrist, F, JADE, f"finger{side}{k}")
    pts = np.array([[-50, -4, 30], [-78, -18, 60], [-90, -34, 86], [-92, -44, 104]]) * np.array([side * -1 if side > 0 else 1, 1, 1])
    V, F = tube(catmull_rom(pts * 1.2, D(5)), np.interp(np.linspace(0, 1, D(5)), [0, 0.33, 0.66, 1], [24, 22, 18, 0]), D(8))
    s.add(V @ Rh.T + wrist, F, JADE, f"thumb{side}")


def urn(s):
    # Round-bellied pot, wide mouth, tilted to her right (+x) with the mouth up and out.
    # One closed lathe: up the outside, over the lip and down into the bowl.
    prof = [(0, 0), (120, 0), (128, 30), (260, 120), (336, 250), (340, 330), (300, 440), (248, 500), (238, 540),
            (266, 560), (296, 584), (300, 602), (286, 612), (262, 606), (238, 560), (218, 500), (190, 440), (0, 410)]
    V, F = revolve(prof, D(40))
    V = V * 1.15
    R = rot_z(math.radians(-26)) @ rot_x(math.radians(-10))
    c = np.array([90, 1900, 140])
    s.add(V @ R.T + c, F, JADE, "urn")
    for side in (-1, 1):                    # small handles on the shoulders
        pts = np.array([[side * 250, 250, 60], [side * 330, 270, 110], [side * 360, 330, 120], [side * 330, 380, 110],
                        [side * 260, 400, 60]])
        V, F = tube(catmull_rom(pts * 1.15, D(8)), 29, D(10))
        s.add(V @ R.T + c, F, JADE, f"handle{side}")


def build():
    s = Sculpt()
    socle(s)
    torso(s)
    head(s)
    # Left arm (her left, -x... she faces +Z so her right hand is at -X): the
    # right hand reaches up to the rim, the left cups the belly.
    arm(s, -1, (-360, 1340, 10), (-520, 1700, 150), (-300, 2060, 280), (0.9, 0.3, -0.3), (0.3, 1.0, 0.4))
    arm(s, 1, (360, 1340, 10), (540, 1660, 130), (380, 2260, 170), (-0.6, 0.6, 0.3), (0.2, 0.7, -0.7))
    urn(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-vase-bearer")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    ap.add_argument("--detail", type=float, default=1.0)
    args = ap.parse_args()
    out = Path(args.out)
    global DETAIL
    DETAIL = args.detail
    if args.detail != 1.0 and args.name == "sculpt-vase-bearer":
        args.name = "sculpt-vase-bearer-v2"
    s = build().validate()
    HD = Path(__file__).resolve().parents[4] / "assets/hd-backgrounds"
    s.save_bundle(out, args.name, [HD / f"Stage1/RC107{c}.webp" for c in "012"], "tools/sculpt_vase_bearer.py", args.notes)
    print(args.name, s.stats())
    if args.preview:
        c = (0, 1300, 80)
        s.preview(out / f"{args.name}-preview.png", views=[((0, 1300, 4200), c), ((-4200, 1300, 80), c),
                                                            ((4200, 1300, 80), c), ((2600, 3600, 2600), c)], size=(800, 1100))
        c = (0, 1950, 120)
        s.preview(out / f"{args.name}-upper.png", views=[((0, 1900, 2000), c), ((-2000, 1900, 120), c),
                                                          ((1400, 2800, 1400), c), ((0, 3400, 900), c)], size=(800, 900))


if __name__ == "__main__":
    main()
