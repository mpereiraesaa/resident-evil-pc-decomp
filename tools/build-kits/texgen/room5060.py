"""room5060.py LIBDIR : ROOM5060's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (picture left is the viewer's left).
gh-door-5060: the double door on the south jut's north face (z 3402, x
  16850-13600, to -3600; cam 0).
gh-fridge-5060: the lit bottle fridge's front (x 3300, z 2800-4600, to -3800;
  cam 2).
gh-cabinet-5060: the tall dark cabinet with its hazard plate (x 3400, z
  4700-6300, to -4800; cam 2; the first 100 show the fridge's edge).
gh-cryolcd-5060: the cryo tube's control screen (cam 1), on its fitted plane.
gh-monitor-5060: the computer's monitor face (x 17300, z 8900-8170,
  -2800..-1600; cam 3)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5060.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC506{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC506{ci:X}.webp").exists()}   # cam 7 (the phone close-up) has no HD art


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





# The door: the cryo tube's stand covers its foot in cam 0; the bottom rows
# take the rows above them, turned over and toned.
door = np.asarray(surface(2, 3402, 16850, 13600, -3600, 0, [0], 1024, 80), np.float32).copy()
h = door.shape[0]
cut = int(h * 0.82)
band = door[2 * cut - h:cut][::-1]
door[cut:] = band * (door[cut - 60:cut].reshape(-1, 3).mean(0) / np.maximum(band.reshape(-1, 3).mean(0), 1))
Image.fromarray(np.clip(door, 0, 255).astype(np.uint8)).save(lib / "gh-door-5060.png")



def footed(img, frac):
    """Cam 2 looks down past a tall front's foot onto the floor: its bottom
    rows take the rows above them, turned over and toned."""
    a = np.asarray(img, np.float32).copy()
    h = a.shape[0]
    cut = int(h * frac)
    band = a[2 * cut - h:cut][::-1]
    a[cut:] = band * (a[cut - 60:cut].reshape(-1, 3).mean(0) / np.maximum(band.reshape(-1, 3).mean(0), 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


footed(surface(0, 3300, 2800, 4600, -3800, 0, [2], 1024, 110), 0.84).save(lib / "gh-fridge-5060.png")
footed(surface(0, 3400, 4700, 6300, -4800, 0, [2], 1024, 70), 0.82).save(lib / "gh-cabinet-5060.png")
surface(0, 17300, 8900, 8170, -2800, -1600, [3], 768, 120).save(lib / "gh-monitor-5060.png")
print("gh-door-5060 gh-fridge-5060 gh-cabinet-5060 gh-monitor-5060")
