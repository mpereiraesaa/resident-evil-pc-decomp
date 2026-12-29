"""store4090.py LIBDIR : ROOM4090's pictures (HD art cams 0, 1).
gh-jarshelf (2048 x 900, the north wall's 7170 x 3600 shelf run): dark
  walnut uprights every ~1800 and five shelves, each row of small glass
  jars and bottles (clear, amber, green, white) with dark gaps between.
gh-cupshelf (1024 x 2048, the west unit's 3370 x 3570 face... drawn
  upright): two upper shelves of jars over a lower row of two cupboard doors.
gh-zdoor (1024 x 2048): the plank door, vertical boards held by two ledges
  and a Z brace, a yellow sign plate at the latch side."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

lib = Path(sys.argv[1])
rng = np.random.default_rng(40900)


def woodimg(w, h, tone=(0.30, 0.19, 0.11)):
    g = np.asarray(Image.open(lib / "walnut-figured.png").convert("RGB").resize((w, h)), np.float32) / 255
    l = g.mean(axis=2, keepdims=True)
    return Image.fromarray((np.clip((0.6 + 0.4 * l / l.mean()) * np.array(tone, np.float32), 0, 1) * 255).astype(np.uint8))


COLS = [(200, 200, 190), (150, 96, 40), (70, 110, 60), (220, 220, 214), (120, 120, 110), (90, 60, 30)]


def jars(d, x0, x1, base, room):
    x = x0 + int(rng.uniform(10, 40))
    while x < x1 - 30:
        c = COLS[rng.integers(len(COLS))]
        if rng.random() < 0.5:                                  # a bottle
            w, h = int(rng.uniform(18, 30)), int(room * rng.uniform(0.45, 0.8))
            d.rectangle((x, base - h, x + w, base), fill=c)
            d.rectangle((x + w // 3, base - h - room * 0.12, x + 2 * w // 3, base - h), fill=c)
            d.line((x + 3, base - h, x + 3, base - 4), fill=tuple(min(255, v + 50) for v in c), width=2)
        else:                                                   # a jar
            w, h = int(rng.uniform(30, 50)), int(room * rng.uniform(0.3, 0.5))
            d.rectangle((x, base - h, x + w, base), fill=c)
            d.rectangle((x - 2, base - h - 8, x + w + 2, base - h), fill=(40, 30, 20))
        x += w + int(rng.uniform(6, 30))


def shelf_bank(img, x0, x1, ys):
    d = ImageDraw.Draw(img)
    for top, bot in zip(ys[:-1], ys[1:]):
        d.rectangle((x0, top + 22, x1, bot), fill=(28, 19, 12))
        jars(d, x0, x1, bot - 2, bot - top - 22)
        d.rectangle((x0, bot, x1, bot + 22), fill=(80, 52, 30))


W, H = 2048, 900
img = woodimg(W, H)
for k in range(4):
    x0, x1 = int(k * W / 4) + 30, int((k + 1) * W / 4) - 30
    shelf_bank(img, x0, x1, [int(y) for y in np.linspace(30, H - 30, 6)])
img.save(lib / "gh-jarshelf.png")

W, H = 1024, 2048
img = woodimg(W, H)
shelf_bank(img, 40, W - 40, [40, 380, 720, 1060])
d = ImageDraw.Draw(img)
for x0, x1 in ((40, W // 2 - 10), (W // 2 + 10, W - 40)):          # two cupboard doors
    d.rectangle((x0, 1100, x1, H - 40), outline=(18, 12, 8), width=10)
    d.rectangle((x0 + 40, 1140, x1 - 40, H - 80), outline=(110, 74, 44), width=6)
    d.ellipse(((x1 - 70) if x0 < W // 2 else (x0 + 40), 1520, (x1 - 40) if x0 < W // 2 else (x0 + 70), 1550), fill=(150, 120, 60))
img.save(lib / "gh-cupshelf.png")

W, H = 1024, 2048
planks = np.asarray(Image.open(lib / "gh-wall.png").convert("RGB").resize((W, H)), np.float32) / 255
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
img = planks * 1.15
cross = np.rot90(np.asarray(Image.open(lib / "gh-wall.png").convert("RGB").resize((H, W)), np.float32) / 255)[:, :W] * 1.35


def bar(p, q, width):
    (x0, y0), (x1, y1) = p, q
    n = np.array([-(y1 - y0), x1 - x0], float); n /= np.linalg.norm(n); h = width / 2
    poly = [(x0 + n[0] * h, y0 + n[1] * h), (x1 + n[0] * h, y1 + n[1] * h), (x1 - n[0] * h, y1 - n[1] * h), (x0 - n[0] * h, y0 - n[1] * h)]
    d.polygon(poly, fill=150)
    d.line([poly[0], poly[1]], fill=210, width=10); d.line([poly[3], poly[2]], fill=40, width=12)


mask = Image.new("L", (W, H), 0)
m = ImageDraw.Draw(mask)
for y in (300, H - 300):
    m.rectangle((40, y - 80, W - 40, y + 80), fill=255); bar((40, y), (W - 40, y), 160)
m.line((120, H - 380, W - 120, 380), fill=255, width=150); bar((120, H - 380), (W - 120, 380), 150)
a = np.asarray(mask, np.float32)[..., None] / 255
img = img * (1 - a) + cross * a
img = img * (np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128)
out = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
ImageDraw.Draw(out).rectangle((W - 170, 980, W - 90, 1110), fill=(200, 170, 40))       # the yellow plate
out.save(lib / "gh-zdoor.png")
print("gh-jarshelf gh-cupshelf gh-zdoor")
