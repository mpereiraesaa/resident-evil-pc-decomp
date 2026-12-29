"""checker70c0.py OUT : ROOM70C0's piano-room floor (cams 0-3): a checker of
speckled stone squares, pale grey-white and slate green-grey (the originals
show a fine granite-like speckle, no veins), with thin dark joints. 4 x 4
squares in one 4096 px repeat (tile = 4 squares); every square gets its own
speckle and a slight tone shift. Seamless (the joints wrap)."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(7012)
N, K = 4096, 4
Q = N // K


def speckle(base, spots, size):
    n1 = ndimage.gaussian_filter(rng.standard_normal((size, size)), 0.8)
    n2 = ndimage.gaussian_filter(rng.standard_normal((size, size)), 2.5)
    cloud = ndimage.gaussian_filter(rng.standard_normal((size, size)), 60)
    t = np.clip(n1 / n1.std() * 0.6 + n2 / n2.std() * 0.4, -3, 3)
    dots = (t > 1.5).astype(np.float32)
    img = base[None, None, :] * (1 + 0.06 * t[..., None] + 0.6 * cloud[..., None] / max(cloud.std(), 1e-6) * 0.05)
    return img * (1 - dots[..., None]) + spots[None, None, :] * dots[..., None]


img = np.zeros((N, N, 3), np.float32)
pale, pale_dot = np.array([188, 190, 184], np.float32), np.array([120, 124, 120], np.float32)
dark, dark_dot = np.array([62, 76, 76], np.float32), np.array([120, 132, 128], np.float32)
for i in range(K):
    for j in range(K):
        if (i + j) % 2 == 0:
            sq = speckle(pale * rng.uniform(0.95, 1.04), pale_dot, Q)
        else:
            sq = speckle(dark * rng.uniform(0.92, 1.06), dark_dot, Q)
        img[i * Q:(i + 1) * Q, j * Q:(j + 1) * Q] = sq
joint = np.zeros((N, N), np.float32)
for k in range(K):
    joint[k * Q:k * Q + 6, :] = 1
    joint[:, k * Q:k * Q + 6] = 1
joint = np.roll(ndimage.gaussian_filter(joint, 1.2, mode="wrap"), -3, axis=(0, 1))
img = img * (1 - 0.7 * joint[..., None]) + np.array([34, 36, 34]) * 0.7 * joint[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
