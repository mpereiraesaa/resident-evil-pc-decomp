"""cabinet5130.py LIBDIR : lab-cabinet-reel and lab-cabinet-low, ROOM5130's
(the main lab's) banks of computer cabinets, drawn after HD cams 1, 3, 4
(reference only): pale grey-white enamel modules side by side, each with a
header strip and small dark display, a tape window with two reels, a key
strip, two lower doors and a vented foot. One module per tile across
(1300 units), the tile's height is the cabinet's (lab-cabinet-reel 2600,
lab-cabinet-low 1800: the north bay's shorter units). Library wall textures
are stored upside down (OBJ v=0 at the bottom): drawn upright, flipped."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

lib = Path(sys.argv[1])
rng = np.random.default_rng(5130)
PAINT, EDGE, DARK, STEEL = (206, 210, 206), (92, 96, 96), (26, 28, 30), (150, 156, 158)


def reel(d, cx, cy, r):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(70, 74, 76), outline=(30, 32, 34), width=6)
    d.ellipse((cx - r * 0.82, cy - r * 0.82, cx + r * 0.82, cy + r * 0.82), fill=(118, 112, 96))
    d.ellipse((cx - r * 0.30, cy - r * 0.30, cx + r * 0.30, cy + r * 0.30), fill=(176, 178, 176))
    for k in range(3):
        a = k * 2 * np.pi / 3
        d.ellipse((cx + r * 0.55 * np.cos(a) - r * 0.13, cy + r * 0.55 * np.sin(a) - r * 0.13,
                   cx + r * 0.55 * np.cos(a) + r * 0.13, cy + r * 0.55 * np.sin(a) + r * 0.13), fill=(40, 40, 40))


def module(W, H, reels=True):
    im = Image.new("RGB", (W, H), PAINT)
    d = ImageDraw.Draw(im)
    m = int(W * 0.04)
    d.rectangle((0, 0, W - 1, H - 1), outline=EDGE, width=m // 2)
    d.rectangle((m // 2, 0, m, H), fill=(170, 174, 172))                      # the seam to the next module
    y = int(H * 0.03)
    hh = int(H * 0.08)                                                          # header and its display
    d.rectangle((m * 2, y, W - m * 2, y + hh), fill=(186, 190, 188), outline=EDGE, width=4)
    d.rectangle((W * 0.55, y + hh * 0.25, W * 0.85, y + hh * 0.75), fill=DARK)
    for k in range(4):
        x = W * 0.12 + k * W * 0.07
        d.ellipse((x, y + hh * 0.35, x + W * 0.035, y + hh * 0.35 + W * 0.035), fill=(90, 200, 120) if k % 2 else (230, 140, 60))
    y += hh + m
    if reels:                                                                   # the tape window
        wh = int(H * 0.30)
        d.rectangle((m * 2, y, W - m * 2, y + wh), fill=(40, 44, 46), outline=EDGE, width=6)
        r = min(wh * 0.36, W * 0.2)
        reel(d, W * 0.3, y + wh * 0.5, r)
        reel(d, W * 0.7, y + wh * 0.5, r)
        d.rectangle((W * 0.3, y + wh * 0.84, W * 0.7, y + wh * 0.88), fill=(80, 70, 52))   # the tape
        y += wh + m
    kh = int(H * 0.07)                                                          # key strip
    d.rectangle((m * 2, y, W - m * 2, y + kh), fill=(120, 124, 124), outline=EDGE, width=4)
    for r_ in range(2):
        for c in range(10):
            x = W * 0.1 + c * W * 0.08
            yy = y + kh * 0.15 + r_ * kh * 0.42
            d.rectangle((x, yy, x + W * 0.055, yy + kh * 0.3), fill=(214, 216, 214) if (c + r_) % 3 else (60, 62, 64))
    y += kh + m
    foot = int(H * 0.1)
    for x0, x1 in ((m * 2, W / 2 - m / 2), (W / 2 + m / 2, W - m * 2)):    # two doors
        d.rectangle((x0, y, x1, H - foot - m), outline=EDGE, width=4)
        d.rectangle((x1 - W * 0.06, (y + H - foot) / 2 - H * 0.02, x1 - W * 0.04, (y + H - foot) / 2 + H * 0.02), fill=STEEL)
    for k in range(7):                                                          # vented foot
        yy = H - foot + k * foot / 7
        d.rectangle((m * 2, yy, W - m * 2, yy + foot / 14), fill=(60, 62, 64))
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2)), np.float32)
    a *= 1 + rng.normal(0, 0.02, a.shape[:2])[..., None]                       # enamel grain
    yy = np.linspace(0, 1, H)[:, None, None]
    a *= 0.92 + 0.08 * (1 - yy)                                                 # grime towards the floor
    return a


for name, w, h, reels in (("lab-cabinet-reel", 1024, 2048, True), ("lab-cabinet-low", 1024, 1418, False)):
    a = module(w, h, reels)
    Image.fromarray(np.clip(a[::-1], 0, 255).astype(np.uint8)).save(lib / f"{name}.png")
    print(name, a.reshape(-1, 3).mean(0).round(1))
