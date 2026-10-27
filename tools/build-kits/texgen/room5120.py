"""room5120.py LIBDIR : ROOM5120's (the cell's) one-of-a-kind pictures,
rectified from the HD art (reference only for the room's own pieces).
gh-door-5120: the pale steel cell door in the north wall (z 10836,
  x 6250-4830, to -3570; the handle bar beside it is modelled; cam 2 sees it nearly whole, cam 0 behind it):
  the barred window, the angled panel, the food slot.
gh-callbox-5120: the call box beside it (x 4290-3860, -2650..-2200), drawn:
  cam 2 sees it 60 pixels wide, too small to rectify."""
import math
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5120.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC512{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC512{ci:X}.webp").exists()}


def surface(axis, line, u0, u1, y0, y1, order, W, level):
    H = max(1, round(W * abs(y1 - y0) / abs(u1 - u0)))
    U, Y = np.meshgrid(np.linspace(u0, u1, W), np.linspace(y0, y1, H))
    P = np.stack([np.full_like(U, line), Y, U], -1) if axis == 0 else np.stack([U, Y, np.full_like(U, line)], -1)
    out, have = np.zeros((H, W, 3), np.float32), np.zeros((H, W), bool)
    for ci in order:
        c = cams[ci]
        basis, o = camera_basis(c), np.array(c["origin"], float)
        q = (P - o) @ basis.T
        u = (q[..., 0] / q[..., 2] * c["fov"] + 160) * 4 - 0.5
        v = (q[..., 1] / q[..., 2] * c["fov"] + 120) * 4 - 0.5
        ok = (q[..., 2] > 0) & (u >= 0) & (u < 1278) & (v >= 0) & (v < 958) & ~have
        u0_, v0_ = np.floor(u[ok]).astype(int), np.floor(v[ok]).astype(int)
        fu, fv = (u[ok] - u0_)[:, None], (v[ok] - v0_)[:, None]
        a = arts[ci]
        out[ok] = ((a[v0_, u0_] * (1 - fu) + a[v0_, u0_ + 1] * fu) * (1 - fv)
                   + (a[v0_ + 1, u0_] * (1 - fu) + a[v0_ + 1, u0_ + 1] * fu) * fv)
        have |= ok
    out *= level / max(out[have].mean(), 1)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2))





surface(2, 10836, 6250, 4830, -3570, 0, [2, 0], 1024, 120).save(lib / "gh-door-5120.png")
im = Image.new("RGB", (430, 450), (176, 172, 158))
d = ImageDraw.Draw(im)
d.rectangle((0, 0, 429, 449), outline=(70, 68, 62), width=10)
d.rectangle((60, 60, 370, 200), fill=(40, 40, 38))                       # speaker grille
for y in range(75, 195, 20):
    d.rectangle((75, y, 355, y + 8), fill=(120, 118, 110))
d.rectangle((150, 270, 280, 330), fill=(70, 68, 62))                      # the call button
d.rectangle((165, 282, 265, 318), fill=(196, 60, 44))
a = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2)), np.float32) * 0.62   # pictures render ~1.4x
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(lib / "gh-callbox-5120.png")
print("gh-door-5120 gh-callbox-5120")
