"""moonsign3010.py OUT : ROOM3010's sluice sign rebuilt at 4K from camera 3's
original view (its only view; about 30x40 pixels there): a pale grey stone
frame round a dusty rose-copper panel, a thin dark crescent opening to the
right in its left half, a small dark boss right of centre, and dark iron
studs in the panel's corners. The plate is 540 x 800 room units: the picture
is 1382 x 2048, stone and copper grain taken from the library materials."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
W, H = 1382, 2048
rng = np.random.default_rng(3010)


def grain(name, shade):
    tex = Image.open(LIB / f"{name}.png").convert("RGB")
    if tex.width <= W or tex.height <= H:   # a small library texture: tile it up
        big = Image.new("RGB", (tex.width * 3, tex.height * 3))
        for i in range(3):
            for j in range(3):
                big.paste(tex, (i * tex.width, j * tex.height))
        tex = big
    x, y = rng.integers(0, tex.width - W), rng.integers(0, tex.height - H)
    a = np.asarray(tex.crop((x, y, x + W, y + H)), np.float32) / 255
    return a / a.mean(axis=(0, 1)) * np.array(shade, np.float32)


stone = grain("stained-grey-plaster", [0.62, 0.64, 0.64])
copper = grain("copper-plain", [0.47, 0.37, 0.36])
img = stone.copy()

# The panel inside the frame, with a dark recessed rim between them.
frame = int(W * 0.13)
mask = Image.new("L", (W, H), 0)
ImageDraw.Draw(mask).rectangle((frame, frame, W - frame, H - frame), fill=255)
panel = np.asarray(mask.filter(ImageFilter.GaussianBlur(3)), np.float32)[..., None] / 255
rim = Image.new("L", (W, H), 0)
ImageDraw.Draw(rim).rectangle((frame - 22, frame - 22, W - frame + 22, H - frame + 22), outline=255, width=26)
rim = np.asarray(rim.filter(ImageFilter.GaussianBlur(6)), np.float32)[..., None] / 255
# The copper darkens toward its upper right (cam 3), as worn metal does.
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
wear = 1 - 0.25 * np.clip((xx / W - yy / H + 0.3), 0, 1)
img = img * (1 - panel) + copper * wear[..., None] * panel
img = img * (1 - 0.7 * rim)

# The crescent: a thin dark arc opening to the right.
ink = Image.new("L", (W, H), 0)
d = ImageDraw.Draw(ink)
cx, cy, r = W * 0.50, H * 0.50, W * 0.30
d.ellipse((cx - r, cy - r * 1.25, cx + r, cy + r * 1.25), fill=255)
d.ellipse((cx - r + W * 0.06, cy - r * 1.25 + H * 0.01, cx + r + W * 0.20, cy + r * 1.25 - H * 0.01), fill=0)
d.ellipse((W * 0.62 - 26, H * 0.53 - 26, W * 0.62 + 26, H * 0.53 + 26), fill=255)     # the boss
for sx, sy in ((frame + 70, frame + 70), (W - frame - 70, frame + 70),
               (frame + 70, H - frame - 70), (W - frame - 70, H - frame - 70)):
    d.ellipse((sx - 38, sy - 38, sx + 38, sy + 38), fill=255)                         # corner studs
ink = np.asarray(ink.filter(ImageFilter.GaussianBlur(2.5)), np.float32)[..., None] / 255
img = img * (1 - ink) + np.array([0.06, 0.04, 0.04], np.float32) * ink

Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out, W, H)
