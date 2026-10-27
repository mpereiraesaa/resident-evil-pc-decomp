"""room40f0.py LIBDIR : ROOM40F0's one-of-a-kind pictures, rectified from the
HD art. gh-door-40f0 (1024 x 2048, z 11600-12900 to -3550 on the west
wall: the leaf's edges read off cam 0 and cast onto the wall): the pale
grey-green panel door with a black lock plate. gh-crate-40f0 (1024 x 850,
its north face, x 8964-10170 to -1000, cam 2): the open cardboard box with
a white label. gh-rack-40f0 (1024 x 400, x 5560-6850, -4450..-3950 on the
north wall, cam 0): the dark slatted rack with gear hanging from it."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
hd = Path(__file__).resolve().parents[2] / "assets/hd-backgrounds/Stage4"


def rectify(cam, quad, W, H, level):
    art = Image.open(hd / f"RC40F{cam}.webp").convert("RGB")
    A, b = [], []
    for (x, y), (X, Y) in zip([(0, 0), (W, 0), (W, H), (0, H)], quad):
        A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
        b += [X, Y]
    coef = np.linalg.solve(np.array(A), np.array(b))
    d = np.asarray(art.transform((W, H), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC), np.float32)
    lum = np.asarray(Image.fromarray(np.clip(d.mean(2), 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(W / 4)), np.float32)
    d = d / np.maximum(lum, 8)[..., None] * level                 # the art's light fall-off divided out
    return Image.fromarray(np.clip(d, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2))


# West wall seen from inside (cam 0 looks north-west): left is south.
rectify(0, [(297, 277), (377, 265), (390, 552), (320, 575)], 1024, 2048, 150).save(lib / "gh-door-40f0.png")
# The crate's north face seen from the north (cam 2 looks south): left is east.
rectify(2, [(238, 696), (394, 685), (401, 795), (249, 809)], 1024, 850, 48).save(lib / "gh-crate-40f0.png")
# The north wall's rack from the south (cam 0): left is west.
rectify(0, [(711, 180), (833, 178), (830, 222), (711, 222)], 1024, 400, 90).save(lib / "gh-rack-40f0.png")
print("gh-door-40f0 gh-crate-40f0 gh-rack-40f0")
