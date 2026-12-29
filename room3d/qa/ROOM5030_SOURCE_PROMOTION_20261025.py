#!/usr/bin/env python3
"""Reprove the installed B2 stairway rig before promoting its source profile."""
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

OBJ_SHA = "5a2af94b42c449c00bf0bb977ed170b170dbcea90b19c77c879a349924f7c5f0"
CAMERAS_SHA = "c165506736389291ea1c2a54c1a51e38182163fd80a374a6fb84f54c2213e068"
READING_SHA = "4bc272367c4e56e36a9a9cbe06d287bc294707263d1ba5420682739c68a91e08"
RIG_SHA = "9cf9c0c65d1638fb0e65553d5836d9f01f681abd81a55f097848eee77ac202b9"
CACHE_SHA = "d2eed7fa2e913463be2a305247237e4d86732871c338f99caaafa55fb23559cc"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM5030.toml"
    profile = W / "room3d/lighting/ROOM5030.toml"
    assert sha(reading) == READING_SHA
    assert profile_path(profile.parent, "ROOM5030") == profile_path(profile.parent, "ROOM5031") == profile
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room5030", "room5031"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
        assert sha(installed / (name + ".lights")) == RIG_SHA
    triangles, owners, materials = geometry(installed / "room5030.obj", OBJ_SHA)
    assert len(triangles) == 9952
    data = tomllib.loads(profile.read_text())
    lights = data["light"]
    assert len(lights) == 38
    virtual = collect_sources(tomllib.loads(reading.read_text()), R / "assets/USA/Stage5/ROOM5030.RDT")
    assert [entry["ref"] for entry in virtual] == ["light.0", "light.1", "light.2", "light.3"]
    assert all(data["override"][entry["ref"]]["enabled"] is False for entry in virtual)
    proof = []
    for light in lights:
        is_sign = light["fixture_ref"] == "object.53"
        direction = [0, 0, -1] if is_sign else [0, -1, 0]
        hit, offset, surface = first_hit(triangles, np.asarray(light["at"], np.float32), direction)
        assert owners[hit] == light["fixture_ref"], light["ref"]
        assert materials[hit] == ("flatart.7" if is_sign else "glow"), light["ref"]
        assert abs(offset - (12 if is_sign else 2)) < .005, light["ref"]
        proof.append(dict(ref=light["ref"], owner=str(owners[hit]),
                          material=str(materials[hit]), source_offset=offset,
                          surface=surface.tolist()))
    lab = R / "build/lighting-lab-5030-promote-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM5030.toml").write_bytes(reading.read_bytes())
    rigs = []
    for name in ("room5030", "room5031"):
        out = lab / name / (name + ".lights")
        out.parent.mkdir(parents=True, exist_ok=True)
        result = export_profile(profile, lab / "readings", R / "assets", out)
        assert result["exported_lights"] == 38 and sha(out) == RIG_SHA
        rigs.append(sha(out))
    assert rigs[0] == rigs[1]
    cache = R / "build/room3d-playtest/lighting-cache/room-v1-96c8e00a-7d2818e0.bin"
    assert sha(cache) == CACHE_SHA
    receipt = dict(status="source profile reproduces installed six-fitting rig; native review recorded in existing install receipt",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, triangles=len(triangles),
                   profile_sha256=sha(profile), installed_rig_sha256=RIG_SHA,
                   installed_cache_sha256=CACHE_SHA, source_proof=proof,
                   existing_install_receipt="room3d/qa/ROOM5030_LIGHTING_INSTALL_20261024.json")
    (W / "room3d/qa/ROOM5030_SOURCE_PROMOTION_20261025.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("triangles", "profile_sha256", "installed_rig_sha256")}, indent=2))


if __name__ == "__main__":
    main()
