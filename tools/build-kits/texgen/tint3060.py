"""tint3060.py SRC OUT : ROOM3060's olive moss stone (cams 0, 1, 3): the
library's moss-block toned toward the art's olive yellow-green, keeping its
grain and the darkness of its gaps (a per-channel gain on the luminance)."""
import sys
import numpy as np
from PIL import Image

a = np.asarray(Image.open(sys.argv[1]).convert("RGB"), np.float32) / 255
lum = a.mean(axis=2, keepdims=True)
olive = np.array([0.92, 1.0, 0.42], np.float32)
img = 0.15 * a + 0.85 * lum * olive / olive.mean()
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(sys.argv[2])
print(sys.argv[2])
