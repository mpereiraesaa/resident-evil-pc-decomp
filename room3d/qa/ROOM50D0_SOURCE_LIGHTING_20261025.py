#!/usr/bin/env python3
"""Export the escape elevator's owner-documented offscreen shaft light."""
import hashlib
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

W=Path(__file__).resolve().parents[2]
R=Path(subprocess.check_output(["git","rev-parse","--path-format=absolute","--git-common-dir"],cwd=W,text=True).strip()).parent
sys.path.insert(0,str(W/"tools"))
from room3d_mansion_lighting import collect_sources, export_profile, profile_path

OBJ_SHA="cac00ceb3835c320e547f7d7de667532386d6b398c1d13a6225d23eb94b3fa74"
CAMERAS_SHA="5b831b3ad63fe7adfd73d7e6c0038dfbf87e672957d2d1a5e557f31ec0ea6e2b"
READING_SHA="09b45600e9e760863f0fe2b3d7b1b11f23f8d2c73bf45dddb7355851ea06dd3c"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
 reading=W/"room3d/readings/ROOM50D0.toml"
 assert sha(reading)==READING_SHA
 owner=tomllib.loads(reading.read_text())
 assert owner["room"]=="ROOM50D0" and owner["static_paint"] is True
 sources=collect_sources(owner,R/"assets/USA/Stage5/ROOM50D0.RDT")
 assert [source["ref"] for source in sources]==["light.0"]
 assert owner["light"][0]["at"]==[4700,-3600,4500]
 installed=R/"build/room3d-playtest/mods/Stage5"
 for name in ("room50d0","room50d1"):
  assert sha(installed/(name+".obj"))==OBJ_SHA
  assert sha(installed/(name+".cameras"))==CAMERAS_SHA
 profile=W/"room3d/lighting/ROOM50D0.toml"
 profile.write_text("\n".join([
  "# Escape elevator: warm shaft light enters from above the open cage; no fixture is visible in the owner's original-camera reading.",
  'inherit = "_MANSION"','source = "ROOM50D0"',
  'ambient = [0.090, 0.075, 0.055]','exposure = 1.55',
  'fog = [0.000001, 0.023, 0.024, 0.026, 0.0]',
  'effects = [0.0, 0.001]','fixture_flicker = 0.0','tint = [1.0, 0.94, 0.86]',
 ])+"\n")
 assert profile_path(profile.parent,"ROOM50D0")==profile_path(profile.parent,"ROOM50D1")==profile
 lab=R/"build/lighting-lab-50d0-current"
 (lab/"readings").mkdir(parents=True,exist_ok=True)
 (lab/"readings/ROOM50D0.toml").write_bytes(reading.read_bytes())
 for name in ("room50d0","room50d1"):
  dst=lab/"rebake-source-proof/built"/name
  dst.mkdir(parents=True,exist_ok=True)
  for src in installed.iterdir():
   if src.is_file() and src.suffix not in (".lights", ".json") and (src.name.startswith(name) or src.name=="room50d0.mtl"):
    target=dst/src.name
    if not target.exists():os.link(src,target)
  for line in (installed/"room50d0.mtl").read_text().splitlines():
   if line.startswith("map_Kd "):
    texture=line.split(" ",1)[1]
    target=dst/texture
    if not target.exists():os.link(installed/texture,target)
  result=export_profile(profile,lab/"readings",R/"assets",dst/(name+".lights"))
  assert result["exported_lights"]==1
 rig=lab/"rebake-source-proof/built/room50d0/room50d0.lights"
 assert sha(rig)==sha(lab/"rebake-source-proof/built/room50d1/room50d1.lights")
 receipt=dict(status="source-bound shaft light; native component reviewed in ROOM50D0_LIGHTING_NATIVE_20261025.md",
              owner_obj_sha256=OBJ_SHA,owner_cameras_sha256=CAMERAS_SHA,
              owner_reading_sha256=READING_SHA,profile_sha256=sha(profile),
              lights_sha256=sha(rig),source_proof="RC50D0.pak decodes to one 320x240 camera: a dark grated ceiling and narrow warm wash. The owner's reading reports no visible fixture and one light.0 at [4700,-3600,4500]. No HD art exists; native original-camera comparison completed; see the roof re-bake QA receipt.",
              original_paks=[dict(path="assets/USA/Stage5/RC50D0.pak",sha256=sha(R/"assets/USA/Stage5/RC50D0.pak"))])
 (W/"room3d/qa/ROOM50D0_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt,indent=2)+"\n")
 print(json.dumps({k:receipt[k] for k in ("status","profile_sha256","lights_sha256")},indent=2))
if __name__=="__main__":main()
