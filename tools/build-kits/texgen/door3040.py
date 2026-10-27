"""door3040.py OUT : ROOM3040's guardhouse door (cam 5): two narrow leaves of
dark brown wood, each with one tall raised panel, a dark seam between the
leaves. The leaf picture (1024 x 2048, the door's full width and height)
is the library's mahogany grain darkened, with the panels' bevels and the
stiles drawn where leaf_panels in the reading raises them."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
W, H = 1024, 2048
wood = Image.open(LIB / "mahogany.png").convert("RGB")
wood = wood.resize((W, H))
a = np.asarray(wood, np.float32) / 255 * 0.55
# Panels as fractions of the door (u0, v0, u1, v1): outer edge of the bevel, inner flat field.
PANELS = [((0.08, 0.06, 0.46, 0.94), (0.11, 0.08, 0.43, 0.92)),
          ((0.54, 0.06, 0.92, 0.94), (0.57, 0.08, 0.89, 0.92))]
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
d.rectangle((W * 0.495, 0, W * 0.505, H), fill=40)            # the seam between the leaves
s = np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128
img = np.clip(a * s, 0, 1)
Image.fromarray((img * 255).astype(np.uint8)).save(out)
print(out, W, H)
