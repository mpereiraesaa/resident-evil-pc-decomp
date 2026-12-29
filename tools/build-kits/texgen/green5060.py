"""green5060.py LIBDIR : lab-wall-green and lab-tile-green, ROOM5060's (the
small laboratory's) green-grey plaster and the pale grey of its big floor
tiles: lab-wall turned half way to the art's green (HD cams 0, 1, 3: walls
[0.84, 1.27, 0.90] relative to grey, floor [0.84, 1.21, 0.96]; the other
half of that green is the room's light, Codex's to set). The tile base is
lab-wall's smooth concrete with its contrast halved; the 1400 tiles and
their thin dark grout are drawn by the reading (exemplar grout). Each pixel
keeps its luminance and grain; only the colour turns."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

lib = Path(sys.argv[1])
src = np.asarray(Image.open(lib / "lab-wall.png").convert("RGB"), np.float32)
lum = src.mean(2, keepdims=True)
for out, chroma, contrast in (("lab-wall-green", (0.92, 1.13, 0.95), 1.0),
                              ("lab-tile-green", (0.92, 1.10, 0.98), 0.5)):
    l = lum.mean() + (lum - lum.mean()) * contrast
    c = np.array(chroma, np.float32)
    b = l * c / c.mean()
    Image.fromarray(np.clip(b, 0, 255).astype(np.uint8)).save(lib / f"{out}.png")
    print(out, b.reshape(-1, 3).mean(0).round(1))
