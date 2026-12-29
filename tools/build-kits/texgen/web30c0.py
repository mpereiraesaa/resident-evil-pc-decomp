"""web30c0.py OUT : the layout ROOM30C0's web-covered floor is generated from
(HD art, cams 0-4: a matted sheet of pale grey-brown spider silk over the
rock, torn into rounded holes 80-500 across that show the dark floor below,
loose strands drawn across it). Used as the img2img start image for texgen
(--wrapped-init). One repeat 4000 x 4000 at 1024 px, seamless: the holes are
the wrapped Voronoi cells of seeds of mixed spacing, each opened to a
rounded hole by the distance to its border; the silk between them is
thicker where three cells meet; straight strands wrap across."""
import sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree

out = sys.argv[1]
N, UNITS = 1024, 4000.0
rng = np.random.default_rng(30120)
px = N / UNITS


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


# Mixed spacing: a few big holes among many small ones.
count = 300
seeds = rng.uniform(0, UNITS, (count, 2))
tiles = np.concatenate([seeds + [dx, dy] for dx in (-UNITS, 0, UNITS) for dy in (-UNITS, 0, UNITS)])
owner = np.tile(np.arange(count), 9)
weight = np.tile(rng.uniform(0, 140, count), 9)       # power-diagram style: bigger cells for some
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px
pts = np.stack([xx.ravel(), yy.ravel()], -1)
d, idx = cKDTree(tiles).query(pts, k=6)
score = d - weight[idx]
cell = owner[idx[np.arange(len(pts)), score.argmin(1)]].reshape(N, N)
border = np.zeros((N, N), bool)
for axis in (0, 1):
    border |= cell != np.roll(cell, 1, axis)
dist = ndimage.distance_transform_edt(np.tile(~border, (3, 3)))[N:2 * N, N:2 * N] / px
silk_width = (11 + 5 * noise(12)).clip(4, None)
hole = np.clip((dist - silk_width) / 28, 0, 1) ** 0.7              # 0 on the silk, 1 deep in a hole
silk = 1 - hole
silk = silk * (0.8 + 0.2 * noise(6))
# Loose strands across the sheet, wrapping at the repeat.
strands = Image.new("L", (3 * N, 3 * N), 0)
s = ImageDraw.Draw(strands)
for _ in range(60):
    x0, y0 = rng.uniform(N, 2 * N, 2)
    a = rng.uniform(0, np.pi)
    length = rng.uniform(150, 600)
    s.line((x0, y0, x0 + np.cos(a) * length, y0 + np.sin(a) * length), fill=int(rng.uniform(40, 100)), width=1)
st = np.asarray(strands, np.float32) / 255
st = sum(st[i * N:(i + 1) * N, j * N:(j + 1) * N] for i in range(3) for j in range(3))
rock = 0.07 * (1 + 0.4 * noise(6))
img = rock * hole + 0.55 * silk + 0.8 * np.clip(st, 0, 1)
rgb = np.stack([img * 0.95, img * 0.9, img * 0.72], -1)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, count, "holes")
