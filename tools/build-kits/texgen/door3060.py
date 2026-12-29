"""door3060.py OUT : ROOM3060's red iron-sheathed door (cams 0, 1): one flush
leaf of dark red-brown with a thin inset border near its edge. The picture
(1024 x 2048, the door's width and height) is the library's mahogany grain
reddened, with the border's bevel drawn where leaf_panels raises it."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
W, H = 1024, 2048
wood = Image.open(LIB / "mahogany.png").convert("RGB")
wood = wood.resize((W, H))
a = np.asarray(wood, np.float32) / 255 * np.array([0.75, 0.45, 0.40], np.float32)
# Panels as fractions of the door (u0, v0, u1, v1): outer edge of the bevel, inner flat field.
PANELS = [((0.07, 0.04, 0.93, 0.96), (0.10, 0.055, 0.90, 0.945))]
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
for (ou0, ov0, ou1, ov1), (iu0, iv0, iu1, iv1) in PANELS:
    o = [ou0 * W, ov0 * H, ou1 * W, ov1 * H]
    i = [iu0 * W, iv0 * H, iu1 * W, iv1 * H]
    # bevels lit from the top left: top and left lighter, bottom and right darker
    d.polygon([(o[0], o[1]), (o[2], o[1]), (i[2], i[1]), (i[0], i[1])], fill=170)
    d.polygon([(o[0], o[1]), (i[0], i[1]), (i[0], i[3]), (o[0], o[3])], fill=155)
    d.polygon([(o[0], o[3]), (i[0], i[3]), (i[2], i[3]), (o[2], o[3])], fill=85)
    d.polygon([(o[2], o[1]), (o[2], o[3]), (i[2], i[3]), (i[2], i[1])], fill=100)
s = np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128
img = np.clip(a * s, 0, 1)
Image.fromarray((img * 255).astype(np.uint8)).save(out)
print(out, W, H)
