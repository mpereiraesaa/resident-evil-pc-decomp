"""rug40c0.py OUT : the layout ROOM40C0's Persian rug is generated from (HD art
cams 0-4; every view is too oblique to rectify it cleanly). The rug is
9550 square: a dark brown outer border band (8% of the side) scattered with
cream flower clusters between two thin cream guard stripes; a cream-beige
field densely sprinkled with small dark-brown flowers; a central medallion
- a pale cream centre with a fine lattice, ringed by a broad dark-brown
diamond with cream blossoms and pointed ends toward the four edge
midpoints; dark corner spandrels echoing the diamond. Used as the
img2img start image for texgen (--picture). 1024 px square."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
N = 1024
rng = np.random.default_rng(40121)
CREAM, BROWN, DARK = (206, 186, 150), (86, 52, 34), (52, 30, 20)
img = Image.new("RGB", (N, N), CREAM)
d = ImageDraw.Draw(img)


def blossoms(box, count, colour, size, mask=None):
    x0, y0, x1, y1 = box
    for _ in range(count):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if mask is not None and not mask(x, y):
            continue
        r = rng.uniform(0.6, 1.0) * size
        for k in range(5):
            a = 2 * np.pi * k / 5 + rng.uniform(0, 1)
            cx, cy = x + r * 0.7 * np.cos(a), y + r * 0.7 * np.sin(a)
            d.ellipse((cx - r * 0.55, cy - r * 0.55, cx + r * 0.55, cy + r * 0.55), fill=colour)


B = int(N * 0.08)
# The field's sprinkle of small dark flowers.
blossoms((B, B, N - B, N - B), 4200, BROWN, 5)
# The corner spandrels: dark quarter-diamonds in each field corner.
for sx, sy in ((B, B), (N - B, B), (B, N - B), (N - B, N - B)):
    dx, dy = (1 if sx == B else -1), (1 if sy == B else -1)
    d.polygon([(sx, sy), (sx + dx * 150, sy), (sx, sy + dy * 150)], fill=BROWN)
c = N / 2
# The medallion: a broad dark diamond ring with pointed ends, a pale lattice centre.
outer, inner = 360, 230
d.polygon([(c, c - outer), (c + outer, c), (c, c + outer), (c - outer, c)], fill=DARK)
d.polygon([(c, c - outer - 60), (c + 30, c - outer), (c - 30, c - outer)], fill=DARK)
d.polygon([(c, c + outer + 60), (c + 30, c + outer), (c - 30, c + outer)], fill=DARK)
d.polygon([(c - outer - 60, c), (c - outer, c - 30), (c - outer, c + 30)], fill=DARK)
d.polygon([(c + outer + 60, c), (c + outer, c - 30), (c + outer, c + 30)], fill=DARK)
in_ring = lambda x, y: inner + 15 < abs(x - c) + abs(y - c) < outer - 10
blossoms((c - outer, c - outer, c + outer, c + outer), 900, CREAM, 11, in_ring)
lattice = Image.new("RGB", (N, N), (222, 204, 168))                 # its fine lattice, clipped to the centre
dl = ImageDraw.Draw(lattice)
for k in range(-2 * inner, 2 * inner, 18):
    dl.line((c + k - inner, c - inner, c + k + inner, c + inner), fill=(176, 148, 112), width=2)
    dl.line((c + k - inner, c + inner, c + k + inner, c - inner), fill=(176, 148, 112), width=2)
mask = Image.new("L", (N, N), 0)
ImageDraw.Draw(mask).polygon([(c, c - inner), (c + inner, c), (c, c + inner), (c - inner, c)], fill=255)
img = Image.composite(lattice, img, mask)
d = ImageDraw.Draw(img)
blossoms((c - inner, c - inner, c + inner, c + inner), 160, BROWN, 9, lambda x, y: abs(x - c) + abs(y - c) < inner - 20)
# The border band: dark with cream flower clusters between thin cream guards.
for box in ((0, 0, N, B), (0, N - B, N, N), (0, 0, B, N), (N - B, 0, N, N)):
    d.rectangle(box, fill=DARK)
blossoms((0, 0, N, N), 1300, CREAM, 10, lambda x, y: min(x, y, N - x, N - y) < B - 16 and min(x, y, N - x, N - y) > 16)
for inset, w in ((10, 4), (B - 10, 5), (B + 6, 3)):
    d.rectangle((inset, inset, N - inset, N - inset), outline=CREAM, width=w)
img = img.filter(ImageFilter.GaussianBlur(0.8))
img.save(out)
print(out)
# Finishing (2026-10-23, after texgen generate --picture seed 41220, upscale
# to 2048 and refine 0.3 for wool pile): the picture is darkened and warmed
# to the art's dim worn rug, x [0.58, 0.50, 0.44]; library pictures are
# copied as-is (no gain), so its brightness lives in the picture.
