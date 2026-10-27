"""room40d0.py LIBDIR : ROOM40D0's one-of-a-kind picture. gh-tankdoor
(1700 x 2048, the 2800 x 3400 pair of leaves): the pale green-grey metal
double doors at the south-east passage's west end, rectified from the HD
art's cam 7 (it looks straight down the passage at them): two flush leaves
with a dark meeting gap, the twin cam-lock handle across it, four louvre
slots low on each leaf, damp streaks."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
art = Image.open(Path(__file__).resolve().parents[2] / "assets/hd-backgrounds/Stage4/RC40D7.webp").convert("RGB")
W, H = 1700, 2048
quad = [(412, 66), (740, 60), (722, 370), (452, 381)]          # the leaves' corners in cam 7 (TL TR BR BL)
A, b = [], []
for (x, y), (X, Y) in zip([(0, 0), (W, 0), (W, H), (0, H)], quad):
    A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
    b += [X, Y]
coef = np.linalg.solve(np.array(A), np.array(b))
d = np.asarray(art.transform((W, H), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC), np.float32)
# The art's light falls off toward the top and the left: divide that out
# (a very broad blur of the luminance), then lift to the paint's pale green-grey.
lum = np.asarray(Image.fromarray(np.clip(d.mean(2), 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(260)), np.float32)
d = d / np.maximum(lum, 8)[..., None] * lum.mean() * 2.4
Image.fromarray(np.clip(d, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 60, 2)).save(lib / "gh-tankdoor.png")
print("gh-tankdoor", d.reshape(-1, 3).mean(0).round(0))

# gh-hazard (1024 x 1024, one 1600 repeat, seamless): the passage kerbs'
# black and white hazard stripes (cams 6, 7: white, not the original's
# yellow), 45 degrees, 200 wide each, the paint worn and dirty.
from scipy import ndimage
N = 1024
rng = np.random.default_rng(41302)
yy, xx = np.mgrid[0:N, 0:N]
stripe = ((xx + yy) % 256) < 128                                 # 4 pairs per repeat: seamless at 45 degrees
grime = ndimage.gaussian_filter(rng.standard_normal((N, N)), 30, mode="wrap")
fine = ndimage.gaussian_filter(rng.standard_normal((N, N)), 1.0, mode="wrap")
grime, fine = grime / grime.std(), fine / fine.std()
white, black = np.array([200, 196, 180], np.float32), np.array([26, 25, 23], np.float32)
img = np.where(stripe[..., None], black, white) * (1 + 0.08 * grime + 0.05 * fine)[..., None]
img = img * (1 - 0.25 * np.clip(grime - 0.8, 0, 1))[..., None]   # dirtier patches
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)).save(lib / "gh-hazard.png")
print("gh-hazard")
