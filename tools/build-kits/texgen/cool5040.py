"""cool5040.py LIBDIR : lab-wall-cool, lab-floor-cool and lab-formwork-cool
(the last for ROOM5050's panelled corridors, the same shift), and
lab-formwork-rust (ROOM5110's rust-red panelled hall: about two thirds of the
way to its HD art's [1.77, 0.82, 0.42]; the rest is its orange light), ROOM5040's (the
visual data room's) blue-grey plaster and floor: lab-wall / lab-floor with
their colour set to half the way to the art's (HD cams 0-2, lit wall
patches [0.83, 1.07, 1.10] and floor [0.79, 1.12, 1.09] relative to grey;
the other half of that blue is the room's cool light, Codex's to set).
Each pixel keeps its luminance and grain; only the colour turns."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

lib = Path(sys.argv[1])
for src, out, chroma in (("lab-wall", "lab-wall-cool", (0.92, 1.03, 1.05)),
                         ("lab-floor", "lab-floor-cool", (0.90, 1.06, 1.04)),
                         ("lab-formwork", "lab-formwork-cool", (0.92, 1.03, 1.05)),
                         ("lab-formwork", "lab-formwork-rust", (1.50, 0.88, 0.62))):
    a = np.asarray(Image.open(lib / f"{src}.png").convert("RGB"), np.float32)
    lum = a.mean(2, keepdims=True)
    c = np.array(chroma, np.float32)
    b = lum * c / c.mean()
    Image.fromarray(np.clip(b, 0, 255).astype(np.uint8)).save(lib / f"{out}.png")
    print(out, b.reshape(-1, 3).mean(0).round(1))
