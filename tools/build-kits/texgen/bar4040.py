"""bar4040.py LIBDIR : ROOM4040's materials and one-off pictures (HD art).
gh-lattice: the bar counter's front, dark varnished wood under a raised
  diamond lattice of thin strips (cam 0), seamless, 1024 px = 600 units.
gh-pool-felt: the pool table's green baize (cams 4, 5), seamless.
gh-dartboard: the dartboard (cams 2, 4), black and cream segments with red
  and green rings in a dark surround, 1024 x 1024."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

lib = Path(sys.argv[1])
rng = np.random.default_rng(40400)
N = 1024


def noise(sig, shape=(N, N)):
    n = ndimage.gaussian_filter(rng.standard_normal(shape), sig, mode="wrap")
    return n / n.std()


# The counter's lattice.
wood = np.asarray(Image.open(lib / "mahogany-warm.png").convert("RGB").resize((N, N)), np.float32) / 255
lum = wood.mean(axis=2, keepdims=True)
base = (0.6 + 0.4 * lum / lum.mean()) * np.array([0.22, 0.13, 0.07], np.float32)
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
P = N / 4                                                  # four diamonds across the repeat
d1, d2 = (xx + yy) % P, (xx - yy) % P
strip = np.minimum(np.minimum(d1, P - d1), np.minimum(d2, P - d2))
on = strip < 14
lit = ((d1 < 14) & (d1 > 4)) | ((d2 < 14) & (d2 > 4))
img = np.where(on[..., None], base * np.where(lit, 1.7, 1.25)[..., None], base * 0.8)
Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(lib / "gh-lattice.png")

# The baize.
felt = np.array([0.10, 0.28, 0.17], np.float32) * (1 + 0.05 * noise(30)[..., None] + 0.04 * noise(1.2)[..., None])
Image.fromarray((np.clip(felt, 0, 1) * 255).astype(np.uint8)).save(lib / "gh-pool-felt.png")

# The dartboard.
img = Image.new("RGB", (N, N), (30, 22, 16))
d = ImageDraw.Draw(img)
c, R = N / 2, N * 0.46
d.ellipse((c - R, c - R, c + R, c + R), fill=(18, 18, 18))
rings = [(1.00, 0.80, None), (0.80, 0.74, "ring"), (0.74, 0.48, None), (0.48, 0.43, "ring"), (0.43, 0.10, None)]
for k in range(20):
    a0, a1 = 360 * k / 20 - 9, 360 * (k + 1) / 20 - 9
    for outer, inner, kind in rings:
        if kind == "ring":
            col = (150, 28, 24) if k % 2 == 0 else (24, 100, 48)
        else:
            col = (16, 16, 16) if k % 2 == 0 else (205, 192, 160)
        d.pieslice((c - R * outer * 0.8, c - R * outer * 0.8, c + R * outer * 0.8, c + R * outer * 0.8), a0, a1, fill=col)
    for outer, inner, kind in rings:
        pass
d.ellipse((c - R * 0.08, c - R * 0.08, c + R * 0.08, c + R * 0.08), fill=(24, 100, 48))
d.ellipse((c - R * 0.035, c - R * 0.035, c + R * 0.035, c + R * 0.035), fill=(150, 28, 24))
img = img.filter(ImageFilter.GaussianBlur(1.2))
a = np.asarray(img, np.float32) / 255 * (1 + 0.04 * noise(2)[..., None])
Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(lib / "gh-dartboard.png")
print("gh-lattice gh-pool-felt gh-dartboard")

# The bottle shelf behind the bar (cam 0; 2048 x 1680, its 5000 x 4100 face):
# a dark walnut cabinet, a cupboard door with a knob on the left, three open
# bays of three shelves with a few bottles and jars, a top board.
W, H = 2048, 1680
wood = np.asarray(Image.open(lib / "walnut-figured.png").convert("RGB").resize((W, H)), np.float32) / 255
lum = wood.mean(axis=2, keepdims=True)
case = (0.6 + 0.4 * lum / lum.mean()) * np.array([0.30, 0.19, 0.11], np.float32)
img = Image.fromarray((np.clip(case, 0, 1) * 255).astype(np.uint8))
d = ImageDraw.Draw(img)
shade = Image.new("L", (W, H), 128)
s = ImageDraw.Draw(shade)
F = 60
s.rectangle((0, 0, W, F), fill=180)                                  # top board, lit
door = (F, F + 30, int(W * 0.30), H - F)
s.rectangle(door, fill=140)
s.line((door[0], door[1], door[2], door[1]), fill=200, width=8); s.line((door[0], door[1], door[0], door[3]), fill=195, width=8)
s.line((door[0], door[3], door[2], door[3]), fill=50, width=10); s.line((door[2], door[1], door[2], door[3]), fill=50, width=10)
d.ellipse((door[2] - 70, H * 0.62 - 22, door[2] - 26, H * 0.62 + 22), fill=(120, 96, 50))
bays = [(int(W * 0.30) + 40, int(W * 0.53)), (int(W * 0.53) + 40, int(W * 0.76)), (int(W * 0.76) + 40, W - F)]
for x0, x1 in bays:
    d.rectangle((x0, F + 30, x1, H - F), fill=(46, 30, 18))           # the shadowed inside
    for k, y in enumerate(np.linspace(F + 30, H - F, 4)[1:]):
        y = int(y)
        d.rectangle((x0, y - 26, x1, y), fill=(70, 46, 26))           # a shelf board
        s.line((x0, y - 26, x1, y - 26), fill=200, width=5)
        top = int(np.linspace(F + 30, H - F, 4)[k]) + 30
        x = x0 + int(rng.uniform(20, 80))
        while x < x1 - 60 and rng.random() < 0.8:                     # a few bottles and jars
            if rng.random() < 0.6:
                w, h = int(rng.uniform(26, 40)), int(rng.uniform(120, 200))
                c = [(70, 40, 20), (40, 60, 34), (150, 140, 120), (110, 30, 24)][rng.integers(4)]
                d.rectangle((x, y - 26 - h, x + w, y - 26), fill=c)
                d.rectangle((x + w // 3, y - 26 - h - 40, x + 2 * w // 3, y - 26 - h), fill=c)
            else:
                w, h = int(rng.uniform(60, 100)), int(rng.uniform(60, 90))
                d.rectangle((x, y - 26 - h, x + w, y - 26), fill=(180, 170, 150))
            x += w + int(rng.uniform(60, 220))
for x0, x1 in bays:                                                  # the uprights between bays
    s.rectangle((x0 - 40, F, x0, H - F), fill=150)
a = np.asarray(img, np.float32) / 255 * (np.asarray(shade.filter(ImageFilter.GaussianBlur(3)), np.float32)[..., None] / 128)
Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(lib / "gh-barshelf.png")
print("gh-barshelf")
