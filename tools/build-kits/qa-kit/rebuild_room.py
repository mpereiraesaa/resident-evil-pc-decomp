"""rebuild_room.py ROOMxxxx OUTDIR : reading -> mesh -> projection -> mods (one room)."""
import os
import sys
from pathlib import Path
W = Path(os.environ.get("RE1_W", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-publication/31"))
sys.path.insert(0, str(W / "tools"))
from room3d_reading import build_reading
from room3d_projection import project_room
from room3d_readings_batch import install
stem, out = sys.argv[1], Path(sys.argv[2])
stage = int(stem[4])
rdt = W.parents[2] / "assets/USA" / f"Stage{stage}" / f"{stem}.RDT"
evidence = W.parents[1] / "room3d-readings-final/evidence" / stem.lower()
built = out / "built" / stem.lower()
mesh = build_reading(W / "room3d/readings" / f"{stem}.toml", rdt, built, evidence)
project_room(mesh, rdt, evidence)
install(built, stem.lower(), out / "mods", stage)
print("installed", sorted(p.name for p in (out / "mods" / f"Stage{stage}").glob(stem.lower()[:-1] + "*.obj")))
