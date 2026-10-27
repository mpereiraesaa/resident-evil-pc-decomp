"""frieze70c0.py OUT : ROOM70C0's ceiling border (cams 0, 2): a band of pale
grey running scrolls in low relief on a darker grey-brown ground, a wave stem
throwing a spiral into each bay alternately up and down, small leaves at the
joins, and two moulded edges. For tile [3200, 800]: 4096 x 1024 px, four
scroll bays per repeat, the band's length along the width. Wraps across."""
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(7013)
W, H = 4096, 1024
S = 2                                          # drawn at 2x
mw, mh = W * S, H * S
mask = Image.new("L", (mw, mh), 0)
d = ImageDraw.Draw(mask)
edge = int(0.13 * mh)                          # each moulded edge band
mid, amp = mh / 2, 0.14 * mh
bays = 4
bay = mw / bays


def stroke(pts, w0, w1=None):
    """A brush line tapering from width w0 to w1 (stamped discs)."""
    w1 = w0 if w1 is None else w1
    n = len(pts)
    for k, (x, y) in enumerate(pts):
        r = (w0 + (w1 - w0) * k / max(n - 1, 1)) / 2
        d.ellipse([x - r, y - r, x + r, y + r], fill=255)


stem = [(x, mid + amp * math.sin(2 * math.pi * x / bay)) for x in np.linspace(-bay, mw + bay, 4000)]
stroke(stem, 80)
for k in range(-1, bays + 1):
    for half in (0, 1):                        # one spiral per half bay, up then down
        up = -1 if half == 0 else 1
        x0 = (k + 0.25 + 0.5 * half) * bay     # where the stem crests
        cx, cy = x0 + 0.17 * bay, mid + up * 0.07 * mh
        pts = []
        for t in np.linspace(0, 1, 1200):       # leaves the stem and winds in
            a = math.pi * (1.0 if up < 0 else 1.0) + (-up) * t * 3.0 * math.pi
            r = 0.27 * mh * (1 - 0.85 * t)
            pts.append((cx + r * math.cos(a) * 1.15, cy + r * math.sin(a)))
        stroke(pts, 70, 26)
        d.ellipse([cx - 32, cy - 32, cx + 32, cy + 32], fill=255)   # its boss
        for j in range(3):                     # an acanthus leaf where the spiral springs
            a = (j - 1) * 0.55 + (math.pi / 2 if up < 0 else -math.pi / 2)
            lx, ly = x0 - 0.06 * bay, mid + up * amp * 0.9
            L, B = 0.20 * mh, 0.07 * mh
            tip = (lx + L * math.cos(a), ly + L * math.sin(a))
            d.polygon([(lx, ly), (lx + B * math.cos(a + 0.9), ly + B * math.sin(a + 0.9)), tip,
                       (lx + B * math.cos(a - 0.9), ly + B * math.sin(a - 0.9))], fill=255)
for y0 in (edge, mh - edge):                   # the beads along both edges
    for x in np.arange(0, mw, 0.055 * mh):
        r = 0.022 * mh
        d.ellipse([x - r, y0 - (0.045 * mh if y0 == edge else -0.045 * mh) - r,
                   x + r, y0 - (0.045 * mh if y0 == edge else -0.045 * mh) + r], fill=255)
mask = mask.filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.LANCZOS)
m = np.asarray(mask, np.float32) / 255
# The band: ground, the scrolls in relief (lit from above), moulded edges.
ground = np.array([88, 80, 72], np.float32)
pale = np.array([176, 168, 156], np.float32)
img = ground * (1 - m[..., None]) + pale * m[..., None]
height = ndimage.gaussian_filter(m, 3, mode="wrap")
shade = np.roll(height, 4, axis=0) - np.roll(height, -4, axis=0)
img *= (1 + 0.9 * shade)[..., None]
y = np.arange(H)[:, None]
e = H * 0.13 / S * S
for y0, sgn in ((0, 1), (H, -1)):              # each edge: a light fillet, a dark step, a rounded roll
    dist = np.abs(y - y0)
    band = dist < e * 0.55
    roll = 0.75 + 0.35 * np.cos(np.clip(dist / (e * 0.55), 0, 1) * math.pi / 2) ** 2
    img = np.where(band[..., None], np.array([150, 142, 130], np.float32) * roll[..., None], img)
    step = (dist >= e * 0.55) & (dist < e * 0.62)
    img = np.where(step[..., None], np.array([46, 40, 36], np.float32), img)
grime = ndimage.gaussian_filter(rng.standard_normal((H, W)), 40, mode="wrap")
grain = ndimage.gaussian_filter(rng.standard_normal((H, W)), 1.0, mode="wrap")
img *= (1 + 0.08 * grime / grime.std() + 0.04 * grain)[..., None]
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
