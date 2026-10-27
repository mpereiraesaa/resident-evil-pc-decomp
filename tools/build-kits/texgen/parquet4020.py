"""parquet4020.py OUT : the layout ROOM4020's bathroom floor is generated from
(HD art cams 0, 1): a lattice parquet: dark square tiles 290 across set in a grid
of lighter strips 110 wide, every tile and strip its own tone, darker in
the joints. Used as the img2img
start image for texgen (--wrapped-init). One repeat 2000 x 2000 at 1024 px
(five tiles each way, so it wraps), lit from the top left."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
N, UNITS = 1024, 2000.0
rng = np.random.default_rng(40200)
px = N / UNITS
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / px
PITCH, BAND = 400.0, 110.0                                  # five tiles each way: wraps
fx, fy = xx % PITCH, yy % PITCH
in_x, in_y = fx < BAND, fy < BAND                           # the light strips of the lattice
tile = (xx // PITCH).astype(int) * 5 + (yy // PITCH).astype(int)


def noise(sig, stretch=(1, 1)):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), (sig * stretch[0], sig * stretch[1]), mode="wrap")
    return n / n.std()


grain_x, grain_y = noise(1.2, (1, 25)), noise(1.2, (25, 1))
# Strips along y where they cross x-bands, along x elsewhere; tiles dark.
grain = np.where(in_x & ~in_y, grain_y, grain_x)
dark = rng.uniform(0.42, 0.55, 25)[tile]
light = rng.uniform(0.80, 0.95, 25)[tile]
base = np.where(in_x | in_y, light, dark)
def edge_dist(f):
    return np.minimum(np.abs(f - BAND), np.minimum(f, PITCH - f))
seam = np.minimum(edge_dist(fx), edge_dist(fy))
img = base * (0.86 + 0.08 * grain + 0.06 * noise(20)) * (0.35 + 0.65 * np.clip(seam / 5, 0, 1))
rgb = img[..., None] * np.array([0.46, 0.32, 0.18]) / 0.46
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out)
print(out, 25, "tiles")
