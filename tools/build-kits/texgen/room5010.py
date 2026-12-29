"""room5010.py LIBDIR : ROOM5010's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (picture left is the viewer's left).
gh-liftgate-5010: the XD-R B1 lift gate on the landing's west wall (x 2304,
  z 26300-29300, to -3400; cam 6): a diamond grille behind a dark X frame
  with the XD-R B.1 plate.
gh-labdoor-5010: the double door at the east end (x 30618, z 4600-2500, to
  -3000; cam 0).
The phone and the hazard box beside it are drawn (phone5010.py): cam 7, their
close-up, has no HD art; the stencil is stencil5010.py."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5010.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC501{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC501{ci:X}.webp").exists()}   # cam 7 (the phone close-up) has no HD art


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




surface(0, 2304, 26300, 29300, -3400, 0, [6], 1024, 95).save(lib / "gh-liftgate-5010.png")
surface(0, 30618, 4600, 2500, -3000, 0, [0], 1024, 85).save(lib / "gh-labdoor-5010.png")
print("gh-liftgate-5010 gh-labdoor-5010")
