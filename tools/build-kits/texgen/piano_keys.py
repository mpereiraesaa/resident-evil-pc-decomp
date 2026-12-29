"""piano_keys.py OUT : an upright piano's keyboard seen from above (ROOM70C0
cams 2, 3): 52 ivory white keys with their gaps and the 36 black keys in
twos and threes, the felt strip behind. 4096 x 512 px for a 1450 x 180 bed
(width along the keyboard, height from the front edge back)."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
W, H = 4096, 512
img = Image.new("RGB", (W, H), (226, 218, 196))
d = ImageDraw.Draw(img)
felt = int(H * 0.12)
d.rectangle([0, 0, W, felt], fill=(96, 20, 22))                 # the red felt strip at the back
n = 52
kw = W / n
for k in range(n + 1):                                         # gaps between the white keys
    x = round(k * kw)
    d.line([(x, felt), (x, H)], fill=(120, 112, 98), width=3)
d.rectangle([0, H - 10, W, H], fill=(180, 170, 150))           # the keys' front lip
# black keys: A0 has one (between A and B), then C D E F G A B per octave
whites = ["A", "B"] + ["C", "D", "E", "F", "G", "A", "B"] * 7 + ["C"]
for k in range(n - 1):
    if whites[k] in ("C", "D", "F", "G", "A"):
        x = (k + 1) * kw
        d.rectangle([x - kw * 0.29, felt, x + kw * 0.29, felt + (H - felt) * 0.62], fill=(16, 14, 14))
        d.rectangle([x - kw * 0.22, felt, x + kw * 0.22, felt + (H - felt) * 0.56], fill=(34, 32, 32))
img = img.filter(ImageFilter.GaussianBlur(0.8))
a = np.asarray(img, np.float32)
a *= (1 + 0.03 * np.random.default_rng(3).standard_normal((H, W)))[..., None]
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(out)
print(out)
