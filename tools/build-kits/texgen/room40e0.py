"""room40e0.py LIBDIR : ROOM40E0's door leaves, rectified from the HD art (the
doors' world corners projected into each camera land on the art's leaves).
gh-xdoor-40e0 (1024 x 2048): the west wall's two red-brown plank doors with
a Z of cross braces (cam 2, the nearer north one, 25800-27770 to -3870).
gh-metaldoor-40e0 (1024 x 2048): the east wall's pale grey metal door with
a lever (cam 0, its south door 16050-19250 to -3880; the north one in cam 3
is the same). Each is lit evenly: the art's fall-off is divided out."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
hd = Path(__file__).resolve().parents[2] / "assets/hd-backgrounds/Stage4"


def rectify(cam, quad, W=1024, H=2048):
    art = Image.open(hd / f"RC40E{cam}.webp").convert("RGB")
    A, b = [], []
    for (x, y), (X, Y) in zip([(0, 0), (W, 0), (W, H), (0, H)], quad):
        A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
        b += [X, Y]
    coef = np.linalg.solve(np.array(A), np.array(b))
    return np.asarray(art.transform((W, H), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC), np.float32)


def even(d, level):
    lum = np.asarray(Image.fromarray(np.clip(d.mean(2), 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(300)), np.float32)
    return d / np.maximum(lum, 8)[..., None] * level


# West wall, seen from inside (cam 2 looks west): left is south.
x = rectify(2, [(656, 158), (775, 162), (761, 392), (655, 381)])
Image.fromarray(np.clip(even(x, 120), 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2)).save(lib / "gh-xdoor-40e0.png")
# East wall from inside (cam 0 looks south-west): left is north.
m = rectify(0, [(211, 422), (266, 394), (283, 616), (237, 706)])   # its foot 86% down: the floor sill below
Image.fromarray(np.clip(even(m, 150), 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2)).save(lib / "gh-metaldoor-40e0.png")
print("gh-xdoor-40e0 gh-metaldoor-40e0")
