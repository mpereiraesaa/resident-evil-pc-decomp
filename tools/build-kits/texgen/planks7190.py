"""planks7190.py SRC OUT : ROOM7190's worn plank floor (cams 0, 1): short
honey-brown boards in staggered courses, each a little lighter or darker,
dark joints between them, worn paler down the middle. The grain comes from
a library board texture (SRC, grain running down the image). 4096 px for
tile 2400: eight courses across, boards 1/3 to 2/3 of the tile long.
Wraps both ways (courses and joints wrap)."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

src, out = sys.argv[1:3]
rng = np.random.default_rng(7190)
N = 4096
g = np.asarray(Image.open(src).convert("RGB").resize((N, N), Image.LANCZOS), np.float32)
lum = g @ np.array([0.3, 0.59, 0.11], np.float32)
grain = (lum - lum.mean()) / lum.std()
honey = np.array([138, 88, 48], np.float32)
img = np.zeros((N, N, 3), np.float32)
courses = 8
cw = N // courses
joint = np.zeros((N, N), np.float32)
for c in range(courses):
    x0 = c * cw
    joint[:, x0:x0 + 8] = 1                                  # the long joint between courses
    start = int(rng.uniform(0, N))                           # courses staggered
    y = start
    while y < start + N:
        L = min(int(rng.uniform(N / 3, N * 2 / 3)), start + N - y)
        tone = rng.uniform(0.75, 1.2)
        sh = int(rng.uniform(0, N))                          # each board a different stretch of grain
        rows = np.arange(y, y + L) % N
        board = np.roll(grain, -sh, axis=0)[rows][:, x0:x0 + cw]
        img[rows, x0:x0 + cw] = honey * tone * (1 + 0.22 * board[..., None])
        joint[rows[:6], x0:x0 + cw] = 1                      # the board's end joint
        y += L
joint = ndimage.gaussian_filter(joint, 1.5, mode="wrap")
img *= (1 - 0.75 * joint)[..., None]
wear = ndimage.gaussian_filter(rng.standard_normal((N, N)), 120, mode="wrap")
img *= (1 + 0.08 * wear / wear.std())[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
