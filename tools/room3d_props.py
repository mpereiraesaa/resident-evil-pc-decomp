"""Everyday props for room readings: the one good model of each kind.

A chair, a table, a toilet, a wash basin, a set of shelves, a planked crate and
a cardboard carton. Every room that asks for the plain kind
gets the same model at its own size and in its own material. Room y runs down:
tops are more negative than bottoms.
"""
import math

import numpy as np

from room3d_furniture import Frame, prism, soft_box


def _facing_quad(mesh, pts, material, want):
    """A quad (or triangle) facing `want`."""
    a, b, c = (np.asarray(pts[i], float) for i in (0, 1, -1))
    if np.cross(b - a, c - a) @ np.asarray(want, float) < 0:
        pts = list(reversed(pts))
    mesh.poly([tuple(map(float, p)) for p in pts], material)


def crisp_box(mesh, lo, hi, bevel, material, omit=()):
    """An axis-aligned box with its twelve edges cut by `bevel`, so each edge
    catches the light instead of ending in a hard line."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    b = min(bevel, float((hi - lo).min()) * 0.45)
    names = {(0, 0): "west", (0, 1): "east", (1, 0): "top", (1, 1): "bottom", (2, 0): "south", (2, 1): "north"}
    centre = (lo + hi) / 2

    def corner(axis, s):
        """The box corner `s` (0/1 per axis) as it stands on the face across `axis`."""
        p = np.where(s, hi, lo).astype(float)
        for k in range(3):
            if k != axis:
                p[k] += -b if s[k] else b
        return p
    for axis in range(3):
        u, v = [k for k in range(3) if k != axis]
        for end in (0, 1):
            if names[(axis, end)] in omit:
                continue
            quad = []
            for su, sv in ((0, 0), (1, 0), (1, 1), (0, 1)):
                s = [0, 0, 0]
                s[axis], s[u], s[v] = end, su, sv
                quad.append(tuple(corner(axis, s)))
            mesh.poly_away(quad, material, tuple(centre))
    for axis in range(3):                                    # the twelve edges run along `axis`
        u, v = [k for k in range(3) if k != axis]
        for su in (0, 1):
            for sv in (0, 1):
                if names[(u, su)] in omit or names[(v, sv)] in omit:
                    continue
                s0, s1 = [0, 0, 0], [0, 0, 0]
                s0[u] = s1[u] = su
                s0[v] = s1[v] = sv
                s1[axis] = 1
                mesh.poly_away([tuple(corner(u, s0)), tuple(corner(u, s1)), tuple(corner(v, s1)), tuple(corner(v, s0))],
                               material, tuple(centre))
    for s in np.ndindex(2, 2, 2):                            # and the eight corners
        if any(names[(k, s[k])] in omit for k in range(3)):
            continue
        mesh.poly_away([tuple(corner(k, s)) for k in range(3)], material, tuple(centre))


def _frame_box(mesh, frame, u0, u1, y0, y1, w0, w1, bevel, material):
    p, q = np.array(frame.at(u0, y0, w0)), np.array(frame.at(u1, y1, w1))
    crisp_box(mesh, np.minimum(p, q), np.maximum(p, q), bevel, material)


def tapered_post(mesh, foot, head, half_foot, half_head, material, bevel=0.22):
    """A square post between two points, `half_foot` to `half_head` wide, its
    four long edges cut."""
    rings = []
    for p, h in ((foot, half_foot), (head, half_head)):
        c = h * bevel
        plan = [(-h + c, -h), (h - c, -h), (h, -h + c), (h, h - c), (h - c, h), (-h + c, h), (-h, h - c), (-h, -h + c)]
        rings.append([(p[0] + a, p[1], p[2] + b) for a, b in plan])
    inside = tuple((foot[k] + head[k]) / 2 for k in range(3))
    for i in range(8):
        j = (i + 1) % 8
        mesh.poly_away([rings[0][i], rings[0][j], rings[1][j], rings[1][i]], material, inside)
    for r in rings:
        mesh.poly_away(r, material, inside)


def side_chair(mesh, o, floor, use):
    """The plain side chair: tapered front legs, back legs that rise into a
    raked back, a rail and a seat with cut edges, a curved crest over two
    slats (or a `padded` back) and low stretchers."""
    x, z = o["at"]
    half = o.get("half", 260)
    seat_y, back = o.get("seat_y", floor - 700), o.get("back", floor - 1500)
    wood, seat = use(o.get("material", "wood")), use(o.get("seat", "velvet"))
    frame = Frame((x - half, z - half, x + half, z + half), o.get("facing", "north"))
    S, leg = 2 * half, 27                                    # `leg` is half a leg's width
    lean = (seat_y - back) * 0.13
    rail = seat_y + 45

    def raked(y):
        """How far the back leans behind the seat at height `y`."""
        return lean * max(0.0, (seat_y - y) / max(seat_y - back, 1.0))
    for w in (leg + 12, S - leg - 12):
        tapered_post(mesh, frame.at(S - leg - 12, floor, w), frame.at(S - leg - 12, rail, w), leg * 0.68, leg, wood)
        tapered_post(mesh, frame.at(leg - 22, floor, w), frame.at(leg + 14, rail, w), leg * 0.72, leg, wood)
        tapered_post(mesh, frame.at(leg + 14, rail, w), frame.at(leg + 14 - lean, back + 40, w), leg, leg * 0.74, wood)
        _frame_box(mesh, frame, leg + 20, S - leg - 20, floor - 235, floor - 200, w - 13, w + 13, 5, wood)
        _frame_box(mesh, frame, leg + 20, S - leg - 20, rail, rail + 85, w - 16, w + 16, 6, wood)
    _frame_box(mesh, frame, S / 2 - 14, S / 2 + 14, floor - 232, floor - 203, leg + 20, S - leg - 20, 5, wood)
    for u in (leg + 14, S - leg - 12):
        _frame_box(mesh, frame, u - 16, u + 16, rail, rail + 85, leg + 20, S - leg - 20, 6, wood)
    if o.get("padded"):
        soft_box(mesh, frame, 24, S + 6, seat_y - 45, rail, 0, S, 32, seat)
    else:
        _frame_box(mesh, frame, 8, S + 10, seat_y, rail, -4, S + 4, 14, seat)

    def rail_across(y0, y1, thick, bow, crest, material, steps=8, w0=leg + 26, w1=S - leg - 26):
        """A back rail between the posts, bowed backwards by `bow`, its top
        edge arched by `crest`."""
        rows = []
        for k in range(steps + 1):
            t = k / steps
            arch = math.sin(math.pi * t)
            w = w0 + (w1 - w0) * t
            top = y0 - crest * arch
            rows.append([frame.at(leg + 14 - raked(y) - bow * arch + side * thick / 2, y, w)
                         for y, side in ((top, 1), (top, -1), (y1, -1), (y1, 1))])
        for a, b in zip(rows, rows[1:]):
            mid = tuple(np.mean(a + b, axis=0))
            for i in range(4):
                j = (i + 1) % 4
                # Two triangles: a bowed and raked strip is not flat.
                mesh.poly_away([a[i], a[j], b[j]], material, mid)
                mesh.poly_away([a[i], b[j], b[i]], material, mid)
        for r in (rows[0], rows[-1]):
            mesh.poly_away(r, material, tuple(np.mean(rows[steps // 2], axis=0)))
    tall = seat_y - back
    rail_across(back + 55, back + 55 + tall * 0.17, 30, 26, 45, wood, w0=0, w1=S)
    if o.get("padded"):
        rail_across(back + 60 + tall * 0.17, seat_y - tall * 0.20, 62, 24, 0, seat)
    else:
        for f in (0.36, 0.60):
            rail_across(back + 55 + tall * f, back + 55 + tall * (f + 0.12), 20, 24, 14, wood)


def plain_table(mesh, o, floor, use):
    """The plain table: a top with cut edges on a recessed moulding, an apron
    and tapered square legs under its corners, a stretcher where it is long.
    A `thickness` past 300 is a body of drawers under the top."""
    x0, z0, x1, z1 = o["box"]
    top = o["top"]
    wood = use(o.get("material", "wood"))
    thick = o.get("thickness", 120)
    w, d = x1 - x0, z1 - z0
    short = min(w, d)
    slab = min(70.0, max(38.0, thick * 0.55))
    crisp_box(mesh, (x0, top, z0), (x1, top + slab, z1), min(16, slab * 0.3), wood)
    under = top + slab
    inset = min(90.0, short * 0.07)
    crisp_box(mesh, (x0 + inset * 0.45, under, z0 + inset * 0.45), (x1 - inset * 0.45, under + 22, z1 - inset * 0.45), 8, wood)
    half = max(32.0, min(75.0, short * 0.05, o.get("leg", 160) / 2))
    apron = thick - slab if thick > 300 else max(90.0, min(170.0, (floor - top) * 0.11))
    a0, a1 = under + 22, under + 22 + apron
    px = (x0 + inset + half, x1 - inset - half)
    pz = (z0 + inset + half, z1 - inset - half)
    for lx in px:
        for lz in pz:
            crisp_box(mesh, (lx - half, a0, lz - half), (lx + half, a1 + 30, lz + half), half * 0.18, wood)
            tapered_post(mesh, (lx, floor, lz), (lx, a1 + 30, lz), half * 0.62, half * 0.94, wood)
    t = 20.0
    for lz in pz:
        crisp_box(mesh, (px[0] + half, a0, lz - t), (px[1] - half, a1, lz + t), 6, wood)
    for lx in px:
        crisp_box(mesh, (lx - t, a0, pz[0] + half), (lx + t, a1, pz[1] - half), 6, wood)
    if thick > 300:                                         # two drawers across each long side
        knob = use(o.get("handles", "brass"))
        along_x = w >= d
        for side in (-1, 1):
            face = (pz if along_x else px)[(side + 1) // 2] + side * t
            lo, hi = ((px if along_x else pz)[0] + half + 30, (px if along_x else pz)[1] - half - 30)
            mid = (lo + hi) / 2
            for a, b in ((lo, mid - 12), (mid + 12, hi)):
                p, q = sorted((face, face + side * 14))
                box = ((a, a0 + 24, p), (b, a1 - 24, q)) if along_x else ((p, a0 + 24, a), (q, a1 - 24, b))
                crisp_box(mesh, *box, 6, wood)
                c, y = (a + b) / 2, (a0 + a1) / 2
                at = (c, y, face + side * 34) if along_x else (face + side * 34, y, c)
                mesh.sphere(at, 24, knob, rings=6, segments=10)
    elif max(w, d) > 2600:                                   # a long table stands on a stretcher
        y1 = floor - (floor - top) * 0.16
        bar = half * 0.5
        if w >= d:
            for lx in px:
                crisp_box(mesh, (lx - bar, y1 - 90, pz[0] + half * 0.7), (lx + bar, y1, pz[1] - half * 0.7), 7, wood)
            m = (z0 + z1) / 2
            crisp_box(mesh, (px[0] + bar, y1 - 80, m - bar), (px[1] - bar, y1 - 10, m + bar), 7, wood)
        else:
            for lz in pz:
                crisp_box(mesh, (px[0] + half * 0.7, y1 - 90, lz - bar), (px[1] - half * 0.7, y1, lz + bar), 7, wood)
            m = (x0 + x1) / 2
            crisp_box(mesh, (m - bar, y1 - 80, pz[0] + bar), (m + bar, y1 - 10, pz[1] - bar), 7, wood)


def _loft(mesh, rings, material, cap_first=False, cap_last=False, inward=False):
    """Bands between rings of matching points. The faces look away from each
    band's own middle, or into it with `inward`."""
    n = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        mid = np.mean(np.asarray(a + b, float), axis=0)
        for i in range(n):
            j = (i + 1) % n
            for tri in ((a[i], a[j], b[j]), (a[i], b[j], b[i])):
                want = np.mean(np.asarray(tri, float), axis=0) - mid
                p, q, r = (np.asarray(t, float) for t in tri)
                if np.linalg.norm(np.cross(q - p, r - p)) < 1e-3:
                    continue
                _facing_quad(mesh, list(tri), material, -want if inward else want)
    for on, ring, y in ((cap_first, rings[0], rings[1]), (cap_last, rings[-1], rings[-2])):
        if on:
            c = np.mean(np.asarray(ring, float), axis=0)
            want = (0, c[1] - np.mean([p[1] for p in y]), 0)
            if inward:
                want = (0, -want[1], 0)
            for i in range(n):
                _facing_quad(mesh, [tuple(c), ring[i], ring[(i + 1) % n]], material, want)


def toilet(mesh, o, floor, use):
    """A pedestal toilet: a waisted foot swelling into an oval bowl, a rim, a
    seat with its opening under a raised lid, and a cistern with a lid and a
    lever on the wall behind."""
    x, z = o["at"]
    k = o.get("scale", 1.0)
    glaze, wood = use(o.get("material", "porcelain")), use(o.get("seat", "wood"))
    metal, dark = use(o.get("metal", "steel")), use(o.get("water", "soot"))
    # u runs out of the wall behind into the room, 0 at the bowl's middle.
    frame = Frame((x, z, x, z), {"north": "south", "south": "north", "west": "east", "east": "west"}[o.get("back", "north")])

    def oval(length, width, y, back=0.0, n=28):
        """A bowl's plan: round in front, squarer behind."""
        pts = []
        for i in range(n):
            t = math.tau * i / n
            c, s = math.cos(t), math.sin(t)
            u = length * c if c > 0 else length * 0.82 * math.copysign(abs(c) ** 0.75, c)
            pts.append(frame.at((u + back) * k, y, width * math.copysign(abs(s) ** 0.9, s) * k))
        return pts
    rim = floor - 520 * k
    body = [(215, 150, 0, -40), (215, 150, -26, -40), (178, 118, -60, -44), (160, 104, -150, -46), (190, 122, -230, -30),
            (262, 176, -330, -10), (308, 212, -430, 0), (320, 222, -490, 0), (320, 222, -512, 0), (310, 212, -520, 0)]
    _loft(mesh, [oval(a, b, floor + y * k, c) for a, b, y, c in body], glaze, cap_first=True)
    inner = [(310, 212, -520), (252, 158, -520), (244, 150, -490), (205, 122, -400), (120, 78, -330)]
    _loft(mesh, [oval(a, b, floor + y * k) for a, b, y in inner[:2]], glaze)
    _loft(mesh, [oval(a, b, floor + y * k) for a, b, y in inner[1:]], glaze, inward=True)
    pool = oval(190, 114, floor - 385 * k)
    centre = frame.at(0, floor - 385 * k, 0)
    for i in range(len(pool)):
        _facing_quad(mesh, [centre, pool[i], pool[(i + 1) % len(pool)]], dark, (0, -1, 0))
    # Seat: a flat ring with rounded edges on small buffers.
    y0, y1 = rim - 12 * k, rim - 44 * k
    outer = [oval(316, 218, y0), oval(326, 228, y0 - 10 * k), oval(322, 224, y1 + 6 * k), oval(308, 210, y1)]
    _loft(mesh, outer, wood)
    _loft(mesh, [oval(308, 210, y1), oval(236, 142, y1)], wood)
    _loft(mesh, [oval(236, 142, y1), oval(230, 136, y0)], wood, inward=True)
    _loft(mesh, [oval(230, 136, y0), oval(316, 218, y0)], wood)
    # The lid stands open against the cistern.
    hinge = -285 * k
    lid = [(w * 215 * k, v * 560 * k) for w, v in
           [(-0.78, 0.0), (0.78, 0.0), (0.97, 0.22), (1.0, 0.5), (0.9, 0.76), (0.62, 0.93), (0.25, 1.0),
            (-0.25, 1.0), (-0.62, 0.93), (-0.9, 0.76), (-1.0, 0.5), (-0.97, 0.22)]]
    tilt = math.radians(8)
    up = np.array(frame.eu) * -math.sin(tilt) + np.array((0.0, -math.cos(tilt), 0.0))
    front, rear = [], []
    out = np.cross(up, frame.ew)
    out = out if out @ frame.eu > 0 else -out
    for w, v in lid:
        p = np.array(frame.at(hinge, y1, w)) + up * v
        front.append(tuple(p + out * 13 * k))
        rear.append(tuple(p - out * 13 * k))
    middle = tuple(np.mean(np.array(front + rear), axis=0))
    mesh.poly_away(front, wood, middle)
    mesh.poly_away(rear, wood, middle)
    for i in range(len(front)):
        j = (i + 1) % len(front)
        mesh.poly_away([front[i], front[j], rear[j], rear[i]], wood, middle)
    # Cistern, its lid, the lever and the shelf that joins it to the bowl.
    b0, b1 = -560 * k, -385 * k
    _frame_box(mesh, frame, b0, -215 * k, rim + 6 * k, rim + 95 * k, -150 * k, 150 * k, 20 * k, glaze)
    _frame_box(mesh, frame, b0, b1, floor - 1080 * k, rim + 8 * k, -275 * k, 275 * k, 34 * k, glaze)
    _frame_box(mesh, frame, b0 - 12 * k, b1 + 14 * k, floor - 1122 * k, floor - 1078 * k, -292 * k, 292 * k, 13 * k, glaze)
    a = frame.at(b1, floor - 1000 * k, 180 * k)
    b = frame.at(b1 + 34 * k, floor - 1000 * k, 180 * k)
    mesh.tube(a, b, 22 * k, metal, segments=12)
    mesh.tube(b, frame.at(b1 + 40 * k, floor - 985 * k, 70 * k), 10 * k, metal, segments=8)


def basin(mesh, o, floor, use, line, out, along_x):
    """A wall basin: a rounded bowl hollowed out of a slab with a backsplash,
    two taps and a spout, on a pedestal. `mirror` hangs a framed glass over it."""
    at, k, top = o["at"], o.get("scale", 1.0), o.get("top", floor - 900)
    glaze, metal = use(o.get("material", "porcelain")), use("steel")

    def P(d, y, a):
        """`d` out of the wall, `a` along it."""
        return (at + a, y, line + out * d) if along_x else (line + out * d, y, at + a)

    def ring(d0, d1, half, r, y, n=5):
        """A rectangle against the wall with round corners in front."""
        pts = [P(d0, y, -half), P(d0, y, half)]
        for i in range(n + 1):
            t = math.pi / 2 * i / n
            pts.append(P(d1 - r + r * math.sin(t), y, half - r + r * math.cos(t)))
        for i in range(n + 1):
            t = math.pi / 2 * i / n
            pts.append(P(d1 - r + r * math.cos(t), y, -half + r - r * math.sin(t)))
        return pts

    def box(d0, d1, y0, y1, a0, a1, bevel, material):
        p, q = np.array(P(d0, y0, a0)), np.array(P(d1, y1, a1))
        crisp_box(mesh, np.minimum(p, q), np.maximum(p, q), bevel, material)
    h, d = 430 * k, 560 * k
    shell = [(d * 0.62, h * 0.50, 90, 250), (d * 0.86, h * 0.84, 120, 150), (d * 0.97, h * 0.97, 130, 60),
             (d, h, 135, 26), (d, h, 135, 10), (d - 8 * k, h - 8 * k, 130, 0)]
    _loft(mesh, [ring(0, a, b, r * k, top + y * k) for a, b, r, y in shell], glaze, cap_first=True)
    lip, back = top, 130 * k
    _loft(mesh, [ring(0, d - 8 * k, h - 8 * k, 130 * k, lip), ring(back, d - 58 * k, h - 62 * k, 95 * k, lip)], glaze)
    bowl = [(back, d - 58 * k, h - 62 * k, 95, 0), (back + 8 * k, d - 72 * k, h - 78 * k, 95, 24),
            (back + 40 * k, d - 105 * k, h - 120 * k, 90, 120), (back + 110 * k, d - 175 * k, h - 230 * k, 60, 165)]
    _loft(mesh, [ring(a, b, c, r * k, top + y * k) for a, b, c, r, y in bowl], glaze, cap_last=True, inward=True)
    box(0, 34 * k, top - 130 * k, top + 6 * k, -h, h, 10 * k, glaze)
    # Pedestal: a waisted foot under the bowl.
    foot = [(1.0, floor), (1.0, floor - 40), (0.78, floor - 90), (0.66, (floor + top) / 2), (0.86, top + 250 * k), (1.1, top + 130 * k)]
    column = []
    for s, y in foot:
        column.append([P(d * 0.40 + 120 * k * s * math.cos(t), y, 135 * k * s * math.sin(t))
                       for t in (math.tau * i / 20 for i in range(20))])
    _loft(mesh, column, glaze, cap_first=True)
    # Two taps and the spout between them.
    for a in (-170 * k, 170 * k):
        mesh.tube(P(75 * k, top, a), P(75 * k, top - 62 * k, a), 17 * k, metal, segments=10)
        mesh.tube(P(75 * k, top - 68 * k, a - 36 * k), P(75 * k, top - 68 * k, a + 36 * k), 11 * k, metal, segments=8)
        mesh.tube(P(39 * k, top - 68 * k, a), P(111 * k, top - 68 * k, a), 11 * k, metal, segments=8)
    spout = [P(70 * k, top, 0), P(70 * k, top - 90 * k, 0), P(95 * k, top - 122 * k, 0), P(150 * k, top - 128 * k, 0),
             P(195 * k, top - 108 * k, 0), P(205 * k, top - 78 * k, 0)]
    for a, b in zip(spout, spout[1:]):
        mesh.tube(a, b, 16 * k, metal, segments=10)
    if o.get("mirror"):
        glass, wood = use("mirror"), use(o.get("mirror_frame", "wood"))
        m0, m1, a = top - 1450, top - 520, h - 70 * k
        box(0, 22, m0 + 40, m1 - 40, -a + 40, a - 40, 2, glass)
        for y0, y1 in ((m0, m0 + 46), (m1 - 46, m1)):
            box(0, 40, y0, y1, -a, a, 9, wood)
        for a0, a1 in ((-a, -a + 46), (a - 46, a)):
            box(0, 40, m0 + 46, m1 - 46, a0, a1, 9, wood)


# Spines: (share of the shelf's height, share of a book's usual width).
_SPINES = ((0.86, 1.0), (0.78, 0.7), (0.90, 1.2), (0.82, 0.8), (0.72, 1.1), (0.88, 0.75), (0.80, 1.3), (0.92, 0.9), (0.76, 0.85))


def bookshelf(mesh, o, floor, use):
    """Open shelves: a case with a cornice and a plinth, boards across it and
    books of uneven height standing in it, some leaning into a gap. `front`
    may name both long sides; `books` is the material of the spines."""
    x0, z0, x1, z1 = o["box"]
    fronts = o.get("front", "south")
    fronts = [fronts] if isinstance(fronts, str) else list(fronts)
    top, bottom = o.get("top", floor - 2400), o.get("bottom", floor)
    wood, books = use(o.get("material", "wood")), use(o.get("books", "books"))
    frame = Frame((x0, z0, x1, z1), fronts[0])
    D, W = frame.length, frame.width
    both = len(fronts) > 1
    side, tall = 45.0, bottom - top
    plinth = min(110.0, tall * 0.05)
    _frame_box(mesh, frame, -6, D + 18, top, top + 60, -18, W + 18, 12, wood)
    for w0, w1 in ((0, side), (W - side, W)):
        _frame_box(mesh, frame, 0, D, top + 60, bottom, w0, w1, 6, wood)
    _frame_box(mesh, frame, 14, D - 14, bottom - plinth, bottom, side, W - side, 6, wood)
    if both:
        frame.box(mesh, D / 2 - 12, D / 2 + 12, top + 60, bottom - plinth, side, W - side, wood)
    else:
        frame.box(mesh, 1, 20, top + 50, bottom - plinth + 8, side - 8, W - side + 8, wood)
    bays = max(1, round((W - 2 * side) / 1300))
    n = max(2, round((tall - plinth - 60) / 520))
    pitch = (tall - plinth - 60) / n
    width = (W - 2 * side) / bays
    depths = [(D / 2 + 12, D - 16), (16, D / 2 - 12)] if both else [(20, D - 16)]
    for b in range(1, bays):
        w = side + b * width
        _frame_box(mesh, frame, 8, D - 6, top + 60, bottom - plinth, w - 18, w + 18, 5, wood)
    for i in range(1, n):
        y = top + 60 + i * pitch
        _frame_box(mesh, frame, 8, D - 8, y - 15, y + 15, side, W - side, 5, wood)
    seed = int(abs(x0) * 7 + abs(z0) * 13)
    for face, (d0, d1) in enumerate(depths):
        reach = min(260.0, (d1 - d0) * 0.8)
        # Spines stand a little back from the shelf's edge, on the side they face.
        near = d1 - 28 if face == 0 else d0 + 28
        for i in range(n):
            base = top + 60 + (i + 1) * pitch - (15 if i < n - 1 else 0)
            clear = pitch - 30
            for b in range(bays):
                w = side + b * width + (24 if b else 6)
                end = side + (b + 1) * width - (24 if b < bays - 1 else 6)
                step = (seed + i * 5 + b * 3 + face * 11) % 9
                gap = w + (end - w) * (0.62 + 0.04 * (step % 7))
                while w < end - 30:
                    share, fat = _SPINES[step % 9]
                    step += 1
                    thick = min(46.0 * fat, end - w)
                    if gap < w < gap + 150:                  # a gap no book fills
                        w += 150
                        continue
                    back = 14.0 * ((step * 5) % 4)
                    u1 = near - back if face == 0 else near + back
                    u0 = u1 - reach if face == 0 else u1 + reach
                    p, q = sorted((u0, u1))
                    frame.box(mesh, p, q, base - clear * share, base, w, w + thick - 3, books, omit=("bottom",))
                    w += thick


def crate(mesh, o, floor, use):
    """A planked shipping crate: boards with open joints over a dark inside,
    held by battens round every side, a lid that overhangs them; unless
    `brace` is false, a diagonal on each side long enough for one."""
    x0, z0, x1, z1 = o["box"]
    top, bottom = o["top"], o.get("bottom", floor)
    wood, dark = use(o.get("material", "crate")), use(o.get("gap_material", "soot"))
    batten = use(o.get("batten", o.get("material", "crate")))
    small = min(x1 - x0, z1 - z0, bottom - top)
    t = max(10.0, min(26.0, small * 0.035))                  # batten thickness
    b = max(8.0, min(20.0, small * 0.028))                   # board thickness
    bw = max(38.0, min(120.0, small * 0.13))                 # batten width
    rng = np.random.default_rng(int(abs(x0) * 31 + abs(z0) * 17 + abs(top)) & 0xFFFFFFFF)
    lid = top + t + b
    s0, s1 = np.array((x0 + t, z0 + t)), np.array((x1 - t, z1 - t))
    # What shows through the joints.
    mesh.box((s0[0] + b, lid, s0[1] + b), (s1[0] - b, bottom - 4, s1[1] - b), dark, omit=("bottom",))

    def boards(lo, hi):
        """Board edges from `lo` to `hi`, a little uneven, with open joints."""
        n = max(3, int(round((hi - lo) / max(95.0, min(190.0, small * 0.21)))))
        cuts = np.linspace(lo, hi, n + 1)
        cuts[1:-1] += rng.uniform(-0.09, 0.09, n - 1) * (hi - lo) / n
        return [(float(p) + (3 if i else 0), float(q) - (3 if i < n - 1 else 0)) for i, (p, q) in enumerate(zip(cuts, cuts[1:]))]
    c = b * 0.28
    for side in range(4):                                    # south, north, west, east
        for y0, y1 in boards(lid, bottom):
            proud = float(rng.uniform(0, b * 0.3))           # boards never sit quite level
            if side < 2:
                za, zb = (s0[1] + proud, s0[1] + b) if side == 0 else (s1[1] - b, s1[1] - proud)
                crisp_box(mesh, (s0[0], y0, za), (s1[0], y1, zb), c, wood)
            else:
                xa, xb = (s0[0] + proud, s0[0] + b) if side == 2 else (s1[0] - b, s1[0] - proud)
                crisp_box(mesh, (xa, y0, s0[1] + b), (xb, y1, s1[1] - b), c, wood)
    long_x = (x1 - x0) >= (z1 - z0)
    for a, d in (boards(z0, z1) if long_x else boards(x0, x1)):   # the lid's boards run the long way
        y = top + t + float(rng.uniform(0, b * 0.25))
        box = ((x0, y, a), (x1, lid, d)) if long_x else ((a, y, z0), (d, lid, z1))
        crisp_box(mesh, *box, c, wood)
    m = t * 0.22
    for f in (0.12, 0.88):                                   # two battens across the lid
        if long_x:
            p = x0 + (x1 - x0) * f
            crisp_box(mesh, (p - bw / 2, top, z0 + 14), (p + bw / 2, top + t, z1 - 14), m, batten)
        else:
            p = z0 + (z1 - z0) * f
            crisp_box(mesh, (x0 + 14, top, p - bw / 2), (x1 - 14, top + t, p + bw / 2), m, batten)
    # Battens: uprights at the corners, rails between them, on all four sides.
    for za, zb, sign in ((z0, z0 + t, -1), (z1 - t, z1, 1)):
        for xa, xb in ((x0, x0 + bw), (x1 - bw, x1)):
            crisp_box(mesh, (xa, lid, za), (xb, bottom, zb), m, batten)
        for ya, yb in ((lid, lid + bw), (bottom - bw, bottom)):
            crisp_box(mesh, (x0 + bw, ya, za + (0 if sign > 0 else 2)), (x1 - bw, yb, zb - (2 if sign > 0 else 0)), m, batten)
        if o.get("brace", True) and x1 - x0 > 4 * bw and bottom - lid > 4 * bw:
            _brace(mesh, (x0 + bw, bottom - bw), (x1 - bw, lid + bw), bw, za, zb, True, batten)
    for xa, xb, sign in ((x0, x0 + t, -1), (x1 - t, x1, 1)):
        for za, zb in ((z0 + t, z0 + t + bw), (z1 - t - bw, z1 - t)):
            crisp_box(mesh, (xa, lid, za), (xb, bottom, zb), m, batten)
        for ya, yb in ((lid, lid + bw), (bottom - bw, bottom)):
            crisp_box(mesh, (xa + (0 if sign > 0 else 2), ya, z0 + t + bw), (xb - (2 if sign > 0 else 0), yb, z1 - t - bw), m, batten)
        if o.get("brace", True) and z1 - z0 > 4 * bw and bottom - lid > 4 * bw:
            _brace(mesh, (z0 + t + bw, bottom - bw), (z1 - t - bw, lid + bw), bw, xa, xb, False, batten)


def crate_label(o, floor):
    """Where the paper of a crate's `label` side lies: over the boards, up
    and to one side of the diagonal."""
    x0, z0, x1, z1 = o["box"]
    top, bottom = o["top"], o.get("bottom", floor)
    side = o["label"]
    along_x = side in ("north", "south")
    a0, a1 = (x0, x1) if along_x else (z0, z1)
    small = min(x1 - x0, z1 - z0, bottom - top)
    w = min((a1 - a0) * 0.36, (bottom - top) * 0.62)
    h, t = w * 0.75, max(10.0, min(26.0, small * 0.035))
    a = a0 + (a1 - a0) * (0.24 if side in ("south", "east") else 0.40)
    y = top + (bottom - top) * 0.24
    face = {"south": z0, "north": z1, "west": x0, "east": x1}[side]
    d0, d1 = sorted((face, face + (t if side in ("south", "west") else -t)))
    return ((a, y, d0 + 1), (a + w, y + h, d1 - 1)) if along_x else ((d0 + 1, y, a), (d1 - 1, y + h, a + w))


def _brace(mesh, p, q, wide, d0, d1, along_x, material):
    """The diagonal board of a crate's side, from corner to corner of the
    opening between the battens, its ends cut to meet them."""
    (a0, y0), (a1, y1) = p, q
    run, rise = a1 - a0, y0 - y1
    slope = math.hypot(run, rise)
    da, dy = wide * 0.62 * slope / rise, wide * 0.62 * slope / run
    da, dy = min(da, run * 0.45), min(dy, rise * 0.45)
    outline = [(a0, y0), (a0 + da, y0), (a1, y1 + dy), (a1, y1), (a1 - da, y1), (a0, y0 - dy)]
    d0, d1 = d0 + 3, d1 - 3
    rows = [[(a, y, d) if along_x else (d, y, a) for a, y in outline] for d in (d0, d1)]
    inside = tuple(np.mean(np.array(rows[0] + rows[1]), axis=0))
    for r in rows:
        mesh.poly_away(r, material, inside)
    for i in range(6):
        j = (i + 1) % 6
        mesh.poly_away([rows[0][i], rows[0][j], rows[1][j], rows[1][i]], material, inside)


def carton(mesh, o, floor, use):
    """A closed cardboard box: four lid flaps meeting on a taped seam, the
    tape running down both ends, its edges a little crushed."""
    x0, z0, x1, z1 = o["box"]
    top, bottom = o["top"], o.get("bottom", floor)
    card, tape = use(o.get("material", "crate")), use(o.get("tape", "paper"))
    lift = 9.0
    crisp_box(mesh, (x0, top + lift, z0), (x1, bottom, z1), 13, card)
    long_x = (x1 - x0) >= (z1 - z0)
    mid = (z0 + z1) / 2 if long_x else (x0 + x1) / 2
    for lo, hi in (((z0 if long_x else x0) + 7, mid - 4), (mid + 4, (z1 if long_x else x1) - 7)):
        box = ((x0 + 7, top, lo), (x1 - 7, top + lift, hi)) if long_x else ((lo, top, z0 + 7), (hi, top + lift, z1 - 7))
        crisp_box(mesh, *box, 3, card)
    h, drop = 34.0, min(170.0, (bottom - top) * 0.25)
    if long_x:
        crisp_box(mesh, (x0 - 3, top - 3, mid - h), (x1 + 3, top + 1, mid + h), 1, tape)
        for x, s in ((x0, -1), (x1, 1)):
            crisp_box(mesh, (min(x, x + 3 * s), top + 1, mid - h), (max(x, x + 3 * s), top + drop, mid + h), 1, tape)
    else:
        crisp_box(mesh, (mid - h, top - 3, z0 - 3), (mid + h, top + 1, z1 + 3), 1, tape)
        for z, s in ((z0, -1), (z1, 1)):
            crisp_box(mesh, (mid - h, top + 1, min(z, z + 3 * s)), (mid + h, top + drop, max(z, z + 3 * s)), 1, tape)
