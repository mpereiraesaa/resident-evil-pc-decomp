"""damp5070.py LAB_WALL OUT : lab-formwork-damp, ROOM5070's bunk room walls
(HD cams 0-3): lab-wall's warm concrete cast in narrow formwork panels
(one every ~1200, cam 1's north wall) with a horizontal seam ~3300 up, and
the green-black damp the art shows: drips hanging from the ceiling and,
heavier, a stained band below the seam with streaks running down from it.
One repeat is 2400 across (two panels) by the full 5000 height (tile =
[2400, 5000]); stored upside down like every wall texture, seamless across."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

src, out = sys.argv[1], sys.argv[2]
rng = np.random.default_rng(50700)
W, H, N = 2400, 5000, 4096
SEAM_Y = 3300                        # the horizontal seam's height above the floor
PANEL = 1200

wall = np.asarray(Image.open(src).convert("RGB"), np.float32) / 255
a = wall[:, : int(N * W / 3000)]
wall = np.concatenate([a, a[::-1]])[: int(N * H / 3000)]
wall = np.asarray(Image.fromarray((wall * 255).astype(np.uint8)).resize((W, H), Image.LANCZOS), np.float32) / 255
xx = np.arange(W)[None, :]
yy = np.arange(H)[:, None]                       # 0 = ceiling while drawing
seam_row = H - SEAM_Y


def wrap_noise(shape, sig):
    n = ndimage.gaussian_filter(rng.standard_normal(shape), sig, mode="wrap")
    return n / n.std()


img = wall * np.where(yy < seam_row, 1.03, 0.97)[..., None]
dv = ((xx + PANEL / 2) % PANEL) - PANEL / 2
dh = yy - seam_row
groove = np.clip(np.exp(-(dv / 8.0) ** 2) + np.exp(-(dh / 8.0) ** 2), 0, 1)
img *= (1 - 0.5 * groove[..., None])

# Damp: dark streaks hanging from the ceiling and (heavier) from the seam,
# thin and irregular, fading as they run down; a dark wet band under the seam.
damp = np.zeros((H, W), np.float32)
for top, count, length, strength in ((0, 70, 1300, 0.7), (seam_row, 110, 1700, 1.0)):
    for _ in range(count):
        x = rng.uniform(0, W)
        ln = min(rng.exponential(length * 0.5) + 150, length * 1.6)
        w = rng.uniform(5, 30)
        st = rng.uniform(0.4, 1.0) * strength
        ys = np.arange(int(top), int(min(top + ln, H)))
        t = (ys - top) / ln
        xs = x + np.cumsum(rng.normal(0, 0.4, len(ys)))
        for k, (yv, xv) in enumerate(zip(ys, xs)):
            wv = w * (1 - 0.6 * t[k])
            cols = np.arange(int(xv - 2 * wv), int(xv + 2 * wv) + 1)
            damp[yv, cols % W] = np.maximum(damp[yv, cols % W], st * (1 - t[k]) ** 0.7 * np.exp(-((cols - xv) / wv) ** 2))
band = np.exp(-np.clip(dh, 0, None) / 350) * (dh > 0) * np.clip(0.75 + 0.35 * wrap_noise((1, W), 60), 0.3, 1.1)
damp = ndimage.gaussian_filter(np.clip(damp + 0.8 * band, 0, 1.2), (4, 2), mode="wrap")
damp *= np.clip(1 + 0.25 * wrap_noise((H, W), 22), 0.5, 1.4)
dark = np.array([0.16, 0.18, 0.12], np.float32)              # green-black
a_ = np.clip(0.75 * damp, 0, 0.85)[..., None]
img = img * (1 - a_) + dark * a_
img = img[::-1]
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).resize((N, N), Image.LANCZOS).save(out)
print(out)
