"""wall_vote.py ROOM AXIS LINE A0 A1 Y0 Y1 STEP COLOUR : vote a colour on a wall plane across every camera that sees it.
AXIS x: the wall is x = LINE and A runs along z; AXIS z: z = LINE, A along x. Y runs from Y0 (floor) up to Y1 (negative is up).
COLOUR: blue, red, dark or bright. Prints a map (# = colour, . = other, space = unseen), top row highest."""
import os, sys
from pathlib import Path
import numpy as np
from PIL import Image
W = Path(os.environ.get("RE1_W", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-publication/31"))
sys.path.insert(0, str(W / "tools"))
from room3d_projection import View, render, survey
stem, axis = sys.argv[1], sys.argv[2]
line, a0, a1, y0, y1, step = map(float, sys.argv[3:9]); colour = sys.argv[9]
rdt = W.parents[2] / "assets/USA" / f"Stage{stem[4]}" / f"{stem}.RDT"
built = Path(os.environ.get("RE1_QA_BUILD", W.parents[1] / "qa-all")) / "built" / stem.lower()
ev = W.parents[1] / "room3d-readings-final/evidence" / stem.lower()
As = np.arange(a0, a1, step); Ys = np.arange(y1, y0, step)          # top row first
A, Y = np.meshgrid(As, Ys)
pts = np.stack([np.full(A.size, line), Y.ravel(), A.ravel()], 1) if axis == "x" else np.stack([A.ravel(), Y.ravel(), np.full(A.size, line)], 1)
hit = np.zeros(len(pts)); seen = np.zeros(len(pts))
excluded = {int(l.split()[1]) for l in (built / f"{stem.lower()}.cameras").read_text().splitlines() if l.startswith(("backdrop", "shade"))}
test = {"blue": lambda r, g, b: b > r * 1.3 and b > 40, "red": lambda r, g, b: r > g * 1.35 and r > b * 1.35,
        "dark": lambda r, g, b: r + g + b < 120, "bright": lambda r, g, b: r + g + b > 450}[colour]
for cam in survey(rdt)["cameras"]:
    if cam["index"] in excluded: continue
    _, _, depth = render(built / f"{stem.lower()}.base.obj", cam, return_depth=True)
    v = View(cam, depth, set(), 1.0)
    art = np.asarray(Image.open(ev / f"camera{cam['index']}-original.png").convert("RGB"), dtype=float)
    loc = v.view(pts); sc = v.screen(loc)
    for i in range(len(pts)):
        if loc[i, 2] < 1: continue
        sx, sy = int(sc[i, 0]), int(sc[i, 1])
        if not (0 <= sx < 320 and 0 <= sy < 240): continue
        d = depth[sy, sx]
        if not np.isfinite(d) or abs(loc[i, 2] - d) > d * 0.03 + 30: continue
        seen[i] += 1; hit[i] += test(*art[sy, sx])
frac = np.where(seen > 0, hit / np.maximum(seen, 1), -1).reshape(len(Ys), len(As))
for yi in range(len(Ys)):
    print(f"{int(Ys[yi]):6d} " + "".join("#" if f >= 0.5 else ("." if f >= 0 else " ") for f in frac[yi]))
print("       along from", int(a0), "step", int(step))
