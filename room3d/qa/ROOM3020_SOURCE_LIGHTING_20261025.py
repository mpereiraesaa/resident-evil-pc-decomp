#!/usr/bin/env python3
"""Verify the Falls light rig against its installed grated aperture."""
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

OBJ_SHA = "0df24207cb698ba9142257619931ea03ae574a8a5311c69380a5a382e053fb27"
CAMERAS_SHA = "9a6fd7848dc678b0ea688e4c2c41ec3afbd967a5ededa1844b29e2d3215ef0f3"
READING_SHA = "d5783dd10f889cf13c474c86aa0ae2e5c04f399936898553756d61d7339b2455"
LIGHTS_SHA = "50212b5befd3aa76b87afe1f05fd6d2e18dc199dbfa98a4e2817fbe406cab291"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM3020.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM3020" and owner["static_paint"] is True
    assert owner["materials"]["water"] == {
        "color": [0.05, 0.08, 0.07], "surface": [0.08, 0.0, 0.0, 0.0]}
    staged = R / "build/lighting-lab-3020-current/native-fixtures"
    for name in ("room3020", "room3021"):
        assert sha(staged / name / (name + ".obj")) == OBJ_SHA
        assert sha(staged / name / (name + ".cameras")) == CAMERAS_SHA
    profile = W / "room3d/lighting/ROOM3020.toml"
    assert profile_path(profile.parent, "ROOM3020") == profile
    assert profile_path(profile.parent, "ROOM3021") == profile
    sources = collect_sources(owner, R / "assets/USA/Stage3/ROOM3020.RDT")
    assert [source["ref"] for source in sources] == ["light.0", "light.1", "window.0"]
    assert sources[2]["emitter_rectangle"]["centre"] == [14400.0, -6050.0, 27392.0]
    lab = R / "build/lighting-lab-3020-current"
    export = []
    for name in ("room3020", "room3021"):
        out = lab / "native-fixtures" / name / (name + ".lights")
        result = export_profile(profile, W / "room3d/readings", R / "assets", out)
        assert result["exported_lights"] == 16
        assert sha(out) == LIGHTS_SHA
        export.append(result)
    assert sha(staged / "room3020/room3020.lights") == sha(staged / "room3021/room3021.lights")
    triangles, owners, materials = geometry(staged / "room3020/room3020.obj", OBJ_SHA)
    window_hits = []
    for light in export[0]["exported_sources"]:
        if light["kind"] != "window":
            continue
        point = np.asarray(light["at"], np.float32)
        hit, offset, surface = first_hit(triangles, point, [0, 0, 1])
        assert owners[hit] == "window.0" and materials[hit] == "grating"
        assert abs(offset - 8.0) < .003
        window_hits.append(dict(ref=light["ref"], owner=owners[hit],
                                material=materials[hit], surface=surface.tolist(),
                                source_offset=offset))
    assert len(window_hits) == 9
    record = dict(status="source-bound and native-reviewed; installation recorded separately",
                  owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                  owner_reading_sha256=READING_SHA, triangles=len(triangles),
                  profile_sha256=sha(profile), lights_sha256=LIGHTS_SHA,
                  physical_sources=[source["ref"] for source in sources],
                  window_hits=window_hits,
                  virtual_lights_disabled=["light.0", "light.1"])
    (W / "room3d/qa/ROOM3020_SOURCE_LIGHTING_20261025.json").write_text(
        json.dumps(record, indent=2) + "\n")
    print(json.dumps({"triangles": len(triangles), "window_hits": len(window_hits),
                      "lights_sha256": LIGHTS_SHA}))


if __name__ == "__main__":
    main()
