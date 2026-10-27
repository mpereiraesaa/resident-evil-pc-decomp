"""room5140.py LIBDIR : ROOM5140's (the main lab entry's) one-of-a-kind pictures,
rectified from the HD art (reference only for the room's own pieces):
gh-liftgate-5140: the XDR B4 lift gate in the east wall (x 13950, z 11550-8450,
  to -3950; cam 0 sees it square on): X-braced frame over the mesh.
gh-door-5140: the double door at the south end of the leg (z 1926,
  x 5170-2050, to -3550; cams 2, 4): two windows, the angled panel.
gh-b4-5140: the B.4 stencil on the corridor's south wall (z 7632; cam 0), lit
  like the wall (art_light), over x 12800-9600 and -3200..-200 so its edges
  fall on the wall's panel seams (every 1600) and the skirting, in the wall's grey.
gh-louvre-5140: the louvred vents high on the walls, drawn.
gh-mat-5140: the red biohazard mat before the double door, drawn."""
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
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5140.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC514{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC514{ci:X}.webp").exists()}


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





surface(0, 13950, 11550, 8450, -3950, 0, [0], 1024, 70).save(lib / "gh-liftgate-5140.png")
surface(2, 1926, 5170, 2050, -3550, 0, [2, 4], 1024, 55).save(lib / "gh-door-5140.png")
# The stencil carries the wall itself: the wall's built texture (qa-all, the
# exemplar's lab-wall with its gain, contrast and panel grout) sampled at the
# wall's own UVs (u = x / 3200, v = 1 + y / 3200), and only the art's pale
# letters painted over it, so no square shows round it (cf. stencil5010.py).
from scipy import ndimage
X0, X1, Y0, Y1 = 12800, 9600, -3200, -200       # left (west, larger x on a south wall seen from the north) .. right
art = np.asarray(surface(2, 7632, X0, X1, Y0, Y1, [0], 1024, 70), np.float32)
H, W = art.shape[:2]
lum = art.mean(2)
bg = ndimage.gaussian_filter(lum, 220)              # the wall's broad shading, far wider than a stroke
ink = ndimage.gaussian_filter(np.clip((lum - bg * 1.35) / (bg * 0.5), 0, 1), 1.2)
wall = np.asarray(Image.open(B / "qa-all/mods/Stage5/room5140-concrete.png").convert("RGB"), np.float32)
n = wall.shape[0]
x = X0 + (X1 - X0) * (np.arange(W) + 0.5) / W
y = Y0 + (Y1 - Y0) * (np.arange(H) + 0.5) / H
cols = ((x / 3200) % 1 * n).astype(int) % n
rows = ((-y / 3200) % 1 * n).astype(int) % n
base = wall[rows[:, None], cols[None, :]]
paint = np.array([150, 150, 146], np.float32) * (0.8 + 0.2 * base.mean(-1, keepdims=True) / base.mean())
b4 = base * (1 - ink[..., None]) + paint * ink[..., None]
Image.fromarray(np.clip(b4, 0, 255).astype(np.uint8)).save(lib / "gh-b4-5140.png")

im = Image.new("RGB", (1200, 500), (96, 98, 102))                 # louvre: steel frame, dark slats
d = ImageDraw.Draw(im)
d.rectangle((0, 0, 1199, 499), outline=(52, 54, 58), width=18)
for k in range(9):
    y = 40 + k * 48
    d.rectangle((40, y, 1160, y + 30), fill=(30, 31, 34))
    d.rectangle((40, y, 1160, y + 8), fill=(132, 134, 138))
a = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2)), np.float32) * 0.62
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(lib / "gh-louvre-5140.png")

im = Image.new("RGB", (1024, 720), (122, 22, 20))                   # mat: dark red rubber, black biohazard sign
d = ImageDraw.Draw(im)
d.rectangle((0, 0, 1023, 719), outline=(70, 14, 12), width=24)
cx, cy, R = 512, 370, 230
for k in range(3):
    a_ = math.radians(90 + k * 120)
    x, y = cx + R * 0.45 * math.cos(a_), cy - R * 0.45 * math.sin(a_)
    d.ellipse((x - R * 0.55, y - R * 0.55, x + R * 0.55, y + R * 0.55), outline=(18, 10, 10), width=26)
d.ellipse((cx - R * 0.22, cy - R * 0.22, cx + R * 0.22, cy + R * 0.22), outline=(18, 10, 10), width=22)
d.ellipse((cx - R * 0.95, cy - R * 0.95, cx + R * 0.95, cy + R * 0.95), outline=(18, 10, 10), width=16)
a = np.asarray(im.filter(ImageFilter.GaussianBlur(2)), np.float32)
a *= 1 + np.random.default_rng(5140).normal(0, 0.05, a.shape[:2])[..., None]
Image.fromarray(np.clip(a * 0.62, 0, 255).astype(np.uint8)).save(lib / "gh-mat-5140.png")
print("gh-liftgate-5140 gh-door-5140 gh-b4-5140 gh-louvre-5140 gh-mat-5140")
