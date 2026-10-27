"""warning3030.py OUT : ROOM3030's lift gate plate rebuilt at 4K from camera
0's original background (the USA one: the HD art is a translated pack that
reads ADVERTENCIA). A grey steel frame round three bands: yellow and black
diagonal hazard stripes above and below, a grey middle band carrying a dark
label with WARNING in white capitals. Plate 1050 x 950 room units: picture
2048 x 1852, steel grain from the library."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
W, H = 2048, 1852
steel = Image.open(LIB / "armour-steel.png").convert("RGB").resize((W, H))
grain = np.asarray(steel, np.float32) / 255
grain = grain / grain.mean(axis=(0, 1))

img = Image.new("RGB", (W, H), (150, 152, 154))
d = ImageDraw.Draw(img)
f = 110                                           # the frame
band = (H - 2 * f) // 3
YELLOW, BLACK = (214, 186, 40), (22, 22, 20)
for top in (f, H - f - band):
    d.rectangle((f, top, W - f, top + band), fill=YELLOW)
    step = 230
    for k in range(-H // step - 2, W // step + 4):
        x = k * step
        d.polygon([(x, top + band), (x + step / 2, top + band), (x + step / 2 + band, top), (x + band, top)], fill=BLACK)
    d.rectangle((0, top, f, top + band), fill=(150, 152, 154))
    d.rectangle((W - f, top, W, top + band), fill=(150, 152, 154))
mid = f + band
d.rectangle((f, mid, W - f, mid + band), fill=(168, 170, 172))
d.rectangle((f + 150, mid + 90, W - f - 150, mid + band - 90), fill=(40, 42, 44))
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 230)
box = d.textbbox((0, 0), "WARNING", font=font)
tw, th = box[2] - box[0], box[3] - box[1]
d.text(((W - tw) / 2 - box[0], mid + (band - th) / 2 - box[1]), "WARNING", font=font, fill=(228, 228, 224))
# bolts in the frame's corners
for x, y in ((f / 2, f / 2), (W - f / 2, f / 2), (f / 2, H - f / 2), (W - f / 2, H - f / 2)):
    d.ellipse((x - 30, y - 30, x + 30, y + 30), fill=(70, 72, 74))
img = img.filter(ImageFilter.GaussianBlur(1.2))
a = np.asarray(img, np.float32) / 255 * (0.85 + 0.15 * grain)
# a little grime toward the bottom
yy = np.linspace(0, 1, H)[:, None, None]
a *= 1 - 0.18 * yy ** 2
Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).save(out)
print(out, W, H)
