"""lightbox5060.py LIBDIR : lab-lightbox-cool, the lit back of ROOM5060's
display case (cam 1: a cool white-green glow behind the canisters):
a diffuser with the soft bands of the tubes behind it and a faint grain.
Wraps; its colour is the HD back's (RC5061, relative to grey [0.95, 1.03, 1.02])."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

N = 2048
lib = Path(sys.argv[1])
x = np.arange(N, dtype=np.float32) / N
bands = 1 + 0.06 * np.cos(2 * np.pi * x * 4)                     # four tubes a tile, across
fy = np.fft.fftfreq(N)[:, None]; fx = np.fft.fftfreq(N)[None, :]
w = np.random.default_rng(5060).standard_normal((N, N)).astype(np.float32)
g = np.real(np.fft.ifft2(np.fft.fft2(w) * np.exp(-2 * np.pi ** 2 * (fx ** 2 + fy ** 2) * 3.0 ** 2))).astype(np.float32)
g /= g.std()
lum = 215 * bands[None, :] * (1 + 0.015 * g)
c = np.array((0.95, 1.03, 1.02), np.float32)
Image.fromarray(np.clip(lum[..., None] * c, 0, 255).astype(np.uint8)).save(lib / "lab-lightbox-cool.png")
print("lab-lightbox-cool")
