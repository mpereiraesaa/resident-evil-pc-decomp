"""feathers7150.py OUT : the stuffed hawks' plumage in ROOM7150 (cams 5-7):
rows of overlapping rounded feathers, dark brown with rufous and buff
edges and a pale shaft, staggered like scales. For tile 300: 2048 px,
wrapping both ways (feathers drawn across the seams)."""
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
rng = np.random.default_rng(7151)
N = 2048
img = Image.new("RGB", (N, N), (46, 30, 20))
d = ImageDraw.Draw(img)
fw, fh = 150, 190                                 # a feather's width and length in px
rows = int(N / (fh * 0.5))
cols = int(N / fw)
for r in range(-2, rows + 2):                         # drawn top to bottom: lower rows overlap upper
    for c in range(cols + 1):
        cx = c * fw + (fw / 2 if r % 2 else 0) + rng.normal(0, 22)
        cy = r * fh * 0.5 + rng.normal(0, 16)
        fws, fhs = fw * rng.uniform(0.8, 1.2), fh * rng.uniform(0.8, 1.2)
        body = np.array(rng.choice([[62, 40, 24], [74, 46, 26], [52, 34, 22], [88, 56, 30]]), float) * rng.uniform(0.85, 1.15)
        edge = np.array(rng.choice([[150, 92, 46], [170, 120, 70], [128, 74, 38]]), float)
        for dx in (-N, 0, N):
            for dy in (-N, 0, N):
                x, y = cx + dx, cy + dy
                if -fw < x < N + fw and -fh < y < N + fh:
                    for k, (scale, col) in enumerate(((1.0, edge), (0.82, body))):
                        pts = [(x + scale * fws / 2 * math.sin(t), y - fhs * 0.15 + scale * fhs * 0.5 * (1 - math.cos(t)) * 0.9)
                               for t in np.linspace(-math.pi * 0.95, math.pi * 0.95, 30)]
                        d.polygon(pts, fill=tuple(int(v) for v in col))
                    d.line([(x, y - fhs * 0.15), (x, y + fhs * 0.6)], fill=(150, 124, 92), width=2)
                    for b in np.linspace(0.05, 0.8, 9):          # barbs angled off the shaft
                        yy = y - fhs * 0.15 + b * fhs * 0.8
                        for side in (-1, 1):
                            d.line([(x, yy), (x + side * fws * 0.3, yy + fhs * 0.12)], fill=tuple(int(v * 0.8) for v in body), width=2)
img = img.filter(ImageFilter.GaussianBlur(1.6))
a = np.asarray(img, np.float32)
a *= (1 + 0.04 * rng.standard_normal((N, N)))[..., None]
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(out)
print(out)
