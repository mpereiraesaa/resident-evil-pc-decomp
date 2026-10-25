#!/usr/bin/env python3
"""Bind the four modeled tank-hall strip lenses to their exact OBJ faces."""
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

OBJ_SHA = "f9e40e80e610ee8bc23488082dd058aa8d4313840b5a1304b57922a377e9fec2"
CAMERAS_SHA = "41037a47c89b075c37d3c611ed5fac5da005cdfed191f3b96696b6fd1018b8bd"
MTL_SHA = "ed60d7db46512817d18dd8f10a36417d29c7dc8180df3aff9be6996739405d77"
READING_SHA = "846902463fdb04edfa0e1fc9c5968ca3f07b871cd61e4da294677708caf303fe"
LIGHTS_SHA = "ff2d9c7d596113923cf0c9cec6b8e6ef28d71c93f070384a92af26e7933b62db"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM40E0.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM40E0" and owner["static_paint"] is True
    stage = R / "build/room3d-playtest/mods/Stage4"
    assert sha(stage / "room40e0.mtl") == MTL_SHA
    for name in ("room40e0", "room40e1"):
        assert sha(stage / (name + ".obj")) == OBJ_SHA
        assert sha(stage / (name + ".cameras")) == CAMERAS_SHA
    virtual = collect_sources(owner, R / "assets/USA/Stage4/ROOM40E0.RDT")
    assert [s["ref"] for s in virtual] == [f"light.{i}" for i in range(4)]
    profile = W / "room3d/lighting/ROOM40E0.toml"
    assert profile_path(profile.parent, "ROOM40E0") == profile
    assert profile_path(profile.parent, "ROOM40E1") == profile
    lab = R / "build/lighting-lab-40e0-current/native-fixtures"
    exported = []
    for name in ("room40e0", "room40e1"):
        out = lab / name / (name + ".lights")
        result = export_profile(profile, W / "room3d/readings", R / "assets", out)
        assert result["exported_lights"] == 8 and sha(out) == LIGHTS_SHA
        exported.append(result)
    lights = exported[0]["exported_sources"]
    assert [light["fixture_ref"] for light in lights] == [
        "object.22", "object.22", "object.24", "object.24",
        "object.26", "object.26", "object.28", "object.28"]
    triangles, owners, materials = geometry(stage / "room40e0.obj", OBJ_SHA)
    proof = []
    for light in lights:
        direction = [0, 0, 1] if light["at"][2] > 10000 else [0, 0, -1]
        hit, distance, surface = first_hit(triangles, light["at"], direction)
        assert owners[hit] == light["fixture_ref"] and materials[hit] == "glow"
        assert abs(distance - 18) < .003
        proof.append(dict(ref=light["ref"], owner=owners[hit], material=materials[hit],
                          source_offset=distance, surface=surface.tolist()))
    record = dict(status="private source-bound base; side-wall fixtures pending",
                  owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                  owner_mtl_sha256=MTL_SHA, owner_reading_sha256=READING_SHA,
                  triangles=len(triangles), profile_sha256=sha(profile),
                  lights_sha256=LIGHTS_SHA, physical_sources=[s["ref"] for s in virtual],
                  virtual_lights_disabled=[s["ref"] for s in virtual],
                  strip_face_hits=proof)
    (W / "room3d/qa/ROOM40E0_SOURCE_LIGHTING_20261025.json").write_text(
        json.dumps(record, indent=2) + "\n")
    print(json.dumps({"triangles": len(triangles), "strip_hits": len(proof),
                      "lights_sha256": LIGHTS_SHA}))


if __name__ == "__main__":
    main()
