"""stencil70c0.py OUT : the stencilled border inside ROOM70C0's wall panels
(cam 3): faint grey-brown flourishes on the beige plaster. Each motif is a
quatrefoil of curling leaves round a dot, four-fold symmetric so the strips
read the same running up a stile or along a rail. Two motifs per repeat on a
half-drop grid; for tile 600: 4096 px, wraps both ways."""
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(7014)
N, S = 4096, 2
M = N * S
mask = Image.new("L", (M, M), 0)
d = ImageDraw.Draw(mask)


def brush(pts, w0, w1):
    for k, (x, y) in enumerate(pts):
        r = (w0 + (w1 - w0) * k / max(len(pts) - 1, 1)) / 2
        d.ellipse([x - r, y - r, x + r, y + r], fill=255)


def motif(cx, cy, R):
    for q in range(4):
        a0 = q * math.pi / 2
        # a leaf out along the axis, curling back at its tip
        pts = []
        for t in np.linspace(0, 1, 300):
            r = R * (0.18 + 0.72 * t)
            a = a0 + 0.55 * math.sin(math.pi * t) * (1 if t < 0.8 else 1 + 3 * (t - 0.8))
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        brush(pts, 0.16 * R, 0.05 * R)
        pts = [(cx + R * (0.18 + 0.72 * t) * math.cos(a0 - 0.55 * math.sin(math.pi * t) * (1 if t < 0.8 else 1 + 3 * (t - 0.8))),
                cy + R * (0.18 + 0.72 * t) * math.sin(a0 - 0.55 * math.sin(math.pi * t) * (1 if t < 0.8 else 1 + 3 * (t - 0.8))))
               for t in np.linspace(0, 1, 300)]
        brush(pts, 0.16 * R, 0.05 * R)
        tip = (cx + R * 1.02 * math.cos(a0 + math.pi / 4), cy + R * 1.02 * math.sin(a0 + math.pi / 4))
        d.ellipse([tip[0] - 0.07 * R, tip[1] - 0.07 * R, tip[0] + 0.07 * R, tip[1] + 0.07 * R], fill=255)
    d.ellipse([cx - 0.14 * R, cy - 0.14 * R, cx + 0.14 * R, cy + 0.14 * R], fill=255)


R = M * 0.17
for cx, cy in ((M * 0.25, M * 0.25), (M * 0.75, M * 0.75)):
    for dx in (-M, 0, M):                      # drawn across the seams so it wraps
        for dy in (-M, 0, M):
            motif(cx + dx, cy + dy, R)
mask = mask.filter(ImageFilter.GaussianBlur(4)).resize((N, N), Image.LANCZOS)
m = np.asarray(mask, np.float32) / 255
cloud = ndimage.gaussian_filter(rng.standard_normal((N, N)), 90, mode="wrap")
m *= np.clip(0.75 + 0.5 * cloud / cloud.std(), 0.35, 1)          # worn, uneven paint
ground = np.array([172, 158, 128], np.float32)
ink = np.array([128, 116, 96], np.float32)
img = ground * (1 - m[..., None]) + ink * m[..., None]
mott = ndimage.gaussian_filter(rng.standard_normal((N, N)), 160, mode="wrap")
grain = ndimage.gaussian_filter(rng.standard_normal((N, N)), 1.0, mode="wrap")
img *= (1 + 0.04 * mott / mott.std() + 0.015 * grain)[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
