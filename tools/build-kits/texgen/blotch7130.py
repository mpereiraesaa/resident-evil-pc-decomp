"""blotch7130.py OUT : the 2F lantern passages' plaster (ROOM7130 cams 0-6,
and its twins): a pale grey-white ground, soft cloudy greying, ragged dark
grey flecks and smudges in loose clusters, and ochre water stains bleeding
in patches. For tile 3000: 4096 px, wraps both ways."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(7130)
N = 4096


def noise(sigma):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sigma, mode="wrap")
    return n / n.std()


ground = np.array([196, 196, 190], np.float32)
img = ground * (1 + 0.05 * noise(260)[..., None] + 0.02 * noise(60)[..., None] + 0.01 * noise(2)[..., None])
# ochre water stains: large soft patches
w = noise(160) + 0.4 * noise(50)
stain = np.clip((w - 0.9) * 0.6, 0, 1)
rim = np.zeros_like(w)
ochre = np.array([168, 136, 84], np.float32)
img = img * (1 - 0.3 * stain[..., None]) + ochre * 0.3 * stain[..., None]
img *= (1 - 0.18 * rim)[..., None]
# dark grey flecks: clustered where a mid-scale field is high, ragged edges
cluster = np.clip(noise(90) * 0.8 + 0.2, 0, 1.5)
fleck = ndimage.gaussian_filter(noise(6) + 0.8 * noise(16), 3, mode="wrap")
fleck /= fleck.std()
m = np.clip((fleck - 2.9 + 0.7 * cluster) * 0.9, 0, 0.8)
smudge = np.clip((noise(40) - 1.9 + 0.6 * cluster) * 0.5, 0, 0.35)
dark = np.array([70, 72, 74], np.float32)
a = np.clip(m + smudge, 0, 1)[..., None]
img = img * (1 - 0.85 * a) + dark * 0.85 * a
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
