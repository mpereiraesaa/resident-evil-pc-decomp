"""room5150.py LIBDIR : ROOM5150's (the heliport lift's) pieces, drawn after the
USA original's camera 0 (the room has no HD art):
gh-slats-5150: the floor grate: pale steel slats running east-west seen from
  above in cam 0, two cross bars, dark gaps.
gh-hazard-5150: the small yellow-and-black striped plate on the cage's north
  mesh, a pale label in the middle (unreadable in the original, no word)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

lib = Path(sys.argv[1])
im = Image.new("RGB", (1024, 1024), (24, 22, 20))
d = ImageDraw.Draw(im)
for k in range(22):                                   # slats across, a gap between
    y = 12 + k * 46
    d.rectangle((0, y, 1023, y + 30), fill=(178, 172, 158))
    d.rectangle((0, y, 1023, y + 6), fill=(214, 208, 192))
for x in (330, 680):                                  # two cross bars
    d.rectangle((x, 0, x + 26, 1023), fill=(150, 146, 134))
a = np.asarray(im.filter(ImageFilter.GaussianBlur(1.0)), np.float32)
a *= 1 + np.random.default_rng(5150).normal(0, 0.04, a.shape[:2])[..., None]
Image.fromarray(np.clip(a * 0.62, 0, 255).astype(np.uint8)).save(lib / "gh-slats-5150.png")   # rows run along the rug's x (east-west)

im = Image.new("RGB", (600, 400), (24, 20, 14))
d = ImageDraw.Draw(im)
for i in range(-6, 12):
    x = i * 80
    d.polygon([(x, 0), (x + 40, 0), (x + 40 + 400, 400), (x + 400, 400)], fill=(212, 168, 38))
d.rectangle((120, 120, 480, 280), fill=(210, 206, 192), outline=(30, 28, 24), width=8)
a = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2)), np.float32)
Image.fromarray(np.clip(a * 0.62, 0, 255).astype(np.uint8)).save(lib / "gh-hazard-5150.png")
print("gh-slats-5150 gh-hazard-5150")
