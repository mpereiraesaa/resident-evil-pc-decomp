"""medallion7000.py OUT : ROOM7000's floor medallion, redrawn at 4096 px from
the one original (cam 0 looks steeply down on it): a maroon square inside a
gold border holding a cream disc; on the disc thin concentric rings, sixteen
radial lines, eight interlacing circles, an eight-leaf grey-green rosette at the centre and four
curving sprays of gold-brown leaves round the rim. The picture covers the
rug's box: the floor between the walls, 2815 x 3110 units (cast from the
view), the disc 1290 in radius nearly filling it, a 90-unit gold border.
Width runs along x, height along z: 3708 x 4096 px."""
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
UX, UZ, UR, UB = 2815, 3110, 1290, 90         # room units: box across, up; disc radius; border
NH = 4096
NW = round(NH * UX / UZ)
rng = np.random.default_rng(7000)
PX = 2 * NH / UZ                              # drawn at 2x, then downsampled
MW, MH = round(UX * PX), 2 * NH
img = Image.new("RGB", (MW, MH), (150, 112, 50))
d = ImageDraw.Draw(img)
b = int(UB * PX)
d.rectangle([b, b, MW - b, MH - b], fill=(70, 16, 18))
d.rectangle([b - 14, b - 14, MW - b + 14, MH - b + 14], outline=(96, 66, 28), width=10)
cx0, cy0, R = MW / 2, MH / 2, UR * PX
d.ellipse([cx0 - R, cy0 - R, cx0 + R, cy0 + R], fill=(214, 206, 182))
ink, gold, sage = (118, 104, 70), (150, 112, 48), (122, 132, 104)
for rr, w in ((0.97, 16), (0.90, 12), (0.62, 12), (0.30, 10)):
    d.ellipse([cx0 - R * rr, cy0 - R * rr, cx0 + R * rr, cy0 + R * rr], outline=ink, width=w)
for k in range(16):
    a = k * math.pi / 8
    d.line([(cx0 + R * 0.1 * math.cos(a), cy0 + R * 0.1 * math.sin(a)),
            (cx0 + R * 0.9 * math.cos(a), cy0 + R * 0.9 * math.sin(a))], fill=ink, width=11)
for k in range(8):                            # the interlacing arcs crossing the rings
    a = k * math.pi / 4
    cx, cy, r = cx0 + R * 0.42 * math.cos(a), cy0 + R * 0.42 * math.sin(a), R * 0.55
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ink, width=8)


def leaf(cx, cy, ang, length, width, fill):
    pts = []
    for t in np.linspace(0, 1, 24):
        r = width * math.sin(math.pi * t) * (1 - 0.3 * t)
        pts.append((t * length, r))
    pts += [(t, -r) for t, r in reversed(pts)]
    ca, sa = math.cos(ang), math.sin(ang)
    d.polygon([(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts], fill=fill)
    d.line([(cx, cy), (cx + length * 0.9 * ca, cy + length * 0.9 * sa)], fill=(90, 80, 52), width=4)


for k in range(8):                            # the rosette
    a = k * math.pi / 4 + math.pi / 8
    leaf(cx0 + R * 0.04 * math.cos(a), cy0 + R * 0.04 * math.sin(a), a, R * 0.30, R * 0.075, sage)
for k in range(4):                            # four sprays curving round the rim
    base = k * math.pi / 2 + math.pi / 4
    pts = []
    for t in np.linspace(-0.55, 0.55, 40):
        a = base + t
        rr = R * (0.76 + 0.05 * math.cos(3 * t))
        pts.append((cx0 + rr * math.cos(a), cy0 + rr * math.sin(a)))
    d.line(pts, fill=(110, 84, 40), width=10)
    for j, t in enumerate(np.linspace(-0.52, 0.52, 13)):
        a = base + t
        rr = R * (0.76 + 0.05 * math.cos(3 * t))
        px, py = cx0 + rr * math.cos(a), cy0 + rr * math.sin(a)
        out_ang = a + (math.pi / 2.6 if j % 2 else -math.pi / 2.6) + (0.4 if t > 0 else -0.4)
        leaf(px, py, out_ang, R * 0.15, R * 0.055, gold)
img = img.filter(ImageFilter.GaussianBlur(1.2)).resize((NW, NH), Image.LANCZOS)
a = np.asarray(img, np.float32)
grain = ndimage.gaussian_filter(rng.standard_normal((NH, NW)), 1.0)
wear = ndimage.gaussian_filter(rng.standard_normal((NH // 16 + 1, NW // 16 + 1)), 3)
wear = np.kron(wear / wear.std(), np.ones((16, 16)))[:NH, :NW]
a *= (1 + 0.04 * grain - 0.02 * np.clip(wear, 0, 3))[..., None]
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(out)
print(out)
