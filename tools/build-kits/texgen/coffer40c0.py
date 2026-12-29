"""coffer40c0.py OUT : the layout ROOM40C0's coffered walls are generated from
(HD art cams 0-6, rectified frontally from cam 0's north wall): a grid of
square raised-and-fielded panels on a 975 pitch, each a flat field inside a
broad bevel (lit on its top and left faces, shaded on its bottom and right),
set in flat stiles 110 wide with a dark joint where stile meets bevel; a
pale grey-beige painted finish, a little worn. Used as the img2img start
image for texgen (--wrapped-init). One repeat 1950 x 1950 (two panels each
way) at 1024 px, seamless."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
N = 1024
rng = np.random.default_rng(40120)
px = N / 1950
P = 975 * px
yy, xx = np.mgrid[0:N, 0:N].astype(float)
cu, cv = xx % P, yy % P
stile, bevel = 50 * px, 125 * px
# distance into the panel from its stile, per side
left, right, top, bottom = cu - stile, P - stile - cu, cv - stile, P - stile - cv
inside = np.minimum.reduce([left, right, top, bottom])
shade = np.ones((N, N))
on_bevel = (inside >= 0) & (inside < bevel)
side = np.argmin(np.stack([left, right, top, bottom]), 0)
light = np.array([1.12, 0.80, 1.18, 0.70])        # left, right, top, bottom faces
shade[on_bevel] = light[side[on_bevel]]
joint = (inside >= -4 * px) & (inside < 0)
shade[joint] = 0.55
n = ndimage.gaussian_filter(rng.standard_normal((N, N)), 1.2, mode="wrap")
m = ndimage.gaussian_filter(rng.standard_normal((N, N)), 40, mode="wrap")
base = np.array([0.62, 0.58, 0.50])
img = base * (shade * (1 + 0.04 * n / n.std() + 0.05 * m / m.std()))[..., None]
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
# Finishing (2026-10-23, after texgen generate seed 41211 without --ref, the
# HD crop's warm light had pulled it brown, and upscale to 4096): the library
# map is tinted x [1.0, 0.91, 0.74] to the art's warm beige paint.
