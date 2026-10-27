"""rubble3010.py OUT : the layout ROOM3010's basin walls are generated from
(cams 0, 2, 4: rounded and roughly squared dark granite rubble in irregular
courses, close-packed, with dark joints). Used as the img2img start image
for texgen, which supplies the photographic surface. One repeat 2400 x 2400
at 1024 px, seamless: stones are the cells of seeds laid along courses
(stretched along them), shrunk by a joint and domed."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

out = sys.argv[1]
N, UNITS = 1024, 2400.0
rng = np.random.default_rng(3013)
px = N / UNITS
STRETCH = 1.6                                # stones are longer than they are high

seeds = []
y = 0.0
while y < UNITS - 300:
    course = rng.uniform(380, 560)
    if UNITS - (y + course) < 380:
        course = UNITS - y
    x = rng.uniform(0, 400)
    start = x
    while x < start + UNITS - 0.9 * course:
        seeds.append((x % UNITS, y + course / 2 + rng.normal(0, course * 0.12)))
        x += rng.uniform(0.9, 2.0) * course
    y += course
seeds = np.array(seeds)
tiles = np.concatenate([seeds + [dx, dy] for dx in (-UNITS, 0, UNITS) for dy in (-UNITS, 0, UNITS)])
owner = np.tile(np.arange(len(seeds)), 9)
tree = cKDTree(tiles * [1 / STRETCH, 1])
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px
_, idx = tree.query(np.stack([xx.ravel() / STRETCH, yy.ravel()], -1))
cell = owner[idx].reshape(N, N)

# Distance from each pixel to its cell's border, in room units (wrapping).
border = np.zeros((N, N), bool)
for axis in (0, 1):
    border |= cell != np.roll(cell, 1, axis)
big = np.tile(~border, (3, 3))
dist = ndimage.distance_transform_edt(big)[N:2 * N, N:2 * N] / px
noise = ndimage.gaussian_filter(rng.standard_normal((N, N)), 25, mode="wrap")
JOINT = 15 + 8 * noise / noise.std()
inside = dist > JOINT
# Round the corners: an opening by a disk ~45 units across (wrapping).
r = 7
disk = np.hypot(*np.mgrid[-r:r + 1, -r:r + 1]) <= r
inside = ndimage.binary_opening(np.tile(inside, (3, 3)), structure=disk)[N:2 * N, N:2 * N]
rim = ndimage.distance_transform_edt(np.tile(inside, (3, 3)))[N:2 * N, N:2 * N] / px
dome = np.sqrt(np.clip(rim / 130, 0, 1))
tone = rng.uniform(0.20, 0.38, len(seeds))[cell]

height = np.where(inside, 0.2 + dome, 0)
hs = ndimage.gaussian_filter(height, 0.8, mode="wrap")
gy, gx = np.gradient(hs * 45)
light = np.array([-0.4, -0.6, 0.7])
light /= np.linalg.norm(light)
nz = 1 / np.sqrt(gx ** 2 + gy ** 2 + 1)
shade = np.clip((-gx * light[0] - gy * light[1] + light[2]) * nz, 0, 1)
grain = ndimage.gaussian_filter(rng.standard_normal((N, N)), 0.8, mode="wrap") * 0.05
img = np.where(inside, tone * (0.55 + 0.6 * shade) + grain, 0.04)
rgb = np.stack([img, img, img * 0.96], -1)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, len(seeds), "stones")
