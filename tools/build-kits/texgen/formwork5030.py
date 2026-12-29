"""formwork5030.py LAB_WALL OUT : lab-formwork, ROOM5030's concrete walls (HD
art RC5030-5035): lab-wall's poured concrete cast in big formwork panels,
each panel a shade apart, the seams thin dark lines, darker damp streaks
running down from the seams and a few long dark cracks. One repeat is one
panel across by the full 6000 wall height (tile = [2660, 6000]); measured
on the corridor's north wall (z 18400) from cam 2 (onz.py): vertical seams
at x 12950, 15520, 18190, 20850 (one every ~2660, one at x = 18198, the
stair shaft's edge, so the seam sits 0.841 into the repeat: u = x / tile)
and one horizontal seam at -2850. Stored upside down like every wall
texture (row 0 = the floor), seamless across."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

src, out = sys.argv[1], sys.argv[2]
rng = np.random.default_rng(50300)
W, H = 2660, 6000                       # one repeat in room units, 1 px per unit while drawing
N = 4096
SEAM_U = 0.841                          # the vertical seam's place in the repeat
SEAM_Y = 2850                           # the horizontal seam's height above the floor

wall = np.asarray(Image.open(src).convert("RGB"), np.float32) / 255
# lab-wall is 3000 square: the panel rows above and below the seam take it
# plain and mirrored, so they differ, joined exactly on the seam (row 0 =
# the ceiling, -6000, while drawing).
a = wall[:, : int(N * W / 3000)]
b = a[:, ::-1]
stack = np.concatenate([b, a, b])        # 9000 units; cropped from 2850 its a|b join at 6000 lands 3150 down: the seam
c = int(round(N * 2850 / 3000))
wall = stack[c: c + 2 * N]
wall = np.asarray(Image.fromarray((wall * 255).astype(np.uint8)).resize((W, H), Image.LANCZOS), np.float32) / 255


def wrap_noise(shape, sig):
    n = ndimage.gaussian_filter(rng.standard_normal(shape), sig, mode="wrap")
    return n / n.std()


xx = np.arange(W)[None, :]
yy = np.arange(H)[:, None]
sx = SEAM_U * W
seam_row = H - SEAM_Y
upper = yy < seam_row
wall = np.roll(wall, int(round(sx)), axis=1)   # the crop's break (it cut lab-wall's 3000 repeat) under the seam

# The panels above and below the horizontal seam a shade apart.
tone = np.where(upper, 1.035, 0.97)
img = wall * tone[..., None]

# The seams: thin dark grooves with a pale lip on their lit (upper/left) edge.
dv = ((xx - sx + W / 2) % W) - W / 2     # signed distance to the vertical seam
dh = yy - seam_row
groove = np.exp(-(dv / 7.0) ** 2) + np.exp(-(dh / 7.0) ** 2)
lip = 0.35 * np.exp(-((dv + 14) / 6.0) ** 2) + 0.35 * np.exp(-((dh + 14) / 6.0) ** 2)
groove = np.clip(groove, 0, 1) * np.clip(1 + 0.3 * wrap_noise((H, W), 4), 0.5, 1.4)
img *= (1 - 0.55 * groove[..., None])
img *= (1 + 0.08 * lip[..., None])

# Damp streaks running down from the horizontal seam and the ceiling, darker
# near their source.
streak = ndimage.gaussian_filter(rng.standard_normal((H, W)), (500, 70), mode="wrap")
streak = np.clip(streak / streak.std() - 0.6, 0, None)
fall = np.where(dh > 0, np.exp(-np.clip(dh, 0, None) / 1400), 0) + np.exp(-yy / 900)
img *= (1 - 0.16 * np.clip(streak * fall, 0, 1.2)[..., None])

# A few long dark hairline cracks.
cr = np.zeros((H, W), np.float32)
for _ in range(9):
    x, y, a = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(np.pi * 0.3, np.pi * 0.7)
    for _ in range(int(rng.uniform(60, 180))):
        a += rng.normal(0, 0.25)
        x, y = x + 8 * np.cos(a), y + 8 * np.sin(a)
        if not 0 <= y < H:
            break
        cr[int(y), int(x) % W] = rng.uniform(0.5, 1.0)
cr = ndimage.gaussian_filter(ndimage.maximum_filter(cr, 3), 1.0, mode="wrap")
img *= (1 - 0.5 * np.clip(cr / max(cr.max(), 1e-6), 0, 1)[..., None])

img = img[::-1]                          # stored upside down: floor at the top row
img = Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).resize((N, N), Image.LANCZOS)
img.save(out)
print(out)
