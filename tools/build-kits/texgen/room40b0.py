"""room40b0.py LIBDIR : ROOM40B0's one-of-a-kind rug, rectified from the HD
art's cam 0. gh-rug-40b0 (1024 x 542, the 2348 x 1242 rug lying 10.3
degrees askew, corners on the floor (2605, 7064) (4900, 7544) (4630, 8756)
(2320, 8336)): worn rose-beige pile, a pale oval medallion in a darker
field and a broad mottled border; u runs along its long side (+x turned
toward +z), v along its short side, lifted to read under the room's light."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
art = Image.open(Path(__file__).resolve().parents[2] / "assets/hd-backgrounds/Stage4/RC40B0.webp").convert("RGB")


def rectify(W, H, quad):
    """the art's quad (picture TL TR BR BL, pixels) warped to W x H"""
    A, b = [], []
    for (x, y), (X, Y) in zip([(0, 0), (W, 0), (W, H), (0, H)], quad):
        A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
        b += [X, Y]
    coef = np.linalg.solve(np.array(A), np.array(b))
    return np.asarray(art.transform((W, H), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC), np.float32)


# The rug's corners projected into cam 0 (its south-west corner first).
r = rectify(1024, 542, [(731, 551), (794, 740), (1012, 730), (893, 545)])
img = Image.fromarray(np.clip(r * np.array([1.35, 1.2, 1.5]), 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2))
img.save(lib / "gh-rug-40b0.png")
print("gh-rug-40b0", np.asarray(img, np.float32).reshape(-1, 3).mean(0).round(0))
