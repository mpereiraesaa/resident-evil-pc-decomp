"""boards20f0.py OUT : ROOM20F0's walls (the small dining room, HD cams 0/1/3/4/5):
narrow vertical tongue-and-groove boards (~320 units each) under an old
grey-olive paint, grey-green water stains running down in soft streaks,
ragged pale cream patches where the paint has flaked (more of them high up
the tile, as on the art's upper walls), and the grooves still showing through
the flaking. For tile 2560 (8 boards across): 4096 px, wraps both ways."""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(2015)
N = 4096
BOARDS = 8
P = N // BOARDS


FY = np.fft.fftfreq(N)[:, None]
FX = np.fft.rfftfreq(N)[None, :]


def _filtered(sy, sx):
    """Wrapped Gaussian-filtered white noise (FFT: the tile wraps exactly)."""
    k = np.exp(-2 * (np.pi ** 2) * ((FY * sy) ** 2 + (FX * sx) ** 2))
    n = np.fft.irfft2(np.fft.rfft2(rng.standard_normal((N, N))) * k, s=(N, N))
    return n / n.std()


def noise(sigma):
    return _filtered(sigma, sigma)


def streaks(sx, sy):
    """Noise stretched along y (paint runs and stains go down the boards)."""
    return _filtered(sy, sx)


y, x = np.mgrid[0:N, 0:N].astype(np.float32)

# Paint ground: grey-olive, mottled softly and darker in long vertical runs.
ground = np.array([140, 129, 98], np.float32)
img = ground * (1 + 0.045 * noise(300)[..., None] + 0.03 * noise(70)[..., None] + 0.012 * noise(1.5)[..., None])
run = streaks(30, 420) * 0.6 + streaks(90, 300) * 0.5
img *= (1 - 0.03 * np.clip(run, -1.5, 2.5))[..., None]
# Grey-green water stains: large soft areas, darker and cooler.
stain = np.clip((noise(200) + 0.35 * noise(60) + 0.2 * streaks(60, 260) - 0.6) * 0.6, 0, 1)
green = np.array([94, 90, 70], np.float32)
img = img * (1 - 0.38 * stain[..., None]) + green * 0.38 * stain[..., None]

# Each board a slightly different tone, its wood grain faintly through the paint.
board = (x // P).astype(int)
tones = 1 + 0.035 * rng.standard_normal(BOARDS)
img *= tones[board][..., None]
grain = streaks(1.2, 60)
img *= (1 + 0.010 * grain)[..., None]

# Flaked paint: ragged pale patches, clustered, commoner in the tile's upper half
# (the tile repeats every 2560: on a 4600-high wall the top rows see more).
high = 0.5 + 0.5 * np.cos(2 * np.pi * (y / N - 0.25))       # 1 at the top quarter, 0 at the third quarter
field = noise(110) + 0.45 * noise(35) + 0.25 * noise(10) + 0.12 * noise(3)
cluster = noise(320)
level = 2.15 - 0.6 * cluster - 0.75 * high
soft = np.clip((field - level) / 0.22, 0, 1)                 # a ragged but soft-edged flake
soft = soft * (0.75 + 0.25 * np.clip(noise(6) * 0.5 + 0.5, 0, 1))
pale = np.array([168, 157, 126], np.float32) * (1 + 0.05 * noise(20))[..., None]
pm = soft[..., None].astype(np.float32) * 0.85
img = img * (1 - pm) + pale * pm
rim = np.clip(1 - np.abs(field - level) / 0.05, 0, 1) * 0.10
img *= (1 - rim)[..., None]

# Grooves: a dark V with a light lip on its right (the art's boards are lit from the left).
gx = (x % P)
d = np.minimum(gx, P - gx)
groove = np.clip(1 - d / 7.0, 0, 1)
lip = np.clip(1 - np.abs(gx - 8) / 3.0, 0, 1)
img *= (1 - 0.65 * groove * (1 - 0.35 * pm[..., 0]))[..., None]
img *= (1 + 0.10 * lip)[..., None]

img = np.clip(img, 0, 255).astype(np.uint8)
Image.fromarray(img).save(out)
print(out, img.reshape(-1, 3).mean(0).round(1))
