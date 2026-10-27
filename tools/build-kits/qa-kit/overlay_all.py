"""overlay_all.py ROOM OUT [CAMS] : mesh silhouette edges (yellow) over every camera's HD art, 2 columns at 640x480."""
import os, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
W = Path(os.environ.get("RE1_W", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-publication/31")); sys.path.insert(0, str(W / "tools"))
from room3d_projection import survey, render
stem, out = sys.argv[1], sys.argv[2]
only = set(map(int, sys.argv[3].split(","))) if len(sys.argv) > 3 else None
rdt = W.parents[2] / "assets/USA" / f"Stage{stem[4]}" / f"{stem}.RDT"
obj = Path(os.environ.get("RE1_QA_BUILD", W.parents[1] / "qa-all")) / "built" / stem.lower() / f"{stem.lower()}.base.obj"
import shutil
_cams = obj.with_name(f"{stem.lower()}.cameras")
if _cams.exists(): shutil.copy(_cams, obj.with_suffix(".cameras"))   # base.obj honours the per-camera hides
ev = W.parents[1] / "room3d-readings-final/evidence" / stem.lower()
tiles = []
for c in survey(rdt)["cameras"]:
    k = c["index"]
    if only and k not in only: continue
    for _l in (_cams.read_text().splitlines() if _cams.exists() else []):
        _w = _l.split()
        if len(_w) == 5 and _w[0] == "artcam" and int(_w[1]) == k:
            _o = np.array(_w[2:], float); c = dict(c)
            c["origin"] = list(np.array(c["origin"], float) + _o); c["target"] = list(np.array(c["target"], float) + _o)
    _, _, depth = render(obj, c, return_depth=True)
    d = np.where(np.isfinite(depth), np.log(np.maximum(depth, 1)), 20)
    e = (np.abs(np.diff(d, axis=0, prepend=d[:1])) > 0.04) | (np.abs(np.diff(d, axis=1, prepend=d[:, :1])) > 0.04)
    z = np.where(np.isfinite(depth), depth, 1e6); f = float(c["fov"])
    yy, xx = np.mgrid[0:240, 0:320] + 0.5
    P = np.stack([(xx - 160) / f * z, (yy - 120) / f * z, z], -1)
    n = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0))
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
    crease = (np.sum(n[1:, :] * n[:-1, :], -1) < 0.85)
    e[1:, :] |= crease
    crease = (np.sum(n[:, 1:] * n[:, :-1], -1) < 0.85)
    e[:, 1:] |= crease
    hd = ev / f"RC{stem[4:7]}{k:X}.webp"
    if not hd.exists(): hd = W.parents[1] / "hd-backgrounds" / f"Stage{stem[4]}" / f"RC{stem[4:7]}{k:X}.webp"
    art = Image.open(hd if hd.exists() else ev / f"camera{k}-original.png").convert("RGB").resize((640, 480))
    a = np.asarray(art).copy()
    big = np.kron(e, np.ones((2, 2), bool))
    a[big] = (255, 255, 0)
    im = Image.fromarray(a); ImageDraw.Draw(im).text((6, 4), f"cam{k}", fill=(255, 0, 255))
    tiles.append(im)
cols = 2; rows = (len(tiles) + 1) // 2
o = Image.new("RGB", (640 * cols, 480 * rows))
for i, t in enumerate(tiles): o.paste(t, ((i % 2) * 640, (i // 2) * 480))
o.save(out); print(out, len(tiles))
