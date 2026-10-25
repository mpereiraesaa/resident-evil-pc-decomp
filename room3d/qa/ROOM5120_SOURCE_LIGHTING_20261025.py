#!/usr/bin/env python3
"""Sample the installed cell's louvred ceiling diffuser for lighting."""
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
sys.path.insert(0, str(W / "room3d/qa"))
sys.path.insert(0, str(W / "tools"))
from ROOM5080_geometry_20261024 import first_hit, geometry
from room3d_mansion_lighting import collect_sources, export_profile, profile_path

OBJ_SHA = "580f86d8b172c79814be5dc7a330923d28f9e3181f8a2664144d093421331ffa"
CAMERAS_SHA = "1a1305ea6c1975c680568fd47aa014789fa05a2db22cf70c5ca3bf0881342a72"
READING_SHA = "fb15acfb9b872e60271149bcce3c10af7aa8f2c38cccbd36fcc2613fcd3ed001"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM5120.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM5120" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room5120", "room5121"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room5120.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM5120.RDT")
    assert [source["ref"] for source in virtual] == ["light.0"]
    points = ((4750, 6400), (5050, 6800), (5150, 6400), (5450, 6800))
    lights, proof = [], []
    for index, (x, z) in enumerate(points):
        # The luminous face is at -4612, but the three opaque louvres extend
        # down to -4560. Place the effective light just below their mouth so
        # rays can leave the fixture rather than being occluded inside it.
        at = np.asarray([x, -4538, z], np.float32).astype(float)
        hit, offset, surface = first_hit(triangles, at, [0, -1, 0])
        assert owners[hit] == "object.42" and materials[hit] == "glow"
        assert abs(offset - 74) < .003
        ref = f"object.42.diffuser.{index}"
        lights.append(dict(ref=ref, fixture_ref="object.42", kind="panel",
                           at=at.tolist(), color=[.85, .92, 1.0],
                           intensity=.23, range=6500, radius=90, flicker=0.0))
        proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                          triangle=int(hit), surface=surface.tolist(), source_offset=offset))
    # Camera 2 sees the west wall washed by this fixture while the floor stays
    # dark. A directed sample reproduces that real lamp spill without raising
    # every surface as the uniform four-source V3 did.
    wash = np.asarray([4750, -4200, 6600], np.float32).astype(float)
    hit, offset, surface = first_hit(triangles, wash, [0, -1, 0])
    assert owners[hit] == "object.42" and materials[hit] == "glow"
    assert abs(offset - 412) < .003
    lights.append(dict(ref="object.42.diffuser.west_wall", fixture_ref="object.42",
                       kind="panel", at=wash.tolist(), color=[.85, .92, 1.0],
                       intensity=2.4, range=7500, radius=90, flicker=0.0,
                       direction=[-.93, .37, 0.0], cone=.5))
    proof.append(dict(ref=lights[-1]["ref"], owner=owners[hit],
                      material=materials[hit], triangle=int(hit),
                      surface=surface.tolist(), source_offset=offset))

    profile = W / "room3d/lighting/ROOM5120.toml"
    lines = ["# Cell: four samples just below the real louvred ceiling diffuser.",
             'inherit = "_MANSION"', 'source = "ROOM5120"',
             'ambient = [0.100, 0.120, 0.140]', 'exposure = 1.75',
             'fog = [0.000001, 0.017, 0.022, 0.027, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]', '', '[override."light.0"]', 'enabled = false']
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker", "direction", "cone"):
            if key in light: lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM5120") == profile_path(profile.parent, "ROOM5121") == profile

    lab = R / "build/lighting-lab-5120-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM5120.toml").write_bytes(reading.read_bytes())
    for name in ("room5120", "room5121"):
        dst = lab / "rebake-owner-v2/built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and src.suffix not in (".lights", ".json") and (src.name.startswith(name) or src.name == "room5120.mtl"):
                target = dst / src.name
                if not target.exists(): os.link(src, target)
        for line in (installed / "room5120.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists(): os.link(installed / texture, target)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == 5
    rig = lab / "rebake-owner-v2/built/room5120/room5120.lights"
    assert sha(rig) == sha(lab / "rebake-owner-v2/built/room5121/room5121.lights")
    receipt = dict(status="source-bound cell diffuser and west-wall bounce; native cameras and free views reviewed",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, profile_sha256=sha(profile),
                   lights_sha256=sha(rig), source_proof=proof,
                   original_paks=[dict(path=f"assets/USA/Stage5/RC512{i}.pak",
                                       sha256=sha(R / f"assets/USA/Stage5/RC512{i}.pak"))
                                  for i in range(4)])
    (W / "room3d/qa/ROOM5120_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__": main()
