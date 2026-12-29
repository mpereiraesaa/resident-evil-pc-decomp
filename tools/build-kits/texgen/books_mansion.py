"""books_mansion.py OUT [SEED] : one shelf of the mansion's libraries
(ROOM6190, 7160, 7170 originals: dense rows of leather spines, deep red,
navy, green, brown, tan and ochre, gilt bands near head and foot), for tile
[1600, 400]: 4096 x 1024 px, the shelf board's front edge along the bottom,
the shadow under the shelf above along the top. Wraps both ways."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(int(sys.argv[2]) if len(sys.argv) > 2 else 7160)
W, H = 4096, 1024
PX = W / 1600                                  # pixels per room unit
img = np.zeros((H, W, 3), np.float32)
img[:] = (14, 10, 8)                           # the case's dark back
board = int(34 * PX)                           # the shelf's front edge, 34 units
palette = np.array([[110, 22, 18], [78, 16, 14], [28, 34, 70], [22, 46, 30], [72, 44, 24],
                    [120, 84, 48], [150, 110, 52], [36, 26, 20], [96, 60, 30], [60, 18, 30]], np.float32)

x = 0
while x < W:
    w = int(rng.uniform(22, 62) * PX)
    w = min(w, W - x) if W - x - w < 18 * PX else w
    if rng.random() < 0.04:                    # an occasional gap
        x += int(rng.uniform(10, 40) * PX)
        continue
    h = int(rng.uniform(0.66, 0.9) * (H - board))
    top = H - board - h
    c = palette[rng.integers(len(palette))] * rng.uniform(0.8, 1.15)
    xs = np.arange(w)
    shade = 0.55 + 0.45 * np.sin(np.pi * (xs + 0.5) / w) ** 0.6           # a rounded spine
    col = c[None, :] * shade[:, None]
    seg = np.repeat(col[None, :, :], h, axis=0)
    gilt = np.array([170, 130, 60], np.float32)
    for frac in (0.08, 0.13, 0.86, 0.91):                                  # gilt bands
        y0 = int(frac * h)
        seg[y0:y0 + max(2, int(5 * PX)), :] = gilt * shade[:, None]
    if rng.random() < 0.5:                                                 # a title label
        y0 = int(0.25 * h)
        seg[y0:y0 + int(0.12 * h), int(0.2 * w):int(0.8 * w)] *= 0.55
    seg[:, :2] *= 0.4                                                      # dark joints
    seg[:, -2:] *= 0.4
    end = min(W, x + w)
    img[top:H - board, x:end] = seg[:, :end - x]
    x += w
img[:int(26 * PX)] *= np.linspace(0.15, 1, int(26 * PX))[:, None, None]     # shadow under the shelf above
img[H - board:] = (58, 34, 20)                                              # the shelf's edge
img[H - board:H - board + 3] = (90, 60, 36)
grain = ndimage.gaussian_filter(rng.standard_normal((H, W)), 1.0, mode="wrap")
img *= (1 + 0.06 * grain)[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
