"""books4030.py OUT : a shelf row of book spines (HD art ROOM4030 cam 1): spines
40-110 wide, mostly cream, tan and pale grey with some brown and dull red
and a few faded green, each with one or two darker bands near the head and
foot, slightly varied heights (a dark gap above the shorter ones), lit from
the left. 1024 x 1024, seamless across (the row wraps); one repeat is one
shelf row, spines standing up the picture."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
N = 1024
rng = np.random.default_rng(40300)
palette = [(0.78, 0.72, 0.58)] * 5 + [(0.66, 0.56, 0.40)] * 3 + [(0.70, 0.70, 0.66)] * 2 + \
          [(0.42, 0.28, 0.18), (0.48, 0.20, 0.16), (0.40, 0.46, 0.36)]
img = Image.new("RGB", (N, N), (14, 11, 8))
shade = Image.new("L", (N, N), 128)
d, s = ImageDraw.Draw(img), ImageDraw.Draw(shade)
widths = []
while sum(widths) < N:
    widths.append(int(rng.uniform(40, 110)))
widths[-1] -= sum(widths) - N                               # the row wraps exactly
x = 0
for w in widths:
    if w < 10:
        continue
    c = np.array(palette[rng.integers(len(palette))]) * rng.uniform(0.85, 1.1)
    top = int(rng.uniform(0, 160))
    d.rectangle((x, top, x + w - 2, N), fill=tuple(int(v * 255) for v in np.clip(c, 0, 1)))
    for band in (top + rng.uniform(40, 90), N - rng.uniform(60, 120)):
        d.rectangle((x, band, x + w - 2, band + rng.uniform(8, 20)), fill=tuple(int(v * 255 * 0.55) for v in np.clip(c, 0, 1)))
    s.line((x + 2, top, x + 2, N), fill=190, width=3)       # lit left edge, shadowed right
    s.line((x + w - 4, top, x + w - 4, N), fill=60, width=4)
    x += w
a = np.asarray(img, np.float32) / 255
sh = np.asarray(shade.filter(ImageFilter.GaussianBlur(1.5)), np.float32)[..., None] / 128
grain = ndimage.gaussian_filter(rng.standard_normal((N, N)), (6, 0.8), mode="wrap")[..., None]
a = a * sh * (1 + 0.06 * grain / grain.std())
Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(out)
print(out, len(widths), "spines")

# ROOM4030's bookcase front (cam 1; 1728 x 2048, its 2710 x 3210 face): a
# dark wooden frame, a middle upright, four shelves; each compartment's
# books cut from the spine row above at random offsets and heights, with a
# dark gap above them and a few lying flat.
LIB = __import__("pathlib").Path(__file__).resolve().parent / "library"
W, H = 1728, 2048
row = Image.open(out)
wood = np.asarray(Image.open(LIB / "golden-walnut.png").convert("RGB").resize((W, H)), np.float32) / 255
lum = wood.mean(axis=2, keepdims=True)
case = (0.6 + 0.4 * lum / lum.mean()) * np.array([0.30, 0.19, 0.10], np.float32)
img = Image.fromarray((np.clip(case, 0, 1) * 255).astype(np.uint8))
F, M = 70, 50                                                # frame and middle upright widths
shelf_y = [F, 520, 990, 1460, H - F]
cols = [(F, W // 2 - M // 2), (W // 2 + M // 2, W - F)]
for (y0, y1) in zip(shelf_y[:-1], shelf_y[1:]):
    y0, y1 = y0 + 30, y1                                     # a shelf board 30 thick at the top of each bay
    for x0, x1 in cols:
        bay = Image.new("RGB", (x1 - x0, y1 - y0), (12, 9, 6))
        h = int((y1 - y0) * rng.uniform(0.62, 0.85))
        off = int(rng.uniform(0, N - 1))
        strip = row.crop((0, 0, N, N)).resize((N, h))
        strip = Image.fromarray(np.roll(np.asarray(strip), -off, axis=1))
        fill = int((x1 - x0) * rng.uniform(0.7, 1.0))
        bay.paste(strip.crop((0, 0, fill, h)), (0, (y1 - y0) - h))
        if fill < x1 - x0 - 60 and rng.random() < 0.7:        # a short stack lying flat
            for k in range(int(rng.uniform(2, 5))):
                c = tuple(int(v * 255 * rng.uniform(0.75, 1.0)) for v in palette[rng.integers(len(palette))])
                bay.paste(Image.new("RGB", (int(rng.uniform(140, 220)), 34), c), (fill + 10, (y1 - y0) - 34 * (k + 1)))
        img.paste(bay, (x0, y0))
a = np.asarray(img, np.float32) / 255
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
for (y0, y1) in zip(shelf_y[:-1], shelf_y[1:]):
    for x0, x1 in cols:
        d.rectangle((x0, y0 + 30, x1, y0 + 80), fill=40)     # shadow under each shelf
        d.line((x0, y0 + 30, x1, y0 + 30), fill=200, width=6)  # lit shelf edge
a = a * (np.asarray(shade.filter(ImageFilter.GaussianBlur(6)), np.float32)[..., None] / 128)
Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(LIB / "gh-bookcase.png")
print(LIB / "gh-bookcase.png", W, H)
