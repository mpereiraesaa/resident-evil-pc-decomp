"""room5090.py LIBDIR : ROOM5090's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (picture left is the viewer's left).
gh-door-5090: the south wall door (z 2016, x 4400-3000, to -3300; cam 0).
gh-poster-5090-ij: the EXCITE! 1998 pin-up hung crooked on the north wall
  (z 10782; cam 3; the USA original has the same words), over the wall's own
  texture round it (see poster()), in pieces on the wall's vertex grid.
gh-cork-5090: the cork board over the desk (z 2016, x 12470-10980,
  -3760..-2420; cam 2).
gh-shelf-5090: the wall-hung bookshelf's front (x 12000, z 6440-4720,
  -3900..-2000 by cam 2's corners on that plane), rectified from cam 2.
gh-vent-5090: the west wall's dark vent (x 1968, z 7300-8750, -3010..-2000;
  cam 1)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5090.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC509{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC509{ci:X}.webp").exists()}   # cam 7 (the phone close-up) has no HD art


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









surface(2, 2016, 4400, 3000, -3300, 0, [0], 1024, 85).save(lib / "gh-door-5090.png")
surface(2, 2016, 12470, 10980, -3760, -2420, [2], 1024, 120).save(lib / "gh-cork-5090.png")
surface(0, 1968, 7300, 8750, -3010, -2000, [1], 768, 60).save(lib / "gh-vent-5090.png")
def rectified(ci, quad, W, H):
    """The art's quad (TL, TR, BR, BL pixels of camera ci) straightened to W x H."""
    src = np.array(quad, float)
    dst = np.array([(0, 0), (W, 0), (W, H), (0, H)], float)
    A = []
    for (x, y), (u, v) in zip(dst, src):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y, -u], [0, 0, 0, x, y, 1, -v * x, -v * y, -v]]
    h = np.linalg.svd(np.array(A))[2][-1].reshape(3, 3)
    yy, xx = np.mgrid[0:H, 0:W].astype(float) + 0.5
    p = np.stack([xx, yy, np.ones_like(xx)], -1) @ h.T
    u, v = p[..., 0] / p[..., 2] - 0.5, p[..., 1] / p[..., 2] - 0.5
    u0, v0 = np.floor(u).astype(int), np.floor(v).astype(int)
    fu, fv = (u - u0)[..., None], (v - v0)[..., None]
    a = arts[ci]
    return Image.fromarray(np.clip((a[v0, u0] * (1 - fu) + a[v0, u0 + 1] * fu) * (1 - fv)
                                   + (a[v0 + 1, u0] * (1 - fu) + a[v0 + 1, u0 + 1] * fu) * fv, 0, 255).astype(np.uint8))


rectified(2, [(88, 42), (330, 38), (362, 355), (170, 455)], 940, 1040).save(lib / "gh-shelf-5090.png")


def poster(X0, X1, Y0, Y1, quad, tile=3000, gain=0.62, contrast=1.0, px=0.34):
    """The tilted pin-up (cam 3, its corners on the wall from onz.py) over the
    wall's own lab-wall-ochre at the exemplar's tile/gain/contrast and the
    same world UVs (u = x / tile on a north wall, seen left = west), so the
    wall round it continues the wall."""
    from PIL import ImageDraw
    W, H = round((X1 - X0) * px), round((Y1 - Y0) * px)
    art = np.asarray(surface(2, 10782, X0, X1, Y0, Y1, [3], W, 100), np.float32)
    art = np.asarray(Image.fromarray(art.astype(np.uint8)).resize((W, H)), np.float32)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon([((x - X0) * px, (y - Y0) * px) for x, y in quad], fill=255)
    m = np.asarray(mask.filter(ImageFilter.GaussianBlur(1.5)), np.float32)[..., None] / 255
    tex = np.asarray(Image.open(lib / "lab-wall-ochre.png").convert("RGB"), np.float32)
    mean = tex.reshape(-1, 3).mean(0)
    tex = np.clip((mean + (tex - mean) * contrast) * gain, 0, 255)
    n = tex.shape[0]
    X, Y = np.meshgrid(np.linspace(X0, X1, W), np.linspace(Y0, Y1, H))
    wall = tex[((-Y / tile) % 1 * n).astype(int) % n, ((X / tile) % 1 * n).astype(int) % n]
    return Image.fromarray(np.clip(wall * (1 - m) + art * m, 0, 255).astype(np.uint8))


# Cut on the north wall's own vertex grid (x every 750 from 8250, y at
# -4407/-3704/-3000/-2250/-1500/-750): a picture is one quad lit at its
# corners, so a cell-sized piece takes the wall's own light and no lighter
# square shows round the poster. Only cells the poster touches are kept.
XS = (8250, 9000, 9750, 10500, 11250, 12000)
YS = (-4407, -3704, -3000, -2250, -1500, -750)
QUAD = ((8664, -3736), (10554, -4301), (11562, -935), (9613, -819))
PX = 0.34
band = poster(XS[0], XS[-1], YS[0], YS[-1], QUAD, px=PX)
def inside(pts, poly=QUAD):
    """Even-odd point-in-polygon test for an (N, 2) array."""
    x, y = pts[:, 0], pts[:, 1]
    hit = np.zeros(len(pts), bool)
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        cross = (y1 > y) != (y2 > y)
        xt = x1 + (y - y1) * (x2 - x1) / np.where(y2 == y1, 1e-9, y2 - y1)
        hit ^= cross & (x < xt)
    return hit


PIECES = []
for i in range(len(XS) - 1):
    for j in range(len(YS) - 1):
        gx = np.linspace(XS[i], XS[i + 1], 9)
        gy = np.linspace(YS[j], YS[j + 1], 9)
        pts = np.array([(x, y) for x in gx for y in gy])
        if inside(pts).any():
            box = (round((XS[i] - XS[0]) * PX), round((YS[j] - YS[0]) * PX),
                   round((XS[i + 1] - XS[0]) * PX), round((YS[j + 1] - YS[0]) * PX))
            band.crop(box).save(lib / f"gh-poster-5090-{i}{j}.png")
            PIECES.append((i, j, XS[i], XS[i + 1], YS[j], YS[j + 1]))
print(";".join(f"{i}{j}:{a},{b},{c},{d}" for i, j, a, b, c, d in PIECES))
print("gh-door-5090 gh-poster-5090 gh-cork-5090 gh-vent-5090 gh-shelf-5090")
