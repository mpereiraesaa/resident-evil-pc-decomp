"""sign40e0.py LIBDIR : ROOM40E0's two wall details beside the north door (cam 2).
gh-sign-40e0 (1024 x 704): the weapons-room plaque right of the door. The USA
  original shows a red frame round a white panel and no words; the HD art adds
  a cartridge icon (kept, lying along the panel) and Spanish lettering (left
  out, as the USA original has none).
gh-panel-40e0 (896 x 1024): the small wall panel left of the door, a pale
  steel frame round a dark glass inset (HD art; a grey box in the original)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

lib = Path(sys.argv[1])
rng = np.random.default_rng(40140)


def grime(h, w, sigma, amount):
    n = ndimage.gaussian_filter(rng.standard_normal((h, w)), sigma)
    return 1 + amount * n / n.std()


# --- the plaque -------------------------------------------------------------
W, H = 1024, 704
red, white = (150, 26, 22), (226, 222, 212)
sign = Image.new("RGB", (W, H), red)
d = ImageDraw.Draw(sign)
b = 92                                             # the red frame's band
d.rounded_rectangle((b, b, W - b, H - b), 18, fill=white)
# a cartridge lying along the panel: rim, case, neck, round nose
cy, x0 = H // 2, 250
d.rectangle((x0, cy - 92, x0 + 34, cy + 92), fill=red)            # rim
d.rectangle((x0 + 46, cy - 80, x0 + 330, cy + 80), fill=red)      # case
d.polygon([(x0 + 330, cy - 80), (x0 + 380, cy - 64), (x0 + 380, cy + 64), (x0 + 330, cy + 80)], fill=red)
d.pieslice((x0 + 300, cy - 64, x0 + 540, cy + 64), 270, 90, fill=red)   # bullet nose
d.rectangle((x0 + 380, cy - 64, x0 + 420, cy + 64), fill=red)
d.line((x0 + 380, cy - 66, x0 + 380, cy + 66), fill=white, width=8)   # case mouth line
a = np.asarray(sign.filter(ImageFilter.GaussianBlur(1.2)), np.float32)
a *= grime(H, W, 40, 0.035)[..., None]
yy = np.mgrid[0:H, 0:W][0] / H
a *= (1 - 0.10 * yy ** 2)[..., None]               # dust settles toward the foot
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(lib / "gh-sign-40e0.png")

# --- the panel --------------------------------------------------------------
W, H = 896, 1024
steel = np.full((H, W, 3), (158, 160, 158), np.float32)
steel *= grime(H, W, 25, 0.03)[..., None]
panel = Image.fromarray(np.clip(steel, 0, 255).astype(np.uint8))
d = ImageDraw.Draw(panel)
m = 120
d.rectangle((m - 10, m - 10, W - m + 10, H - m + 10), fill=(96, 98, 98))    # bevel shadow
d.rectangle((m, m, W - m, H - m), fill=(40, 44, 46))                        # dark glass
g = np.asarray(panel, np.float32)
yy, xx = np.mgrid[0:H, 0:W]
inset = (xx > m) & (xx < W - m) & (yy > m) & (yy < H - m)
sheen = np.clip(1 - np.abs((xx - yy * 0.55) - 260) / 140, 0, 1) * 34      # a soft diagonal reflection
g[inset] += sheen[inset][:, None]
for sx, sy in ((50, 50), (W - 50, 50), (50, H - 50), (W - 50, H - 50)):   # four screws
    r2 = (xx - sx) ** 2 + (yy - sy) ** 2
    g[r2 < 18 ** 2] *= 0.62
    g[r2 < 9 ** 2] *= 1.25
Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0)).save(lib / "gh-panel-40e0.png")
print("gh-sign-40e0 gh-panel-40e0")
