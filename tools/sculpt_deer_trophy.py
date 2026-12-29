#!/usr/bin/env python3
"""Sculpted mounted stag head for ROOM2080 (7080) and the trophy room 7150.

From the HD art RC2080 (close-up from below), RC2081 and the 7150 originals
(cams 2, 3, 6, 7): a shield plaque on the wall, the neck swelling out of it
and the head turned down to a tapering muzzle, ears laid back, dark eyes and
nose, and two antlers: main beams rising, sweeping out and back, then
forward, with brow, bez and trez tines and a forked crown; every tine tapers
to a point. Groups: fur (head, neck, ears), bone (antlers), wood (plaque),
dark (eyes, nose), cloth (the optional drape behind the 2080 plaque).

Asset axes: the wall is the plane z = 0 (the plaque's back), the room is +Z,
Y up. Modelled at a natural stag size (plaque ~640 tall, antler span ~1500);
the reading's `height` rescales it (2080's head is giant).

    sculpt_deer_trophy.py --out DIR [--style stag|elk] [--drape] [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import (Sculpt, catmull_rom, ellipsoid, loft, plate, prism, revolve, ring, rot_x, rot_y,  # noqa: E402
                           rot_z, tube)


DETAIL = 1.0      # 1 = the delivered v1 density; 2 = arm's-length v2


def D(n):
    return int(round(n * DETAIL))


def head_and_neck(s, style):
    # One swept loft from the plaque out and down to the nose: elliptical
    # sections (wider than tall at the neck, taller than wide at the muzzle).
    big = style == "elk"
    ctrl = [(0, 0, -40), (0, 70, 150), (0, 90, 320), (0, 30, 470), (0, -110, 610), (0, -250, 740), (0, -330, 820)]
    path = catmull_rom(ctrl, D(30))
    t = np.linspace(0, 1, D(30))
    rx = np.interp(t, [0, 0.2, 0.42, 0.55, 0.7, 0.9, 1.0], [205, 230, 200, 150, 112, 80, 48])
    ry = np.interp(t, [0, 0.2, 0.42, 0.55, 0.7, 0.9, 1.0], [250, 280, 240, 170, 128, 96, 56])
    if big:
        rx, ry = rx * 1.08, ry * 1.12
    # the sweep's section frame: normal = horizontal side (x), binormal = up-ish
    secs = []
    tang = np.gradient(path, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    a = np.linspace(0, 2 * math.pi, D(28), endpoint=False)
    for i in range(len(path)):
        side = np.array([1.0, 0, 0])
        up = np.cross(side, tang[i])
        up /= np.linalg.norm(up)
        # a stag's neck is deeper below (the brisket) than above
        bulge = np.where(np.sin(a) < 0, 1.0 + 0.25 * (1 - t[i]) * (-np.sin(a)), 1.0)
        secs.append(path[i] + rx[i] * np.cos(a)[:, None] * side + ry[i] * bulge[:, None] * np.sin(a)[:, None] * up)
    secs.append(path[-1][None] + np.array([[0, -8, 50]]))
    s.add(*loft(secs), "fur", "head")
    # Brow and jaw: the skull dome over the eyes, the lower jaw under the muzzle.
    s.add(*ellipsoid((0, 110, 440), (150, 110, 170), D(10), D(20)), "fur", "brow")
    s.add(*ellipsoid((0, -240, 650), (98, 56, 150), D(8), D(16)), "fur", "jaw")
    # Nose pad and nostrils.
    s.add(*ellipsoid((0, -330, 856), (50, 38, 34), D(6), D(12)), "dark", "nose")
    # Eyes: dark almonds on the head's sides, just forward of the brow.
    for side in (-1, 1):
        s.add(*ellipsoid((side * 146, 20, 556), (30, 30, 36), D(6), D(12)), "dark", f"eye{side}")
        s.add(*ellipsoid((side * 138, 22, 556), (34, 40, 50), D(6), D(12)), "fur", f"lid{side}")
    # Ears: flattened cones laid out and back from behind the antlers.
    for side in (-1, 1):
        base = np.array([side * 150, 150, 330])
        tip = base + np.array([side * 260, 120, -170])
        path_e = np.array([base, base + (tip - base) * 0.35, base + (tip - base) * 0.7, tip])
        V, F = tube(path_e, [40, 58, 44, 0], D(10), ellipse=(1.0, 0.45))
        s.add(V, F, "fur", f"ear{side}")


def antler(s, side, style):
    """Main beam and tines for one side (`side` -1 or +1 along x). The stag
    (7150) rises in a V; the elk (2080) sweeps out, forward and low under a
    4400 ceiling, as RC2080 shows from above."""
    big = style == "elk"
    if big:
        beam_ctrl = [(side * 90, 190, 300), (side * 230, 340, 340), (side * 480, 460, 440), (side * 800, 520, 600),
                     (side * 1100, 540, 780), (side * 1340, 580, 980), (side * 1480, 660, 1160)]
        radii = np.interp(np.linspace(0, 1, D(24)), [0, 0.1, 0.5, 0.9, 1.0], [96, 84, 64, 36, 0])
    else:
        beam_ctrl = [(side * 80, 180, 300), (side * 170, 380, 250), (side * 300, 560, 160), (side * 470, 760, 60),
                     (side * 610, 950, 40), (side * 690, 1130, 120), (side * 710, 1280, 260)]
        radii = np.interp(np.linspace(0, 1, D(24)), [0, 0.1, 0.5, 0.9, 1.0], [50, 42, 32, 20, 0])
    beam = catmull_rom(beam_ctrl, D(24))
    s.add(*tube(beam, radii, D(12)), "bone", f"beam{side}")
    s.add(*revolve([(0, 150), (66, 158), (72, 194), (0, 204)], 12, centre=(side * 80, 0, 300)), "bone", f"burr{side}")

    def tine(t_along, direction, length, r0=22, name="tine"):
        i = int(t_along * (len(beam) - 1))
        root = beam[i]
        d = np.asarray(direction, float)
        d /= np.linalg.norm(d)
        pts = [root - d * 20, root + d * length * 0.35, root + d * length * 0.7 + np.array([0, length * 0.08, 0]), root + d * length]
        V, F = tube(catmull_rom(pts, D(6)), np.interp(np.linspace(0, 1, D(6)), [0, 0.35, 0.7, 1], [r0, r0 * 0.8, r0 * 0.5, 0]), D(10))
        s.add(V, F, "bone", f"{name}{side}")

    if big:
        tine(0.1, (side * 0.2, 0.25, 1.0), 500, 50, "brow")            # brow tines forward over the face
        tine(0.22, (side * 0.3, 0.4, 1.0), 480, 46, "bez")
        tine(0.4, (side * 0.3, 0.75, 0.65), 440, 42, "trez")           # up and forward from the beam
        tine(0.58, (side * 0.2, 0.8, 0.6), 460, 40, "royal")
        tine(0.75, (side * 0.1, 0.85, 0.2), 420, 34, "crown-a")
        tine(0.88, (side * 0.6, 0.6, 0.5), 360, 30, "crown-b")
    else:
        tine(0.12, (side * 0.3, 0.55, 1.0), 300, 24, "brow")
        tine(0.3, (side * 0.4, 0.7, 0.85), 260, 22, "bez")
        tine(0.55, (side * 0.55, 0.65, 0.5), 280, 20, "trez")
        tine(0.82, (side * 0.2, 0.95, -0.3), 240, 18, "crown-a")
        tine(0.9, (side * 0.75, 0.6, 0.2), 200, 16, "crown-b")


def plaque(s, drape):
    # Shield outline (x, y) in the wall plane, the point at the bottom.
    pts = [(0, -420), (120, -400), (230, -320), (280, -180), (290, -20), (270, 120), (200, 200), (120, 230),
           (60, 210), (0, 240)]
    outline = pts + [(-x, y) for x, y in reversed(pts[1:-1])]
    s.add(*prism(outline, (0, 0, 0), (1, 0, 0), (0, 1, 0), 44, centred=False), "wood", "plaque")
    inner = [(x * 0.84, y * 0.84 + 10) for x, y in outline]
    s.add(*prism(inner, (0, 0, 44), (1, 0, 0), (0, 1, 0), 18, centred=False), "wood", "plaque-field")
    if drape:
        # A tan cloth hung behind the plaque, folds running down, wider at the hem.
        u = np.linspace(-1, 1, 15)
        v = np.linspace(0, 1, 9)
        U, Vv = np.meshgrid(u, v, indexing="ij")
        x = U * (420 + 220 * Vv)
        y = 520 - 1500 * Vv
        z = -6 + 26 * np.cos(U * 7.5) * (0.3 + 0.7 * Vv) + 12 * (1 - np.abs(U))
        s.add(*plate(np.stack([x, y, z], -1), 10), "cloth", "drape")


def build(style="stag", drape=False):
    s = Sculpt()
    plaque(s, drape)
    head_and_neck(s, style)
    for side in (-1, 1):
        antler(s, side, style)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--style", default="stag", choices=["stag", "elk"])
    ap.add_argument("--drape", action="store_true")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default=None)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    ap.add_argument("--detail", type=float, default=1.0, help="mesh density factor (2 for the v2 assets)")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    global DETAIL
    DETAIL = args.detail
    name = args.name or f"sculpt-deer-trophy-{args.style}" + ("-draped" if args.drape else "") + ("-v2" if args.detail != 1.0 else "")
    s = build(args.style, args.drape).validate()
    HD = Path(__file__).resolve().parents[4] / "assets/hd-backgrounds"
    EV = Path(__file__).resolve().parents[3] / "room3d-readings-final/evidence"
    s.save_bundle(out, name, [f'{HD}/Stage2/RC2080.webp', f'{HD}/Stage2/RC2081.webp'] + [f'{EV}/room7150/camera{c}-original.png' for c in (2, 3, 6, 7)], "tools/sculpt_deer_trophy.py", args.notes)
    print(name, s.stats())
    if args.preview:
        c = (0, 300, 300)
        s.preview(out / f"{name}-preview.png", views=[((0, 300, 3200), c), ((-3000, 300, 700), c), ((-1800, -1500, 2200), c),
                                                      ((2200, 1400, 2000), c)], size=(800, 900))


if __name__ == "__main__":
    main()
