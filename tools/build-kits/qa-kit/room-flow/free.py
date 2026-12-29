"""free.py OBJ ROOM OUT name ex ey ez tx ty tz [name ...] : free-camera renders of OBJ
(854x480) from eye (ex,ey,ez) towards (tx,ty,tz), room units, y negative up."""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(os.environ["RF_W"]).resolve() / "tools"))
import room3d_render as R
from PIL import Image
B = Path("/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build")
obj, room, out = Path(sys.argv[1]), sys.argv[2].upper(), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
rdt = B.parent / "assets/USA" / f"Stage{room[4]}" / f"{room}.RDT"
r = R.Renderer(R.load_scene(obj, rdt, R.default_hd_root(), R.evidence_dir(room.lower())))
a = sys.argv[4:]
while len(a) >= 7:
    n, *v = a[:7]; a = a[7:]
    v = [float(x) for x in v]
    Image.fromarray(r.render(tuple(v[:3]), tuple(v[3:]))).save(out / f"{n}.png"); print(out / f"{n}.png")
r.release()
