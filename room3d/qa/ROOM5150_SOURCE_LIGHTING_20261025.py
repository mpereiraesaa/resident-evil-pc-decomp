#!/usr/bin/env python3
"""Export the heliport lift's art-matched offscreen shaft light."""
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

OBJ_SHA="19cbd43f67b63137b5ce010ba7f9d11eee9e8a6eb61e588a18b708348febf703"
CAMERAS_SHA="d56006ad19e7fe6935831f67d6e0e63558d554e5d696ba4ca5a4d1dc274f0f98"
READING_SHA="fda98d7149b995651515a8d1b920557d7e18ddce5ff40b17504ea3144817a0fe"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
 reading=W/"room3d/readings/ROOM5150.toml"
 assert sha(reading)==READING_SHA
 owner=tomllib.loads(reading.read_text())
 assert owner["room"]=="ROOM5150" and owner["static_paint"] is True
 sources=collect_sources(owner,R/"assets/USA/Stage5/ROOM5150.RDT")
 assert [source["ref"] for source in sources]==["light.0"]
 assert owner["light"][0]["at"]==[4700,-3600,4500]
 installed=R/"build/room3d-playtest/mods/Stage5"
 for name in ("room5150","room5151"):
  assert sha(installed/(name+".obj"))==OBJ_SHA
  assert sha(installed/(name+".cameras"))==CAMERAS_SHA
 profile=W/"room3d/lighting/ROOM5150.toml"
 profile.write_text("\n".join([
  "# Helipad lift: warm shaft light enters from above the open cage; no fixture is visible in the source art.",
  'inherit = "_MANSION"','source = "ROOM5150"',
  'ambient = [0.160, 0.150, 0.135]','exposure = 1.65',
  'fog = [0.000001, 0.023, 0.024, 0.026, 0.0]',
  'effects = [0.0, 0.001]','fixture_flicker = 0.0','tint = [1.0, 1.0, 1.0]',
 ])+"\n")
 assert profile_path(profile.parent,"ROOM5150")==profile_path(profile.parent,"ROOM5151")==profile
 lab=R/"build/lighting-lab-5150-current"
 (lab/"readings").mkdir(parents=True,exist_ok=True)
 (lab/"readings/ROOM5150.toml").write_bytes(reading.read_bytes())
 for name in ("room5150","room5151"):
  dst=lab/"built"/name
  dst.mkdir(parents=True,exist_ok=True)
  for src in installed.iterdir():
   if src.is_file() and (src.name.startswith(name) or src.name=="room5150.mtl"):
    target=dst/src.name
    if not target.exists():os.link(src,target)
  for line in (installed/"room5150.mtl").read_text().splitlines():
   if line.startswith("map_Kd "):
    texture=line.split(" ",1)[1]
    target=dst/texture
    if not target.exists():os.link(installed/texture,target)
  result=export_profile(profile,lab/"readings",R/"assets",dst/(name+".lights"))
  assert result["exported_lights"]==1
 rig=lab/"built/room5150/room5150.lights"
 assert sha(rig)==sha(lab/"built/room5151/room5151.lights")
 receipt=dict(status="private offscreen-shaft-light candidate; native review pending",
              owner_obj_sha256=OBJ_SHA,owner_cameras_sha256=CAMERAS_SHA,
              owner_reading_sha256=READING_SHA,profile_sha256=sha(profile),
              lights_sha256=sha(rig),source_proof="Original RC5150/1 warm overhead wash; the cage is open above and no fixture is visible. Retains the owner's one light.0 source at [4700,-3600,4500].",
              original_paks=[dict(path="assets/USA/Stage5/RC5150.pak",sha256=sha(R/"assets/USA/Stage5/RC5150.pak"))])
 (W/"room3d/qa/ROOM5150_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt,indent=2)+"\n")
 print(json.dumps({k:receipt[k] for k in ("status","profile_sha256","lights_sha256")},indent=2))
if __name__=="__main__":main()
