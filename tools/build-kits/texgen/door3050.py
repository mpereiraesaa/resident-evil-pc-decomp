"""door3050.py OUT : ROOM3050's shed door (cam 1): a double door of brown
vertical boards, each leaf framed by stiles and rails with an X brace
across its lower and upper halves, a dark seam between the leaves. The
picture (2048 x 2048, the door's full width and height) is the library's
golden-walnut grain darkened, boards ruled in, the frame and braces lit
from the top left."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
LIB = Path(__file__).resolve().parent / "library"
W = H = 2048
wood = Image.open(LIB / "golden-walnut.png").convert("RGB").resize((W, H))
a = np.asarray(wood, np.float32) / 255 * 0.62
shade = Image.new("L", (W, H), 128)
d = ImageDraw.Draw(shade)
for x in range(0, W, W // 12):                       # board joints
    d.line((x, 0, x, H), fill=60, width=6)
F = 120                                              # stile/rail width


def bar(p, q, width):
    """A raised bar from p to q: a lit top edge and a shadowed lower one."""
    (x0, y0), (x1, y1) = p, q
    n = np.array([-(y1 - y0), x1 - x0], float)
    n /= np.linalg.norm(n)
    h = width / 2
    poly = [(x0 + n[0] * h, y0 + n[1] * h), (x1 + n[0] * h, y1 + n[1] * h),
            (x1 - n[0] * h, y1 - n[1] * h), (x0 - n[0] * h, y0 - n[1] * h)]
    d.polygon(poly, fill=150)
    d.line([poly[0], poly[1]], fill=185, width=8)
    d.line([poly[3], poly[2]], fill=80, width=10)


for x0, x1 in ((0, W // 2), (W // 2, W)):
    mid = H * 0.52
    for y in (F / 2, mid, H - F / 2):                 # rails
        bar((x0, y), (x1, y), F)
    for x in (x0 + F / 2, x1 - F / 2):                # stiles
        bar((x, 0), (x, H), F)
    for (ya, yb) in ((F, mid - F / 2), (mid + F / 2, H - F)):   # X braces
        bar((x0 + F, ya), (x1 - F, yb), F * 0.8)
        bar((x1 - F, ya), (x0 + F, yb), F * 0.8)
d.rectangle((W / 2 - 6, 0, W / 2 + 6, H), fill=30)    # the seam
s = np.asarray(shade.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 128
img = np.clip(a * s, 0, 1)
Image.fromarray((img * 255).astype(np.uint8)).save(out)
print(out, W, H)
