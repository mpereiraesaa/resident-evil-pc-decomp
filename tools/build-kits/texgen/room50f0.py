"""room50f0.py LIBDIR : ROOM50F0's (power maze 1's) one-of-a-kind pictures,
from the HD art (reference only for the room's own pieces):
gh-console-50f0: the computer console's face on the south-west bay's west
  wall (x 2500, z 4200-5450, -3400..-2420; cam 2): the lit screen, the panel.
gh-door-50f0-n: the X-braced double door in the north corridor's north wall
  (z 21150, x 10800-14200, to -3800): cam 6 sees it behind the railing and a
  post, so it is two leaves of the south door, the second mirrored.
gh-door-50f0-s: the X-braced door at the east corridor's south end (z 6876,
  x 22750-21200, to -4100; cam 7)."""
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
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM50F0.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC50F{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC50F{ci:X}.webp").exists()}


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





surface(0, 2500, 4200, 5450, -3400, -2420, [2], 768, 110).save(lib / "gh-console-50f0.png")
south = surface(2, 6876, 21200, 22750, -4100, 0, [7], 1024, 70)
south = south.crop((0, 0, south.width, int(south.height * 0.93))).resize(south.size, Image.LANCZOS)   # its foot showed the floor grate
south.save(lib / "gh-door-50f0-s.png")
leaf = south.resize((512, round(512 * 3800 / 1700)), Image.LANCZOS)
north = Image.new("RGB", (1024, leaf.height))
north.paste(leaf, (0, 0))
north.paste(leaf.transpose(Image.FLIP_LEFT_RIGHT), (512, 0))
north.save(lib / "gh-door-50f0-n.png")
print("gh-console-50f0 gh-door-50f0-n gh-door-50f0-s")
