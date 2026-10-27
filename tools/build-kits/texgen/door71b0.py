"""door71b0.py OUT : ROOM71B0's locked metal door (RC21B4): one continuous
dark rust-brown sheet with soft darker mottling and a slightly raised edge
band, no sharp pits (codex: the toned cave door read orange with black
blotches). 2048 x 4096 px, a whole leaf picture."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(7111)
W, H = 2048, 4096


def noise(s):
    n = ndimage.gaussian_filter(rng.standard_normal((H, W)), s)
    return n / n.std()


base = np.array([64, 38, 24], np.float32)
img = base * (1 + 0.14 * noise(120)[..., None] + 0.08 * noise(30)[..., None] + 0.03 * noise(2)[..., None])
dark = np.clip((noise(80) - 1.0) * 0.3, 0, 0.35)
img *= (1 - dark)[..., None]
yy, xx = np.mgrid[0:H, 0:W]
b = 110                                                     # the raised edge band
edge = (xx < b) | (xx > W - b) | (yy < b) | (yy > H - b)
img[edge] *= 1.12
inner = ((np.abs(xx - b) < 10) | (np.abs(xx - (W - b)) < 10) | (np.abs(yy - b) < 10) | (np.abs(yy - (H - b)) < 10))
img[inner] *= 0.6
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out, img.reshape(-1, 3).mean(0).round())
