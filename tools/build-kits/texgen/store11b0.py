"""store11b0.py LIBDIR [wall|floor|both] : ROOM11B0's (the mansion storeroom's) two families.

r11b0-whitewash (4096, one repeat 3000 x 3000): the whitewashed rubble-stone
walls (HD cams 0, 1): a cool pale grey wash (lit ~81/86/87, in shade
~41/44/41) over roughly coursed stones whose joints show only faintly
through it (courses 300-480 high, stones 400-1200 long), clouded with
grey-brown grime that gathers low on the wall and in broad blotches.
Stored upside down like every wall texture (row 0 = the floor end).

r11b0-flagstone (4096, one repeat 3600 x 3600): the floor's large irregular
cool green-grey flags (~41/46/34, highlights ~61/70/57) with thin pale
green joints, as passage11a0.py's paving with its own palette."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

lib = Path(sys.argv[1])
N = 4096
rng = np.random.default_rng(11011)


def noise(sig, shape=(N, N)):
    n = ndimage.gaussian_filter(rng.standard_normal(shape).astype(np.float32), sig, mode="wrap")
    return n / (n.std() + 1e-6)


def wall():
    UNITS = 3000.0
    px = N / UNITS
    joints = np.zeros((N, N), np.float32)
    y = 0.0
    while y < UNITS - 150:                          # courses of uneven height, wrapping
        h = rng.uniform(300, 480)
        h = min(h, UNITS - y) if UNITS - y - h < 250 else h
        r0, r1 = int(y * px), int(min(y + h, UNITS) * px)
        joints[r0 % N, :] = 1
        x = rng.uniform(0, UNITS)
        start = x
        while x < start + UNITS - 300:
            x += rng.uniform(400, 1200)
            c = int(x * px) % N
            joints[r0:r1, c] = 0.45                 # the rubble's vertical joints barely show (cams 0, 1)
        y += h
    # Rubble, not brick: the courses wander up and down along the wall and the
    # joints come and go (cam 1); warp the drawn joints by low-frequency noise.
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    dy = 70 * noise(260) + 5 * noise(60)
    dx = 40 * noise(200)
    joints = ndimage.map_coordinates(joints, [(yy + dy) % N, (xx + dx) % N], order=1, mode="wrap")
    joints *= np.clip(0.8 + 0.45 * noise(140), 0, 1)                 # long, unevenly strong lines
    joints = ndimage.gaussian_filter(joints, 14.0, mode="wrap")       # ~25-unit soft mortar bands (cam 1)
    joints = np.clip(joints / joints.max() * 2.2, 0, 1) * np.clip(0.75 + 0.3 * noise(30), 0.35, 1)
    base = np.array([0.60, 0.64, 0.64], np.float32)
    img = base[None, None] * (1 + 0.012 * noise(1.0) + 0.02 * noise(6) + 0.035 * noise(80))[..., None]
    stone_tone = ndimage.gaussian_filter(rng.standard_normal((N, N)).astype(np.float32), 40, mode="wrap")
    img *= (1 + 0.04 * stone_tone / stone_tone.std())[..., None]   # each stone a slightly different tone
    img *= (1 - 0.38 * joints)[..., None]            # the courses show through the wash (cams 0, 1)
    rows = np.arange(N)[:, None] / N                 # 0 = floor end
    low = np.clip(1 - rows / 0.35, 0, 1) ** 1.5      # grime gathers low on the wall
    blot = np.clip((noise(300) + 0.4 * noise(90) - 0.2) / 1.6, 0, 1) * 0.6
    dirt = np.clip(0.6 * low * np.clip(0.7 + 0.4 * noise(60), 0, 1.3) + 0.35 * blot, 0, 0.7)
    grime = np.array([0.36, 0.35, 0.30], np.float32)
    img = img * (1 - dirt[..., None]) + grime[None, None] * dirt[..., None]
    pits = np.clip(noise(0.7) - 2.3, 0, 1) * 0.3
    img *= (1 - pits)[..., None]
    Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(lib / "r11b0-whitewash.png")


def floor():
    UNITS, G = 3600.0, 3
    pts = np.array([((i + rng.uniform(0.15, 0.85)) / G, (j + rng.uniform(0.15, 0.85)) / G)
                    for i in range(G) for j in range(G)])
    fill = []
    while len(fill) < 8:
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
    wx = xx + 0.0015 * noise(120)
    wy = yy + 0.0015 * noise(120)
    d, idx = tree.query(np.stack([wx.ravel(), wy.ravel()], 1), k=2, workers=-1)
    d = d.reshape(N, N, 2)
    cell = (idx[:, 0] % len(pts)).reshape(N, N)
    gap = (d[..., 1] - d[..., 0]) * UNITS / 2
    JOINT = 5 + 1 * noise(60)
    inside = np.clip((gap - JOINT) / 3, 0, 1)
    tone = rng.normal(0, 0.07, len(pts))[cell]
    grain = 0.06 * noise(0.8) + 0.06 * noise(3) + 0.08 * noise(14) + 0.07 * noise(60)
    STONE = np.array([0.27, 0.31, 0.26], np.float32)
    JOINTC = np.array([0.36, 0.40, 0.31], np.float32)
    s = STONE[None, None] * (1 + tone + grain)[..., None]
    j = JOINTC[None, None] * (1 + 0.08 * noise(4))[..., None]
    out = s * inside[..., None] + j * (1 - inside[..., None])
    Image.fromarray(np.clip(out * 255, 0, 255).astype(np.uint8)).save(lib / "r11b0-flagstone.png")


PART = sys.argv[2] if len(sys.argv) > 2 else "both"   # one per process when memory is short
if PART in ("wall", "both"):
    wall()
if PART in ("floor", "both"):
    floor()
print("done", PART)
