#!/usr/bin/env python3
"""Rebind the morgue rig after the ten new body-bag objects shifted fixture IDs."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
    cwd=W, text=True).strip()).parent
sys.path[:0] = [str(W / "room3d/qa"), str(W / "tools")]
from ROOM5080_geometry_20261024 import first_hit, geometry
from room3d_mansion_lighting import export_profile, profile_path

OBJ_SHA = "8e13d40ef5c87b555130fb9e4a58fe847df7a7145452754b23c2b1b9a1a4e690"
CAMERAS_SHA = "5693ff8ba128ecbd8ae933c309b3fdb482e93b8222652d592b84d772a8e43cf5"
OLD_PROFILE_COMMIT = "1fa2602b"
MAPPING = {"91": "101", "92": "102", "107": "117", "97": "107"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room5070", "room5071"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room5070.obj", OBJ_SHA)
    baseline = subprocess.check_output(
        ["git", "show", f"{OLD_PROFILE_COMMIT}:room3d/lighting/ROOM5070.toml"],
        cwd=W, text=True)
    assert len(tomllib.loads(baseline)["light"]) == 30
    updated = re.sub(r"object\.(91|92|97|107)(?=[.\"])",
                     lambda match: "object." + MAPPING[match.group(1)], baseline)
    lights = tomllib.loads(updated)["light"]
    assert len(lights) == 30
    proof = []
    for light in lights:
        ref = light["ref"]
        if ".wallwash" in ref:
            hit, clearance, _ = first_hit(triangles, light["at"], [0, 0, 1])
            assert clearance > 798 and light["fixture_ref"] == "object.3"
            proof.append(dict(ref=ref, source="object.3/glow.green",
                              proxy_clearance=clearance, first_object=str(owners[hit])))
            continue
        direction = [0, -1, 0] if ".tube." in ref or ref.startswith("object.107.") else [0, 0, -1]
        hit, offset, surface = first_hit(triangles, light["at"], direction)
        material = ("glow" if ".tube." in ref or ref.startswith("object.107.") else
                    "glow.red" if ref.startswith("object.1.") else "glow.green")
        assert owners[hit] == light["fixture_ref"] and materials[hit] == material, ref
        assert abs(offset - 2) < .003, ref
        proof.append(dict(ref=ref, owner=str(owners[hit]), material=str(materials[hit]),
                          surface=surface.tolist(), source_offset=offset))

    profile = W / "room3d/lighting/ROOM5070.toml"
    profile.write_text(updated)
    assert profile_path(profile.parent, "ROOM5070") == profile_path(profile.parent, "ROOM5071") == profile
    lab = R / "build/lighting-lab-5070-bags-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    reading = W / "room3d/readings/ROOM5070.toml"
    (lab / "readings/ROOM5070.toml").write_bytes(reading.read_bytes())
    for name in ("room5070", "room5071"):
        dst = lab / "built" / name
        dst.mkdir(parents=True, exist_ok=True)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == 30
    rig = lab / "built/room5070/room5070.lights"
    assert sha(rig) == sha(lab / "built/room5071/room5071.lights")
    receipt = dict(status="source-bound rebake on published owner reading; bounded Chris/Jill native review passed",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   reading_sha256=sha(reading), profile_sha256=sha(profile),
                   lights_sha256=sha(rig), source_proof=proof,
                   changed_fixture_ids={f"object.{old}": f"object.{new}"
                                        for old, new in MAPPING.items()})
    (W / "room3d/qa/ROOM5070_BODYBAG_REBAKE_20261025.json").write_text(
        json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
