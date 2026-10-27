"""door4p.py GRAIN OUT: a clean four-panel door picture (2048x4096) from a
seamless wood-grain tile, laid out to the readings' leaf_panels fractions:
vertical grain on stiles, muntin and panels, horizontal on rails, a bevel
round each panel (lit top/left from above-left), recoloured to dark walnut."""
import sys
import numpy as np
from PIL import Image, ImageFilter
grain, out = sys.argv[1], sys.argv[2]
W, H = 2048, 4096
g = Image.open(grain).convert('L').resize((1024, 1024))
v = np.asarray(g).astype(float)
lo, hi = np.percentile(v, 2), np.percentile(v, 98)
v = 0.55 + 0.45 * np.clip((v - lo) / (hi - lo), 0, 1)   # grain normalised: a subtle figure, not the tile's darkness
vert = np.tile(v, (4, 2))[:H, :W]                       # grain as drawn (vertical in the library tiles)
hori = np.tile(v.T, (4, 2))[:H, :W]
shade = vert.copy()
panels = [(0.13, 0.085, 0.465, 0.49), (0.535, 0.085, 0.87, 0.49), (0.13, 0.58, 0.465, 0.87), (0.535, 0.58, 0.87, 0.87)]
inner = [(0.165, 0.103, 0.43, 0.472), (0.57, 0.103, 0.835, 0.472), (0.165, 0.598, 0.43, 0.852), (0.57, 0.598, 0.835, 0.852)]
light = np.ones((H, W))
r, c = np.mgrid[:H, :W] / np.array([H, W])[:, None, None]   # row and column fractions
# rails: rows outside the panels' height bands, between the stiles
for y0, y1 in ((0.0, 0.085), (0.49, 0.58), (0.87, 1.0)):
    m = (r >= y0) & (r < y1) & (c >= 0.13) & (c < 0.87)
    shade[m] = hori[m]
for (x0, y0, x1, y1), (a0, b0, a1, b1) in zip(panels, inner):
    inside = (c >= x0) & (c < x1) & (r >= y0) & (r < y1)
    field = (c >= a0) & (c < a1) & (r >= b0) & (r < b1)
    bevel = inside & ~field
    # bevel faces: which side of the field each pixel lies on
    top = bevel & (r < b0); bottom = bevel & (r >= b1)
    left = bevel & (c < a0) & ~top & ~bottom; right = bevel & (c >= a1) & ~top & ~bottom
    light[top] = 1.25; light[left] = 1.12; light[bottom] = 0.62; light[right] = 0.75
    light[field] = 1.05
    # a thin dark groove where the panel meets the frame
    edge = inside & ~(((c >= x0 + 0.004) & (c < x1 - 0.004) & (r >= y0 + 0.002) & (r < y1 - 0.002)))
    light[edge] = 0.35
lum = shade * light
lum = np.asarray(Image.fromarray((np.clip(lum, 0, 1.5) / 1.5 * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))).astype(float) / 255 * 1.5
dark, bright = np.array([14, 10, 6.]), np.array([80, 60, 36.])
img = dark + (bright - dark) * np.clip(lum, 0, 1.4)[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
