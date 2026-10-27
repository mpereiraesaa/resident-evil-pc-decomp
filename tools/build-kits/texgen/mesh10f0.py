"""mesh10f0.py MODELDIR : closed library meshes for ROOM10F0 (the bar), measured from the HD art.
Prints each asset's reading placement. Y up while authoring (room y = -up).

lily-sconce-10f0 : the bar's wall lamp (RC10F0/1/2/5/7): a brass rosette with gilt leaves, an
                   S stem, and a trumpet-lily glass shade whose four-lobed mouth (the art's
                   glowing "star", ~420 across in RC10F5) faces out and up. Back plane z=0.
bar-stool-10f0   : the counter stools (RC10F1/6): chrome cone foot, post, foot ring, a deep
                   leather cushion (top -1400, triangulated from cams 1/6) and a chrome loop
                   backrest on its back. Front +z (the side towards the counter).
stool3-10f0      : the two table stools (RC10F1/5): a dark round leather seat (top ~-1000,
                   cams 1/5 triangulated), three splayed brass legs and a foot ring.
table-10f0       : the long racetrack table (RC10F1/3/5): dark grey stone top -1700..-1620,
                   x 7550-9150, z 2150-5550 (blocks 21/22, cam1 outline), on two black
                   pedestal posts with round feet (RC10F3 shows the north one).
dishes-10f0      : the hutch's china (RC10F2): copper pots and blue-white plates standing on
                   the upper shelf, bowls, cups and plates on the lower one. World placed.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import meshkit as M

OUT = Path(sys.argv[1])


def emit(name, parts):
    M.save(OUT / f"{name}.npz", parts)
    print(name, M.save(OUT / f"{name}.npz", parts), M.check(OUT / f"{name}.npz"))


def facing_z(part):
    """A part built along +Y turned to point along +Z (rotate +90 about x)."""
    return M.rotate(part, (0, 0, 0), (1, 0, 0), 90)


# --- lily sconce ---------------------------------------------------------------
parts = []
ros = facing_z(M.lathe(0, 0, [(0, 0), (70, 0), (72, 18), (52, 40), (20, 50), (0, 52)], 24))
parts.append(("brass", M.translate(ros, (0, 160, 0))))
for side in (-1, 1):                                   # two gilt leaves off the rosette
    leaf = M.lathe(0, 0, [(0, -70), (26, -40), (34, 0), (24, 40), (0, 80)], 16)
    leaf = M.scale(leaf, 1.0, 1.0, 0.25)
    leaf = M.rotate(leaf, (0, 0, 0), (0, 0, 1), side * 55)
    parts.append(("brass", M.translate(leaf, (side * 85, 120, 55))))
stem = [(0, 170, 40), (0, 200, 100), (0, 280, 160), (0, 390, 195), (0, 480, 205)]
parts.append(("brass", M.tube(stem, 13, 12)))
shade = M.horn([(26, 0), (34, 60), (52, 130), (82, 200), (120, 255), (150, 290), (156, 300)], lobes=4,
               lobe_amp=lambda t: 0.36 * t ** 2.5, seg=48)
shade = M.rotate(shade, (0, 0, 0), (1, 0, 0), 40)     # axis out (+z) and up
parts.append(("glow", M.translate(shade, (0, 470, 205))))
emit("lily-sconce-10f0", parts)

# --- bar stool ---------------------------------------------------------------
parts = [("chrome", M.lathe(0, 0, [(0, 0), (210, 0), (210, 14), (70, 62), (48, 84), (0, 86)], 32)),
         ("chrome", M.lathe(0, 0, [(0, 84), (38, 84), (38, 1268), (0, 1268)], 24)),
         ("chrome", M.torus(0, 420, 0, 180, 13, 36, 10)),
         ("chrome", M.tube([(-180, 420, 0), (180, 420, 0)], 10, 10)),
         ("chrome", M.tube([(0, 420, -180), (0, 420, 180)], 10, 10)),
         ("leather", M.lathe(0, 0, [(0, 1262), (230, 1262), (285, 1280), (318, 1316), (322, 1360),
                                    (305, 1392), (250, 1404), (0, 1406)], 40))]
parts.append(("chrome", M.tube([(-200, 1340, -190), (-205, 1520, -235), (-170, 1600, -250), (0, 1612, -255),
                                (170, 1600, -250), (205, 1520, -235), (200, 1340, -190)], 12, 10)))
emit("bar-stool-10f0", parts)

# --- three-legged table stool ------------------------------------------------
parts = [("leather", M.lathe(0, 0, [(0, 905), (250, 905), (300, 925), (325, 960), (318, 990), (280, 1004), (0, 1006)], 40)),
         ("brass", M.lathe(0, 0, [(0, 880), (200, 880), (200, 906), (0, 906)], 32)),
         ("brass", M.torus(0, 330, 0, 215, 11, 36, 10))]
for k in range(3):
    a = math.radians(90 + 120 * k)
    top = (165 * math.cos(a), 885, 165 * math.sin(a)); foot = (262 * math.cos(a), 0, 262 * math.sin(a))
    parts.append(("brass", M.tube([foot, top], 17, 10)))
emit("stool3-10f0", parts)

# --- racetrack table ----------------------------------------------------------
cx, z0, z1, r = 8350, 2950, 4750, 800
outline = [(cx + r * math.cos(math.radians(a)), z1 + r * math.sin(math.radians(a))) for a in range(0, 181, 10)]
outline += [(cx + r * math.cos(math.radians(a)), z0 + r * math.sin(math.radians(a))) for a in range(180, 361, 10)][:-1]
parts = [("top", M.prism(outline, 1620, 1700))]
inner = [(cx + (r - 60) * math.cos(math.radians(a)), z1 + (r - 60) * math.sin(math.radians(a))) for a in range(0, 181, 15)]
inner += [(cx + (r - 60) * math.cos(math.radians(a)), z0 + (r - 60) * math.sin(math.radians(a))) for a in range(180, 361, 15)][:-1]
parts.append(("metal", M.prism(inner, 1560, 1620)))          # a dark apron under the top
for z in (z0 + 150, z1 - 150):
    parts.append(("metal", M.lathe(cx, z, [(0, 0), (330, 0), (330, 30), (110, 90), (80, 140), (75, 1500),
                                          (130, 1540), (150, 1560), (0, 1560)], 32)))
emit("table-10f0", parts)

# --- hutch china ------------------------------------------------------------------
parts = []
upper, lower, back = 2999, 2100, 12230          # shelf tops (up) and the back board's face
for x in (16330, 16760, 17190, 17620):        # copper pots / caddies on the upper shelf's left
    parts.append(("copper", M.lathe(x, 12000, [(0, upper), (95, upper), (115, upper + 60), (118, upper + 170),
                                               (90, upper + 230), (40, upper + 250), (40, upper + 290), (0, upper + 292)], 24)))
for k in range(7):                            # plates standing against the back, leaning a little
    x = 18120 + k * 300
    plate = facing_z(M.lathe(0, 0, [(0, 0), (170, 0), (175, 14), (150, 26), (0, 22)], 32))
    plate = M.rotate(plate, (0, 0, 0), (1, 0, 0), -12)
    parts.append(("china", M.translate(plate, (x, upper + 180, back - 70))))
for x in (16350, 16700):                      # cups on the lower shelf
    parts.append(("china", M.lathe(x, 11950, [(0, lower), (60, lower), (85, lower + 120), (88, lower + 130), (0, lower + 128)], 24)))
for x in (17350, 18350):                      # two big bowls
    parts.append(("china", M.lathe(x, 11980, [(0, lower), (110, lower), (230, lower + 110), (240, lower + 130), (0, lower + 125)], 32)))
for k in range(4):
    x = 19000 + k * 330
    plate = facing_z(M.lathe(0, 0, [(0, 0), (150, 0), (155, 12), (130, 22), (0, 20)], 32))
    plate = M.rotate(plate, (0, 0, 0), (1, 0, 0), -12)
    parts.append(("china", M.translate(plate, (x, lower + 160, back - 70))))
emit("dishes-10f0", parts)

# --- the bar counter --------------------------------------------------------------
# Plan from RC10F1/RC10F6 (top front edge at -2000 unprojected; curve apex ~(4790, 10250),
# return reaching the west wall at z ~10300-10750): a straight run x 4350-5050 from the south
# wall (z 1640) to z 9400, a quarter round about (3700, 9400) and a return west to the wall.
def counter_outline(front, back, cx=3700, cz=9400, south=1640, wall=2400):
    ro, ri = front - cx, back - cx
    pts = [(front, south), (front, cz)]
    pts += [(cx + ro * math.cos(math.radians(a)), cz + ro * math.sin(math.radians(a))) for a in range(6, 90, 6)]
    pts += [(cx, cz + ro), (wall, cz + ro), (wall, cz + ri), (cx, cz + ri)]
    pts += [(cx + ri * math.cos(math.radians(a)), cz + ri * math.sin(math.radians(a))) for a in range(84, 0, -6)]
    pts += [(back, cz), (back, south)]
    return pts


parts = [("front", M.prism(counter_outline(5050, 4350), 0, 1900)),
         ("top", M.prism(counter_outline(5110, 4330), 1900, 2000))]
emit("counter-10f0", parts)

# --- the table's lily lamp (RC10F3: a lit lily on a stem at the table's north end) ----------
parts = [("brass", M.lathe(0, 0, [(0, 0), (120, 0), (120, 14), (60, 40), (0, 46)], 32)),
         ("brass", M.tube([(0, 40, 0), (0, 160, 10), (0, 280, 40), (0, 360, 80)], 11, 12))]
shade = M.horn([(22, 0), (30, 50), (46, 110), (72, 165), (104, 210), (128, 238), (132, 246)], lobes=4,
               lobe_amp=lambda t: 0.36 * t ** 2.5, seg=48)
shade = M.rotate(shade, (0, 0, 0), (1, 0, 0), 25)
parts.append(("glow", M.translate(shade, (0, 352, 80))))
emit("lily-lamp-10f0", parts)

# --- the grand piano (RC10F1 rim at -1725, its SW corner triangulated cams 1/6 at
# (10477, -1725, 6297); keys at the west end, x ~10450-10750 (RC10F5 key fronts); the lid raised
# on its spine (north) side with a prop; music desk over the keys (RC10F5/6). ------------------
import numpy as np


def chaikin(pts, n=3, closed=True, keep=()):
    p = [np.array(q, float) for q in pts]
    for _ in range(n):
        out = []
        m = len(p)
        for i in range(m if closed else m - 1):
            a, b = p[i], p[(i + 1) % m]
            if i in keep and (i + 1) % m in keep:      # a straight edge: keep its corners
                out += [a, b] if not out or not np.allclose(out[-1], a) else [b]
                continue
            out += [0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b]
        p = out
        keep = ()
    return [tuple(q) for q in p]


RIM_TOP, RIM_BOT, KEY_TOP = 1725, 1060, 1300
LID = 42
# measured rim, counter-clockwise from the bass/front corner; the front and spine are straight
front_n, front_s = (10620, 9420), (10480, 6230)
curve = [(13790, 9470), (14120, 9300), (14290, 8900), (14250, 8520), (14000, 8230), (13640, 7910),
         (13150, 7600), (12680, 7300), (12260, 6930), (11880, 6520), (11460, 6230), (11000, 6160)]
outline = [front_s, front_n] + chaikin(curve, 3, closed=False)


def offset(poly, d):
    """Inset a CCW-ish polygon by d (approximate: along vertex normals)."""
    P = np.array(poly, float); n = len(P)
    area = 0.5 * sum(P[i, 0] * P[(i + 1) % n, 1] - P[(i + 1) % n, 0] * P[i, 1] for i in range(n))
    s = 1 if area > 0 else -1
    out = []
    for i in range(n):
        a, b, c = P[i - 1], P[i], P[(i + 1) % n]
        t1 = (b - a) / np.linalg.norm(b - a); t2 = (c - b) / np.linalg.norm(c - b)
        n1 = s * np.array([-t1[1], t1[0]]); n2 = s * np.array([-t2[1], t2[0]])
        nb = n1 + n2; nb /= np.linalg.norm(nb)
        out.append(tuple(b + nb * d / max(0.5, float(nb @ n1))))
    return out


inner = offset(outline, 70)
parts = []
# the case: a closed rim wall (outer minus inner) as one solid with a floor (the belly)
parts.append(("lacquer", M.prism(outline, RIM_BOT, RIM_BOT + 60)))           # belly
# rim wall as individual closed segments (each a small prism), robust for any outline
for i in range(len(outline)):
    a, b = outline[i], outline[(i + 1) % len(outline)]
    ia, ib = inner[i], inner[(i + 1) % len(inner)]
    seg = [a, b, ib, ia]
    if abs(M._area2(seg)) > 1:
        parts.append(("lacquer", M.prism(seg, RIM_BOT + 60, RIM_TOP)))
# soundboard and the gilt iron frame inside
sb = offset(outline, 110)
keyb_x = 10760                                         # the frame starts behind the keys and desk
sb = [p for p in sb]
parts.append(("soundboard", M.prism(sb, RIM_BOT + 60, 1440)))
# the gilt iron frame: a band round the inside of the rim and three struts across (RC10F1/6)
outer_f = [(max(x, 11150), z) for x, z in offset(outline, 200)]
inner_f = [(max(x, 11450), z) for x, z in offset(outline, 420)]
for i in range(len(outer_f)):
    seg = [outer_f[i], outer_f[(i + 1) % len(outer_f)], inner_f[(i + 1) % len(inner_f)], inner_f[i]]
    if abs(M._area2(seg)) > 1:
        parts.append(("iron", M.prism(seg, 1440, 1500)))
for (xa, za), (xb, zb) in (((11300, 9200), (13600, 9000)), ((11300, 8700), (13300, 8000)), ((11400, 7900), (12500, 7300))):
    d = np.array([xb - xa, zb - za], float); n = np.array([-d[1], d[0]]) / np.linalg.norm(d) * 45
    parts.append(("iron", M.prism([(xa - n[0], za - n[1]), (xb - n[0], zb - n[1]), (xb + n[0], zb + n[1]), (xa + n[0], za + n[1])], 1440, 1520)))
for x, z, r in ((11700, 8300, 120), (12200, 8050, 110), (12650, 7950, 100), (13100, 8200, 140), (12350, 8700, 90)):
    parts.append(("lacquer", M.lathe(x, z, [(0, 1500), (r, 1500), (r, 1506), (0, 1506)], 24)))
# keyboard: key bed, 52 white keys, 36 black keys, cheeks, fallboard, key slip
z0k, z1k = 6420, 9260
parts.append(("lacquer", M.box(10330, RIM_BOT, z0k, 10780, KEY_TOP - 60, z1k)))          # key bed
nwhite = 52; w = (z1k - z0k) / nwhite
for k in range(nwhite):
    za, zb = z0k + k * w + 3, z0k + (k + 1) * w - 3
    parts.append(("ivory", M.box(10360, KEY_TOP - 60, za, 10760, KEY_TOP, zb)))
pattern = [1, 1, 0, 1, 1, 1, 0]                      # black keys after these white keys (C D _ F G A _)
for k in range(nwhite - 1):
    if pattern[(k + 5) % 7]:                          # the bass end starts on A
        zc = z0k + (k + 1) * w
        parts.append(("lacquer", M.box(10500, KEY_TOP, zc - w * 0.3, 10760, KEY_TOP + 70, zc + w * 0.3)))
for za, zb in ((6230, z0k), (z1k, 9420)):            # cheek blocks
    parts.append(("lacquer", M.box(10300, RIM_BOT, za, 10800, KEY_TOP + 120, zb)))
parts.append(("lacquer", M.box(10300, RIM_BOT, z0k, 10360, KEY_TOP - 10, z1k)))            # key slip
parts.append(("lacquer", M.box(10760, KEY_TOP - 60, z0k, 10820, KEY_TOP + 200, z1k)))      # fallboard
parts.append(("lacquer", M.box(10820, KEY_TOP + 140, z0k, 11000, KEY_TOP + 200, z1k)))     # fallboard top
desk = M.box(0, 0, 7000, 40, 520, 8700)                                                    # music desk
desk = M.rotate(desk, (0, 0, 0), (0, 0, 1), 18)
parts.append(("lacquer", M.translate(desk, (11020, RIM_TOP - 20, 0))))
parts.append(("lacquer", M.box(10990, RIM_TOP - 40, 7000, 11120, RIM_TOP, 8700)))           # its ledge
# the lid: the rim outline, 35 thick, hinged on the spine (z 9440 line) and raised 42 degrees
lid_pts = [(max(x, 11010), z) for x, z in outline]
lid = M.prism(lid_pts, RIM_TOP, RIM_TOP + 35)
hinge_a, hinge_b = np.array([11010, RIM_TOP + 35, 9445.0]), np.array([13790, RIM_TOP + 35, 9470.0])
lid = M.rotate(lid, hinge_a, hinge_b - hinge_a, LID)
parts.append(("lacquer", lid))
# the prop stick from the bent side's rim to the lid's underside
tip = np.array([12500, RIM_TOP + 35, 7150.0]) - hinge_a
ax = (hinge_b - hinge_a) / np.linalg.norm(hinge_b - hinge_a)
th = np.radians(LID)
tip_r = hinge_a + tip * np.cos(th) + np.cross(ax, tip) * np.sin(th) + ax * (tip @ ax) * (1 - np.cos(th))
parts.append(("lacquer", M.tube([(12500, RIM_TOP, 7250), tuple(tip_r - np.array([0, 30, 0]))], 16, 10)))
# legs (two under the cheeks, one at the tail), casters, and the pedal lyre
for x, z in ((10560, 6400), (10560, 9250), (13650, 9100)):
    parts.append(("lacquer", M.lathe(x, z, [(0, 60), (70, 60), (95, 200), (80, 700), (105, RIM_BOT - 60), (120, RIM_BOT), (0, RIM_BOT)], 24)))
    parts.append(("iron", M.lathe(x, z, [(0, 0), (55, 0), (60, 30), (50, 60), (0, 62)], 16)))
parts.append(("lacquer", M.box(11000, 120, 7650, 11160, 260, 8150)))       # pedal box
for z in (7720, 8080):
    parts.append(("lacquer", M.box(11040, 260, z - 22, 11110, RIM_BOT, z + 22)))
for z in (7760, 7900, 8040):
    parts.append(("iron", M.box(10900, 150, z - 20, 11010, 190, z + 20)))
emit("grand-piano-10f0", parts)

# --- bottles on the back-bar shelves (world placed: shelf tops -2160, -2660, -3160; x ~2600) ---
import random
random.seed(1015)
parts = []
for shelf_up in (2160, 2660, 3160):
    z = 2700
    while z < 9650:
        if 5900 < z < 6800:
            z = 6850; continue
        kind = random.choice(["green", "green", "amber", "green", "white", "amber"] if shelf_up != 3160 else ["white", "white", "green"])
        r = random.choice([60, 70, 75, 85]); x = 2600 + random.randint(-40, 40)
        if kind == "white":                       # jugs and vases
            h = random.choice([260, 320, 380])
            prof = [(r * 0.8, shelf_up), (r, shelf_up + 20), (r * 1.05, shelf_up + h * 0.45), (r * 0.6, shelf_up + h * 0.8),
                    (r * 0.45, shelf_up + h * 0.92), (r * 0.55, shelf_up + h)]
            parts.append(("white", M.lathe(x, z, [(0, shelf_up)] + prof + [(0, shelf_up + h)], 20)))
        else:
            h = random.choice([300, 340, 380, 420])
            body = shelf_up + h * 0.62
            prof = [(r * 0.95, shelf_up), (r, shelf_up + 12), (r, body), (r * 0.55, body + h * 0.1), (r * 0.32, body + h * 0.16),
                    (r * 0.3, shelf_up + h * 0.9)]
            parts.append((kind, M.lathe(x, z, [(0, shelf_up)] + prof + [(0, shelf_up + h * 0.9)], 20)))
            parts.append(("cap", M.lathe(x, z, [(0, shelf_up + h * 0.9), (r * 0.33, shelf_up + h * 0.9), (r * 0.33, shelf_up + h), (0, shelf_up + h)], 16)))
        z += random.choice([180, 220, 260, 320])
emit("bottles-10f0", parts)
