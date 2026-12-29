"""room50b0.py LIBDIR : ROOM50B0's (the cell entry's) one-of-a-kind pictures,
from the HD art (reference only for the room's own pieces):
gh-celldoor-50b0: the heavy cell door on the passage's south wall (z 14700,
  x 11300-9600, to -3300), from the close-up cam 3 (cam 2 below its frame):
  the barred window in its bevelled panel, keypad and handle.
gh-gate-50b0: the X-braced iron double gate on the west leg's east wall
  (x 6300, z 2300-4600, to -3200; cams 0, 1).
gh-plate-50b0: the sign plate beside the door, drawn: the HD pack's says
  ADVERTENCIA and the USA original's is unreadable, so lines, no words."""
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
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM50B0.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC50B{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC50B{ci:X}.webp").exists()}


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





surface(2, 14700, 11300, 9600, -3300, 0, [3, 2], 1024, 60).save(lib / "gh-celldoor-50b0.png")
surface(0, 6300, 2300, 4600, -3200, 0, [0, 1], 1024, 45).save(lib / "gh-gate-50b0.png")
im = Image.new("RGB", (500, 400), (40, 40, 42))
d = ImageDraw.Draw(im)
d.rectangle((40, 40, 460, 360), fill=(206, 206, 200), outline=(20, 20, 20), width=6)
d.rectangle((60, 60, 440, 110), fill=(30, 30, 30))
for k in range(5):
    y = 140 + k * 42
    d.rectangle((70, y, 70 + (360 if k % 2 == 0 else 300), y + 14), fill=(60, 60, 58))
a = np.asarray(im.filter(ImageFilter.GaussianBlur(1.0)), np.float32) * 0.62
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(lib / "gh-plate-50b0.png")
print("gh-celldoor-50b0 gh-gate-50b0 gh-plate-50b0")
