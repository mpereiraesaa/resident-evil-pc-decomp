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
        z = 26 + 30 * (1 - t ** 2)
        secs.append(np.column_stack([ring_pts[:, 0], ring_pts[:, 1], np.full(m, z)]))
    secs.append(np.array([[CENTRE[0], CENTRE[1], 58.0]]))
    V, F = loft(secs, cap_start=True, cap_end=False)
    s.add(V, F, "field", "field")


def vines(s):
    """Dense thin scrolling ornament in relief: two mirrored main stems from
    the top corners down round the plaque to the tip, each throwing small
    spirals and leaves, plus an inner scroll pair above the plaque and a
    bead along the rim."""
    def spiral(centre, r0, turns, sign, z, k=14):
        pts = []
        for t in np.linspace(0, turns * 2 * math.pi, k):
            r = r0 * (1 - 0.8 * t / (turns * 2 * math.pi))
            pts.append([centre[0] + sign * r * math.cos(t), centre[1] + r * math.sin(t), z])
        return np.array(pts)

    for side in (-1, 1):
        ctrl = [(side * 400, 1380), (side * 330, 1180), (side * 380, 980), (side * 330, 800), (side * 250, 640),
                (side * 190, 480), (side * 110, 300), (side * 40, 120)]
        path2 = catmull_rom(ctrl, 40)
        path = np.column_stack([path2[:, 0], path2[:, 1], np.full(len(path2), 50.0)])
        s.add(*tube(path, np.linspace(13, 6, 40), 7), "field", f"stem{side}")
        for k, (t0, sgn, rad) in enumerate(((0.08, 1, 70), (0.2, -1, 60), (0.34, 1, 64), (0.48, -1, 54), (0.62, 1, 50),
                                             (0.76, -1, 42), (0.88, 1, 34))):
            i = int(t0 * 39)
            p = path[i]
            d = path[min(i + 1, 39)] - path[max(i - 1, 0)]
            d /= np.linalg.norm(d)
            nrm = np.array([-d[1] * sgn, d[0] * sgn, 0.0])
            c = p + nrm * (rad + 10) + d * 20
            sp = spiral(c[:2], rad, 1.4, side * sgn, 50)
            sp = np.vstack([p, sp])
            s.add(*tube(sp, np.linspace(9, 3, len(sp)), 6), "field", f"scroll{side}{k}")
            leaf = p + nrm * (rad * 0.6) - d * 30
            V, F = ellipsoid((0, 0, 0), (26, 12, 7), 4, 8)
            ang = math.atan2(nrm[1], nrm[0])
            Rz = np.array([[math.cos(ang), -math.sin(ang), 0], [math.sin(ang), math.cos(ang), 0], [0, 0, 1]])
            s.add(V @ Rz.T + leaf + np.array([0, 0, 52]), F, "field", f"leaf{side}{k}")
        # inner scroll above the plaque
        sp = spiral((side * 150, 1180), 90, 1.6, side, 50)
        s.add(*tube(sp, np.linspace(10, 3, len(sp)), 6), "field", f"inner{side}")
    out = np.array(outline_shield(12))
    rim = CENTRE + (out - CENTRE) * 0.965
    path = np.column_stack([rim[:, 0], rim[:, 1], np.full(len(rim), 34.0)])
    path = np.vstack([path, path[:1]])
    s.add(*tube(path, 9, 6), "field", "bead")


def plaque(s):
    """Octagonal centre plaque (circumradius 220) with a slightly raised face,
    and a delicate leaf-and-scroll border on it: a ring of small leaves
    inside the octagon's edge, not a thick wreath."""
    oct_ = [(220 * math.cos(k * math.pi / 4 + math.pi / 8), 220 * math.sin(k * math.pi / 4 + math.pi / 8)) for k in range(8)]
    s.add(*prism(oct_, (CENTRE[0], CENTRE[1], 50), (1, 0, 0), (0, 1, 0), 22, centred=False), "plaque", "plaque")
    inner = [(190 * math.cos(k * math.pi / 4 + math.pi / 8), 190 * math.sin(k * math.pi / 4 + math.pi / 8)) for k in range(8)]
    s.add(*prism(inner, (CENTRE[0], CENTRE[1], 72), (1, 0, 0), (0, 1, 0), 6, centred=False), "plaque", "plaque-face")
    for k in range(16):
        a = k * 2 * math.pi / 16 + math.pi / 16
        r = 165
        c = np.array([CENTRE[0] + r * math.cos(a), CENTRE[1] + r * math.sin(a), 80])
        V, F = ellipsoid((0, 0, 0), (20, 8, 5), 4, 8)
        Rz = np.array([[math.cos(a + 0.5), -math.sin(a + 0.5), 0], [math.sin(a + 0.5), math.cos(a + 0.5), 0], [0, 0, 1]])
        s.add(V @ Rz.T + c, F, "wreath", f"plaque-leaf{k}")


def build():
    s = Sculpt()
    field(s)
    vines(s)
    plaque(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="sculpt-greenhouse-shield")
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
