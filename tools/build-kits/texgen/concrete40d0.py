"""concrete40d0.py OUT wall|floor : the layouts the guardhouse basement's
concrete is generated from (HD art ROOM40D0 cams 0-7; the north passage's
wall rectified frontally from cam 2). `wall`: rough cast concrete, pale
grey-beige, a fine grain streaked a little up and down by the shuttering,
small dark pits (10-40 across, drawn out vertically), now and then a big
blotchy hole (100-250) with a ragged edge, broad soft damp mottling.
`floor`: smooth dull concrete a shade darker and browner, broad soft
mottling and faint scuffs, no pits. Used as the img2img start image for
texgen (--wrapped-init). One repeat 2400 x 2400 at 1024 px, seamless."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out, kind = sys.argv[1], sys.argv[2]
N = 1024
rng = np.random.default_rng(41300 + (kind == "floor"))
px = N / 2400


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


def tiled(img):
    """draw on a 3x3 canvas and fold it, so marks wrap across the edges"""
    a = np.asarray(img, np.float32)
    return sum(a[i * N:(i + 1) * N, j * N:(j + 1) * N] for i in range(3) for j in range(3))


if kind == "wall":
    base = np.array([0.60, 0.57, 0.50])
    grain = ndimage.gaussian_filter(rng.standard_normal((N, N)), (2.5, 0.8), mode="wrap")
    grain /= grain.std()
    shade = 1 + 0.05 * grain + 0.06 * noise(6) + 0.10 * noise(60) + 0.05 * noise(200)
    pits = Image.new("L", (3 * N, 3 * N), 0)
    d = ImageDraw.Draw(pits)
    for _ in range(700):                                        # small pits, drawn out vertically
        x, y = rng.uniform(N, 2 * N), rng.uniform(N, 2 * N)
        w, h = rng.uniform(4, 16) * px * 2, rng.uniform(10, 40) * px * 2
        d.ellipse((x - w / 2, y - h / 2, x + w / 2, y + h / 2), fill=int(rng.uniform(90, 200)))
    for _ in range(5):                                          # big blotchy holes
        x, y = rng.uniform(N, 2 * N), rng.uniform(N, 2 * N)
        r = rng.uniform(50, 125) * px
        poly = [(x + r * rng.uniform(0.5, 1.2) * np.cos(t), y + r * rng.uniform(0.5, 1.2) * np.sin(t))
                for t in np.linspace(0, 2 * np.pi, 14, endpoint=False)]
        d.polygon(poly, fill=230)
    pit = np.clip(tiled(pits.filter(ImageFilter.GaussianBlur(1.2))) / 255, 0, 1)
    img = base * shade[..., None] * (1 - 0.75 * pit[..., None])
else:
    base = np.array([0.50, 0.46, 0.39])
    shade = 1 + 0.03 * noise(1.0) + 0.04 * noise(40) + 0.05 * noise(160)
    scuffs = Image.new("L", (3 * N, 3 * N), 0)
    d = ImageDraw.Draw(scuffs)
    for _ in range(40):
        x, y = rng.uniform(N, 2 * N), rng.uniform(N, 2 * N)
        a, length = rng.uniform(0, np.pi), rng.uniform(40, 160) * px
        d.line((x, y, x + length * np.cos(a), y + length * np.sin(a)), fill=int(rng.uniform(40, 90)), width=2)
    sc = np.clip(tiled(scuffs.filter(ImageFilter.GaussianBlur(1.5))) / 255, 0, 1)
    img = base * shade[..., None] * (1 - 0.3 * sc[..., None])
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
