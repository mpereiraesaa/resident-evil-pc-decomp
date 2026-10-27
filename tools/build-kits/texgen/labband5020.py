"""labband5020.py LAB_WALL OUT : lab-wall-band, ROOM5020's concrete walls
(HD art RC5020-5023): the lab-wall concrete with the room's dark tide line
around 3600 up and the grey drips running down from it (longest ~1000).
One repeat is 3000 across by the full 5600 wall height, floor to ceiling,
so the line sits at its height on every wall (tile = [3000, 5600]); stored
upside down like every wall texture (OBJ v = 0 at the image's bottom: the
ceiling), seamless across. Measured: cam 1's south wall line at art rows
465-490 (-3400..-3700), cam 0's north and west walls -3600..-3900."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

src, out = sys.argv[1], sys.argv[2]
rng = np.random.default_rng(50200)
W, H = 3000, 5600                      # one repeat in room units, 1 px per unit while drawing
N = 4096

wall = np.asarray(Image.open(src).convert("RGB"), np.float32) / 255
wall = np.concatenate([wall, wall])     # 6000 up; keep 5600 of it
wall = wall[: int(N * 2 * H / 6000)]
wall = np.asarray(Image.fromarray((wall * 255).astype(np.uint8)).resize((N, N), Image.LANCZOS), np.float32) / 255
wall = wall[::-1]                       # world orientation while drawing: row 0 = ceiling


def wrap_noise(shape, sig):
    n = ndimage.gaussian_filter(rng.standard_normal(shape), sig, mode="wrap")
    return n / n.std()


yy = np.arange(H)[:, None]              # 0 = ceiling (-5600), H = floor
xx = np.arange(W)[None, :]
line_y = (H - 3600) + 45 * wrap_noise((1, W), 220)[0] + 14 * wrap_noise((1, W), 20)[0]
thick = 45 + 25 * np.clip(wrap_noise((1, W), 60)[0], -1.5, 1.5)
d = yy - line_y[None, :]
mask = np.exp(-(d / thick[None, :]) ** 2)                       # the line itself
mask += 0.35 * np.exp(-np.clip(-d, 0, None) / 160) * (d < 0)    # a faint damp halo above it
mask += 0.30 * np.exp(-np.clip(d, 0, None) / 220) * (d > 0)     # and a broader wet zone under it

drips = np.zeros((H, W), np.float32)
for _ in range(140):
    x = rng.uniform(0, W)
    length = min(rng.exponential(320) + 60, 1100)
    width = rng.uniform(6, 26)
    strength = rng.uniform(0.35, 1.0)
    y0 = line_y[int(x) % W]
    ys = np.arange(int(y0), int(min(y0 + length, H - 1)))
    if not len(ys):
        continue
    t = (ys - y0) / length
    xs = x + np.cumsum(rng.normal(0, 0.35, len(ys)))            # a slight wander
    w = width * (1 - 0.7 * t)                                    # narrowing as it runs down
    for k, (yv, xv, wv) in enumerate(zip(ys, xs, w)):
        x0, x1 = int(xv - 2 * wv), int(xv + 2 * wv) + 1
        cols = np.arange(x0, x1)
        drips[yv, cols % W] = np.maximum(drips[yv, cols % W],
                                         strength * (1 - t[k]) ** 0.8 * np.exp(-((cols - xv) / wv) ** 2))
drips = ndimage.gaussian_filter(drips, (3, 1.5), mode="wrap")
mask = np.clip(mask + drips, 0, 1.3)
mask *= np.clip(1 + 0.35 * wrap_noise((H, W), 6) + 0.25 * wrap_noise((H, W), 40), 0.2, 1.8)   # break it up
mask = np.clip(mask, 0, 1.2)

m = np.asarray(Image.fromarray((mask / 1.2 * 65535).astype(np.uint16)).resize((N, N), Image.LANCZOS), np.float32) / 65535 * 1.2
stain = np.array([0.30, 0.29, 0.26], np.float32)
a = np.clip(0.62 * m, 0, 0.8)[..., None]
img = wall * (1 - a) + stain * wall.mean(axis=2, keepdims=True) / 0.66 * a
img = img[::-1]                          # stored upside down: floor at the top row
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
