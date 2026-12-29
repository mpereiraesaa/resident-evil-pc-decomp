"""damaskstripe7150.py OUT : ROOM7150's wallpaper (cams 4-7): warm tan paper
in vertical bands, a narrow plain band edged by two fine darker lines
between wide bands of tone-on-tone damask (an ogee trellis of small
leaf-and-scroll sprigs, a shade darker than the ground). Four bands across
one repeat; for tile 2000 (4096 px), wrapping both ways."""
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(7150)
N = 4096
bands = 4
bw = N / bands
plain = 0.22 * bw                                  # the plain band's width
mask = Image.new("L", (N, N), 0)
d = ImageDraw.Draw(mask)


def sprig(cx, cy, s):
    """A small leaf-and-scroll sprig: a stem, two leaves, two curls."""
    d.line([(cx, cy - s), (cx, cy + s)], fill=255, width=max(3, int(s * 0.08)))
    for side in (-1, 1):
        pts = []
        for t in np.linspace(0, 1, 30):
            a = side * (0.4 + 1.6 * t)
            r = s * 0.55 * (1 - 0.6 * t)
            pts.append((cx + side * s * 0.15 + r * math.sin(a) * side, cy - s * 0.2 - r * math.cos(a)))
        d.line(pts, fill=255, width=max(3, int(s * 0.07)))
        leaf = [(cx, cy + s * 0.1)]
        for t in np.linspace(0, 1, 16):
            leaf.append((cx + side * s * 0.6 * t, cy + s * 0.1 + s * 0.35 * t - s * 0.22 * math.sin(math.pi * t)))
        for t in np.linspace(1, 0, 16):
            leaf.append((cx + side * s * 0.6 * t, cy + s * 0.1 + s * 0.35 * t + s * 0.05 * math.sin(math.pi * t)))
        d.polygon(leaf, fill=255)
    d.ellipse([cx - s * 0.12, cy - s * 1.15, cx + s * 0.12, cy - s * 0.9], fill=255)


rows = 6
rh = N / rows
for b in range(bands):
    x0 = b * bw + plain
    w = bw - plain
    cx = x0 + w / 2
    for r in range(-1, rows + 1):
        cy = r * rh + rh / 2
        ew, eh = w * 0.3, rh * 0.46           # a medallion: an oval frame round a sprig
        d.ellipse([cx - ew, cy - eh, cx + ew, cy + eh], outline=255, width=10)
        d.ellipse([cx - ew * 0.8, cy - eh * 0.85, cx + ew * 0.8, cy + eh * 0.85], outline=200, width=5)
        sprig(cx, cy, rh * 0.26)
        for side in (-1, 1):                   # scrolls joining it to the next
            pts = [(cx + side * w * (0.1 + 0.3 * math.sin(math.pi * t)), cy + eh + (rh - 2 * eh) * t) for t in np.linspace(0, 1, 40)]
            d.line(pts, fill=230, width=7)
            sprig(cx + side * w * 0.38, cy + rh / 2, rh * 0.12)
mask = mask.filter(ImageFilter.GaussianBlur(2.5))
m = np.asarray(mask, np.float32) / 255
ground = np.array([186, 156, 118], np.float32)
# a fine lace filling the damask bands, behind the medallions
lace = ndimage.gaussian_filter(rng.standard_normal((N, N)), 2.2, mode="wrap")
lace = np.clip((np.abs(lace / lace.std()) < 0.45) * 1.0, 0, 1)
lace = ndimage.gaussian_filter(lace, 1.0)
inband = ((np.arange(N) % bw) > plain + 0.05 * bw).astype(np.float32)[None, :]
img = ground * (1 - 0.24 * np.maximum(m, 0.6 * lace * inband))[..., None]
x = np.arange(N)
for b in range(bands):                             # the plain band's two fine edge lines
    for lx in (b * bw + 0.04 * bw, b * bw + plain - 0.04 * bw):
        img[:, int(lx):int(lx) + 6] *= 0.82
paper = ndimage.gaussian_filter(rng.standard_normal((N, N)), 1.2, mode="wrap")
cloud = ndimage.gaussian_filter(rng.standard_normal((N, N)), 160, mode="wrap")
img *= (1 + 0.02 * paper / paper.std() + 0.02 * cloud / cloud.std())[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
