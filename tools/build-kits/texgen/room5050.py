"""room5050.py LIBDIR : ROOM5050's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (picture left is the viewer's left).
gh-door-5050-w, -e, -x, -n: the four double doors: west wall (x 2328, z
  15800-19000, to -3300; cam 0), east wall (x 23400, z 4620-1850; cam 4),
  EXIT on the jutting block's south face (z 4374, x 15250-17750, to -3550;
  cam 4), north end of the east leg (z 21672, x 20400-23000; cam 6).
gh-vent-5050-n, gh-plate-5050: the low vent and the plate on the west wall
  (x 2400 faces; cam 1); the south vent is the same vent (cam 2 shows it
  blurred), so it takes this picture too.
gh-floormark-5050: the red lightning-shield floor marking near the east door
  (x 20900-23300, z 2200-4360, inside the south corridor's floor zone; cam 4, the same in the USA original): this
  floor's own lab-floor-cool at its exemplar's tile/gain/contrast and world
  UVs, with only the art's red symbol painted in, so no square shows round it.
The EXIT sign itself is a plain green lit panel (original cam 4)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5050.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC505{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC505{ci:X}.webp").exists()}   # cam 7 (the phone close-up) has no HD art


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


surface(0, 2328, 15800, 19000, -3300, 0, [0], 1024, 80).save(lib / "gh-door-5050-w.png")
surface(0, 23400, 4620, 1850, -3300, 0, [4], 1024, 80).save(lib / "gh-door-5050-e.png")
# The EXIT door: only cam 4 sees it, steeply, and its foot picks up the floor;
# the bottom rows take the rows just above them, turned over and toned.
door = np.asarray(surface(2, 4374, 15250, 17750, -3550, 0, [4], 1024, 80), np.float32).copy()
h = door.shape[0]
cut = int(h * 0.80)
band = door[2 * cut - h:cut][::-1]
door[cut:] = band * (door[cut - 60:cut].reshape(-1, 3).mean(0) / np.maximum(band.reshape(-1, 3).mean(0), 1))
Image.fromarray(np.clip(door, 0, 255).astype(np.uint8)).save(lib / "gh-door-5050-x.png")
surface(2, 21672, 20400, 23000, -3300, 0, [6], 1024, 80).save(lib / "gh-door-5050-n.png")
surface(0, 2400, 13150, 14150, -800, -50, [1], 768, 70).save(lib / "gh-vent-5050-n.png")
surface(0, 2400, 8525, 9500, -700, -120, [1], 768, 70).save(lib / "gh-plate-5050.png")


def floor_mark(x0, x1, z0, z1, tile=3000, gain=0.42, contrast=0.9, px=0.6):
    """The floor's own texture with the art's red marking (cam 4) composited."""
    from scipy import ndimage
    art = np.asarray(top(0, x0, x1, z0, z1, [4], round((x1 - x0) * px), 1), np.float32)   # level 1: raw ratio kept below
    raw = art / max(art.mean(), 1e-3)
    W, H = art.shape[1], art.shape[0]
    X, Z = np.meshgrid(np.linspace(x0, x1, W), np.linspace(z0, z1, H))
    tex = np.asarray(Image.open(lib / "lab-floor-cool.png").convert("RGB"), np.float32)
    mean = tex.reshape(-1, 3).mean(0)
    tex = np.clip((mean + (tex - mean) * contrast) * gain, 0, 255)
    n = tex.shape[0]
    floor = tex[((Z / tile) % 1 * n).astype(int) % n, ((X / tile) % 1 * n).astype(int) % n]
    r, g, b = raw[..., 0], raw[..., 1], raw[..., 2]
    red = np.clip((r - np.maximum(g, b)) / np.maximum(r, 1e-3) * 2.5, 0, 1)   # how red, not how bright
    red = ndimage.gaussian_filter(red, 1.0)
    paint = np.array([150, 22, 18], np.float32) * (0.75 + 0.25 * floor.mean(-1, keepdims=True) / floor.mean())
    out = floor * (1 - red[..., None]) + paint * red[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


floor_mark(20900, 23300, 2200, 4360).save(lib / "gh-floormark-5050.png")
print("gh-door-5050-w -e -x -n gh-vent-5050-n gh-plate-5050 gh-floormark-5050")
