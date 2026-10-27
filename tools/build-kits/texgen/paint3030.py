"""paint3030.py OUT COLOUR : worn road paint on ROOM3030's pad concrete
(cams 1, 2, 5: the orange H, ring and arrowheads; the white guide lines).
The library's heli-asphalt grain shows through a flat coat of COLOUR
(r,g,b in 0-1) that is scuffed thin in soft patches and chipped back to the
concrete in small flakes. Same 4096 px repeat as heli-asphalt, seamless."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage

out, colour = sys.argv[1], np.array([float(c) for c in sys.argv[2].split(",")], np.float32)
LIB = Path(__file__).resolve().parent / "library"
base = np.asarray(Image.open(LIB / "heli-asphalt.png").convert("RGB"), np.float32) / 255
N = base.shape[0]
rng = np.random.default_rng(3031)


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)).astype(np.float32), sig, mode="wrap")
    return n / (n.std() + 1e-6)


lum = base.mean(axis=2, keepdims=True)
grain = lum / lum.mean()
wear = np.clip(0.88 + 0.18 * noise(60) + 0.10 * noise(12), 0.55, 1.0)        # scuffed thin
chips = (noise(3) + 0.6 * noise(10) > 2.1).astype(np.float32)               # chipped to the concrete
cover = (wear * (1 - chips))[..., None]
paint = colour[None, None] * (0.90 + 0.10 * grain)
img = paint * cover + base * (1 - cover)
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out, float(cover.mean()))
