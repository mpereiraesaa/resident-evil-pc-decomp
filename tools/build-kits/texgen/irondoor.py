"""irondoor.py OUT : a flat iron door of the caves (ROOM3070's, cams 0, 4,
5, 6): one plain plate of dull red paint, worn through to rust in patches,
a raised border strip round the edge. The picture (1024 x 2048) is the
library's rusted-iron grain under a red paint layer."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
W, H = 1024, 2048
rust = np.asarray(Image.open(LIB / "rusted-iron.png").convert("RGB").resize((W, H)), np.float32) / 255
rng = np.random.default_rng(3072)
n = ndimage.gaussian_filter(rng.standard_normal((H, W)), 40, mode="wrap")
n = n / n.std() + 0.4 * ndimage.gaussian_filter(rng.standard_normal((H, W)), 6, mode="wrap") / 0.05
worn = np.clip((n - 1.3) * 2, 0, 1)[..., None]
paint = np.array([0.42, 0.13, 0.11], np.float32) * (0.85 + 0.3 * rust.mean(axis=2, keepdims=True))
img = paint * (1 - worn) + rust * 0.8 * worn
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
B = 60
d.rectangle((0, 0, W, B), fill=165); d.rectangle((0, 0, B, H), fill=155)
d.rectangle((0, H - B, W, H), fill=90); d.rectangle((W - B, 0, W, H), fill=95)
s = np.asarray(shade.filter(ImageFilter.GaussianBlur(3)), np.float32)[..., None] / 128
Image.fromarray(np.clip(img * s * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
