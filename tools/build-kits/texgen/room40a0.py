"""room40a0.py LIBDIR : ROOM40A0's pictures. The print and the bookcase are
one of a kind and rectified from the HD art's cam 3 (the drawn versions
read as a bright toy target and a toy bookcase next to the art); the door
leaf is rectified from cam 5; the rug is drawn (see each below).
gh-print-plate (1360 x 1024, the print's 1760 x 1310 inside its frame): the
  cream mount, the maroon inner mount and the plate with its brown floral
  pattern, warmed and lifted to a cream that reads under the room's light.
gh-bookcase-003 (1408 x 2048, the 2430 x 3530 front, x 11270-13700 up to
  -3300): the honey-wood case, its three shelves of books and the open
  base with stacked boxes. The bed's left knob and rail cross it in cam 3:
  the knob is covered with books from further along the same shelf, the
  rail with the base's right end mirrored."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

lib = Path(sys.argv[1])
art = Image.open(Path(__file__).resolve().parents[2] / "assets/hd-backgrounds/Stage4/RC40A3.webp").convert("RGB")


def rectify(W, H, quad):
    """the art's quad (TL TR BR BL, pixels) warped to W x H"""
    A, b = [], []
    for (x, y), (X, Y) in zip([(0, 0), (W, 0), (W, H), (0, H)], quad):
        A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
        b += [X, Y]
    coef = np.linalg.solve(np.array(A), np.array(b))
    return np.asarray(art.transform((W, H), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC), np.float32).copy()


def feather(w, left, right):
    a = np.ones(w)
    if left:
        a[:left] = np.linspace(0, 1, left)
    if right:
        a[-right:] = np.linspace(1, 0, right)
    return a[None, :, None]


def save(a, gain, name, size=None):
    img = Image.fromarray(np.clip(a * gain, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 60, 2))
    (img.resize(size, Image.LANCZOS) if size else img).save(lib / name)


# The print's mount corners, read off cam 3 (its world corners project within 7 px).
p = rectify(1360, 1024, [(1011.7, 258.3), (1190, 234.3), (1180.7, 424), (1003.3, 408.3)])
save(p, np.array([2.0, 2.0, 2.4]), "gh-print-plate.png")

# The bookcase's world corners projected into cam 3; the right 55 px past its post are wall.
b = rectify(1215, 1765, [(518, 247), (801, 255), (794, 632), (524, 654)])[:, :1160]
a = feather(150, 30, 30)                                    # the bed knob's pole and ring
b[880:1300, 230:380] = b[880:1300, 230:380] * (1 - a) + b[880:1300, 400:550] * a
H = b.shape[0]
src = b[1234:H - 6, 920:1160][:, ::-1].copy()               # the rail: the right end, 6 rows lower there
v = np.ones((src.shape[0], 1, 1))
v[:20, 0, 0] = np.linspace(0, 1, 20)
h = feather(240, 0, 30)
b[1240:, 0:240] = b[1240:, 0:240] * (1 - v * h) + src * v * h
a = feather(170, 25, 25)                                    # the boxes carried on to the left
b[1300:, 190:360] = b[1300:, 190:360] * (1 - a) + b[1300:, 420:590] * a
save(b, 1.6, "gh-bookcase-003.png", (1408, 2048))
print("gh-print-plate gh-bookcase-003")

# The bedroom's east door, its leaf inside the casing (cam 5, lit square
# on): oak, a tall top panel over two lower ones on broad rails, a brass
# knob at the left by the lower rail. Cam 0 shows the corridor's two doors
# with the same rails, so all three leaves take it.
art = Image.open(Path(__file__).resolve().parents[2] / "assets/hd-backgrounds/Stage4/RC40A5.webp").convert("RGB")
d = rectify(1024, 2048, [(532, 405), (700, 392), (703, 858), (530, 843)])
# The knob stands out of the leaf and shades the left stile: the stile is
# taken from the right one, mirrored, and the knob painted back flat.
a = feather(130, 0, 40) * feather(1100, 150, 150).transpose(1, 0, 2)
d[450:1550, 0:130] = d[450:1550, 0:130] * (1 - a) + d[450:1550, 1024 - 130:][:, ::-1] * a
yy, xx = np.mgrid[0:2048, 0:1024]
r = np.hypot(xx - 70, yy - 1330)
lit = np.clip(1.25 - np.hypot(xx - 58, yy - 1316) / 40, 0.45, 1.2)
d[r < 34] = (np.array([150, 112, 52]) * lit[r < 34][:, None]) / 1.7
save(d, 1.7, "gh-door-003.png")
print("gh-door-003")

# The bedroom's rug (cams 2, 3, 5; x 11450-14300, z 3450-6150): plain
# russet-brown felt a shade lighter than the floor, a band 170 wide round
# it set off by a dark sunk line, worn paler toward the middle. 2850 x 2700
# at 1080 x 1024.
W, H = 1080, 1024
rng = np.random.default_rng(40102)
n1 = ndimage.gaussian_filter(rng.standard_normal((H, W)), 0.8)
n2 = ndimage.gaussian_filter(rng.standard_normal((H, W)), 40)
n1, n2 = n1 / n1.std(), n2 / n2.std()
yy, xx = np.mgrid[0:H, 0:W]
edge = np.minimum(np.minimum(xx, W - 1 - xx), np.minimum(yy, H - 1 - yy)) * 2850 / W
mid = np.hypot((xx - W / 2) / W, (yy - H / 2) / H)
rug = np.array([96, 56, 26], np.float32) * (1 + 0.06 * n1 + 0.05 * n2 + 0.10 * np.clip(0.4 - mid, 0, 1))[..., None]
rug[(edge > 150) & (edge < 175)] *= 0.62                     # the sunk line inside the band
rug[edge < 25] *= 0.8                                       # the bound edge
Image.fromarray(np.clip(rug, 0, 255).astype(np.uint8)).save(lib / "gh-rug-003.png")
print("gh-rug-003")
