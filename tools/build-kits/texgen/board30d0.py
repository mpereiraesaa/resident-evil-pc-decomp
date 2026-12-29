"""board30d0.py OUT : ROOM30D0's Umbrella board (USA original and HD art,
cam 4): a red-brown wooden board of two halves, the left lighter than the
right, a narrow vertical slot near the top of each, and "Umbrella" in pale
embossed italic serif letters along the bottom of the right half. The
picture (2048 x 1138, the board's 1350 x 750 face, top row at the top) is
the library's mahogany-warm grain turned to run along the board, the joint,
slots and lettering lit from the top left."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
FONT = "/usr/share/fonts/truetype/noto/NotoSerif-SemiBoldItalic.ttf"
W, H = 2048, 1138
grain = Image.open(LIB / "mahogany-warm.png").convert("RGB").rotate(90, expand=True)
wood = np.asarray(grain.crop((0, 0, grain.width, grain.width * H // W)).resize((W, H)), np.float32) / 255
grey = wood.mean(axis=2, keepdims=True)
img = (0.5 * wood + 0.5 * grey * np.array([1.2, 0.8, 0.72], np.float32)) * 0.8
img[:, : W // 2] *= 1.3                               # the left half is the paler plank
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
d.line((W // 2, 0, W // 2, H), fill=40, width=10)    # the joint between the halves
d.line((0, 0, W, 0), fill=190, width=10); d.line((0, 0, 0, H), fill=185, width=10)
d.line((0, H - 5, W, H - 5), fill=55, width=10); d.line((W - 5, 0, W - 5, H), fill=55, width=10)
for x in (W * 0.2, W * 0.68):                         # the slots
    d.rectangle((x - 14, 90, x + 14, 330), fill=15)
    d.line((x - 14, 90, x + 14, 90), fill=60, width=4)
s = np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128
img = img * s
# The lettering: pale embossed letters with a dark lower-right edge.
font = ImageFont.truetype(FONT, 150)
text = Image.new("L", (W, H), 0)
ImageDraw.Draw(text).text((W * 0.6, H * 0.7), "Umbrella", font=font, fill=255)
t = np.asarray(text.filter(ImageFilter.GaussianBlur(1.5)), np.float32)[..., None] / 255
edge = np.roll(np.roll(t, 5, 0), 5, 1)
img = img * (1 - 0.5 * np.clip(edge - t, 0, 1)) * (1 - 0.6 * t) + np.array([0.62, 0.55, 0.5], np.float32) * 0.6 * t
Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(out)
print(out, W, H)
