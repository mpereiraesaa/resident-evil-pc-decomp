"""door30c0.py OUT : ROOM30C0's double doors (HD art cams 0, 3, 4): two
flush leaves of dark brown wood, the grain running up them, a raised
frame band round the sides and top and one mullion over the meeting edges, a
D-shaped wooden pull on each leaf at the meeting edge, and a pale damp stain
spreading from the top of the right leaf. The picture (2048 x 2048, both
leaves, top row at the top) is the library's mahogany-warm grain browned, the
stiles, rails and pulls lit from the top left."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
W = H = 2048
rng = np.random.default_rng(30170)
grain = Image.open(LIB / "mahogany-warm.png").convert("RGB")
wood = np.asarray(grain.resize((W, H)), np.float32) / 255
grey = wood.mean(axis=2, keepdims=True)
img = (0.45 * wood + 0.55 * grey * np.array([1.25, 0.95, 0.7], np.float32)) * 0.85
# The damp stain: a pale blotch with a soft, irregular edge.
n = ndimage.gaussian_filter(rng.standard_normal((H // 8, W // 8)), 6) * 8
yy, xx = np.mgrid[0:H // 8, 0:W // 8]
blot = np.exp(-(((xx - 185) / 60.0) ** 2 + ((yy - 20) / 80.0) ** 2)) + 0.25 * n
stain = np.asarray(Image.fromarray((np.clip(blot - 0.35, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32)[..., None] / 255
img = img * (1 - 0.6 * stain) + np.array([0.46, 0.36, 0.26], np.float32) * 0.6 * stain
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
S = 80                                                # frame band width


def raised(box):
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=150)
    d.line((x0, y0, x1, y0), fill=205, width=10); d.line((x0, y0, x0, y1), fill=200, width=10)
    d.line((x0, y1, x1, y1), fill=45, width=12); d.line((x1, y0, x1, y1), fill=45, width=12)


raised((0, 0, S, H)); raised((W - S, 0, W, H))     # the outer frame band and top rail
raised((S, 0, W - S, S))
raised((W // 2 - 70, S, W // 2 + 70, H))             # one raised mullion over the meeting edges
d.line((W // 2, S, W // 2, H), fill=40, width=6)     # the leaves' seam down its middle
pulls = Image.new("L", (W, H), 0)
p = ImageDraw.Draw(pulls)
for cx, flip in ((W // 2 - 190, -1), (W // 2 + 190, 1)):
    cy = int(H * 0.5)
    box = (cx - 50, cy - 60, cx + 50, cy + 60)
    p.pieslice(box, 90 if flip > 0 else 270, 270 if flip > 0 else 90, fill=255)
    d.pieslice(box, 90 if flip > 0 else 270, 270 if flip > 0 else 90, fill=175)
s = np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128
pull = np.asarray(pulls.filter(ImageFilter.GaussianBlur(1)), np.float32)[..., None] / 255
img = img * (1 - pull) + np.array([0.55, 0.36, 0.16], np.float32) * pull
Image.fromarray((np.clip(img * s, 0, 1) * 255).astype(np.uint8)).save(out)
print(out, W, H)
