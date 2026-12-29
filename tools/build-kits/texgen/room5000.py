"""room5000.py LIBDIR : ROOM5000's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (each pixel from the first listed camera
that sees it; picture left is the viewer's left facing the surface).
gh-labdoor-5000: the grey X-braced double door on the west wall (x 2188,
  z 8670-11280, to -4300; cam 2).
gh-mesh-xdr-5000: the orange mesh panel south of it with the XD-R B.1
  plaque (z 6480-8560, to -4600; cam 2).
gh-mesh-exit-5000: the mesh panel north of it with its emergency exit sign
  (z 11490-13450, to -4600; cam 2). The HD pack is the Spanish edition
  ("SALIDA DE EMERGENCIA"); this game is the USA one, so the sign is
  redrawn in its English wording and layout (original cam 4): EMERGENCY
  EXIT / WILL NOT OPEN UNLESS UNDER 1st CLASS EMERGENCY.
gh-tank-5000: the XD-R B.1 tank's lettered front arc (see below)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5000.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC500{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams}


def surface(axis, line, u0, u1, y0, y1, order, W, level):
    """Resample the plane axis=line (axis 0 x, 2 z) over u0..u1 (the other
    horizontal axis, left to right) and y0..y1 (top to bottom) at W px wide."""
    H = max(1, round(W * abs(y1 - y0) / abs(u1 - u0)))
    U, Y = np.meshgrid(np.linspace(u0, u1, W), np.linspace(y0, y1, H))
    P = np.stack([np.full_like(U, line), Y, U], -1) if axis == 0 else np.stack([U, Y, np.full_like(U, line)], -1)
    out, have = np.zeros((H, W, 3), np.float32), np.zeros((H, W), bool)
    ref = None
    for ci in order:
        c = cams[ci]
        basis, o = camera_basis(c), np.array(c["origin"], float)
        q = (P - o) @ basis.T
        u = (q[..., 0] / q[..., 2] * c["fov"] + 160) * 4
        v = (q[..., 1] / q[..., 2] * c["fov"] + 120) * 4
        ok = (q[..., 2] > 0) & (u >= 1) & (u < 1278) & (v >= 1) & (v < 958)
        img = np.zeros((H, W, 3), np.float32)
        img[ok] = arts[ci][v[ok].astype(int), u[ok].astype(int)]
        if ref is not None:
            both = ok & have
            if both.sum() > 200:
                img *= np.median(out[both], 0) / np.maximum(np.median(img[both], 0), 1)
        new = ok & ~have
        out[new] = img[new]
        have |= ok
        ref = ci
    out *= level / max(out[have].mean(), 1)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2))




# The door: its leaves' corners read off cam 2's pixels (the art's door does
# not sit on the RDT's span exactly), warped flat.
art2 = Image.open(B.parent / "assets/hd-backgrounds/Stage5/RC5002.webp").convert("RGB")
W, H = 1024, 1700
quad = [(598, 308), (802, 290), (803, 612), (598, 602)]
A, b = [], []
for (x, y), (X, Y) in zip([(0, 0), (W, 0), (W, H), (0, H)], quad):
    A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
    b += [X, Y]
coef = np.linalg.solve(np.array(A), np.array(b))
door = np.asarray(art2.transform((W, H), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC), np.float32)
lum = np.asarray(Image.fromarray(np.clip(door.mean(2), 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(300)), np.float32)
door = door / np.maximum(lum, 45)[..., None] * 95
Image.fromarray(np.clip(door, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2)).save(lib / "gh-labdoor-5000.png")
surface(0, 2188, 6480, 8560, -4600, 0, [2], 1024, 75).save(lib / "gh-mesh-xdr-5000.png")
exit_panel = surface(0, 2188, 11490, 13450, -4600, 0, [2], 1024, 75)


def exit_sign(w, h):
    """The USA sign (original cam 4): a hazard-striped steel plate, a pale
    grey face with four bolts, EMERGENCY EXIT across the top and the notice
    boxed below it."""
    from PIL import ImageDraw, ImageFont
    k = 3
    W_, H_ = w * k, h * k
    im = Image.new("RGB", (W_, H_), (28, 24, 18))
    d = ImageDraw.Draw(im)
    stripe = H_ * 0.16
    for i in range(-20, 40):                                   # yellow and black diagonal bands
        x = i * stripe * 1.4
        d.polygon([(x, 0), (x + stripe * 0.7, 0), (x + stripe * 0.7 - H_, H_), (x - H_, H_)], fill=(214, 176, 40))
    m = 0.075
    face = (m * W_, m * 1.6 * H_, (1 - m) * W_, (1 - m * 1.6) * H_)
    d.rectangle(face, fill=(206, 206, 198), outline=(70, 70, 66), width=2 * k)
    for bx, by in ((face[0] + 14 * k, face[1] + 14 * k), (face[2] - 14 * k, face[1] + 14 * k),
                   (face[0] + 14 * k, face[3] - 14 * k), (face[2] - 14 * k, face[3] - 14 * k)):
        d.ellipse((bx - 6 * k, by - 6 * k, bx + 6 * k, by + 6 * k), fill=(150, 150, 146), outline=(90, 90, 86))
    fw, fh = face[2] - face[0], face[3] - face[1]
    head = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-CondensedBold.ttf", int(fh * 0.24))
    body = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-SemiCondensedBold.ttf", int(fh * 0.13))
    ink = (40, 34, 26)
    t = "EMERGENCY EXIT"
    tw = d.textlength(t, font=head)
    d.text((face[0] + (fw - tw) / 2, face[1] + fh * 0.03), t, font=head, fill=ink)
    box = (face[0] + fw * 0.07, face[1] + fh * 0.36, face[2] - fw * 0.07, face[3] - fh * 0.08)
    d.rectangle(box, outline=ink, width=3 * k)
    for n, line in enumerate(("WILL NOT OPEN", "UNLESS UNDER 1st", "CLASS EMERGENCY")):
        d.text((box[0] + fw * 0.05, box[1] + fh * (0.05 + 0.155 * n)), line, font=body, fill=ink)
    return im.filter(ImageFilter.GaussianBlur(k * 0.6)).resize((w, h), Image.LANCZOS)


from scipy import ndimage
x0, y0, x1, y1 = 181, 1045, 832, 1440                          # the Spanish sign's place on the panel
panel = np.asarray(exit_panel, np.float32)
old = panel[y0:y1, x0:x1]
sign = np.asarray(exit_sign(x1 - x0, y1 - y0), np.float32)
sign *= 0.85 * old.reshape(-1, 3).mean(0).mean() / sign.reshape(-1, 3).mean(0).mean()   # a shade under the old sign's level
g = np.random.default_rng(5004)
grime = ndimage.gaussian_filter(g.standard_normal(sign.shape[:2]), 18)
speck = ndimage.gaussian_filter(g.standard_normal(sign.shape[:2]), 1.0)
sign *= np.clip(1 + 0.10 * grime / grime.std() + 0.04 * speck / speck.std(), 0.6, 1.2)[..., None]   # worn, as the panel round it
panel[y0:y1, x0:x1] = sign
Image.fromarray(np.clip(panel, 0, 255).astype(np.uint8)).save(lib / "gh-mesh-exit-5000.png")

# gh-tank-5000: the XD-R B.1 tank's front arc (centre (6652, 4400), radius
# 1714, 46-124 degrees around the lettering, y -6000..-1700), resampled from the curved surface
# itself (cam 3 sees it squarely, cam 2 fills its west edge); columns are
# even along the arc's chord, as the room's planar picture UVs are.
cx, cz, r = 6652, 4400, 1714
angles = np.radians(np.linspace(46, 124, 4000))
pts = np.stack([cx + r * np.cos(angles), cz + r * np.sin(angles)], 1)
eu = (pts[-1] - pts[0]) / np.linalg.norm(pts[-1] - pts[0])
t = (pts - pts[0]) @ eu
W, H = 1024, 2048
cols = np.interp(np.linspace(0, t[-1], W), t, angles)
ys = np.linspace(-6000, -1700, H)
A_, Y_ = np.meshgrid(cols, ys)
P = np.stack([cx + r * np.cos(A_), Y_, cz + r * np.sin(A_)], -1)
out, have = np.zeros((H, W, 3), np.float32), np.zeros((H, W), bool)
for ci in (3,):
    c = cams[ci]
    basis, o = camera_basis(c), np.array(c["origin"], float)
    q = (P - o) @ basis.T
    u = (q[..., 0] / q[..., 2] * c["fov"] + 160) * 4
    v = (q[..., 1] / q[..., 2] * c["fov"] + 120) * 4
    ok = (q[..., 2] > 0) & (u >= 1) & (u < 1278) & (v >= 1) & (v < 958) & ~have
    out[ok] = arts[ci][v[ok].astype(int), u[ok].astype(int)]
    have |= ok
# Cam 3 sees the tank's face from about 62 degrees westward; east of that,
# and above its frame, there is no art. The seen part, its baked light
# divided out, is laid on lab-rust tinted to the tank's paint; the hidden
# "X" of "XD-R" is redrawn in the stencil's own stroke and colour.
from scipy import ndimage
lum = out.mean(2)
lit = ndimage.gaussian_filter(np.where(have, lum, lum[have].mean()), 120)
flat = out / np.maximum(lit, 10)[..., None] * 95
paint = flat[have & (flat.mean(2) < 140)].mean(0)                       # the rust, letters aside
rust = np.asarray(Image.open(lib / "lab-rust.png").convert("RGB").resize((952, 952), Image.LANCZOS), np.float32)
rust = np.tile(rust, (3, 2, 1))[:H, :W]
base = rust / rust.reshape(-1, 3).mean(0) * paint
# Local light: the art's own shading at 60 px (its letters left out of the
# average) is evened to the base's, so the seam and the column bands go.
fl = flat.mean(2)
letter = fl > 140
fill = np.where(letter | ~have, base.mean(2), fl)
local = ndimage.gaussian_filter(fill, 60)
flat = flat / np.maximum(local, 8)[..., None] * ndimage.gaussian_filter(base.mean(2), 60)[..., None]
seen = have.copy()
seen[:, :200] = False                                                  # the grazing limb's red cast
inside = ndimage.distance_transform_edt(seen)
alpha = np.clip((inside - 6) / 120, 0, 1)[..., None]                    # feathered off the seen edge
out = flat * alpha + base * (1 - alpha)
# The X: the D's box is x 280-440, y 640-867; the X stands one gap (20) to its
# left, as wide as the D, its strokes 62 px like the D's.
letters = flat[640:867, 280:440][flat[640:867, 280:440].mean(2) > 150]
white = np.median(letters, 0) if len(letters) else np.array([215, 205, 185], np.float32)
xm = Image.new("L", (W, H), 0)
from PIL import ImageDraw
dx = ImageDraw.Draw(xm)
x0, x1, y0, y1, sw = 100, 260, 640, 867, 62
dx.polygon([(x0, y0), (x0 + sw, y0), (x1, y1), (x1 - sw, y1)], fill=255)
dx.polygon([(x1 - sw, y0), (x1, y0), (x0 + sw, y1), (x0, y1)], fill=255)
m = np.asarray(xm.filter(ImageFilter.GaussianBlur(1.2)), np.float32)[..., None] / 255
grain = (base.mean(2) / base.mean())[..., None]
out = out * (1 - m) + white * (0.9 + 0.1 * grain) * m
out *= 0.82                                                             # to the art's duller paint (cams 1-3)
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2)).save(lib / "gh-tank-5000.png")

# gh-liftplate-5000: the lift's floor plate (x 8800-10950, z 2150-4450, on
# the floor; cam 0 looks down on it): two steel plates with diamond-grid
# panels, bolted. Top-down, picture left = west, top = north.
def floor_picture(x0, z0, x1, z1, order, W, level):
    H = max(1, round(W * (z1 - z0) / (x1 - x0)))
    X, Z = np.meshgrid(np.linspace(x0, x1, W), np.linspace(z1, z0, H))
    P = np.stack([X, np.zeros_like(X), Z], -1)
    out, have = np.zeros((H, W, 3), np.float32), np.zeros((H, W), bool)
    for ci in order:
        c = cams[ci]
        basis, o = camera_basis(c), np.array(c["origin"], float)
        q = (P - o) @ basis.T
        u = (q[..., 0] / q[..., 2] * c["fov"] + 160) * 4
        v = (q[..., 1] / q[..., 2] * c["fov"] + 120) * 4
        ok = (q[..., 2] > 0) & (u >= 1) & (u < 1278) & (v >= 1) & (v < 958) & ~have
        out[ok] = arts[ci][v[ok].astype(int), u[ok].astype(int)]
        have |= ok
    out *= level / max(out[have].mean(), 1)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2))


floor_picture(8800, 2150, 10950, 4450, [0], 1024, 120).save(lib / "gh-liftplate-5000.png")
# gh-vent-5000: the black vent housing's front beside the tank (z 5550, x
# 4450-5100, y -2350..-100; cam 2).
v = surface(2, 5550, 5100, 4450, -2350, -100, [2], 512, 40)
v.crop((0, 0, round(0.74 * v.width), v.height)).save(lib / "gh-vent-5000.png")   # the housing; the wall beside it is cut
print("gh-labdoor-5000 gh-mesh-xdr-5000 gh-mesh-exit-5000 gh-tank-5000 gh-liftplate-5000 gh-vent-5000")
