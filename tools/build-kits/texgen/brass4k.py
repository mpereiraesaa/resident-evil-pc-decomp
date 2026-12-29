"""brass4k.py SRC OUT : a 4096 px warm brass (fittings, lamp brackets, knobs)
in SRC's mean colour (brass-plain-warm, 1024 px): fine brushed streaks, soft
tarnish clouds and a little speckle, at full 4K material density. Wraps."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

src, out = sys.argv[1:3]
rng = np.random.default_rng(4096)
N = 4096
base = np.asarray(Image.open(src).convert("RGB"), np.float32).reshape(-1, 3).mean(0)


def noise(sy, sx):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), (sy, sx), mode="wrap")
    return n / n.std()


brushed = noise(0.8, 40)                         # fine streaks along the grain
tarnish = noise(180, 180)
speck = noise(1.0, 1.0)
img = base * (1 + 0.06 * brushed[..., None] + 0.03 * speck[..., None])
dark = np.clip(tarnish - 0.8, 0, 2)[..., None] * 0.18
img = img * (1 - dark) + np.array([70, 52, 24], np.float32) * dark
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out, base.round())
