"""attic20e0.py LIBDIR : r20e0-floor-tile (4096 x 4096 over 3360 units, 4 x 4 cells of 840): the front
of attic's floor (HD cams 0/2: square red-brown fired tiles ~840 across, joints rectified onto the
floor at x 5160 and z 5410/6260/7090, thin dark brown grout, each tile mottled and a little different
in tone). Built on marble-red-warm's cloud, its veins calmed."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage

lib = Path(sys.argv[1]); here = Path(__file__).parent / "library"; N = 4096


def periodic_noise(sigma, seed):
    r = np.random.default_rng(seed).standard_normal((N, N))
    f = np.fft.fft2(r)
    ky = np.fft.fftfreq(N)[:, None]; kx = np.fft.fftfreq(N)[None, :]
    f *= np.exp(-2 * (np.pi * sigma) ** 2 * (kx ** 2 + ky ** 2))
    n = np.real(np.fft.ifft2(f)); return (n - n.mean()) / n.std()


m = np.asarray(Image.open(here / "marble-red-warm.png").convert("L").resize((N, N), Image.LANCZOS), np.float32)
m = (m - m.mean()) / m.std()
cloud = 0.35 * ndimage.gaussian_filter(m, 8, mode="wrap") + 0.65 * periodic_noise(50, 31)
c0 = np.array([150, 78, 44], np.float32)
cell = N // 4
yy, xx = np.mgrid[0:N, 0:N]
tone = np.random.default_rng(32).normal(1.0, 0.06, (4, 4))[yy // cell, xx // cell]
c = c0 * tone[..., None] * (1 + 0.10 * cloud[..., None]) * (1 + 0.03 * periodic_noise(2, 33))[..., None]
edge = np.minimum(np.minimum(xx % cell, cell - 1 - xx % cell), np.minimum(yy % cell, cell - 1 - yy % cell))
joint = np.clip((edge - 5) / 7, 0, 1)
grout = np.array([40, 22, 14], np.float32)
c = c * joint[..., None] + grout * (1 - joint[..., None])
Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)).save(lib / "r20e0-floor-tile.png")
print("r20e0-floor-tile", c.reshape(-1, 3).mean(0).round(1))
