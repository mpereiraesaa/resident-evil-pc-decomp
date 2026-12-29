"""flags3040.py OUT : the layout ROOM3040's guardhouse floor is generated
from (cams 0, 1, 2, 4: irregular broken pale grey flagstones 400-1100 across
lying on dark earth, narrow uneven soil joints, a few cracked slabs). Used as
the img2img start image for texgen (--wrapped-init), which supplies the
stone and soil surface. One repeat 3000 x 3000 at 1024 px, seamless: the
slabs are the wrapped Voronoi cells of jittered seeds, each shrunk by its
own joint and some split by a crack."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

out = sys.argv[1]
N, UNITS = 1024, 3000.0
rng = np.random.default_rng(3041)
px = N / UNITS

seeds = rng.uniform(0, UNITS, (24, 2))
tiles = np.concatenate([seeds + [dx, dy] for dx in (-UNITS, 0, UNITS) for dy in (-UNITS, 0, UNITS)])
owner = np.tile(np.arange(len(seeds)), 9)
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px
_, idx = cKDTree(tiles).query(np.stack([xx.ravel(), yy.ravel()], -1))
cell = owner[idx].reshape(N, N)

border = np.zeros((N, N), bool)
for axis in (0, 1):
    border |= cell != np.roll(cell, 1, axis)
dist = ndimage.distance_transform_edt(np.tile(~border, (3, 3)))[N:2 * N, N:2 * N] / px


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


joint = (np.array(rng.uniform(10, 26, len(seeds)))[cell] + 7 * noise(18)).clip(6, None)
stone = dist > joint
# a crack across some slabs: a thin dark line along a random direction
crack = np.zeros((N, N), bool)
for k in rng.choice(len(seeds), 10, replace=False):
    cx, cy = seeds[k]
    a = rng.uniform(0, np.pi)
    d = np.abs((xx - cx) * np.sin(a) - (yy - cy) * np.cos(a)) + 6 * noise(8)
    crack |= (cell == k) & (d < 6)
tone = rng.uniform(0.50, 0.68, len(seeds))[cell]
img = np.where(stone & ~crack, tone * (1 + 0.06 * noise(2) + 0.08 * noise(20)), 0.20 + 0.05 * noise(3))
rgb = np.stack([img * 0.96, img, img * 0.94], -1)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, len(seeds), "slabs")
