"""show_square.py ROOM CAM OUT ox oy oz ax ay az bx by bz : draw a 3D square (corner, corner a, corner b) on a camera's original art."""
import os, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
W = Path(os.environ.get("RE1_W", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-publication/31"))
sys.path.insert(0, str(W / "tools"))
from room3d_projection import View, survey
stem, cam, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
o, a, b = (np.array(sys.argv[4 + 3 * k:7 + 3 * k], dtype=float) for k in range(3))
rdt = W.parents[2] / "assets/USA" / f"Stage{stem[4]}" / f"{stem}.RDT"
camera = next(c for c in survey(rdt)["cameras"] if c["index"] == cam)
v = View(camera, np.full((240, 320), np.inf), set(), 1.0)
pts = np.array([o, a, a + b - o, b])
sc = v.screen(v.view(pts))[:, :2] * 3
im = Image.open(W.parents[1] / "room3d-readings-final/evidence" / stem.lower() / f"camera{cam}-original.png").convert("RGB").resize((960, 720))
ImageDraw.Draw(im).polygon([tuple(p) for p in sc], outline=(0, 255, 0))
im.save(out)
