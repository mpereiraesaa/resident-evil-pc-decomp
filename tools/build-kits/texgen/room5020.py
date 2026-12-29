"""room5020.py LIBDIR : ROOM5020's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (picture left is the viewer's left).
gh-labdoor-5020: the grey metal door in the south wall (z 2340, x 6363-4576,
  to -4000; cam 1) with its louvre.
gh-redlamp-5020: the red lamp's face over it (cam 1 shows it a few pixels
  tall, so it is drawn). The east wall's vent keeps its modelled slats.
gh-chest-5020-e, -s: the item chest's east face (latch and hasp, x 3540,
  z 6860-8690, to -1250 where the art has it; cams 0, 1)
  and its south face (the grooved red-orange panel; cam 0)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5020.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC502{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC502{ci:X}.webp").exists()}   # cam 7 (the phone close-up) has no HD art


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


surface(2, 2340, 6363, 4576, -4000, 0, [1], 1024, 85).save(lib / "gh-labdoor-5020.png")
def rectified(ci, quad, W, H):
    """The art's quad (TL, TR, BR, BL pixels of camera ci) straightened to W x H."""
    src = np.array(quad, float)
    dst = np.array([(0, 0), (W, 0), (W, H), (0, H)], float)
    A = []
    for (x, y), (u, v) in zip(dst, src):     # output -> art homography
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y, -u], [0, 0, 0, x, y, 1, -v * x, -v * y, -v]]
    h = np.linalg.svd(np.array(A))[2][-1].reshape(3, 3)
    yy, xx = np.mgrid[0:H, 0:W].astype(float) + 0.5
    p = np.stack([xx, yy, np.ones_like(xx)], -1) @ h.T
    u, v = p[..., 0] / p[..., 2] - 0.5, p[..., 1] / p[..., 2] - 0.5
    u0, v0 = np.floor(u).astype(int), np.floor(v).astype(int)
    fu, fv = (u - u0)[..., None], (v - v0)[..., None]
    a = arts[ci]
    return ((a[v0, u0] * (1 - fu) + a[v0, u0 + 1] * fu) * (1 - fv)
            + (a[v0 + 1, u0] * (1 - fu) + a[v0 + 1, u0 + 1] * fu) * fv)


# The east face (latch, hasp and bar): cam 2's close-up holds it nearly
# square on at ~4x cam 0's size, but that render moves the chest, so its
# outline is taken by hand; colour from cams 0/1, which show it red-brown.
face = rectified(2, [(30, 737), (418, 632), (450, 731), (78, 872)], 1024, 700)
warm = np.asarray(surface(0, 3540, 6860, 8690, -1250, 0, [0, 1], 256, 70), np.float32)
face *= warm.reshape(-1, 3).mean(0) / face.reshape(-1, 3).mean(0)
Image.fromarray(np.clip(face, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 40, 2)).save(lib / "gh-chest-5020-e.png")


def red_lamp(W=1536):
    """The art's lamp is a few pixels: drawn instead. A pale grey steel
    housing 908 x 302 with a bevelled rim round a glowing red lens."""
    H = round(W * 302 / 908)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rng = np.random.default_rng(5020)
    img = np.empty((H, W, 3), np.float32)
    img[:] = np.array([150, 152, 150]) * (1 + 0.02 * rng.standard_normal((H, W)))[..., None]
    edge = np.minimum(np.minimum(xx, W - 1 - xx), np.minimum(yy, H - 1 - yy))
    img *= np.clip(0.75 + edge / 40, 0.75, 1.0)[..., None]                        # rounded housing edge
    m = 0.11 * W
    lens = (xx > m) & (xx < W - m) & (yy > 0.22 * H) & (yy < 0.82 * H)
    d = np.minimum(np.minimum(xx - m, W - m - xx), np.minimum(yy - 0.22 * H, 0.82 * H - yy))
    glow = np.clip(1.0 - 0.25 * ((xx - W / 2) / (W / 2 - m)) ** 2 - 0.2 * ((yy - 0.52 * H) / (0.3 * H)) ** 2, 0, 1)
    red = np.stack([215 + 40 * glow, 18 + 25 * glow, 14 + 18 * glow], -1)
    img[lens] = red[lens] * np.clip(0.8 + d[lens] / 30, 0.8, 1)[..., None]
    rim = ~lens & (xx > m - 14) & (xx < W - m + 14) & (yy > 0.22 * H - 14) & (yy < 0.82 * H + 14)
    img[rim] *= 0.55                                                              # the lens's dark seat
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))


red_lamp().save(lib / "gh-redlamp-5020.png")
# The south face (cam 0): the grooved red-orange panel; its frame catches
# grey light there, painted the dark brown wood the art shows at its ends.
south = np.asarray(surface(2, 6720, 2100, 3540, -1389, 0, [0], 768, 70), np.float32)
lum = south.mean(-1, keepdims=True)
gr = south[..., 1:2] / np.maximum(south[..., 0:1], 1)     # the frame is tan (g/r ~0.82), the panel red (~0.55)
brown = lum * np.array([1.25, 0.72, 0.52]) * 0.75
w = np.clip((gr - 0.66) / 0.1, 0, 1)
Image.fromarray(np.clip(south * (1 - w) + brown * w, 0, 255).astype(np.uint8)).save(lib / "gh-chest-5020-s.png")
print("gh-labdoor-5020 gh-redlamp-5020 gh-chest-5020-e gh-chest-5020-s")
