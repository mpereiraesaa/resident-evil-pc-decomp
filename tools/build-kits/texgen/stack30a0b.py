"""stack30a0b.py OUT (v2: narrower voids, as Codex #504 asked; else as stack30a0.py) : the layout the caves' dry-stacked stone walls are
generated from (HD art of ROOM3080 cams 4-5, ROOM3090 cam 6, ROOM30A0 cam 3:
rough stones 250-800 wide and 200-500 high laid in uneven courses, no mortar,
deep dark voids between them, each stone's face broken into a couple of
facets and lit from the top left). Used as the img2img start image for
texgen (--wrapped-init), which supplies the stone and moss. One repeat
4000 x 4000 at 1024 px, seamless: courses of random height, each split into
stones of random width at its own offset, the grid warped by wrapped noise
so no joint runs straight, each stone shrunk by a ragged void."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
N, UNITS = 1024, 4000.0
rng = np.random.default_rng(30100)
px = N / UNITS


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


def split(lo, hi):
    """Random lengths in [lo, hi] rescaled to fill one repeat exactly."""
    sizes = []
    while sum(sizes) < UNITS:
        sizes.append(rng.uniform(lo, hi))
    sizes = np.array(sizes) * UNITS / sum(sizes)
    return np.concatenate([[0], np.cumsum(sizes)])


yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px
wy = (yy + 55 * noise(40)) % UNITS
rows = split(220, 520)
row = np.searchsorted(rows, wy, side="right") - 1
cell = np.zeros((N, N), int)
count = 0
for r in range(len(rows) - 1):
    edges = split(260, 800)
    shift = rng.uniform(0, UNITS)
    here = row == r
    wx = (xx[here] + shift + 45 * noise(30)[here]) % UNITS
    cell[here] = count + np.searchsorted(edges, wx, side="right") - 1
    count += len(edges) - 1

border = np.zeros((N, N), bool)
for axis in (0, 1):
    border |= cell != np.roll(cell, 1, axis)
dist = ndimage.distance_transform_edt(np.tile(~border, (3, 3)))[N:2 * N, N:2 * N] / px

void = (np.array(rng.uniform(8, 24, count))[cell] + 7 * noise(6) + 2 * noise(1.5)).clip(4, None)
stone = ndimage.gaussian_filter((dist > void).astype(float), 1.2, mode="wrap") > 0.5
# Facets: each stone a tilted plane broken along a random ridge into two,
# a rounded pillow toward its middle, and coarse and fine relief.
gx, gy = rng.normal(0, 0.9, (2, count))
hx, hy = rng.normal(0, 0.9, (2, count))
angle = rng.uniform(0, np.pi, count)
side = (np.cos(angle)[cell] * xx + np.sin(angle)[cell] * yy)
side = side - ndimage.mean(side, cell, np.arange(count))[cell]
plane_a = gx[cell] * xx / 220 + gy[cell] * yy / 220
plane_b = hx[cell] * xx / 220 + hy[cell] * yy / 220
height = np.where(side > 0, plane_a, plane_b)
height = height - ndimage.mean(height, cell, np.arange(count))[cell]
height += np.sqrt(np.clip(dist - void, 0, None) / 60) * 1.6
height += 0.35 * noise(16) + 0.08 * noise(3)
hs = ndimage.gaussian_filter(height, 1.0, mode="wrap")
gyy, gxx = np.gradient(hs * 35)
light = np.array([-0.45, -0.6, 0.66])
light /= np.linalg.norm(light)
nz = 1 / np.sqrt(gxx ** 2 + gyy ** 2 + 1)
shade = np.clip((-gxx * light[0] - gyy * light[1] + light[2]) * nz, 0, 1)
tone = rng.uniform(0.35, 0.62, count)[cell]
img = np.where(stone, tone * (0.3 + 0.95 * shade) * (1 + 0.06 * noise(1.5)), 0.08)
rgb = np.stack([img * 0.98, img, img * 0.82], -1)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, count, "stones in", len(rows) - 1, "courses")
