"""phone5010.py LIBDIR : ROOM5010's wall phone and the hazard box beside it,
drawn (cam 7, their close-up, has no HD art and cam 6 shows them a few
pixels wide; the original cam 7 background is the reference).
gh-phone-5010 (710 x 950): a dark recess round a grey plastic housing,
  rounded at the top, the handset upright in its cradle on the right, a
  3 x 4 keypad low on the left, the cord dropping from under it.
gh-socket-5010 (500 x 540): a recessed box, its bevelled sides catching the
  light from below, yellow and black hazard stripes on its back."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

lib = Path(sys.argv[1])
rng = np.random.default_rng(50107)
S = 2                                  # supersampling


def grime(img, amount, sig=18):
    a = np.asarray(img, np.float32)
    n = ndimage.gaussian_filter(rng.standard_normal(a.shape[:2]), sig)
    f = ndimage.gaussian_filter(rng.standard_normal(a.shape[:2]), 1.0)
    a *= (1 + amount * n / n.std() + 0.03 * f / f.std())[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def shade(d, box, top, bottom, r=0):
    """A vertical gradient fill (top colour to bottom colour) of a rounded box."""
    x0, y0, x1, y1 = box
    for y in range(int(y0), int(y1)):
        t = (y - y0) / max(y1 - y0, 1)
        c = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        inset = 0
        if r and y - y0 < r:
            inset = r - np.sqrt(max(r * r - (r - (y - y0)) ** 2, 0))
        d.line([(x0 + inset, y), (x1 - inset, y)], fill=c)


# The phone: 710 x 950 units at 1.6 px per unit. Values are set for the
# 1.42x a library picture renders at (stencil5010.py): the housing reads mid
# grey, as in the original, not white.
W, H = 1136 * S, 1520 * S
hx0, hy0, hx1, hy1 = 0.08 * W, 0.05 * H, 0.92 * W, 0.80 * H
R = int(0.16 * W)


def layer(draw):
    """An L mask of the shapes draw(d) makes."""
    m = Image.new("L", (W, H), 0)
    draw(ImageDraw.Draw(m))
    return np.asarray(m, np.float32) / 255


housing = layer(lambda d: d.rounded_rectangle((hx0, hy0, hx1, hy1), radius=R, fill=255))
cx0, cx1 = 0.56 * W, 0.84 * W
kx0, ky0 = 0.16 * W, 0.42 * H


def handset(d):
    d.rounded_rectangle((cx0 + 0.02 * W, 0.15 * H, cx1 - 0.02 * W, 0.30 * H), radius=50 * S, fill=255)
    d.rounded_rectangle((cx0 + 0.02 * W, 0.57 * H, cx1 - 0.02 * W, 0.72 * H), radius=50 * S, fill=255)
    d.rounded_rectangle((cx0 + 0.07 * W, 0.26 * H, cx1 - 0.07 * W, 0.61 * H), radius=30 * S, fill=255)


hand = layer(handset)
pad = layer(lambda d: d.rounded_rectangle((kx0 - 0.03 * W, ky0 - 0.03 * H, kx0 + 0.33 * W, ky0 + 0.33 * H), radius=14 * S, fill=255))
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

img = np.empty((H, W, 3), np.float32)
img[:] = (16, 17, 18)                                                    # the dark recess
shadow = ndimage.shift(ndimage.gaussian_filter(housing, 14 * S), (14 * S, 10 * S))
img *= (1 - 0.6 * shadow)[..., None]
# the housing: lit from above, its rounded edge falling off into shade
t = np.clip((yy - hy0) / (hy1 - hy0), 0, 1)
body = (104 - 34 * t)[..., None] * np.array([1.0, 1.01, 1.02])
edge = ndimage.distance_transform_edt(housing > 0.5)
body *= np.clip(0.62 + edge / (26 * S) * 0.38, 0.62, 1.0)[..., None]
rim = np.clip(1 - np.abs(edge - 6 * S) / (4 * S), 0, 1) * (yy < (hy0 + hy1) / 2)
body += (26 * rim)[..., None]                                            # a highlight along the top rim
img = img * (1 - housing[..., None]) + body * housing[..., None]
# soft shadows of the handset and keypad on the housing
for m, off in ((hand, 12), (pad, 6)):
    sh = ndimage.shift(ndimage.gaussian_filter(m, 10 * S), (off * S, off * 0.6 * S))
    img *= (1 - 0.45 * sh * housing)[..., None]
# the keypad's dark well and its keys
img = img * (1 - pad[..., None]) + np.array([30, 31, 32]) * pad[..., None]
for r_ in range(4):
    for c_ in range(3):
        x, y = kx0 + c_ * 0.105 * W, ky0 + r_ * 0.078 * H
        key = layer(lambda d: d.rounded_rectangle((x, y, x + 0.085 * W, y + 0.058 * H), radius=8 * S, fill=255))
        kt = np.clip((yy - y) / (0.058 * H), 0, 1)
        img = img * (1 - key[..., None]) + ((58 - 30 * kt)[..., None] * np.ones(3)) * key[..., None]
# the handset: dark plastic, rounded, a sheen down its grip
ht = np.clip((xx - cx0) / (cx1 - cx0), 0, 1)
hcol = (34 + 22 * np.exp(-((ht - 0.32) / 0.12) ** 2))[..., None] * np.ones(3)
hedge = ndimage.distance_transform_edt(hand > 0.5)
hcol *= np.clip(0.7 + hedge / (18 * S) * 0.3, 0.7, 1.0)[..., None]
img = img * (1 - hand[..., None]) + hcol * hand[..., None]
im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
d = ImageDraw.Draw(im)
for k in range(5):                                                       # earpiece holes
    d.ellipse((cx0 + 0.06 * W + k * 0.035 * W, 0.20 * H, cx0 + 0.075 * W + k * 0.035 * W, 0.212 * H), fill=(14, 14, 15))
d.rounded_rectangle((0.18 * W, 0.20 * H, 0.46 * W, 0.235 * H), radius=8 * S, fill=(44, 45, 46))   # the label slot
for x in (0.14 * W, 0.86 * W):                                                                    # two screws
    d.ellipse((x - 9 * S, 0.76 * H - 9 * S, x + 9 * S, 0.76 * H + 9 * S), fill=(58, 60, 61))
d.line([(0.50 * W, hy1), (0.50 * W, H)], fill=(10, 10, 11), width=14 * S)                          # the cord
im = grime(im.filter(ImageFilter.GaussianBlur(S * 0.8)).resize((W // S, H // S), Image.LANCZOS), 0.03, 40)
im.save(lib / "gh-phone-5010.png")

# The hazard box: 500 x 540 units.
W, H = 800 * S, 864 * S
im = Image.new("RGB", (W, H), (24, 25, 27))
d = ImageDraw.Draw(im)
b = 0.17                                            # the bevel's depth, as a fraction
outer = [(0, 0), (W, 0), (W, H), (0, H)]
inner = [(b * W, b * H), ((1 - b) * W, b * H), ((1 - b) * W, (1 - b * 0.7) * H), (b * W, (1 - b * 0.7) * H)]
d.polygon([outer[0], outer[1], inner[1], inner[0]], fill=(70, 74, 82))        # top side: in shadow
d.polygon([outer[0], inner[0], inner[3], outer[3]], fill=(96, 102, 114))      # left side
d.polygon([outer[1], outer[2], inner[2], inner[1]], fill=(58, 61, 68))        # right side
d.polygon([outer[3], inner[3], inner[2], outer[2]], fill=(176, 184, 204))     # bottom: lit from below
x0, y0 = inner[0]
x1, y1 = inner[2]
back = Image.new("RGB", (int(x1 - x0), int(y1 - y0)), (26, 24, 20))
bd = ImageDraw.Draw(back)
w = back.width / 4.2
for k in range(-4, 8):
    p = k * 2 * w
    bd.polygon([(p, back.height), (p + w, back.height), (p + w + back.height, 0), (p + back.height, 0)], fill=(196, 168, 52))
back = grime(back, 0.05, 40)
im.paste(back, (int(x0), int(y0)))
im = grime(im.filter(ImageFilter.GaussianBlur(S * 0.8)).resize((W // S, H // S), Image.LANCZOS), 0.02, 40)
im.save(lib / "gh-socket-5010.png")
print("gh-phone-5010 gh-socket-5010")
