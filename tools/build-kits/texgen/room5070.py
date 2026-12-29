"""room5070.py LIBDIR : ROOM5070's two double doors, resampled from the HD
art onto each door's plane (picture left is the viewer's left).
gh-door-5070-b: the bunk room's door (south wall z 1800, x 13550-10800, to
  -3800; cam 2), its foot patched where cam 2 sees the floor.
gh-vent-5070: the louvred wall vents high in the bunk room (cams 0, 1): a
  white frame round dark horizontal slats, drawn (the art's are small).
gh-door-5070-o: the operating room's door (south wall z 2178, x 22850-19550,
  to -3800, its frame as cam 4 measures it; foot patched behind the machine)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5070.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC507{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC507{ci:X}.webp").exists()}   # cam 7 (the phone close-up) has no HD art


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





def footed(img, frac):
    """The bottom rows take the rows above them, turned over and toned."""
    a = np.asarray(img, np.float32).copy()
    h = a.shape[0]
    cut = int(h * frac)
    band = a[2 * cut - h:cut][::-1]
    a[cut:] = band * (a[cut - 60:cut].reshape(-1, 3).mean(0) / np.maximum(band.reshape(-1, 3).mean(0), 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


surface(2, 1800, 13550, 10800, -3800, 0, [2], 1024, 80).save(lib / "gh-door-5070-b.png")
footed(surface(2, 2178, 22850, 19550, -3800, 0, [4], 1024, 100), 0.80).save(lib / "gh-door-5070-o.png")
def vent(W=1024, H=341):
    from PIL import ImageDraw
    k = 2
    im = Image.new("RGB", (W * k, H * k), (190, 192, 186))
    d = ImageDraw.Draw(im)
    m = 0.06 * W * k
    d.rectangle((m, m, W * k - m, H * k - m), fill=(40, 42, 40))
    n = 9
    for i in range(n):
        y0 = m + (H * k - 2 * m) * (i + 0.15) / n
        y1 = m + (H * k - 2 * m) * (i + 0.75) / n
        d.rectangle((m + 6 * k, y0, W * k - m - 6 * k, y1), fill=(176, 178, 172))
        d.line((m + 6 * k, y0, W * k - m - 6 * k, y0), fill=(214, 216, 210), width=2 * k)
    d.rectangle((0, 0, W * k - 1, H * k - 1), outline=(120, 122, 118), width=4 * k)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(k)).resize((W, H), Image.LANCZOS), np.float32)
    return Image.fromarray(np.clip(a * 0.70, 0, 255).astype(np.uint8))      # pictures render ~1.4x


vent().save(lib / "gh-vent-5070.png")
print("gh-door-5070-b gh-door-5070-o gh-vent-5070")
