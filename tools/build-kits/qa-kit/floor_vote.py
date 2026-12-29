"""floor_vote.py ROOM X0 Z0 X1 Z1 STEP OUT [CAMS] : vote rug (red) vs not per floor point across the
cameras that see it unoccluded; prints a map and saves a PNG (red = rug votes, grey = floor, black = unseen)."""
import os
import sys
from pathlib import Path
import numpy as np
from PIL import Image
W = Path(os.environ.get("RE1_W", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-publication/31"))
sys.path.insert(0, str(W / "tools"))
from room3d_projection import View, render, survey
stem = sys.argv[1]; x0, z0, x1, z1, step = map(float, sys.argv[2:7]); out = Path(sys.argv[7])
only = set(map(int, sys.argv[8].split(","))) if len(sys.argv) > 8 else None
rdt = W.parents[2] / "assets/USA" / f"Stage{stem[4]}" / f"{stem}.RDT"
built = Path(os.environ.get("RE1_QA_BUILD", W.parents[1] / "qa-all")) / "built" / stem.lower()
ev = W.parents[1] / "room3d-readings-final/evidence" / stem.lower()
xs = np.arange(x0, x1, step); zs = np.arange(z0, z1, step)
X, Z = np.meshgrid(xs, zs)
pts = np.stack([X.ravel(), np.zeros(X.size), Z.ravel()], axis=1)
red = np.zeros(len(pts)); seen = np.zeros(len(pts))
excluded = {int(l.split()[1]) for l in (built / f"{stem.lower()}.cameras").read_text().splitlines() if l.startswith(("backdrop", "shade"))}
for cam in survey(rdt)["cameras"]:
    k = cam["index"]
    if k in excluded or (only and k not in only): continue
    _, _, depth = render(built / f"{stem.lower()}.base.obj", cam, return_depth=True)
    v = View(cam, depth, set(), 1.0)
    art = np.asarray(Image.open(ev / f"camera{k}-original.png").convert("RGB"), dtype=float)
    for i, p in enumerate(pts):
        q = p[None, :]
        if not v.inside(q): continue
        loc = v.view(q); sc = v.screen(loc)[0]
        sx, sy = int(sc[0]), int(sc[1])
        if not (0 <= sx < 320 and 0 <= sy < 240): continue
        d = depth[sy, sx]
        # The floor itself, or the rug laid 12 above it: within a few % of the mesh depth
        if not np.isfinite(d) or abs(loc[0, 2] - d) > d * 0.03 + 30: continue
        r, g, b = art[sy, sx]
        seen[i] += 1
        red[i] += 1 if (r > g * 1.35 and r > b * 1.35) else 0
grid = np.full((len(zs), len(xs), 3), 0, np.uint8)
frac = np.where(seen > 0, red / np.maximum(seen, 1), -1).reshape(len(zs), len(xs))
grid[frac >= 0.5] = (200, 40, 30); grid[(frac >= 0) & (frac < 0.5)] = (150, 150, 150)
Image.fromarray(grid[::-1]).resize((len(xs) * 6, len(zs) * 6), Image.NEAREST).save(out)
for zi in range(len(zs) - 1, -1, -1):
    print(f"{int(zs[zi]):6d} " + "".join("#" if f >= 0.5 else ("." if f >= 0 else " ") for f in frac[zi]))
print("       x from", int(x0), "step", int(step))
