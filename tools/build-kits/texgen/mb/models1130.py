"""models1130.py OUTDIR : ROOM1130 (bathroom) fixtures as closed library meshes, authored in
room coordinates (x, up = -room y, z) from measurements on the HD art (mansion-b, 2026-10-25):
  tub      clawfoot roll-top bath: rim stadium centre (5530, 7050), 2800 x 1400, rim top 950
           (cam1 rim fitted at -950); feet at x 4630/6430, z 6700/7400 (cam1 floor contacts);
           inner floor 55 at the middle, below the original key item at y -70 (Codex's clearance
           note on room3d/codex-1130-material), the outer belly 25.
  shower   U-shaped enamel surround round the tub's east end (cam1: front edge x ~5850 on the
           tub front, back edge x ~5780 on the north wall, top ~3700), its rolled top rim, the
           straight curtain rod (north wall bracket x 3800 at 3520 to the surround's back top),
           the D-shaped curtain ring rail and two bunched curtains.
  horse    towel horse x 2520..3720, top bar 1480 at z 7450, legs splayed z 7200..7700, towel.
  vanity   mahogany cabinet x 4480..8150, front z 2880, rounded west end, toe kick; green
           marble top 1200..1260 to z 2950 with an undermount basin opening x 5560..6800,
           z 2150..2730 (cam0 corners on the top plane), basin bowl and gooseneck tap at x 6450.
  toilet   oval pedestal bowl centre (9200, 3250), rim 650; raised striped seat and lid leaning
           on the ledge (cam2).
  fan      ceiling fan: downrod from the ceiling 4880, hub ~4550, four blades radius 1750 at
           4520 (cam0/cam1 tips), globe centre (4962, 4302, 4794) r 170 triangulated cam0+cam1
           (gap 12): lit lower half (glow), dark cap.
  sconce   east-wall tulip lamp at z 4000 (cam2; RDT point light 0 at [10200,-3000,4050]).
  pot      steel bucket at (7250, 3560) rim 400 (cam0+cam1 triangulated, gap 8) with two black
           handles.
"""
import math
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from meshkit import Kit

out = Path(sys.argv[1])
TAU = 2 * math.pi


def stadium(cx, cz, hl, hw, n=64):
    """n points round a stadium (straight sides along x), counter-clockwise from above (x, z)."""
    st = max(0.0, hl - hw)
    perim = 4 * st + TAU * hw
    pts = []
    for i in range(n):
        t = perim * i / n
        if t < 2 * st:
            a, b = -st + t, -hw
        elif t < 2 * st + math.pi * hw:
            ang = (t - 2 * st) / hw - math.pi / 2
            a, b = st + hw * math.cos(ang), hw * math.sin(ang)
        elif t < 4 * st + math.pi * hw:
            a, b = st - (t - 2 * st - math.pi * hw), hw
        else:
            ang = (t - 4 * st - math.pi * hw) / hw + math.pi / 2
            a, b = -st + hw * math.cos(ang), hw * math.sin(ang)
        pts.append((cx + a, cz + b))
    return pts


def report(name, kit):
    V = np.array(kit.v)
    lo, hi = V.min(0), V.max(0)
    print(f"# {name}: at = [{(lo[0]+hi[0])/2:.1f}, {(lo[2]+hi[2])/2:.1f}]  height = {hi[1]-lo[1]:.1f}  base = {-lo[1]:.1f}")
    kit.save(out / f"{name}.npz")


# ---------------- tub ----------------
def tub():
    k = Kit()
    cx, cz, hl, hw = 5530.0, 7050.0, 1400.0, 700.0
    n = 72
    base = stadium(cx, cz, hl, hw, n)

    def ring(scale, hfun):
        r = []
        for (x, z) in base:
            a = (x - cx) * scale
            b = (z - cz) * scale
            r.append((cx + a, hfun(abs(a) / (hl * scale)), cz + b))
        return r
    const = lambda h: (lambda u: h)
    rows = [
        ring(0.45, lambda u: 25 + 60 * u ** 4),          # belly, lowest in the middle
        ring(0.78, lambda u: 45 + 200 * u ** 4),
        ring(0.86, lambda u: 140 + 120 * u ** 4),
        ring(0.92, const(420)),
        ring(0.965, const(760)),
        ring(0.99, const(900)),
        ring(1.0, const(940)),                           # the roll's outer bulge
        ring(0.99, const(972)),
        ring(0.965, const(980)),                         # roll top
        ring(0.94, const(955)),
        ring(0.925, const(900)),                         # inner lip
        ring(0.90, const(700)),
        ring(0.85, lambda u: 380 + 60 * u ** 4),
        ring(0.78, lambda u: 120 + 200 * u ** 4),
        ring(0.70, lambda u: 58 + 120 * u ** 4),
        ring(0.40, lambda u: 55 + 20 * u ** 4),          # inner floor (key at 70 stays above it)
    ]
    # outside (rows 0..7) enamel, inside porcelain: two components sharing no vertices would
    # leave the rim open, so split by group on one closed loft instead.
    k.loft(rows, "enamel")
    # re-group the inside faces: faces of quads from row 8 onward (and the floor cap)
    nq = 2 * n
    G = np.array(k.g)
    gi = k.group("porcelain")
    start = 8 * nq
    G[start:start + (len(rows) - 1 - 8) * nq] = gi
    G[(len(rows) - 1) * nq + n:] = gi        # the last cap (inner floor); the first cap is the belly
    k.g = G.tolist()
    # claw feet
    for fx in (cx - 900, cx + 900):
        for fz in (cz - 350, cz + 350):
            k.lathe([(85, 0), (105, 25), (80, 60), (52, 110), (60, 170), (95, 235)], "iron", centre=(fx, 0, fz), segments=16)
            # three claws splayed outward
            for t in (-0.6, 0.0, 0.6):
                ang = math.atan2(fz - cz, (fx - cx) * 0.5) + t
                dx, dz = math.cos(ang), math.sin(ang)
                k.tube([(fx + dx * 40, 40, fz + dz * 40), (fx + dx * 120, 22, fz + dz * 120), (fx + dx * 150, 10, fz + dz * 150)],
                       [30, 22, 12], "iron", segments=10)
    report("mb-1130-tub", k)


# ---------------- shower surround, rails, curtains ----------------
def ribbon(k, path, y0, y1, thick, gname, close=False):
    """Vertical sheet `thick` thick along a plan path [(x,z)...], from y0 to y1 (up)."""
    P = np.array(path, float)
    rings = []
    for i, p in enumerate(P):
        if i == 0:
            t = P[1] - P[0]
        elif i == len(P) - 1:
            t = P[-1] - P[-2]
        else:
            t = (P[i + 1] - P[i]) / np.linalg.norm(P[i + 1] - P[i]) + (P[i] - P[i - 1]) / np.linalg.norm(P[i] - P[i - 1])
        t = t / np.linalg.norm(t)
        nrm = np.array([-t[1], t[0]]) * thick / 2
        a, b = p - nrm, p + nrm
        rings.append([(a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1])])
    k.loft(rings, gname)


def shower():
    k = Kit()
    r, cxe, czc = 720.0, 6230.0, 7050.0
    path = [(5850.0, czc - r)]
    path += [(cxe, czc - r)]
    for i in range(1, 24):
        a = -math.pi / 2 + math.pi * i / 24
        path.append((cxe + r * math.cos(a), czc + r * math.sin(a)))
    path += [(cxe, czc + r), (5780.0, czc + r)]
    ribbon(k, path, 930, 3690, 24, "surround")
    # rolled top rim along the surround's top edge
    k.tube([(x, 3700, z) for x, z in path], 32, "rail", segments=12)
    # straight rod from the north-wall bracket to the surround's back top
    k.tube([(3790, 3520, 7700), (5800, 3640, 7700)], 20, "rail", segments=12)
    k.lathe([(70, 0), (70, -30), (30, -40), (25, -90)], "rail", centre=(3790, 3520, 7782), segments=16, axis="z")
    # D-shaped curtain ring rail at 3330: from the surround's front-left along the tub front, round
    # the west end back to the north wall
    RY, rc, rr = 3600.0, (4720.0, 7000.0), 560.0
    d = [(5850.0, rc[1] - rr), (rc[0], rc[1] - rr)]
    for i in range(1, 12):
        a = -math.pi / 2 - math.pi / 2 * i / 12
        d.append((rc[0] + rr * math.cos(a), rc[1] + rr * math.sin(a)))
    d += [(rc[0] - rr, rc[1]), (rc[0] - rr, 7700.0)]
    k.tube([(x, RY, z) for x, z in d], 16, "rail", segments=12)
    k.lathe([(55, 0), (55, -25), (22, -35), (18, -90)], "rail", centre=(rc[0] - rr, RY, 7782), segments=16, axis="z")

    def curtain(seg, top, bottom, amp, wave):
        pts = []
        P = np.array(seg, float)
        L = np.cumsum([0] + [np.linalg.norm(P[i + 1] - P[i]) for i in range(len(P) - 1)])
        total = L[-1]
        m = int(total / (wave / 12)) + 1
        for j in range(m + 1):
            s_ = total * j / m
            i = min(np.searchsorted(L, s_, side="right") - 1, len(P) - 2)
            f = (s_ - L[i]) / (L[i + 1] - L[i])
            p = P[i] + (P[i + 1] - P[i]) * f
            t = (P[i + 1] - P[i]) / np.linalg.norm(P[i + 1] - P[i])
            nrm = np.array([-t[1], t[0]])
            pts.append(p + nrm * amp * math.sin(TAU * s_ / wave))
        ribbon(k, pts, bottom, top, 22, "cloth")
    inner = rr - 60
    arc_w = [(rc[0] + inner * math.cos(a), rc[1] + inner * math.sin(a)) for a in np.linspace(math.pi + 0.05, math.pi * 1.28, 8)]
    curtain(arc_w, RY - 20, 760, 105, 190)          # west curtain, hem in the tub's west end (cam1 325..395 px)
    arc_f = [(rc[0] + inner * math.cos(a), rc[1] + inner * math.sin(a)) for a in np.linspace(math.pi * 1.36, math.pi * 1.5, 5)] + [(4980.0, rc[1] - inner)]
    curtain(arc_f, RY - 20, 980, 105, 190)          # front curtain, bunched (cam1 380..470 px)
    report("mb-1130-shower", k)


# ---------------- towel horse ----------------
def horse():
    k = Kit()
    for x in (2520.0, 3720.0):
        k.tube([(x, 0, 7190), (x, 1400, 7430)], 32, "wood", segments=12)
        k.tube([(x, 0, 7710), (x, 1400, 7470)], 32, "wood", segments=12)
        k.box((x - 40, 0, 7150), (x + 40, 60, 7240), "wood")
        k.box((x - 40, 0, 7660), (x + 40, 60, 7750), "wood")
        k.box((x - 45, 1380, 7400), (x + 45, 1460, 7500), "wood")
    k.tube([(2440, 1480, 7450), (3800, 1480, 7450)], 34, "wood", segments=16)
    for x in (2440, 3800):
        k.lathe([(40, -30), (48, 0), (40, 30)], "wood", centre=(x, 1480, 7450), axis="x", segments=16)
    k.tube([(2520, 520, 7300), (3720, 520, 7300)], 22, "wood", segments=12)
    k.tube([(2520, 520, 7600), (3720, 520, 7600)], 22, "wood", segments=12)
    # towel over the top bar, falling to ~620 in front and ~700 behind
    prof = [(620, 7395), (900, 7400), (1250, 7398), (1440, 7405), (1505, 7428), (1520, 7452), (1505, 7476), (1440, 7495), (1200, 7500), (900, 7503), (700, 7505)]
    rings = []
    xs = np.linspace(2640, 3600, 25)
    for i, (y, z) in enumerate(prof):
        if i == 0:
            t = np.array(prof[1]) - np.array(prof[0])
        elif i == len(prof) - 1:
            t = np.array(prof[-1]) - np.array(prof[-2])
        else:
            t = np.array(prof[i + 1]) - np.array(prof[i - 1])
        t = t / np.linalg.norm(t)
        nrm = np.array([-t[1], t[0]])
        hang = max(0.0, (1450 - y) / 830)                 # folds deepen down the fall
        front, back = [], []
        for x in xs:
            w = (14 + 30 * hang) * math.sin((x - 2640) / 960 * TAU * 2.5 + 0.7 * i)
            c = np.array((y, z)) + nrm * w
            a, b = c - nrm * 9, c + nrm * 9
            front.append((x, a[0], a[1])); back.append((x, b[0], b[1]))
        rings.append(front + back[::-1])
    k.loft(rings, "towel")
    report("mb-1130-horse", k)


# ---------------- vanity ----------------
def vanity():
    k = Kit()
    x0, x1, zf, zb = 4480.0, 8150.0, 2880.0, 1867.0
    R = 330.0

    def plan(xw, zfront, rad, n=12):
        pts = [(x1, zb), (x1, zfront)]
        cxr, czr = xw + rad, zfront - rad
        for i in range(n + 1):
            a = math.pi / 2 + math.pi / 2 * i / n
            pts.append((cxr + rad * math.cos(a), czr + rad * math.sin(a)))
        pts.append((xw, zb))
        return pts
    # toe kick (recessed plinth) and body
    k.slab(plan(x0 + 70, zf - 110, R - 70), 0, 130, "wood")
    # the body round a well under the basin (x 5520..6840, z 2110..2770): a west part with the
    # rounded end, an east part, a front and a back strip, a floor to the well at 800
    wx0, wx1, wz0, wz1 = 5520.0, 6840.0, 2110.0, 2770.0
    west_plan = [(wx0, zb), (wx0, zf)] + [(x0 + R + R * math.cos(a), zf - R + R * math.sin(a)) for a in np.linspace(math.pi / 2, math.pi, 13)] + [(x0, zb)]
    k.slab(west_plan, 130, 1150, "wood")
    k.box((wx1, 130, zb), (x1, 1150, zf), "wood")
    k.box((wx0 - 1, 130, wz1), (wx1 + 1, 1150, zf), "wood")
    k.box((wx0 - 1, 130, zb), (wx1 + 1, 1150, wz0), "wood")
    k.box((wx0 - 1, 130, wz0 - 1), (wx1 + 1, 800, wz1 + 1), "wood")
    # a moulded band at the foot of the body (cam0's pale beading line)
    k.slab(plan(x0 - 15, zf + 15, R + 15), 130, 175, "trim")
    # raised door panels on the front
    for a, b in ((4950, 5800), (5950, 6950), (7100, 8000)):
        k.box((a, 300, zf), (b, 1000, zf + 18), "wood")
    # knobs
    for x in (5850, 7020):
        k.lathe([(1, 0), (22, 5), (30, 25), (18, 40)], "metal", centre=(x, 900, zf + 18), axis="z", segments=16)
    # marble top with the basin opening
    t0, t1 = 1150, 1215
    bx0, bx1, bz0, bz1 = 5560.0, 6800.0, 2150.0, 2730.0
    tf = 2950.0
    # top: four slabs round the opening, the west one with the rounded front corner
    k.box((bx1, t0, zb), (x1, t1, tf), "stone")
    k.box((bx0, t0, zb), (bx1, t1, bz0), "stone")
    k.box((bx0, t0, bz1), (bx1, t1, tf), "stone")
    west = [(bx0, zb), (bx0, tf)] + [(x0 - 40 + 400 + 400 * math.cos(a), tf - 400 + 400 * math.sin(a)) for a in np.linspace(math.pi / 2, math.pi, 10)] + [(x0 - 40, zb)]
    k.slab(west, t0, t1, "stone")
    # basin bowl hanging under the opening: a thin-walled closed shell (torus-like loop)
    cxb, czb = (bx0 + bx1) / 2, (bz0 + bz1) / 2

    def rrect(hx, hz, rad, y, n=8):
        pts = []
        for cxq, czq, a0 in ((hx - rad, hz - rad, 0), (-(hx - rad), hz - rad, 90), (-(hx - rad), -(hz - rad), 180), ((hx - rad), -(hz - rad), 270)):
            for i in range(n):
                a = math.radians(a0 + 90 * i / (n - 1))
                pts.append((cxb + cxq + rad * math.cos(a), y, czb + czq + rad * math.sin(a)))
        return pts
    hx, hz = (bx1 - bx0) / 2, (bz1 - bz0) / 2
    loop = [rrect(hx + 30, hz + 30, 90, t1 + 4),       # rim lip on the top
            rrect(hx + 30, hz + 30, 90, t0 - 20),
            rrect(hx - 60, hz - 60, 120, 900),
            rrect(80, 60, 50, 830),                     # outside bottom
            rrect(70, 50, 45, 850),                     # inside bottom
            rrect(hx - 90, hz - 90, 110, 930),
            rrect(hx - 5, hz - 5, 80, t0 - 10),
            rrect(hx - 5, hz - 5, 80, t1 + 4)]
    k.grid(loop, "porcelain", wrap_rows=True)
    # gooseneck tap behind the basin
    tx, tz = 6450.0, 1990.0
    k.lathe([(60, 0), (60, 25), (30, 45), (28, 110)], "metal", centre=(tx, t1, tz), segments=16)
    neck = [(tx, t1 + 100, tz)]
    for i in range(13):
        a = math.pi * i / 12
        neck.append((tx, t1 + 330 + 110 * math.sin(a), tz + 110 - 110 * math.cos(a)))
    neck.append((tx, t1 + 250, tz + 220))
    k.tube(neck, 22, "metal", segments=12)
    for dx in (-140, 140):
        k.tube([(tx + dx, t1, tz), (tx + dx, t1 + 70, tz)], 22, "metal", segments=12)
        k.box((tx + dx - 50, t1 + 70, tz - 12), (tx + dx + 50, t1 + 95, tz + 12), "metal")
    report("mb-1130-vanity", k)


# ---------------- toilet ----------------
def rot_x(points, pivot_y, pivot_z, ang):
    c, s = math.cos(ang), math.sin(ang)
    outp = []
    for x, y, z in points:
        yy, zz = y - pivot_y, z - pivot_z
        outp.append((x, pivot_y + yy * c - zz * s, pivot_z + yy * s + zz * c))
    return outp


def toilet():
    k = Kit()
    cx, cz = 9200.0, 3250.0
    sz = 1.45
    prof = [(190, 0), (175, 60), (150, 250), (200, 380), (290, 500), (335, 600), (345, 640), (330, 655), (290, 655), (250, 600), (160, 480), (95, 400)]
    k.lathe(prof, "porcelain", centre=(cx, 0, cz), segments=32, scale_z=sz)
    # hinge block at the back of the bowl
    zb = cz - 345 * sz
    k.box((cx - 200, 600, zb - 60), (cx + 200, 680, zb + 60), "metal")
    # seat ring and lid, raised and leaning back on the ledge (hinge at the bowl's back)
    seg = 32
    sec = [(345, 0), (345, 30), (240, 34), (232, 6)]
    rows = []
    for i in range(seg):
        t = TAU * i / seg
        rows.append([(cx + r * math.cos(t), 690 + h, zb + 30 + (r * math.sin(t) + 345) * sz) for r, h in sec])
    # rows are per-angle sections; grid wants rings per section index -> transpose
    rings = [[rows[i][j] for i in range(seg)] for j in range(len(sec))]
    ang = -math.radians(80)
    rings = [rot_x(r, 690, zb + 30, ang) for r in rings]
    k.grid(rings, "wood", wrap_rows=True)
    lid = [[(cx + 340 * math.cos(TAU * i / seg), 690 + h, zb - 10 + (340 * math.sin(TAU * i / seg) + 345) * sz) for i in range(seg)] for h in (0, 26)]
    lid = [rot_x(r, 690, zb - 10, -math.radians(84)) for r in lid]
    k.loft(lid, "lid")
    report("mb-1130-toilet", k)


# ---------------- fan ----------------
def fan():
    k = Kit()
    cx, cz = 4950.0, 4800.0
    k.lathe([(140, 4860), (140, 4880)], "dark", centre=(cx, 0, cz), segments=24)        # ceiling rose (thin)
    k.lathe([(160, 0), (160, 30)], "dark", centre=(cx, 4840, cz), segments=24)
    k.tube([(cx, 4850, cz), (cx, 4600, cz)], 28, "dark", segments=16)
    k.lathe([(70, 4440), (160, 4470), (175, 4530), (150, 4590), (60, 4610)], "dark", centre=(cx, 0, cz), segments=24)
    for i in range(4):
        a = math.radians(141 + 90 * i)
        ca, sa = math.cos(a), math.sin(a)
        # iron arm then a long paddle blade (cam1: dark paddles ~ 1750 from the hub)
        def P(u, v):
            return (cx + ca * u - sa * v, cz + sa * u + ca * v)
        k.tube([(*[P(150, 0)[0]], 4520, P(150, 0)[1]), (P(420, 0)[0], 4505, P(420, 0)[1])], 22, "dark", segments=12)
        pitch = math.radians(28)
        uv = [(400, -60), (1000, -115), (1650, -150), (1760, -105), (1790, 0), (1760, 105), (1650, 150), (1000, 115), (400, 60)]
        rings = []
        for off in (-11, 11):
            ring = []
            for u, v in uv[::-1]:
                vv, yy = v * math.cos(pitch) - off * math.sin(pitch), 4505 + v * math.sin(pitch) + off * math.cos(pitch)
                x_, z_ = P(u, vv)
                ring.append((x_, yy, z_))
            rings.append(ring)
        k.loft(rings, "dark")
    gy, r = 4302.0, 170.0
    gcx, gcz = 4962.0, 4794.0
    k.tube([(gcx, 4440, gcz), (gcx, gy + r - 10, gcz)], 30, "dark", segments=16)
    up = [(r * math.cos(t), r * math.sin(t)) for t in np.linspace(0, math.pi / 2, 9)]
    k.lathe([(max(rr, 1.0), hh) for rr, hh in up], "dark", centre=(gcx, gy, gcz), segments=32)
    down = [(r * math.cos(t), -r * math.sin(t)) for t in np.linspace(math.pi / 2, 0, 9)]
    k.lathe([(max(rr, 1.0), hh) for rr, hh in down], "glow", centre=(gcx, gy - 1, gcz), segments=32)
    report("mb-1130-fan", k)


# ---------------- sconce ----------------
def sconce():
    k = Kit()
    wx, z = 10417.0, 4000.0
    k.lathe([(1, 0), (110, -8), (120, -30), (90, -55)], "metal", centre=(wx, 2950, z), axis="x", segments=24)
    sx = 10150.0
    k.tube([(wx - 40, 2950, z), (10260, 2950, z), (10200, 2960, z), (sx, 2990, z)], 26, "metal", segments=12)
    k.lathe([(40, 2940), (75, 2990), (85, 3010), (55, 3030)], "metal", centre=(sx, 0, z), segments=24)
    # tulip shade opening up, lit
    k.lathe([(55, 3020), (75, 3090), (110, 3250), (150, 3380), (170, 3430), (160, 3440), (60, 3200)], "glow", centre=(sx, 0, z), segments=32)
    k.lathe([(20, 2860), (30, 2900), (20, 2945)], "metal", centre=(sx + 60, 0, z), segments=16)
    report("mb-1130-sconce", k)


# ---------------- pot ----------------
def pot():
    k = Kit()
    cx, cz = 7250.0, 3560.0
    k.lathe([(205, 0), (215, 20), (222, 380), (232, 400), (214, 400), (205, 60)], "steel", centre=(cx, 0, cz), segments=32)
    k.tube([(cx - 40, 70, cz + 20), (cx - 160, 1300, cz - 120)], 18, "dark", segments=12)
    k.tube([(cx + 50, 70, cz - 30), (cx + 120, 1180, cz + 90)], 16, "dark", segments=12)
    k.lathe([(1, 0), (70, 20), (110, 80), (60, 120)], "dark", centre=(cx - 40, 30, cz + 20), segments=16)
    report("mb-1130-pot", k)


for f in (tub, shower, horse, vanity, toilet, fan, sconce, pot):
    f()
