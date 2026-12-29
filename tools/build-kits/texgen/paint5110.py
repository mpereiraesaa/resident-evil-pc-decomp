"""paint5110.py LIBDIR : lab-paint-copper, the smooth copper-brown enamel of
ROOM5110's generator housings, drums and pots (HD RC5110/RC5113: an even
painted metal, soft sheen patches, a few dark scuffs; its colour under the
room's orange light measures [1.77, 0.83, 0.40] relative to grey, the same
as the walls', so like lab-formwork-rust it takes about two thirds of that
and leaves the rest to the light). lab-rust read as wood grain at arm's
length, so this is made from noise alone: no streaks.
Every field is made in the frequency domain, so the tile wraps."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

N = 4096
fy = np.fft.fftfreq(N)[:, None]
fx = np.fft.fftfreq(N)[None, :]


def field(s, seed):
    w = np.random.default_rng(seed).standard_normal((N, N)).astype(np.float32)
    k = np.exp(-2 * np.pi ** 2 * (fx ** 2 + fy ** 2) * s ** 2)
    f = np.real(np.fft.ifft2(np.fft.fft2(w) * k)).astype(np.float32)
    return (f - f.mean()) / f.std()


lib = Path(sys.argv[1])
sheen = field(380, 11) * 0.06 + field(120, 12) * 0.03     # soft patches
peel = field(1.6, 13) * 0.018                               # orange-peel
scuff = np.clip(field(5, 14) - 3.0, 0, None)                # rare small dark scuffs
lum = 128 * (1 + sheen + peel) * (1 - 0.35 * np.clip(scuff, 0, 1))
c = np.array((1.45, 0.92, 0.63), np.float32)
rgb = lum[..., None] * c / c.mean()
Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(lib / "lab-paint-copper.png")
print("lab-paint-copper", rgb.reshape(-1, 3).mean(0).round(1), "lum sd", lum.std().round(1))
