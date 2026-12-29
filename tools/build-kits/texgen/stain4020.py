"""stain4020.py OUT : the layout ROOM4020's dado is generated from (HD art cam
1): ochre-green plaster, grainy, with darker damp tide-marks rising from the
skirting and vertical drip streaks from the rail above. Used as the img2img
start image for texgen (--wrapped-init). One repeat 2000 x 2000 at 1024 px,
seamless (wrapped noise); the picture's bottom is the floor end."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
N = 1024
rng = np.random.default_rng(40210)


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


yy = np.mgrid[0:N, 0:N][0] / N
damp = np.clip(noise(40) * 0.5 + 0.6 * np.sin(np.pi * yy) - 0.2, 0, 1)    # blotchy tide-marks
drips = np.clip(ndimage.gaussian_filter(rng.standard_normal((N, N)), (60, 2), mode="wrap") * 6, 0, 1)
img = 0.62 * (1 + 0.06 * noise(2) + 0.08 * noise(10)) * (1 - 0.35 * damp) * (1 - 0.25 * drips)
rgb = img[..., None] * np.array([0.62, 0.58, 0.34]) / 0.62
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
