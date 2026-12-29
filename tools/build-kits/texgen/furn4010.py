"""furn4010.py OUTDIR : ROOM4010's one-of-a-kind pictures (HD art cams 2, 4),
top row at the top, lit from the top left.

gh-wardrobe (1152 x 1920, its 2150-wide, 3600-tall front): a honey-oak
  wardrobe, a cornice band, two doors each with a tall raised panel
  bevelled round its edge, two brass pulls where the doors meet, below them
  a band with a drawer and its brass handle, a plinth at the foot.
gh-rug (2048 x 1958, the 4500 x 4300 rug with its border): a tan suede-like
  field mottled with a few faint stains, a border of two thin dark lines
  with a lighter band between them inset from the edge, a pale outer margin."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = Path(sys.argv[1])
LIB = Path(__file__).resolve().parent / "library"
rng = np.random.default_rng(40100)


def raised(d, box, hi=210, lo=40, w=10):
    x0, y0, x1, y1 = box
    d.line((x0, y0, x1, y0), fill=hi, width=w); d.line((x0, y0, x0, y1), fill=hi - 10, width=w)
    d.line((x0, y1, x1, y1), fill=lo, width=w + 2); d.line((x1, y0, x1, y1), fill=lo + 10, width=w + 2)


def panel(d, box, bevel=40):
    """A raised panel: a flat face inside a bevel lit top/left, dark bottom/right."""
    x0, y0, x1, y1 = box
    d.polygon([(x0, y0), (x1, y0), (x1 - bevel, y0 + bevel), (x0 + bevel, y0 + bevel)], fill=185)
    d.polygon([(x0, y0), (x0 + bevel, y0 + bevel), (x0 + bevel, y1 - bevel), (x0, y1)], fill=170)
    d.polygon([(x0, y1), (x0 + bevel, y1 - bevel), (x1 - bevel, y1 - bevel), (x1, y1)], fill=75)
    d.polygon([(x1, y0), (x1, y1), (x1 - bevel, y1 - bevel), (x1 - bevel, y0 + bevel)], fill=90)


def save(img, name):
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(out / f"{name}.png")
    print(out / f"{name}.png", img.shape[1], img.shape[0])


# The wardrobe.
W, H = 1152, 1920
wood = np.asarray(Image.open(LIB / "golden-walnut.png").convert("RGB").resize((W, H)), np.float32) / 255
lum = wood.mean(axis=2, keepdims=True)
img = (0.55 + 0.45 * lum / lum.mean()) * np.array([0.36, 0.22, 0.09], np.float32)
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
raised(d, (0, 0, W, 90))                                  # cornice
for x0, x1 in ((50, W // 2 - 6), (W // 2 + 6, W - 50)):  # the doors
    raised(d, (x0, 110, x1, 1380), w=8)
    panel(d, (x0 + 70, 200, x1 - 70, 1290), bevel=45)
d.line((W // 2, 110, W // 2, 1380), fill=25, width=8)    # the seam
raised(d, (40, 1400, W - 40, 1760))                       # drawer band
raised(d, (180, 1470, W - 180, 1700), w=8)                # the drawer
raised(d, (20, 1780, W - 20, 1900))                       # plinth
s = np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128
img = img * s
metal = Image.new("L", (W, H), 0)
m = ImageDraw.Draw(metal)
for x in (W // 2 - 70, W // 2 + 44):                      # door pulls
    m.rounded_rectangle((x, 650, x + 26, 860), 10, fill=255)
m.rounded_rectangle((W // 2 - 110, 1570, W // 2 + 110, 1600), 10, fill=255)   # drawer handle
a = np.asarray(metal.filter(ImageFilter.GaussianBlur(1.5)), np.float32)[..., None] / 255
img = img * (1 - a) + np.array([0.72, 0.58, 0.30], np.float32) * a
save(img, "gh-wardrobe")

# The rug.
W, H = 2048, 1958


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((H, W)), sig)
    return n / n.std()


field = np.array([0.30, 0.21, 0.11], np.float32)
img = field * (1 + 0.035 * noise(90)[..., None] + 0.015 * noise(4)[..., None])
yy, xx = np.mgrid[0:H, 0:W]
edge = np.minimum.reduce([xx, yy, W - 1 - xx, H - 1 - yy]).astype(np.float32)
margin = edge < 90                                         # pale outer margin
outer = (edge > 150) & (edge < 172)                        # two thin dark lines (cams 2, 4)
inner = (edge > 262) & (edge < 284)
between = (edge >= 172) & (edge <= 262)                    # and the lighter band between them
img[margin] = img[margin] * 1.12
img[between] = img[between] * 1.08
img[outer] = img[outer] * 0.62
img[inner] = img[inner] * 0.62
for _ in range(3):                                         # a few faint stains
    cx, cy, r = rng.uniform(400, W - 400), rng.uniform(400, H - 400), rng.uniform(60, 140)
    st = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)))[..., None]
    img = img * (1 - 0.08 * st)
save(img, "gh-rug")

# The south door (cam 0): a smooth dark-brown leaf inside a frame band, three
# raised horizontal bars across it (two above the knob, one low).
W, H = 1024, 2048
wood = np.asarray(Image.open(LIB / "mahogany-warm.png").convert("RGB").resize((W, H)), np.float32) / 255
lum = wood.mean(axis=2, keepdims=True)
img = (0.7 + 0.3 * lum / lum.mean()) * np.array([0.30, 0.19, 0.10], np.float32)
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
raised(d, (0, 0, W, H), w=14)
raised(d, (60, 60, W - 60, H - 60), hi=70, lo=200, w=8)       # the leaf sits in its frame
for y in (0.40, 0.66, 0.86):
    raised(d, (110, H * y - 32, W - 110, H * y + 32), w=10)
s = np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128
img = img * s
metal = Image.new("L", (W, H), 0)
ImageDraw.Draw(metal).ellipse((W - 190, H * 0.53 - 30, W - 130, H * 0.53 + 30), fill=255)
a = np.asarray(metal.filter(ImageFilter.GaussianBlur(1.5)), np.float32)[..., None] / 255
img = img * (1 - a) + np.array([0.62, 0.48, 0.20], np.float32) * a
save(img, "gh-rail-door")

# The corridor's floor covering (cams 0, 1): smooth pale tan felt, softly
# mottled, seamless (wrapped noise) for tiling.
W = H = 1024
n1 = ndimage.gaussian_filter(rng.standard_normal((H, W)), 50, mode="wrap")
n2 = ndimage.gaussian_filter(rng.standard_normal((H, W)), 3, mode="wrap")
img = np.array([0.58, 0.46, 0.30], np.float32) * (1 + 0.05 * (n1 / n1.std())[..., None] + 0.015 * (n2 / n2.std())[..., None])
save(img, "gh-felt")

# ROOM4020's bath mat (cam 0; 2048 x 1180, its 2210 x 1180... drawn 2210 long,
# 1180 wide): faded rose-brown pile, a pale band just inside the edge, pale
# worn scroll motifs in the corners, a small pale wreath in the middle.
W, H = 2048, 1094
img = np.array([0.26, 0.18, 0.13], np.float32) * (1 + 0.05 * ndimage.gaussian_filter(rng.standard_normal((H, W)), 30)[..., None] / 0.02 * 0.02)
pale = Image.new("L", (W, H), 0)
d = ImageDraw.Draw(pale)
d.rectangle((60, 60, W - 60, H - 60), outline=200, width=22)
for cx, cy in ((180, 180), (W - 180, 180), (180, H - 180), (W - 180, H - 180)):
    for k in range(7):                                       # worn scrolls: scattered blobs
        r = rng.uniform(25, 60)
        x, y = cx + rng.uniform(-110, 110), cy + rng.uniform(-80, 80)
        d.ellipse((x - r, y - r * 0.6, x + r, y + r * 0.6), fill=int(rng.uniform(110, 190)))
cx, cy = W // 2, H // 2
for k in range(12):                                          # the wreath
    a = 2 * np.pi * k / 12
    x, y = cx + 120 * np.cos(a), cy + 120 * np.sin(a)
    d.ellipse((x - 34, y - 26, x + 34, y + 26), fill=210)
p = np.asarray(pale.filter(ImageFilter.GaussianBlur(5)), np.float32)[..., None] / 255
wear = np.clip(ndimage.gaussian_filter(rng.standard_normal((H, W)), 8) * 30 + 0.6, 0, 1)[..., None]
img = img * (1 - 0.7 * p * wear) + np.array([0.70, 0.60, 0.46], np.float32) * 0.7 * p * wear
save(img, "gh-bathmat")

# ROOM4020's enamel (tub inside, toilet, basin; cams 0, 1): smooth pale
# green-grey glaze, faint mottling and fine dark specks, seamless.
W = H = 1024
m1 = ndimage.gaussian_filter(rng.standard_normal((H, W)), 40, mode="wrap")
m2 = ndimage.gaussian_filter(rng.standard_normal((H, W)), 1.0, mode="wrap")
specks = (m2 / m2.std() > 2.6).astype(np.float32)
img = np.array([0.66, 0.70, 0.60], np.float32) * (1 + 0.04 * (m1 / m1.std())[..., None]) * (1 - 0.35 * specks[..., None])
save(img, "gh-enamel")

# ROOM4070's slatted bath mat (cam 0; 1024 x 1164, its 1100 x 1250): pale
# wooden slats across it on two dark rails, dark gaps between the slats.
W, H = 1024, 1164
img = Image.new("RGB", (W, H), (26, 18, 12))
d = ImageDraw.Draw(img)
grain = np.asarray(Image.open(LIB / "golden-walnut.png").convert("RGB").resize((W, H)), np.float32) / 255
for x0 in (90, W - 170):
    d.rectangle((x0, 0, x0 + 80, H), fill=(60, 40, 22))
n = 9
for k in range(n):
    y0 = int(k * H / n + 18)
    d.rectangle((0, y0, W, int((k + 1) * H / n - 18)), fill=(255, 255, 255))
m = np.asarray(img, np.float32) / 255
slat = (m.min(axis=2, keepdims=True) > 0.9).astype(np.float32)
gl = grain.mean(axis=2, keepdims=True)
img = m * (1 - slat) + (0.4 * grain + 0.6 * gl * np.array([1.1, 0.98, 0.78], np.float32)) * 0.62 * slat
save(img, "gh-slatmat")
