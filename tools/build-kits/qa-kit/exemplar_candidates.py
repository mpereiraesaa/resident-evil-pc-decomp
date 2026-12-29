"""exemplar_candidates.py ROOM MATERIAL OUTDIR : art squares a material's projected pieces offer."""
import os
import sys, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
W = Path(os.environ.get("RE1_W", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-publication/31"))
sys.path.insert(0, str(W / "tools"))
from room3d_projection import assign, fit_square, render, face_normal, polygon_area
stem, material, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
built = Path(os.environ.get("RE1_QA_BUILD", W.parents[1] / "qa-all")) / "built" / stem.lower()
rdt = W.parents[2] / "assets/USA" / f"Stage{stem[4]}" / f"{stem}.RDT"
originals = W.parents[1] / "room3d-readings-final/evidence" / stem.lower()
base = built / f"{stem.lower()}.base.obj"
work = built / "cand.obj"
work.write_bytes(base.read_bytes())
cams = (built / f"{stem.lower()}.cameras").read_text()
work.with_suffix(".cameras").write_text("\n".join(l for l in cams.splitlines() if not l.startswith("notile")))
records, assignment, coverage, split = assign(work, rdt, originals=originals)
found = []
depths = {}
for i, (m, c) in enumerate(zip(split["materials"], assignment)):
    if m != material or c < 0:
        continue
    view = split["views"][c]
    xyz = split["pieces"][i][:, :3]
    if c not in depths:
        _, _, depths[c] = render(work, view.camera, return_depth=True, only_materials={material})
    fit = fit_square(xyz, face_normal(xyz), view, sizes=(900, 700, 500, 350, 250), material_depth=depths[c])
    if fit is None:
        continue
    side, o, a, b = fit
    corners = np.array([o, a, b, a + b - o])
    sc = view.screen(view.view(corners))
    found.append(dict(piece=i, camera=int(c), side=float(side), origin=o.tolist(), a=a.tolist(), b=b.tolist(),
                      sharp=float(view.sharpness(xyz)), screen=sc[:, :2].tolist()))
found.sort(key=lambda f: (-f["side"], -f["sharp"]))
seen, keep = set(), []
for f in found:
    key = (f["camera"], tuple(np.round(f["origin"], -2)))
    if key in seen: continue
    seen.add(key); keep.append(f)
(out / "candidates.json").write_text(json.dumps(keep, indent=1))
for k, f in enumerate(keep[:12]):
    im = Image.open(originals / f"camera{f['camera']}-original.png").convert("RGB").resize((960, 720), Image.NEAREST)
    d = ImageDraw.Draw(im)
    p = [(x * 3, y * 3) for x, y in f["screen"]]
    d.polygon([p[0], p[1], p[3], p[2]], outline=(0, 255, 0))
    im.save(out / f"cand{k:02d}-cam{f['camera']}.png")
    print(k, f["camera"], f["side"], np.round(f["origin"]).tolist(), round(f["sharp"], 4))
for p in (work, work.with_suffix(".cameras")): p.unlink(missing_ok=True)
