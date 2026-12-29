"""rugtone20f0.py IN OUT : ROOM20F0's rug picture (make_texture upscale of
candidate rug-20f0b-20161) toned to the HD art's warm peach/ochre (cam 4's
rug reads R:G:B 1 : 0.70 : 0.37 where the candidate is 1 : 0.79 : 0.59)."""
import sys
import numpy as np
from PIL import Image
a = np.asarray(Image.open(sys.argv[1]).convert("RGB"), np.float32)
a *= np.array([0.95, 0.84, 0.60], np.float32)
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(sys.argv[2])
print(sys.argv[2], a.reshape(-1, 3).mean(0).round())
