"""trybuild.py ROOM OUT [drop-texture ...]: build $RF_W's reading of ROOM into OUT
without installing, leaving out exemplars whose library texture is listed
(not made yet)."""
import os, re, sys, tempfile
from pathlib import Path
W = Path(os.environ["RF_W"]).resolve()
sys.path.insert(0, str(W / "tools"))
from room3d_reading import build_reading
stem, out, drop = sys.argv[1], Path(sys.argv[2]), set(sys.argv[3:])
text = (W / "room3d/readings" / f"{stem}.toml").read_text()
blocks = re.split(r"(?m)^(?=\[\[exemplar\]\])", text)
keep = [b for b in blocks if not (b.startswith("[[exemplar]]") and any(f'"{t}"' in b.split("\n[")[0] for t in drop))]
tmp = Path(tempfile.mkdtemp()) / f"{stem}.toml"
tmp.write_text("".join(keep))
B = Path("/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build")
build_reading(tmp, B.parent / "assets/USA" / f"Stage{stem[4]}" / f"{stem}.RDT", out,
              B / "room3d-evidence" / stem.lower())
