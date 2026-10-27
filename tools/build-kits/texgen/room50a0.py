"""room50a0.py LIBDIR : ROOM50A0's (lab B3 room B's) one-of-a-kind pictures,
from the HD art (reference only for the room's own pieces):
gh-eden-50a0: the Adam-and-Eve puzzle picture in its carved frame (west wall,
  z 5200-7350, -3940..-2250 by cam 6), straightened from the close-up cam 7.
  Its four words (TREE, APPLE, MAN, WOMAN) are the USA original's too.
gh-eden-50a0-glyph: the same picture with the lights out, its labels in glyphs (cam 3;
  cams 0-3 are the lights-off set).
gh-door-50a0: the door in the north wall (z 10836, x 9900-11300, to -3400; cam 4).
gh-box-50a0: the electrical box over it (cam 4)."""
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
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM50A0.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC50A{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC50A{ci:X}.webp").exists()}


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



rectified(7, [(144, 70), (1144, 70), (1050, 756), (240, 760)], 1200, 860).save(lib / "gh-eden-50a0.png")
rectified(3, [(144, 70), (1144, 70), (1050, 756), (240, 760)], 1200, 860).save(lib / "gh-eden-50a0-glyph.png")   # lights off: the labels are glyphs (cam 3)

surface(2, 10836, 9900, 11300, -3400, 0, [4, 5], 768, 85).save(lib / "gh-door-50a0.png")
print("gh-eden-50a0 gh-door-50a0")
