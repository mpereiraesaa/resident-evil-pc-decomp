"""passage11a0.py LIBDIR : ROOM11A0's (the roofed garden passage's) two families.

r11a0-plaster (4096, one repeat 3000 across x 3600 up: floor to coping): the passage's stained stone
plaster (HD cams 0-3): warm beige-grey (lit ~101/95/82, highlights
~127/121/108), clouded with brown-grey grime (~72/62/48) and streaked by long
soft drips running down from the coping; faint mottling and pores. Stored
upside down like every wall texture (row 0 = the floor end), seamless.

r11a0-crazy-paving (4096, one repeat 3600 x 3600): the sunken walk's crazy
paving (cams 1-3): large irregular dark olive-brown stones (the art's
~19/16/3 in shadow) among smaller fill pieces, thin lighter yellow-green
joints (~37/35/19), a little moss creeping from them. paving3010.py's
wrapping Voronoi, re-coloured and with thinner joints."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

lib = Path(sys.argv[1])
N = 4096
rng = np.random.default_rng(11010)


def noise(sig, shape=(N, N)):
    n = ndimage.gaussian_filter(rng.standard_normal(shape).astype(np.float32), sig, mode="wrap")
    return n / (n.std() + 1e-6)


# --- r11a0-plaster ----------------------------------------------------------------
def plaster():
    base = np.array([0.66, 0.625, 0.555], np.float32)
    grime_c = np.array([0.40, 0.345, 0.27], np.float32)
    img = base[None, None] * (1 + 0.012 * noise(1.2) + 0.03 * noise(8) + 0.05 * noise(60))[..., None]
    cloud = np.clip(0.5 + 0.5 * noise(260), 0, 1) ** 2 * 0.5      # soft, large, low contrast
    drips = np.zeros((N, N), np.float32)
    for _ in range(95):                                # drips run down from the top (row N-1 is the coping end here)
        x = rng.uniform(0, N)
        ln = min(rng.exponential(1500) + 500, 4000)
        w = rng.uniform(25, 160)
        st = rng.uniform(0.2, 0.95)
        top = N - 1 - rng.exponential(250)
        ys = np.arange(int(top), int(max(top - ln, 0)), -1)
        if not len(ys):
            continue
        t = (top - ys) / ln
        xs = x + np.cumsum(rng.normal(0, 0.6, len(ys)))
        for k, (yv, xv) in enumerate(zip(ys, xs)):
            wv = w * (1 - 0.5 * t[k])
            cols = np.arange(int(xv - 2 * wv), int(xv + 2 * wv) + 1)
            ramp = min(1.0, (top - yv) / 180 + 0.15)        # fade in under the coping, no hard start line
            v = st * ramp * (1 - t[k]) ** 0.8 * np.exp(-((cols - xv) / wv) ** 2)
            drips[yv, cols % N] = np.maximum(drips[yv, cols % N], v)
    drips = ndimage.gaussian_filter(drips, (40, 12), mode="wrap") * 1.6
    a = np.clip(0.45 * cloud + 0.75 * drips, 0, 0.85)[..., None] * np.clip(1 + 0.2 * noise(3), 0.6, 1.4)[..., None]
    img = img * (1 - a) + grime_c[None, None] * a
    pores = np.clip(noise(0.7) - 2.4, 0, 1) * 0.35
    img *= (1 - pores)[..., None]
    Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(lib / "r11a0-plaster.png")

# --- r11a0-crazy-paving -----------------------------------------------------------
def paving():
    UNITS, G = 3600.0, 3
    pts = np.array([((i + rng.uniform(0.15, 0.85)) / G, (j + rng.uniform(0.15, 0.85)) / G)
                    for i in range(G) for j in range(G)])
    pts = pts[rng.random(len(pts)) > 0.1]
    fill = []
    while len(fill) < 9:
        q = rng.random(2)
        near = np.concatenate([pts] + ([np.array(fill)] if fill else []))
        dq = np.abs(near - q)
        dq = np.minimum(dq, 1 - dq)
        if np.hypot(dq[:, 0], dq[:, 1]).min() > 0.33 / G:
            fill.append(q)
    pts = np.concatenate([pts, np.array(fill)])
    tiles = np.concatenate([pts + (dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
    tree = cKDTree(tiles)
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N
    wx = xx + 0.0015 * noise(120)                         # straight angular edges, as the art
    wy = yy + 0.0015 * noise(120)
    d, idx = tree.query(np.stack([wx.ravel(), wy.ravel()], 1), k=2, workers=-1)
    d = d.reshape(N, N, 2)
    cell = (idx[:, 0] % len(pts)).reshape(N, N)
    gap = (d[..., 1] - d[..., 0]) * UNITS / 2
    JOINT = 5 + 1 * noise(60)                              # thin joints (cams 1, 3)
    inside = np.clip((gap - JOINT) / 3, 0, 1)
    bevel = np.clip((gap - JOINT) / 30, 0, 1) ** 0.5
    tone = rng.normal(0, 0.12, len(pts))[cell]
    hue = rng.normal(0, 0.05, len(pts))[cell]
    grain = 0.08 * noise(0.8) + 0.07 * noise(3) + 0.08 * noise(14) + 0.06 * noise(50)
    STONE = np.array([0.23, 0.21, 0.09], np.float32)
    JOINTC = np.array([0.31, 0.31, 0.15], np.float32)
    MOSS = np.array([0.20, 0.27, 0.09], np.float32)
    s = STONE[None, None] * (1 + tone + grain)[..., None] * (0.8 + 0.2 * bevel)[..., None]
    s[..., 1] *= 1 + hue
    j = JOINTC[None, None] * (1 + 0.08 * noise(4))[..., None]
    patch = np.clip((noise(70) + 0.5 * noise(15) - 0.6) / 0.8, 0, 1)
    edge = np.clip(1 - (gap - JOINT) / 50, 0, 1) * patch
    s = s * (1 - 0.5 * edge[..., None]) + MOSS[None, None] * 0.5 * edge[..., None]
    out = s * inside[..., None] + j * (1 - inside[..., None])
    Image.fromarray(np.clip(out * 255, 0, 255).astype(np.uint8)).save(lib / "r11a0-crazy-paving.png")

PART = sys.argv[2] if len(sys.argv) > 2 else "both"   # plaster | paving | both (one per process when memory is short)
if PART in ("plaster", "both"):
    plaster()
if PART in ("paving", "both"):
    paving()
print("done", PART)
