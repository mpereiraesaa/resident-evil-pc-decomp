"""rug_squares.py ROOM CAMERA X0 Z0 X1 Z1 Y SIDE OUT : art crops of floor squares (rectified) for picking a tile."""
import os
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
W = Path(os.environ.get("RE1_W", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-publication/31"))
sys.path.insert(0, str(W / "tools"))
from room3d_projection import View, render, survey
stem, cam = sys.argv[1], int(sys.argv[2])
x0, z0, x1, z1, y, side = map(float, sys.argv[3:9]); out = Path(sys.argv[9])
rdt = W.parents[2] / "assets/USA" / f"Stage{stem[4]}" / f"{stem}.RDT"
built = Path(os.environ.get("RE1_QA_BUILD", W.parents[1] / "qa-all")) / "built" / stem.lower()
camera = next(c for c in survey(rdt)["cameras"] if c["index"] == cam)
_, _, depth = render(built / f"{stem.lower()}.base.obj", camera, return_depth=True)
view = View(camera, depth, set(), 1.0)
art = np.asarray(Image.open(W.parents[1] / "room3d-readings-final/evidence" / stem.lower() / f"camera{cam}-original.png").convert("RGB"))
tiles, labels = [], []
step = side
for z in np.arange(z0, z1 - side + 1, step):
    for x in np.arange(x0, x1 - side + 1, step):
        g = (np.arange(48) + 0.5) / 48
        uu, vv = np.meshgrid(x + g * side, z + g * side)
        pts = np.stack([uu.ravel(), np.full(uu.size, y), vv.ravel()], axis=1)
        if not view.inside(pts):
            continue
        sc = view.screen(view.view(pts))
        sx = np.clip(sc[:, 0].astype(int), 0, 319); sy = np.clip(sc[:, 1].astype(int), 0, 239)
        crop = art[sy, sx].reshape(48, 48, 3)
        px = (sc[:, 0].max() - sc[:, 0].min()) * (sc[:, 1].max() - sc[:, 1].min())
        tiles.append(crop); labels.append(f"{int(x)},{int(z)} {int(px)}")
n = len(tiles); cols = 10
sheet = Image.new("RGB", (cols * 100, ((n + cols - 1) // cols) * 112), (0, 0, 0))
d = ImageDraw.Draw(sheet)
for i, (t, l) in enumerate(zip(tiles, labels)):
    X, Y = (i % cols) * 100, (i // cols) * 112
    sheet.paste(Image.fromarray(t).resize((96, 96), Image.NEAREST), (X, Y))
    d.text((X, Y + 98), l, fill=(255, 255, 0))
sheet.save(out); print(n, "squares")
