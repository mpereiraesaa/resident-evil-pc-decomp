"""lab_stain_finish.py LIB : lab-stain's tones remapped (see lab5000.py): the
generated tile kept the HD reference's cool blue light; its luminance is
mapped from brown (the stains) to cream (the dry concrete), as the art's
lit floor (ROOM5010 cams 0-6) shows."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
p = Path(sys.argv[1]) / "lab-stain.png"
a = np.asarray(Image.open(p).convert("RGB"), np.float32)
lum = a.mean(2)
lo, hi = np.percentile(lum, 2), np.percentile(lum, 98)
t = np.clip((lum - lo) / max(hi - lo, 1), 0, 1)[..., None]
brown, cream = np.array([110, 99, 84], np.float32), np.array([210, 206, 196], np.float32)   # grey-brown stains (2nd pass: the first read orange-pink in the build)
out = brown + (cream - brown) * t ** 0.7
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(p)
print(p, out.reshape(-1, 3).mean(0).round(0))
