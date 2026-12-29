"""stripes6190.py OUT : ROOM6190's wallpaper, one picture floor to ceiling
(tile [2700, 5400], 4096 px square, so a texel is twice as tall as wide):
navy paper with groups of white stripes (a broad stripe between two thin
lines, cams 0, 1), five repeats across, a faint printed weave in the navy,
age stains, and two patches torn away to the orange-brown plaster with a
pale ragged paper edge (cam 1, mid to upper wall). Wraps left to right."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
N = 4096
REPEATS = 5
rng = np.random.default_rng(6190)

u = (np.arange(N) / N * REPEATS) % 1.0           # position across one repeat


def band(lo, hi, soft=0.0015):
    return np.clip((u - lo) / soft + 0.5, 0, 1) * np.clip((hi - u) / soft + 0.5, 0, 1)


white = np.maximum.reduce([band(0.24, 0.265), band(0.295, 0.405), band(0.435, 0.46), band(0.49, 0.535)])
navy = np.array([60, 62, 84], np.float32)   # greyed: the lit art reads lavender-grey (cam 1)
cream = np.array([176, 178, 184], np.float32)
row = navy * (1 - white[:, None]) + cream * white[:, None]
img = np.repeat(row[None, :, :], N, axis=0)

# a faint printed weave in the navy and paper grain everywhere
weave = (np.sin(np.arange(N) * 2 * np.pi * 700 / N)[None, :] * np.sin(np.arange(N) * 2 * np.pi * 350 / N)[:, None])
grain = ndimage.gaussian_filter(rng.standard_normal((N, N)), 1.2, mode="wrap")
img *= (1 + 0.02 * weave[..., None] * (1 - white[None, :, None]) + 0.05 * grain[..., None])
# age: broad soft stains, darker toward the floor and under the cornice
stain = ndimage.gaussian_filter(rng.standard_normal((N // 8, N // 8)), 6, mode="wrap")
stain = np.kron(stain / stain.std(), np.ones((8, 8)))
v = np.linspace(0, 1, N)[:, None]
age = 1 - 0.07 * np.clip(stain, 0, 3) - 0.10 * np.exp(-((1 - v) / 0.08) ** 2) - 0.06 * np.exp(-(v / 0.05) ** 2)
img *= age[..., None]

# torn patches: plaster showing through a ragged pale edge
mask = Image.new("L", (N, N), 0)
edge = Image.new("L", (N, N), 0)
for cx, cy, r in ((0.22, 0.34, 300), (0.74, 0.55, 220)):
    ang = np.linspace(0, 2 * np.pi, 90, endpoint=False)
    rad = r * (1 + 0.5 * ndimage.gaussian_filter1d(rng.uniform(-1, 1, 90), 2.5, mode="wrap") * 2.2
               + 0.05 * rng.uniform(-1, 1, 90))
    pts = [(cx * N + q * np.cos(a), cy * N + 0.5 * q * np.sin(a)) for a, q in zip(ang, rad)]
    ImageDraw.Draw(edge).polygon(pts, fill=255)
    pts = [(cx * N + (q - 26) * np.cos(a), cy * N + 0.5 * (q - 26) * np.sin(a)) for a, q in zip(ang, rad)]
    ImageDraw.Draw(mask).polygon(pts, fill=255)
m = np.asarray(mask.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 255
e = np.asarray(edge.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 255
plaster = np.array([150, 92, 56], np.float32) * (1 + 0.12 * ndimage.gaussian_filter(rng.standard_normal((N, N)), 3, mode="wrap"))[..., None]
img = img * (1 - e) + np.array([196, 186, 168], np.float32) * (e - m) + plaster * m
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
