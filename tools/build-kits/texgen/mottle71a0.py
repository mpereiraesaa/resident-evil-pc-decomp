"""mottle71a0.py OUT [--no-drips] : the B1 passages' plaster (ROOM71A0/71B0 cams 0-5): dark
slate-teal paint, softly clouded, with rusty-brown damp blotches and a few
faint drips running down from them (codex 12:51Z: the streaked plaster read
as long blue streaks; the source is mottled). For tile 3000: 4096 px, wraps
both ways."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
no_drips = "--no-drips" in sys.argv[2:]   # ROOM71B0: its drips read as long dark streaks (codex)
rng = np.random.default_rng(7110)
N = 4096


def noise(sy, sx):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), (sy, sx), mode="wrap")
    return n / n.std()


slate = np.array([96, 120, 124], np.float32)
img = slate * (1 + 0.07 * noise(300, 300)[..., None] + 0.05 * noise(70, 70)[..., None] + 0.02 * noise(2, 2)[..., None])
rust = np.array([100, 86, 78], np.float32)
blot = np.clip((noise(140, 140) + 0.3 * noise(50, 50) - 0.9) * 0.45, 0, 0.55)
blot = ndimage.gaussian_filter(blot, 18, mode="wrap")
img = img * (1 - blot[..., None]) + rust * blot[..., None]
drip = np.clip((noise(260, 22) - 1.4) * 0.35, 0, 0.25) * np.clip(noise(400, 400) + 0.4, 0, 1)
if not no_drips:
    img *= (1 - drip)[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
