"""stencil5010.py LIBDIR : gh-stencil-5010, the worn white "XD-R / B.1"
stencil on the landing's south wall of ROOM5010 (z 25848, x 4900-3100,
-3350..-1500; cams 4, 5, 6 show it cut off, 5030's cam 2 shows its twin
"XD / B.2" whole): condensed bold capitals ~520 tall, the second line set
under the D, "-R" worn faint. Measured on the wall from cam 5 (onz.py):
"XD" from x ~4750 at -3180..-2650, "B." from ~4330 at -2200..-1640.

There are no decals, so the picture carries its own wall: the lab-wall
texture exactly as the exemplar makes it (tile 2600, gain 0.62, contrast
1.4) and sampled at the same world UVs, so it continues the wall round it.
Viewer orientation (left = east, larger x): the band sets picture_mirror."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

lib = Path(sys.argv[1])
TILE, GAIN, CONTRAST = 2600, 0.62, 1.4
X0, X1, Y0, Y1 = 4900, 3100, -3350, -1500        # left (east) .. right, top .. bottom
PX = 1.6                                            # px per room unit (the wall texture's 4096 / 2600)
W, H = round((X0 - X1) * PX), round((Y1 - Y0) * PX)
rng = np.random.default_rng(5010)

tex = np.asarray(Image.open(lib / "lab-wall.png").convert("RGB"), np.float32)
mean = tex.reshape(-1, 3).mean(0)
tex = np.clip((mean + (tex - mean) * CONTRAST) * GAIN, 0, 255)
n = tex.shape[0]
x = X0 - (np.arange(W) + 0.5) / PX
y = Y0 + (np.arange(H) + 0.5) / PX
cols = ((x / TILE) % 1 * n).astype(int) % n         # u = x / tile
rows = ((-y / TILE) % 1 * n).astype(int) % n        # image row = (1 - v) n, v = 1 + y / tile
wall = tex[rows[:, None], cols[None, :]]


def unit(v):
    return round(v * PX)


font_path = "/usr/share/fonts/truetype/noto/NotoSansDisplay-ExtraCondensedBold.ttf"
ink = Image.new("L", (W, H), 0)
d = ImageDraw.Draw(ink)


def text(s, left, top, cap, level):
    f = ImageFont.truetype(font_path, unit(cap / 0.714))
    bx = d.textbbox((0, 0), "X", font=f)
    d.text((unit(X0 - left) - bx[0], unit(top - Y0) - bx[1]), s, font=f, fill=level)


text("XD", 4750, -3180, 520, 255)
f = ImageFont.truetype(font_path, unit(520 / 0.714))
xd = d.textlength("XD", font=f) / PX
text("-R", 4750 - xd - 20, -3180, 520, 45)          # worn almost away, as 5030's twin
text("B.1", 4330, -2200, 560, 255)

a = np.asarray(ink.filter(ImageFilter.GaussianBlur(1.5)), np.float32) / 255
wear = ndimage.gaussian_filter(rng.standard_normal((H, W)), 40)
wear = np.clip(0.8 + 0.2 * wear / wear.std(), 0.4, 1.0)          # broad uneven fading
flecks = ndimage.gaussian_filter(rng.standard_normal((H, W)), 1.5)
wear *= np.clip(1.0 - (flecks / flecks.std() - 2.3), 0, 1)       # a few chipped specks
a *= 0.82 * wear
lum = wall.mean(-1, keepdims=True)
paint = np.array([196, 196, 190], np.float32) * (0.75 + 0.25 * lum / lum.mean())
out = wall * (1 - a[..., None]) + paint * a[..., None]
out *= 0.70          # a library picture renders 1.42x the wall's exemplar (measured in cam 5: 52 vs 37)
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(lib / "gh-stencil-5010.png")
print("gh-stencil-5010", W, H)
