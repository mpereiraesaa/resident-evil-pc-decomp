"""vine4080.py OUT : the layout ROOM4080's vine-hung walls are generated from
(HD art cams 0-2, 7): pale cream-green vertical boards 120-200 wide with
thin dark seams, and dark green ivy hanging down them in strands (a
brown stem with overlapping leaves either side), thickest at the top of
the repeat and thinning toward the bottom. Used as the img2img start image
for texgen (--wrapped-init). One repeat 2000 x 2000 at 1024 px, seamless
across; the picture's top is up the wall (the wall tile repeats every 2000,
so the strands restart at each repeat, like the art's layered growth)."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
N = 1024
rng = np.random.default_rng(40800)


def noise(sig, shape=(N, N)):
    n = ndimage.gaussian_filter(rng.standard_normal(shape), sig, mode="wrap")
    return n / n.std()


# The boards.
edges = [0]
while edges[-1] < N:
    edges.append(edges[-1] + int(rng.uniform(62, 102)))
edges[-1] = N
xx = np.arange(N)
board = np.searchsorted(edges, xx, side="right") - 1
tone = rng.uniform(0.82, 1.0, len(edges))[board]
grain = noise(1.0, (N, N))
grain = ndimage.gaussian_filter(rng.standard_normal((N, N)), (30, 0.8), mode="wrap")
wall = np.array([0.66, 0.66, 0.50]) * tone[None, :, None] * (1 + 0.05 * (grain / grain.std())[..., None])
seam = np.zeros(N)
for e in edges:
    seam[max(0, e - 2):e + 2] = 1
wall = wall * (1 - 0.6 * seam[None, :, None])
# The ivy, on a 3-wide canvas folded so the strands wrap across.
ivy = Image.new("L", (3 * N, N), 0)
stem = Image.new("L", (3 * N, N), 0)
d, s = ImageDraw.Draw(ivy), ImageDraw.Draw(stem)
for _ in range(34):
    x = rng.uniform(N, 2 * N)
    length = rng.uniform(0.45, 1.0) * N
    y = 0.0
    while y < length:
        x += rng.normal(0, 3)
        s.line((x, y, x, y + 8), fill=255, width=3)
        if rng.random() < 0.55:                                   # a leaf on either side
            side = rng.choice([-1, 1])
            lw, lh = rng.uniform(16, 30), rng.uniform(12, 22)
            cx, cy = x + side * lw * 0.6, y + rng.uniform(-4, 4)
            d.ellipse((cx - lw / 2, cy - lh / 2, cx + lw / 2, cy + lh / 2), fill=int(rng.uniform(150, 255)))
        y += 8
ivy_a = np.asarray(ivy.filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255
stem_a = np.asarray(stem.filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255
ivy_a = np.clip(sum(ivy_a[:, k * N:(k + 1) * N] for k in range(3)), 0, 1)[..., None]
stem_a = np.clip(sum(stem_a[:, k * N:(k + 1) * N] for k in range(3)), 0, 1)[..., None]
leaf = np.array([0.10, 0.20, 0.10]) * (1 + 0.25 * noise(2)[..., None])
img = wall * (1 - ivy_a) + leaf * ivy_a
img = img * (1 - stem_a) + np.array([0.30, 0.20, 0.10]) * stem_a
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out, len(edges) - 1, "boards")
