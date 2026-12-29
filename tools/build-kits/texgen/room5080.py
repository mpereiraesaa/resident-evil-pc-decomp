"""room5080.py LIBDIR : ROOM5080's one-of-a-kind pictures (picture left is the
viewer's left).
gh-door-5080-e, -w: the two double doors, resampled from the HD art on
  their planes: east (x 20400, z 2100-5150, to -3600; cam 1), west X-braced
  (x 1800, z 5150-2000; cam 3). The side doors stand ajar or edge-on in
  every camera, so they keep plain leaves.
gh-battery-5080, gh-keypad-5080: the battery panel and the keypad beside
  the west door, rectified by hand from cam 4, the close-up (a magnified
  insert, not the room's geometry, so not resampled on the wall plane).
The red alarm box is modelled (it stands proud of the wall; cam 0 sees it
obliquely): a red housing, a lit red button and a steel knob."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5080.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC508{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC508{ci:X}.webp").exists()}   # cam 7 (the phone close-up) has no HD art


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


surface(0, 20400, 2100, 5150, -3600, 0, [1], 1024, 70).save(lib / "gh-door-5080-e.png")
surface(0, 1800, 5150, 2000, -3600, 0, [3], 1024, 70).save(lib / "gh-door-5080-w.png")
rectified(4, [(440, 136), (893, 130), (889, 342), (446, 346)], 1024, 470).save(lib / "gh-battery-5080.png")
rectified(4, [(493, 418), (813, 438), (803, 805), (480, 772)], 820, 1000).save(lib / "gh-keypad-5080.png")
print("gh-door-5080-e -w gh-battery-5080 gh-keypad-5080")
