"""drips6100.py SRC OUT [SEED] : ROOM6100's damp plaster. The twin corridor's
grey-green plaster (SRC, corridor-plaster-green, 4096 px for 3000 units) with
the dark water drips the originals show hanging down the stair walls (cams 1,
2: clusters of long thin runs under the trim, a few lone ones elsewhere).
Every drip wraps across the tile edges, so the result stays seamless."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

src, out = sys.argv[1], sys.argv[2]
rng = np.random.default_rng(int(sys.argv[3]) if len(sys.argv) > 3 else 6100)
base = np.asarray(Image.open(src).convert("RGB"), np.float32) / 255
N = base.shape[0]
dark = np.zeros((N, N), np.float32)


def drip(x0, y0, length, width, strength):
    """One run: widest and darkest at its top, thinning to a point, with a
    slow sideways wander."""
    ys = np.arange(int(length))
    t = ys / length
    wander = np.cumsum(rng.normal(0, 0.25, len(ys)))
    wander -= np.linspace(0, wander[-1], len(ys)) * 0.5
    for y, f, dx in zip(ys, t, wander):
        w = width * (1 - f) ** 1.8 + 1.2
        a = strength * (1 - f ** 3)
        xc = x0 + dx
        lo, hi = int(np.floor(xc - w)), int(np.ceil(xc + w))
        xs = np.arange(lo, hi + 1)
        prof = np.clip(1 - np.abs(xs - xc) / w, 0, 1) * a
        row = int(y0 + y) % N
        np.maximum.at(dark[row], xs % N, prof)


for _ in range(9):                       # clusters hanging from one damp line (under the trim)
    cx, cy, span = rng.uniform(0, N), rng.uniform(0, N), rng.uniform(300, 900)
    for _ in range(rng.integers(6, 14)):
        drip(cx + rng.uniform(-span / 2, span / 2), cy + rng.normal(0, 60), rng.uniform(300, 1900),
             rng.uniform(14, 46), rng.uniform(0.4, 0.75))
for _ in range(14):                      # lone runs
    drip(rng.uniform(0, N), rng.uniform(0, N), rng.uniform(200, 900), rng.uniform(5, 16), rng.uniform(0.2, 0.45))

dark = ndimage.gaussian_filter(dark, 2.5, mode="wrap")
# a soft damp halo round the runs, as the art's streaks bleed into the plaster
halo = ndimage.gaussian_filter(dark, 30, mode="wrap")
d = np.clip(dark * 0.7 + halo * 0.5, 0, 0.8)[..., None]
stain = np.array([0.16, 0.17, 0.13], np.float32)          # the runs' dark green-grey
img = base * (1 - d) + stain * d * base.mean()
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
