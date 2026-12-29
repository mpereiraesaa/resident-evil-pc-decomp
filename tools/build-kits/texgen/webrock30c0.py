"""webrock30c0.py OUT : ROOM30C0's walls (HD art cams 0, 2, 3): dark grey-brown
rough rock under a fur of old spider silk. Made from two library textures
of the same repeat: cave-rock softened and greyed, with web-floor's pale
strands laid faintly over it (screen blend), so it tiles like both."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
rock = Image.open(LIB / "cave-rock.png").convert("RGB").filter(ImageFilter.GaussianBlur(3))
web = Image.open(LIB / "web-floor.png").convert("RGB").resize(rock.size)
r = np.asarray(rock, np.float32) / 255
w = np.asarray(web, np.float32) / 255
grey = r.mean(axis=2, keepdims=True)
base = (0.3 * r + 0.7 * grey * np.array([1.05, 1.0, 0.86], np.float32)) * 0.7
silk = np.clip(w.mean(axis=2, keepdims=True) - 0.12, 0, 1) * 0.45 * np.array([1.0, 0.95, 0.75], np.float32)
img = 1 - (1 - base) * (1 - silk)
Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(out)
print(out, *rock.size)
