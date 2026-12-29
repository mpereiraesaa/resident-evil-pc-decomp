"""streak5080.py LIBDIR : lab-wall-teal (ROOM5080's dark blue-green corridor
plaster) and lab-wall-ochre-mottle (ROOM5090's stained ochre store room),
both lab-wall with the stains their HD art shows and the base lacks
(Codex's lit reviews: 5080 read flat neutral grey, 5090 smoother than
the original).

- soft blotches: periodic low-frequency noise, darker and lighter patches
  about a third of a tile across (HD RC5080/RC5090 walls);
- drip streaks: noise stretched along the image's columns, darkening
  (RC5081's wall); library wall textures are stored upside down, so each
  streak is strongest at the image's bottom row band and fades upwards;
- fine vertical grain.
Every field is made in the frequency domain, so the tile wraps. Each pixel
keeps lab-wall's own grain and cracks; the colour is set to the HD walls'
measured chroma (RC5080-2 [0.82, 1.11, 1.07]; RC5090 cam 0 [1.10, 1.09, 0.80])."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

N = 4096
rng = np.random.default_rng(5080)
fy = np.fft.fftfreq(N)[:, None]
fx = np.fft.fftfreq(N)[None, :]


def field(sx, sy, seed):
    """Periodic Gaussian-filtered noise, unit deviation; sx, sy are the
    filter widths in pixels across and along the columns."""
    w = np.random.default_rng(seed).standard_normal((N, N)).astype(np.float32)
    k = np.exp(-2 * np.pi ** 2 * ((fx * sx) ** 2 + (fy * sy) ** 2))
    f = np.real(np.fft.ifft2(np.fft.fft2(w) * k)).astype(np.float32)
    return (f - f.mean()) / f.std()


lib = Path(sys.argv[1])
base = np.asarray(Image.open(lib / "lab-wall.png").convert("RGB"), np.float32).mean(2)
base /= base.mean()

blotch = field(180, 180, 1) * 0.6 + field(70, 70, 2) * 0.4
grain = field(2.0, 30, 3)

# drips: narrow wavy columns of darkening, few and uneven; each starts at a
# stain line (two per tile, its height wandering across the wall) and fades
# up the image over its own length
streak = np.clip(field(18, 500, 4) - 1.2, 0, None)
streak /= streak.max() / 2
yy, xx = np.mgrid[0:N, 0:N]
warp = np.rint(field(60, 140, 5) * 5).astype(np.int32)
streak = streak[yy, (xx + warp) % N]
del yy, xx, warp
start = field(300, 1, 6)[0] * 0.05                 # per column, wandering
length = np.clip(0.30 + 0.18 * field(25, 1, 7)[0], 0.08, 0.6)
rows = np.arange(N, dtype=np.float32)[:, None] / N
t = ((rows - start[None, :]) % 0.5) / 0.5          # 1 at the stain line
d = 1 - t
fade = np.clip(1 - d / length[None, :], 0, 1) ** 1.5 * np.clip(d * 80, 0, 1)
drips = streak * fade
del t, d, fade

for out, chroma, b_amp, d_amp in (("lab-wall-teal", (0.82, 1.10, 1.08), 0.13, 0.45),
                                  ("lab-wall-ochre-mottle", (1.09, 1.06, 0.85), 0.12, 0.25)):
    lum = base * (1 + b_amp * blotch) * (1 - d_amp * np.clip(drips, 0, 1)) * (1 + 0.025 * grain)
    lum = np.clip(lum, 0.15, None) * 128
    c = np.array(chroma, np.float32)
    rgb = lum[..., None] * c / c.mean()
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(lib / f"{out}.png")
    print(out, rgb.reshape(-1, 3).mean(0).round(1), "lum sd", lum.std().round(1))
