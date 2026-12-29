"""seat50e0.py LIBDIR : lab-seat-teal (4096 x 4096), the office chair's upholstery in
ROOM50E0 (HD art cam 1: a blue-green teal, ~26/45/43 in the room's shadow). The
gh-pool-felt weave, re-coloured so green and blue match, lifted to a mid teal."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

lib = Path(sys.argv[1])
src = np.asarray(Image.open(Path(__file__).parent / "library/gh-pool-felt.png").convert("RGB"), np.float32)
lum = src.mean(2, keepdims=True)
weave = lum / lum.mean()                                   # the felt's grain, mean 1
teal = np.array([46, 92, 90], np.float32)                  # the seat lit, before the room's light
out = np.clip(teal * (0.55 + 0.45 * weave), 0, 255).astype(np.uint8)
Image.fromarray(out).save(lib / "lab-seat-teal.png")
print("lab-seat-teal", out.reshape(-1, 3).mean(0).round(1))
