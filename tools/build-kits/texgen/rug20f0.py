"""rug20f0.py OUT : the start picture for ROOM20F0's rug (6420 x 4030 units,
measured on the floor from HD cams 3 and 4), drawn from the parts the art
shows round the table: a cream outer guard; a salmon-tan border with a cream
vine and large sage-grey leafy rosettes; a thin cream inner guard with a
stepped edge; an ochre-tan field with a big cream lozenge outlined in salmon,
quarter lozenges in the corners, and cream rosettes with sage hearts.
make_texture.py (img2img, --picture) then gives it a woven, worn look."""
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
W, H = 2048, 1286
SS = 2
CREAM, CREAM2 = (214, 190, 150), (196, 170, 128)
SALMON, TAN, OCHRE = (196, 128, 86), (186, 140, 96), (194, 150, 98)
SAGE, SAGE2 = (128, 128, 98), (104, 108, 84)
img = Image.new("RGB", (W * SS, H * SS), OCHRE)
d = ImageDraw.Draw(img)
s = SS
rng = np.random.default_rng(2015)


def R(x0, y0, x1, y1, c):
    d.rectangle([x0 * s, y0 * s, x1 * s, y1 * s], fill=c)


def ring(inset, width, c):
    R(inset, inset, W - inset, inset + width, c); R(inset, H - inset - width, W - inset, H - inset, c)
    R(inset, inset, inset + width, H - inset, c); R(W - inset - width, inset, W - inset, H - inset, c)


def rosette(cx, cy, r, petals, c_out, c_in, turn=0.0):
    for k in range(petals):
        a = turn + k * math.tau / petals
        pts = []
        for t in np.linspace(-1, 1, 9):
            rr = r * (0.25 + 0.75 * (1 - abs(t)) ** 0.6)
            aa = a + t * math.pi / petals * 0.9
            pts.append(((cx + rr * math.cos(aa)) * s, (cy + rr * math.sin(aa)) * s))
        pts.append((cx * s, cy * s))
        d.polygon(pts, fill=c_out)
    d.ellipse([(cx - r * 0.28) * s, (cy - r * 0.28) * s, (cx + r * 0.28) * s, (cy + r * 0.28) * s], fill=c_in)


def lozenge(cx, cy, rx, ry, fill, edge, w):
    d.polygon([((cx - rx - w) * s, cy * s), (cx * s, (cy - ry - w) * s), ((cx + rx + w) * s, cy * s), (cx * s, (cy + ry + w) * s)], fill=edge)
    d.polygon([((cx - rx) * s, cy * s), (cx * s, (cy - ry) * s), ((cx + rx) * s, cy * s), (cx * s, (cy + ry) * s)], fill=fill)


# Field: centre lozenge, corner quarters, rosettes.
lozenge(W / 2, H / 2, 620, 330, CREAM, SALMON, 30)
lozenge(W / 2, H / 2, 380, 200, TAN, SALMON, 16)
rosette(W / 2, H / 2, 150, 12, SAGE, CREAM, 0.0)
for cx, cy in ((240, 240), (W - 240, 240), (240, H - 240), (W - 240, H - 240)):
    lozenge(cx, cy, 300, 200, CREAM, SALMON, 22)
for cx, cy in ((520, H / 2), (W - 520, H / 2), (W / 2 - 520, 380), (W / 2 + 520, 380), (W / 2 - 520, H - 380), (W / 2 + 520, H - 380)):
    rosette(cx, cy, 95, 8, CREAM2, SAGE, 0.3)
for cx, cy in ((W / 2, 330), (W / 2, H - 330)):
    rosette(cx, cy, 70, 8, SAGE, CREAM, 0.0)
R(240, 240, W - 240, 246, CREAM); R(240, H - 246, W - 240, H - 240, CREAM)

# Border.
ring(0, 40, CREAM)
ring(40, 170, SALMON)
ring(210, 18, CREAM)
for t in range(0, W, 26):                               # the inner guard's stepped edge
    R(t, 228, t + 13, 240, CREAM); R(t, H - 240, t + 13, H - 228, CREAM)
for t in range(0, H, 26):
    R(228, t, 240, t + 13, CREAM); R(W - 240, t, W - 228, t + 13, CREAM)
# The vine: a cream wave along the border's middle.
for side in range(4):
    pts = []
    L = W if side < 2 else H
    for t in np.arange(40, L - 40, 6):
        off = 125 + 45 * math.sin(t / 360 * math.tau)
        if side == 0: pts.append((t, off))
        elif side == 1: pts.append((t, H - off))
        elif side == 2: pts.append((off, t))
        else: pts.append((W - off, t))
    d.line([(x * s, y * s) for x, y in pts], fill=CREAM2, width=12 * s)
# Rosettes in the border.
for x in np.arange(300, W - 200, 360):
    rosette(x, 125, 72, 9, SAGE, CREAM2, 0.2); rosette(x, H - 125, 72, 9, SAGE, CREAM2, 0.5)
for y in np.arange(330, H - 200, 330):
    rosette(125, y, 72, 9, SAGE, CREAM2, 0.1); rosette(W - 125, y, 72, 9, SAGE, CREAM2, 0.4)
for cx, cy in ((125, 125), (W - 125, 125), (125, H - 125), (W - 125, H - 125)):
    rosette(cx, cy, 80, 8, SAGE2, CREAM, 0.0)

img = img.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2))
a = np.asarray(img, np.float32)
a *= (1 + 0.06 * np.asarray(Image.fromarray((rng.standard_normal((H // 8, W // 8)) * 40 + 128).clip(0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), np.float32)[..., None] / 128 - 0.06)
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(out)
print(out)
