"""doors4000.py OUTDIR : the guardhouse doors of ROOM4000 (HD art), each a
picture of the whole leaf, top row at the top, lit from the top left.

gh-ledged-door (cams 0, 2; 1024 x 2048): the entrance and north doors,
  weathered vertical boards (the guardhouse wall planks) held by three
  raised horizontal ledges, a round brass knob on the right.
gh-red-double-door (cam 3; 2048 x 2048): the red double door, two leaves of
  vertical ribbed boards painted dark red, a dark seam between them, a
  vertical brass pull on each leaf beside the seam.
gh-diamond-door (cam 3; 1024 x 2048): the tall pale door, a framed leaf of
  light weathered wood with two diamond-carved panels side by side in its
  upper third and a brass lever on the left.
gh-oak-door (cam 4; 1024 x 2048): the four-panel door of the leg, the
  library's door-walnut-4p-v4 toned to the art's light honey oak."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = Path(sys.argv[1])
ROOT = Path(__file__).resolve().parent
LIB = ROOT / "library"
W, H = 1024, 2048


def load(path, size):
    return np.asarray(Image.open(path).convert("RGB").resize(size), np.float32) / 255


def lit(shade, img):
    s = np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128
    return np.clip(img * s, 0, 1)


def raised(d, box, hi=215, lo=30, w=14):
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=145)
    d.line((x0, y0, x1, y0), fill=hi, width=w); d.line((x0, y0, x0, y1), fill=hi - 5, width=w)
    d.line((x0, y1, x1, y1), fill=lo, width=w + 2); d.line((x1, y0, x1, y1), fill=lo, width=w + 2)


def knob(img, d, x, y, r):
    m = Image.new("L", (img.shape[1], img.shape[0]), 0)
    ImageDraw.Draw(m).ellipse((x - r, y - r, x + r, y + r), fill=255)
    d.ellipse((x - r, y - r, x + r, y + r), fill=120)
    d.ellipse((x - r * 0.6, y - r * 0.7, x, y - r * 0.1), fill=230)
    a = np.asarray(m, np.float32)[..., None] / 255
    return img * (1 - a) + np.array([0.62, 0.48, 0.20], np.float32) * a


def save(img, name):
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(out / f"{name}.png")
    print(out / f"{name}.png")


planks = ROOT / "candidates" / "gh-wall-t.png"

# The ledged plank door.
img = load(planks, (W, H)) * 1.1
cross = np.rot90(load(planks, (H, W)))[:, :W] * 1.35          # the ledges: boards laid across
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
for y in (H * 0.08, H * 0.48, H * 0.88):
    y0, y1 = int(y - 70), int(y + 70)
    img[y0:y1] = cross[y0:y1]
    raised(d, (40, y0, W - 40, y1))
img = lit(shade, img)
img = knob(img, ImageDraw.Draw(Image.new("L", (W, H))), W - 120, H * 0.53, 34)
save(img, "gh-ledged-door")

# The red ribbed double door.
WD = 2 * W
base = load(LIB / "mahogany-warm.png", (WD, H))
grey = base.mean(axis=2, keepdims=True)
img = (0.5 + 0.5 * grey / grey.mean()) * np.array([0.34, 0.055, 0.05], np.float32)
shade = Image.new("L", (WD, H), 128)
d = ImageDraw.Draw(shade)
for x in range(0, WD, 96):                           # the ribs
    d.line((x + 6, 0, x + 6, H), fill=205, width=10)
    d.line((x + 44, 0, x + 44, H), fill=45, width=14)
d.rectangle((WD // 2 - 8, 0, WD // 2 + 8, H), fill=20)
pulls = Image.new("L", (WD, H), 0)
p = ImageDraw.Draw(pulls)
for x in (WD // 2 - 110, WD // 2 + 90):
    p.rounded_rectangle((x, H * 0.48, x + 20, H * 0.60), 8, fill=255)
    d.rounded_rectangle((x, H * 0.48, x + 20, H * 0.60), 8, fill=190)
img = lit(shade, img)
a = np.asarray(pulls, np.float32)[..., None] / 255
img = img * (1 - a) + np.array([0.80, 0.66, 0.36], np.float32) * a
save(img, "gh-red-double-door")

# The pale diamond-panelled door.
img = load(LIB / "golden-walnut.png", (W, H))
lum = img.mean(axis=2, keepdims=True)
img = (0.6 + 0.4 * lum / lum.mean()) * np.array([0.58, 0.44, 0.27], np.float32)
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
F = 90
raised(d, (0, 0, F, H)); raised(d, (W - F, 0, W, H))
raised(d, (F, 0, W - F, F)); raised(d, (F, H - F, W - F, H))
raised(d, (F, H * 0.36, W - F, H * 0.36 + F))
for cx in (W * 0.32, W * 0.68):                       # two carved diamonds
    cy, r = H * 0.19, W * 0.15
    pts = [(cx, cy - r * 1.4), (cx + r, cy), (cx, cy + r * 1.4), (cx - r, cy)]
    d.polygon(pts, fill=140)
    d.polygon([pts[0], pts[3], (cx, cy)], fill=185)          # facets lit from the top left
    d.polygon([pts[0], pts[1], (cx, cy)], fill=140)
    d.polygon([pts[3], pts[2], (cx, cy)], fill=110)
    d.polygon([pts[1], pts[2], (cx, cy)], fill=70)
    d.line(pts + [pts[0]], fill=40, width=8)
img = lit(shade, img)
img = knob(img, ImageDraw.Draw(Image.new("L", (W, H))), 150, H * 0.55, 30)
save(img, "gh-diamond-door")

# The oak four-panel door.
oak = load(LIB / "door-walnut-4p-v4.png", (W, H))
lum = oak.mean(axis=2, keepdims=True)
img = (0.3 * oak + 0.7 * lum * np.array([1.55, 1.12, 0.62], np.float32)) * 1.7
save(img, "gh-oak-door")
