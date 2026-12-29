"""paving3010.py OUT : ROOM3010's crazy paving (cams 1, 4, 5, 6, 7): pale grey
limestone slabs of very mixed size, big rounded ones 600-900 across among small
angular fill pieces, dark soil joints with patches of moss. One repeat
3600 x 3600 at 4096 px, seamless: a wrapping Voronoi of jittered seeds warped
by noise, per-slab tone (some darker, damp), grain, pits and a dull bevel."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

out = sys.argv[1]
N, UNITS = 4096, 3600.0
rng = np.random.default_rng(3010)


def noise(sig, shape=(N, N)):
    n = ndimage.gaussian_filter(rng.standard_normal(shape).astype(np.float32), sig, mode="wrap")
    return n / (n.std() + 1e-6)


# Seeds: a jittered grid (even sizes), then relaxed a little so slabs are not slivers.
G = 5
pts = np.array([((i + rng.uniform(0.15, 0.85)) / G, (j + rng.uniform(0.15, 0.85)) / G)
                for i in range(G) for j in range(G)])
pts = pts[rng.random(len(pts)) > 0.15]            # bigger slabs where seeds drop out
fill = []                                         # and smaller fill pieces in the gaps
while len(fill) < 34:
    q = rng.random(2)
    near = np.concatenate([pts] + ([np.array(fill)] if fill else []))
    dq = np.abs(near - q)
    dq = np.minimum(dq, 1 - dq)                   # wrapping distance
    if np.hypot(dq[:, 0], dq[:, 1]).min() > 0.30 / G:
        fill.append(q)
pts = np.concatenate([pts, np.array(fill)])
tiles = np.concatenate([pts + (dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
tree = cKDTree(tiles)
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N
warp = 0.006                                     # low-frequency only: edges bend, they do not fray
wx = xx + warp * noise(90) + 0.0025 * noise(25)
wy = yy + warp * noise(90) + 0.0025 * noise(25)
d, idx = tree.query(np.stack([wx.ravel(), wy.ravel()], 1), k=2, workers=-1)
d = d.reshape(N, N, 2)
cell = (idx[:, 0] % len(pts)).reshape(N, N)
gap = (d[..., 1] - d[..., 0]) * UNITS / 2          # distance to the cell edge, in units
JOINT = 21 + 8 * noise(40)                         # half-width of the joint, ~14-30 units
chip = 10 * np.clip(noise(5) - 1.2, 0, None)       # the odd chipped arris eats into the slab
inside = np.clip((gap - JOINT - chip) / 3, 0, 1)
bevel = np.clip((gap - JOINT - chip) / 45, 0, 1) ** 0.5

tone = (rng.normal(0, 0.09, len(pts)) - 0.25 * (rng.random(len(pts)) < 0.18))[cell]
warm = rng.normal(0, 0.015, len(pts))[cell]
grain = 0.09 * noise(0.8) + 0.07 * noise(2.5) + 0.06 * noise(10) + 0.05 * noise(40)
# each slab lies at its own slight tilt: a gentle ramp of light across it, so the faces read angular
gx, gy = rng.normal(0, 1, len(pts))[cell], rng.normal(0, 1, len(pts))[cell]
cx = (pts[:, 0][cell] - xx + 0.5) % 1 - 0.5
cy = (pts[:, 1][cell] - yy + 0.5) % 1 - 0.5
tilt = 0.9 * (gx * cx + gy * cy) * G
pits = np.clip(noise(1.2) - 2.2, 0, 1) * 0.5
# a few fine cracks across slabs
cracks = np.zeros((N, N), np.float32)
for _ in range(40):
    x, y, ang = rng.uniform(0, N), rng.uniform(0, N), rng.uniform(0, np.pi)
    for _ in range(int(rng.uniform(40, 160))):
        ang += rng.normal(0, 0.3)
        x, y = (x + 2 * np.cos(ang)) % N, (y + 2 * np.sin(ang)) % N
        cracks[int(y), int(x)] = 1
cracks = np.clip(ndimage.gaussian_filter(cracks, 0.9, mode="wrap") * 3, 0, 1) * inside

STONE = np.array([0.58, 0.58, 0.55], np.float32)
SOIL = np.array([0.07, 0.07, 0.06], np.float32)
MOSS = np.array([0.20, 0.25, 0.12], np.float32)
s = STONE[None, None] * (1 + tone + grain + tilt * 0.12 - pits - 0.45 * cracks)[..., None] * (0.72 + 0.28 * bevel)[..., None]
s[..., 0] *= 1 + warm
s[..., 2] *= 1 - warm
soil = SOIL[None, None] * (1 + 0.25 * noise(2))[..., None]
# moss: in the joints where a slow noise is high, and creeping onto slab edges there
patch = np.clip((noise(60) + 0.6 * noise(12) - 0.4) / 0.8, 0, 1)
fuzz = np.clip(noise(1.5) * 0.5 + 0.5, 0, 1)
soil = soil * (1 - patch[..., None] * 0.9) + (MOSS[None, None] * (0.7 + 0.5 * fuzz[..., None])) * patch[..., None] * 0.9
edge = np.clip(1 - (gap - JOINT) / 60, 0, 1) * patch * (fuzz > 0.45)
s = s * (1 - 0.6 * edge[..., None]) + MOSS[None, None] * 0.6 * edge[..., None]
a = s * inside[..., None] + soil * (1 - inside[..., None])
Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).save(out)
print(out, len(pts), "slabs")
