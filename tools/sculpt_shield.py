#!/usr/bin/env python3
"""Sculpted suspended shield for the greenhouse aquarium (ROOM10C0/60C0,
Codex's room; inventory #16). From RC10C5 (the close-up) and RC10C2/3: a
heater shield, broad and slightly cambered, drawn to a point below, its
field carrying a raised scrolling vine ornament, and an octagonal plaque
at the centre ringed by a raised laurel wreath. Groups: field (the green
shield with its ornament), plaque (the pale centre), wreath.

The ornament is modelled as real relief: thick vine stems winding over the
field, each a closed swept tube, plus leaf lobes. Asset axes: the back is
z = 0 (hangs flat on the wall/glass), relief towards +Z, Y up, 900 tall.

    sculpt_shield.py --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, plate, prism, ring, tube  # noqa: E402


def outline_shield(n=12):
    """Codex's measured outline (to-sculptor.md, ACK #8-#12), flat, from the
    bottom tip: 900 wide, 1509.346 up the face; broad straight upper sides,
    a short shoulder and a pointed lower field. Returned CCW from the tip,
    with the long straight edges subdivided (`n` points each) so the
    cambered field can be lofted from it."""
    corners = [(0, 0), (350, 391.312), (450, 559.017), (450, 1509.346), (-450, 1509.346), (-450, 559.017), (-350, 391.312)]
    pts = []
    for i in range(len(corners)):
        a, b = np.array(corners[i], float), np.array(corners[(i + 1) % len(corners)], float)
        k = n if np.linalg.norm(b - a) > 500 else 4
        for t in np.linspace(0, 1, k, endpoint=False):
            pts.append(tuple(a + (b - a) * t))
    return pts


CENTRE = np.array([0.0, 830.0])          # the plaque's centre up the face
CORNERS = np.array([(0, 0), (350, 391.312), (450, 559.017), (450, 1509.346), (-450, 1509.346), (-450, 559.017), (-350, 391.312)], float)
RIM_Z = 26.0
DOME_Z = 30.0


def radial_fraction(x, y):
    """|p - CENTRE| / |edge - CENTRE| along the ray from CENTRE through p:
    0 at the centre, 1 on the outline, > 1 outside."""
    p = np.array([x, y], float) - CENTRE
    d = np.linalg.norm(p)
    if d < 1e-9:
        return 0.0
    u = p / d
    best = None
    for i in range(len(CORNERS)):
        a, b = CORNERS[i] - CENTRE, CORNERS[(i + 1) % len(CORNERS)] - CENTRE
        e = b - a
        den = u[0] * e[1] - u[1] * e[0]
        if abs(den) < 1e-12:
            continue
        tt = (a[0] * e[1] - a[1] * e[0]) / den          # along the ray
        ss = (a[0] * u[1] - a[1] * u[0]) / den          # along the edge
        if tt > 0 and -1e-9 <= ss <= 1 + 1e-9:
            best = tt if best is None else min(best, tt)
    return d / best if best else 10.0


def field_z(x, y):
    """The cambered field's front surface at (x, y) (flat RIM_Z at the rim)."""
    t = min(1.0, radial_fraction(x, y))
    return RIM_Z + DOME_Z * (1 - t ** 2)


def inside(x, y, limit=0.94):
    """Pull a point inside the outline (at radial fraction `limit` at most)."""
    t = radial_fraction(x, y)
    if t <= limit:
        return x, y
    p = (np.array([x, y]) - CENTRE) * (limit / t) + CENTRE
    return float(p[0]), float(p[1])


def on_field(points, radius, sink=0.4):
    """Relief points clamped inside the outline and seated on the field:
    the tube's centre sits (1 - sink) * radius above the surface, so it
    overlaps the plate by `sink` of its radius instead of floating."""
    out = []
    for (x, y, _), r in zip(points, np.broadcast_to(radius, (len(points),))):
        x, y = inside(x, y)
        out.append([x, y, field_z(x, y) + (1 - sink) * r])
    return np.array(out)


def field(s):
    """Cambered field as one closed loft: the outline at the back (z 0),
    then rings shrinking towards the centre with z rising to a shallow
    dome, capped at the centre; the back face is capped at z 0."""
    out = np.array(outline_shield(12))
    m = len(out)
    rings = 7
    secs = [np.column_stack([out[:, 0], out[:, 1], np.zeros(m)])]
    for i in range(rings):
        t = 1 - i / rings                     # 1 at the rim, 0 at the centre
        ring_pts = CENTRE + (out - CENTRE) * t
        z = RIM_Z + DOME_Z * (1 - t ** 2)
        secs.append(np.column_stack([ring_pts[:, 0], ring_pts[:, 1], np.full(m, z)]))
    secs.append(np.array([[CENTRE[0], CENTRE[1], RIM_Z + DOME_Z + 2.0]]))
    V, F = loft(secs, cap_start=True, cap_end=False)
    s.add(V, F, "field", "field")


def leaf_outline(length, width, lobes=4):
    """A lobed acanthus leaf silhouette (x along the leaf, y across), tip at
    +length, base at 0; lobes scallop both edges and curl back at the tip."""
    pts = []
    n = lobes * 2 + 1
    for i in range(n + 1):
        t = i / n
        w = width * (0.25 + 0.75 * math.sin(math.pi * min(1.0, t * 1.15))) * (1 - 0.35 * t)
        scallop = 1 - 0.35 * (0.5 - 0.5 * math.cos(2 * math.pi * lobes * t))
        pts.append((length * t, w * scallop))
    pts.append((length * 1.02, 0.0))
    for i in range(n, -1, -1):
        t = i / n
        w = width * (0.25 + 0.75 * math.sin(math.pi * min(1.0, t * 1.15))) * (1 - 0.35 * t)
        scallop = 1 - 0.35 * (0.5 - 0.5 * math.cos(2 * math.pi * lobes * t + 0.9))
        pts.append((length * t, -w * scallop * 0.85))
    return pts


def leaf(s, base, angle_deg, length, width, name, thick=18, rise=12, group="field"):
    """A thick leaf plate on the field: `base` (x, y) at its stalk, pointing
    `angle_deg` (0 = +x, 90 = up the shield), curling off the field towards
    its tip by `rise`. Clamped inside the outline; seated on the field."""
    a = math.radians(angle_deg)
    ex = np.array([math.cos(a), math.sin(a), 0.0])
    ey = np.array([-math.sin(a), math.cos(a), 0.0])
    pts = leaf_outline(length, width)
    # clamp: pull the base inside the outline, then scale the leaf if its tip would leave it
    bx, by = inside(*base, 0.93)
    tip = (bx + ex[0] * length, by + ex[1] * length)
    t = radial_fraction(*tip)
    if t > 0.93:
        f = max(0.4, 0.93 / t)
        pts = [(x * f, y * f) for x, y in pts]
        length *= f
    z0 = field_z(bx, by) - 6
    V, F = prism(pts, (bx, by, z0), ex, ey, thick, centred=False)
    # curl: raise the far half of the plate off the field a little (both faces), keeping it closed
    along = (V - np.array([bx, by, z0])) @ ex
    V = V + np.outer(np.clip(along / max(length, 1), 0, 1) ** 2 * rise, [0, 0, 1.0])
    # every vertex inside the outline (the lobes can poke past the rim): pull
    # strays towards the centre, and re-seat them on the field there
    for i in range(len(V)):
        t = radial_fraction(V[i, 0], V[i, 1])
        if t > 0.95:
            x, y = inside(V[i, 0], V[i, 1], 0.95)
            V[i, 0], V[i, 1] = x, y
    s.add(V, F, group, name)


def scroll(s, centre, r0, turns, sign, name, r_tube=(10, 4), z_extra=0.0, group="field"):
    pts = []
    k = 16
    for t in np.linspace(0, turns * 2 * math.pi, k):
        r = r0 * (1 - 0.78 * t / (turns * 2 * math.pi))
        pts.append([centre[0] + sign * r * math.cos(t), centre[1] + r * math.sin(t), 0.0])
    radii = np.linspace(r_tube[0], r_tube[1], k)
    s.add(*tube(on_field(np.array(pts), radii), radii, 6), group, name)


def vines(s):
    """Dense foliate scrollwork laid out as RC10C5 shows it (shape reference):
    a central stem from the plaque down to the tip throwing broad lobed
    leaves alternately either side; mirrored volutes with leaf clusters
    beside the plaque and in the upper corners, a palmette over the plaque;
    the narrow perimeter bead."""
    # central stem, plaque foot (y ~600) to the tip
    stem = catmull_rom([(0, 600), (0, 450), (0, 300), (0, 150), (0, 60)], 24)
    radii = np.linspace(16, 7, 24)
    s.add(*tube(on_field(np.column_stack([stem, np.zeros(24)]), radii), radii, 7), "field", "stem-centre")
    # lower leaves off the stem, alternating, broad, sweeping down and out
    for i, (y, L, W) in enumerate(((560, 230, 86), (470, 210, 80), (380, 180, 70), (290, 150, 60), (200, 110, 46))):
        for side in (-1, 1):
            leaf(s, (side * 14, y), 90 + side * (118 + 8 * i), L, W, f"lower-leaf{i}{side}")
    # paired side stems from the plaque's shoulders up and out to the top corners, with volutes and leaves
    for side in (-1, 1):
        ctrl = [(side * 200, 760), (side * 300, 900), (side * 360, 1060), (side * 330, 1230), (side * 230, 1360)]
        path2 = catmull_rom(ctrl, 30)
        radii = np.linspace(13, 6, 30)
        s.add(*tube(on_field(np.column_stack([path2, np.zeros(30)]), radii), radii, 7), "field", f"stem-side{side}")
        scroll(s, (side * 300, 1400), 80, 1.3, side, f"volute-top{side}", (10, 4))
        scroll(s, (side * 390, 1000), 70, 1.3, -side, f"volute-mid{side}", (10, 4))
        scroll(s, (side * 250, 650), 60, 1.2, side, f"volute-low{side}", (9, 4))
        # leaf clusters along the side stems
        for j, (x, y, ang, L, W) in enumerate(((330, 850, 10, 170, 64), (380, 1120, 70, 180, 66), (300, 1300, 120, 170, 62),
                                                (240, 1440, 165, 150, 56), (330, 980, -30, 150, 58), (200, 760, -60, 130, 50))):
            leaf(s, (side * x, y), 90 + side * (ang - 90), L, W, f"side-leaf{j}{side}")
        # leaves tucked beside the plaque and over the top of it
        leaf(s, (side * 240, 700), 90 + side * 40, 150, 56, f"plaque-leaf{side}")
        leaf(s, (side * 60, 1060), 90 + side * 25, 190, 70, f"palmette{side}")
    leaf(s, (0, 1065), 90, 230, 80, "palmette-centre")
    # upper corner fillers and the top band of small leaves
    for side in (-1, 1):
        for j, (x, y, ang, L, W) in enumerate(((410, 1460, 200, 120, 46), (150, 1470, 160, 110, 42), (420, 760, 20, 120, 46),
                                                (420, 620, 50, 110, 44))):
            leaf(s, (side * x, y), 90 + side * (ang - 90), L, W, f"fill-leaf{j}{side}")
    # Field fill: leaf plates on a hex grid over the whole field, each turned
    # to swirl about the nearest volute centre, skipping the plaque and the
    # rim, so the foliage covers the field as densely as the art's.
    centres = [(300, 1400), (-300, 1400), (390, 1000), (-390, 1000), (250, 650), (-250, 650), (0, 200)]
    rng = np.random.default_rng(9)
    k = 0
    for row, y in enumerate(np.arange(120, 1480, 105)):
        for x in np.arange(-430 + (row % 2) * 52, 431, 105):
            if radial_fraction(x, y) > 0.86 or np.hypot(x, y - CENTRE[1]) < 265:
                continue
            cx, cy = min(centres, key=lambda c: np.hypot(x - c[0], y - c[1]))
            ang = math.degrees(math.atan2(y - cy, x - cx)) + 90 * (1 if x >= 0 else -1) + rng.uniform(-18, 18)
            L = rng.uniform(110, 160); W = rng.uniform(44, 62)
            leaf(s, (x, y), ang, L, W, f"fill{k}", thick=16, rise=10)
            k += 1
    # perimeter band
    out = np.array(outline_shield(12))
    rim = CENTRE + (out - CENTRE) * 0.965
    path = on_field(np.column_stack([rim, np.zeros(len(rim))]), 9, sink=0.5)
    path = np.vstack([path, path[:1]])
    s.add(*tube(path, 9, 6), "field", "bead")


def plaque(s):
    """Octagonal centre plaque (circumradius 220) with a slightly raised face,
    and a delicate leaf-and-scroll border on it: a ring of small leaves
    inside the octagon's edge, not a thick wreath."""
    oct_ = [(220 * math.cos(k * math.pi / 4 + math.pi / 8), 220 * math.sin(k * math.pi / 4 + math.pi / 8)) for k in range(8)]
    z0 = field_z(CENTRE[0] + 220, CENTRE[1]) - 8          # sunk into the dome at the octagon's edge
    s.add(*prism(oct_, (CENTRE[0], CENTRE[1], z0), (1, 0, 0), (0, 1, 0), RIM_Z + DOME_Z + 14 - z0, centred=False), "plaque", "plaque")
    inner = [(190 * math.cos(k * math.pi / 4 + math.pi / 8), 190 * math.sin(k * math.pi / 4 + math.pi / 8)) for k in range(8)]
    top = RIM_Z + DOME_Z + 14
    s.add(*prism(inner, (CENTRE[0], CENTRE[1], top), (1, 0, 0), (0, 1, 0), 6, centred=False), "plaque", "plaque-face")
    # A ring of pale marks round the plaque: short raised strokes of varying
    # bend and length (the art's glyph-like forms, kept as honest uncertain
    # shapes, not letters), on the plaque face.
    rng = np.random.default_rng(5)
    for k in range(14):
        a = k * 2 * math.pi / 14 + math.pi / 14
        r = 150
        c = np.array([CENTRE[0] + r * math.cos(a), CENTRE[1] + r * math.sin(a), top + 6 + 4])
        n = 4
        ln = rng.uniform(34, 60)
        bend = rng.uniform(-0.9, 0.9)
        pts = []
        for i in range(n):
            t = i / (n - 1) - 0.5
            pts.append([c[0] + math.cos(a + math.pi / 2) * t * ln - math.sin(a + math.pi / 2) * bend * (t * t - 0.25) * ln,
                        c[1] + math.sin(a + math.pi / 2) * t * ln + math.cos(a + math.pi / 2) * bend * (t * t - 0.25) * ln, c[2]])
        s.add(*tube(np.array(pts), [5, 6, 6, 5], 5), "wreath", f"mark{k}")


def build():
    s = Sculpt()
    field(s)
    vines(s)
    plaque(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-greenhouse-shield-v3")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    s = build().validate()
    HD = Path(__file__).resolve().parents[4] / "assets/hd-backgrounds"
    s.save_bundle(out, args.name, [HD / f"Stage1/RC10C{c}.webp" for c in "235"], "tools/sculpt_shield.py", args.notes)
    print(args.name, s.stats())
    if args.preview:
        c = (0, 760, 40)
        s.preview(out / f"{args.name}-preview.png", views=[((0, 760, 3000), c), ((-2200, 900, 1800), c),
                                                            ((1800, -600, 2000), c), ((300, 1400, 900), (0, 830, 60))],
                  size=(800, 900), colours={"field": (46, 92, 70), "plaque": (210, 205, 180), "wreath": (120, 150, 90)})


if __name__ == "__main__":
    main()
