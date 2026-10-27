"""orb1110.py LIBDIR : r1110-orb-grey-v2, the dressing room's globe (RC1110: grey-metallic, faint
blue-green in its darker veins). Codex's r1110-orb-mineral-v1 (turquoise) desaturated to its
luminance, recoloured grey [150,156,158] with veins pulled toward [92,108,110]."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
LIB = Path(sys.argv[1])
a = np.asarray(Image.open(LIB / "r1110-orb-mineral-v1.png").convert("RGB"), np.float32)
l = a.mean(2, keepdims=True); l = (l - l.mean()) / (l.std() + 1e-6)
grey = np.array([150, 156, 158], np.float32); vein = np.array([92, 108, 110], np.float32)
t = np.clip(-l * 0.35, 0, 1)
out = grey * (1 + 0.12 * l) * (1 - t) + vein * t
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(LIB / "r1110-orb-grey-v2.png")
print("r1110-orb-grey-v2", out.reshape(-1, 3).mean(0).round(1))
