"""room50c0.py LIBDIR : ROOM50C0's (the lab B3 elevator entry's) pieces, from
the HD art (reference only) and the USA original's wording (the HD pack's
floor reads SALA DE ENERGIA / SALA DE OPERACIONES and the sign ADVERTENCIA):
gh-floor-50c0-west: the floor before the branch's west double door (x 2600-3600,
  z 15950-19300; cam 0): this floor's own lab-floor-cool at its exemplar's
  tile/gain/contrast and world UVs with the stencilled POWER HOUSE, (E) and
  OPERATING ROOM in dark green, readable from the door.
gh-floor-50c0-main: the main corridor's floor at the branch (x 11400-13200,
  z 13900-15300; cams 2, 4) with POWER HOUSE, readable facing south.
gh-floor-50c0-mark: the red lightning shield before the power-house door
  (x 10600-14000, z 1850-5600; cam 5), the art's red composited the same way.
gh-gate-50c0: the XD-R B.3 lift gate (x 17500, z 25900-29800, to -4000), dark behind
  (cam 3, the lift absent); gh-gate-50c0-lit: the same with the lift car lit behind
  (cam 7); gh-floor-50c0-lift: the car's light through the mesh on the floor (cam 7
  over cam 3). The lit pair is group "lift_lit", shown only in camera 7.
gh-b3-50c0: the B.3 stencil on the north wall (cams 2, 3)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM50C0.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC50C{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC50C{ci:X}.webp").exists()}   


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
        uu, vv = u[ok] - 0.5, v[ok] - 0.5                  # bilinear: the close-ups are enlarged
        u0, v0 = np.floor(uu).astype(int), np.floor(vv).astype(int)
        fu, fv = (uu - u0)[:, None], (vv - v0)[:, None]
        a = arts[ci]
        img[ok] = ((a[v0, u0] * (1 - fu) + a[v0, u0 + 1] * fu) * (1 - fv)
                   + (a[v0 + 1, u0] * (1 - fu) + a[v0 + 1, u0 + 1] * fu) * fv)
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



def top(y, x0, x1, z0, z1, order, W, level):
    """Resample the horizontal plane at height y over x0..x1 (columns) and
    z0..z1 (rows), as a box's top face takes its picture (columns along x,
    rows along z)."""
    H = max(1, round(W * abs(z1 - z0) / abs(x1 - x0)))
    X, Z = np.meshgrid(np.linspace(x0, x1, W), np.linspace(z0, z1, H))
    P = np.stack([X, np.full_like(X, y), Z], -1)
    out, have = np.zeros((H, W, 3), np.float32), np.zeros((H, W), bool)
    for ci in order:
        c = cams[ci]
        basis, o = camera_basis(c), np.array(c["origin"], float)
        q = (P - o) @ basis.T
        u = (q[..., 0] / q[..., 2] * c["fov"] + 160) * 4 - 0.5
        v = (q[..., 1] / q[..., 2] * c["fov"] + 120) * 4 - 0.5
        ok = (q[..., 2] > 0) & (u >= 0) & (u < 1278) & (v >= 0) & (v < 958) & ~have
        u0, v0 = np.floor(u[ok]).astype(int), np.floor(v[ok]).astype(int)
        fu, fv = (u[ok] - u0)[:, None], (v[ok] - v0)[:, None]
        a = arts[ci]
        out[ok] = ((a[v0, u0] * (1 - fu) + a[v0, u0 + 1] * fu) * (1 - fv)
                   + (a[v0 + 1, u0] * (1 - fu) + a[v0 + 1, u0 + 1] * fu) * fv)
        have |= ok
    out *= level / max(out[have].mean(), 1)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2))


FLOOR = dict(tile=3000, gain=0.45, contrast=1.0)


def floor_tex(x0, x1, z0, z1, px):
    W, H = round((x1 - x0) * px), round((z1 - z0) * px)
    X, Z = np.meshgrid(np.linspace(x0, x1, W), np.linspace(z0, z1, H))
    # the floor's built texture (qa-all: the exemplar's lab-floor-cool with its gain and
    # contrast) at the floor's own UVs (u = x / 3000, v = 1 - z / 3000): no square round it
    tex = np.asarray(Image.open(B / "qa-all/mods/Stage5/room50c0-concrete-floor.png").convert("RGB"), np.float32)
    n = tex.shape[0]
    return tex[((1 - Z / 3000) % 1 * n).astype(int) % n, ((X / 3000) % 1 * n).astype(int) % n]   # image row = v n (textures stored upside down), v = 1 - z / 3000


def stencil(floor, lines, rot, flip=False):
    """Dark green stencil text: lines [(text, size_frac, y_frac)] drawn upright on a
    canvas whose reading direction is along the decal's long side, then turned."""
    H, W = floor.shape[:2]
    cw, ch = (W, H) if rot in (0, 180) else (H, W)
    mask = Image.new("L", (cw * 2, ch * 2), 0)
    d = ImageDraw.Draw(mask)
    for text, size, yf, xf in lines:
        f = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-CondensedBold.ttf", max(8, int(ch * 2 * size)))
        bx = d.textbbox((0, 0), text, font=f)
        d.text((cw * 2 * xf - (bx[0] + bx[2]) / 2, ch * 2 * yf - (bx[1] + bx[3]) / 2), text, font=f, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(1.5)).resize((cw, ch), Image.LANCZOS).rotate(rot, expand=True)
    if flip:
        mask = mask.transpose(Image.FLIP_LEFT_RIGHT)
    m = np.asarray(mask, np.float32)[..., None] / 255 * 0.85
    ink = np.array([22, 40, 30], np.float32)
    return floor * (1 - m) + ink * m


def save(a, name):
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(lib / f"{name}.png")


ROT_WEST, ROT_MAIN = 270, 180          # both read from the doors they lead to (USA cams 0, 2, 4)
save(stencil(floor_tex(2600, 3600, 15950, 19300, 4096 / 3000),
             [("OPERATING", 0.22, 0.35, 0.18), ("ROOM", 0.22, 0.65, 0.18), ("E", 0.32, 0.5, 0.5),
              ("POWER", 0.22, 0.35, 0.82), ("HOUSE", 0.22, 0.65, 0.82)], ROT_WEST), "gh-floor-50c0-west")
save(stencil(floor_tex(11400, 13200, 13900, 15300, 4096 / 3000),
             [("POWER", 0.32, 0.3, 0.5), ("HOUSE", 0.32, 0.7, 0.5)], ROT_MAIN), "gh-floor-50c0-main")

from scipy import ndimage
x0, x1, z0, z1 = 10600, 14000, 1850, 5600
floor = floor_tex(x0, x1, z0, z1, 1.0)   # at (nearly) the floor texture's own resolution: its speckle continues
H, W = floor.shape[:2]
X, Z = np.meshgrid(np.linspace(x0, x1, W), np.linspace(z0, z1, H))
P = np.stack([X, np.zeros_like(X), Z], -1)
c = cams[5]; b = camera_basis(c); o = np.array(c["origin"], float)
q = (P - o) @ b.T
u = np.clip(((q[..., 0] / q[..., 2] * c["fov"] + 160) * 4).astype(int), 0, 1279)
v = np.clip(((q[..., 1] / q[..., 2] * c["fov"] + 120) * 4).astype(int), 0, 959)
raw = arts[5][v, u]
r, g, bb = raw[..., 0], raw[..., 1], raw[..., 2]
red = np.clip((r - np.maximum(g, bb)) / np.maximum(r, 1e-3) * 2.5, 0, 1)
lab, nlab = ndimage.label(red > 0.3)
if nlab:
    sizes = ndimage.sum(np.ones_like(red), lab, range(1, nlab + 1))
    big = [i + 1 for i, n_ in enumerate(sizes) if n_ > 0.05 * sizes.max()]
    keep = ndimage.binary_dilation(np.isin(lab, big), iterations=3)
    red *= keep                                   # only the shield: the door frame's red specks dropped
red = ndimage.gaussian_filter(red, 1.0)
paint = np.array([150, 22, 18], np.float32)
save(floor * (1 - red[..., None]) + paint * red[..., None], "gh-floor-50c0-mark")

surface(0, 17500, 29800, 25900, -4000, 0, [3], 1024, 60).save(lib / "gh-gate-50c0.png")          # lift absent: dark behind the mesh (cam 3)
surface(0, 17500, 29800, 25900, -4000, 0, [7], 1024, 95).save(lib / "gh-gate-50c0-lit.png")      # lift car arrived, lit behind the mesh (cam 7)

# The lit car's light through the gate mesh: cam 7's floor over cam 3's, as a ratio on
# the floor's own texture (only where cam 7 is clearly brighter: the lattice patches).
x0, x1, z0, z1 = 13200, 17500, 25400, 30400
lit = np.asarray(top(0, x0, x1, z0, z1, [7], 1400, 1), np.float32)
dark = np.asarray(top(0, x0, x1, z0, z1, [3], 1400, 1), np.float32)
H, W = lit.shape[:2]
ratio = ndimage.gaussian_filter((lit.mean(2) + 4) / (dark.mean(2) + 4), 1.5)
ratio /= np.median(ratio)                      # top() scales each view to the same mean: renormalise to the unlit floor
patch = np.clip((ratio - 1.12) / 0.45, 0, 2.4)
floor = floor_tex(x0, x1, z0, z1, 0.8)    # 3408 x 4000: under the 4096 texture limit
patch = np.asarray(Image.fromarray((patch / 2.4 * 255).astype(np.uint8)).resize((floor.shape[1], floor.shape[0]), Image.BILINEAR), np.float32)[..., None] / 255 * 2.4
warm = np.array([1.12, 1.04, 0.92], np.float32)
save(floor * (1 + patch * warm), "gh-floor-50c0-lift")
# the B.3 stencil carries the wall itself: the wall's built texture at its UVs
# (u = x / 3000, v = 1 + y / 3000) with only the art's pale letters painted in
X0, X1, Y0, Y1 = 10900, 15200, -4000, -1350
art = np.asarray(surface(2, 30400, X0, X1, Y0, Y1, [2, 6, 3, 7], 1024, 55), np.float32)
H, W = art.shape[:2]
lum = art.mean(2)
bg = ndimage.gaussian_filter(lum, 220)
ink = ndimage.gaussian_filter(np.clip((lum - bg * 1.35) / (bg * 0.5), 0, 1), 1.2)
wall = np.asarray(Image.open(B / "qa-all/mods/Stage5/room50c0-concrete.png").convert("RGB"), np.float32)
n = wall.shape[0]
x = X0 + (X1 - X0) * (np.arange(W) + 0.5) / W
y = Y0 + (Y1 - Y0) * (np.arange(H) + 0.5) / H
base = wall[((-y / 3000) % 1 * n).astype(int)[:, None] % n, ((x / 3000) % 1 * n).astype(int)[None, :] % n]
paint = np.array([150, 156, 152], np.float32) * (0.8 + 0.2 * base.mean(-1, keepdims=True) / base.mean())
b3 = base * (1 - ink[..., None]) + paint * ink[..., None]
Image.fromarray(np.clip(b3, 0, 255).astype(np.uint8)).save(lib / "gh-b3-50c0.png")
print("gh-floor-50c0-west -main -mark -lift gh-gate-50c0 -lit gh-b3-50c0")
