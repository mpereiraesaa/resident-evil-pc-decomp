"""closet11c0.py LIBDIR : closet-plaster-11c0 (4096), the wardrobe closet's walls (RC11C2, RC11C1):
pale grey-white plaster with big green mould stains and fine cracks. The stain pattern of
r1120-plaster-decay-v3-candidate (its luminance) recoloured: ground [176,178,166], stains [92,110,72]."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
LIB = Path(sys.argv[1])
a = np.asarray(Image.open(LIB / "r1120-plaster-decay-v3-candidate.png").convert("RGB"), np.float32).mean(2)
a = (a - np.percentile(a, 5)) / (np.percentile(a, 95) - np.percentile(a, 5))
t = np.clip(1 - a, 0, 1)[..., None] ** 1.4          # dark in the source -> stain
out = np.array([176, 178, 166], np.float32) * (1 - t) + np.array([92, 110, 72], np.float32) * t
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(LIB / "closet-plaster-11c0.png")
print("closet-plaster-11c0", out.reshape(-1, 3).mean(0).round(1))
