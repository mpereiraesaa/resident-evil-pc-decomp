"""coping3010.py OUT : ROOM3010's dressed coping (cams 0, 4, 5): big coursed
blocks of rough dark grey granite, 500-1000 long in courses 400 high, pitted
chiselled faces, worn arrises and thin dark joints. One repeat 2400 x 2400 at
4096 px, seamless (every course wraps, block joints placed on a wrapping
row), per-block tone, granite speckle and a dull bevel."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
N, UNITS = 4096, 2400.0
rng = np.random.default_rng(3011)
px = N / UNITS


def noise(sig, shape=(N, N)):
    n = ndimage.gaussian_filter(rng.standard_normal(shape).astype(np.float32), sig, mode="wrap")
    return n / (n.std() + 1e-6)


COURSE = 400.0
rows = int(UNITS // COURSE)
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px      # room units
row = np.minimum((yy // COURSE).astype(int), rows - 1)
block = np.zeros((N, N), np.int32)
dist = np.full((N, N), 1e9, np.float32)
count = 0
for r in range(rows):
    # joints along the row: lengths 500-1000 that wrap exactly onto UNITS
    cuts, x = [], rng.uniform(0, 400)
    while True:
        cuts.append(x)
        x += rng.uniform(500, 1000)
        if x > cuts[0] + UNITS - 450:
            break
    cuts = np.array(cuts)
    sel = row == r
    xr = xx[sel]
    rel = (xr[:, None] - cuts[None, :]) % UNITS
    k = rel.argmin(axis=1)                                 # the last joint before x
    d_left = rel[np.arange(len(xr)), k]
    nxt = (k + 1) % len(cuts)
    d_right = (cuts[nxt] - xr) % UNITS
    block[sel] = count + k
    y0 = r * COURSE
    d_vert = np.minimum(yy[sel] - y0, y0 + COURSE - yy[sel])
    dist[sel] = np.minimum(np.minimum(d_left, d_right), d_vert)
    count += len(cuts)

JOINT = 9 + 4 * noise(30)
chip = 14 * np.clip(noise(4) - 1.1, 0, None)
inside = np.clip((dist - JOINT - chip) / 2.5, 0, 1)
bevel = np.clip((dist - JOINT - chip) / 40, 0, 1) ** 0.6

tone = rng.normal(0, 0.07, count)[block]
grain = 0.10 * noise(0.7) + 0.08 * noise(2) + 0.07 * noise(8) + 0.06 * noise(30)
speck = 0.18 * (np.clip(noise(0.6) - 1.6, 0, 1)) - 0.14 * (np.clip(-noise(0.6) - 1.7, 0, 1))
pits = np.clip(noise(1.5) - 2.0, 0, 1) * 0.6
STONE = np.array([0.34, 0.35, 0.33], np.float32)
JOINTC = np.array([0.05, 0.05, 0.045], np.float32)
s = STONE[None, None] * (1 + tone + grain + speck - pits)[..., None] * (0.7 + 0.3 * bevel)[..., None]
a = s * inside[..., None] + JOINTC[None, None] * (1 - inside[..., None])
Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).save(out)
print(out, count, "blocks")
