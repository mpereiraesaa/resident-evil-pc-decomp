"""overlay_cams.py ROOM OUT CAM... [--crop x0,y0,x1,y1] : the base mesh's silhouette edges (yellow) over each camera's art."""
import os
import sys
from pathlib import Path
import numpy as np
from PIL import Image
W = Path(os.environ.get("RE1_W", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-publication/31"))
sys.path.insert(0, str(W / "tools"))
from room3d_projection import survey, render
args = [a for a in sys.argv[1:] if not a.startswith("--")]
crop = next((tuple(map(int, a.split("=")[1].split(","))) for a in sys.argv if a.startswith("--crop=")), (0, 0, 320, 240))
stem, out, cams = args[0], Path(args[1]), [int(c) for c in args[2:]]
rdt = W.parents[2] / "assets/USA" / f"Stage{stem[4]}" / f"{stem}.RDT"
obj = Path(os.environ.get("RE1_QA_BUILD", W.parents[1] / "qa-all")) / "built" / stem.lower() / f"{stem.lower()}.base.obj"
info = {c["index"]: c for c in survey(rdt)["cameras"]}
tiles = []
for k in cams:
    _, _, depth = render(obj, info[k], return_depth=True)
    d = np.where(np.isfinite(depth), np.log(np.maximum(depth, 1)), 20)
    e = (np.abs(np.diff(d, axis=0, prepend=d[:1])) > 0.04) | (np.abs(np.diff(d, axis=1, prepend=d[:, :1])) > 0.04)
    art = np.asarray(Image.open(W.parents[1] / "room3d-readings-final/evidence" / stem.lower() / f"camera{k}-original.png").convert("RGB")).copy()
    art[e] = (255, 255, 0)
    im = Image.fromarray(art).crop(crop)
    tiles.append(im.resize((im.width * 3, im.height * 3), Image.NEAREST))
o = Image.new("RGB", (sum(t.width for t in tiles), tiles[0].height))
x = 0
for t in tiles:
    o.paste(t, (x, 0)); x += t.width
o.save(out)
