"""cave3070.py OUT [floor] : the layout the cave family's rock is generated
from (ROOM3070's original views, cams 0-6: big craggy chunks of rock 300-1100
across, irregular, deep dark cracks between them, each chunk faceted and lit
from the top left). Used as the img2img start image for texgen
(--wrapped-init), which supplies the mossy surface. With `floor` the chunks
are flatter and wider, as broken slabs (the caves' floors). One repeat
4000 x 4000 at 1024 px, seamless: the chunks are the wrapped Voronoi cells of
jittered seeds; each gets a tilted plane plus noise for its facets, then is
shrunk by its crack."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

out = sys.argv[1]
floor = len(sys.argv) > 2 and sys.argv[2] == "floor"
N, UNITS = 1024, 4000.0
rng = np.random.default_rng(3071 if floor else 3070)
px = N / UNITS

count = 40 if floor else 60
seeds = rng.uniform(0, UNITS, (count, 2))
stretch = np.array([1.0, 0.7]) if not floor else np.array([1.0, 1.0])
tiles = np.concatenate([seeds + [dx, dy] for dx in (-UNITS, 0, UNITS) for dy in (-UNITS, 0, UNITS)])
owner = np.tile(np.arange(count), 9)
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px
_, idx = cKDTree(tiles * stretch).query(np.stack([xx.ravel(), yy.ravel()], -1) * stretch)
cell = owner[idx].reshape(N, N)

border = np.zeros((N, N), bool)
for axis in (0, 1):
    border |= cell != np.roll(cell, 1, axis)
dist = ndimage.distance_transform_edt(np.tile(~border, (3, 3)))[N:2 * N, N:2 * N] / px


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


crack = (np.array(rng.uniform(15, 45, count))[cell] + 12 * noise(10)).clip(8, None)
rock = dist > crack
# Facets: each chunk a tilted plane, plus coarse and fine relief.
gx, gy = rng.normal(0, 1.0 if not floor else 0.4, (2, count))
height = gx[cell] * xx / 400 + gy[cell] * yy / 400
height = height - ndimage.mean(height, cell, np.arange(count))[cell]
height += np.sqrt(np.clip(dist - crack, 0, None) / 80) * (2.0 if not floor else 0.8)
height += 0.6 * noise(14) + 0.25 * noise(4)
hs = ndimage.gaussian_filter(height, 1.0, mode="wrap")
gyy, gxx = np.gradient(hs * 35)
light = np.array([-0.45, -0.6, 0.66])
light /= np.linalg.norm(light)
nz = 1 / np.sqrt(gxx ** 2 + gyy ** 2 + 1)
shade = np.clip((-gxx * light[0] - gyy * light[1] + light[2]) * nz, 0, 1)
tone = rng.uniform(0.35, 0.6, count)[cell]
img = np.where(rock, tone * (0.35 + 0.9 * shade) * (1 + 0.06 * noise(1.5)), 0.05)
rgb = np.stack([img * 0.98, img, img * 0.82], -1)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, count, "chunks", "floor" if floor else "wall")
