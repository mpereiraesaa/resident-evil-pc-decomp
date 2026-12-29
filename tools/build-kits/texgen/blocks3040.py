"""blocks3040.py OUT : the layout ROOM3040's guardhouse walls are generated from (cams 1, 2, 4:
big squared grey stone blocks in regular courses about 450 high,
blocks 700-1100 long, dark joints, bevelled, each block its own tone). Used as
the img2img start image for texgen (--wrapped-init), which supplies the
weathered surface. One repeat 2700 x 2700 at 1024 px, seamless (every
course wraps, joints placed on a wrapping row)."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
N, UNITS = 1024, 2700.0
COURSE = 450.0
rng = np.random.default_rng(3040)
px = N / UNITS

rows = int(UNITS // COURSE)
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px
row = np.minimum((yy // COURSE).astype(int), rows - 1)
block = np.zeros((N, N), np.int32)
dist = np.full((N, N), 1e9, np.float32)
count = 0
for r in range(rows):
    cuts, x = [], rng.uniform(0, 400)
    while True:
        cuts.append(x)
        x += rng.uniform(700, 1100)
        if x > cuts[0] + UNITS - 650:
            break
    cuts = np.array(cuts)
    sel = row == r
    xr = xx[sel]
    rel = (xr[:, None] - cuts[None, :]) % UNITS
    k = rel.argmin(axis=1)
    d_left = rel[np.arange(len(xr)), k]
    d_right = (cuts[(k + 1) % len(cuts)] - xr) % UNITS
    block[sel] = count + k
    y0 = r * COURSE
    d_vert = np.minimum(yy[sel] - y0, y0 + COURSE - yy[sel])
    dist[sel] = np.minimum(np.minimum(d_left, d_right), d_vert)
    count += len(cuts)


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)).astype(np.float32), sig, mode="wrap")
    return n / (n.std() + 1e-6)


JOINT = 12 + 4 * noise(20)
inside = np.clip((dist - JOINT) / 2.0, 0, 1)
bevel = np.clip((dist - JOINT) / 60, 0, 1) ** 0.5
tone = rng.uniform(0.40, 0.58, count)[block]
grain = 0.04 * noise(1) + 0.04 * noise(6)
stain = 0.10 * np.clip(noise(40), -1, 2)
s = tone * (1 + grain - stain) * (0.75 + 0.25 * bevel)
img = s * inside + 0.06 * (1 - inside)
rgb = np.stack([img * 1.02, img, img * 0.94], -1)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, count, "blocks")
