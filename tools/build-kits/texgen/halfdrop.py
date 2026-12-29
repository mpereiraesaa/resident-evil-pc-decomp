"""halfdrop.py SRC AXIS X1 Y0 Y1 OUT: a symmetrical medallion from SRC's half
right of AXIS, laid out in a half-drop repeat on a 4096 tile, recoloured."""
import sys
import numpy as np
from PIL import Image, ImageFilter
src, axis, x1, y0, y1, out = sys.argv[1], *map(int, sys.argv[2:6]), sys.argv[6]
a = np.asarray(Image.open(src).convert('L')).astype(float)
L = a[y0:y1, axis:x1]
lo, hi = np.percentile(a, 30), np.percentile(a, 80)
m = np.clip((L - lo) / (hi - lo), 0, 1)
half_w = m.shape[1]
med = np.concatenate([m[:, ::-1], m], axis=1)          # mirrored: symmetric about the stem
h, w = med.shape
yy, xx = np.mgrid[:h, :w]
border = 1.9 - 1.3 * np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2))
env = np.clip(border, 0, 1)   # feather only the cut edges
med *= env
T, cell = 4096, 2048
def scaled(size):
    k = min(size / h, 0.95 * cell / w)
    return np.asarray(Image.fromarray((med * 255).astype(np.uint8)).resize((int(w * k), int(h * k)), Image.LANCZOS)).astype(float) / 255
# Two columns 2048 apart, each repeating every 2048, the second dropped by
# 1024: medallions never overlap sideways, so their faded ends make a
# checker, not a band; a small fleuron in each gap between three.
big, small = scaled(1950), scaled(700)
mask = np.zeros((T, T))
centres = [(x, y, big) for x, y0 in ((0, 0), (2048, 1024)) for y in (y0, y0 + 2048)]
centres += [(x, y, small) for x, y0 in ((1024, 0), (3072, 1024)) for y in (y0, y0 + 2048)]
for cx, cy, mm in centres:
    mh, mw = mm.shape
    for dx in (-T, 0, T):
        for dy in (-T, 0, T):
            x0, yA = cx + dx - mw // 2, cy + dy - mh // 2
            xs, ys = max(x0, 0), max(yA, 0)
            xe, ye = min(x0 + mw, T), min(yA + mh, T)
            if xs < xe and ys < ye:
                mask[ys:ye, xs:xe] = np.maximum(mask[ys:ye, xs:xe], mm[ys - yA:ye - yA, xs - x0:xe - x0])
pad = 16   # blur across the wrap so the tile's edges meet
wrapped = np.pad(mask, pad, mode='wrap')
mask = np.asarray(Image.fromarray((wrapped * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))).astype(float)[pad:-pad, pad:-pad] / 255
mask = mask * mask * (3 - 2 * mask)
ground = np.array([84, 72, 14.]); leaf = np.array([168, 170, 66.])
img = ground * (1 - mask[..., None]) + leaf * mask[..., None]
rng = np.random.default_rng(2010)
cells = np.tile(rng.random((256, 256)), (3, 3))   # periodic: resized three times over, the middle kept
noise = np.asarray(Image.fromarray((cells * 255).astype(np.uint8)).resize((3 * T, 3 * T), Image.BICUBIC)).astype(float)[T:2 * T, T:2 * T] / 255 - 0.5
img *= (1 + 0.10 * noise)[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
t = Image.open(out).resize((512, 512)); s = Image.new('RGB', (1024, 1024))
for x in (0, 512):
    for y in (0, 512):
        s.paste(t, (x, y))
s.save(out.replace('.png', '-preview.png'))
