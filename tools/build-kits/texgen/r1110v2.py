"""r1110v2.py LIBDIR [which...] : ROOM1110 (dressing room) pictures rebuilt at 4K from the HD art
(RC1110/RC1111), measured on its walls and floor (mansion-a, 2026-10-26).

r1110-floor-quatrefoil-v2 : the floor, one period 2250 (x) by 1400 (z) room units (top-down
    rectifications of RC1110/RC1111): pale cool marble tiles with joints on the period lines; along
    z a chain of mottled blue-grey stone "clouds", each holding a teal quatrefoil of four discs,
    linked by cross-shaped mottled blobs. 4096 x 2549 px.
r1110-dado-lens-v2 : the dado panel, one period 1400 along the wall by 1840 up (floor to the rail,
    RC1110 west wall): pale blue-grey ground, thin dark lines at 402, 751 and 1607 up, and a chain
    of pointed lenses (centre 1082, half height 290) linked by zigzag sparks, each lens holding a
    long rounded slot. Image row 0 is the TOP (y -1840). 3116 x 4096 px.
r1110-frieze-panel-v2 : the frieze, one panel 1410 wide by 860 up (-4740 .. -5600, RC1110): dark
    wood frame and dividers round a cream panel holding two dark C-lobes with medallion dots and
    a pale foliate S-scroll between them. Row 0 is the TOP. 4096 x 2498 px.
Every image wraps horizontally (and the floor vertically too)."""
import math
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

Image.MAX_IMAGE_PIXELS = None
LIB = Path(sys.argv[1])
WHICH = set(sys.argv[2:]) or {"floor", "floorx", "dado", "frieze"}
rng = np.random.default_rng(1110)


def load(name, size=None):
    im = Image.open(LIB / f"{name}.png").convert("RGB")
    if size:
        im = im.resize(size, Image.LANCZOS)
    return np.asarray(im, np.float32)


def noise(h, w, sy, sx, seed=0):
    r = np.random.default_rng(seed).standard_normal((h, w)).astype(np.float32)
    fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.fftfreq(w)[None, :]
    g = np.exp(-2 * np.pi ** 2 * ((sx * fx) ** 2 + (sy * fy) ** 2))
    o = np.real(np.fft.ifft2(np.fft.fft2(r) * g))
    return (o - o.mean()) / (o.std() + 1e-9)


def blur(a, s):
    h, w = a.shape[:2]
    fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.fftfreq(w)[None, :]
    g = np.exp(-2 * (np.pi * s) ** 2 * (fx ** 2 + fy ** 2))
    if a.ndim == 2:
        return np.real(np.fft.ifft2(np.fft.fft2(a) * g))
    return np.stack([np.real(np.fft.ifft2(np.fft.fft2(a[..., c]) * g)) for c in range(a.shape[2])], -1)


def save(a, name):
    o = np.clip(a, 0, 255).astype(np.uint8)
    Image.fromarray(o).save(LIB / f"{name}.png")
    print(name, o.shape, o.reshape(-1, 3).mean(0).round(1))


def line_mask(d, width):
    """Anti-aliased line from a distance field (pixels)."""
    return np.clip(1 - np.abs(d) / width, 0, 1)


for VARIANT in [v for v in ("floor", "floorx") if v in WHICH]:
    W, H = 4096, 2549                        # x 2250, z 1400 room units
    s = W / 2250.0                           # px per unit
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    X, Z = xx / s, yy / s                    # room units inside the period
    marble = load("hall-marble-white", (W, H)).mean(2)
    marble = (marble - marble.mean()) / marble.std()
    ground = np.array([200, 208, 206], np.float32) * (1 + 0.012 * marble[..., None])
    ground *= (1 + 0.03 * noise(H, W, 300, 300, 1))[..., None]

    def wrapdist(a, c, p):
        d = (a - c) % p
        return np.minimum(d, p - d)

    def disc(cx, cz, r):
        return np.hypot(wrapdist(X, cx, 2250), wrapdist(Z, cz, 1400)) - r
    cx = 1125
    # the cloud round the quatrefoil (centre z 350) and the cross between clouds (z 1050)
    cloud = np.minimum.reduce([disc(cx + dx, 350 + dz, 300) for dx in (-230, 230) for dz in (-200, 200)] +
                              [disc(cx, 350 + dz, 200) for dz in (-420, 420)])
    cross = np.minimum.reduce([disc(cx + dx, 1050, 150) for dx in (-330, 0, 330)] +
                              [disc(cx, 1050 + dz, 140) for dz in (-170, 170)])
    neck = wrapdist(X, cx, 2250) - 80
    if VARIANT == "floorx":                  # the corridors (RC1112): crosses only, no quatrefoils
        cloud = np.minimum.reduce([disc(cx + dx, 350, 170) for dx in (-330, 0, 330)] +
                                  [disc(cx, 350 + dz, 160) for dz in (-180, 180)])
    field = np.minimum(np.minimum(cloud, cross), neck)
    field = field + 28 * noise(H, W, 90, 90, 2) + 5 * noise(H, W, 20, 20, 3)   # soft wavy edge (RC1111)
    inside = np.clip(0.5 - field / 10, 0, 1)
    mott = load("r1110-floor-mottled-native-v1", (W, H))
    mott = mott / mott.reshape(-1, 3).mean(0) * np.array([118, 140, 146], np.float32)
    edge = np.clip(1 - np.abs(field) / 16, 0, 1) * 0.45
    out = ground * (1 - inside[..., None]) + mott * inside[..., None]
    out *= (1 - edge)[..., None]
    # the quatrefoil: four teal discs with fine radial streaks and a dark rim
    for dx in ((-150, 150) if VARIANT == "floor" else ()):
        for dz in (-150, 150):
            dd = np.hypot(wrapdist(X, cx + dx, 2250), wrapdist(Z, 350 + dz, 1400))
            r = 148
            m = np.clip((r - dd) / 3, 0, 1)
            ang = np.arctan2(Z - (350 + dz), X - (cx + dx))
            streak = 0.08 * np.sin(ang * 60 + 4 * noise(H, W, 8, 8, 5))
            teal = mott * (np.array([96, 128, 132], np.float32) / np.array([118, 140, 146], np.float32)) * (1 + streak + 0.08 * (dd / r))[..., None]
            rim = np.clip(1 - np.abs(dd - r) / 5, 0, 1) * 0.5
            out = out * (1 - m[..., None]) + teal * m[..., None]
            out *= (1 - rim)[..., None]
    # tile joints on the period lines (the art's square tiles)
    jx = wrapdist(X, 0, 2250) * s; jz = wrapdist(Z, 0, 1400) * s
    joint = np.maximum(np.clip(1 - jx / 4, 0, 1), np.clip(1 - jz / 4, 0, 1)) * 0.28
    out *= (1 - joint)[..., None]
    save(out, "r1110-floor-quatrefoil-v2" if VARIANT == "floor" else "r1110-floor-cross-v2")

if "dado" in WHICH:
    W, H = 2451, 4096                        # 1400 along, 2340 up (floor to the rail's top, RC1110)
    s = H / 2340.0
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    U, V = xx / s, 2340 - yy / s             # V: height above the floor
    base = load("r1110-plaster-blue-vein-v1", (W, H))
    base = base / base.reshape(-1, 3).mean(0) * np.array([168, 182, 184], np.float32)
    base *= (1 + 0.025 * noise(H, W, 200, 400, 7))[..., None]
    ink = np.zeros((H, W), np.float32)
    LW = 13.0                                 # line width in px (~6 units, the art's inlay)
    for h in (360, 402, 790, 1560, 1607, 1750, 2290):   # the art's lines (RC1110 west wall)
        ink = np.maximum(ink, line_mask((V - h) * s, LW / 2))
    cu, cv, a, b = 700.0, 1060.0, 560.0, 330.0
    du = (U - cu)
    R = (a * a + b * b) / (2 * b)
    for sign in (1, -1):                      # upper and lower arcs of each pointed lens
        zc = cv - sign * (R - b)
        d = np.hypot(du, V - zc) - R
        arc = (np.abs(du) <= a - 40) & ((V - cv) * sign >= 0)
        ink = np.maximum(ink, line_mask(d * s, LW / 2) * arc)
    # the spark: each arc's end rises to a spike over the join, mirrored below (RC1110)
    pu = ((U + 700) % 1400) - 700              # distance from the join at u 0
    yend = math.sqrt(R * R - (a - 40) ** 2) - (R - b)   # height of the arc ends above the axis
    for sign in (1, -1):
        pts = [(-140, yend), (-60, yend - 10), (0, 230), (60, yend - 10), (140, yend)]
        for (u0, v0), (u1, v1) in zip(pts, pts[1:]):
            p0 = np.array([u0, cv + sign * v0]); p1 = np.array([u1, cv + sign * v1])
            t = np.clip(((pu - p0[0]) * (p1[0] - p0[0]) + (V - p0[1]) * (p1[1] - p0[1])) / np.sum((p1 - p0) ** 2), 0, 1)
            d = np.hypot(pu - (p0[0] + t * (p1[0] - p0[0])), V - (p0[1] + t * (p1[1] - p0[1])))
            ink = np.maximum(ink, line_mask(d * s, LW / 2))
    # the slot: a long rounded groove outlined inside each lens, a little above centre
    sl, sh = 300.0, 36.0
    dd = np.hypot(np.maximum(np.abs(du) - sl, 0), V - (cv + 25)) - sh
    slot = line_mask(dd * s, 4.0)
    groove = np.clip(-dd * s / 3, 0, 1)
    out = base * (1 - 0.7 * ink[..., None]) * (1 - 0.35 * slot[..., None]) * (1 - 0.05 * groove[..., None])
    # soft shading under the rail (the art's darker top band) and above the bottom line
    out *= (1 - 0.12 * ((V > 1750) & (V < 2290)))[..., None]     # the darker plain band under the rail
    out = out[::-1]                          # stored floor-first: OBJ v runs up the wall from the floor
    save(out, "r1110-dado-lens-v2")

if "frieze" in WHICH:
    W, H = 4096, 2498                        # 1410 along, 860 up (-4740 .. -5600)
    s = W / 1410.0
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    U, V = xx / s, 860 - yy / s              # V: height above the frieze's foot
    wood = load("mahogany", (W, H))
    wood = wood / wood.reshape(-1, 3).mean(0) * np.array([58, 50, 44], np.float32)
    ground = np.array([66, 60, 54], np.float32) * (1 + 0.06 * noise(H, W, 30, 30, 9))[..., None]
    out = wood.copy()                        # mouldings and divider: dark wood
    mid, hh = 382.0, 282.0                   # the painted panel: 100 .. 665 up
    panel = (V > mid - hh) & (V < mid + hh) & (np.abs(U - 705) < 705 - 35)
    out[panel] = ground[panel]
    # pale half-stars against each divider: points at the panel's top and bottom corners and one
    # pointing into the panel at mid height, concave sides (RC1111)
    du = np.minimum(U - 35, 1375 - U)        # distance from the nearer divider's face
    dv = np.abs(V - mid) / hh
    star = panel & (du >= 0) & (du < 150) & (dv <= (1 - du / 150) ** 1.8 + 1e-3)
    pale = np.array([176, 178, 170], np.float32) * (1 + 0.05 * noise(H, W, 20, 20, 12))[..., None]
    out[star] = pale[star]
    # the garland: a wavy band of small pale leaf clusters along the panel, one S per panel
    t = (U - 200) / 1010
    cy = mid + 120 * np.sin(2 * math.pi * t - 0.3)
    band = np.exp(-((V - cy) / 70) ** 2) * ((U > 190) & (U < 1220))
    leaves = np.clip(noise(H, W, 12, 12, 13) * 0.7 + noise(H, W, 30, 30, 14) * 0.5 + 0.9, 0, None)
    g = np.clip(band * leaves - 0.35, 0, 1) / 0.65
    out = out * (1 - 0.75 * g[..., None]) + np.array([168, 170, 158], np.float32) * 0.75 * g[..., None]
    # thin pale fillets round the panel
    for h in (mid - hh, mid + hh):
        f = line_mask((V - h) * s, 3)[..., None] * 0.5
        out = out * (1 - f) + 150 * f
    # stored for the band y -4740 .. -5600 with tile height 860: box-mapped row = (height mod 860)/860,
    # so a stored row at height h (above the floor) shows frieze height (h - 4740) mod 860
    rows = np.arange(H, dtype=np.float32) / H * 860       # stored row -> height mod 860
    hf = (rows - (4740 % 860)) % 860                       # height above the frieze's foot
    src = np.clip(((860 - hf) / 860 * H).astype(int), 0, H - 1)   # natural row 0 = top
    out = out[src]
    save(out, "r1110-frieze-panel-v2")

if "coffer" in WHICH:
    # r1110-coffer-v2 : one ceiling cell, 1790 (x) by 1885 (z) between the beams' centre lines (the
    # downlights sit on the beam crossings, triangulated from RC1110/RC1111 at x 2600/11550,
    # z 3100/6870): a grey beam band, a pale stepped moulding, and a recessed warm-brown wood panel.
    W, H = 3890, 4096
    s = W / 1790.0
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    X, Z = xx / s, yy / s
    d = np.minimum.reduce([X, 1790 - X, Z, 1885 - Z])          # distance to the cell edge
    grey = load("stained-grey-plaster", (W, H)) * np.array([0.62, 0.63, 0.62], np.float32)
    pale = np.array([196, 192, 178], np.float32) * (1 + 0.04 * noise(H, W, 30, 30, 21))[..., None]
    wood = load("walnut-figured", (W, H))
    wood = wood / wood.reshape(-1, 3).mean(0) * np.array([150, 104, 62], np.float32)
    out = grey.copy()
    m1 = d >= 150; out[m1] = pale[m1] * 0.92                    # first step of the moulding
    m2 = d >= 230; out[m2] = pale[m2]                            # second step
    m3 = d >= 300; out[m3] = pale[m3] * 0.80                     # its inner bevel, in shade
    m4 = d >= 360; out[m4] = wood[m4]                            # the wood panel
    for e in (150, 230, 300, 360):
        out *= (1 - 0.25 * line_mask((d - e) * s, 2.5))[..., None]
    save(out, "r1110-coffer-v2")
