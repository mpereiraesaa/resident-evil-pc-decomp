"""bodybag5070.py LIBDIR : lab-bodybag-crinkle, ROOM5070's black body-bag plastic
(HD RC5070/RC5071: glossy black PVC crumpled into many shallow folds, each
fold catching a pale cold highlight along its ridge). Ridged noise: the folds
are the ridges of |noise| at two scales, mostly running across the bag (along
the image rows), the highlights a thin bright line on each ridge. Wraps."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

N = 2048
lib = Path(sys.argv[1])
fy = np.fft.fftfreq(N)[:, None]; fx = np.fft.fftfreq(N)[None, :]


def field(sx, sy, seed):
    w = np.random.default_rng(seed).standard_normal((N, N)).astype(np.float32)
    k = np.exp(-2 * np.pi ** 2 * ((fx * sx) ** 2 + (fy * sy) ** 2))
    f = np.real(np.fft.ifft2(np.fft.fft2(w) * k)).astype(np.float32)
    return (f - f.mean()) / f.std()


ridge = 1 - np.abs(field(60, 22, 1)) * 0.7 - np.abs(field(25, 9, 2)) * 0.3   # folds across the bag
ridge = (ridge - ridge.min()) / (ridge.max() - ridge.min())
high = np.clip((ridge - 0.86) / 0.14, 0, 1) ** 2                             # thin glossy crests
shade = 0.55 + 0.45 * ridge
lum = 14 * shade + 150 * high
c = np.array((0.95, 1.0, 1.05), np.float32)                                    # a cold sheen
rgb = lum[..., None] * c
Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(lib / "lab-bodybag-crinkle.png")
print("lab-bodybag-crinkle", rgb.reshape(-1, 3).mean(0).round(1))
