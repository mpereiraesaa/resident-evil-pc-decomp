"""clock6100.py WOOD OUT : ROOM6100's grandfather clock dial, drawn at 2048 px
(the original cam 2 shows it at ~40 px: a round silvered dial engraved with
pale leafy scrolls, a dark chapter ring, two dark hands). The square around
the dial is the case's dark wood (WOOD, a library texture), with a gilt bezel."""
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

wood_path, out = sys.argv[1], sys.argv[2]
N = 2048
rng = np.random.default_rng(6100)
wood = Image.open(wood_path).convert("RGB").resize((N, N), Image.LANCZOS)
img = Image.fromarray((np.asarray(wood, np.float32) * 0.8).astype(np.uint8))
d = ImageDraw.Draw(img)
c, R = N / 2, N * 0.44

# gilt bezel, then the silvered dial with a soft radial sheen
d.ellipse([c - R - 60, c - R - 60, c + R + 60, c + R + 60], fill=(150, 112, 52))
d.ellipse([c - R - 30, c - R - 30, c + R + 30, c + R + 30], fill=(112, 80, 36))
yy, xx = np.mgrid[0:N, 0:N]
r = np.hypot(xx - c, yy - c) / R
sheen = np.clip(1 - 0.25 * r ** 2 + 0.04 * rng.standard_normal((N, N)), 0, 1)
dial = np.stack([186 * sheen, 190 * sheen, 176 * sheen], -1)
mask = r <= 1
a = np.asarray(img).copy()
a[mask] = dial[mask]
img = Image.fromarray(a.astype(np.uint8))
d = ImageDraw.Draw(img)

# engraved leafy scrolls inside the chapter ring: spirals with leaf blobs
eng = Image.new("L", (N, N), 0)
e = ImageDraw.Draw(eng)
for k in range(8):
    base = k * math.pi / 4
    pts = []
    for t in np.linspace(0, 1, 60):
        ang = base + 1.9 * t
        rad = R * (0.15 + 0.5 * t)
        pts.append((c + rad * math.cos(ang), c + rad * math.sin(ang)))
    e.line(pts, fill=255, width=14)
    for t in np.linspace(0.2, 0.95, 6):
        ang = base + 1.9 * t
        rad = R * (0.15 + 0.5 * t)
        px, py = c + rad * math.cos(ang), c + rad * math.sin(ang)
        lr = 26 + 18 * t
        e.ellipse([px - lr, py - lr * 0.55, px + lr, py + lr * 0.55], fill=255)
eng = eng.filter(ImageFilter.GaussianBlur(3))
ea = np.asarray(eng, np.float32)[..., None] / 255
a = np.asarray(img, np.float32)
a = a * (1 - 0.35 * ea) + np.array([226, 230, 214]) * 0.35 * ea * (r[..., None] < 0.72)
img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
d = ImageDraw.Draw(img)

# chapter ring: two dark circles, minute ticks, Roman hours
for rr, w in ((0.97, 10), (0.74, 8)):
    d.ellipse([c - R * rr, c - R * rr, c + R * rr, c + R * rr], outline=(40, 34, 28), width=w)
for m in range(60):
    ang = m * math.pi / 30 - math.pi / 2
    r0 = 0.90 if m % 5 else 0.86
    d.line([(c + R * r0 * math.cos(ang), c + R * r0 * math.sin(ang)),
            (c + R * 0.96 * math.cos(ang), c + R * 0.96 * math.sin(ang))], fill=(40, 34, 28), width=8 if m % 5 == 0 else 4)
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 120)
for h, label in enumerate("XII I II III IIII V VI VII VIII IX X XI".split()):
    ang = h * math.pi / 6 - math.pi / 2
    px, py = c + R * 0.80 * math.cos(ang), c + R * 0.80 * math.sin(ang)
    t = Image.new("RGBA", (420, 160), (0, 0, 0, 0))
    ImageDraw.Draw(t).text((210, 80), label, font=font, fill=(36, 30, 26, 255), anchor="mm")
    t = t.rotate(-math.degrees(ang + math.pi / 2), resample=Image.BICUBIC, expand=True)
    img.paste(t, (int(px - t.width / 2), int(py - t.height / 2)), t)
d = ImageDraw.Draw(img)

# hands at about ten past ten, spade tips
for ang, length, w in ((-math.pi / 2 - math.radians(55), 0.50, 30), (-math.pi / 2 + math.radians(60), 0.72, 20)):
    tip = (c + R * length * math.cos(ang), c + R * length * math.sin(ang))
    d.line([(c, c), tip], fill=(22, 18, 16), width=w)
    d.ellipse([tip[0] - w * 1.6, tip[1] - w * 1.6, tip[0] + w * 1.6, tip[1] + w * 1.6], fill=(22, 18, 16))
d.ellipse([c - 45, c - 45, c + 45, c + 45], fill=(120, 90, 40))
img.save(out)
print(out)
