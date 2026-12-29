"""room5100.py LIBDIR : ROOM5100's one-of-a-kind pictures.
gh-warning-5100: the hazard board on block 5's south face (x 11000-11700,
  -1300..-850), drawn in the USA original's wording and layout (original cams
  0, 1, 5: WARNING on a white rounded plate, the Umbrella mark and name below
  it, on yellow and black stripes); the HD pack's says ADVERTENCIA and a rail
  crosses it in every view.
gh-door-5100: the door at the east leg's north end (z 17172, x 21400-22700,
  to -3300; cam 0)."""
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
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5100.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC510{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC510{ci:X}.webp").exists()}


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


def warning(W=1024, H=658):
    k = 2
    w, h = W * k, H * k
    im = Image.new("RGB", (w, h), (24, 20, 14))
    d = ImageDraw.Draw(im)
    s = h * 0.22
    for i in range(-12, 24):                                   # yellow and black diagonal bands
        x = i * s * 1.25
        d.polygon([(x, 0), (x + s * 0.62, 0), (x + s * 0.62 - h, h), (x - h, h)], fill=(212, 168, 38))
    px0, py0, px1, py1 = 0.10 * w, 0.14 * h, 0.90 * w, 0.58 * h
    d.rounded_rectangle((px0, py0, px1, py1), radius=0.06 * h, fill=(218, 214, 200), outline=(30, 28, 24), width=9 * k)
    d.rounded_rectangle((px0 + 22 * k, py0 + 22 * k, px1 - 22 * k, py1 - 22 * k), radius=0.04 * h, outline=(30, 28, 24), width=5 * k)
    f = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-CondensedBold.ttf", int((py1 - py0) * 0.62 / 0.714))
    t = "WARNING"
    bx = d.textbbox((0, 0), t, font=f)
    if bx[2] - bx[0] > (px1 - px0) * 0.84:
        f = ImageFont.truetype(f.path, int(f.size * (px1 - px0) * 0.84 / (bx[2] - bx[0])))
        bx = d.textbbox((0, 0), t, font=f)
    d.text(((px0 + px1) / 2 - (bx[0] + bx[2]) / 2, (py0 + py1) / 2 - (bx[1] + bx[3]) / 2), t, font=f, fill=(28, 26, 22))
    # the Umbrella mark: eight alternating red and white segments, and the name
    cx, cy, r = 0.20 * w, 0.78 * h, 0.13 * h
    d.ellipse((cx - r - 4 * k, cy - r - 4 * k, cx + r + 4 * k, cy + r + 4 * k), fill=(30, 28, 24))
    for i in range(8):
        a0, a1 = i * 45 - 22.5, i * 45 + 22.5
        pts = [(cx, cy)] + [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
                            for a in np.linspace(a0, a1, 6)]
        d.polygon(pts, fill=(196, 30, 26) if i % 2 == 0 else (226, 222, 210))
    fs = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", int(0.15 * h))
    d.text((cx + r + 20 * k, cy - 0.10 * h), "Umbrella", font=fs, fill=(176, 34, 28))
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(k * 0.7)).resize((W, H), Image.LANCZOS), np.float32)
    g = np.random.default_rng(5100)
    from scipy import ndimage
    n = ndimage.gaussian_filter(g.standard_normal((H, W)), 20)
    a *= np.clip(1 + 0.06 * n / n.std(), 0.8, 1.15)[..., None] * 0.62    # worn; pictures render ~1.4x, the room is dim
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


warning().save(lib / "gh-warning-5100.png")
surface(2, 17172, 21400, 22700, -3300, 0, [0], 1024, 80).save(lib / "gh-door-5100.png")
print("gh-warning-5100 gh-door-5100")
