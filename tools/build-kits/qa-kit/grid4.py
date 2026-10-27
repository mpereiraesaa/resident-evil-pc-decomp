"""grid4.py OUT FRAME... : up to 4 frames in a 2x2 grid at full size, each labelled."""
import sys
from PIL import Image, ImageDraw
out, frames = sys.argv[1], sys.argv[2:6]
ims = [Image.open(f).convert("RGB") for f in frames]
w, h = ims[0].size
g = Image.new("RGB", (w * 2, h * ((len(ims) + 1) // 2)))
for i, (im, f) in enumerate(zip(ims, frames)):
    g.paste(im, ((i % 2) * w, (i // 2) * h))
    ImageDraw.Draw(g).text(((i % 2) * w + 6, (i // 2) * h + 4), f.split("/")[-1], fill=(255, 255, 0))
g.save(out)
