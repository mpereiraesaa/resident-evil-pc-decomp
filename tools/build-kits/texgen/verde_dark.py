"""verde_dark.py SRC OUT : ROOM70C0's fireplace marble (cams 0-2): near-black
green stone with pale green veins, mapped from a library marble's luminance
(its veins become the light ones). Keeps the source's size and wrap."""
import sys
import numpy as np
from PIL import Image

src, out = sys.argv[1:3]
a = np.asarray(Image.open(src).convert("RGB"), np.float32)
lum = a @ np.array([0.3, 0.59, 0.11], np.float32)
z = (lum - lum.mean()) / lum.std()
v = 1 / (1 + np.exp(-(z - 1.0) * 2.2))          # only the brighter veins come through
body = np.array([18, 28, 24], np.float32) * (1 + 0.25 * np.clip(z, -2, 2)[..., None] / 2)
vein = np.array([118, 150, 128], np.float32)
img = body * (1 - v[..., None]) + vein * v[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
