"""tank40e0.py OUT wall|plinth|floor : the layouts the water-tank hall's
concrete is generated from (HD art ROOM40E0 cams 0-5; the tank's east face
rectified frontally from cam 0). `wall`: smooth pale grey poured concrete
above the plinth, faint shuttering seams 1200 apart, broad soft brown damp
stains (a tide line wandering across, drips down from it), a few hairline
cracks. `plinth`: the 2200-high band at the foot of the walls, one shade
darker and greener, rougher, a strip of green moss and weeds growing along
its top edge (the picture's top), streaked with damp below it. `floor`:
polished grey concrete, mottled, with darker wet patches and hairline
cracks (cams 2, 3, 5 show it glossy under the lights). Used as the img2img
start image for texgen (--wrapped-init). 1024 px square, seamless; `wall`
and `floor` repeat 3000 x 3000, `plinth` is laid 3000 across by 2200 up
(the exemplar's [3000, 2200] tile), its top edge the dado's."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out, kind = sys.argv[1], sys.argv[2]
N = 1024
H = N
rng = np.random.default_rng(41400 + ("wall", "plinth", "floor").index(kind))
px = N / 3000


def noise(sig, wrap_y=True):
    n = ndimage.gaussian_filter(rng.standard_normal((H, N)), sig, mode=("wrap" if wrap_y else "reflect", "wrap"))
    return n / n.std()


yy, xx = np.mgrid[0:H, 0:N].astype(float)
if kind == "wall":
    base = np.array([0.66, 0.66, 0.63])
    img = base * (1 + 0.03 * noise(1.0) + 0.04 * noise(20) + 0.05 * noise(120))[..., None]
    seams = (xx % (1200 * px)) < 2
    img[seams] *= 0.9
    stain = np.zeros((H, N))                                     # a wandering tide line, drips under it
    line = H * 0.35 + 90 * np.sin(2 * np.pi * xx[0] / N * 2 + 0.6) + 40 * np.sin(2 * np.pi * xx[0] / N * 5)
    for x in range(N):
        y0 = int(line[x])
        stain[max(0, y0 - 6):y0 + 30, x] = 1
    for _ in range(18):
        x = int(rng.uniform(0, N)); y0 = int(line[x]); length = int(rng.uniform(60, 260))
        stain[y0:min(H, y0 + length), max(0, x - 3):x + 3] = np.linspace(0.8, 0, min(H, y0 + length) - y0)[:, None]
    stain = ndimage.gaussian_filter(stain, 6, mode="wrap") * (0.6 + 0.4 * noise(30))
    img = img * (1 - 0.35 * np.clip(stain, 0, 1)[..., None]) + np.array([0.04, 0.03, 0.0]) * np.clip(stain, 0, 1)[..., None]
elif kind == "plinth":
    base = np.array([0.56, 0.58, 0.54])
    img = base * (1 + 0.05 * noise(1.0, False) + 0.06 * noise(12, False) + 0.05 * noise(80, False))[..., None]
    moss = Image.new("L", (3 * N, H), 0)                         # weeds along the top edge, wrapping across
    d = ImageDraw.Draw(moss)
    for _ in range(3 * 260):
        x = rng.uniform(N, 2 * N); h = rng.uniform(10, 70) * px * 3
        d.line((x, rng.uniform(0, 8), x + rng.normal(0, 6), h), fill=int(rng.uniform(140, 255)), width=int(rng.uniform(2, 5)))
    m = np.asarray(moss.filter(ImageFilter.GaussianBlur(1.0)), np.float32) / 255
    m = np.clip(m[:, :N] + m[:, N:2 * N] + m[:, 2 * N:], 0, 1)
    m[:14] = np.maximum(m[:14], 0.7)                             # the moss strip at the very top
    green = np.array([0.26, 0.40, 0.16]) * (1 + 0.15 * noise(2, False))[..., None]
    img = img * (1 - m[..., None]) + green * m[..., None]
    damp = np.clip(1 - yy / (H * 0.6), 0, 1) * (0.5 + 0.5 * noise(25, False))
    img = img * (1 - 0.15 * np.clip(damp, 0, 1)[..., None])
else:
    base = np.array([0.44, 0.45, 0.45])
    img = base * (1 + 0.03 * noise(1.0) + 0.06 * noise(25) + 0.08 * noise(150))[..., None]
    wet = np.clip(noise(60) - 0.6, 0, 1)
    img = img * (1 - 0.25 * wet[..., None])
    cracks = Image.new("L", (3 * N, 3 * N), 0)
    d = ImageDraw.Draw(cracks)
    for _ in range(6):
        x, y = rng.uniform(N, 2 * N), rng.uniform(N, 2 * N); a = rng.uniform(0, np.pi)
        pts = [(x, y)]
        for _ in range(12):
            a += rng.normal(0, 0.4); x += 30 * np.cos(a); y += 30 * np.sin(a); pts.append((x, y))
        d.line(pts, fill=200, width=2)
    c = np.asarray(cracks, np.float32) / 255
    c = sum(c[i * N:(i + 1) * N, j * N:(j + 1) * N] for i in range(3) for j in range(3))
    img = img * (1 - 0.4 * np.clip(c, 0, 1)[..., None])
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out, img.shape)
# Finishing (2026-10-23, after texgen generate: wall seed 41403, plinth
# 41413, floor 41421, each upscaled to 4096): the dim HD reference crops
# left them far darker than the art, so each library map is scaled to the
# art's lit level: wall mean 168, plinth 132, floor 112.
