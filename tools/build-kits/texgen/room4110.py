"""room4110.py LIBDIR : ROOM4110's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (each pixel from the first listed camera
that sees it; later cameras' exposure matched over their overlap; each
picture's left is the viewer's left facing the surface).
gh-console-4110: the control console's face on the east side (x 8568,
  z 7434-2178, y -3000..-1365, its foot read off cam 3; cam 0 for its north end): gauges,
  keypads, the caged red lamp, two rotary handles, a hazard-striped plate.
gh-cabinet-4110: the low wooden cabinet's front on the west wall (x 3582,
  z 2178-7416, to -2000; cams 2 and 1).
gh-vent-4110: the louvred air vent high on the south wall (z 2178, x
  6260-3950; cam 2's art does not register with the room's planes up
  there, so it is cut from its pixels and mounted under the ceiling).
gh-picture-4110: the framed picture over the console (x 9050, z 6650-5730,
  y -4300..-3610; cams 0 and 3)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage4/ROOM4110.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage4/RC411{ci:X}.webp").convert("RGB"), np.float32)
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



surface(0, 8568, 7434, 2178, -3000, -1365, [3, 0], 2048, 105).save(lib / "gh-console-4110.png")
surface(0, 3582, 2178, 7416, -2000, 0, [2, 1], 2048, 42).save(lib / "gh-cabinet-4110.png")
surface(0, 9050, 6650, 5730, -4300, -3610, [0, 3], 1024, 120).save(lib / "gh-picture-4110.png")
art2 = Image.open(B.parent / "assets/hd-backgrounds/Stage4/RC4112.webp").convert("RGB")
W, H = 1024, 160
quad = [(397, 376), (608, 422), (609, 453), (395, 416)]                    # the grille's corners in cam 2's pixels
A, b = [], []
for (x, y), (X, Y) in zip([(0, 0), (W, 0), (W, H), (0, H)], quad):
    A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
    b += [X, Y]
coef = np.linalg.solve(np.array(A), np.array(b))
vent = np.asarray(art2.transform((W, H), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC), np.float32)
Image.fromarray(np.clip(vent * 110 / max(vent.mean(), 1), 0, 255).astype(np.uint8)).save(lib / "gh-vent-4110.png")
print("gh-console-4110 gh-cabinet-4110 gh-picture-4110 gh-vent-4110")
