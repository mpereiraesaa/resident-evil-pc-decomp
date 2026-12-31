"""Furniture with real silhouettes for room readings (`style` variants of the
reading's object kinds, and small things such as bottles).

Every builder takes the reading's Mesh, the object's table `o`, the floor
height and `use(material) -> name` (the builder's palette hook). Room y runs
down: tops are more negative than bottoms.
"""
import math

import numpy as np

from room3d_pipe import emit_swept_pipe

# Unit vectors along a bed's length (foot to head) for each `head` side.
_ALONG = {"north": (0, 0, 1), "south": (0, 0, -1), "east": (1, 0, 0), "west": (-1, 0, 0)}


class Frame:
    """Local frame of a rectangular footprint: u runs foot to head (or
    back to front), w across, both in room units from the footprint's
    corner; `at(u, y, w)` gives the room point."""

    def __init__(self, box, toward):
        x0, z0, x1, z1 = box
        self.eu = np.array(_ALONG[toward], float)
        self.ew = np.array((abs(self.eu[2]), 0, abs(self.eu[0])), float)
        if toward in ("north", "south"):
            self.length, self.width = z1 - z0, x1 - x0
        else:
            self.length, self.width = x1 - x0, z1 - z0
        u0 = {"north": z0, "south": z1, "east": x0, "west": x1}[toward]
        self.origin = np.array((x0, 0.0, z0), float)
        if toward in ("north", "south"):
            self.origin[2] = u0
        else:
            self.origin[0] = u0

    def at(self, u, y, w):
        p = self.origin + self.eu * u + self.ew * w
        p[1] = y
        return tuple(float(c) for c in p)

    def side(self, local):
        """World face name ("north", ...) of a local side: "front" (+u),
        "back", "plus_w" or "minus_w"."""
        v = {"front": self.eu, "back": -self.eu, "plus_w": self.ew, "minus_w": -self.ew}[local]
        return {(0, 0, 1): "north", (0, 0, -1): "south", (1, 0, 0): "east", (-1, 0, 0): "west"}[
            tuple(int(round(c)) for c in v)]

    def box(self, mesh, u0, u1, y0, y1, w0, w1, material, omit=()):
        """An axis-aligned box given in local coordinates."""
        p, q = np.array(self.at(u0, y0, w0)), np.array(self.at(u1, y1, w1))
        mesh.box(tuple(np.minimum(p, q)), tuple(np.maximum(p, q)), material, omit=omit)


def polyline_tube(mesh, points, radius, material, segments=8):
    """A bent tube through `points` (a bed's rail): closed segments, a
    sphere at each bend so the joints read round."""
    for a, b in zip(points, points[1:]):
        mesh.tube(a, b, radius, material, segments=segments)
    for p in points[1:-1]:
        mesh.sphere(p, radius, material, rings=4, segments=segments)


def rounded_corner(start, corner, end, radius, steps=4):
    """Points of a polyline from `start` through a corner rounded with
    `radius` to `end` (a bent tube's elbow), in 3D."""
    s, c, e = (np.array(p, float) for p in (start, corner, end))
    a = (s - c) / max(np.linalg.norm(s - c), 1e-9)
    b = (e - c) / max(np.linalg.norm(e - c), 1e-9)
    p0, p1 = c + a * radius, c + b * radius
    pts = [tuple(s)]
    for k in range(steps + 1):
        t = k / steps
        # Quadratic Bezier through the corner: close to a circular arc for a right angle.
        q = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * c + t ** 2 * p1
        pts.append(tuple(q))
    pts.append(tuple(e))
    return pts


def bentwood_chair(mesh, o, floor, use):
    """Light round-seat terrace chair with three nested curved back canes.

    ROOM2120 camera 0 shows a narrow pale loop back around a dark circular
    seat and slim splayed legs, unlike the square-board generic chair.
    """
    x, z = o["at"]
    seat_y = o.get("seat_y", -700)
    back_top = o.get("back", -1500)
    facing = o.get("facing", "south")
    back = {"north": (0, -1), "south": (0, 1),
            "east": (-1, 0), "west": (1, 0)}[facing]
    across = (back[1], -back[0])
    frame = use(o.get("material", "wood"))
    back_frame = use(o.get("back_material", o.get("material", "wood")))
    seat = use(o.get("seat", "wood"))

    def p(w, y, d):
        return (x + across[0] * w + back[0] * d, y,
                z + across[1] * w + back[1] * d)

    mesh.cylinder(x, z, 260, seat_y - 35, seat_y + 35, seat, segments=18)
    # Thin rear legs continue the outer cane; front legs splay toward the
    # table. A low circular brace is visible through the open back.
    for w in (-190, 190):
        for d in (-170, 170):
            mesh.tube(p(w, seat_y + 20, d), p(w * 1.24, floor, d * 1.30),
                      22, frame, segments=8)
    brace = [p(245 * math.cos(i * math.tau / 16), floor - 210,
               210 * math.sin(i * math.tau / 16)) for i in range(17)]
    polyline_tube(mesh, brace, 12, frame, segments=6)

    # Each back cane rises from the seat's rear and curls across its crown.
    # The nested arches keep the open silhouette seen in the source art.
    for width, peak, radius in ((215, back_top, 19),
                                (125, back_top + 25, 13),
                                (48, back_top + 65, 10)):
        arch = [p(width * math.cos(math.pi * i / 16),
                  seat_y - 40 + (peak - seat_y + 40) * math.sin(math.pi * i / 16),
                  175 + 75 * math.sin(math.pi * i / 16)) for i in range(17)]
        polyline_tube(mesh, arch, radius, back_frame, segments=8)
    mesh.tube(p(-205, seat_y - 360, 205), p(205, seat_y - 360, 205),
              12, back_frame, segments=6)


def fallen_bentwood_chair(mesh, o, floor, use):
    """The light cane chair lying on its side by ROOM2120's east wall.

    Build it in its upright frame, then turn that frame onto the floor. The
    seat, legs and back all keep their original joints after the rotation.
    """
    x, z = o["at"]
    seat_y = o.get("seat_y", -700)
    back_top = o.get("back", -1500)
    # The old upright chair's up axis points toward the potted tree after it
    # falls. Its near cane rests on the planks; the far cane stays visible.
    along = (0, -1)
    depth = (1, 0)
    lean = math.radians(85)
    scale = 1.5
    frame = use(o.get("material", "wood"))
    cane = use(o.get("back_material", o.get("material", "wood")))
    seat = use(o.get("seat", "wood"))

    def p(w, y, d):
        length = scale * (w * math.cos(lean) + y * math.sin(lean))
        height = scale * (-w * math.sin(lean) + y * math.cos(lean))
        return (x + along[0] * length + depth[0] * scale * d,
                floor - 400 + height,
                z + along[1] * length + depth[1] * scale * d)

    # The toppled chair shows an open cane seat in camera 1. A solid cylinder
    # read as a dark wooden wheel from its side; the closed tubes keep the
    # wicker visible from either side and leave the spaces genuinely open.
    rim = [p(260 * math.cos(i * math.tau / 32), seat_y,
             260 * math.sin(i * math.tau / 32)) for i in range(33)]
    polyline_tube(mesh, rim, 20, frame, segments=8)
    for offset in range(-210, 211, 60):
        reach = math.sqrt(260 * 260 - offset * offset)
        mesh.tube(p(offset, seat_y - 10, -reach),
                  p(offset, seat_y - 10, reach), 5, seat, segments=6)
        mesh.tube(p(-reach, seat_y + 10, offset),
                  p(reach, seat_y + 10, offset), 5, seat, segments=6)
    for w in (-190, 190):
        for d in (-170, 170):
            mesh.tube(p(w, seat_y + 20, d),
                      p(w * 1.24, 0, d * 1.30), 22, frame, segments=8)
    brace = [p(245 * math.cos(i * math.tau / 16), -210,
               210 * math.sin(i * math.tau / 16)) for i in range(17)]
    polyline_tube(mesh, brace, 12, frame, segments=6)
    for width, peak, radius in ((215, back_top, 19),
                                (125, back_top + 25, 13),
                                (48, back_top + 65, 10)):
        arch = [p(width * math.cos(math.pi * i / 16),
                  seat_y - 40 + (peak - seat_y + 40) * math.sin(math.pi * i / 16),
                  175 + 75 * math.sin(math.pi * i / 16)) for i in range(17)]
        polyline_tube(mesh, arch, radius, cane, segments=8)
    mesh.tube(p(-205, seat_y - 360, 205), p(205, seat_y - 360, 205),
              12, cane, segments=6)


def soft_box(mesh, frame, u0, u1, y_top, y_bottom, w0, w1, bevel, material):
    """A cushion or mattress: a closed box whose top edges are chamfered
    by `bevel`."""
    def P(u, y, w):
        return frame.at(u, y, w)
    t = y_top
    b = bevel
    inside = P((u0 + u1) / 2, (y_top + y_bottom) / 2, (w0 + w1) / 2)
    top = [P(u0 + b, t, w0 + b), P(u1 - b, t, w0 + b), P(u1 - b, t, w1 - b), P(u0 + b, t, w1 - b)]
    mesh.poly_away(top, material, inside)
    rim = [P(u0, t + b, w0), P(u1, t + b, w0), P(u1, t + b, w1), P(u0, t + b, w1)]
    foot = [P(u0, y_bottom, w0), P(u1, y_bottom, w0), P(u1, y_bottom, w1), P(u0, y_bottom, w1)]
    for i in range(4):
        j = (i + 1) % 4
        mesh.poly_away([top[i], top[j], rim[j], rim[i]], material, inside)     # chamfer
        mesh.poly_away([rim[i], rim[j], foot[j], foot[i]], material, inside)   # side
    mesh.poly_away(foot, material, inside)


def cushion(mesh, frame, u0, u1, w0, w1, bottom, height, material, n=8, puff=0.35, edge=0):
    """A pillow: a flat underside and a top that swells from its seams
    (height `edge` all round, 0 by default) to `height` in the middle. With
    an `edge`, sides `edge` high stand round the underside, so the top never
    comes within a few units of it (they depth-fought at a seat's corners)."""
    def top(i, j):
        s, t = i / n, j / n
        f = (math.sin(math.pi * s) * math.sin(math.pi * t)) ** puff
        return frame.at(u0 + s * (u1 - u0), bottom - edge - (height - edge) * f, w0 + t * (w1 - w0))
    inside = frame.at((u0 + u1) / 2, bottom + 1, (w0 + w1) / 2)
    for i in range(n):
        for j in range(n):
            mesh.poly_away([top(i, j), top(i + 1, j), top(i + 1, j + 1), top(i, j + 1)], material, inside)
    ring = [(i, 0) for i in range(n)] + [(n, j) for j in range(n)] + \
           [(i, n) for i in range(n, 0, -1)] + [(0, j) for j in range(n, 0, -1)]
    middle = frame.at((u0 + u1) / 2, bottom - height / 2, (w0 + w1) / 2)
    if edge:
        def foot(i, j):
            return frame.at(u0 + i / n * (u1 - u0), bottom, w0 + j / n * (w1 - w0))
        for a, b in zip(ring, ring[1:] + ring[:1]):
            mesh.poly_away([top(*a), top(*b), foot(*b), foot(*a)], material, middle)
        mesh.poly_away([foot(*k) for k in ring], material, middle)
        return
    mesh.poly_away([top(*k) for k in ring], material, middle)


def bed_sheet(mesh, frame, u0, u1, w0, w1, top, hang, material, fold=26, thick=8, step=70, foot=70, bend=75.0, pleat=340.0,
              bands=()):
    """A sheet thrown over a mattress (u0-u1 by w0-w1, its top at `top`),
    laid like a tablecloth: every point of a cloth `hang` wider on both
    long sides (`foot` past the foot end, u0, where it tucks inside the
    bedstead's rail) lies on the top in shallow diagonal folds
    or falls over the nearest edge, round the edge's curve and straight
    down, the corners dropping in cones. The hanging part swings out in
    loose pleats that deepen toward the hem. One closed shell. `bands`
    [(u, material), ...] (ascending u) colour the cloth from each u to the
    head: a sheet turned down over a blanket (ROOM40A0)."""
    arc = math.pi / 2 * bend

    def place(u, w, inner):
        cu, cw = min(max(u, u0), u1), min(max(w, w0), w1)
        du, dw = cu - u, w - cw
        dist = math.hypot(du, dw)
        if dist < 1e-6:
            edge = min(u - u0, u1 - u, w - w0, w1 - w)
            ruck = 0.6 * math.sin(2 * math.pi * (u * 0.7 + w) / 900.0) + 0.4 * math.sin(2 * math.pi * (u - 0.4 * w) / 1700.0)
            lift = fold * (0.5 + 0.5 * ruck) * min(1.0, edge / 220.0)
            return np.array(frame.at(u, top - lift + (thick if inner else 0.0), w))
        du, dw = du / dist, dw / dist
        if dist < arc:
            t = dist / bend
            out, y = bend * math.sin(t), top + bend * (1 - math.cos(t))
            nu, ny = math.sin(t), -math.cos(t)
        else:
            depth = (dist - arc) / hang
            swing = (12 + 40 * depth) * depth * (0.5 + 0.5 * math.sin(2 * math.pi * (cu + cw) / pleat))
            out, y = bend + swing, top + bend + dist - arc + 14 * depth * math.sin(2 * math.pi * (cu + cw) / (pleat * 1.7))
            nu, ny = 1.0, 0.0
        if inner:
            out, y = out - nu * thick, y - ny * thick
        p = np.array(frame.at(cu, y, cw))
        return p + (-frame.eu * du + frame.ew * dw) * out

    us = np.linspace(u0 - foot, u1, max(8, int((u1 - u0 + foot) / step)) + 1)
    ws = np.linspace(w0 - hang, w1 + hang, max(6, int((w1 - w0 + 2 * hang) / step)) + 1)
    grid = {(i, j, k): tuple(place(u, w, k == 1)) for i, u in enumerate(us) for j, w in enumerate(ws)
            for k in (0, 1)}
    ni, nj = len(us) - 1, len(ws) - 1

    def row_material(i):
        mid = (us[min(i, ni - 1)] + us[min(i, ni - 1) + 1]) / 2
        return next((m for u, m in reversed(bands) if mid >= u), material)
    for i in range(ni):
        for j in range(nj):
            o = [grid[i, j, 0], grid[i + 1, j, 0], grid[i + 1, j + 1, 0], grid[i, j + 1, 0]]
            n = [grid[i, j, 1], grid[i + 1, j, 1], grid[i + 1, j + 1, 1], grid[i, j + 1, 1]]
            mo, mn = np.mean(np.array(o), axis=0), np.mean(np.array(n), axis=0)
            mesh.poly_away(o, row_material(i), tuple(mn))
            mesh.poly_away(n, row_material(i), tuple(mo))
    rim = [(i, 0) for i in range(ni)] + [(ni, j) for j in range(nj)] + \
        [(i, nj) for i in range(ni, 0, -1)] + [(0, j) for j in range(nj, 0, -1)]
    for a, b in zip(rim, rim[1:] + rim[:1]):     # hems and the head edge close the shell
        q = [grid[a + (0,)], grid[b + (0,)], grid[b + (1,)], grid[a + (1,)]]
        mid = np.mean(np.array(q), axis=0)
        mesh.poly_away(q, row_material(a[0]), tuple(mid + _rim_inside(grid, a, ni, nj)))


def _rim_inside(grid, a, ni, nj):
    """Offset from a rim quad's middle toward the cloth (one cell inward)."""
    i, j = a
    ii, jj = min(max(i, 1), ni - 1), min(max(j, 1), nj - 1)
    return (np.array(grid[(ii, jj, 0)]) - np.array(grid[(i, j, 0)])) * 0.5


def iron_bed(mesh, o, floor, use):
    """A painted iron bedstead: tube posts with bent top rails, vertical
    bars at the head (and `foot_bars` at the foot), side irons and a spring
    base under a thick mattress with chamfered edges and a pillow."""
    frame = Frame(o["box"], o.get("head", "north"))
    L, W = frame.length, frame.width
    linen, iron = use(o.get("material", "linen")), use(o.get("frame", "iron"))
    pillow = use(o.get("pillow", o.get("material", "linen")))
    top = o.get("top", -620)
    thick = o.get("mattress", 230)
    base = top + thick                        # mattress underside, on the spring base
    head_y = o.get("headboard", -1100)
    foot_y = o.get("foot", top - 200)
    r = o.get("tube", 22)
    inset = r + 10
    soft_box(mesh, frame, inset + 20, L - inset - 20, top, base, inset + 10, W - inset - 10, 60, linen)
    if o.get("sheet"):    # a loose sheet over the mattress, hanging `sheet` down the sides and foot
        # `sheet_bands` [[fraction of the length from the foot, material], ...]
        bands = [(inset + 20 + f * (L - 2 * inset - 40), use(m)) for f, m in o.get("sheet_bands", [])]
        bed_sheet(mesh, frame, inset + 20, L - inset - 20, inset + 10, W - inset - 10, top - 4, o["sheet"],
                  use(o.get("sheet_material", o.get("material", "linen"))), fold=o.get("sheet_fold", 26), bands=bands)
    cushion(mesh, frame, L - inset - 580, L - inset - 60, W * 0.18, W * 0.82, top + 5, 190, pillow,
            puff=o.get("pillow_puff", 0.35))
    frame.box(mesh, inset, L - inset, base, base + 40, inset, W - inset, iron, omit=())      # spring base
    corner = o.get("bend", 140)
    for u, y, bars in ((0.0, foot_y, o.get("foot_bars", 0)), (L, head_y, o.get("bars", 11))):
        a, b = frame.at(u, floor, 0), frame.at(u, floor, W)
        ta, tb = frame.at(u, y, 0), frame.at(u, y, W)
        # One bent tube: up one post, across the top with rounded corners, down the other.
        path = rounded_corner(a, ta, frame.at(u, y, W / 2), corner)[:-1] + \
            rounded_corner(frame.at(u, y, W / 2), tb, b, corner)[1:]
        polyline_tube(mesh, path, r, iron)
        low = base + 20
        mesh.tube(frame.at(u, low, 0), frame.at(u, low, W), r * 0.8, iron, segments=8)
        if bars:
            for k in range(1, bars + 1):
                w = W * k / (bars + 1)
                mesh.tube(frame.at(u, low, w), frame.at(u, y + corner * 0.15, w), r * 0.45, iron, segments=6)
    for w in (0.0, W):    # side irons along the length, under the mattress edge
        mesh.tube(frame.at(0, base + 20, w), frame.at(L, base + 20, w), r * 0.8, iron, segments=8)
    if "posts" in o:      # corner posts standing up to `posts` past the rails, a `ring` finial on each (ROOM40A0)
        ring = o.get("ring", 0)
        for u in (0.0, L):
            for w in (0.0, W):
                mesh.tube(frame.at(u, floor, w), frame.at(u, o["posts"], w), r * 1.2, iron, segments=12)
                if ring:      # an upright loop across the bed's end, sitting on the post's top
                    c = o["posts"] - ring
                    loop = [frame.at(u, c + ring * math.cos(t), w + ring * math.sin(t))
                            for t in np.linspace(0, math.tau, 17)]
                    polyline_tube(mesh, loop, r * 0.6, iron)


def prism(mesh, outline, origin, eu, ev, depth, material):
    """Extrude a 2D outline [(u, v), ...] (counter-clockwise, v up) placed
    at `origin` with unit axes eu (u) and ev (v; room up is (0, -1, 0)) by
    `depth` along eu x ev's opposite: a cut-out board (a chair's splat)."""
    o, eu, ev = (np.array(p, float) for p in (origin, eu, ev))
    n = np.cross(eu, ev)
    front = [tuple(o + eu * u + ev * v) for u, v in outline]
    back = [tuple(o + eu * u + ev * v - n * depth) for u, v in outline]
    inside = tuple(np.mean(np.array(front), axis=0) - n * depth / 2)
    mesh.poly_away(front, material, inside)
    mesh.poly_away(back, material, inside)
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        mesh.poly_away([front[i], front[j], back[j], back[i]], material, inside)


def ladder_slat(mesh, origin, ew, up, length, v0, v1, rise, depth, material, segments=8):
    """One arched rail of a ladder-back: from v0 to v1 above `origin`, bowed
    up by `rise` at its middle along `length`, `depth` thick behind the
    plane; built from quads so the bowed outline stays closed and convex
    piece by piece."""
    o, ew, up = (np.array(p, float) for p in (origin, ew, up))
    n = np.cross(ew, up)
    pts = []
    for k in range(segments + 1):
        s_ = k / segments
        lift = rise * math.sin(math.pi * s_)
        pts.append((o + ew * length * s_ + up * (v0 + lift), o + ew * length * s_ + up * (v1 + lift)))
    inside = tuple(o + ew * length / 2 + up * ((v0 + v1) / 2 + rise * 0.8) - n * depth / 2)
    for k in range(segments):
        (b0, t0), (b1, t1) = pts[k], pts[k + 1]
        mid = tuple((b0 + t0 + b1 + t1) / 4 - n * depth / 2)
        for a, b, c, d in ((b0, b1, t1, t0), (b0 - n * depth, b1 - n * depth, t1 - n * depth, t0 - n * depth),
                           (t0, t1, t1 - n * depth, t0 - n * depth), (b0, b1, b1 - n * depth, b0 - n * depth)):
            mesh.poly_away([tuple(a), tuple(b), tuple(c), tuple(d)], material, mid)
    for b, t in (pts[0], pts[-1]):
        mesh.poly_away([tuple(b), tuple(t), tuple(t - n * depth), tuple(b - n * depth)], material, inside)


def splat_chair(mesh, o, floor, use):
    """A plain wooden side chair: square legs, a seat board, back posts
    rising from the back legs and a wide back board with a curved top and
    rounded ears (ROOM1000's desk chair), low side stretchers. `slats` N
    makes it a ladder-back instead: N arched rails between the posts, the
    top one under the posts' tops, and `finials` turns a knob on each back
    post (ROOM20A0's honey desk chair)."""
    x, z = o["at"]
    half = o.get("half", 240)
    facing = o.get("facing", "north")
    wood = use(o.get("material", "wood"))
    seat = use(o.get("seat", o.get("material", "wood")))
    seat_y, back_top = o.get("seat_y", -480), o.get("back", -1050)
    # Local frame: u from the back (0) to the front (2 half), w across.
    frame = Frame((x - half, z - half, x + half, z + half), facing)
    S = 2 * half
    leg = o.get("leg", 50)
    frame.box(mesh, 0, S, seat_y, seat_y + 45, 0, S, seat)
    for u in (10, S - 10 - leg):
        for w in (10, S - 10 - leg):
            top = back_top + 20 if u < S / 2 else seat_y + 45
            frame.box(mesh, u, u + leg, top, floor, w, w + leg, wood, omit=("bottom",))
    for w in (10, S - 10 - leg):      # side stretchers
        frame.box(mesh, 10 + leg, S - 10 - leg, floor - 260, floor - 220, w + 10, w + leg - 10, wood)
    frame.box(mesh, 20, 20 + leg - 20, floor - 260, floor - 220, 10 + leg, S - 10 - leg, wood)
    # Back board: from just above the seat to the top, between the posts' outer faces.
    lo, hi = seat_y - o.get("splat_gap", 180), back_top
    h = lo - hi
    ear = min(80.0, h * 0.25)
    rise = o.get("crest", 50)
    outline = [(0.0, 0.0), (S, 0.0), (S, h - ear)]
    for k in range(1, 5):                            # the right ear, rounded
        t = k / 4 * math.pi / 2
        outline.append((S - ear + ear * math.cos(t), h - ear + ear * math.sin(t)))
    for k in range(1, 8):                            # the crest, arched between the ears
        s = k / 8
        outline.append((S - ear - s * (S - 2 * ear), h + rise * math.sin(math.pi * s)))
    for k in range(0, 4):                            # the left ear
        t = math.pi / 2 + k / 4 * math.pi / 2
        outline.append((ear + ear * math.cos(t), h - ear + ear * math.sin(t)))
    outline.append((0.0, h - ear))
    origin = frame.at(10 + 35, lo, 0)
    if o.get("finials"):
        for w in (10, S - 10 - leg):
            cx, _, cz = frame.at(10 + leg / 2, 0, w + leg / 2)
            t = back_top + 20
            mesh.lathe(cx, cz, [(leg * 0.6, t), (leg * 0.6, t - 12), (leg * 0.3, t - 30), (leg * 0.38, t - 50),
                                (leg * 0.2, t - 70), (0, t - 78)], wood, segments=12)
    if o.get("slats"):
        n = int(o["slats"])
        top = h - 20                                  # the top rail stops just under the posts' tops
        tall = min(150.0, top / (2 * n))
        for i in range(n):
            v1 = top - i * top / n
            ladder_slat(mesh, origin, tuple(frame.ew), (0.0, -1.0, 0.0), S, v1 - tall, v1, rise * 0.6, 30, wood)
        return
    if not o.get("splat_width"):
        prism(mesh, outline, origin, tuple(frame.ew), (0, -1, 0), 30, wood)
        return
    # A crest rail on a narrow central splat, iron scrolls either side
    # (ROOM1020's desk chair).
    crest = o.get("crest_height", 160)
    rail = [(0.0, h - ear - crest), (S, h - ear - crest)] + outline[2:]
    prism(mesh, rail, origin, tuple(frame.ew), (0, -1, 0), 30, wood)
    half_splat = S * o["splat_width"] / 2
    top_v = h - ear - crest
    frame.box(mesh, 15, 45, lo, lo - top_v, S / 2 - half_splat, S / 2 + half_splat, wood)
    iron = use(o.get("scrolls", "iron"))
    ew, up = np.array(frame.ew), np.array((0.0, -1.0, 0.0))
    plane = np.array(frame.at(30, lo, 0))

    def B(w, v):
        return tuple(plane + ew * w + up * v)
    for sgn in (-1, 1):
        c = S / 2 + sgn * (half_splat + (S / 2 - half_splat - leg) / 2)
        r = (S / 2 - half_splat - leg) / 2 - 12
        path = [B(c, 0)]
        for k in range(1, 9):            # an S: a loop bulging out low, in high
            s = k / 8
            path.append(B(c + sgn * r * 0.8 * math.sin(math.tau * s), top_v * s))
        polyline_tube(mesh, path, 12, iron, segments=6)


def desk(mesh, o, floor, use):
    """A writing table: top board with a small overhang, an apron set back
    under it and square legs at the apron's corners."""
    x0, z0, x1, z1 = o["box"]
    top, thick = o["top"], o.get("thickness", 60)
    wood = use(o.get("material", "wood"))
    mesh.box((x0, top, z0), (x1, top + thick, z1), wood)
    over, leg, apron = o.get("overhang", 40), o.get("leg", 70), o.get("apron", 130)
    ax0, az0, ax1, az1 = x0 + over, z0 + over, x1 - over, z1 - over
    for lx, lz in ((ax0, az0), (ax1 - leg, az0), (ax0, az1 - leg), (ax1 - leg, az1 - leg)):
        mesh.box((lx, top + thick, lz), (lx + leg, floor, lz + leg), wood, omit=("bottom", "top"))
    t = 25
    mesh.box((ax0 + leg, top + thick, az0 + 5), (ax1 - leg, top + thick + apron, az0 + 5 + t), wood, omit=("top",))
    mesh.box((ax0 + leg, top + thick, az1 - 5 - t), (ax1 - leg, top + thick + apron, az1 - 5), wood, omit=("top",))
    mesh.box((ax0 + 5, top + thick, az0 + leg), (ax0 + 5 + t, top + thick + apron, az1 - leg), wood, omit=("top",))
    mesh.box((ax1 - 5 - t, top + thick, az0 + leg), (ax1 - 5, top + thick + apron, az1 - leg), wood, omit=("top",))


def typewriter(mesh, x, z, top, use, facing="south", keycap=None):
    """A black office typewriter on a table top at height `top`, keys toward
    `facing`: a sloped key bed with four rows of round keys, the body and
    carriage, the platen with its knobs and a sheet of paper; the keys in
    `keycap` (the art's yellowed ivory) or the paper's material."""
    frame = Frame((x - 300, z - 260, x + 300, z + 260) if facing in ("north", "south")
                  else (x - 260, z - 300, x + 260, z + 300), facing)
    enamel, paper, iron = use("enamel"), use("paper"), use("iron")
    keycap = use(keycap) if keycap else paper
    # u from the back (0) to the front (520), w across (600).
    frame.box(mesh, 30, 500, top - 70, top, 20, 580, enamel)                   # base
    # Key bed: a ramp from the front edge up to the body.
    for k in range(4):
        u = 470 - k * 62
        y = top - 85 - k * 26
        for c in range(10 - (k == 3)):
            w = 90 + c * 46 + (k % 2) * 20
            mesh.cylinder(*_xz(frame.at(u, 0, w)), 17, y - 18, y, keycap, segments=8)
            mesh.cylinder(*_xz(frame.at(u, 0, w)), 6, y, top - 70, iron, segments=4)
    frame.box(mesh, 500, 520, top - 40, top - 10, 120, 480, iron)               # space bar
    hood = [(0, 0), (300, 0), (300, 150), (180, 250), (0, 260)]                 # side profile, back at u 0
    for w0 in (40, 520):
        prism(mesh, [(u, v) for u, v in hood], frame.at(40, top - 70, w0), tuple(frame.eu), (0, -1, 0), 40, enamel)
    frame.box(mesh, 40, 240, top - 330, top - 70, 80, 520, enamel)            # body under the platen
    # Platen (a roller across the machine) and its knobs.
    a, b = frame.at(120, top - 380, -10), frame.at(120, top - 380, 610)
    mesh.tube(a, b, 55, iron, segments=12)
    for w in (-60, 610):
        mesh.tube(frame.at(120, top - 380, w), frame.at(120, top - 380, w + 50), 45, enamel, segments=10)
    # The sheet rising from the platen and leaning back: a thin closed leaf.
    foot, head = np.array(frame.at(150, top - 420, 120)), np.array(frame.at(60, top - 760, 120))
    rise = np.linalg.norm(head - foot)
    prism(mesh, [(0, 0), (360, 0), (360, rise), (0, rise)], tuple(foot), tuple(frame.ew),
          tuple((head - foot) / rise), 6, paper)


def _xz(p):
    return p[0], p[2]


def bottle(mesh, o, floor, use):
    """A glass jar or bottle on a shelf (`bottom` its foot): body, shoulder,
    neck and a lid, round from every side. With `fill` (a fraction of the
    body) and `liquid`, clear glass over a band of coloured liquid: the
    body below the fill line takes the liquid's material."""
    x, z = o["at"]
    bottom = o.get("bottom", floor)
    r = o.get("radius", 100)
    h = bottom - o.get("top", bottom - 3 * r)
    neck = o.get("neck", 0.55)
    glass, lid = use(o.get("material", "glass_dark")), use(o.get("lid", "iron"))
    body = h * 0.72
    profile = [(r * 0.94, bottom), (r, bottom - 12), (r, bottom - body),
               (r * 0.85, bottom - body - h * 0.06), (r * neck, bottom - h * 0.86)]
    if o.get("fill"):
        level = bottom - max(24.0, body * o["fill"])
        mesh.lathe(x, z, profile[:2] + [(r, level)], use(o["liquid"]), segments=20)
        profile = [(r, level)] + profile[2:]
    mesh.lathe(x, z, profile, glass, segments=20)
    mesh.lathe(x, z, [(r * neck * 1.08, bottom - h * 0.86), (r * neck * 1.08, bottom - h)], lid, segments=20)


def item_box(mesh, o, floor, use, omit=()):
    """The item box: a wooden chest whose lid sits `rim` below a raised rim.
    Faces named in `omit` are left for pictures from the art. Returns the
    side its front faces."""
    x0, z0, x1, z1 = o["box"]
    top = o["top"]
    back = o.get("back", "south")
    wood = use(o.get("material", "chest"))
    front = {"south": "north", "north": "south", "east": "west", "west": "east"}[back]
    rim = o.get("rim", 50)
    mesh.box((x0, top + rim, z0), (x1, floor, z1), wood, omit=("bottom",) + tuple(omit))
    for bx0, bz0, bx1, bz1 in ((x0, z0, x1, z0 + 60), (x0, z1 - 60, x1, z1), (x0, z0, x0 + 60, z1), (x1 - 60, z0, x1, z1)):
        mesh.box((bx0, top, bz0), (bx1, top + rim, bz1), wood, omit=("bottom",))
    return front


def front_fittings(mesh, o, floor, use, front):
    """Iron fittings standing off a box's front, traced over its picture:
    `fitting_paths` are polylines and `fitting_plates` rectangles [u, v, w, h],
    in fractions of the front as seen from in front of it (u from its left,
    v from its top), so the relief lies on the painted fittings."""
    x0, z0, x1, z1 = o["box"]
    top = o["top"]
    iron = use(o.get("fittings_material", "iron"))
    origin, eu, out = {"north": ((x1, z1), (-1, 0), (0, 1)), "south": ((x0, z0), (1, 0), (0, -1)),
                       "east": ((x1, z0), (0, 1), (1, 0)), "west": ((x0, z1), (0, -1), (-1, 0))}[front]
    span = abs(x1 - x0) if front in ("north", "south") else abs(z1 - z0)
    h = floor - top
    r = o.get("fitting_radius", 18)

    def P(u, v, d):
        return (origin[0] + eu[0] * u * span + out[0] * d, top + v * h, origin[1] + eu[1] * u * span + out[1] * d)
    for path in o.get("fitting_paths", []):
        polyline_tube(mesh, [P(u, v, r + 6) for u, v in path], r, iron, segments=6)
    for u, v, w, hh in o.get("fitting_plates", []):
        a, b = np.array(P(u, v + hh, 0)), np.array(P(u + w, v, 14))
        mesh.box(tuple(np.minimum(a, b)), tuple(np.maximum(a, b)), iron)


def firebox_fireplace(mesh, o, floor, line, out, use):
    """A box fireplace on a wall with a real firebox (reading `firebox =
    { depth = 380, lining = "soot", grate = "iron" }`): the body is built
    round an opening `opening = [width, height]` centred in its span (two
    jambs and a lintel in front, the full width behind the firebox), lined
    with soot on its back, sides and roof, a hearth slab at its mouth and a
    three-bar grate standing in it. `line` is the wall's plane, `out` +1 or
    -1: the direction into the room along its normal axis."""
    side = o["wall"]
    a, b = o["span"]
    depth, mantel = o.get("depth", 700), o.get("mantel", -1500)
    ow, oh = o.get("opening", (1400, 1100))
    fb = o["firebox"] if isinstance(o["firebox"], dict) else {}
    fd = fb.get("depth", 380)
    if not (0 < fd < depth) or not (0 < ow < b - a) or not (0 < oh < floor - mantel):
        raise ValueError("fireplace firebox needs 0 < depth < body depth and an opening inside the body")
    stone, lining, metal = use(o.get("material", "stone")), use(fb.get("lining", "soot")), use(fb.get("grate", "iron"))
    cu = (a + b) / 2
    u0, u1 = cu - ow / 2, cu + ow / 2

    def box(ua, ub, wa, wb, top, bottom, mat, omit=()):
        # u along the wall, w out from its plane (0 .. depth), y down.
        w0, w1 = sorted((line + out * wa, line + out * wb))
        if side in ("west", "east"):
            mesh.box((w0, top, ua), (w1, bottom, ub), mat, omit=omit)
        else:
            mesh.box((ua, top, w0), (ub, bottom, w1), mat, omit=omit)
    back = depth - fd
    box(a, b, 0, back, mantel, floor, stone, omit=("bottom",))                 # behind the firebox
    box(a, u0, back, depth, mantel, floor, stone, omit=("bottom",))            # jambs
    box(u1, b, back, depth, mantel, floor, stone, omit=("bottom",))
    box(u0, u1, back, depth, mantel, floor - oh, stone)                         # lintel over the mouth
    box(a - 120, b + 120, 0, depth + 60, mantel - 150, mantel, stone)        # mantel shelf
    t = 20                                                                      # soot lining, inside the opening
    box(u0, u1, back, back + t, floor - oh, floor, lining, omit=("bottom",))
    box(u0, u0 + t, back + t, depth, floor - oh, floor, lining, omit=("bottom",))
    box(u1 - t, u1, back + t, depth, floor - oh, floor, lining, omit=("bottom",))
    box(u0 + t, u1 - t, back + t, depth, floor - oh, floor - oh + t, lining)
    box(u0 + t, u1 - t, back + t, depth, floor - 20, floor, lining, omit=("bottom",))   # sooty floor of the box
    box(a - 60, b + 60, depth, depth + 260, floor - 40, floor, stone, omit=("bottom",))  # hearth slab
    gy = floor - 20                                                             # grate: three bars on two legs
    for k in range(3):
        w = back + fd * (0.35 + 0.18 * k)
        box(u0 + 120, u1 - 120, w - 18, w + 18, gy - 260 + 40 * k, gy - 230 + 40 * k, metal)
    for uu in (u0 + 140, u1 - 176):
        box(uu, uu + 36, back + fd * 0.3, back + fd * 0.75, gy - 230, gy, metal, omit=("bottom",))


def bell_lamp(mesh, wall_point, out_dir, use, glass="shade.bell", metal="brass", arm="iron", shape="bell"):
    """A wall lamp of the 2F stairs: a brass octagonal backplate, a black
    iron arm that leaves the plate low, curls out and up into a scroll and
    hangs a flared glass bell from its tip (open side down), all closed.
    `wall_point` is where the glass hangs on the wall's line (its height
    the bell's mouth); `out_dir` the unit (dx, dz) into the room."""
    x, y, z = wall_point
    dx, dz = out_dir
    brass, iron, bell = use(metal), use(arm), use(glass)

    def P(out, up, side=0.0):
        # out: into the room; up: room units above y (y grows down); side: along the wall
        return (x + dx * out - dz * side, y - up, z + dz * out + dx * side)
    # Backplate: a thin octagonal disc standing on the wall, tall oval.
    plate = [P(4, 250 + 150 * math.sin(a), 95 * math.cos(a)) for a in (k * math.tau / 8 + math.pi / 8 for k in range(8))]
    back = [P(-1, 250 + 150 * math.sin(a), 95 * math.cos(a)) for a in (k * math.tau / 8 + math.pi / 8 for k in range(8))]
    inside = P(2, 250)
    mesh.poly_away(plate, brass, inside)
    mesh.poly_away(back, brass, inside)
    for i in range(8):
        j = (i + 1) % 8
        mesh.poly_away([plate[i], plate[j], back[j], back[i]], brass, inside)
    # Arm: out from the plate's foot, curling up and over to the bell's hanger.
    path = [P(10, 170), P(120, 150), P(230, 190), P(310, 290), P(330, 420), P(290, 510), P(220, 520), P(180, 470)]
    polyline_tube(mesh, path, 16, iron, segments=6)
    # Bell: hangs below the scroll's outer reach, mouth down at the wall point's height.
    cx, cz = x + dx * 300, z + dz * 300
    if shape == "globe":
        # A frosted globe (ROOM1050's): a ball hanging from a short collar.
        r = 120
        profile = [(30, y)] + [(max(30.0, r * math.sin(math.pi * k / 10)), y - r * (1 - math.cos(math.pi * k / 10)))
                               for k in range(1, 10)] + [(25, y - 2 * r), (35, y - 2 * r - 30), (25, y - 380)]
    else:
        profile = [(150, y), (140, y - 40), (110, y - 130), (85, y - 220), (60, y - 300), (25, y - 330), (25, y - 380)]
    mesh.lathe(cx, cz, profile, bell, segments=16)   # closed: the mouth is a disc of lit glass
    mesh.tube((cx, y - 380, cz), P(300, 470), 12, iron, segments=6)


def _along_origin(frame):
    """Room coordinate (x for a north/south front, z for east/west) where
    the frame's w is 0: absolute positions along the wall map to w."""
    return frame.origin[0] if frame.ew[0] else frame.origin[2]


def hutch(mesh, o, floor, use):
    """A dresser (ROOM1020's): a cabinet with two sliding doors on a plinth,
    each with a vertical pull at its outer edge, under an open shelved top
    set back on it, with a deep rail under the top board, a back panel,
    `dividers` (absolute positions along the wall) between bays and
    `shelves` (one list of shelf tops per bay)."""
    frame = Frame(o["box"], o.get("front", "south"))
    L, W = frame.length, frame.width
    wood = use(o.get("material", "wood"))
    back = use(o.get("back_material", o.get("material", "wood")))
    brass = use(o.get("handles", "brass"))
    top, cab = o["top"], o["cabinet"]
    t = o.get("board", 45)
    plinth = o.get("plinth", 90)
    U = L - o.get("setback", 100)        # the open top's front
    rail = o.get("top_rail", 250)
    # Cabinet: a plinth set in, the carcass, its top board, two doors on
    # their own tracks (the right one behind the left) with pulls.
    # Faces where two parts meet are left out: the renderers draw both
    # sides, so coincident faces would fight.
    B = frame.side("back")                   # against the wall
    frame.box(mesh, 0, L - 70, floor - plinth, floor, 30, W - 30, wood, omit=("bottom", "top", B))
    frame.box(mesh, 0, L - 50, cab + t, floor - plinth, 0, W, wood, omit=("top", B))
    frame.box(mesh, 0, L + 15, cab, cab + t, 0, W, wood, omit=(B,))
    lo, hi = cab + t + 10, floor - plinth - 10
    for u0, w0, w1, pull in ((L - 25, 15, W / 2 + 10, 15 + 90), (L - 50, W / 2 - 10, W - 15, W - 15 - 90 - 22)):
        frame.box(mesh, u0, u0 + 25, lo, hi, w0, w1, wood)
        y0 = lo + (hi - lo) * 0.3
        frame.box(mesh, u0 + 25, u0 + 47, y0, y0 + 160, pull, pull + 22, brass, omit=(B,))
    # Open top: sides, top board, the rail under it, back, dividers, shelves.
    for w0 in (0, W - t):
        frame.box(mesh, 0, U, top + t, cab, w0, w0 + t, wood, omit=("top", "bottom", B))
    frame.box(mesh, 0, U + 20, top, top + t, 0, W, wood, omit=(B,))
    frame.box(mesh, U - t, U, top + t, top + rail, t, W - t, wood, omit=("top",))
    frame.box(mesh, 0, 20, top + t, cab, t, W - t, back, omit=("top", "bottom", B))
    origin = _along_origin(frame)
    edges = [t]
    for d in o.get("dividers", []):
        w = d - origin
        frame.box(mesh, 20, U, top + rail, cab, w - t / 2, w + t / 2, wood, omit=("bottom",))
        edges += [w - t / 2, w + t / 2]
    edges.append(W - t)
    for (w0, w1), shelves in zip(zip(edges[::2], edges[1::2]), o.get("shelves", [])):
        for y in shelves:
            frame.box(mesh, 20, U - 10, y, y + 35, w0, w1, wood)


def writing_desk(mesh, o, floor, use):
    """A writing desk against a wall (ROOM1020's): a top with a stepped
    edge, a closed `pedestal` end ([from, to] along the wall) with a small
    drawer, a `kneehole` ([from, to]) under a shallow apron, a wide drawer
    over the rest standing on two legs with feet; brass bail handles. The
    front faces `front`."""
    frame = Frame(o["box"], o.get("front", "north"))
    L, W = frame.length, frame.width
    wood, brass = use(o.get("material", "wood")), use(o.get("handles", "brass"))
    top = o["top"]
    under = top + o.get("thickness", 60)
    band = under + o.get("apron", 300)
    origin = _along_origin(frame)
    p0, p1 = sorted(v - origin for v in o["pedestal"])
    k0, k1 = sorted(v - origin for v in o["kneehole"])
    # Top: a board with a lip set in under it (reads as a moulded edge).
    # Faces where two parts meet are left out: the renderers draw both
    # sides, so coincident faces would fight.
    B = frame.side("back")                   # against the wall
    frame.box(mesh, 0, L + 25, top, top + 35, -20, W + 20, wood, omit=(B,))
    frame.box(mesh, 0, L, top + 35, under, 0, W, wood, omit=("top", B))
    # Pedestal: closed to the floor on a plinth, a drawer at the top.
    frame.box(mesh, 20, L - 20, under, floor - 90, p0, p1, wood, omit=("top", "bottom"))
    frame.box(mesh, 10, L - 10, floor - 90, floor, p0 - 10, p1 + 10, wood, omit=("bottom",))
    frame.box(mesh, L - 20, L, under + 15, under + 215, p0 + 25, p1 - 25, wood, omit=(B,))
    frame.box(mesh, L, L + 30, under + 105, under + 125, (p0 + p1) / 2 - 35, (p0 + p1) / 2 + 35, brass, omit=(B,))
    # The drawer side: the carcass band, the drawer front, legs under it.
    d0, d1 = (0, k0) if p0 >= k1 else (k1, W)
    frame.box(mesh, 20, L - 20, under, band, d0, d1, wood, omit=("top",))
    frame.box(mesh, L - 20, L, under + 15, band - 15, d0 + 20, d1 - 20, wood, omit=(B,))
    leg = o.get("leg", 90)
    end = d0 if d0 == 0 else d1 - leg     # the legs stand at the desk's outer end
    for u in (20, L - 20 - leg):
        frame.box(mesh, u, u + leg, band, floor - 80, end, end + leg, wood, omit=("top", "bottom"))
        frame.box(mesh, u - 15, u + leg + 15, floor - 80, floor, max(0, end - 15), min(W, end + leg + 15), wood,
                  omit=("bottom",))
    # Kneehole: a shallow apron under the top and a back panel.
    frame.box(mesh, L - 40, L - 20, under, under + 110, k0, k1, wood, omit=("top",))
    frame.box(mesh, 0, 25, under, band, k0, k1, wood, omit=("top", B))
    # Bail handle on the wide drawer.
    mid_w, mid_y = (d0 + d1) / 2, (under + band) / 2
    path = [frame.at(L + 5, mid_y, mid_w - 130), frame.at(L + 45, mid_y + 25, mid_w - 100),
            frame.at(L + 45, mid_y + 25, mid_w + 100), frame.at(L + 5, mid_y, mid_w + 130)]
    polyline_tube(mesh, path, 11, brass, segments=6)
    for w in (mid_w - 130, mid_w + 130):
        frame.box(mesh, L, L + 10, mid_y - 30, mid_y + 30, w - 25, w + 25, brass, omit=(B,))


def rolltop_tub(mesh, o, floor, use):
    """A free-standing roll-top bath (ROOM4020's, HD cams 0, 1): one closed
    shell of stadium-shaped rings (straight sides, round ends) in plan over
    `box`, its long axis along the box's longer side. The outside (`material`,
    cast iron) flares from a narrow foot up to a rolled rim at `top`; the roll
    and the inside (`inside`, enamel) curve back down to an inner floor; both
    ends capped. Four turned feet (`feet`) carry it. All faces closed.
    `water` is the height of its water, in the material "water"."""
    x0, z0, x1, z1 = o["box"]
    top = o.get("top", -900)
    shell, inside, feet = use(o.get("material", "porcelain")), use(o.get("inside", "porcelain")), use(o.get("feet", "iron"))
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    along_z = (z1 - z0) >= (x1 - x0)
    half_w = ((x1 - x0) if along_z else (z1 - z0)) / 2
    half_l = ((z1 - z0) if along_z else (x1 - x0)) / 2
    n = o.get("segments", 40)
    base = floor - 220                                     # the shell stands on its feet

    def stadium(scale):
        """n points round the outline scaled about the centre, counter-clockwise from above."""
        straight = max(0.0, half_l - half_w)
        perim = 4 * straight + 2 * math.pi * half_w        # two straights (each 2*straight) and two half circles
        pts = []
        for i in range(n):
            t = perim * i / n
            if t < 2 * straight:                            # +w side, along the axis
                a, b = half_w, -straight + t
            elif t < 2 * straight + math.pi * half_w:       # far end
                ang = (t - 2 * straight) / half_w
                a, b = half_w * math.cos(ang), straight + half_w * math.sin(ang)
            elif t < 4 * straight + math.pi * half_w:       # -w side, back
                a, b = -half_w, straight - (t - 2 * straight - math.pi * half_w)
            else:                                           # near end
                ang = (t - 4 * straight - math.pi * half_w) / half_w
                a, b = -half_w * math.cos(ang), -straight - half_w * math.sin(ang)
            a, b = a * scale, b * scale
            pts.append((cx + a, cz + b) if along_z else (cx + b, cz + a))
        return pts

    def ring(scale, y):
        return [(px, y, pz) for px, pz in stadium(scale)]

    def face(pts, material, want):
        """Emit a polygon whose normal points along `want` (a direction)."""
        e1 = [pts[1][k] - pts[0][k] for k in range(3)]
        e2 = [pts[-1][k] - pts[0][k] for k in range(3)]
        nrm = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
        if sum(nrm[k] * want[k] for k in range(3)) < 0:
            pts = list(reversed(pts))
        mesh.poly(pts, material)

    # (scale, y, material of the band above this ring, facing outward?)
    profile = [(0.86, base, shell, True), (0.94, top + 380, shell, True), (0.99, top + 90, inside, True),
               (1.035, top + 35, inside, True), (1.0, top, inside, None), (0.93, top, inside, False),
               (0.91, top + 70, inside, False), (0.85, top + 420, inside, False), (0.76, base - 90, None, False)]
    rings = [ring(sc, y) for sc, y, _, _ in profile]
    for k in range(len(profile) - 1):
        _, y0, material, outward = profile[k]
        _, y1, _, outward1 = profile[k + 1]
        for i in range(n):
            j = (i + 1) % n
            quad = [rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i]]
            mx = sum(q[0] for q in quad) / 4 - cx
            mz = sum(q[2] for q in quad) / 4 - cz
            if outward is None:                             # the rim's flat top
                want = (0, -1, 0)
            else:
                sign = 1 if (outward if outward is not None else outward1) else -1
                want = (sign * mx, 0, sign * mz)
            face(quad, material, want)
    for r, want, material in ((rings[0], (0, 1, 0), shell), (rings[-1], (0, -1, 0), inside)):   # foot and inner floor
        centre = (cx, r[0][1], cz)
        for i in range(n):
            face([centre, r[i], r[(i + 1) % n]], material, want)
    if o.get("water") is not None:
        y = o["water"]
        scale = 0.91 - 0.06 * (y - (top + 70)) / 350            # inside the enamel at that height
        surface, water = ring(scale, y), use("water")
        for i in range(n):
            face([(cx, y, cz), surface[i], surface[(i + 1) % n]], water, (0, -1, 0))
    fx, fz = (half_w * 0.62, half_l - half_w * 0.5)
    for a, b in ((fx, fz), (-fx, fz), (fx, -fz), (-fx, -fz)):
        px, pz = (cx + a, cz + b) if along_z else (cx + b, cz + a)
        mesh.lathe(px, pz, [(55, floor), (70, floor - 40), (40, floor - 120), (60, base + 10), (0, base)], feet,
                   segments=16)


def axis_lathe(mesh, start, axis, profile, material, segments=16):
    """A closed surface of revolution about the line from `start` along
    unit `axis`: `profile` is [(radius, distance), ...]; non-zero first and
    last rings are capped (a tilted lamp shade)."""
    s, w = np.array(start, float), np.array(axis, float)
    w = w / np.linalg.norm(w)
    helper = np.array((0.0, 1.0, 0.0)) if abs(w[1]) < 0.9 else np.array((1.0, 0.0, 0.0))
    u = np.cross(w, helper)
    u /= np.linalg.norm(u)
    v = np.cross(w, u)
    angles = [k * math.tau / segments for k in range(segments)]
    rings = [[tuple(s + w * d + (u * math.cos(a) + v * math.sin(a)) * r) for a in angles] for r, d in profile]
    for (r0, d0), (r1, d1), lower, upper in zip(profile, profile[1:], rings, rings[1:]):
        inside = tuple(s + w * (d0 + d1) / 2)
        for i in range(segments):
            j = (i + 1) % segments
            if r0 <= 0:
                pts = [lower[i], upper[i], upper[j]]
            elif r1 <= 0:
                pts = [lower[i], upper[i], lower[j]]
            else:
                pts = [lower[i], upper[i], upper[j], lower[j]]
            mesh.poly_away(pts, material, inside)
    middle = tuple(s + w * (profile[0][1] + profile[-1][1]) / 2)
    if profile[0][0] > 0:
        mesh.poly_away(rings[0], material, middle)
    if profile[-1][0] > 0:
        mesh.poly_away(rings[-1], material, middle)


def gooseneck_lamp(mesh, o, base, use):
    """A desk lamp (ROOM1020's): a round foot, a thin stem bending over at
    the top toward `toward` and a bell shade on its end tilted `tilt`
    degrees below level, its mouth a lit disc."""
    x, z = o["at"]
    h = o.get("height", 600)
    dx, dz = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0)}[o.get("toward", "west")]
    metal, shade = use(o.get("material", "brass")), use(o.get("shade", "shade"))
    mesh.cylinder(x, z, 110, base - 35, base, metal, segments=12)
    reach = o.get("reach", 160)
    path = rounded_corner((x, base - 35, z), (x, base - h, z), (x + dx * reach, base - h, z + dz * reach), 110, steps=5)
    polyline_tube(mesh, path, 12, metal, segments=6)
    tilt = math.radians(o.get("tilt", 30))
    axis = (dx * math.cos(tilt), math.sin(tilt), dz * math.cos(tilt))
    end = path[-1]
    profile = [(18, 0), (60, 25), (100, 80), (122, 160), (126, 230)]
    axis_lathe(mesh, end, axis, profile, shade, segments=16)


def globe_lamp(mesh, wall_point, out_dir, use, glass="glow", metal="brass", scale=1.0):
    """A gas-style wall lamp of the F passage (ROOM1030): a round brass
    rosette on the wall, an arm that leaves it low, swings out and turns up
    into a cup, and an opal globe sitting in the cup. `wall_point` is the
    rosette's centre on the wall's line; `out_dir` the unit (dx, dz) into
    the room; `scale` sizes the whole lamp. All parts closed."""
    x, y, z = wall_point
    dx, dz = out_dir
    brass, globe = use(metal), use(glass)
    k = scale

    def P(out, up):
        return (x + dx * out * k, y - up * k, z + dz * out * k)
    axis_lathe(mesh, P(0, 0), (dx, 0, dz), [(55 * k, 0), (55 * k, 12 * k), (42 * k, 24 * k), (20 * k, 36 * k)], brass,
               segments=12)
    path = [P(25, -8), P(90, -30), P(160, -15), P(200, 30), P(208, 85)]
    polyline_tube(mesh, path, 11 * k, brass, segments=6)
    cx, cz = x + dx * 208 * k, z + dz * 208 * k
    cup = y - 85 * k
    mesh.lathe(cx, cz, [(16 * k, cup + 8 * k), (42 * k, cup - 8 * k), (50 * k, cup - 30 * k)], brass, segments=12)
    # The globe: a sphere of radius 75 on a 30 neck in the cup, a small
    # opening at its crown.
    r, base = 75 * k, cup - 26 * k
    profile = [(30 * k, base)] + [(max(30 * k, r * math.sin(math.pi * j / 8)), base - r * (1 - math.cos(math.pi * j / 8)))
                                  for j in range(1, 8)] + [(24 * k, base - 2 * r)]
    mesh.lathe(cx, cz, profile, globe, segments=14)


def swan_lamp(mesh, wall_point, out_dir, use, glass="shade", metal="brass", lobes=6):
    """A wall lamp of the 1F left stairs (ROOM1010 cams 1-3, 5): an oval
    dished brass plate, a swan-neck arm rising out of its foot, arching over
    and down, and a tulip glass hanging from it mouth down, the mouth
    flared in `lobes` scallops (cam5 sees it from below as a hexagon). The
    glass is a closed shell: outside, inside and the rim between."""
    x, y, z = wall_point
    dx, dz = out_dir
    brass, bowl = use(metal), use(glass)

    def P(out, up, side=0.0):
        return (x + dx * out - dz * side, y - up, z + dz * out + dx * side)
    n = 16
    rings = [(1.0, 0), (1.0, 16), (0.82, 32), (0.5, 44)]
    plate = [[P(out, 120 * s * math.sin(math.tau * k / n), 78 * s * math.cos(math.tau * k / n)) for k in range(n)]
             for s, out in rings]
    inside = P(20, 0)
    mesh.poly_away(plate[0], brass, inside)
    for a, b in zip(plate, plate[1:]):
        for k in range(n):
            mesh.poly_away([a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]], brass, inside)
    mesh.poly_away(plate[-1], brass, inside)
    # The neck: one cubic curve out of the plate's foot, over, and down onto the glass.
    ctrl = [(40, -50), (130, -40), (180, 330), (345, 140)]
    arm = []
    for i in range(13):
        t = i / 12
        w = ((1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3)
        arm.append(P(sum(k * c[0] for k, c in zip(w, ctrl)), sum(k * c[1] for k, c in zip(w, ctrl))))
    emit_swept_pipe(mesh, {"from": list(arm[0]), "via": [list(p) for p in arm[1:-1]], "to": list(arm[-1]),
                           "radii": [[17 - 4 * i / 12] * 2 for i in range(13)], "segments": 16}, brass)
    cx, cz = x + dx * 345, z + dz * 345
    mesh.lathe(cx, cz, [(30, y - 150), (30, y - 128), (22, y - 112)], brass, segments=12)
    # The tulip, top (up 124) to mouth (up -110): (radius, up, lobe depth).
    tulip = [(24, 124, 0.0), (44, 104, 0.0), (72, 62, 0.01), (96, 4, 0.02), (110, -52, 0.035), (116, -86, 0.05),
             (124, -110, 0.06)]
    m = 24

    def ring(r, up, lobe, shrink):
        return [(cx + (r * (1 + lobe * math.cos(lobes * math.tau * k / m)) - shrink) * math.cos(math.tau * k / m),
                 y - up,
                 cz + (r * (1 + lobe * math.cos(lobes * math.tau * k / m)) - shrink) * math.sin(math.tau * k / m))
                for k in range(m)]
    outer = [ring(r, up, lobe, 0) for r, up, lobe in tulip]
    inner = [ring(r, up - (8 if i == 0 else 0), lobe, 7) for i, (r, up, lobe) in enumerate(tulip)]
    mid = (cx, y - 40, cz)
    for a, b in zip(outer, outer[1:]):
        for k in range(m):
            mesh.poly_away([a[k], a[(k + 1) % m], b[(k + 1) % m], b[k]], bowl, mid)
    for a, b in zip(inner, inner[1:]):     # the inside faces the axis
        for k in range(m):
            q = [a[k], a[(k + 1) % m], b[(k + 1) % m], b[k]]
            c = np.mean(np.array(q), axis=0)
            mesh.poly_away(q, bowl, tuple(c + (c - np.array((cx, c[1], cz)))))
    for k in range(m):                     # the rim at the mouth
        q = [outer[-1][k], outer[-1][(k + 1) % m], inner[-1][(k + 1) % m], inner[-1][k]]
        mesh.poly_away(q, bowl, (cx, y + 50, cz))         # the glass lies above it
    mesh.poly_away(outer[0], bowl, mid)                   # the top, 8 thick over the inside's
    mesh.poly_away(inner[0], bowl, (cx, y - 200, cz))


def tulip_lamp(mesh, wall_point, out_dir, use, glass="glow", metal="iron", plate="brass"):
    """A wall lamp of the tea-room passage (ROOM1040): a round dished plate
    on the wall, an arm curving out and up to a turned stem with a scroll
    loop under it, and a wide opal tulip bowl open at the top (its mouth a
    lit disc). `wall_point` is the plate's centre on the wall's line;
    `out_dir` the unit (dx, dz) into the room."""
    x, y, z = wall_point
    dx, dz = out_dir
    iron, bowl, disc = use(metal), use(glass), use(plate)

    def P(out, up, side=0.0):
        return (x + dx * out - dz * side, y - up, z + dz * out + dx * side)
    axis_lathe(mesh, P(0, 0), (dx, 0, dz), [(130, 0), (130, 12), (110, 30), (40, 45), (30, 70)], disc, segments=16)
    arm = [P(60, 0), P(150, 10), P(230, 60), P(270, 140), P(280, 200)]
    polyline_tube(mesh, arm, 16, iron, segments=6)
    scroll = [P(240, 90)] + [P(240 - 45 * math.sin(math.tau * k / 8), 140 - 45 * math.cos(math.tau * k / 8)) for k in range(1, 8)]
    polyline_tube(mesh, scroll, 9, iron, segments=6)
    cx, cz = x + dx * 280, z + dz * 280
    mesh.lathe(cx, cz, [(22, y - 200), (34, y - 240), (24, y - 280), (40, y - 320), (30, y - 340)], iron, segments=10)
    profile = [(30, y - 335), (90, y - 360), (140, y - 420), (165, y - 500), (160, y - 570), (140, y - 620)]
    mesh.lathe(cx, cz, profile, bowl, segments=18)


def hurricane_lantern(mesh, wall_point, out_dir, use, glass="glow", metal="iron"):
    """A caged hurricane lantern on a wall bracket (the caves of stage 3):
    a short square plate on the wall, an iron arm out and up to a hook,
    the lantern hanging under it: a domed cap with a ring, a bulging glass
    chimney inside four cage wires, a round base. `wall_point` is the
    plate's centre on the wall's line (y the lantern's middle); `out_dir`
    the unit (dx, dz) into the room. Every part closed, 16+ sides."""
    x, y, z = wall_point
    dx, dz = out_dir
    iron, lit = use(metal), use(glass)

    def P(out, up, side=0.0):
        return (x + dx * out - dz * side, y - up, z + dz * out + dx * side)
    axis_lathe(mesh, P(0, 300), (dx, 0, dz), [(70, 0), (70, 20), (30, 30)], iron, segments=16)
    polyline_tube(mesh, [P(20, 300), P(150, 320), P(260, 380), P(300, 420)], 22, iron, segments=16)
    cx, cz = x + dx * 300, z + dz * 300
    top, bottom = y - 230, y + 230                       # the chimney (room y grows down)
    mesh.lathe(cx, cz, [(0, top - 160), (40, top - 159), (40, top - 120), (130, top - 70),
                        (170, top - 10), (170, top), (0, top + 1)][::-1], iron, segments=24)
    h = bottom - top
    mesh.lathe(cx, cz, [(70, bottom), (125, bottom - h * 0.2), (145, bottom - h * 0.5),
                        (120, bottom - h * 0.8), (70, top)], lit, segments=24)
    mesh.lathe(cx, cz, [(0, bottom + 90), (150, bottom + 89), (160, bottom + 40), (120, bottom + 1),
                        (0, bottom)], iron, segments=24)
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        wx, wz = cx + 160 * math.cos(a), cz + 160 * math.sin(a)
        mesh.tube((wx, bottom + 30, wz), (wx, top - 20, wz), 12, iron, segments=16)


def pendant(mesh, o, use):
    """A ceiling light (ROOM1040's corridor): a rod from the ceiling to a
    small brass body with `arms` curved arms, each hanging a frosted glass
    tulip shade (`segments` round) open and flared at the bottom."""
    x, z = o["at"]
    ceiling, low = o["ceiling"], o.get("y", o["ceiling"] + 500)
    metal, glass = use(o.get("material", "brass")), use(o.get("glass", "glow"))
    n, reach = o.get("arms", 3), o.get("reach", 260)
    mesh.cylinder(x, z, 70, ceiling, ceiling + 30, metal, segments=10)
    mesh.cylinder(x, z, 14, ceiling + 30, low - 120, metal, segments=6)
    mesh.lathe(x, z, [(20, low + 40), (70, low - 20), (60, low - 90), (18, low - 130)], metal, segments=10)
    for k in range(n):
        a = o.get("phase", 0.0) + k * math.tau / n
        ex, ez = math.cos(a) * reach, math.sin(a) * reach
        path = [(x, low - 40, z), (x + ex * 0.5, low - 90, z + ez * 0.5), (x + ex, low - 40, z + ez), (x + ex, low + 20, z + ez)]
        polyline_tube(mesh, path, 10, metal, segments=6)
        mesh.lathe(x + ex, z + ez, [(128, low + 236), (118, low + 216), (112, low + 170), (96, low + 110), (66, low + 60),
                                    (34, low + 28), (22, low + 20)], glass, segments=o.get("segments", 16))


def camelback_sofa(mesh, o, floor, use):
    """An upholstered sofa (ROOM1040's): turned legs, a show-wood seat rail,
    split seat cushions with chamfered tops, a camel back rising to a crest
    in the middle and lower at the ends (`back_top`, `back_ends`, heights
    above the floor), outlined by a wooden crest rail, and rolled arms at
    the ends named in `arms` by the room side they stand on ("west",
    "east" for a sofa facing north or south). The back stands at the side
    away from `front`."""
    frame = Frame(o["box"], o.get("front", "south"))
    L, W = frame.length, frame.width
    fabric, wood = use(o.get("material", "velvet")), use(o.get("wood", "wood"))
    seat_y = o.get("seat_y", -450)
    rail_top, rail_bottom = floor - 260, floor - 120
    for u in (70, L - 60):
        for w in (60, W - 60):
            px, _, pz = frame.at(u, 0, w)
            mesh.lathe(px, pz, [(30, floor), (38, floor - 50), (26, rail_bottom + 20), (40, rail_bottom)], wood, segments=10)
    frame.box(mesh, 20, L, rail_top, rail_bottom, 0, W, wood)
    arms = o.get("arms", [frame.side("minus_w"), frame.side("plus_w")])
    ends = {frame.side("minus_w"): (0.0, 130.0), frame.side("plus_w"): (W - 130.0, W)}
    w0 = 130 if frame.side("minus_w") in arms else 20
    w1 = W - 130 if frame.side("plus_w") in arms else W - 20
    n = max(1, int(round((w1 - w0) / o.get("cushion", 650))))
    span = (w1 - w0) / n
    puff = o.get("puff", 55)
    for k in range(n):
        c0, c1 = w0 + k * span + 8, w0 + (k + 1) * span - 8
        if not puff:
            soft_box(mesh, frame, 160, L - 20, seat_y, rail_top, c0, c1, 45, fabric)
            continue
        # A boxed cushion: its sides, a piped front edge and a top that swells.
        # The swelling top stands inside the box's flat top (over its
        # chamfer the gap under the top's edge showed dark corners).
        soft_box(mesh, frame, 160, L - 20, seat_y + 30, rail_top, c0, c1, 8, fabric)
        cushion(mesh, frame, 172, L - 32, c0 + 12, c1 - 12, seat_y + 28, puff, fabric, n=10, puff=0.7, edge=18)
        piping = [frame.at(L - 24, seat_y + 52, c0 + 20), frame.at(L - 24, seat_y + 52, c1 - 20)]
        polyline_tube(mesh, piping, 12, fabric, segments=6)
        for end in piping:                                   # rounded off where it runs into the corners
            mesh.sphere(end, 12, fabric, rings=4, segments=6)
    # The back: a camel-back outline 150 deep standing on the seat rail.
    h_mid, h_end = o.get("back_top", 1500) - 260, o.get("back_ends", 1150) - 260
    steps = 12
    crest = [(W * k / steps, h_end + (h_mid - h_end) * math.sin(math.pi * k / steps) ** 1.5) for k in range(steps, -1, -1)]
    outline = [(0.0, 0.0), (W, 0.0)] + crest
    ew, up = np.array(frame.ew), np.array((0.0, -1.0, 0.0))
    out = -np.cross(ew, up)                      # prism() extrudes along this
    start_u = 0.0 if float(out @ np.array(frame.eu)) > 0 else 150.0
    origin = np.array(frame.at(start_u, rail_top, 0))
    prism(mesh, outline, tuple(origin), tuple(ew), tuple(up), 150, fabric)
    base = np.array(frame.at(75, rail_top, 0))
    polyline_tube(mesh, [tuple(base + ew * w + up * (v + 20)) for w, v in crest], 26, wood, segments=6)
    pad = o.get("back_pad", 70)
    if pad:
        # The padded inside of the back: a face swelling `pad` toward the
        # seat from the back's flat front, between the arms and from the
        # cushions up to just under the crest rail, closed behind by its rim.
        def crest_h(w):
            return h_end + (h_mid - h_end) * math.sin(math.pi * w / W) ** 1.5
        p0, p1 = w0 + 10, w1 - 10
        v0 = rail_top - seat_y + 20
        ns, nt = 12, 6

        def P(i, j, back=False):
            s, t = i / ns, j / nt
            w = p0 + s * (p1 - p0)
            v = v0 + t * (crest_h(w) - 50 - v0)
            f = 0.05 + 0.95 * math.sin(math.pi * s) ** 0.5 * math.sin(math.pi * t) ** 0.7
            return frame.at(150 + (0 if back else pad * f), rail_top - v, w)
        mid = frame.at(150 + pad / 2, rail_top - v0 - 200, (p0 + p1) / 2)
        behind = frame.at(75, rail_top - v0 - 200, (p0 + p1) / 2)
        for i in range(ns):
            for j in range(nt):
                mesh.poly_away([P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)], fabric, behind)
        # Its rim stands a little off the back (no face of it lies in the
        # back's plane): a thin skirt down to the back, and closed there by
        # one convex strip per column, the end columns taking the sides.
        rim = [(i, 0) for i in range(ns)] + [(ns, j) for j in range(nt)] + \
              [(i, nt) for i in range(ns, 0, -1)] + [(0, j) for j in range(nt, 0, -1)]
        for (i0, j0), (i1, j1) in zip(rim, rim[1:] + rim[:1]):
            mesh.poly_away([P(i0, j0), P(i1, j1), P(i1, j1, True), P(i0, j0, True)], fabric, mid)
        for i in range(ns):
            strip = [P(i + 1, 0, True)]
            if i == ns - 1:
                strip += [P(ns, j, True) for j in range(1, nt)]
            strip += [P(i + 1, nt, True), P(i, nt, True)]
            if i == 0:
                strip += [P(0, j, True) for j in range(nt - 1, 0, -1)]
            strip.append(P(i, 0, True))
            mesh.poly_away(strip, fabric, mid)
    for side in arms:
        a, b = ends[side]
        frame.box(mesh, 150, L - 30, seat_y - 200, rail_top, a, b, fabric)
        polyline_tube(mesh, [frame.at(150, seat_y - 230, (a + b) / 2), frame.at(L - 10, seat_y - 230, (a + b) / 2)], 70,
                      fabric, segments=10)
        polyline_tube(mesh, [frame.at(L - 5, rail_top, (a + b) / 2), frame.at(L + 5, seat_y - 230, (a + b) / 2)], 22,
                      wood, segments=6)


def leafy_plant(mesh, o, base, use):
    """A potted dracaena (ROOM1040's): a tapered pot on a saucer, `stems`
    thin stalks leaning a little apart, and lance leaves arching out and
    down from each stalk's upper half, each a thin closed blade. Seeded by
    its position, so it builds the same every time."""
    x, z = o["at"]
    height, pot_r, pot_h = o.get("height", 900), o.get("pot_radius", 150), o.get("pot_height", 260)
    pot, soil = use(o.get("pot", "porcelain")), use(o.get("soil", "soot"))
    leaf, stalk = use(o.get("material", "hedge")), use(o.get("stalk", o.get("material", "hedge")))
    width_factor = o.get("leaf_width_factor", 0.16)
    if (isinstance(width_factor, bool) or not isinstance(width_factor, (int, float))
            or not math.isfinite(width_factor) or not 0.05 <= width_factor <= 0.5):
        raise ValueError("leaf_width_factor must be finite and within 0.05..0.5")
    rng = np.random.default_rng(int(x * 7 + z * 13) % 2**32)
    mesh.lathe(x, z, [(pot_r * 1.25, base), (pot_r * 1.25, base - 20), (pot_r * 0.8, base - 25)], pot, segments=16)
    mesh.lathe(x, z, [(pot_r * 0.78, base - 20), (pot_r, base - pot_h + 30), (pot_r * 1.08, base - pot_h + 20),
                      (pot_r * 1.08, base - pot_h), (pot_r * 0.92, base - pot_h)], pot, segments=16)
    mesh.cylinder(x, z, pot_r * 0.9, base - pot_h + 40, base - pot_h + 30, soil, segments=12)
    top = base - pot_h
    for s in range(o.get("stems", 3)):
        a = rng.random() * math.tau
        lean = rng.uniform(0.04, 0.14)
        h = height * rng.uniform(0.65, 1.0)
        foot = np.array((x + math.cos(a) * pot_r * 0.3, top + 30, z + math.sin(a) * pot_r * 0.3))
        tip = foot + np.array((math.cos(a) * h * lean, -h, math.sin(a) * h * lean))
        mesh.tube(tuple(foot), tuple(tip), 12, stalk, segments=5)
        for k in range(o.get("leaves", 9)):
            t = 0.35 + 0.65 * k / max(1, o.get("leaves", 9) - 1)
            root = foot + (tip - foot) * t
            b = rng.random() * math.tau
            out = np.array((math.cos(b), 0.0, math.sin(b)))
            side = np.array((-out[2], 0.0, out[0]))
            length = height * rng.uniform(0.28, 0.4) * (1.15 - 0.4 * t)
            width = length * width_factor
            rise = rng.uniform(0.3, 0.9) * (1.3 - t)          # upper leaves stand up, lower ones droop
            pts = []
            for j in range(6):                                # the midrib, arching over
                u = j / 5
                pts.append(root + out * length * u + np.array((0.0, -length * (rise * u - 0.9 * u * u), 0.0)))
            widths = [width * 0.15] + [width * math.sin(math.pi * min(1.0, j / 5 * 1.4)) for j in range(1, 5)] + [0.0]
            _blade(mesh, pts, widths, side, leaf)


def _dedupe(points):
    out = []
    for p in points:
        if not out or np.linalg.norm(np.array(p) - np.array(out[-1])) > 1e-6:
            out.append(p)
    if len(out) > 1 and np.linalg.norm(np.array(out[0]) - np.array(out[-1])) <= 1e-6:
        out.pop()
    return out


def _blade(mesh, rib, widths, side, material, thick=6.0, normal=(0.0, -1.0, 0.0)):
    """A closed thin leaf blade along the midrib points `rib` (widths per
    point, 0 at a pointed tip): top and bottom faces, both edges and the
    root end. It is `thick` along `normal` (up by default)."""
    up = np.array(normal, float) * thick
    left = [p - side * w for p, w in zip(rib, widths)]
    right = [p + side * w for p, w in zip(rib, widths)]
    inside = lambda a, b: tuple((a + b) / 2 + up / 2)   # noqa: E731
    for j in range(len(rib) - 1):
        mid_in = inside(rib[j], rib[j + 1])
        for face in ([left[j] + up, left[j + 1] + up, right[j + 1] + up, right[j] + up],
                     [left[j], left[j + 1], right[j + 1], right[j]],
                     [left[j], left[j + 1], left[j + 1] + up, left[j] + up],
                     [right[j], right[j + 1], right[j + 1] + up, right[j] + up]):
            pts = _dedupe([tuple(p) for p in face])
            if len(pts) >= 3:
                mesh.poly_away(pts, material, mid_in)
    mesh.poly_away([tuple(left[0]), tuple(right[0]), tuple(right[0] + up), tuple(left[0] + up)], material,
                   inside(rib[0], rib[1]))


def arched_fireplace(mesh, o, floor, use):
    """A fireplace standing out of a wall (ROOM1050's): a wooden body
    `span` wide and `depth` deep up to the `mantel` shelf, a marble
    surround (`surround` = [from, to] along the wall, up to `surround_top`)
    round a firebox under a segmental arch (`opening` = [from, to],
    `spring` and `crown` heights), a sooty firebox `recess` deep with a
    three-bar iron grate, a wooden hearth strip and the mantel shelf with an
    overhang. Positions along the wall are absolute; `front` is the side it
    faces (out of its wall)."""
    front = o["front"]
    frame = Frame(o["box"], front)
    L, W = frame.length, frame.width
    origin = _along_origin(frame)                 # Frame's w always runs with +x or +z
    s0, s1 = sorted(v - origin for v in o["surround"])
    o0, o1 = sorted(v - origin for v in o["opening"])
    wood, marble = use(o.get("material", "wood")), use(o.get("marble", "marble"))
    soot, iron = use(o.get("soot", "soot")), use(o.get("iron", "iron"))
    mantel, top = o["mantel"], o["surround_top"]
    spring, crown = o["spring"], o["crown"]
    rd, face = o.get("recess", 420), 60
    B = frame.side("back")
    # Body: the back block behind the firebox, the wooden front either side
    # of the surround and over it.
    frame.box(mesh, 0, L - rd, mantel, floor, 0, W, wood, omit=(B, "bottom"))
    frame.box(mesh, L - rd, L, mantel, floor, 0, s0, wood, omit=("bottom",))
    frame.box(mesh, L - rd, L, mantel, floor, s1, W, wood, omit=("bottom",))
    frame.box(mesh, L - rd, L, mantel, top, s0, s1, wood)
    # The firebox lining behind the surround, the cavity under the arch open.
    frame.box(mesh, L - rd, L - face, top, floor, s0, o0, soot, omit=("bottom",))
    frame.box(mesh, L - rd, L - face, top, floor, o1, s1, soot, omit=("bottom",))
    frame.box(mesh, L - rd, L - face, top, crown, o0, o1, soot)
    frame.box(mesh, L - rd, L - rd + 20, crown, floor, o0, o1, soot, omit=("bottom", B))    # proud of the body: they share a plane
    frame.box(mesh, L - rd + 20, L, floor - 20, floor, o0, o1, soot, omit=("bottom",))
    # The marble surround: jambs, the band over the arch and its spandrels.
    frame.box(mesh, L - face, L, top, floor, s0, o0, marble, omit=("bottom",))
    frame.box(mesh, L - face, L, top, floor, o1, s1, marble, omit=("bottom",))
    frame.box(mesh, L - face, L, top, crown, o0, o1, marble)
    half, rise = (o1 - o0) / 2, spring - crown
    radius = (half * half + rise * rise) / (2 * rise)
    centre = crown + radius                              # room y grows down
    # In strips: whole, a spandrel is concave, and a face must not be.
    steps, turn = 8, math.asin(min(half / radius, 1.0))
    mid = o0 + half
    for sign in (-1, 1):
        rim = [(mid + sign * radius * math.sin(turn * k / steps), centre - radius * math.cos(turn * k / steps))
               for k in range(steps + 1)]
        for (wa, ya), (wb, yb) in zip(rim, rim[1:]):
            inside = frame.at(L - face / 2, (2 * crown + ya + yb) / 4, (wa + wb) / 2)
            for u in (L - face, L):
                points = [frame.at(u, crown, wa), frame.at(u, crown, wb), frame.at(u, yb, wb), frame.at(u, ya, wa)]
                mesh.poly_away(points if ya > crown else points[:3], marble, inside)
            for y0, y1 in ((crown, crown), (ya, yb)):
                mesh.poly_away([frame.at(L - face, y0, wa), frame.at(L, y0, wa), frame.at(L, y1, wb),
                                frame.at(L - face, y1, wb)], marble, inside)
        edge, end = rim[-1]
        mesh.poly_away([frame.at(L - face, crown, edge), frame.at(L, crown, edge), frame.at(L, end, edge),
                        frame.at(L - face, end, edge)], marble, inside)
    # Grate: three bars across the opening on two legs, inside the firebox.
    for k, y in enumerate((-480, -360, -240)):
        uu = L - rd + 120 + 60 * k
        mesh.tube(frame.at(uu, floor + y, o0 + 120), frame.at(uu, floor + y, o1 - 120), 16, iron, segments=6)
    for w in (o0 + 140, o1 - 140):
        mesh.tube(frame.at(L - rd + 100, floor, w), frame.at(L - rd + 260, floor - 500, w), 14, iron, segments=6)
    # Hearth strip and the mantel shelf.
    frame.box(mesh, L, L + 260, floor - 50, floor, s0 - 120, s1 + 120, wood, omit=("bottom",))
    over = o.get("overhang", 120)
    frame.box(mesh, 0, L + over, mantel - o.get("shelf", 220), mantel, -over, W + over, wood, omit=(B,))


def vase_on_stand(mesh, o, floor, use):
    """A glazed two-handled vase on a round drum stand with three splayed
    legs (ROOM1050's, by the south window). `top` is the stand's top; the
    vase's profile scales with `vase_height`."""
    x, z = o["at"]
    top = o.get("top", floor - 1450)
    r = o.get("radius", 650)
    drum = o.get("drum", 520)
    wood, glaze, iron = use(o.get("material", "wood")), use(o.get("glaze", "porcelain")), use(o.get("legs", "iron"))
    # Stand: a drum with rounded rims, three legs splaying out to the floor.
    mesh.lathe(x, z, [(r * 0.55, top + drum), (r * 0.92, top + drum - 30), (r, top + drum - 120), (r, top + 110),
                      (r * 0.96, top + 30), (r * 0.9, top)], wood, segments=24)
    for k in range(3):
        a = k * math.tau / 3 + o.get("phase", 0.3)
        c, s = math.cos(a), math.sin(a)
        path = [(x + c * r * 0.4, top + drum - 10, z + s * r * 0.4), (x + c * r * 0.62, top + drum + 260, z + s * r * 0.62),
                (x + c * r * 0.86, floor - 30, z + s * r * 0.86)]
        polyline_tube(mesh, path, 30, iron, segments=6)
        mesh.sphere((x + c * r * 0.88, floor - 22, z + s * r * 0.88), 30, iron, rings=3, segments=6)
    # The vase: foot, belly, shoulder, neck and a flared lip with its mouth.
    h = o.get("vase_height", 1400) / 1400.0
    b = top
    profile = [(260 * h, b), (300 * h, b - 60 * h), (420 * h, b - 420 * h), (430 * h, b - 650 * h), (380 * h, b - 900 * h),
               (250 * h, b - 1100 * h), (205 * h, b - 1200 * h), (230 * h, b - 1300 * h), (310 * h, b - 1400 * h),
               (270 * h, b - 1400 * h), (190 * h, b - 1250 * h)]
    mesh.lathe(x, z, profile, glaze, segments=24)
    # Two loop handles from the shoulder down to the belly.
    for sign in (-1, 1):
        a = o.get("handles", 0.0) + (0 if sign > 0 else math.pi)
        c, s = math.cos(a), math.sin(a)

        def P(rad, y):
            return (x + c * rad, y, z + s * rad)
        loop = [P(300 * h, b - 1080 * h), P(470 * h, b - 1120 * h), P(540 * h, b - 1000 * h), P(520 * h, b - 820 * h),
                P(420 * h, b - 700 * h)]
        polyline_tube(mesh, loop, 32 * h, glaze, segments=6)


def dining_chair(mesh, o, floor, use):
    """A high-backed dining chair (ROOM1050's): turned front legs, square
    back legs rising into the back's posts, a seat rail under a padded
    seat, and a tall padded back whose top corners are cut off, inside a
    wooden frame that follows its outline."""
    x, z = o["at"]
    half = o.get("half", 300)
    wood, pad = use(o.get("material", "wood")), use(o.get("seat", "velvet"))
    seat_y, back_top = o.get("seat_y", -650), o.get("back", -1900)
    frame = Frame((x - half, z - half, x + half, z + half), o.get("facing", "north"))
    S, leg = 2 * half, o.get("leg", 55)
    rail_top = seat_y + 40
    for w in (15, S - 15 - leg):
        frame.box(mesh, 15, 15 + leg, back_top + 120, floor, w, w + leg, wood, omit=("bottom",))   # back legs and posts
        px, _, pz = frame.at(S - 45, 0, w + leg / 2)
        mesh.lathe(px, pz, [(22, floor), (28, floor - 100), (20, rail_top - 140), (30, rail_top - 60), (26, rail_top)],
                   wood, segments=10)
    frame.box(mesh, 15 + leg, S - 15, rail_top, rail_top + 90, 15, S - 15, wood)            # seat rail
    soft_box(mesh, frame, 10, S - 5, seat_y - 40, rail_top, 10, S - 10, 30, pad)            # padded seat
    # The back: a padded panel with an arched top between the posts, its
    # wooden frame a tube along the outline.
    lo, hi = rail_top - 150, back_top
    width = S - 2 * leg
    cut = width * 0.3                       # the top's corners cut off square (cam4)
    straight = (lo - hi) - cut
    w0 = 15 + leg
    outline = [(0.0, 0.0), (width, 0.0), (width, straight), (width - cut, straight + cut), (cut, straight + cut),
               (0.0, straight)]
    ew, up = np.array(frame.ew), np.array((0.0, -1.0, 0.0))
    n = np.cross(ew, up)
    depth = 70
    start = frame.at(30 + (depth if float(n @ frame.eu) > 0 else 0), lo, w0)
    prism(mesh, outline, start, tuple(ew), tuple(up), depth, pad)
    base = np.array(frame.at(30 + depth / 2, lo, w0))
    rim = [tuple(base + ew * u + up * v) for u, v in outline[2:]] + [tuple(base + ew * 0.0 + up * 0.0)]
    polyline_tube(mesh, rim, 22, wood, segments=6)


def arch_panel(mesh, line_point, along_dir, out_dir, a, b, bottom, spring, crown, use, material, rim="wood",
               depth=30, rim_radius=28, pointed=False):
    """A shallow recess panel with a segmental-arch head on a wall (ROOM1060's
    south wall either side of the entrance): a closed slab `depth` thick from
    the wall, its outline [a, b] along the wall from `bottom` up to `spring`
    at the sides and `crown` at the middle (room y down), and a round wooden
    rim along its arch and sides. `line_point` is a point of the wall's
    plane; `along_dir`, `out_dir` unit (x, z) along the wall and into the
    room. `pointed`: a two-centred (Gothic) head instead, its arcs centred on
    the springing line and meeting at the crown (needs a rise >= half the span)."""
    o = np.array(line_point, float)
    eu = np.array((along_dir[0], 0.0, along_dir[1]))
    n = np.array((out_dir[0], 0.0, out_dir[1]))
    up = np.array((0.0, -1.0, 0.0))
    half, rise = (b - a) / 2, spring - crown
    steps = 12
    arc = []
    if pointed:
        if rise < half:
            raise ValueError("a pointed arch_panel needs its crown at least half its span above the spring")
        radius = (rise * rise + half * half) / (2 * half)
        inner = radius - half          # each arc's centre, on the other side of the axis
        for k in range(steps + 1):
            u = -half + 2 * half * k / steps
            arc.append((half + u, math.sqrt(max(radius * radius - (abs(u) + inner) ** 2, 0.0))))
    else:
        radius = (half * half + rise * rise) / (2 * rise)
        for k in range(steps + 1):
            u = -half + 2 * half * k / steps
            arc.append((half + u, (spring - crown) - (radius - math.sqrt(max(radius * radius - u * u, 0.0)))))
    h0 = bottom - spring
    outline = [(0.0, 0.0), (2 * half, 0.0)] + [(u, h0 + v) for u, v in reversed(arc)]
    origin = o + eu * a
    origin[1] = bottom
    # prism() extrudes against eu x ev: start on the side that keeps the slab in front of the wall
    ncross = np.cross(eu, up)
    start = origin + (n * depth if float(ncross @ n) > 0 else 0)
    prism(mesh, outline, tuple(start), tuple(eu), tuple(up), depth, use(material))
    rimpts = [tuple(origin + n * depth + eu * u + up * (h0 + v)) for u, v in arc]   # along the arch only
    polyline_tube(mesh, rimpts, rim_radius, use(rim), segments=6)


def pedestal_table(mesh, o, floor, use):
    """A small round pedestal table (ROOM1060's, under the typewriter): a
    moulded top, a turned column with rings, three feet curving out to the
    floor, and a velvet cloth over the top hanging `drop` down all round in
    loose folds (its hem dips between `folds` points). `top` is the top's
    upper face."""
    x, z = o["at"]
    r, top = o.get("radius", 600), o.get("top", floor - 1550)
    wood, cloth = use(o.get("material", "wood")), use(o.get("cloth", "velvet"))
    mesh.lathe(x, z, [(r * 0.92, top + 60), (r, top + 30), (r * 0.98, top)], wood, segments=24)
    column = [(140, top + 60), (90, top + 140), (110, top + 260), (70, top + 380), (85, (top + floor) / 2 - 80),
              (130, (top + floor) / 2), (85, (top + floor) / 2 + 80), (65, floor - 380), (110, floor - 300),
              (150, floor - 260)]
    mesh.lathe(x, z, list(reversed(column)), wood, segments=16)
    for k in range(3):
        a = k * math.tau / 3 + o.get("phase", 0.4)
        c, s = math.cos(a), math.sin(a)
        path = [(x + c * 90, floor - 280, z + s * 90), (x + c * 260, floor - 240, z + s * 260),
                (x + c * 420, floor - 110, z + s * 420), (x + c * 520, floor - 40, z + s * 520),
                (x + c * 560, floor - 60, z + s * 560)]
        polyline_tube(mesh, path, 32, wood, segments=6)
    if o.get("cloth"):
        drop, folds, n = o.get("drop", 500), o.get("folds", 7), 28
        rc = r + 25
        top_ring = [(x + rc * math.cos(t), top - 12, z + rc * math.sin(t)) for t in (j * math.tau / n for j in range(n))]
        hem = []
        for j in range(n):
            t = j * math.tau / n
            wave = 0.5 + 0.5 * math.cos(folds * t)
            rr = rc + 40 + 50 * wave
            hem.append((x + rr * math.cos(t), top - 12 + drop * (0.75 + 0.25 * wave), z + rr * math.sin(t)))
        centre = (x, top - 12, z)
        mesh.poly_away(top_ring, cloth, (x, top + 50, z))
        inside = (x, top + drop / 2, z)
        for j in range(n):
            i2 = (j + 1) % n
            mesh.poly_away([top_ring[j], top_ring[i2], hem[i2], hem[j]], cloth, inside)
            # the skirt's inner face, so the cloth has thickness from below
            mesh.poly_away([hem[j], hem[i2], top_ring[i2], top_ring[j]], cloth, centre)


def vase_baluster(mesh, x, y, z, height, material, scale=1.0):
    """A turned baluster of the main hall (its galleries and stair, cams 1, 2
    and ROOM2030's): square foot and head blocks with a chamfered lip, and
    between them a lathe with a cove, a full bulb low down, a ring, a slim
    neck and a collar under the head. `y` is its foot; closed."""
    s = scale
    foot, head = 120 * s, 110 * s
    mesh.box((x - 44 * s, y - foot, z - 44 * s), (x + 44 * s, y, z + 44 * s), material)
    mesh.box((x - 44 * s, y - height, z - 44 * s), (x + 44 * s, y - height + head, z + 44 * s), material)
    lo, hi = y - foot, y - height + head
    span = lo - hi
    shape = [(0.00, 40), (0.06, 26), (0.12, 32), (0.25, 45), (0.40, 38), (0.52, 26), (0.56, 33), (0.62, 22),
             (0.80, 19), (0.88, 33), (0.95, 30), (1.00, 40)]
    mesh.lathe(x, z, [(r * s, lo - span * f) for f, r in shape], material, segments=10)


def _square_bar(mesh, p, q, half, material):
    """A closed bar of square section `2 * half` from point p to point q."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    u = q - p
    if np.linalg.norm(u) < 1e-6:
        return
    u /= np.linalg.norm(u)
    v = np.cross(u, (0.0, 1.0, 0.0))
    if np.linalg.norm(v) < 1e-6:                     # a vertical bar: square to the axes
        v = np.array((1.0, 0.0, 0.0))
    v /= np.linalg.norm(v)
    w = np.cross(u, v)
    ring = [(v * a + w * b) * half for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    lo, hi = [tuple(p + r) for r in ring], [tuple(q + r) for r in ring]
    inside = tuple((p + q) / 2)
    for i in range(4):
        j = (i + 1) % 4
        mesh.poly_away([lo[i], lo[j], hi[j], hi[i]], material, inside)
    mesh.poly_away(lo, material, inside)
    mesh.poly_away(hi, material, inside)


def wrought_grille(mesh, start, end, height, material, spacing=180, scale=1.0):
    """A wrought-iron screen from `start` to `end` (3D, may slope; `y` is its
    foot), `height` tall (ROOM6100's stairwell, cams 2-4): square bars at
    `spacing` between a bottom, a low and a top rail, a spear head on every
    other bar, five small stacked chevrons in each gap and a pair of C-scrolls in
    the low band. Every piece is a closed bar or bipyramid."""
    s = scale
    a, b = np.asarray(start, float), np.asarray(end, float)
    run = math.hypot(b[0] - a[0], b[2] - a[2])
    if run < 1:
        return
    count = max(2, int(round(run / spacing)))
    up = np.array((0.0, -1.0, 0.0))
    along = (b - a) / count

    def at(f, h):
        return a + (b - a) * f + up * h

    for h, half in ((40 * s, 16 * s), (0.22 * height, 12 * s), (height - 20 * s, 18 * s)):
        _square_bar(mesh, at(0, h), at(1, h), half, material)
    for i in range(count + 1):
        f = i / count
        _square_bar(mesh, at(f, 40 * s), at(f, height - 20 * s), 15 * s, material)
        if i % 2 == 0 and 0 < i < count:
            # a spear head on the bar: a four-sided bipyramid round it
            c = at(f, 0.82 * height)
            r, tall = 34 * s, 120 * s
            tip, foot = c + up * tall, c - up * tall * 0.45
            ring = [c + np.array((r, 0, 0)), c + np.array((0, 0, r)), c - np.array((r, 0, 0)), c - np.array((0, 0, r))]
            for k in range(4):
                for apex in (tip, foot):
                    mesh.poly_away([tuple(ring[k]), tuple(ring[(k + 1) % 4]), tuple(apex)], material, tuple(c))
        if i == count:
            break
        g0, g1, gm = f, (i + 1) / count, (i + 0.5) / count
        dip = np.linalg.norm(along) * 0.45
        for k in range(5):                                         # small chevrons pointing down
            y0 = (0.36 + 0.09 * k) * height
            _square_bar(mesh, at(g0, y0), at(gm, y0 - dip), 9 * s, material)
            _square_bar(mesh, at(gm, y0 - dip), at(g1, y0), 9 * s, material)
        # C-scroll pair in the low band: two arcs back to back, curling outwards
        lo, hi = 40 * s, 0.22 * height
        r = min((hi - lo) / 2, np.linalg.norm(along) * 0.25)
        mid_h = (lo + hi) / 2
        for side in (-1, 1):
            centre = at(gm, mid_h) + along / np.linalg.norm(along) * side * r
            pts = []
            for t in np.linspace(-0.5 * math.pi, 0.5 * math.pi, 9):
                pts.append(centre - along / np.linalg.norm(along) * side * r * math.cos(t) + up * r * math.sin(t))
            for p, q in zip(pts, pts[1:]):
                _square_bar(mesh, p, q, 8 * s, material)


def panelled_newel(mesh, x, y, z, height, material, size=150, finial="ball"):
    """A square newel post (the hall's, cams 1, 2): a moulded plinth, a shaft
    with a sunk panel on every face, a capped head with a frieze and a
    `finial` ("ball" on a turned neck, or "pyramid"). `y` is its floor."""
    S = size
    mesh.box((x - S - 35, y - 180, z - S - 35), (x + S + 35, y, z + S + 35), material, omit=("bottom",))
    mesh.box((x - S - 15, y - 230, z - S - 15), (x + S + 15, y - 180, z + S + 15), material)
    top = y - height
    mesh.box((x - S, top + 150, z - S), (x + S, y - 230, z + S), material)
    raised_panels(mesh, x, z, S, top + 210, y - 290, material, margin=30)
    # Head: a frieze band, a cap moulding stepping out, the finial.
    mesh.box((x - S - 12, top + 70, z - S - 12), (x + S + 12, top + 150, z + S + 12), material)
    mesh.box((x - S - 40, top + 20, z - S - 40), (x + S + 40, top + 70, z + S + 40), material)
    mesh.box((x - S - 20, top, z - S - 20), (x + S + 20, top + 20, z + S + 20), material)
    if finial == "pyramid":
        r = S + 10
        apex = (x, top - 260, z)
        corners = [(x - r, top, z - r), (x + r, top, z - r), (x + r, top, z + r), (x - r, top, z + r)]
        inside = (x, top - 60, z)
        for i in range(4):
            mesh.poly_away([corners[i], corners[(i + 1) % 4], apex], material, inside)
    else:
        ball = max(105, S * 0.6)
        k = ball / 105
        mesh.lathe(x, z, [(70 * k, top), (55 * k, top - 40 * k), (40 * k, top - 70 * k), (60 * k, top - 90 * k)],
                   material, segments=14)
        mesh.sphere((x, top - 90 * k - ball, z), ball, material, rings=8, segments=14)


def raised_panels(mesh, x, z, half, y_top, y_bottom, material, margin=30, bar=30, depth=14):
    """A raised frame (four thin bars, `depth` proud) on each face of the
    square block of half-width `half` about (x, z), between `y_top` and
    `y_bottom`, `margin` in from its corners: the panels of a newel or a
    column's pedestal."""
    a0, a1 = -half + margin, half - margin
    bars = ((a0, a0 + bar, y_top, y_bottom), (a1 - bar, a1, y_top, y_bottom),
            (a0, a1, y_top, y_top + bar), (a0, a1, y_bottom - bar, y_bottom))
    for sx, sz in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        for u0, u1, v0, v1 in bars:
            if sx:
                xa, xb = sorted((x + sx * half, x + sx * (half + depth)))
                mesh.box((xa, v0, z + u0), (xb, v1, z + u1), material)
            else:
                za, zb = sorted((z + sz * half, z + sz * (half + depth)))
                mesh.box((x + u0, v0, za), (x + u1, v1, zb), material)


def _bell_leaf(mesh, x, z, radius_at, angle, y0, y1, half_angle, material, thick=34, curl=150):
    """One acanthus leaf wrapped on a bell about the vertical axis at (x, z):
    a closed shell from `y0` (its foot) up to `y1`, `half_angle` wide,
    cupped (the midrib proud), its edges lightly scalloped, the top rolling
    out `curl` and over into a rounded tip. `radius_at(y)` is the bell's
    radius."""
    rows, cols = 8, 4
    outer, inner = [], []
    for k in range(rows + 1):
        t = k / rows
        y = y0 + (y1 - y0) * t
        tip = max(0.0, (t - 0.6) / 0.4)
        width = half_angle * (0.75 + 0.25 * math.sin(math.pi * t)) * (1 - 0.65 * tip ** 1.5)
        width *= 1.0 - 0.1 * abs(math.sin(3 * math.pi * t))
        base = radius_at(y) + curl * 0.8 * tip ** 1.5
        y += curl * 0.9 * tip ** 2.5
        row_o, row_i = [], []
        for j in range(-cols, cols + 1):
            u = j / cols
            a = angle + u * width
            lift = 55 * (1 - u * u) + 30 * u * u * tip
            d = np.array((math.cos(a), 0.0, math.sin(a)))
            centre = np.array((x, y, z))
            row_o.append(tuple(centre + d * (base + 6 + lift)))
            row_i.append(tuple(centre + d * (base + 6 + lift - thick)))
        outer.append(row_o)
        inner.append(row_i)
    middle = lambda k, j: tuple((np.array(outer[k][j]) + np.array(inner[k + 1][j + 1])) / 2)   # noqa: E731
    for k in range(rows):
        for j in range(2 * cols):
            m = middle(k, j)
            for face in ([outer[k][j], outer[k][j + 1], outer[k + 1][j + 1], outer[k + 1][j]],
                         [inner[k][j], inner[k][j + 1], inner[k + 1][j + 1], inner[k + 1][j]]):
                mesh.poly_away(face, material, m)
        for j, nj in ((0, 0), (2 * cols, 2 * cols - 1)):
            mesh.poly_away([outer[k][j], outer[k + 1][j], inner[k + 1][j], inner[k][j]], material, middle(k, nj))
    for k, j0 in ((0, 0), (rows, 0)):
        kk = min(k, rows - 1)
        for j in range(2 * cols):
            mesh.poly_away([outer[k][j], outer[k][j + 1], inner[k][j + 1], inner[k][j]], material, middle(kk, j))


def _volute(mesh, eye, out, material, turns=1.75, size=130, tube=26):
    """A volute's scroll: a tapering tube coiled `turns` times inwards in
    the vertical plane along `out`, from its outer end below the eye."""
    up = np.array((0.0, -1.0, 0.0))
    points, radii = [], []
    steps = int(turns * 10)
    for k in range(steps + 1):
        f = k / steps
        a = -math.pi / 2 + f * turns * math.tau
        r = size * (1 - 0.72 * f)
        points.append([float(v) for v in np.array(eye) + out * (r * math.cos(a)) + up * (r * math.sin(a))])
        radii.append([tube * (1 - 0.4 * f)] * 2)
    side = np.cross(out, up)
    emit_swept_pipe(mesh, {"from": points[0], "via": points[1:-1], "to": points[-1], "radii": radii,
                           "segments": 16, "sweep_up": [float(v) for v in side]}, material)


def corinthian_leaves(mesh, x, z, bell, top, abacus, half, material, leaves=8):
    """The carving of a Corinthian capital (the hall's two great columns,
    cams 1, 2, 5, 6) over a turned bell: two rows of `leaves` acanthus
    leaves cupped round the bell and curling out at the tip, the second
    row taller and turned half a leaf, a stalk at each corner rising to a
    coiled volute under the abacus's corner, and a rosette on each face of
    the abacus. `bell` is the bell's profile [(radius, y), ...] from its
    foot up; `top` the abacus's top and `half` its half-width."""
    ys = [y for _, y in bell]
    rs = [r for r, _ in bell]

    def radius_at(y):
        return float(np.interp(-y, [-v for v in ys], rs))

    foot, crown = ys[0], ys[-1]
    height = foot - crown
    step = math.tau / leaves
    for k in range(leaves):
        _bell_leaf(mesh, x, z, radius_at, k * step, foot - 20, foot - height * 0.92, step * 0.4, material,
                   curl=120)
    for k in range(leaves):
        _bell_leaf(mesh, x, z, radius_at, k * step + step / 2, foot - 10, foot - height * 0.55, step * 0.42,
                   material, curl=100)
    for k in range(4):
        angle = math.pi / 4 + k * math.pi / 2
        out = np.array((math.cos(angle), 0.0, math.sin(angle)))
        corner = (half - 130) * math.sqrt(2) - 40
        eye = np.array((x, top + abacus + 150, z)) + out * corner
        start = foot - height * 0.6
        stalk = [tuple(np.array((x, start, z)) + out * (radius_at(start) + 10)),
                 tuple(np.array((x, foot - height * 0.85, z)) + out * (radius_at(foot - height * 0.85) + 50)),
                 tuple(eye + np.array((0.0, 130.0, 0.0)) - out * 40)]
        emit_swept_pipe(mesh, {"from": list(stalk[0]), "via": [list(stalk[1])], "to": list(stalk[2]),
                               "radii": [[34, 34], [30, 30], [26, 26]], "segments": 16,
                               "sweep_up": [float(v) for v in np.cross(out, (0.0, -1.0, 0.0))]}, material)
        _volute(mesh, eye, out, material)
    for sx, sz in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        mesh.sphere((x + sx * (half + 20), top + 55, z + sz * (half + 20)), 60, material, rings=6, segments=10,
                    stretch=(0.5 if sx else 1.0, 1.0, 0.5 if sz else 1.0))


def vase_bearer(mesh, o, use):
    """ROOM1070's jade statue: a stylised woman on a ringed base, both arms
    raised to steady a round vase carried on her head, tilted to her right
    with its mouth up and out. `at` the axis, `base` the pedestal top,
    `facing` the way she looks ("west", ...), `height` her full height to
    the vase's top (the parts scale with it)."""
    x, z = o["at"]
    base, k = o["base"], o.get("height", 2390) / 2390.0
    f = {"west": (-1, 0), "east": (1, 0), "north": (0, 1), "south": (0, -1)}[o.get("facing", "west")]
    r = (f[1], -f[0])                                   # her right (facing west, north: +z)
    jade = use(o.get("material", "statue"))

    def P(fwd, up, right):
        return (x + (fwd * f[0] + right * r[0]) * k, base - up * k, z + (fwd * f[1] + right * r[1]) * k)
    # The ringed base and the turned body: pawn-like rings, a collar, hips,
    # waist, chest and shoulders, closed at the neck.
    body = [(440, 0), (440, 55), (400, 85), (400, 140), (345, 175), (320, 250), (270, 340), (330, 400), (335, 450),
            (270, 495), (235, 620), (265, 820), (205, 1010), (255, 1150), (250, 1260), (205, 1330), (95, 1380),
            (85, 1440), (0, 1450)]
    mesh.lathe(x, z, [(rad * k, base - up * k) for rad, up in body], jade, segments=32)
    mesh.sphere(P(10, 1570, -70), 150 * k, jade, rings=12, segments=20, stretch=1.3)              # head, leaning from the vase
    for side in (-1, 1):
        mesh.sphere(P(0, 1310, side * 215), 95 * k, jade, rings=8, segments=12)                      # shoulders
        mesh.sphere(P(175, 1150, side * 105), 95 * k, jade, rings=8, segments=12, stretch=0.9)        # breasts
    # The vase on her head, to her right: a round body, a short neck and a
    # rolled rim pointing up and out.
    vc, vr = (-20, 1880, 430), 400
    mesh.sphere(P(*vc), vr * k, jade, rings=14, segments=24)
    out = np.array([0.0, 0.6, 0.8]); out /= np.linalg.norm(out)    # (up, right) in the figure's frame
    def along(d):
        return P(vc[0], vc[1] + out[0] * d, vc[2] + out[1] * d)
    # A wide open mouth (cam2 looks down into it): the neck a closed ring
    # wall (outer 240, inner 205) from inside the body up to the mouth, a
    # dark hollow floor closing its bore below.
    neck_end = np.array(along(vr + 90))
    axis = np.array(along(vr + 111)) - neck_end; axis /= np.linalg.norm(axis)
    e1 = np.cross(axis, (0.0, 1.0, 0.0))
    e1 = e1 / np.linalg.norm(e1) if np.linalg.norm(e1) > 1e-6 else np.array((1.0, 0.0, 0.0))
    e2 = np.cross(axis, e1)
    n = 24

    def ring(centre, radius, half=0.0):
        return [tuple(np.array(centre) + radius * k * (math.cos((i + half) * math.tau / n) * e1
                                                       + math.sin((i + half) * math.tau / n) * e2)) for i in range(n)]
    low, high = along(vr - 140), along(vr + 90)
    outer_lo, outer_hi, inner_lo, inner_hi = ring(low, 240), ring(high, 240), ring(low, 205), ring(high, 205)
    mid = ring((np.array(low) + np.array(high)) / 2, 222, 0.5)
    for i in range(n):
        j = (i + 1) % n
        mesh.poly_away([outer_lo[i], outer_lo[j], outer_hi[j], outer_hi[i]], jade, mid[i])
        mesh.poly_away([inner_lo[i], inner_lo[j], inner_hi[j], inner_hi[i]], jade, mid[i])
        mesh.poly_away([outer_hi[i], outer_hi[j], inner_hi[j], inner_hi[i]], jade, tuple(np.array(mid[i]) - axis * 50))
        mesh.poly_away([outer_lo[i], outer_lo[j], inner_lo[j], inner_lo[i]], jade, tuple(np.array(mid[i]) + axis * 50))
    hollow = use(o.get("hollow", "soot"))
    floor_in = tuple(np.array(low) + axis * 30)
    mesh.poly_away(inner_lo, hollow, tuple(np.array(low) - axis * 50))          # seen down the bore
    mesh.poly_away(list(reversed(inner_lo)), hollow, floor_in)
    rim = [tuple(neck_end + 255 * k * (math.cos(t) * e1 + math.sin(t) * e2)) for t in np.linspace(0, math.tau, 25)]
    polyline_tube(mesh, rim, 28 * k, jade, segments=8)
    # Arms: up from the shoulders, elbows out above her head, hands on the
    # vase's near side and its top.
    for side, elbow, hand in ((-1, (40, 1820, -330), (-20, 2080, 120)), (1, (60, 1640, 560), (-140, 1880, 700))):
        path = [P(0, 1330, side * 225), P(*elbow), P(*hand)]
        polyline_tube(mesh, path, 68 * k, jade, segments=12)
        mesh.sphere(path[-1], 80 * k, jade, rings=6, segments=10, stretch=0.8)


def garment(mesh, o, use):
    """A shirt or coat on a hanger (ROOM10E0's closet): `at` = (x, z) under
    the rail, `rail` its height, `length` from collar to hem, `width` across
    the shoulders, `yaw` in degrees (0: the shoulders run along x). A closed
    body with folds that deepen towards the hem and two hanging sleeves."""
    x, z = o["at"]
    rail, length, width = o["rail"], o.get("length", 1300), o.get("width", 640)
    cloth, wire = use(o.get("material", "linen")), use(o.get("hanger", "wood"))
    yaw = math.radians(o.get("yaw", 0))
    phase = o.get("phase", 0.0)
    ex, ez = (math.cos(yaw), math.sin(yaw)), (-math.sin(yaw), math.cos(yaw))
    top = rail + 170                 # the collar, below the hanger's hook

    def at(u, y, w):
        return (x + ex[0] * u + ez[0] * w, y, z + ex[1] * u + ez[1] * w)

    def loft(sections, n=20):
        """Stacked closed rings [(centre u, y, half width, half depth, fold)]."""
        rings = []
        for cu, y, hu, hw, fold in sections:
            ring = []
            for i in range(n):
                a = i * math.tau / n
                r = 1.0 + fold * math.sin(5 * a + phase + y * 0.0012)
                ring.append(at(cu + hu * math.cos(a) * r, y, hw * math.sin(a) * r))
            rings.append(ring)
        for (s0, r0), (s1, r1) in zip(zip(sections, rings), zip(sections[1:], rings[1:])):
            inside = at((s0[0] + s1[0]) / 2, (s0[1] + s1[1]) / 2, 0)
            for i in range(n):
                j = (i + 1) % n
                # two triangles: a folded side is not planar
                mesh.poly_away([r0[i], r0[j], r1[j]], cloth, inside)
                mesh.poly_away([r0[i], r1[j], r1[i]], cloth, inside)
        middle = at(sections[0][0], (sections[0][1] + sections[-1][1]) / 2, 0)
        mesh.poly_away(rings[0], cloth, middle)
        mesh.poly_away(rings[-1], cloth, middle)

    half = width / 2
    loft([(0, top, 0.24 * half, 52, 0), (0, top + 55, 0.34 * half, 66, 0),
          (0, top + 105, 0.72 * half, 76, 0), (0, top + 165, 0.90 * half, 84, 0.01),
          (0, top + 0.35 * length, 0.80 * half, 88, 0.05),
          (0, top + 0.7 * length, 0.84 * half, 92, 0.10),
          (0, top + length, 0.90 * half, 98, 0.15)])
    for side in (-1, 1):
        loft([(side * 0.80 * half, top + 120, 0.16 * half, 60, 0),
              (side * 0.95 * half, top + 190, 0.20 * half, 70, 0),
              (side * 1.06 * half, top + 0.4 * length, 0.17 * half, 58, 0.05),
              (side * 1.10 * half, top + 0.8 * length, 0.14 * half, 50, 0.07)], n=12)
    hook = [at(0, top + 10, 0), at(0, rail + 60, 0), at(0, rail - 20, 34)]
    for a, b in zip(hook, hook[1:]):
        mesh.tube(a, b, 9, wire, segments=6, caps=True)


def drape(mesh, o, floor, use):
    """A hanging curtain (ROOM1070's doorway): cloth pleated in `folds`
    soft folds across the long side of `box`, hanging from `top` to `bottom`
    (default the floor) within the box's short side, `thickness` thick, one
    closed solid. `gather = {at, to, side}` draws the cloth in toward
    `side` ("min" / "max" of the long axis) to the fraction `to` of its
    width at the height fraction `at` (0 top, 1 bottom), as a tie-back
    does, the hem falling free below it."""
    x0, z0, x1, z1 = o["box"]
    along_x = (x1 - x0) >= (z1 - z0)
    a0, a1, d0, d1 = (x0, x1, z0, z1) if along_x else (z0, z1, x0, x1)
    top, bottom = o["top"], o.get("bottom", floor)
    cloth = use(o.get("material", "velvet"))
    folds, depth = o.get("folds", 6), (d1 - d0)
    thick = min(o.get("thickness", 24), depth / 4)
    g = o.get("gather")
    nu, nv = folds * 6, 12

    def width_at(v):
        if not g:
            return 0.0, 1.0
        t = 1.0 - (1.0 - g["to"]) * math.exp(-((v - g["at"]) / 0.22) ** 2) if v < g["at"] else \
            g["to"] + (1.0 - g["to"]) * min(1.0, (v - g["at"]) / 0.6) * 0.5
        return (0.0, t) if g.get("side", "min") == "min" else (1.0 - t, 1.0)

    def P(i, j, face):
        u, v = i / nu, j / nv
        lo, hi = width_at(v)
        a = a0 + (lo + (hi - lo) * u) * (a1 - a0)
        amp = (depth / 2 - thick) * (0.55 + 0.45 * (1.0 - (hi - lo)))
        d = (d0 + d1) / 2 + amp * math.sin(2 * math.pi * folds * u) + face * thick / 2
        y = top + (bottom - top) * v
        return (a, y, d) if along_x else (d, y, a)
    centre = ((a0 + a1) / 2, (top + bottom) / 2, (d0 + d1) / 2) if along_x else ((d0 + d1) / 2, (top + bottom) / 2, (a0 + a1) / 2)
    for i in range(nu):
        for j in range(nv):
            for face in (-1, 1):
                q = [P(i, j, face), P(i + 1, j, face), P(i + 1, j + 1, face), P(i, j + 1, face)]
                mesh.poly_away(q, cloth, P(i + 0.5, j + 0.5, -face))   # facing away from the other face
    # The edges: top, hem and both sides, joining the two faces.
    for i in range(nu):
        for j, out in ((0, -1), (nv, 1)):
            q = [P(i, j, -1), P(i + 1, j, -1), P(i + 1, j, 1), P(i, j, 1)]
            inner = P(i + 0.5, j - out * 0.5, 0)
            mesh.poly_away(q, cloth, inner)
    for j in range(nv):
        for i, out in ((0, -1), (nu, 1)):
            q = [P(i, j, -1), P(i, j + 1, -1), P(i, j + 1, 1), P(i, j, 1)]
            inner = P(i - out * 0.5, j + 0.5, 0)
            mesh.poly_away(q, cloth, inner)


def bust(mesh, o, floor, use):
    """A classical portrait bust (ROOM1070's storeroom): a round turned
    socle, the chest cut off in a curve at the shoulders, neck and head,
    `height` tall from `base` (default the floor). With `pedestal` (a
    radius) it stands on a round column from the floor to `pedestal_top`.
    `facing` turns the face ("east", ...)."""
    x, z = o["at"]
    stone = use(o.get("material", "porcelain"))
    base = floor
    if o.get("pedestal"):
        r, top = o["pedestal"], o["pedestal_top"]
        h = floor - top
        mesh.lathe(x, z, [(r * 1.25, floor), (r * 1.25, floor - h * 0.05), (r * 0.95, floor - h * 0.09), (r * 0.8, floor - h * 0.15),
                          (r * 0.7, floor - h * 0.85), (r * 0.85, floor - h * 0.9), (r * 1.15, floor - h * 0.95), (r * 1.15, top)],
                   stone, segments=24)
        base = top
    base = o.get("base", base)
    k = o.get("height", 700) / 700.0
    f = {"west": (-1, 0), "east": (1, 0), "north": (0, 1), "south": (0, -1)}[o.get("facing", "east")]
    side = (f[1], -f[0])
    mesh.lathe(x, z, [(110 * k, base), (110 * k, base - 25 * k), (70 * k, base - 45 * k), (60 * k, base - 90 * k),
                      (95 * k, base - 110 * k), (0, base - 112 * k)], stone, segments=20)          # socle
    # Chest and shoulders: an ellipsoid wider across than deep, its lower
    # half hidden in the socle's top.
    chest = (x, base - 230 * k, z)
    mesh.sphere(chest, 160 * k, stone, rings=10, segments=20,
                stretch=[(1.35 if abs(side[0]) > 0.5 else 0.8), 0.95, (1.35 if abs(side[1]) > 0.5 else 0.8)])
    mesh.cylinder(x, z, 58 * k, base - 470 * k, base - 330 * k, stone, segments=14)                # neck
    head = (x + f[0] * 12 * k, base - 560 * k, z + f[1] * 12 * k)
    mesh.sphere(head, 105 * k, stone, rings=10, segments=16, stretch=1.25)
    nose = (head[0] + f[0] * 100 * k, head[1] + 10 * k, head[2] + f[1] * 100 * k)
    mesh.sphere(nose, 22 * k, stone, rings=4, segments=8, stretch=1.4)


def curio(mesh, o, floor, use):
    """An open display cabinet (ROOM1070's storeroom): a dark wooden
    carcass open at `front`, `shelves` boards (heights above the floor),
    and on them a few turned ornaments: `pieces = [[shelf, along, kind], ...]`
    with along 0..1 across the cabinet and kind "vase", "goblet" or "bowl"
    (white porcelain or brass)."""
    x0, z0, x1, z1 = o["box"]
    top, bottom = o["top"], o.get("bottom", floor)
    front = o.get("front", "east")
    wood = use(o.get("material", "wood"))
    t = o.get("board", 40)
    open_x = front in ("east", "west")
    # Carcass: back, two ends, top and bottom boards (each a closed box).
    if open_x:
        bx = (x0, x0 + t) if front == "east" else (x1 - t, x1)
        mesh.box((bx[0], top, z0), (bx[1], bottom, z1), wood)
        for zz in ((z0, z0 + t), (z1 - t, z1)):
            mesh.box((x0, top, zz[0]), (x1, bottom, zz[1]), wood)
    else:
        bz = (z0, z0 + t) if front == "north" else (z1 - t, z1)
        mesh.box((x0, top, bz[0]), (x1, bottom, bz[1]), wood)
        for xx in ((x0, x0 + t), (x1 - t, x1)):
            mesh.box((xx[0], top, z0), (xx[1], bottom, z1), wood)
    mesh.box((x0, top, z0), (x1, top + t, z1), wood)
    plinth = o.get("plinth", 120)
    mesh.box((x0, bottom - plinth, z0), (x1, bottom, z1), wood)
    for h in o.get("shelves", []):
        y = bottom - h
        mesh.box((x0 + (t if open_x else 0), y - t / 2, z0 + (0 if open_x else t)),
                 (x1 - (0 if open_x else t), y + t / 2, z1 - (t if not open_x else 0)), wood)
    # Ornaments, standing on their shelves (0 is the plinth).
    porcelain, brass = use(o.get("porcelain", "porcelain")), use(o.get("brass", "brass"))
    levels = [plinth] + list(o.get("shelves", []))
    depth_mid = ((x0 + x1) / 2, None) if open_x else (None, (z0 + z1) / 2)
    for shelf, along, kind in o.get("pieces", []):
        y = bottom - levels[shelf] - (t / 2 if shelf else 0)
        if open_x:
            px, pz = (x0 + x1) / 2, z0 + t + along * (z1 - z0 - 2 * t)
        else:
            px, pz = x0 + t + along * (x1 - x0 - 2 * t), (z0 + z1) / 2
        if kind == "vase":
            mesh.lathe(px, pz, [(40, y), (75, y - 60), (90, y - 140), (55, y - 230), (35, y - 270), (55, y - 300)], porcelain, segments=16)
        elif kind == "goblet":
            mesh.lathe(px, pz, [(40, y), (40, y - 10), (10, y - 20), (8, y - 90), (45, y - 120), (55, y - 170)], brass, segments=14)
        else:
            mesh.lathe(px, pz, [(35, y), (60, y - 20), (85, y - 70), (90, y - 80)], brass, segments=16)


def spotlight(mesh, o, use):
    """A gallery spotlight (ROOM1070's): a short stem down from the
    ceiling, a yoke, and a black can aimed at `aim` (an XYZ point), its
    front a pale lens. `at` is the can's centre (XYZ), `ceiling` the
    ceiling's height."""
    x, y, z = o["at"]
    metal, lens = use(o.get("material", "iron.frame")), use(o.get("lens", "glow"))
    k = o.get("scale", 1.0)    # ROOM1170's gallery cans are larger (1.4)
    if isinstance(k, bool) or not isinstance(k, (int, float)) or not 0.3 <= k <= 3:
        raise ValueError("spotlight scale must be a number in 0.3..3")
    mesh.cylinder(x, z, 22 * k, o["ceiling"], y - 120 * k, metal, segments=8)             # stem
    mesh.cylinder(x, z, 55 * k, o["ceiling"], o["ceiling"] + 25 * k, metal, segments=12)  # ceiling rose
    d = np.array(o["aim"], float) - np.array((x, y, z), float)
    d /= np.linalg.norm(d)
    back, front = np.array((x, y, z)) - d * 140 * k, np.array((x, y, z)) + d * 160 * k
    mesh.tube(tuple(back), tuple(front), 95 * k, metal, segments=14)                      # the can
    mesh.tube(tuple(front - d * 4), tuple(front + d * 6), 82 * k, lens, segments=14)      # its lens
    mesh.tube((x, y - 120 * k, z), tuple(np.array((x, y, z)) - d * 20 * k), 18 * k, metal, segments=6)  # yoke
    if o.get("barn_doors"):
        # Four flaps hinged on the can's mouth, opened 35 degrees outward.
        side = np.cross(d, (0.0, 1.0, 0.0))
        if np.linalg.norm(side) < 1e-6:
            side = np.array((1.0, 0.0, 0.0))
        side /= np.linalg.norm(side)
        up = np.cross(side, d)
        r, flap = 95 * k, 110 * k
        for a, b in ((side, up), (-side, up), (up, side), (-up, side)):
            hinge = front + a * r
            tip = hinge + (d * math.cos(math.radians(35)) + a * math.sin(math.radians(35))) * flap
            half = b * r * 0.9
            mesh.poly([tuple(hinge - half), tuple(hinge + half), tuple(tip + half), tuple(tip - half)], metal)
            mesh.poly([tuple(tip - half), tuple(tip + half), tuple(hinge + half), tuple(hinge - half)], metal)


def hanging(mesh, side, line, out, a, b, bottom, top, o, material, use):
    """A cloth on a wall (ROOM1160's tapestry) hanging in `folds` soft waves
    up to `fold_depth` deep, flat under its rod and deepest at the hem; the
    `rod` (a material) carries it on two finials. `out` is +1 or -1, the
    side of `line` the room is on."""
    folds, depth = o["folds"], o.get("fold_depth", 60)
    nu, nv = max(12, int(folds * 8)), 6

    def P(i, j):
        u, v = i / nu, j / nv
        wave = 0.5 + 0.35 * math.sin(math.tau * folds * u + 0.7) + 0.15 * math.sin(math.tau * folds * 1.7 * u + 2.1)
        along, y, off = a + (b - a) * u, top + (bottom - top) * v, line + out * depth * wave * (0.25 + 0.75 * v)
        return (off, y, along) if side in ("west", "east") else (along, y, off)
    behind = line - out * 4000
    for i in range(nu):
        for j in range(nv):
            q = [P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)]
            m = P(i + 0.5, j + 0.5)
            mesh.poly_away(q, material, (behind, m[1], m[2]) if side in ("west", "east") else (m[0], m[1], behind))
    if o.get("rod"):
        rod, off = use(o["rod"]), line + out * (depth * 0.25 + 12)
        ends = [(off, top - 10, s) if side in ("west", "east") else (s, top - 10, off) for s in (a - 130, b + 130)]
        mesh.tube(ends[0], ends[1], 26, rod, segments=10)
        for end in ends:
            mesh.sphere(end, 48, rod, rings=6, segments=10)


def petal_chandelier(mesh, ch, use):
    """A pendant with separate, upward-curving glass petals around a dark bowl.

    ROOM1160's HD cameras show broad flower-shaped glass rather than small
    globes. Each petal is a closed, thin curved solid, so its upper, lower and
    edge faces remain visible from a free camera.
    """
    cx, cz = ch["at"]
    ceiling, gy = ch["ceiling"], ch["y"]
    radius = ch.get("radius", 520)
    count = ch.get("globes", 5)
    if (isinstance(count, bool) or not isinstance(count, int) or not 3 <= count <= 12
            or isinstance(radius, bool) or not isinstance(radius, (int, float))
            or not math.isfinite(radius) or radius <= 0):
        raise ValueError("petal chandelier needs 3..12 petals and a positive finite radius")
    iron, glass = use(ch.get("material", "iron")), use(ch.get("glass", "glow"))
    mesh.cylinder(cx, cz, 20, ceiling + 20, gy + 120, iron, segments=16)
    mesh.lathe(cx, cz, [(110, ceiling + 35), (110, ceiling + 5), (60, ceiling - 8), (0, ceiling - 9)],
               iron, segments=20)
    # Finial and deep bowl as photographed below the white glass in both views.
    mesh.lathe(cx, cz, [(0, gy + 530), (35, gy + 520), (55, gy + 420), (100, gy + 340),
                        (170, gy + 175), (175, gy + 70), (120, gy - 40), (65, gy - 180),
                        (0, gy - 181)], iron, segments=24)
    stations = tuple((t, 20 + 280 * math.sin(math.pi * t) ** 0.8,
                      70 - 435 * t + 12 * math.sin(math.pi * t))
                     for t in (0.0, 0.12, 0.25, 0.38, 0.5, 0.62, 0.75, 0.88, 1.0))
    across = (-1.0, -0.75, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0)
    for k in range(count):
        angle = ch.get("phase", 0.0) + k * math.tau / count
        radial = (math.cos(angle), math.sin(angle))
        side = (-radial[1], radial[0])
        top, bottom = [], []
        for t, half_width, rise in stations:
            band_top, band_bottom = [], []
            distance = radius * (0.24 + 1.35 * t)
            for s in across:
                x = cx + radial[0] * distance + side[0] * half_width * s
                z = cz + radial[1] * distance + side[1] * half_width * s
                y = gy + rise + 55 * s * s
                band_top.append((x, y, z))
                band_bottom.append((x, y + 24, z))
            top.append(band_top)
            bottom.append(band_bottom)
        if ch.get("ribs"):
            # Leaded glass: a stem of `ribs` under each petal and one along each edge.
            metal = use(ch["ribs"])
            for j, thick in ((0, 9), (len(across) // 2, 16), (len(across) - 1, 9)):
                polyline_tube(mesh, [(x, y + 8, z) for x, y, z in (band[j] for band in bottom)], thick, metal, segments=6)
        for i in range(len(stations) - 1):
            for j in range(len(across) - 1):
                a, b, c, d = top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]
                e, f, g, h = bottom[i][j], bottom[i + 1][j], bottom[i + 1][j + 1], bottom[i][j + 1]
                inside = tuple((a[q] + b[q] + c[q] + d[q] + e[q] + f[q] + g[q] + h[q]) / 8
                               for q in range(3))
                mesh.poly_away((a, b, c, d), glass, inside)
                mesh.poly_away((e, h, g, f), glass, inside)
            for j in (0, len(across) - 1):
                a, b = top[i][j], top[i + 1][j]
                c, d = bottom[i + 1][j], bottom[i][j]
                centre = tuple((a[q] + b[q] + c[q] + d[q]) / 4 for q in range(3))
                sign = 1 if j == 0 else -1
                inside = (centre[0] + side[0] * sign, centre[1], centre[2] + side[1] * sign)
                mesh.poly_away((a, b, c, d), glass, inside)
        for i in (0, len(stations) - 1):
            for j in range(len(across) - 1):
                a, b = top[i][j], top[i][j + 1]
                c, d = bottom[i][j + 1], bottom[i][j]
                centre = tuple((a[q] + b[q] + c[q] + d[q]) / 4 for q in range(3))
                sign = 1 if i == 0 else -1
                inside = (centre[0] + radial[0] * sign, centre[1], centre[2] + radial[1] * sign)
                mesh.poly_away((a, b, c, d), glass, inside)


def globe_chandelier(mesh, ch, use):
    """A pendant of `globes` (4) egg-shaped glass globes on curved arms
    (ROOM4030's, HD cam 0): a ceiling rose at `ceiling`, a stem down to a
    turned hub at `y`, from the hub an arm to each globe's cup at `radius`,
    every part overlapping the next so nothing floats; all closed and at
    least 16-sided."""
    cx, cz = ch["at"]
    ceiling, gy = ch["ceiling"], ch["y"]
    iron, brass, glow = use(ch.get("material", "iron")), use(ch.get("fitting", "brass")), use("glow")
    count, radius = ch.get("globes", 4), ch.get("radius", 420)
    gr = ch.get("globe_radius", 90)
    mesh.lathe(cx, cz, [(150, ceiling + 50), (150, ceiling + 10), (60, ceiling - 5), (0, ceiling - 6)][::-1], brass,
               segments=16)
    mesh.cylinder(cx, cz, 16, ceiling - 4, gy - 80, iron, segments=16)
    mesh.lathe(cx, cz, [(0, gy + 60), (55, gy + 40), (80, gy - 10), (45, gy - 70), (24, gy - 100), (0, gy - 101)], brass,
               segments=16)
    for k in range(count):
        a = 2 * math.pi * (k + 0.5) / count
        ex, ez = cx + radius * math.cos(a), cz + radius * math.sin(a)
        cup = gy + 40                                    # cups sit a little below the hub
        path = [(cx + 40 * math.cos(a), gy, cz + 40 * math.sin(a)),
                (cx + radius * 0.55 * math.cos(a), gy + 90, cz + radius * 0.55 * math.sin(a)),
                (ex, cup + 10, ez)]
        polyline_tube(mesh, path, 14, iron, segments=16)
        mesh.lathe(ex, ez, [(0, cup + 40), (40, cup + 30), (60, cup), (0, cup - 1)], brass, segments=16)
        # an egg: wider below, narrowing to a rounded top
        prof = [(0, cup + 1)] + [(gr * math.sin(math.pi * t / 10) * (1.0 + 0.15 * math.cos(math.pi * t / 10)),
                                  cup - gr * 2.3 * t / 10) for t in range(1, 10)] + [(0, cup - gr * 2.3)]
        mesh.lathe(ex, ez, prof, glow, segments=16)


def candle_chandelier(mesh, ch, use):
    """A brass candle chandelier (ROOM1080's): a chain rod from the
    ceiling, a turned baluster stem ending in a ball, `arms` S-curved arms
    rising from its foot to drip pans holding white candles with small
    flames at height `y` (the candle tops), `radius` out. With `shades`
    each pan holds an upright frosted hexagonal shade instead (ROOM2080's)."""
    cx, cz = ch["at"]
    ceiling, y, radius = ch["ceiling"], ch["y"], ch.get("radius", 260)
    n = ch.get("arms", ch.get("globes", 5))
    brass, wax, flame = use(ch.get("material", "brass")), use(ch.get("wax", "paper")), use("glow")
    pan_y = y + 160                                    # the pans, under the candles' 160
    foot = pan_y + 170                                 # where the arms leave the stem
    mesh.cylinder(cx, cz, 14, ceiling, foot - 520, brass, segments=8, caps=False)
    mesh.cylinder(cx, cz, 70, ceiling, ceiling + 40, brass, segments=16)        # ceiling rose
    mesh.lathe(cx, cz, [(0, foot + 120), (45, foot + 110), (60, foot + 60), (30, foot), (24, foot - 80), (55, foot - 170),
                        (30, foot - 260), (20, foot - 400), (40, foot - 470), (14, foot - 520)], brass, segments=16)
    for k in range(n):
        a = math.tau * (k + 0.5) / n + ch.get("phase", 0.0)
        ux, uz = math.cos(a), math.sin(a)
        path = [(cx + ux * r, yy, cz + uz * r) for r, yy in
                ((40, foot), (radius * 0.35, foot + 60), (radius * 0.75, foot + 20), (radius * 0.95, pan_y + 60), (radius, pan_y))]
        polyline_tube(mesh, path, 11, brass, segments=8)
        px, pz = cx + ux * radius, cz + uz * radius
        mesh.lathe(px, pz, [(14, pan_y + 10), (55, pan_y), (60, pan_y - 12), (20, pan_y - 14)], brass, segments=14)   # drip pan
        if ch.get("shades"):
            # A frosted hexagonal shade standing open-mouthed on the pan (ROOM2080's).
            mesh.lathe(px, pz, [(34, pan_y - 12), (62, pan_y - 60), (88, pan_y - 200), (92, pan_y - 250), (78, pan_y - 262)],
                       use(ch.get("glass", "shade")), segments=6)
            continue
        mesh.cylinder(px, pz, 16, y, pan_y - 14, wax, segments=10)                                                   # candle
        mesh.sphere((px, y - 22, pz), 9, flame, rings=4, segments=8, stretch=1.8)                                    # flame


def display_case(mesh, o, floor, use):
    """A glazed display cabinet on short bracket feet (ROOM1080's): a dark
    wooden frame of four corner posts and top/bottom rails, a glass top and
    glass front (the side away from the wall, `front`), solid ends and back,
    a shelf inside, and `skulls` (a count) on its floor and shelf, the
    collection the art shows. Its top at `top`.

    The runtime draws no transparency, so the front stays open; the top is a
    dark glass pane (`top_glass`, a material; false leaves it open) that its
    lamp stands on, as the art's dark, reflecting tops. `jars` (a count) stand
    along the back of the shelf: stoppered glass jars of coloured liquid
    (`jar`, a material)."""
    x0, z0, x1, z1 = o["box"]
    top, base = o["top"], floor
    wood, glass = use(o.get("material", "wood")), use(o.get("glass", "glass_dark.case"))
    bone = use(o.get("bone", "porcelain"))
    front = o.get("front", "north")
    foot, post, rail, t = 140, 60, 70, 20
    body_bottom = base - foot
    # Bracket feet at the four corners.
    for fx in (x0 + 10, x1 - 90):
        for fz in (z0 + 10, z1 - 90):
            mesh.box((fx, body_bottom, fz), (fx + 80, base, fz + 80), wood)
    # The frame: corner posts, top and bottom rails all round.
    for px in (x0, x1 - post):
        for pz in (z0, z1 - post):
            mesh.box((px, top, pz), (px + post, body_bottom, pz + post), wood)
    for y0, y1 in ((top, top + rail), (body_bottom - rail, body_bottom)):
        mesh.box((x0 + post, y0, z0), (x1 - post, y1, z0 + post), wood)
        mesh.box((x0 + post, y0, z1 - post), (x1 - post, y1, z1), wood)
        mesh.box((x0, y0, z0 + post), (x0 + post, y1, z1 - post), wood)
        mesh.box((x1 - post, y0, z0 + post), (x1, y1, z1 - post), wood)
    # Floor board, and the panels: glass on top and at the front, wood elsewhere.
    mesh.box((x0 + post, body_bottom - rail - t, z0 + post), (x1 - post, body_bottom - rail, z1 - post), wood)
    # The glass (top and front) is clear in the art and the runtime has no
    # transparency: the openings stay open, a thin bead round each.
    ins = 20
    sides = {"north": ((x0 + post, top + rail, z1 - ins - t), (x1 - post, body_bottom - rail, z1 - ins)),
             "south": ((x0 + post, top + rail, z0 + ins), (x1 - post, body_bottom - rail, z0 + ins + t)),
             "west": ((x0 + ins, top + rail, z0 + post), (x0 + ins + t, body_bottom - rail, z1 - post)),
             "east": ((x1 - ins - t, top + rail, z0 + post), (x1 - ins, body_bottom - rail, z1 - post))}
    for side, (lo, hi) in sides.items():
        if side != front:
            mesh.box(lo, hi, wood)
    bead = 14
    for y in (top + rail, body_bottom - rail - bead):                     # the front's beads, top and bottom
        lo, hi = sides[front]
        mesh.box((lo[0], y, lo[2]), (hi[0], y + bead, hi[2]), glass)
    shelf = (top + body_bottom) / 2
    mesh.box((x0 + post, shelf - t / 2, z0 + post), (x1 - post, shelf + t / 2, z1 - post), wood)
    if o.get("top_glass", "glass_dark.case") is not False:
        pane = use(o.get("top_glass", "glass_dark.case"))
        mesh.box((x0 + post, top + 8, z0 + post), (x1 - post, top + 20, z1 - post), pane)
    f0 = {"north": (0, 1), "south": (0, -1), "west": (-1, 0), "east": (1, 0)}[front]
    jars = o.get("jars", 0)
    if jars:
        liquid = use(o.get("jar", "glass_dark.green"))
        along_x0 = (x1 - x0) >= (z1 - z0)
        for k in range(jars):
            s_ = (k + 1) / (jars + 1)
            # Toward the back of the shelf: away from the open front.
            jx = x0 + s_ * (x1 - x0) if along_x0 else (x0 + x1) / 2 - f0[0] * 0.22 * (x1 - x0)
            jz = (z0 + z1) / 2 - f0[1] * 0.22 * (z1 - z0) if along_x0 else z0 + s_ * (z1 - z0)
            base_ = shelf - t / 2
            mesh.lathe(jx, jz, [(0, base_), (62, base_), (70, base_ - 20), (72, base_ - 170), (58, base_ - 200),
                                (30, base_ - 222), (28, base_ - 250), (38, base_ - 256), (38, base_ - 272), (0, base_ - 274)],
                       liquid, segments=16)
    # Skulls: a cranium, a face and a jaw, facing the glass.
    f = {"north": (0, 1), "south": (0, -1), "west": (-1, 0), "east": (1, 0)}[front]
    n = o.get("skulls", 2)
    along_x = (x1 - x0) >= (z1 - z0)
    for k in range(n):
        level = body_bottom - rail - t if k % 2 == 0 else shelf - t / 2
        s = (k // 2 + 1) / (n // 2 + 2) if n > 1 else 0.5
        cx = x0 + s * (x1 - x0) if along_x else (x0 + x1) / 2 + f[0] * 0.15 * (x1 - x0)
        cz = (z0 + z1) / 2 + f[1] * 0.15 * (z1 - z0) if along_x else z0 + s * (z1 - z0)
        r = o.get("skull_radius", 120)
        side = (f[1], -f[0])
        skull(mesh, (cx - f[0] * 20, level, cz - f[1] * 20), r, f, side, bone, use(o.get("socket", "soot")))


def skull(mesh, base, r, f, side, bone, hollow):
    """A human skull resting at `base` (its lowest point), `r` its cranium's
    radius, facing horizontal unit `f`, `side` across it: a long cranium, the
    brow ridge and cheekbones, eye sockets and the nasal opening sunk into the
    face (dark hollows set inside it, not dots on it), the upper teeth and a
    lower jaw. Ellipsoids only, so every part is closed."""
    bx, by, bz = base
    ax = lambda along, across, up, k=1.0: (bx + f[0] * along + side[0] * across, by - up, bz + f[1] * along + side[1] * across)
    stretch = lambda a_, c_, u_: [a_ if f[0] else c_, u_, c_ if f[0] else a_]
    mesh.sphere(ax(-0.15 * r, 0, 1.05 * r), r, bone, rings=10, segments=16, stretch=stretch(1.12, 0.86, 0.92))   # cranium
    mesh.sphere(ax(0.55 * r, 0, 0.62 * r), 0.62 * r, bone, rings=8, segments=14, stretch=stretch(0.75, 1.0, 0.95))  # face
    mesh.sphere(ax(0.72 * r, 0, 0.98 * r), 0.36 * r, bone, rings=5, segments=12, stretch=stretch(0.55, 1.9, 0.45))  # brow ridge
    for sgn in (-1, 1):
        mesh.sphere(ax(0.6 * r, sgn * 0.52 * r, 0.58 * r), 0.22 * r, bone, rings=5, segments=8, stretch=stretch(1.3, 0.8, 0.8))  # cheekbones
        mesh.sphere(ax(0.86 * r, sgn * 0.3 * r, 0.8 * r), 0.2 * r, hollow, rings=6, segments=10, stretch=stretch(0.55, 1.05, 1.0))  # eye sockets
    mesh.sphere(ax(0.98 * r, 0, 0.55 * r), 0.1 * r, hollow, rings=5, segments=8, stretch=stretch(0.5, 0.85, 1.4))              # nasal opening
    mesh.sphere(ax(0.88 * r, 0, 0.3 * r), 0.3 * r, bone, rings=4, segments=12, stretch=stretch(0.5, 1.25, 0.28))               # upper teeth
    mesh.sphere(ax(0.62 * r, 0, 0.16 * r), 0.46 * r, bone, rings=5, segments=12, stretch=stretch(0.9, 1.05, 0.38))             # lower jaw


def table_lamp(mesh, o, base, use):
    """A small table lamp (ROOM1080's cases): a round brass foot, a turned
    stem and a flared shade, its rim pleated in `pleats` soft points,
    `height` tall from `base`; a glowing bulb inside the shade. The shade
    is `shade_height` deep (230) with its top `shade_top` (0.45) of its rim's
    radius; a `stem` material other than the foot's turns the stem apart
    (ROOM20A0: a dark baluster on a brass foot), `stem_scale` (1) its girth."""
    x, z = o["at"]
    h, r = o.get("height", 500), o.get("shade_radius", 170)
    brass, shade = use(o.get("material", "brass")), use(o.get("shade", "shade"))
    k = o.get("stem_scale", 1.0)
    stem = [(18 * k, base - 50), (14 * k, base - h * 0.45), (30 * k, base - h * 0.5), (12 * k, base - h * 0.55),
            (10 * k, base - h + 150), (0, base - h + 140)]
    foot = [(80, base), (80, base - 15), (55, base - 30)]
    if "stem" in o:
        mesh.lathe(x, z, foot + [(18 * k, base - 50), (0, base - 50)], brass, segments=16)
        mesh.lathe(x, z, [(0, base - 50)] + stem, use(o["stem"]), segments=16)
    else:
        mesh.lathe(x, z, foot + stem, brass, segments=16)
    mesh.sphere((x, base - h + 210, z), 40, use("glow"), rings=4, segments=8)
    n, pleats = 24, o.get("pleats", 12)
    top_r, bottom_y, top_y = r * o.get("shade_top", 0.45), base - h + o.get("shade_height", 230), base - h

    def ring(radius, y, wave):
        pts = []
        for i in range(n):
            a = i * math.tau / n
            rr = radius * (1 + wave * math.cos(pleats * a))        # the pleats' soft points
            pts.append((x + rr * math.cos(a), y, z + rr * math.sin(a)))
        return pts
    lo, hi = ring(r, bottom_y, 0.06), ring(top_r, top_y, 0.04)
    lo_in, hi_in = ring(r - 12, bottom_y, 0.06), ring(top_r - 12, top_y, 0.04)
    for i in range(n):
        j = (i + 1) % n
        mid_out = tuple((np.array(lo[i]) + np.array(hi[j])) / 2)
        axis_pt = (x, (bottom_y + top_y) / 2, z)
        mesh.poly_away([lo[i], lo[j], hi[j], hi[i]], shade, axis_pt)                              # outside
        mesh.poly_away([lo_in[i], lo_in[j], hi_in[j], hi_in[i]], shade, mid_out)                  # inside
        mesh.poly_away([lo[i], lo[j], lo_in[j], lo_in[i]], shade, (x, bottom_y - 50, z))          # bottom rim
        mesh.poly_away([hi[i], hi[j], hi_in[j], hi_in[i]], shade, (x, top_y + 50, z))             # top rim


def twin_bell_lamp(mesh, wall_point, out_dir, use, glass="shade", metal="brass"):
    """A two-light wall lamp (ROOM2040's corridor): a dark oval backplate,
    one arm out from it that forks into two curved arms, each ending in a
    cup holding a flared frosted glass bell, mouth down. `wall_point` the
    plate's centre on the wall's line; `out_dir` the unit (dx, dz) into the
    room. All parts closed."""
    x, y, z = wall_point
    dx, dz = out_dir
    brass, bell = use(metal), use(glass)

    def P(out, up, side=0.0):
        return (x + dx * out - dz * side, y - up, z + dz * out + dx * side)
    axis_lathe(mesh, P(0, 0), (dx, 0, dz), [(48, 0), (48, 14), (36, 26), (16, 40)], brass, segments=12)
    stem = [P(30, -10), P(110, -40), P(150, -20)]
    polyline_tube(mesh, stem, 13, brass, segments=8)
    for side in (-1, 1):
        arm = [P(150, -20), P(175, -10, side * 60), P(195, 30, side * 120), P(205, 90, side * 150)]
        polyline_tube(mesh, arm, 10, brass, segments=8)
        bx, by, bz = P(205, 90, side * 150)
        mesh.lathe(bx, bz, [(14, by + 10), (34, by - 2), (40, by - 18), (16, by - 22)], brass, segments=12)   # cup
        top = by + 5                      # the bell hangs from inside the cup
        mesh.lathe(bx, bz, [(78, top + 150), (70, top + 136), (58, top + 96), (44, top + 46), (30, top + 12),
                            (18, top)], bell, segments=16)                                                       # bell, mouth down


def plate_armour(mesh, o, base, use):
    """A full suit of plate armour on a stand (ROOM2050's), built from turned
    parts so it reads round from every side: pointed sabatons, shaped
    greaves with knee cops, cuisses, a flared lamellar fauld, a waisted
    cuirass with a ridged breastplate, layered pauldrons, arms with elbow
    cops and gauntlets, a gorget and a close helmet with a visor ridge and
    plume socket. `height` is the helmet top above `base`; `facing` the
    side it looks to; `weapon` "halberd" (shaft, crescent axe, back fluke,
    spike), "lance" (a turned vamplate cone) or "none"."""
    x, z = o["at"]
    k = o.get("height", 3500) / 3500.0
    fx, fz = {"north": (0, 1), "south": (0, -1), "east": (1, 0), "west": (-1, 0)}[o.get("facing", "north")]
    sx, sz = -fz, fx
    steel, dark = use(o.get("material", "armor")), use(o.get("trim", o.get("material", "armor")))
    shaft = use(o.get("shaft", "wood"))

    def at(side, fwd, up):
        return (x + (sx * side + fx * fwd) * k, base - up * k, z + (sz * side + fz * fwd) * k)

    def limb(a, b, profile, material=steel, seg=14):
        """A turned limb plate from point a to b; profile [(radius, t)] with t 0..1 along it."""
        pa, pb = np.array(a), np.array(b)
        length = np.linalg.norm(pb - pa)
        axis_lathe(mesh, tuple(pa), tuple((pb - pa) / length), [(r * k, t * length) for r, t in profile], material, segments=seg)
    for side in (-200, 200):
        limb(at(side, -130, 70), at(side, 470, 60), [(70, 0), (88, 0.15), (80, 0.45), (52, 0.7), (18, 0.95), (6, 1)])  # sabaton
        limb(at(side, 0, 90), at(side, 0, 900), [(98, 0), (92, 0.1), (118, 0.55), (106, 0.85), (112, 1)])              # greave
        limb(at(side, 40, 860), at(side, 40, 1080), [(110, 0), (150, 0.35), (150, 0.65), (110, 1)], dark)            # knee cop
        limb(at(side, 0, 1040), at(side * 0.9, 0, 1720), [(128, 0), (150, 0.4), (160, 0.85), (150, 1)])              # cuisse
    mesh.lathe(at(0, 0, 0)[0], at(0, 0, 0)[2], [(r * k, base - u * k) for r, u in (
        (300, 1640), (340, 1700), (330, 1760), (360, 1800), (352, 1860), (378, 1900), (370, 1960), (330, 2000),   # fauld lames
        (300, 2060), (330, 2160), (372, 2300), (392, 2440), (380, 2600), (330, 2760), (250, 2860), (200, 2900))], steel, segments=24)
    limb(at(0, 150, 2120), at(0, 330, 2760), [(18, 0), (26, 0.5), (14, 1)], dark, seg=8)                           # breast ridge
    limb(at(0, 0, 2880), at(0, 0, 3020), [(205, 0), (190, 0.4), (170, 1)], dark, seg=16)                           # gorget
    for side in (-1, 1):
        for i, (r, up) in enumerate(((260, 2770), (230, 2670), (200, 2575))):                                   # pauldron lames
            mesh.sphere(at(side * (400 + 30 * i), 0, up), r * k, steel if i == 0 else dark, rings=8, segments=14,
                        stretch=[0.95, 0.55, 0.95])
        elbow = at(side * 470, 90, 2080)
        limb(at(side * 440, 0, 2650), elbow, [(108, 0), (100, 0.6), (92, 1)])                                    # upper arm
        mesh.sphere(elbow, 120 * k, dark, rings=6, segments=12)                                                  # elbow cop
        hand = at(side * 400, 300, 1850) if side > 0 else at(-430, 120, 1480)
        limb(elbow, hand, [(92, 0), (84, 0.6), (104, 0.85), (100, 1)])                                           # forearm, cuff
        mesh.sphere(hand, 115 * k, dark, rings=6, segments=12, stretch=[1.0, 0.85, 1.0])                         # gauntlet
    hx, _, hz = at(0, 0, 0)
    mesh.lathe(hx, hz, [(r * k, base - u * k) for r, u in (
        (170, 2980), (230, 3030), (255, 3150), (262, 3260), (245, 3380), (195, 3480), (110, 3540), (0, 3555))],
        steel, segments=24)                                                                                     # helmet
    limb(at(-210, 150, 3270), at(210, 150, 3270), [(40, 0), (55, 0.5), (40, 1)], dark, seg=10)                   # visor ridge
    limb(at(0, 180, 3150), at(0, 290, 3240), [(70, 0), (40, 0.7), (10, 1)], dark, seg=10)                        # visor beak
    limb(at(0, -40, 3520), at(0, -60, 3620), [(45, 0), (35, 1)], dark, seg=10)                                   # plume socket
    weapon = o.get("weapon", "halberd")
    if weapon == "none":
        return
    foot, top = at(400, 300, 0), at(400, 300, 4600 if weapon == "halberd" else 4900)
    limb(foot, top, [(38, 0), (34, 1)], shaft, seg=10)
    if weapon == "halberd":
        limb(top, at(400, 300, 5150), [(30, 0), (28, 0.2), (6, 1)], steel, seg=8)                                 # spike
        # The crescent axe on the suit's right of the shaft and a hooked fluke
        # behind, each a thin closed slab (a 2D outline extruded 30 thick).
        def slab(outline, thickness=30):
            normal = np.array((fx, 0.0, fz))
            front = [np.array(at(400 + s, 300, u)) + normal * thickness / 2 for s, u in outline]
            back = [p - normal * thickness for p in front]
            centre = tuple(np.mean(front + back, axis=0))
            mesh.poly_away([tuple(p) for p in front], steel, centre)
            mesh.poly_away([tuple(p) for p in back], steel, centre)
            for i in range(len(front)):
                j = (i + 1) % len(front)
                mesh.poly_away([tuple(front[i]), tuple(front[j]), tuple(back[j]), tuple(back[i])], steel, centre)
        blade = [(30, 3700)] + [(30 + 420 * math.sin(math.pi * t / 8) ** 0.7, 3700 + 520 * t / 8) for t in range(1, 8)] + [(30, 4220)]
        slab(blade)
        slab([(-30, 3980), (-180, 4080), (-260, 4260), (-200, 4180), (-30, 4100)])                               # back fluke
    else:
        lx, _, lz = at(400, 300, 0)
        mesh.lathe(lx, lz, [(r * k, base - u * k) for r, u in (
            (60, 1450), (240, 1520), (215, 1700), (160, 2200), (110, 2800), (70, 3400), (35, 4100), (0, 4700))],
            steel, segments=20)                                                                                  # vamplate and lance


def deer_trophy(mesh, wall_point, out_dir, use, scale=1.0, fur="rust", antler="paper", plaque="wood", antler_rise=1.0):
    """A mounted stag's head (ROOM2080's): an oval wooden shield plaque on
    the wall, the neck swelling out of it, the head turned down along a
    tilted axis to a tapering muzzle, ears and dark eyes, and two antlers:
    main beams curving up, out and back with tines branching forward, each
    tine tapering to a point. `wall_point` is the plaque's centre on the
    wall line; `out_dir` the unit (dx, dz) into the room. `antler_rise`
    scales the antlers' height above the burr (under a low ceiling they sweep
    out and forward instead of up)."""
    x, y, z = wall_point
    dx, dz = out_dir
    k = scale
    sx, sz = -dz, dx                                       # along the wall
    fur_m, bone, wood = use(fur), use(antler), use(plaque)

    def P(out, up, side=0.0):
        return np.array((x + (dx * out + sx * side) * k, y - up * k, z + (dz * out + sz * side) * k))

    def A(out, up, side=0.0):
        """An antler point: its rise above the burr (up 120) scaled by antler_rise."""
        return P(out, 120 + (up - 120) * antler_rise, side)
    flat = [0.12 if abs(dx) > 0.5 else 1.0, 1.35, 0.12 if abs(dz) > 0.5 else 1.0]
    mesh.sphere(tuple(P(30, 0)), 260 * k, wood, rings=10, segments=20, stretch=flat)              # shield plaque
    neck_axis = P(1, -0.35) - P(0, 0); neck_axis /= np.linalg.norm(neck_axis)
    axis_lathe(mesh, tuple(P(40, 40)), tuple(neck_axis), [(150 * k, 0), (175 * k, 90 * k), (160 * k, 230 * k),
                                                          (130 * k, 330 * k)], fur_m, segments=16)  # neck
    head_from = P(250, -60)
    head_axis = P(1, -0.55) - P(0, 0); head_axis /= np.linalg.norm(head_axis)
    side_axis = np.array((sx, 0.0, sz))
    up_axis = np.cross(side_axis, head_axis); up_axis /= np.linalg.norm(up_axis)
    if up_axis[1] > 0:                                     # -Y is up: the head's top faces up
        up_axis = -up_axis

    def H(along, up=0.0, side=0.0):
        """A point on the head's frame: `along` its axis from the poll, `up` and `side` off it."""
        return head_from + (head_axis * along + up_axis * up + side_axis * side) * k

    def lump(centre, r_along, r_side, r_up, material, rings=8, segments=14):
        # An ellipsoid in the head's frame, approximated by an axis-aligned one:
        # sphere stretch is world-aligned, so each world axis takes the largest
        # radius projected onto it (the head is tilted ~37 degrees, close enough).
        stretch = [max(abs(head_axis[i]) * r_along, abs(side_axis[i]) * r_side, abs(up_axis[i]) * r_up) for i in range(3)]
        base = max(stretch)
        mesh.sphere(tuple(centre), base * k, material, rings=rings, segments=segments,
                    stretch=[v / base for v in stretch])
    # One smooth head: a rounded profile turned along the head's axis, from
    # the broad poll through the cheeks to a blunt muzzle (no stacked balls).
    axis_lathe(mesh, tuple(H(-40)), tuple(head_axis), [(0, 0), (105 * k, 22 * k), (148 * k, 95 * k), (152 * k, 170 * k),
                                                       (130 * k, 255 * k), (106 * k, 345 * k), (92 * k, 420 * k),
                                                       (84 * k, 470 * k), (66 * k, 508 * k), (0, 525 * k)], fur_m, segments=22)
    lump(H(470, -18), 42, 56, 40, use("soot"), rings=6, segments=12)       # the dark moist nose, on the muzzle's tip
    lump(H(300, -70), 140, 62, 34, fur_m, rings=6, segments=14)            # the jaw's underline
    for sd in (-1, 1):
        lump(H(120, 50, sd * 92), 60, 40, 34, fur_m, rings=6, segments=12)  # brow ridge over each eye
        lump(H(215, -20, sd * 78), 90, 34, 46, fur_m, rings=6, segments=12) # cheek
    for side in (-1, 1):
        mesh.sphere(tuple(H(160, 18, side * 118)), 22 * k, use("soot"), rings=5, segments=8)   # eye, sunk in the face
        ear_base = H(-10, 100, side * 140)
        ear_tip = H(-120, 260, side * 300)
        axis = ear_tip - ear_base; axis /= np.linalg.norm(axis)
        axis_lathe(mesh, tuple(ear_base), tuple(axis), [(0, 0), (40 * k, 30 * k), (62 * k, 110 * k), (48 * k, 190 * k),
                                                        (0, 250 * k)], fur_m, segments=10)    # ear: a leaf turned out
        # The main beam and its tines; radii taper along it.
        beam = [A(230, 120, side * 70), A(340, 360, side * 250), A(470, 650, side * 400), A(560, 960, side * 470),
                A(560, 1260, side * 430)]
        for i, (a, b) in enumerate(zip(beam, beam[1:])):
            r = (52 - 8 * i) * k                       # thick at the burr, as the art's beams
            mesh.tube(tuple(a), tuple(b), r, bone, segments=12)
            mesh.sphere(tuple(b), r, bone, rings=6, segments=12)
        mesh.sphere(tuple(beam[0]), 60 * k, bone, rings=6, segments=12)                          # burr
        for base, tip in ((1, A(640, 470, side * 230)), (2, A(760, 820, side * 360)), (3, A(800, 1150, side * 420)),
                          (4, A(700, 1480, side * 380))):
            root = beam[base]
            mid = (root + tip) / 2 + np.array((0.0, -40.0 * k, 0.0))
            mesh.tube(tuple(root), tuple(mid), 30 * k, bone, segments=10)
            mesh.sphere(tuple(mid), 30 * k, bone, rings=5, segments=10)
            axis = tip - mid
            length = float(np.linalg.norm(axis))
            axis_lathe(mesh, tuple(mid), tuple(axis / length), [(30 * k, 0), (20 * k, length * 0.6), (0, length)], bone,
                       segments=10)


def wooden_bed(mesh, o, floor, use):
    """A dark wooden single bed (ROOM2090's): a panelled headboard with a
    shallow arched crest, a low footboard whose ends round off into the
    side rails, side rails with a moulded band, short turned feet, a
    mattress, a loose sheet hanging `sheet` down the sides and foot, a
    pale pillow at the head. `head` is the side the headboard stands on."""
    frame = Frame(o["box"], o.get("head", "south"))
    L, W = frame.length, frame.width
    wood, linen = use(o.get("frame", "wood")), use(o.get("material", "linen"))
    pillow = use(o.get("pillow", o.get("material", "linen")))
    top = o.get("top", -620)
    rail_top, rail_bottom = top + 330, floor - 140    # low rails: the sheet hangs over the mattress above them
    t = 60
    # Side rails, end rails, feet.
    for w0, w1 in ((0, t), (W - t, W)):
        frame.box(mesh, t, L - t, rail_top, rail_bottom, w0, w1, wood)
        frame.box(mesh, t, L - t, rail_top + 40, rail_top + 70, w0 - 12 if w0 == 0 else w0, w1 + 12 if w1 == W else w1, wood)
    for u, (fx_, fz_) in ((t / 2, (0, 0)), (L - t / 2, (0, 0))):
        for w in (t / 2, W - t / 2):
            px, _, pz = frame.at(u, 0, w)
            mesh.lathe(px, pz, [(40, floor), (48, floor - 40), (34, floor - 90), (40, rail_bottom)], wood, segments=12)
    # Footboard (u near 0) and headboard (u near L): boards with arched crests.
    def board(u0, u1, height, crest):
        steps = 12
        outline = [(0.0, 0.0), (W, 0.0)] + [(W * k / steps, height + crest * math.sin(math.pi * k / steps))
                                             for k in range(steps, -1, -1)]
        origin = frame.at(u0, floor, 0)
        ew = np.array(frame.ew, float)
        prism(mesh, outline, origin, tuple(ew), (0.0, -1.0, 0.0), u1 - u0, wood)
    board(0, t + 10, floor - (top - 260), 80)
    board(L - t - 10, L, floor - o.get("headboard", -1250), 140)
    # Mattress, sheet and pillow.
    soft_box(mesh, frame, t + 10, L - t - 10, top, rail_top, t + 10, W - t - 10, 50, linen)
    if o.get("sheet"):
        bed_sheet(mesh, frame, t + 10, L - t - 30, t + 10, W - t - 10, top - 4, min(o["sheet"], 300),
                  use(o.get("sheet_material", o.get("material", "linen"))), fold=o.get("sheet_fold", 30))
    cushion(mesh, frame, L - t - 560, L - t - 40, W * 0.15, W * 0.85, top + 5, 160, pillow, puff=0.5)


def garden_gate(mesh, o, floor, use):
    """A pair of wooden garden gates under one arch (ROOM3000's, to the
    water gate path): in the wall `wall` across `span` [a, b] at wall
    coordinate `plane`, from `bottom` (the floor) up to `shoulder` at the
    outer stiles and `crown` at the meeting stiles, the top rail an
    elliptical arch over both leaves. Each leaf: an outer and a meeting
    stile, a bottom rail and a mid rail at `mid` of the height, round rods
    (`rods` per leaf) from the mid rail up into the arch, and louvred slats
    (`slats` per leaf) tilted between the bottom and mid rails. `thickness`
    across the wall; every part closed."""
    side = o["wall"]
    a, b = o["span"]
    plane = o["plane"]
    bottom = o.get("bottom", floor)
    shoulder, crown = o["shoulder"], o["crown"]
    t = o.get("thickness", 80)
    wood = use(o.get("material", "wood"))
    along_x = side in ("north", "south")

    def at(u, y, w):
        return (u, y, w) if along_x else (w, y, u)
    w0, w1 = plane - t / 2, plane + t / 2
    c, half = (a + b) / 2, (b - a) / 2

    def arch(u):
        s = min(1.0, abs(u - c) / half)
        return shoulder - (shoulder - crown) * math.sqrt(max(0.0, 1 - s * s))

    def block(u0, u1, y0, y1, d0=w0, d1=w1):
        p, q = at(u0, y0, d0), at(u1, y1, d1)
        mesh.box(tuple(min(m, n) for m, n in zip(p, q)), tuple(max(m, n) for m, n in zip(p, q)), wood)
    stile, meet, rail = o.get("stile", 90), o.get("meeting", 70), o.get("rail", 90)
    mid = bottom + (shoulder - bottom) * o.get("mid", 0.5)
    # The arched top rail: a flat bar `rail` deep following the arch, in segments.
    n = 24
    us = [a + (b - a) * k / n for k in range(n + 1)]
    for u0, u1 in zip(us, us[1:]):
        top0, top1 = arch(u0), arch(u1)
        quad = [(u0, top0), (u1, top1), (u1, top1 + rail), (u0, top0 + rail)]
        front = [at(u, y, w0) for u, y in quad]
        back = [at(u, y, w1) for u, y in quad]
        inside = at((u0 + u1) / 2, (top0 + top1) / 2 + rail / 2, plane)
        mesh.poly_away(front, wood, inside)
        mesh.poly_away(back, wood, inside)
        for (p, q) in ((0, 1), (2, 3)):
            mesh.poly_away([front[p], front[q], back[q], back[p]], wood, inside)
    for u, y in ((a, arch(a)), (b, arch(b))):
        mesh.poly_away([at(u, y, w0), at(u, y + rail, w0), at(u, y + rail, w1), at(u, y, w1)], wood,
                       at(c, y + rail / 2, plane))
    for lo, hi, outer_u in ((a, c, a), (c, b, b)):
        inner_u = c
        o0, o1 = (lo, lo + stile) if outer_u == lo else (hi - stile, hi)
        m0, m1 = (hi - meet / 2, hi) if outer_u == lo else (lo, lo + meet / 2)
        block(o0, o1, arch(outer_u) + rail * 0.5, bottom)                      # outer stile
        block(m0, m1, crown + rail * 0.5, bottom)                              # meeting stile
        r0, r1 = (o1, m0)
        block(r0, r1, bottom - rail, bottom)                                    # bottom rail
        block(r0, r1, mid - rail / 2, mid + rail / 2)                           # mid rail
        rods = o.get("rods", 5)
        for k in range(rods):
            u = r0 + (r1 - r0) * (k + 0.5) / rods
            x, _, z = at(u, 0, plane)
            mesh.cylinder(x, z, o.get("rod_radius", 14), arch(u) + rail * 0.5, mid - rail / 2, wood, segments=8)
        slats = o.get("slats", 5)
        span_y = (bottom - rail) - (mid + rail / 2)
        for k in range(slats):
            y0 = (mid + rail / 2) + span_y * (k + 0.15) / slats
            h = span_y / slats * 0.85
            # a louvre: its top edge set back, its bottom edge forward
            tilt = t * 0.35
            for u_lo, u_hi in ((r0, r1),):
                corners = [(y0, plane - tilt), (y0, plane - tilt + 22), (y0 + h, plane + tilt + 22), (y0 + h, plane + tilt)]
                face0 = [at(u_lo, y, w) for y, w in corners]
                face1 = [at(u_hi, y, w) for y, w in corners]
                inside = at((u_lo + u_hi) / 2, y0 + h / 2, plane + 11)
                mesh.poly_away(face0, wood, inside)
                mesh.poly_away(face1, wood, inside)
                for i in range(4):
                    j = (i + 1) % 4
                    mesh.poly_away([face0[i], face0[j], face1[j], face1[i]], wood, inside)


def wire_fence(mesh, o, floor, use):
    """A security fence along the tops of garden walls (ROOM3000's): round
    posts at most `spacing` apart standing `height` above `top` along the
    polyline `path` [[x, z], ...], a post at every corner, and `strands`
    taut wires strung post to post, evenly spaced from a quarter of the
    height up to the post tops."""
    path = [tuple(map(float, p)) for p in o["path"]]
    if len(path) < 2:
        raise ValueError("wire_fence path needs at least two points")
    top, height = o["top"], o.get("height", 700)
    spacing = o.get("spacing", 1200)
    post_r, wire_r = o.get("post_radius", 18), o.get("wire_radius", 5)
    metal = use(o.get("material", "iron"))
    posts = [path[0]]
    for (x0, z0), (x1, z1) in zip(path, path[1:]):
        n = max(1, math.ceil(math.hypot(x1 - x0, z1 - z0) / spacing))
        posts += [(x0 + (x1 - x0) * k / n, z0 + (z1 - z0) * k / n) for k in range(1, n + 1)]
    for x, z in posts:
        mesh.cylinder(x, z, post_r, top - height, top, metal, segments=8)
    strands = o.get("strands", 3)
    for k in range(strands):
        y = top - height * (0.25 + 0.75 * (k + 1) / strands) + wire_r * 2
        for (x0, z0), (x1, z1) in zip(posts, posts[1:]):
            mesh.tube((x0, y, z0), (x1, y, z1), wire_r, metal, segments=6)


def post_fence(mesh, o, floor, use):
    """A post-and-rail garden fence (ROOM3010's): square posts at most `every`
    apart along the polyline `path` [[x, z], ...] (axis-aligned legs), a post
    at every corner, the `rails` [[top above base, depth], ...] (default one
    top rail) running post to post, and optional square `pickets` that far
    apart standing between the lowest rail and the top one. `base` is the
    ground it stands on (default the floor); `post_material` sets the posts
    apart from the rails."""
    path = [tuple(map(float, p)) for p in o["path"]]
    if len(path) < 2:
        raise ValueError("post_fence path needs at least two points")
    for (x0, z0), (x1, z1) in zip(path, path[1:]):
        if x0 != x1 and z0 != z1:
            raise ValueError("post_fence legs must run along x or z")
    base = o.get("base", floor)
    height = o.get("height", 1100)
    post, every = o.get("post", 140) / 2, o.get("every", 1800)
    rail_w = o.get("rail_width", 80) / 2
    rails = o.get("rails", [[height, 90]])
    wood = use(o.get("material", "wood"))
    post_mat = use(o["post_material"]) if o.get("post_material") else wood
    posts = [path[0]]
    for (x0, z0), (x1, z1) in zip(path, path[1:]):
        n = max(1, math.ceil(math.hypot(x1 - x0, z1 - z0) / every))
        posts += [(x0 + (x1 - x0) * k / n, z0 + (z1 - z0) * k / n) for k in range(1, n + 1)]
    top = base - height - o.get("post_top", 0)
    # On the floor the ground closes the posts; raised (a wall-top railing)
    # they are closed below too.
    feet = ("bottom",) if base == floor else ()
    for x, z in posts:
        mesh.box((x - post, top, z - post), (x + post, base, z + post), post_mat, omit=feet)

    def bar(a, b, y0, y1, half):
        """A closed bar from post a to post b between heights y0 (top) and y1."""
        (xa, za), (xb, zb) = a, b
        if za == zb:
            xa, xb = sorted((xa, xb))
            mesh.box((xa + post, y0, za - half), (xb - post, y1, za + half), wood)
        else:
            za, zb = sorted((za, zb))
            mesh.box((xa - half, y0, za + post), (xa + half, y1, zb - post), wood)

    for above, depth in rails:
        for a, b in zip(posts, posts[1:]):
            bar(a, b, base - above, base - above + depth, rail_w)
    spacing = o.get("pickets", 0)
    if spacing:
        half = o.get("picket", 40) / 2
        upper = base - max(r[0] for r in rails) + next(r[1] for r in rails if r[0] == max(q[0] for q in rails))
        lower = base - min(r[0] for r in rails) if len(rails) > 1 else base - o.get("picket_base", 120)
        for (xa, za), (xb, zb) in zip(posts, posts[1:]):
            length = math.hypot(xb - xa, zb - za)
            n = int((length - 2 * post) // spacing)
            for k in range(1, n + 1):
                f = k / (n + 1)
                x, z = xa + (xb - xa) * f, za + (zb - za) * f
                mesh.box((x - half, upper, z - half), (x + half, lower, z + half), wood)


def fronted_box(mesh, o, floor, use):
    """A carcass with a grid of doors or drawers on its `front` side: steel
    lockers, a fridge, kitchen counters, wall cabinets (ROOM71C0's).

    `cols` equal columns (or a list of relative widths) by `rows` relative
    heights from the top; dark gaps show between the leaves. `handles` is
    "bar" (an upright bow handle where a pair of leaves meets), "pull" (a
    level one near the leaf's top), "latch" (a small plate) or absent.
    `louvres` cuts that many slots near each leaf's top. `worktop` lays a
    slab of that thickness over the carcass, `basin = [w0, w1]` sinks a
    basin in it (fractions of the width). `omit` names carcass faces hidden
    by a wall."""
    frame = Frame(o["box"], o["front"])
    L, W = frame.length, frame.width
    top, bottom = o["top"], o.get("bottom", floor)
    body = use(o.get("material", "steel"))
    leaf = use(o.get("leaf_material", o.get("material", "steel")))
    dark = use(o.get("gap_material", "iron"))
    metal = use(o.get("handle_material", "iron"))
    omit = tuple(o.get("omit", ("bottom",)))
    front, back = frame.side("front"), frame.side("back")
    slab = o.get("worktop", 0)
    basin = o.get("basin")
    inner = top + slab
    if slab:
        over = o.get("overhang", 35)
        stone = use(o.get("worktop_material", o.get("material", "steel")))
        if basin:
            w0, w1 = W * basin[0], W * basin[1]
            u0, u1 = L * 0.18, L * 0.80
            deep = top + o.get("basin_depth", 280)
            for a, b, c, d in ((0, u0, 0, W), (u1, L + over, 0, W), (u0, u1, 0, w0), (u0, u1, w1, W)):
                frame.box(mesh, a, b, top, inner, c, d, stone, omit=tuple(f for f in omit if f != "bottom"))
            for a, b, c, d in ((u0 - 12, u0, w0, w1), (u1, u1 + 12, w0, w1), (u0, u1, w0 - 12, w0), (u0, u1, w1, w1 + 12)):
                frame.box(mesh, a, b, inner, deep, c, d, stone, omit=("top",))
            frame.box(mesh, u0 - 12, u1 + 12, deep, deep + 12, w0 - 12, w1 + 12, stone)
        else:
            frame.box(mesh, 0, L + over, top, inner, 0, W, stone, omit=tuple(f for f in omit if f != "bottom"))
    depth, gap = o.get("leaf_depth", 28), o.get("gap", 14)
    plinth = o.get("plinth", 0)
    hidden = omit + (front,) + (("top",) if slab else ())
    frame.box(mesh, 0, L - depth, inner, bottom - plinth, 0, W, body, omit=hidden)
    if plinth:
        frame.box(mesh, 0, L - depth - 60, bottom - plinth, bottom, 0, W, dark, omit=("top", "bottom", back))
    frame.box(mesh, L - depth - 6, L - depth, inner, bottom - plinth, 0, W, dark, omit=("top", "bottom", back))
    cols = o.get("cols", 1)
    widths = [1.0] * cols if isinstance(cols, int) else [float(c) for c in cols]
    heights = [float(r) for r in o.get("rows", [1])]
    rim = o.get("rim", gap)
    style, louvres = o.get("handles"), o.get("louvres", 0)
    y = inner + rim
    span_y, span_w = bottom - plinth - rim - y, W - 2 * rim
    for r, h in enumerate(heights):
        y1 = y + span_y * h / sum(heights)
        w = rim
        for c, share in enumerate(widths):
            w1 = w + span_w * share / sum(widths)
            a0, a1, b0, b1 = w + gap / 2, w1 - gap / 2, y + gap / 2, y1 - gap / 2
            frame.box(mesh, L - depth, L, b0, b1, a0, a1, leaf, omit=(back,))
            for k in range(louvres):
                s = b0 + (b1 - b0) * 0.10 + k * 62
                frame.box(mesh, L, L + 9, s, s + 16, a0 + (a1 - a0) * 0.27, a1 - (a1 - a0) * 0.27, dark, omit=(back,))
            if style == "bar":
                size = min(o.get("handle_length", 420), (b1 - b0) * 0.6)
                mid = {"top": b0 + size * 0.75, "bottom": b1 - size * 0.75}.get(o.get("handle_at"), (b0 + b1) / 2)
                at = a1 - 75 if c % 2 == 0 and c + 1 < len(widths) else a0 + 45
                frame.box(mesh, L + 34, L + 54, mid - size / 2, mid + size / 2, at, at + 30, metal)
                for e in (mid - size / 2 + 14, mid + size / 2 - 40):
                    frame.box(mesh, L, L + 34, e, e + 26, at + 4, at + 26, metal, omit=(back,))
            elif style == "pull":
                size = min(o.get("handle_length", 300), (a1 - a0) * 0.6)
                mid, at = (a0 + a1) / 2, b0 + min(110, (b1 - b0) * 0.35)
                frame.box(mesh, L + 30, L + 50, at, at + 26, mid - size / 2, mid + size / 2, metal)
                for e in (mid - size / 2 + 8, mid + size / 2 - 32):
                    frame.box(mesh, L, L + 30, at + 3, at + 23, e, e + 24, metal, omit=(back,))
            elif style == "latch":
                at = a0 + 55 if c % 2 == 0 else a0 + 55
                mid = (b0 + b1) / 2
                frame.box(mesh, L, L + 16, mid - 90, mid + 90, at, at + 90, metal, omit=(back,))
            w = w1
        y = y1


def frame_table(mesh, o, floor, use):
    """A light work table on square tube legs at its corners, with a rail
    round the legs or a lower `shelf` at that height."""
    x0, z0, x1, z1 = o["box"]
    top, thick, leg = o["top"], o.get("thickness", 45), o.get("leg", 60)
    mat, legs = use(o.get("material", "steel")), use(o.get("leg_material", o.get("material", "steel")))
    mesh.box((x0, top, z0), (x1, top + thick, z1), mat)
    a, b, c, d = x0 + 15, x1 - 15 - leg, z0 + 15, z1 - 15 - leg
    for x in (a, b):
        for z in (c, d):
            mesh.box((x, top + thick, z), (x + leg, floor, z + leg), legs, omit=("bottom", "top"))
    shelf = o.get("shelf")
    if shelf is not None:
        mesh.box((a + leg, shelf, c), (b, shelf + 30, d + leg), legs)
        return
    y = floor - (floor - top) * 0.22
    for z in (c, d):
        mesh.box((a + leg, y - 40, z + 10), (b, y, z + leg - 10), legs, omit=("east", "west"))
    for x in (a, b):
        mesh.box((x + 10, y - 40, c + leg), (x + leg - 10, y, d), legs, omit=("north", "south"))


def range_hood(mesh, o, floor, use):
    """An extractor hood on a wall: a lipped skirt under a canopy that
    slopes back to its `flue` depth at `top`."""
    frame = Frame(o["box"], o["front"])
    L, W = frame.length, frame.width
    top, bottom, lip = o["top"], o["bottom"], o.get("lip", 170)
    flue = o.get("flue", L * 0.45)
    mat, dark = use(o.get("material", "steel")), use("iron")
    frame.box(mesh, 0, L, bottom - lip, bottom, 0, W, mat, omit=("top", "bottom", frame.side("back")))
    frame.box(mesh, 30, L - 30, bottom - 60, bottom - 50, 30, W - 30, dark)
    outline = [(0, 0), (L, 0), (flue, bottom - lip - top), (0, bottom - lip - top)]
    prism(mesh, outline, frame.at(0, bottom - lip, 0 if np.cross(frame.eu, (0, -1, 0)) @ frame.ew < 0 else W),
          frame.eu, (0, -1, 0), W, mat)


def leaning_pallet(mesh, o, floor, use):
    """A slatted pallet standing against a wall (`box` its footprint)."""
    frame = Frame(o["box"], o["front"])
    L, W = frame.length, frame.width
    top, mat = o["top"], use(o.get("material", "crate"))
    n = o.get("slats", 4)
    if o.get("upright"):
        s = W / (n * 1.45)
        for k in range(n):
            w = k * (W - s) / (n - 1)
            frame.box(mesh, L * 0.6, L, top, floor, w, w + s, mat)
        for y in (0.12, 0.5, 0.88):
            h = floor - (floor - top) * y
            frame.box(mesh, 0, L * 0.6, h - 60, h + 60, 0, W, mat)
        return
    s = (floor - top) / (n * 1.45)
    for k in range(n):
        y = top + k * (floor - top - s) / (n - 1)
        frame.box(mesh, L * 0.6, L, y, y + s, 0, W, mat)
    for w in (0.02, 0.45, 0.88):
        frame.box(mesh, 0, L * 0.6, top, floor, W * w, W * (w + 0.1), mat)
