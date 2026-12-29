"""tiles71c0.py OUT : ROOM71C0's kitchen walls (cams 0-4): small square white
glazed tiles, each a slightly different off-white, in dark grey grout, grimed
with dark streaks running down from the top and blotches gathering low. For
tile 2400 (8 x 8 tiles of 300): 4096 px, wraps both ways."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(7112)
N, K = 4096, 8
Q = N // K


def noise(sy, sx):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), (sy, sx), mode="wrap")
    return n / n.std()


img = np.zeros((N, N, 3), np.float32)
for i in range(K):
    for j in range(K):
        tone = rng.uniform(0.86, 1.0)
        img[i * Q:(i + 1) * Q, j * Q:(j + 1) * Q] = np.array([214, 214, 204], np.float32) * tone
# a faint glaze sheen across each tile
yy, xx = np.mgrid[0:N, 0:N]
u, v = (xx % Q) / Q, (yy % Q) / Q
img *= (1 + 0.05 * np.exp(-((u - 0.35) ** 2 + (v - 0.3) ** 2) / 0.05))[..., None]
# grout
g = np.zeros((N, N), np.float32)
w = 14
for k in range(K):
    g[k * Q:k * Q + w, :] = 1
    g[:, k * Q:k * Q + w] = 1
g = np.roll(ndimage.gaussian_filter(g, 1.5, mode="wrap"), -w // 2, axis=(0, 1))
img = img * (1 - g[..., None]) + np.array([52, 52, 48], np.float32) * g[..., None]
# grime: streaks running down (tall, thin), blotches, a broad cloud
streak = np.clip(noise(300, 30) * 0.8 + noise(120, 14) * 0.3 - 0.4, 0, 2) * 0.22
blotch = np.clip(noise(60, 60) - 1.4, 0, 2) * 0.12
cloud = np.clip(noise(300, 300) * 0.5, -0.5, 1) * 0.12
dirt = np.clip(streak + blotch + cloud, 0, 0.8)
img = img * (1 - dirt[..., None]) + np.array([60, 58, 50], np.float32) * dirt[..., None]
img *= (1 + 0.02 * noise(1.5, 1.5))[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
