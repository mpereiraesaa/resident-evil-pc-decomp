"""room40c0.py LIBDIR : ROOM40C0's pictures. gh-plate-003 (1024 x 410): the
room plate over door 003 (HD art cam 7), dark brown with a thin brass
border and "003" in pale serif figures, as gh-plate-002. gh-double-40c0
(2048 x 2048): the west double door (cams 0, 1, 4), two dark walnut
four-panel leaves (door-walnut-4p-v4-dark) side by side, a dark meeting
stile between them and a brass knob either side of it."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

lib = Path(sys.argv[1])
W, H = 1024, 410
plate = Image.new("RGB", (W, H), (46, 30, 20))
p = ImageDraw.Draw(plate)
p.rectangle((14, 14, W - 14, H - 14), outline=(150, 118, 60), width=14)
font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 230)
box = p.textbbox((0, 0), "003", font=font)
p.text(((W - (box[2] - box[0])) / 2 - box[0], (H - (box[3] - box[1])) / 2 - box[1]), "003", font=font, fill=(222, 214, 196))
plate.filter(ImageFilter.GaussianBlur(1)).save(lib / "gh-plate-003.png")

leaf = Image.open(lib / "door-walnut-4p-v4-dark.png").convert("RGB").resize((1024, 2048))
door = Image.new("RGB", (2048, 2048))
door.paste(leaf, (0, 0))
door.paste(leaf.transpose(Image.FLIP_LEFT_RIGHT), (1024, 0))
d = ImageDraw.Draw(door)
d.rectangle((1012, 0, 1036, 2048), fill=(24, 14, 10))
for x in (940, 1108):
    d.ellipse((x - 26, 1060 - 26, x + 26, 1060 + 26), fill=(170, 136, 70))
    d.ellipse((x - 12, 1060 - 18, x + 4, 1060 - 4), fill=(226, 196, 120))
door.save(lib / "gh-double-40c0.png")
print("gh-plate-003 gh-double-40c0")
