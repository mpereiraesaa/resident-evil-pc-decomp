"""moss3060b.py OUT : v2 of ROOM3060's item-chamber wall layout (HD art cams
0, 1, 3; Codex #493: v1 was too regular, with whole black missing blocks and
wide dark mortar). Dense squarish blocks (joints warped, not ruled) 120-320 long in courses 140-260
high, thin dark joints, about one block in eight sunk a little (darker, still
stone, not a hole), each face broken by a few fine fracture lines and lit
from the top left. Used as the img2img start image for texgen
(--wrapped-init). One repeat 2000 x 2000 at 1024 px, seamless: every course
wraps, and its joints are placed on a wrapping row."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
N, UNITS = 1024, 2000.0
rng = np.random.default_rng(30610)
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
rows = split(140, 260)
wy = (yy + 18 * noise(30)) % UNITS
row = np.searchsorted(rows, wy, side="right") - 1
cell = np.zeros((N, N), int)
count = 0
for r in range(len(rows) - 1):
    edges = split(120, 320)
    shift = rng.uniform(0, UNITS)
    here = row == r
    wx = (xx[here] + shift + 15 * noise(24)[here]) % UNITS
    cell[here] = count + np.searchsorted(edges, wx, side="right") - 1
    count += len(edges) - 1

border = np.zeros((N, N), bool)
for axis in (0, 1):
    border |= cell != np.roll(cell, 1, axis)
dist = ndimage.distance_transform_edt(np.tile(~border, (3, 3)))[N:2 * N, N:2 * N] / px
gap = (np.array(rng.uniform(6, 14, count))[cell] + 3 * noise(4)).clip(3, None)
stone = ndimage.gaussian_filter((dist > gap).astype(float), 1.0, mode="wrap") > 0.5
sunk = (rng.random(count) < 0.12)[cell]
# Each face: a gently tilted plane with a rounded edge and coarse relief.
gx, gy = rng.normal(0, 0.8, (2, count))
hx, hy = rng.normal(0, 0.8, (2, count))
angle = rng.uniform(0, np.pi, count)
side = np.cos(angle)[cell] * xx + np.sin(angle)[cell] * yy
side = side - ndimage.mean(side, cell, np.arange(count))[cell]
height = np.where(side > 0, gx[cell] * xx + gy[cell] * yy, hx[cell] * xx + hy[cell] * yy) / 200
height = height - ndimage.mean(height, cell, np.arange(count))[cell]
height += np.sqrt(np.clip(dist - gap, 0, None) / 40) * 1.2 + 0.3 * noise(16)
gyy, gxx = np.gradient(ndimage.gaussian_filter(height, 1.0, mode="wrap") * 30)
light = np.array([-0.45, -0.6, 0.66])
light /= np.linalg.norm(light)
shade = np.clip((-gxx * light[0] - gyy * light[1] + light[2]) / np.sqrt(gxx ** 2 + gyy ** 2 + 1), 0, 1)
tone = rng.uniform(0.3, 0.5, count)[cell] * np.where(sunk, 0.45, 1.0)
img = np.where(stone, tone * (0.35 + 0.85 * shade) * (1 + 0.05 * noise(1.5)), 0.06)
# Fine fracture lines across the faces (random walks, folded so they wrap).
lines = Image.new("L", (3 * N, 3 * N), 0)
d = ImageDraw.Draw(lines)
for _ in range(150):
    x, y = rng.uniform(N, 2 * N, 2)
    a = rng.uniform(0, 2 * np.pi)
    for _ in range(int(rng.uniform(15, 45))):
        a += rng.normal(0, 0.35)
        nx, ny = x + 4 * np.cos(a), y + 4 * np.sin(a)
        d.line((x, y, nx, ny), fill=230, width=2)
        x, y = nx, ny
ln = np.asarray(lines.filter(ImageFilter.GaussianBlur(0.6)), np.float32) / 255
ln = np.clip(sum(ln[i * N:(i + 1) * N, j * N:(j + 1) * N] for i in range(3) for j in range(3)), 0, 1)
img = img * (1 - 0.75 * ln * stone)
rgb = np.stack([img * 0.86, img, img * 0.62], -1)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, count, "blocks in", len(rows) - 1, "courses")
