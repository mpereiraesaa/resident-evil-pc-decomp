"""ochre5090.py LIBDIR : lab-wall-ochre and lab-floor-ochre, ROOM5090's stained
ochre-grey concrete (HD cam 0's lit wall [1.10, 1.09, 0.80] relative to
grey; the room's light is warm-neutral, so most of that tint is the
material's): lab-wall / lab-floor turned to it. Each pixel keeps its
luminance and grain; only the colour turns."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

lib = Path(sys.argv[1])
for src, out, chroma in (("lab-wall", "lab-wall-ochre", (1.09, 1.06, 0.85)),
                         ("lab-floor", "lab-floor-ochre", (1.07, 1.04, 0.89))):
    a = np.asarray(Image.open(lib / f"{src}.png").convert("RGB"), np.float32)
    lum = a.mean(2, keepdims=True)
    c = np.array(chroma, np.float32)
    Image.fromarray(np.clip(lum * c / c.mean(), 0, 255).astype(np.uint8)).save(lib / f"{out}.png")
    print(out)
