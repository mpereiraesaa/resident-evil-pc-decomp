"""room40e0b.py LIBDIR : gh-tankwater-40e0 (2048 x 448, the 12800 x 2800 face
above the tank's parapets): the dark teal water seen through the tank's
openings with two soft pools of light, one of a kind. Cams 2 and 3 each see
half of the north opening squarely: their HD art resampled onto its plane
(z 23800, x 7100-19900, y -5400..-2600), cam 2 for the west half, cam 3 for
the east, feathered where both see it; the jambs at either end are cut off.
Used for both openings (cams 4 and 5 see the south one only obliquely,
through structures inside the tank that read as debris on a flat plane)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage4/ROOM40E0.RDT")["cameras"]}
xs, ys = np.linspace(7100, 19900, 2048), np.linspace(-5400, -2600, 448)
X, Y = np.meshgrid(xs, ys)
P = np.stack([X, Y, np.full_like(X, 23800)], -1)
layers = []
for ci in (2, 3):
    c = cams[ci]
    basis, o = camera_basis(c), np.array(c["origin"], float)
    art = np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage4/RC40E{ci}.webp").convert("RGB"), np.float32)
    q = (P - o) @ basis.T
    u = (q[..., 0] / q[..., 2] * c["fov"] + 160) * 4
    v = (q[..., 1] / q[..., 2] * c["fov"] + 120) * 4
    ok = (q[..., 2] > 0) & (u >= 0) & (u < 1279) & (v >= 0) & (v < 959)
    img = np.zeros(X.shape + (3,), np.float32)
    img[ok] = art[v[ok].astype(int), u[ok].astype(int)]
    layers.append((img, ok))
(a, oa), (b, ob) = layers
# Cam 2 west of where its view ends, cam 3 east of 14400 (west of that it
# sees a pale pillar edge); between, row by row, the last good pixel of the
# one blends into the first good pixel of the other.
out = np.zeros_like(a)
i1 = np.searchsorted(xs, 14400)
for r in range(out.shape[0]):
    good = np.nonzero(oa[r] & (a[r].sum(1) > 6) & (xs < 13000))[0]
    i0 = (good.max() - 8) if len(good) else 0
    out[r, :i0] = a[r, :i0]
    out[r, i1:] = b[r, i1:]
    t = np.linspace(0, 1, i1 - i0)[:, None]
    out[r, i0:i1] = a[r, i0 - 1] * (1 - t) + b[r, i1] * t
keep = (xs > 7900) & (xs < 19300)                          # the jambs and walls at the ends are not water
out = out[:, keep]
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).resize((2048, 448), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6)).save(lib / "gh-tankwater-40e0.png")
print("gh-tankwater-40e0")
