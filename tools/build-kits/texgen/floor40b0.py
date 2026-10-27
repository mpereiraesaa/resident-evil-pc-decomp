"""floor40b0.py OUT : the layout ROOM40B0's floor is generated from (HD art
cams 0, 1; measured top-down from cam 0): worn tan linoleum with square
brown inlays 520 wide on an 800 grid, the pale bands between them 280,
both mottled and scuffed, the brown squares each a slightly different
shade. Used as the img2img start image for texgen (--wrapped-init). One
repeat 1600 x 1600 (two squares each way) at 1024 px, seamless."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
N = 1024
rng = np.random.default_rng(40110)
px = N / 1600


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


yy, xx = np.mgrid[0:N, 0:N]
# squares centred on each 800 cell: 140 of pale band on either side
cell_x, cell_y = (xx / px) % 800, (yy / px) % 800
inlay = (cell_x > 140) & (cell_x < 660) & (cell_y > 140) & (cell_y < 660)
k = (xx / px // 800).astype(int) % 2 + 2 * ((yy / px // 800).astype(int) % 2)
shade = rng.uniform(0.9, 1.08, 4)[k]
tan = np.array([0.66, 0.56, 0.38])
brown = np.array([0.50, 0.36, 0.22])
img = np.where(inlay[..., None], brown * shade[..., None], tan)
img = img * (1 + 0.05 * noise(1.0) + 0.07 * noise(14) + 0.05 * noise(60))[..., None]
edge = ndimage.binary_dilation(inlay, iterations=2) & ~ndimage.binary_erosion(inlay, iterations=2)
img[edge] *= 0.85
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
