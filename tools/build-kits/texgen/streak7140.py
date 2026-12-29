"""streak7140.py WALL CARPET (library: plaster-streaked-7140, carpet-bluegrey-7140) : ROOM7140's pier corridor (cams 0-4).
WALL: blue-grey plaster dragged with broad dark grey-green streaks running
down the wall, soft and uneven, lighter where the plaster shows through
(tile 3000, upright). CARPET: a plain blue-grey pile with a faint fibre
speckle and soft wear (tile 1500). Both 4096 px, wrapping both ways."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

wall_out, carpet_out = sys.argv[1:3]
rng = np.random.default_rng(7140)
N = 4096


def noise(sy, sx):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), (sy, sx), mode="wrap")
    return n / n.std()


light = np.array([170, 186, 188], np.float32)
dark = np.array([58, 70, 64], np.float32)
# wisps: thin dark drags running down the wall, wavering and leaning (ridged
# streak noise sampled through a slow warp), over a soft cloudy greying
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
warp = 70 * noise(500, 500)                       # a gentle sideways waver
src = noise(260, 14)
ridge = 1 - np.abs(src)
xs = np.mod(xx + warp, N)
ridge = ndimage.map_coordinates(ridge, [yy, xs], order=1, mode="grid-wrap")
wisp = np.clip((ridge - 0.6) * 2.2, 0, 1) * np.clip(0.55 + 0.6 * noise(260, 120), 0, 1)
wisp = ndimage.gaussian_filter(wisp, (14, 9), mode="wrap") * 1.6   # soft drags, not hairlines
cloud = np.clip(0.26 + 0.2 * noise(300, 90) + 0.08 * noise(80, 20), 0, 1)
d = np.clip(cloud + 0.55 * wisp, 0, 1)
img = light * (1 - d[..., None]) + dark * d[..., None]
img *= (1 + 0.02 * noise(1.5, 1.5))[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(wall_out)

base = np.array([92, 96, 116], np.float32)
c = base * (1 + 0.06 * noise(1.2, 1.2)[..., None] + 0.04 * noise(6, 6)[..., None]
            + 0.05 * noise(200, 200)[..., None])
Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)).save(carpet_out)
print(wall_out, carpet_out)
