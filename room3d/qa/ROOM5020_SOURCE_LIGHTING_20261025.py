#!/usr/bin/env python3
"""Prove ROOM5020's two wall tubes and red door lamp against the installed OBJ."""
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

OBJ_SHA = "e784c7f673b6f1d5ba0ef1c7f6c63a6def4a54baa788a85c7759eef66c5cc8dd"
CAMERAS_SHA = "65df084e684017bb4630dca8ea2b1a416981add1d17798dbe1d6aece63b9a476"
READING_SHA = "906684b34c3954cbe40f980197c020b75b208b9d5537112e4ba8cbad7d0f83db"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM5020.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM5020" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room5020", "room5021"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room5020.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM5020.RDT")
    assert [source["ref"] for source in virtual] == ["light.0", "light.1"]

    lights, proof = [], []
    for fixture, x, ray in (("object.28", 2582, [-1, 0, 0]),
                            ("object.30", 8440, [1, 0, 0])):
        for index, z in enumerate((4650, 5500, 6350)):
            at = np.asarray([x, -3800, z], np.float32)
            hit, offset, surface = first_hit(triangles, at, ray)
            assert owners[hit] == fixture and materials[hit] == "glow"
            assert abs(offset - 2) < .003
            ref = f"{fixture}.tube.{index}"
            lights.append(dict(ref=ref, fixture_ref=fixture, kind="strip",
                               at=at.astype(float).tolist(), color=[.85, .93, 1.0],
                               intensity=.55, range=8000, radius=80, flicker=0.0))
            proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                              source_offset=offset, surface=surface.tolist()))
    for index, x in enumerate((5260, 5660)):
        at = np.asarray([x, -4570, 2442], np.float32)
        hit, offset, surface = first_hit(triangles, at, [0, 0, -1])
        assert owners[hit] == "object.1" and materials[hit] == "glow.red"
        assert abs(offset - 2) < .003
        ref = f"object.1.lens.{index}"
        lights.append(dict(ref=ref, fixture_ref="object.1", kind="panel",
                           at=at.astype(float).tolist(), color=[1.0, .12, .08],
                           intensity=.28, range=3000, radius=90, flicker=0.0))
        proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                          source_offset=offset, surface=surface.tolist()))

    profile = W / "room3d/lighting/ROOM5020.toml"
    lines = ["# The two wall tubes and red door lens are bound to real glow faces.",
             'inherit = "_MANSION"', 'source = "ROOM5020"',
             'ambient = [0.120, 0.135, 0.150]', 'exposure = 1.65',
             'fog = [0.000001, 0.015, 0.020, 0.025, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]', '', '[override."light.0"]',
             'enabled = false', '', '[override."light.1"]', 'enabled = false']
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity",
                    "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM5020") == profile_path(profile.parent, "ROOM5021") == profile

    lab = R / "build/lighting-lab-5020-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM5020.toml").write_bytes(reading.read_bytes())
    for name in ("room5020", "room5021"):
        dst = lab / "trial-v1/built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and src.suffix not in (".lights", ".json") and (src.name.startswith(name) or src.name == "room5020.mtl"):
                target = dst / src.name
                if not target.exists(): os.link(src, target)
        for line in (installed / "room5020.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists(): os.link(installed / texture, target)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == len(lights)
    rig = lab / "trial-v1/built/room5020/room5020.lights"
    assert sha(rig) == sha(lab / "trial-v1/built/room5021/room5021.lights")
    receipt = dict(status="private source-bound trial; native visual and performance review pending",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, triangles=len(triangles),
                   profile_sha256=sha(profile), lights_sha256=sha(rig),
                   source_proof=proof)
    (W / "room3d/qa/ROOM5020_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("triangles", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
