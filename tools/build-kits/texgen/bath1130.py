"""bath1130.py LIBDIR : ROOM1130 (bathroom) library materials, matched to the HD art (RC1130-1132).
r1130-plaster-ochre (4096 x 4096, ~2400 units): the walls' ochre lime plaster. HD cams 0/1 show a
  warm yellow-ochre wash with soft brown water stains and darker clouds high on the walls. The
  10b0-plaster-tan grain (re-toned from orange to ochre) plus periodic stain clouds.
r1130-floor-checker (4096 x 4096 over 1680 units): the floor's matt tile in two tones, cells
  420 across (x) by 840 along (z), alternating like a checker (cams 0/1 floor rectified to the plane:
  columns 415-420 wide; runs along z 500-1000 long; Codex's 840 x 1680 placement study kept). Each
  cell a soft clouded stone (marble-tan-7160's veining calmed), a hairline dark joint."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage

lib = Path(sys.argv[1])
here = Path(__file__).parent / "library"
rng = np.random.default_rng(1130)
N = 4096


def periodic_noise(sigma, seed):
    r = np.random.default_rng(seed).standard_normal((N, N))
    f = np.fft.fft2(r)
    ky = np.fft.fftfreq(N)[:, None]; kx = np.fft.fftfreq(N)[None, :]
    f *= np.exp(-2 * (np.pi * sigma) ** 2 * (kx ** 2 + ky ** 2))   # gaussian blur, periodic
    n = np.real(np.fft.ifft2(f))
    return (n - n.mean()) / n.std()


# --- plaster ---
src = np.asarray(Image.open(here / "10b0-plaster-tan-v1.png").convert("RGB").resize((N, N), Image.LANCZOS), np.float32)
lum = src.mean(2); grain = lum / lum.mean()
ochre = np.array([196, 148, 72], np.float32)
stain = periodic_noise(260, 11) * 0.6 + periodic_noise(90, 12) * 0.3 + periodic_noise(25, 14) * 0.1
s = np.clip((stain - 0.35) / 1.6, 0, 1) ** 1.2                    # soft brown clouds over ~35% of the wall
wash = 1 + 0.07 * periodic_noise(500, 15)                         # broad uneven limewash
brown = np.array([128, 86, 40], np.float32)
fine = 1 + 0.035 * periodic_noise(3, 13)
base = ochre * (0.82 + 0.18 * grain[..., None]) * fine[..., None] * wash[..., None]
out = base * (1 - 0.6 * s[..., None]) + brown * (0.6 * s[..., None])
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(lib / "r1130-plaster-ochre.png")
print("r1130-plaster-ochre", out.reshape(-1, 3).mean(0).round(1))

# --- floor ---
m = np.asarray(Image.open(here / "marble-tan-7160.png").convert("L").resize((N, N), Image.LANCZOS), np.float32)
m = (m - m.mean()) / m.std()
cloud = 0.3 * ndimage.gaussian_filter(m, 10, mode="wrap") + 0.7 * periodic_noise(60, 21)
cw, ch = N // 4, N // 2                                          # 420 x 840 units per cell
yy, xx = np.mgrid[0:N, 0:N]
col, row = xx // cw, yy // ch
dark = (col + row) % 2 == 1
light_c = np.array([184, 146, 94], np.float32)
dark_c = np.array([140, 102, 62], np.float32)
# each cell a slightly different tone, like fired tiles
tone = np.random.default_rng(22).normal(1.0, 0.035, (2, 4))[row, col]
c = np.where(dark[..., None], dark_c, light_c) * tone[..., None]
c = c * (1 + 0.045 * cloud[..., None]) * (1 + 0.025 * periodic_noise(2, 23))[..., None]
ex, ey = np.minimum(xx % cw, cw - 1 - xx % cw), np.minimum(yy % ch, ch - 1 - yy % ch)
edge = np.minimum(ex, ey)
joint = np.clip((edge - 3) / 6, 0, 1)                            # ~3 px dark joint, soft bevel
c = c * (0.45 + 0.55 * joint[..., None])
Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)).save(lib / "r1130-floor-checker.png")
print("r1130-floor-checker", c.reshape(-1, 3).mean(0).round(1))

# --- cloth: the curtains' cream canvas and the towel's grey-green, re-toned from linen-twill ---
tw = np.asarray(Image.open(here / "linen-twill.png").convert("RGB").resize((N, N), Image.LANCZOS), np.float32).mean(2)
tw = tw / tw.mean()
blot = np.clip((periodic_noise(120, 31) - 0.6) / 1.5, 0, 1)        # faint brown water marks (cam3)
for name, col, mark in (("r1130-linen-cream", (222, 204, 160), 0.18), ("r1130-towel-sage", (150, 152, 128), 0.0)):
    c = np.array(col, np.float32) * (0.78 + 0.22 * tw[..., None])
    c = c * (1 - mark * blot[..., None]) + np.array([150, 105, 50], np.float32) * (mark * blot[..., None])
    Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)).save(lib / f"{name}.png")
    print(name, c.reshape(-1, 3).mean(0).round(1))

# --- porcelain: smooth warm cream glaze (cams 2/3: bowl and tub inside are cream, not green) ---
pg = 1 + 0.012 * periodic_noise(60, 41) + 0.008 * periodic_noise(3, 42)
c = np.array([226, 216, 192], np.float32) * pg[..., None]
Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)).save(lib / "r1130-porcelain-cream.png")
print("r1130-porcelain-cream", c.reshape(-1, 3).mean(0).round(1))
