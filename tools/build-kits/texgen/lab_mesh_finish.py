"""lab_mesh_finish.py LIB : recolour lab-mesh's strands to the art's orange (see lab5000.py)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
p = Path(sys.argv[1]) / "lab-mesh.png"
a = np.asarray(Image.open(p).convert("RGB"), np.float32)
lum = a.mean(2)
strand = np.clip((lum - 25) / 30, 0, 1)[..., None]
shade = lum / max(np.median(lum[lum > 55]), 1)
orange = np.array([205, 108, 36], np.float32) * shade[..., None]
out = a * (1 - strand) + orange * strand
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(p)
print(p, out.reshape(-1, 3).mean(0).round(0))
