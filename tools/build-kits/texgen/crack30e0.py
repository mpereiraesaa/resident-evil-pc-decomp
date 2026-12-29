"""crack30e0.py OUT [floor] : the layout ROOM30E0's save-room rock is generated
from (HD art cams 0-2: pale grey rock in broad smooth faces 600-1600 across,
split by thin dark cracks that branch into a finer net of hairline cracks,
blotched with darker damp stains, dark branching veins wandering over
the faces). Used as the img2img start image for
texgen (--wrapped-init). With `floor` the faces are flatter and the stains
fewer (the room's worn floor of big cracked stones). One repeat 4000 x 4000
at 1024 px, seamless: the faces and the hairline net are the wrapped Voronoi
cells of two seed sets; each face is a gently tilted plane."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

out = sys.argv[1]
floor = len(sys.argv) > 2 and sys.argv[2] == "floor"
N, UNITS = 1024, 4000.0
rng = np.random.default_rng(30141 if floor else 30140)
px = N / UNITS
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px
pts = np.stack([xx.ravel(), yy.ravel()], -1)


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


def cells(count):
    seeds = rng.uniform(0, UNITS, (count, 2))
    tiles = np.concatenate([seeds + [dx, dy] for dx in (-UNITS, 0, UNITS) for dy in (-UNITS, 0, UNITS)])
    warp = np.stack([28 * noise(20).ravel(), 28 * noise(20).ravel()], -1)
    _, idx = cKDTree(tiles).query(pts + warp)
    cell = np.tile(np.arange(count), 9)[idx].reshape(N, N)
    border = np.zeros((N, N), bool)
    for axis in (0, 1):
        border |= cell != np.roll(cell, 1, axis)
    return cell, border


face, crack = cells(14 if floor else 10)
_, hair = cells(90)
crack = ndimage.binary_dilation(crack, iterations=1)
hair = hair & (noise(8) > (-0.2 if floor else -0.5))        # the hairline net is broken, not complete
gx, gy = rng.normal(0, 0.35 if floor else 0.8, (2, face.max() + 1))
height = gx[face] * xx / 1500 + gy[face] * yy / 1500 + 0.4 * noise(30)
gyy, gxx = np.gradient(ndimage.gaussian_filter(height, 1, mode="wrap") * 30)
light = np.array([-0.45, -0.6, 0.66])
light /= np.linalg.norm(light)
shade = np.clip((-gxx * light[0] - gyy * light[1] + light[2]) / np.sqrt(gxx ** 2 + gyy ** 2 + 1), 0, 1)
stain = np.clip(noise(40) * 0.6 + noise(12) * 0.3 - (0.6 if floor else 0.2), 0, 1)
tone = rng.uniform(0.62, 0.78, face.max() + 1)[face]
img = tone * (0.7 + 0.35 * shade) * (1 - 0.45 * stain) * (1 + 0.04 * noise(1.2) + 0.03 * noise(4))
# Dark branching veins wandering over the faces (the art's most visible
# feature): random walks that fork, drawn on a 3x3 canvas and folded so
# they wrap.
from PIL import ImageDraw, ImageFilter
veins = Image.new("L", (3 * N, 3 * N), 0)
v = ImageDraw.Draw(veins)


def vein(x, y, a, length, width, depth):
    for _ in range(int(length / 6)):
        a += rng.normal(0, 0.25)
        nx, ny = x + 6 * np.cos(a), y + 6 * np.sin(a)
        v.line((x, y, nx, ny), fill=int(90 + 60 * width / 3), width=max(1, int(width)))
        x, y = nx, ny
        if depth < 3 and rng.random() < 0.025:
            vein(x, y, a + rng.choice([-1, 1]) * rng.uniform(0.5, 1.1), length * 0.5, width * 0.7, depth + 1)
        width = max(1.0, width * 0.995)


for _ in range(10 if floor else 16):
    vein(*rng.uniform(N, 2 * N, 2), rng.uniform(0, 2 * np.pi), rng.uniform(300, 700), 3.0, 0)
vs = np.asarray(veins.filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255
vs = np.clip(sum(vs[i * N:(i + 1) * N, j * N:(j + 1) * N] for i in range(3) for j in range(3)), 0, 1)
img = img * (1 - 0.75 * vs)
img = np.where(crack, 0.12, img)
img = np.where(hair, img * 0.55, img)
rgb = np.stack([img * 0.98, img, img * 0.97], -1)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, "floor" if floor else "wall")
