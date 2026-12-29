"""hazard5050.py LIBDIR : lab-hazard, the lab's yellow and black hazard
stripes (ROOM5050 cams 4-7, the skirting along the east leg and north
passage): gh-hazard (40D0's black and white stripes) with its pale stripes
turned to the art's worn yellow paint, keeping their wear and grain."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

lib = Path(sys.argv[1])
a = np.asarray(Image.open(lib / "gh-hazard.png").convert("RGB"), np.float32)
lum = a.mean(2, keepdims=True) / 255
pale = np.clip((lum - 0.25) / 0.45, 0, 1)                       # 0 on the black stripes, 1 on the pale
yellow = np.array([224, 178, 40], np.float32)
out = a * (1 - pale) + yellow * lum / max(float(lum[pale[..., 0] > 0.8].mean()), 1e-3) * pale
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(lib / "lab-hazard.png")
print("lab-hazard", out.reshape(-1, 3).mean(0).round())
