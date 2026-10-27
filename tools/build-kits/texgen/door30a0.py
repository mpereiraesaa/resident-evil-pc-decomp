"""door30a0.py OUT : the caves' wooden door (HD art of ROOM30A0 cam 0,
ROOM3080 cams 0 and 3, ROOM3090 cams 0 and 1): one flush leaf of red-brown
mahogany, the grain running up it, a raised border band round the face
studded with round iron nail heads, and an iron latch plate with a ring
handle on the right at hand height. With `plain` (ROOM30E0) no studs and
only a small latch, on the left once mirrored. The picture (1024 x 2048, the leaf's
full width and height, top row at the top; with `double`, two leaves
side by side, 2048 x 2048) is the library's mahogany-warm
grain pulled toward the art's red, the band, studs and bronze latch lit from the
top left."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
W, H = 1024, 2048
grain = Image.open(LIB / "mahogany-warm.png").convert("RGB")
wood = np.asarray(grain.crop((0, 0, grain.width // 2, grain.height)).resize((W, H)), np.float32) / 255
img = wood * np.array([1.15, 0.64, 0.58], np.float32) * 1.05
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
B = 96                                               # border band width
d.rectangle((0, 0, W, H), fill=150)
d.rectangle((B, B, W - B, H - B), fill=128)
d.line((B, B, W - B, B), fill=70, width=8)           # band's inner edge: shadow below its top
d.line((B, B, B, H - B), fill=75, width=8)
d.line((B, H - B, W - B, H - B), fill=175, width=6)  # lit edge above its bottom
d.line((W - B, B, W - B, H - B), fill=170, width=6)
d.line((0, 0, W, 0), fill=180, width=6); d.line((0, 0, 0, H), fill=175, width=6)
d.line((0, H - 3, W, H - 3), fill=60, width=6); d.line((W - 3, 0, W - 3, H), fill=60, width=6)
metal = Image.new("L", (W, H), 0)                    # where iron replaces wood
m = ImageDraw.Draw(metal)


def stud(x, y, r=13):
    m.ellipse((x - r, y - r, x + r, y + r), fill=255)
    d.ellipse((x - r, y - r, x + r, y + r), fill=110)
    d.ellipse((x - r * 0.6, y - r * 0.7, x, y - r * 0.1), fill=200)


mode = sys.argv[2] if len(sys.argv) > 2 else ""
if mode == "plain":                                  # ROOM30E0's: no studs, a small latch on the left
    lx, ly = W - B - 60, H * 0.5
    m.rectangle((lx - 22, ly - 60, lx + 22, ly + 60), fill=200)
    d.rectangle((lx - 22, ly - 60, lx + 22, ly + 60), fill=120)
    d.line((lx - 22, ly - 60, lx - 22, ly + 60), fill=175, width=4)
    stud(lx, ly, 10)
else:
    for x in np.linspace(B / 2, W - B / 2, 9):
        stud(x, B / 2); stud(x, H - B / 2)
    for y in np.linspace(B / 2, H - B / 2, 17)[1:-1]:
        stud(B / 2, y); stud(W - B / 2, y)
    lx, ly = W - B - 30, H * 0.52                    # latch plate and ring
    m.rectangle((lx - 32, ly - 150, lx + 32, ly + 150), fill=200)
    d.rectangle((lx - 32, ly - 150, lx + 32, ly + 150), fill=120)
    d.line((lx - 32, ly - 150, lx - 32, ly + 150), fill=175, width=5)
    d.line((lx + 32, ly - 150, lx + 32, ly + 150), fill=70, width=5)
    m.ellipse((lx - 90, ly - 20, lx + 10, ly + 60), outline=200, width=12)
    d.ellipse((lx - 90, ly - 20, lx + 10, ly + 60), outline=165, width=12)
    for y in (ly - 120, ly + 120):
        stud(lx, y, 9)
s = np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128
iron = np.asarray(metal.filter(ImageFilter.GaussianBlur(1)), np.float32)[..., None] / 255
base = img * (1 - iron) + np.array([0.30, 0.22, 0.14], np.float32) * iron
leaf = Image.fromarray((np.clip(base * s, 0, 1) * 255).astype(np.uint8))
if mode == "double":     # two leaves, latches meeting at the middle
    pair = Image.new("RGB", (2 * W, H))
    pair.paste(leaf, (0, 0))
    pair.paste(leaf.transpose(Image.FLIP_LEFT_RIGHT), (W, 0))
    leaf = pair
leaf.save(out)
print(out, *leaf.size)
