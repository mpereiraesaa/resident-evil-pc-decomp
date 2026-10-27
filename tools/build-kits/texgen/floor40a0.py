"""floor40a0.py OUT honey|lino : the layouts ROOM40A0's floors are generated
from (HD art cams 0-5). `honey`: the bedroom's smooth oak boards, 260-340
wide in rows with staggered butt joints every 700-1600, honey-coloured
with every sixth board or so a darker brown one (cams 2, 3, 5), thin dark
seams, fine grain along each board, no knots. `lino`: the corridor's worn
olive linoleum (cams 0, 1), squares of 500 laid in a grid, each its own
shade with a few darker ones, mottled, faint seams. Used as the img2img
start image for texgen (--wrapped-init). One repeat 2000 x 2000 at 1024 px,
seamless; the boards run along the picture (left to right)."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out, kind = sys.argv[1], sys.argv[2]
N = 1024
rng = np.random.default_rng(40100 + (kind == "lino"))
px = N / 2000


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


img = np.zeros((N, N, 3))
seam = np.zeros((N, N))
if kind == "honey":
    grain = ndimage.gaussian_filter(rng.standard_normal((N, N)), (0.7, 25), mode="wrap")
    grain /= grain.std()
    y, row = 0.0, 0
    while y < N - 1:
        h = min(rng.uniform(260, 340) * px, N - y)
        if N - (y + h) < 200 * px:
            h = N - y
        y0, y1 = int(round(y)), int(round(y + h))
        x = rng.uniform(0, N)
        start = x
        dark_left = row % 2      # one darker board in every other row, no more (the art's are scattered)
        while x < start + N:
            w = rng.uniform(700, 1600) * px
            if start + N - (x + w) < 500 * px:      # no sliver where the row wraps
                w = start + N - x
            dark = dark_left and rng.random() < 0.4
            dark_left -= dark
            col = np.array([0.50, 0.31, 0.13]) if dark else np.array([0.64, 0.42, 0.19]) * rng.uniform(0.92, 1.06)
            xs = np.arange(int(round(x)), int(round(min(x + w, start + N)))) % N
            img[y0:y1, xs] = col
            seam[y0:y1, xs[0]] = 1
            x += w
        seam[y0, :] = 1
        y += h
        row += 1
    img *= (1 + 0.06 * grain + 0.03 * noise(40))[..., None]
    seam = ndimage.maximum_filter(seam, 2, mode="wrap")
    img *= (1 - 0.55 * seam)[..., None]
else:
    step = 500 * px
    k = (np.arange(N) // step).astype(int)
    tone = rng.uniform(0.88, 1.06, (4, 4))
    tone[rng.random((4, 4)) < 0.2] *= 0.85
    t = tone[k[:, None] % 4, k[None, :] % 4]
    img = np.array([0.50, 0.46, 0.22]) * t[..., None] * (1 + 0.05 * noise(1.2) + 0.06 * noise(18))[..., None]
    lines = np.zeros(N)
    lines[(np.arange(N) % int(step)) < 2] = 1
    seam = np.maximum(lines[:, None], lines[None, :])
    img *= (1 - 0.25 * seam)[..., None]
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
