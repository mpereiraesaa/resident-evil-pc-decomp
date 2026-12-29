"""tone.py SRC OUT R,G,B [MIX] : a library texture toned toward a colour
(cave rock to the originals' olive): MIX of luminance times the colour
(normalised to its mean) plus the rest of the original, so grain and gap
darkness are kept. MIX defaults to 0.8."""
import sys
import numpy as np
from PIL import Image

a = np.asarray(Image.open(sys.argv[1]).convert("RGB"), np.float32) / 255
c = np.array([float(v) for v in sys.argv[3].split(",")], np.float32)
mix = float(sys.argv[4]) if len(sys.argv) > 4 else 0.8
lum = a.mean(axis=2, keepdims=True)
img = (1 - mix) * a + mix * lum * c / c.mean()
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(sys.argv[2])
print(sys.argv[2])
