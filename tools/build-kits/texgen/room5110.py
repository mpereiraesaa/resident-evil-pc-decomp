"""room5110.py LIBDIR : ROOM5110's one-of-a-kind pictures.
gh-door-5110: the double door in the north wall (z 16254, x 14300-11300, to
  -3600; cam 5), its two green lamps above it modelled. Cam 5 sees it small,
  half hidden and at a slant, so it is the same X-braced door as ROOM5080's
  west one (gh-door-5080-w, from that room's near-frontal cam 3): its lit
  upper half, mirrored below the latch (that view's lower half falls to
  black), at cam 5's level and half its tint.
gh-rack-5110: the front of the tall equipment rack on the south wall
  (collision block 6, its face at z 2700, x 5800-8244, -3400..0), drawn
  after cam 3's near view (no camera sees the face square on): copper-brown
  enamel, a lit pale screen in a grey bezel, a row of small lit indicators,
  a slot band, panel doors and a louvred foot.
gh-stand-5110-w: the second striped stand, at the plinth's west end (x
  5770-6370, z 8600, -1380..-400, facing north; cam 1): stripes round a pale
  label with four dark marks, unreadable in the original, so no word.
gh-warnstand-5110: the striped WARNING stand on the generator plinth (x
  18900-19570, -1360..-370, facing north; cam 4: the same word in the USA
  original; the HD pack's cam 5 view of it says ...ENCIA), drawn."""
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
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5110.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC511{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC511{ci:X}.webp").exists()}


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




def warn_stand(W=700, H=1034):
    k = 2
    w, h = W * k, H * k
    im = Image.new("RGB", (w, h), (24, 20, 14))
    d = ImageDraw.Draw(im)
    s_ = w * 0.34
    for i in range(-6, 16):
        y = i * s_ * 1.25
        d.polygon([(0, y), (0, y + s_ * 0.62), (w, y + s_ * 0.62 - w), (w, y - w)], fill=(212, 168, 38))
    px0, py0, px1, py1 = 0.04 * w, 0.30 * h, 0.96 * w, 0.62 * h
    d.rectangle((px0, py0, px1, py1), fill=(214, 210, 196), outline=(30, 28, 24), width=6 * k)
    f = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-CondensedBold.ttf", 400)
    t = "WARNING"
    bx = d.textbbox((0, 0), t, font=f)
    f = ImageFont.truetype(f.path, int(400 * (px1 - px0) * 0.86 / (bx[2] - bx[0])))
    bx = d.textbbox((0, 0), t, font=f)
    d.text(((px0 + px1) / 2 - (bx[0] + bx[2]) / 2, (py0 + py1) / 2 - (bx[1] + bx[3]) / 2), t, font=f, fill=(28, 26, 22))
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(k * 0.7)).resize((W, H), Image.LANCZOS), np.float32)
    return Image.fromarray(np.clip(a * 0.62, 0, 255).astype(np.uint8))   # pictures render ~1.4x; a dim room


warn_stand().save(lib / "gh-warnstand-5110.png")
def stand_plain(W=600, H=1000):
    k = 2
    w, h = W * k, H * k
    im = Image.new("RGB", (w, h), (24, 20, 14))
    d = ImageDraw.Draw(im)
    s_ = w * 0.34
    for i in range(-6, 16):
        y = i * s_ * 1.25
        d.polygon([(0, y), (0, y + s_ * 0.62), (w, y + s_ * 0.62 - w), (w, y - w)], fill=(212, 168, 38))
    px0, py0, px1, py1 = 0.10 * w, 0.40 * h, 0.90 * w, 0.58 * h
    d.rectangle((px0, py0, px1, py1), fill=(214, 210, 196), outline=(30, 28, 24), width=6 * k)
    for i in range(4):                                   # the four dark marks
        x0 = px0 + (px1 - px0) * (0.12 + 0.20 * i)
        d.rectangle((x0, py0 + (py1 - py0) * 0.30, x0 + (px1 - px0) * 0.12, py0 + (py1 - py0) * 0.70), fill=(34, 32, 28))
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(k * 0.7)).resize((W, H), Image.LANCZOS), np.float32)
    return Image.fromarray(np.clip(a * 0.62, 0, 255).astype(np.uint8))


def rack_front(W=720, H=1002):
    k = 2
    w, h = W * k, H * k
    paint, dark, edge = (150, 84, 50), (64, 36, 22), (40, 24, 16)
    im = Image.new("RGB", (w, h), paint)
    d = ImageDraw.Draw(im)
    m = 0.05 * w
    d.rectangle((0, 0, w - 1, h - 1), outline=edge, width=int(0.02 * w))
    sx0, sy0, sx1, sy1 = 0.30 * w, 0.06 * h, 0.80 * w, 0.24 * h          # the screen in its bezel
    d.rectangle((sx0 - m * 0.6, sy0 - m * 0.6, sx1 + m * 0.6, sy1 + m * 0.6), fill=(118, 118, 112), outline=edge, width=4 * k)
    d.rectangle((sx0, sy0, sx1, sy1), fill=(214, 232, 196))
    for i in range(6):                                                    # small lit indicators
        x = 0.14 * w + i * 0.13 * w
        d.rectangle((x, 0.29 * h, x + 0.06 * w, 0.305 * h), fill=(120, 210, 150) if i % 2 == 0 else (226, 150, 70))
    d.rectangle((m, 0.34 * h, w - m, 0.37 * h), fill=dark)               # slot band
    for row, (y0, y1) in enumerate(((0.40, 0.60), (0.62, 0.80))):        # two panel doors per row
        for x0, x1 in ((m, 0.49 * w), (0.51 * w, w - m)):
            d.rectangle((x0, y0 * h, x1, y1 * h), outline=edge, width=3 * k)
            d.rectangle((x1 - 0.08 * w, (y0 + y1) / 2 * h - 0.02 * h, x1 - 0.05 * w, (y0 + y1) / 2 * h + 0.02 * h), fill=(180, 176, 166))
    for i in range(9):                                                    # louvred foot
        y = 0.83 * h + i * 0.016 * h
        d.rectangle((m * 1.5, y, w - m * 1.5, y + 0.007 * h), fill=dark)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(k * 0.8)).resize((W, H), Image.LANCZOS), np.float32)
    rng = np.random.default_rng(5110)
    a *= 1 + rng.normal(0, 0.025, a.shape[:2])[..., None]                # enamel grain
    return Image.fromarray(np.clip(a * 0.62, 0, 255).astype(np.uint8))


stand_plain().save(lib / "gh-stand-5110-w.png")
rack_front().save(lib / "gh-rack-5110.png")
cam5 = np.asarray(surface(2, 16254, 14300, 11300, -3200, -1800, [5], 256, 80), np.float32)   # the leaves' upper half, unhidden
door = np.asarray(Image.open(lib / "gh-door-5080-w.png").convert("RGB").resize((1024, 1229), Image.LANCZOS), np.float32)
h = door.shape[0]
mid = int(h * 0.535)                                         # the latch's centre row
door[mid:] = door[2 * mid - h:mid][::-1]                     # the X is symmetric: the dark lower half from the lit upper
grey = cam5.mean((0, 1)) / cam5.mean()
door *= (cam5.mean() / door.mean()) * (0.5 + 0.5 * grey)    # cam 5's level, half its tint
Image.fromarray(np.clip(door, 0, 255).astype(np.uint8)).save(lib / "gh-door-5110.png")
print("gh-warnstand-5110 gh-stand-5110-w gh-rack-5110 gh-door-5110")
