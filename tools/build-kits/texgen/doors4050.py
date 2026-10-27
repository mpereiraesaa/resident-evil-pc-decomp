"""doors4050.py LIBDIR : ROOM4050's door 002 (HD art and USA original, cam 5).
gh-door-002 (1024 x 2048): a painted olive-grey door, a frame band and
  three raised panels stacked up it (the top one tallest), a white lever on
  the left at hand height, the paint worn darker toward the foot.
gh-plate-002 (1024 x 410): the room plate above it, dark brown with a thin
  brass border and "002" in pale serif figures, as on the USA original."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

lib = Path(sys.argv[1])
rng = np.random.default_rng(40500)
W, H = 1024, 2048
n = ndimage.gaussian_filter(rng.standard_normal((H, W)), 30)
grain = ndimage.gaussian_filter(rng.standard_normal((H, W)), (20, 1.0))
yy = np.mgrid[0:H, 0:W][0] / H
paint = np.array([0.42, 0.36, 0.22], np.float32) * (1 + 0.02 * (n / n.std())[..., None] + 0.03 * (grain / grain.std())[..., None])
paint = paint * (1 - 0.18 * yy[..., None] ** 2)
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)


def raised(box, hi=205, lo=40, w=12):
    x0, y0, x1, y1 = box
    d.line((x0, y0, x1, y0), fill=hi, width=w); d.line((x0, y0, x0, y1), fill=hi - 10, width=w)
    d.line((x0, y1, x1, y1), fill=lo, width=w + 2); d.line((x1, y0, x1, y1), fill=lo + 10, width=w + 2)


raised((0, 0, W, H), w=16)
for y0, y1 in ((120, 780), (860, 1360), (1440, H - 120)):
    raised((110, y0, W - 110, y1), hi=70, lo=200, w=10)          # the frame around each panel, sunk
    raised((150, y0 + 40, W - 150, y1 - 40))                     # the raised panel
a = paint * (np.asarray(shade.filter(ImageFilter.GaussianBlur(2.5)), np.float32)[..., None] / 128)
img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
dd = ImageDraw.Draw(img)
dd.rounded_rectangle((50, 1000, 90, 1130), 12, fill=(214, 210, 196))          # the lever's rose
dd.rounded_rectangle((50, 1050, 210, 1080), 12, fill=(222, 218, 204))         # and handle
img.save(lib / "gh-door-002.png")

W, H = 1024, 410
plate = Image.new("RGB", (W, H), (46, 30, 20))
p = ImageDraw.Draw(plate)
p.rectangle((14, 14, W - 14, H - 14), outline=(150, 118, 60), width=14)
font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 230)
box = p.textbbox((0, 0), "002", font=font)
p.text(((W - (box[2] - box[0])) / 2 - box[0], (H - (box[3] - box[1])) / 2 - box[1]), "002", font=font, fill=(222, 214, 196))
plate.filter(ImageFilter.GaussianBlur(1)).save(lib / "gh-plate-002.png")
print("gh-door-002 gh-plate-002")
