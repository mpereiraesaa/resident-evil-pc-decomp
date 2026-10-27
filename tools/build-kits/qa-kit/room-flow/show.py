"""show.py OBJ ROOM OUT: art|build pairs for every camera of ROOM rendering OBJ.
The art is the HD background when there is one, else the original 320x240
background (stages 6 and 7 have no HD art) scaled up."""
import os, sys
from pathlib import Path
from PIL import Image, ImageDraw
B = Path("/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build")
sys.path.insert(0, str(Path(os.environ["RF_W"]).resolve() / "tools"))
import room3d_render as R
from room3d_projection import survey
obj, room, out = Path(sys.argv[1]), sys.argv[2].upper(), Path(sys.argv[3])
rdt = B.parent / "assets/USA" / f"Stage{room[4]}" / f"{room}.RDT"
scene = R.load_scene(obj, rdt, R.default_hd_root(), R.evidence_dir(room.lower()))
r = R.Renderer(scene, 1280, 960)
for c in survey(rdt)["cameras"]:
    img = Image.fromarray(r.render(c["origin"], c["target"], c["fov"]))
    hd = B.parent / f"assets/hd-backgrounds/Stage{room[4]}/RC{room[4]}{room[5:7]}{c['index']:X}.webp"
    orig = B / f"room3d-evidence/{room.lower()}/camera{c['index']}-original.png"
    src = hd if hd.exists() else orig
    art = Image.open(src).convert("RGB").resize((1280, 960), Image.LANCZOS) if src.exists() else Image.new("RGB", (1280, 960))
    s = Image.new("RGB", (2560, 960)); s.paste(art, (0, 0)); s.paste(img.resize((1280, 960)), (1280, 0))
    d = ImageDraw.Draw(s)
    d.text((8, 6), f"cam{c['index']} {'HD' if src == hd else 'original'} art", fill=(255, 255, 0))
    d.text((1288, 6), f"cam{c['index']} built", fill=(255, 255, 0))
    s.save(out / f"cam{c['index']}.png"); print(out / f"cam{c['index']}.png")
r.release()
