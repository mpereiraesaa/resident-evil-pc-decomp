"""room5040.py LIBDIR : ROOM5040's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (picture left is the viewer's left).
gh-door-5040: the double door in the north wall (z 15400, x 5800-8600, to
  -3600; cam 0).
gh-screen-5040: the pull-down screen on the south wall (z 1550, x 9020-5350,
  -4220..-1820; cam 1), its rollers and the projector's lit patch.
gh-board-5040: the whiteboard's face (x 2820, z 2500-5200, -3700..-1600;
  cam 1 only: cam 2 is sharper but covers half and does not meet cam 1 on
  the triangulated plane): formulas and a sketched graph, language-free.
gh-projector-5040: the projector's top (x 7040-7980, z 5370-6110, at -1800),
  drawn after cams 0/1 (its resample does not line up): lens housing, vents.
gh-cracks-5040-n1, -w1..w3: the art's spalls and long cracks on the north wall's
  upper band (z 15400, x 1400-12900, -5000..-3700; cam 0) and the west wall's
  (x 1400, z 1550-15400, -5000..-2300; cam 2), carried as detail only: the
  art's dark detail (its ratio to a blurred copy, darkening only) multiplies
  the wall's own lab-wall-cool at the exemplar's tile/gain/contrast and the
  same world UVs, feathered to nothing at the edges and away from what
  stands in front of the wall in the art (door, sign, board, bookcase).
cam 4 (the screen close-up) is a magnified insert, not the room's geometry,
so no picture samples it."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5040.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC504{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC504{ci:X}.webp").exists()}   # cam 7 (the phone close-up) has no HD art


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


# The door: cam 0 has a chair back and the table's edge in front of its foot.
# The chair's patch takes the same leaf's panel 200 rows up; the bottom rail
# and the table take the top rail's rows, turned over.
door = np.asarray(surface(2, 15400, 5800, 8600, -3600, 0, [0], 1024, 80), np.float32).copy()
def toned(patch, ref):
    """patch at ref's per-row-free tone: its mean colour scaled to ref's."""
    return patch * (ref.reshape(-1, 3).mean(0) / np.maximum(patch.reshape(-1, 3).mean(0), 1))


patch = door[880:1030, 760:940]
ref = np.concatenate([door[1080:1230, 700:760], door[1080:1230, 940:990]], 1)   # the panel round the chair
door[1080:1230, 760:940] = toned(patch, ref)
n = door.shape[0] - 1225
rail = door[30:30 + n][::-1]
door[1225:] = toned(rail, door[1180:1222])
Image.fromarray(np.clip(door, 0, 255).astype(np.uint8)).save(lib / "gh-door-5040.png")
surface(2, 1550, 9020, 5350, -4220, -1820, [1], 1024, 175).save(lib / "gh-screen-5040.png")
surface(0, 2820, 2500, 5200, -3700, -1600, [1], 1024, 150).save(lib / "gh-board-5040.png")
def projector_top(W=1024):
    """The art's projector seen from above (cams 0, 1): a beige case with a
    round dark lens housing near its north end and a vent grille; the box's
    resample does not line up, so it is drawn. Columns along x, rows along z
    (south at the top row)."""
    from PIL import ImageDraw
    H = round(W * 740 / 940)
    k = 2
    im = Image.new("RGB", (W * k, H * k), (178, 170, 150))
    d = ImageDraw.Draw(im)
    d.rectangle((6 * k, 6 * k, W * k - 6 * k, H * k - 6 * k), outline=(120, 114, 100), width=5 * k)
    cx, cz, r = 0.42 * W * k, 0.58 * H * k, 0.20 * W * k
    d.ellipse((cx - r * 1.12, cz - r * 1.12, cx + r * 1.12, cz + r * 1.12), fill=(146, 140, 124))
    d.ellipse((cx - r, cz - r, cx + r, cz + r), fill=(48, 50, 52))
    d.ellipse((cx - r * 0.55, cz - r * 0.55, cx + r * 0.55, cz + r * 0.55), fill=(30, 32, 34), outline=(84, 86, 88), width=3 * k)
    for i in range(9):                                        # the vent slots
        y = 0.18 * H * k + i * 0.065 * H * k
        d.rounded_rectangle((0.72 * W * k, y, 0.92 * W * k, y + 0.025 * H * k), radius=3 * k, fill=(92, 88, 78))
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(k)).resize((W, H), Image.LANCZOS), np.float32)
    return Image.fromarray(np.clip(a * 0.70, 0, 255).astype(np.uint8))      # pictures render 1.42x


projector_top().save(lib / "gh-projector-5040.png")
def crack_band(axis, line, u0, u1, y0, y1, order, keep_out=(), px=0.4, tile=3000, gain=0.72, contrast=0.7):
    """A wall band's picture: the wall's own texture with the art's cracks.
    u runs left to right (x on a north wall, z on a west wall); keep_out are
    (u0, u1, y0, y1) world rectangles where something stands in front."""
    from scipy import ndimage
    W, H = round(abs(u1 - u0) * px), round(abs(y1 - y0) * px)
    U, Y = np.meshgrid(np.linspace(u0, u1, W), np.linspace(y0, y1, H))
    P = np.stack([np.full_like(U, line), Y, U], -1) if axis == 0 else np.stack([U, Y, np.full_like(U, line)], -1)
    art, have = np.zeros((H, W), np.float32), np.zeros((H, W), bool)
    for ci in order:
        c = cams[ci]
        basis, o = camera_basis(c), np.array(c["origin"], float)
        q = (P - o) @ basis.T
        u = (q[..., 0] / q[..., 2] * c["fov"] + 160) * 4 - 0.5
        v = (q[..., 1] / q[..., 2] * c["fov"] + 120) * 4 - 0.5
        ok = (q[..., 2] > 0) & (u >= 0) & (u < 1278) & (v >= 0) & (v < 958) & ~have
        lum = arts[ci].mean(2)
        uu, vv = u[ok], v[ok]
        a0, b0 = np.floor(uu).astype(int), np.floor(vv).astype(int)
        fu, fv = uu - a0, vv - b0
        art[ok] = ((lum[b0, a0] * (1 - fu) + lum[b0, a0 + 1] * fu) * (1 - fv)
                   + (lum[b0 + 1, a0] * (1 - fu) + lum[b0 + 1, a0 + 1] * fu) * fv)
        have |= ok
    blur = ndimage.gaussian_filter(np.where(have, art, 0), 18) / np.maximum(ndimage.gaussian_filter(have.astype(np.float32), 18), 1e-3)
    ratio = np.clip((art + 4) / (blur + 4), 0.3, 1.0)                  # darkening detail only
    ratio = np.where(ratio > 0.9, 1.0, ratio) ** 1.6                     # the cracks, not the grain, deepened:
                                                                         # the art's spalls also carry relief shading
    w = have.astype(np.float32)
    for k0, k1, ky0, ky1 in keep_out:
        inside = (U >= min(k0, k1)) & (U <= max(k0, k1)) & (Y >= ky0) & (Y <= ky1)
        w[inside] = 0
    w = np.minimum(w, np.clip(np.minimum.reduce([np.arange(W)[None, :] + 0 * U, W - 1 - np.arange(W)[None, :] + 0 * U,
                                                  np.arange(H)[:, None] + 0 * U, H - 1 - np.arange(H)[:, None] + 0 * U]) / 30, 0, 1))
    w = ndimage.gaussian_filter(ndimage.minimum_filter(w, 25), 8)       # feathered, and well clear of edges
    r = 1 + (ratio - 1) * w
    tex = np.asarray(Image.open(lib / "lab-wall-cool.png").convert("RGB"), np.float32)
    mean = tex.reshape(-1, 3).mean(0)
    tex = np.clip((mean + (tex - mean) * contrast) * gain, 0, 255)
    n = tex.shape[0]
    cols = ((U / tile) % 1 * n).astype(int) % n
    rows = ((-Y / tile) % 1 * n).astype(int) % n
    wall = tex[rows, cols]
    out = wall * r[..., None]          # measured in this room's cam 0: a picture renders 1.0x its wall
                                       # (5010's stencil needed 0.70; check per room)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


# The bands are cut into short pieces where the art has cracks: a picture is
# one quad lit at its corners, so a piece about a lighting cell wide follows
# the wall's light, and its feathered edge is plain wall where it meets it.
PX = 0.4
north = crack_band(2, 15400, 1400, 12900, -5000, -3700, [0], px=PX,
                   keep_out=[(5600, 8800, -5000, -3500), (11300, 12900, -5000, -3300)])
west = crack_band(0, 1400, 1550, 15400, -5000, -2300, [2], px=PX,
                  keep_out=[(2300, 5400, -3900, -2300), (7900, 9150, -3800, -2300), (11400, 13100, -2600, -2300)])
PIECES = {"n1": (north, 1400, 8900, 10500), "w1": (west, 1550, 6600, 7900),
          "w2": (west, 1550, 10600, 12000), "w3": (west, 1550, 14300, 15400)}
for name, (band, start, a, b) in PIECES.items():
    band.crop((round((a - start) * PX), 0, round((b - start) * PX), band.height)).save(lib / f"gh-cracks-5040-{name}.png")
print("gh-door-5040 gh-screen-5040 gh-board-5040 gh-projector-5040 gh-cracks-5040-n1 -w1 -w2 -w3")
