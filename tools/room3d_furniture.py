"""Furniture with real silhouettes for room readings (`style` variants of the
reading's object kinds, and small things such as bottles).

Every builder takes the reading's Mesh, the object's table `o`, the floor
height and `use(material) -> name` (the builder's palette hook). Room y runs
down: tops are more negative than bottoms.
"""
import math

import numpy as np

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


def cushion(mesh, frame, u0, u1, w0, w1, bottom, height, material, n=8, puff=0.35):
    """A pillow: a flat underside and a top that swells from its seams
    (height 0 all round the edge) to `height` in the middle."""
    def top(i, j):
        s, t = i / n, j / n
        f = (math.sin(math.pi * s) * math.sin(math.pi * t)) ** puff
        return frame.at(u0 + s * (u1 - u0), bottom - height * f, w0 + t * (w1 - w0))
    inside = frame.at((u0 + u1) / 2, bottom + 1, (w0 + w1) / 2)
    for i in range(n):
        for j in range(n):
            mesh.poly_away([top(i, j), top(i + 1, j), top(i + 1, j + 1), top(i, j + 1)], material, inside)
    rim = [top(i, 0) for i in range(n)] + [top(n, j) for j in range(n)] + \
          [top(i, n) for i in range(n, 0, -1)] + [top(0, j) for j in range(n, 0, -1)]
    mesh.poly_away(rim, material, frame.at((u0 + u1) / 2, bottom - height / 2, (w0 + w1) / 2))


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
    cushion(mesh, frame, L - inset - 580, L - inset - 60, W * 0.18, W * 0.82, top + 5, 190, pillow)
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


def splat_chair(mesh, o, floor, use):
    """A plain wooden side chair: square legs, a seat board, back posts
    rising from the back legs and a wide back board with a curved top and
    rounded ears (ROOM1000's desk chair), low side stretchers."""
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
    prism(mesh, outline, origin, tuple(frame.ew), (0, -1, 0), 30, wood)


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


def typewriter(mesh, x, z, top, use, facing="south"):
    """A black office typewriter on a table top at height `top`, keys toward
    `facing`: a sloped key bed with four rows of round keys, the body and
    carriage, the platen with its knobs and a sheet of paper."""
    frame = Frame((x - 300, z - 260, x + 300, z + 260) if facing in ("north", "south")
                  else (x - 260, z - 300, x + 260, z + 300), facing)
    enamel, paper, iron = use("enamel"), use("paper"), use("iron")
    keycap = paper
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
    neck and a lid, round from every side."""
    x, z = o["at"]
    bottom = o.get("bottom", floor)
    r = o.get("radius", 100)
    h = bottom - o.get("top", bottom - 3 * r)
    neck = o.get("neck", 0.55)
    glass, lid = use(o.get("material", "glass_dark")), use(o.get("lid", "iron"))
    body = h * 0.72
    profile = [(r * 0.94, bottom), (r, bottom - 12), (r, bottom - body),
               (r * 0.85, bottom - body - h * 0.06), (r * neck, bottom - h * 0.86)]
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


def bell_lamp(mesh, wall_point, out_dir, use, glass="shade.bell", metal="brass", arm="iron"):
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
    profile = [(150, y), (140, y - 40), (110, y - 130), (85, y - 220), (60, y - 300), (25, y - 330), (25, y - 380)]
    mesh.lathe(cx, cz, profile, bell, segments=16)   # closed: the mouth is a disc of lit glass
    mesh.tube((cx, y - 380, cz), P(300, 470), 12, iron, segments=6)
