"""plank4000.py OUT wall|floor : the layout the guardhouse interior's boards
are generated from (HD art ROOM4000 cams 0-5). `wall`: weathered vertical
boards 140-260 wide running the full repeat, dark seams between them, each
board its own tone with streaky grain along it and a few knots. `floor`:
worn boards 180-260 wide with staggered butt joints every 1200-2600, paler
and warmer. Used as the img2img start image for texgen (--wrapped-init).
One repeat 2000 x 2000 at 1024 px, seamless; boards run up the picture
(wall) or along it (floor, rotated), lit from the top left."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out, kind = sys.argv[1], sys.argv[2]
floor = kind == "floor"
N, UNITS = 1024, 2000.0
rng = np.random.default_rng(40001 if floor else 40000)
px = N / UNITS


def noise(sig, shape=(N, N)):
    n = ndimage.gaussian_filter(rng.standard_normal(shape), sig, mode="wrap")
    return n / n.std()


def split(lo, hi):
    sizes = []
    while sum(sizes) < UNITS:
        sizes.append(rng.uniform(lo, hi))
    sizes = np.array(sizes) * UNITS / sum(sizes)
    return np.concatenate([[0], np.cumsum(sizes)])


yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px
cols = split(180, 260) if floor else split(140, 260)
col = np.searchsorted(cols, xx, side="right") - 1
board = col.copy()
count = len(cols) - 1
if floor:                                            # butt joints, staggered per column
    board = np.zeros((N, N), int)
    n = 0
    for c in range(len(cols) - 1):
        joints = split(1200, 2600)
        shift = rng.uniform(0, UNITS)
        here = col == c
        board[here] = n + np.searchsorted(joints, (yy[here] + shift) % UNITS, side="right") - 1
        n += len(joints) - 1
    count = n
edge = np.zeros((N, N), bool)
for axis in (0, 1):
    edge |= board != np.roll(board, 1, axis)
dist = ndimage.distance_transform_edt(np.tile(~edge, (3, 3)))[N:2 * N, N:2 * N] / px
seam = np.clip(dist / 10, 0, 1)
# Grain: noise stretched along the boards, with a few knots.
grain = ndimage.gaussian_filter(rng.standard_normal((N, N)), (40, 1.2), mode="wrap")
grain = grain / grain.std()
knots = np.zeros((N, N))
for _ in range(10):
    kx, ky = rng.uniform(0, N, 2)
    r = rng.uniform(5, 12)
    d2 = ((xx * px - kx + N / 2) % N - N / 2) ** 2 + ((yy * px - ky + N / 2) % N - N / 2) ** 2
    knots += np.exp(-d2 / (2 * r * r))
tone = rng.uniform(0.55, 0.85, count)[board]
cup = 1 - 0.25 * (np.abs((xx - cols[col]) / (cols[col + 1] - cols[col]) - 0.5) * 2) ** 2   # boards cupped, darker at edges
img = tone * cup * (0.8 + 0.12 * grain + 0.05 * noise(3)) * (1 - 0.5 * np.clip(knots, 0, 1))
img = img * (0.15 + 0.85 * seam)
base = np.array([0.62, 0.42, 0.24]) if floor else np.array([0.40, 0.29, 0.20])
rgb = img[..., None] * base / base.max()
if floor:
    rgb = np.rot90(rgb)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, kind, count, "boards")
