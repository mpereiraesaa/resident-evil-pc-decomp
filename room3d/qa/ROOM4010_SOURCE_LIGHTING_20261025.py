#!/usr/bin/env python3
"""Verify Room 001's lamp aperture, corridor spill, and owner inputs."""
import hashlib
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
import numpy as np

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
    cwd=W, text=True).strip()).parent
sys.path[:0] = [str(W / "room3d/qa"), str(W / "tools")]
from ROOM5080_geometry_20261024 import first_hit, geometry
from room3d_mansion_lighting import collect_sources, export_profile, profile_path

OBJ_SHA = "773c223026d997431010c7b17e25dcb881a948b89325cb0509b5d728dec1fdca"
CAMERAS_SHA = "9b54ddfc8abfd971531ac2a96518e5be37d29d791605ac2ef68b5e7a1d13dea7"
READING_SHA = "5f25c52bfc5f891530c1258a16456252a28770dfe0715b74d34aae257107230a"
LIGHTS_SHA = "eb6b580bbadbff87af26976978138c3409c6fb55c7f7a3e3d103f80398df7ded"
PICTURES = {
    "room4010-flatart-2.png": "75b0ea527b90a6cc86ccdc109a8fbf0ef29a70ba09f7ea6e199462e9e567ede4",
    "room4010-flatart-3.png": "47bc2554722af43c3e8d88913a87699576f1177c3b07d8a1b376fcbde02607c5",
    "room4010-doorart-0.png": "016cffedf19df9403664ca31a3e679e957e1f10e509bef600bf0f9e143ab6686",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM4010.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM4010" and owner["static_paint"] is True
    stage = R / "build/room3d-playtest/mods/Stage4"
    for name in ("room4010", "room4011"):
        assert sha(stage / (name + ".obj")) == OBJ_SHA
        assert sha(stage / (name + ".cameras")) == CAMERAS_SHA
    for name, digest in PICTURES.items():
        assert sha(stage / name) == digest
    sources = collect_sources(owner, R / "assets/USA/Stage4/ROOM4010.RDT")
    assert [source["ref"] for source in sources] == ["light.0", "object.10", "window.0"]
    profile = W / "room3d/lighting/ROOM4010.toml"
    assert profile_path(profile.parent, "ROOM4010") == profile
    assert profile_path(profile.parent, "ROOM4011") == profile
    lab = R / "build/lighting-lab-4010-current/native-fixtures"
    exported = []
    for name in ("room4010", "room4011"):
        out = lab / name / (name + ".lights")
        result = export_profile(profile, W / "room3d/readings", R / "assets", out)
        assert result["exported_lights"] == 3 and sha(out) == LIGHTS_SHA
        exported.append(result)
    assert sha(lab / "room4010/room4010.lights") == sha(lab / "room4011/room4011.lights")
    lights = exported[0]["exported_sources"]
    assert [light["ref"] for light in lights] == ["light.0", "object.10", "desk.lamp.bounce"]
    assert lights[0]["at"] == [9600.0, -3200.0, 5800.0]
    assert lights[1]["at"] == [10140.0, -1640.0, 10600.0]
    triangles, owners, materials = geometry(stage / "room4010.obj", OBJ_SHA)
    direct = []
    for direction, target in [([-1, 0, 0], "object.12"), ([0, 0, 1], "wall.6"),
                              ([0, 0, -1], "door.0")]:
        hit, distance, surface = first_hit(triangles, lights[1]["at"], direction)
        assert owners[hit] == target and distance > 4000
        direct.append(dict(direction=direction, first_owner=owners[hit],
                           first_material=materials[hit], distance=distance,
                           surface=surface.tolist()))
    hit, stem_distance, _ = first_hit(triangles, sources[1]["at"], [0, 1, 0])
    assert owners[hit] == "object.10" and materials[hit] == "brass" and stem_distance == 40
    record = dict(status="source-bound and native-reviewed; installation recorded separately",
                  owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                  owner_reading_sha256=READING_SHA, installed_picture_sha256=PICTURES,
                  triangles=len(triangles), profile_sha256=sha(profile),
                  lights_sha256=LIGHTS_SHA, physical_sources=[s["ref"] for s in sources],
                  virtual_window_disabled="window.0", original_lamp_stem_hit=stem_distance,
                  shifted_lamp_clearance=direct)
    (W / "room3d/qa/ROOM4010_SOURCE_LIGHTING_20261025.json").write_text(
        json.dumps(record, indent=2) + "\n")
    print(json.dumps({"triangles": len(triangles), "lights_sha256": LIGHTS_SHA}))


if __name__ == "__main__":
    main()
