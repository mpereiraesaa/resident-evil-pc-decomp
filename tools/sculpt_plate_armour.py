#!/usr/bin/env python3
"""Sculpted suit of plate armour for ROOM2050 (and 7050), from the HD art
RC2050-RC2052: a Gothic harness standing at attention on its plinth, visored
close helmet with a keeled visor, gorget, globose two-part cuirass with a plackart,
three-lame fauld with tassets, three-lame pauldrons, articulated arms with
couters and black leather gloves, cuisses, poleyns, greaves and long pointed
sabatons. The right hand grips the weapon's shaft (a lance with a conical
vamplate, or a halberd: crescent axe, back fluke, top spike, langets).

Modelled 1:1 in room units: foot at y 0, helmet top at 3400, front +Z, right
hand -X. Every part is a closed shell tagged with a material group (steel,
dark, leather, wood) for library_mesh `materials`.

    sculpt_plate_armour.py --weapon lance|halberd --out DIR [--name NAME]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import (Sculpt, catmull_rom, ellipsoid, loft, plate, prism, revolve,  # noqa: E402
                           revolve_loop, ring, rot_x, rot_y, rot_z, tube)

HELMET_TOP = 3400.0
SEG = 14          # round sections of the big parts (16 suits share a ~126k-triangle room budget)
SEG_LIMB = 12


def lerp(a, b, t):
    return a + (b - a) * t


def band(sections_spec, n, squash=None):
    """Loft of elliptical rings: spec [(y, rx, rz, cx, cz), ...]."""
    secs = [ring((cx, y, cz), rx, rz, n, squash=squash) for y, rx, rz, cx, cz in sections_spec]
    return loft(secs)


def lame_loop(r0, y0, r1, y1, thick=12, flare=0.0):
    """A thin truncated-cone band from (r0,y0) up to (r1,y1): outer edge then
    the inner edge back down; `flare` pushes the bottom rim out a little."""
    return [(r0 + flare, y0), (r1, y1), (r1 - thick, y1 - 2), (r0 + flare - thick, y0 + 4)]


def limb_tube(a, b, r_profile, n=SEG_LIMB, ellipse=None, steps=5):
    a, b = np.asarray(a, float), np.asarray(b, float)
    path = np.array([lerp(a, b, t) for t in np.linspace(0, 1, steps)])
    radii = np.interp(np.linspace(0, 1, steps), [p[0] for p in r_profile], [p[1] for p in r_profile])
    return tube(path, radii, n, ellipse=ellipse)


# ------------------------------------------------------------------- legs --
def leg(s, side):
    """`side` +1 left (x>0), -1 right."""
    x = side * 205.0
    # Sabaton: long pointed shoe, heel at z -130, toe at +500, articulated instep.
    path = np.array([[x, 62, -135], [x, 66, -80], [x, 72, 20], [x, 74, 130], [x, 70, 240],
                     [x, 60, 340], [x, 48, 420], [x, 36, 480], [x, 30, 515]])
    radii = np.array([48, 62, 72, 74, 70, 56, 40, 22, 0.0])
    V, F = tube(path, radii, 10, ellipse=(1.25, 0.9))
    s.add(V, F, "steel", f"sabaton{side}")
    for k, zc in enumerate((20, 100, 180)):      # instep lames: three shallow steps over the foot
        V, F = tube(np.array([[x, 78 + 6 * k, zc - 40], [x, 80 + 6 * k, zc + 40]]), [86 - 4 * k, 82 - 4 * k], 8,
                    ellipse=(1.15, 0.8))
        s.add(V, F, "steel", f"instep{side}{k}")
    # Greave: shin with a calf bulge behind, slightly waisted at the ankle.
    spec = [(95, 96, 104, x, -6), (380, 110, 130, x, -22), (560, 112, 134, x, -24), (800, 102, 118, x, -12), (960, 104, 112, x, -4)]
    s.add(*band(spec, SEG_LIMB), "steel", f"greave{side}")
    # Poleyn (knee cop) with its side wing: an elliptical cop proud of the joint.
    s.add(*revolve([(0, 850), (120, 870), (158, 940), (166, 985), (152, 1040), (110, 1080), (0, 1095)],
                   SEG_LIMB, centre=(x, 0, 18), axis_scale=(1.12, 1.0)), "steel", f"poleyn{side}")
    s.add(*ellipsoid((x + side * 150, 972, 0), (34, 70, 64), 4, 8), "dark", f"kneewing{side}")
    # Cuisse: thigh plate widening to the hip, its upper lame stepped.
    xt = x - side * 25
    spec = [(1040, 128, 136, x, 10), (1400, 156, 164, lerp(x, xt, 0.55), 16), (1640, 164, 170, lerp(x, xt, 0.9), 14),
            (1642, 176, 182, lerp(x, xt, 0.9), 14), (1760, 172, 176, xt, 10), (1800, 160, 160, xt, 8)]
    s.add(*band(spec, SEG_LIMB), "steel", f"cuisse{side}")
    # Tasset: a curved plate hanging from the fauld over the front of the thigh.
    u = np.linspace(-0.95, 0.95, 7)
    v = np.linspace(0, 1, 4)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    r = 205 + 18 * Vv
    cx = x - side * 40
    grid = np.stack([cx + r * np.sin(U * 1.05) + side * 30 * Vv, 1960 - 330 * Vv, 10 + r * np.cos(U * 1.05) + 30 * Vv], -1)
    s.add(*plate(grid, 12), "steel", f"tasset{side}")


# ------------------------------------------------------------------ torso --
def torso(s):
    sq = (1.0, 1.0)
    # Fauld: three overlapping lames, each a thin flaring band.
    for k, (y0, y1) in enumerate(((1850, 1945), (1935, 2030), (2020, 2110))):
        r0, r1 = 352 - 10 * k, 338 - 12 * k
        s.add(*revolve_loop(lame_loop(r0, y0, r1, y1, 12), SEG, axis_scale=(1.0, 0.78), squash=(1, 1.08)),
              "steel", f"fauld{k}")
    # Cuirass: breast and back plates as one globose shell (deeper in front).
    spec = [(2080, 318, 236, 0, 0), (2300, 366, 276, 0, 14), (2460, 390, 292, 0, 24), (2690, 378, 280, 0, 22),
            (2800, 352, 258, 0, 14), (2880, 318, 228, 0, 6), (2920, 270, 200, 0, 0)]
    s.add(*band(spec, 20, squash=(1.0, 1.2)), "steel", "cuirass")
    # Plackart: the lower breastplate lapping over the upper, with a visible ledge.
    spec = [(2070, 334, 252, 0, 2), (2250, 366, 280, 0, 14), (2400, 386, 292, 0, 22)]
    V, F = band(spec, 20, squash=(1.0, 1.2))
    s.add(V, F, "steel", "plackart")
    # Breast keel: a thin ridge down the front centre.
    path = np.array([[0, 2420, 318], [0, 2560, 330], [0, 2700, 318], [0, 2820, 292]])
    s.add(*tube(path, [10, 16, 14, 8], 6), "dark", "keel")
    # Gorget: two lames, close round the helmet's foot so that no neck shows.
    for k, (r0, y0, r1, y1) in enumerate(((268, 2825, 232, 2925), (238, 2905, 208, 2985))):
        s.add(*revolve_loop(lame_loop(r0, y0, r1, y1, 14, 6), 20, axis_scale=(1.0, 0.84 + .16 * k), squash=(1.0, 1.24 - .2 * k)), "steel", f"gorget{k}")
    s.add(*revolve([(0, 2860), (140, 2870), (140, 2950), (0, 2960)], 10), "dark", "neck")


# -------------------------------------------------------------- shoulders --
def pauldron(s, side):
    """A domed cap over the shoulder (revolved about an up-and-out axis) and
    three lames wrapping the upper arm beneath it, each a thin band."""
    c = np.array([side * 425.0, 2700.0, 0.0])
    R = rot_z(-side * math.radians(38))
    rad, thick = 258, 12
    outer = [(0, rad)] + [(rad * math.sin(math.radians(t)), rad * math.cos(math.radians(t))) for t in np.linspace(8, 78, 6)]
    inner = [((rad - thick) * math.sin(math.radians(t)), (rad - thick) * math.cos(math.radians(t)) - 4) for t in np.linspace(78, 8, 6)]
    V, F = loft([np.array([[0, rad, 0]])] + [ring((0, y, 0), r, r * 0.9, SEG) for r, y in outer[1:]] +
                [ring((0, y, 0), r, r * 0.9, SEG) for r, y in inner] + [np.array([[0, rad - thick - 4, 0]])])
    s.add(V @ R.T + c, F, "steel", f"pauldron{side}")
    # Lames: bands round the arm's axis, stepping down and widening a little.
    axis = np.array([side * 0.18, -1.0, 0.0])
    axis /= np.linalg.norm(axis)
    top = c + np.array([side * 20, -150, 0])
    for k in range(3):
        y0 = 150 * 0 + 110 * k
        prof = [(150 + 6 * k, -y0), (156 + 6 * k, -y0 - 96), (146 + 6 * k, -y0 - 98), (140 + 6 * k, -y0 - 2)]
        V, F = revolve_loop(prof, SEG_LIMB, axis_scale=(1.0, 1.08))
        # revolve_loop is about +Y; turn it to hang along `axis`
        up = np.array([0.0, 1.0, 0.0])
        ax = -axis
        v = np.cross(up, ax); sn = np.linalg.norm(v); cs = up @ ax
        if sn > 1e-9:
            vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
            Rl = np.eye(3) + vx + vx @ vx * ((1 - cs) / sn ** 2)
        else:
            Rl = np.eye(3)
        s.add(V @ Rl.T + top, F, "steel", f"lame{side}{k}")


# ------------------------------------------------------------------- arms --
def arm(s, side, shoulder, elbow, wrist, grip=None):
    shoulder, elbow, wrist = (np.asarray(p, float) for p in (shoulder, elbow, wrist))
    s.add(*limb_tube(shoulder, elbow, [(0, 104), (0.5, 104), (1, 90)], ellipse=(1.0, 1.08)), "steel", f"rerebrace{side}")
    s.add(*ellipsoid(elbow, (112, 118, 118), 5, 10), "dark", f"couter{side}")
    d = wrist - elbow
    d /= np.linalg.norm(d)
    s.add(*ellipsoid(elbow - d * 40 + np.array([side * 60, 0, 0]), (40, 86, 86), 4, 8), "dark", f"couterwing{side}")
    s.add(*limb_tube(elbow, wrist, [(0, 86), (0.6, 78), (0.85, 92), (1, 88)], ellipse=(1.0, 1.05)), "steel", f"vambrace{side}")
    # Glove: a closed fist of black leather, thumb over the fingers.
    hand = wrist + d * 95
    fist_axis = d
    up = np.array([0, 1, 0]) if abs(fist_axis[1]) < 0.9 else np.array([1, 0, 0])
    nrm = np.cross(fist_axis, up)
    nrm /= np.linalg.norm(nrm)
    bn = np.cross(nrm, fist_axis)
    R = np.column_stack([nrm, bn, fist_axis])
    V, F = ellipsoid((0, 0, 0), (74, 92, 100), 6, 10)
    s.add(V @ R.T + hand, F, "leather", f"fist{side}")
    for k in range(3):                      # knuckles: finger ridges across the front of the fist
        V, F = ellipsoid((0, 0, 0), (32, 30, 46), 3, 6)
        off = np.array([-36 + 36 * k, 40, 70])
        s.add(V @ R.T + hand + R @ off, F, "leather", f"finger{side}{k}")
    V, F = tube(np.array([[0, 0, 0], [0, 28, 30], [0, 60, 44]]), [30, 26, 16], 7)
    s.add(V @ R.T + hand + R @ np.array([side * -60, 20, 30]), F, "leather", f"thumb{side}")


# ----------------------------------------------------------------- helmet --
# One close helmet for every suit (RC2050-2052): a narrow skull, a brow that
# overhangs a real sight slit, a keeled visor pivoted at the temples and a
# cheek-and-chin plate that goes down inside the gorget.
FACE = np.radians([-96, -84, -70, -55, -40, -26, -13, 0, 13, 26, 40, 55, 70, 84, 96])


def helm_point(az, y, rx, front, back, keel):
    """A point of the helmet's horizontal section: an ellipse whose front half
    comes to an edge at the centre line (`keel` 0 = round)."""
    c = math.cos(az)
    z = front * (c + keel * (1 - abs(math.sin(az)))) / (1 + keel) if c > 0 else back * c
    return (rx * math.sin(az), y, z - 10)


def face_plate(rows, thickness):
    """A plate round the face: rows from top to bottom of (y in front, y at
    the pivots, half width, reach forward, keel)."""
    grid = [[helm_point(az, lerp(front_y, side_y, abs(math.sin(az)) ** 2), rx, front, 215, keel)
             for front_y, side_y, rx, front, keel in rows] for az in FACE]
    return plate(np.array(grid)[::-1], thickness)


def helmet(s):
    cy = HELMET_TOP
    n = 28
    angles = [2 * math.pi * k / n for k in range(n)]
    # Skull: steps in behind the face under the brow, so the slit is a real gap.
    rows = [(cy - 520, 146, 140, 150, 0), (cy - 430, 168, 158, 184, 0), (cy - 300, 190, 172, 232, 0),
            (cy - 212, 197, 176, 240, 0), (cy - 208, 203, 246, 242, .10), (cy - 160, 199, 238, 236, .06),
            (cy - 100, 176, 206, 206, .03), (cy - 50, 136, 156, 158, 0), (cy - 16, 78, 88, 90, 0)]
    secs = [np.array([helm_point(a, y, rx, f, b, k) for a in angles]) for y, rx, f, b, k in rows]
    s.add(*loft(secs + [np.array([[0, cy, -10]])]), "steel", "skull")
    s.add(*tube(np.array([[0, cy - 190, 236], [0, cy - 100, 199], [0, cy - 50, 150], [0, cy - 14, 80], [0, cy + 4, -10],
                           [0, cy - 14, -102], [0, cy - 50, -170], [0, cy - 100, -218], [0, cy - 200, -250]]),
                [6, 11, 13, 14, 14, 14, 13, 11, 6], 6), "steel", "comb")
    # The dark inside of the helmet, seen through the slit.
    s.add(*face_plate([(cy - 206, cy - 206, 199, 182, 0), (cy - 340, cy - 330, 193, 178, 0)], 8), "dark", "sight")
    # Visor: its top edge is the lower lip of the slit; an edge runs across it at the nose.
    s.add(*face_plate([(cy - 238, cy - 214, 209, 254, .16), (cy - 296, cy - 256, 215, 298, .28),
                       (cy - 392, cy - 318, 206, 244, .20)], 11), "steel", "visor")
    # Breaths: two short rows of slots either side of the keel.
    for side in (-1, 1):
        for k in range(4):
            az = side * math.radians(19 + 11 * k)
            top, low = (np.array(helm_point(az, y, rx, f, 215, q)) for y, rx, f, q in
                        ((cy - 312 + 5 * k, 214, 292, .27), (cy - 362 + 9 * k, 209, 263, .22)))
            s.add(*tube(np.array([top, low]), [5.5, 5.5], 6), "dark", f"breath{side}{k}")
        s.add(*tube(np.array([[side * 196, cy - 244, -4], [side * 224, cy - 244, -4]]), [27, 22], 10), "dark", f"pivot{side}")
    # Cheek and chin plate, tucked under the visor and down into the gorget.
    s.add(*face_plate([(cy - 370, cy - 270, 203, 236, .18), (cy - 430, cy - 400, 190, 218, .18),
                       (cy - 520, cy - 520, 164, 176, .06)], 11), "steel", "bevor")


# ---------------------------------------------------------------- weapons --
def lance(s, foot):
    fx, fz = foot
    s.add(*revolve([(0, -2), (36, 0), (34, 4300), (30, 4600), (14, 4900), (0, 5000)], 8, centre=(fx, 0, fz)), "steel", "lance")
    # Vamplate: a conical guard, wide rim down at the hand, apex up the shaft.
    s.add(*revolve_loop([(236, 1470), (210, 1500), (90, 2150), (44, 2380), (36, 2380), (74, 2150), (196, 1488), (222, 1458)],
                        SEG, centre=(fx, 0, fz)), "steel", "vamplate")
    s.add(*revolve([(0, 1455), (60, 1458), (62, 1475), (0, 1478)], 8, centre=(fx, 0, fz)), "dark", "vamplate-cap")


def halberd(s, foot):
    fx, fz = foot
    s.add(*revolve([(0, -2), (30, 0), (28, 4660), (0, 4662)], 8, centre=(fx, 0, fz)), "wood", "shaft")
    s.add(*revolve([(0, 4560), (44, 4570), (40, 4740), (0, 4750)], 8, centre=(fx, 0, fz)), "steel", "socket")
    s.add(*revolve([(0, 4700), (30, 4720), (26, 4980), (14, 5180), (0, 5320)], 8, centre=(fx, 0, fz)), "steel", "spike")
    # Axe blade forward (+z), its flat facing +-x; a hooked fluke behind.
    blade = [(32, 4520), (160, 4490), (300, 4510), (396, 4600), (432, 4760), (416, 4930), (350, 5060), (210, 5110), (32, 5040)]
    s.add(*prism(blade, (fx, 0, fz), (0, 0, 1), (0, 1, 0), 18), "steel", "axe")
    fluke = [(-32, 4680), (-150, 4640), (-290, 4560), (-318, 4610), (-230, 4720), (-110, 4790), (-32, 4800)]
    s.add(*prism(fluke, (fx, 0, fz), (0, 0, 1), (0, 1, 0), 16), "steel", "fluke")
    for sign in (-1, 1):                     # langets: straps down the shaft
        s.add(*prism([(-12, 4150), (12, 4150), (12, 4580), (-12, 4580)], (fx + sign * 30, 0, fz), (0, 0, 1), (0, 1, 0), 6),
              "dark", f"langet{sign}")


# ------------------------------------------------------------------ build --
def build(weapon="halberd"):
    s = Sculpt()
    s.wrap = 2400.0        # the steel wraps round each plate: no seam down a limb
    for side in (-1, 1):
        leg(s, side)
    torso(s)
    for side in (-1, 1):
        pauldron(s, side)
    helmet(s)
    foot = (-440.0, 330.0)
    # Right arm: forward and down to grip the shaft; left arm hangs, hand at the hip.
    arm(s, -1, (-440, 2640, 0), (-500, 2160, 90), (-452, 1850, 240))
    arm(s, 1, (440, 2640, 0), (520, 2150, 30), (470, 1640, 90))
    if weapon == "lance":
        lance(s, foot)
    elif weapon == "halberd":
        halberd(s, foot)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weapon", default="halberd", choices=["halberd", "lance", "none"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default=None)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    name = args.name or f"sculpt-plate-armour-{args.weapon}"
    s = build(args.weapon).validate()
    HD = Path(__file__).resolve().parents[1] / "assets/hd-backgrounds"
    s.save_bundle(out, name, [f'{HD}/Stage2/RC205{c}.webp' for c in '012'], "tools/sculpt_plate_armour.py", args.notes)
    print(name, s.stats())
    if args.preview:
        s.preview(out / f"{name}-preview.png")


if __name__ == "__main__":
    main()
