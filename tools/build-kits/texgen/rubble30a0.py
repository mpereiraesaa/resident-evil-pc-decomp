"""rubble30a0.py OUT : the layout the caves' rubble floor is generated from
(HD art of ROOM3080 cams 0-5, ROOM3090 cams 0-6, ROOM30A0 cams 0-7: a jumble
of broken flat slabs 350-1000 across, angular, tipped every way and lying over
one another, dark hollows between them, yellow-green moss on the lit faces).
Used as the img2img start image for texgen (--wrapped-init). One repeat
4000 x 4000 at 1024 px, seamless: angular slabs dropped at random, each a
tilted plane, the highest at each point wins (so they overlap), drawn at
every wrapped offset; shaded from the top left."""
import sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

out = sys.argv[1]
N, UNITS = 1024, 4000.0
rng = np.random.default_rng(30120)
px = N / UNITS
COUNT = 330

yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
# A low bed of dark broken stone under the slabs, so no hole shows through.
bed = ndimage.gaussian_filter(rng.standard_normal((N, N)), 6, mode="wrap")
height = -0.6 + 0.3 * bed / bed.std()
owner = np.full((N, N), -1)
tilts = []
for k in range(COUNT):
    cx, cy = rng.uniform(0, N, 2)
    size = rng.uniform(380, 1000) * px / 2
    sides = rng.integers(4, 6)
    ang = np.sort(rng.uniform(0, 2 * np.pi, sides))
    stretch = rng.uniform(0.55, 1.0)
    turn = rng.uniform(0, np.pi)
    r = size * rng.uniform(0.8, 1.0, sides)
    px_, py_ = r * np.cos(ang), r * np.sin(ang) * stretch
    pts = np.stack([px_ * np.cos(turn) - py_ * np.sin(turn), px_ * np.sin(turn) + py_ * np.cos(turn)], -1)
    tilt = rng.normal(0, 0.9, 2)
    tilts.append(tilt)
    base = rng.uniform(0, 1.0) + 0.4
    for dx in (-N, 0, N):
        for dy in (-N, 0, N):
            ox, oy = cx + dx, cy + dy
            if not (-size < ox < N + size and -size < oy < N + size):
                continue
            mask = Image.new("L", (N, N), 0)
            ImageDraw.Draw(mask).polygon([(ox + a, oy + b) for a, b in pts], fill=1)
            m = np.asarray(mask, bool)
            h = base + (tilt[0] * (xx - ox) + tilt[1] * (yy - oy)) / (size * 2.2)
            win = m & (h > height)
            height[win] = h[win]
            owner[win] = k
empty = owner < 0
# Each slab lit by its own tilt (slopes up to ~1), with fine relief; a slab
# higher toward the light casts a shadow on what lies below it.
slope = np.zeros((COUNT + 1, 2))
slope[:COUNT] = np.array(tilts) * 0.9
sx, sy = slope[owner, 0], slope[owner, 1]
grain = ndimage.gaussian_filter(rng.standard_normal((N, N)), 2.5, mode="wrap") * 1.6 \
    + ndimage.gaussian_filter(rng.standard_normal((N, N)), 1.0, mode="wrap") * 0.5
gyy, gxx = np.gradient(grain * 1.4)
gxx, gyy = gxx + sx, gyy + sy
light = np.array([-0.45, -0.6, 0.66])
light /= np.linalg.norm(light)
nz = 1 / np.sqrt(gxx ** 2 + gyy ** 2 + 1)
shade = np.clip((-gxx * light[0] - gyy * light[1] + light[2]) * nz, 0, 1)
cast = np.zeros((N, N))
for k in range(1, 9):
    cast = np.maximum(cast, np.roll(height, (k, k), (0, 1)) - height - 0.02 * k)
shade *= 1 - 0.7 * np.clip(cast * 4, 0, 1)
edge = np.zeros((N, N), bool)
for axis in (0, 1):
    edge |= owner != np.roll(owner, 1, axis)
hollow = ndimage.gaussian_filter(edge.astype(float), 2.0, mode="wrap")
low = np.clip((height - height.min()) / (np.ptp(height) + 1e-6), 0, 1)
tone = rng.uniform(0.4, 0.65, COUNT)[np.maximum(owner, 0)]
low = np.where(empty, 0.2, low)
img = tone * (0.3 + 0.9 * shade) * (0.55 + 0.45 * low) * (1 - 0.85 * np.clip(hollow * 3, 0, 1))
img[empty] *= 0.35
rgb = np.stack([img * 0.98, img, img * 0.80], -1)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, COUNT, "slabs")
