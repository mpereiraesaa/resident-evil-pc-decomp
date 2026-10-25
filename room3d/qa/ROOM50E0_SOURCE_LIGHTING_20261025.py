#!/usr/bin/env python3
"""Bind lab save-room lighting to its two wall tubes and desk lamp."""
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

OBJ_SHA = "545eff583ab871d03b01b3b03b100efc5cceb7f1a313ddad9df71275c8145a20"
CAMERAS_SHA = "1711531b23e24e5724e6854ff3dc3d7ca1909e32da16e662df5f1f5ac3286863"
READING_SHA = "04fc65bc6e640a1caa2810713ef08d53deb43e8113a7af406a1655e053f48f8b"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM50E0.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM50E0" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room50e0", "room50e1"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room50e0.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM50E0.RDT")
    assert [light["ref"] for light in virtual] == [f"light.{i}" for i in range(3)]
    lights, proof = [], []

    def add(ref, fixture, kind, at, direction, material, color, intensity, reach, radius):
        at = np.asarray(at, np.float32).astype(float)
        hit, offset, surface = first_hit(triangles, at, direction)
        assert owners[hit] == fixture and materials[hit] == material, (ref, owners[hit], materials[hit])
        assert abs(offset - 2) < .003, (ref, offset)
        lights.append(dict(ref=ref, fixture_ref=fixture, kind=kind,
                           at=at.tolist(), color=color, intensity=intensity,
                           range=reach, radius=radius, flicker=0.0))
        proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                          triangle=int(hit), surface=surface.tolist(), source_offset=offset))

    # Three samples on each 1700-unit wall diffuser; each ray hits the real
    # fixture face from 2 units inside the room.
    for fixture, x, direction in (("object.32", 1922, [-1, 0, 0]),
                                  ("object.33", 9478, [1, 0, 0])):
        for index, z in enumerate((7900, 8450, 9000)):
            add(f"{fixture}.tube.{index}", fixture, "strip",
                [x, -4825, z], direction, "glow",
                [.88, .94, 1.0], .95, 7500, 45)

    # One small warm source is visible on the desk lamp's underside.
    add("object.5.desk-lamp", "object.5", "lamp",
        [3450, -2110, 10350], [0, -1, 0], "glow",
        [1.0, .84, .66], .42, 4000, 35)
    assert len(lights) == 7

    profile = W / "room3d/lighting/ROOM50E0.toml"
    lines = ["# Lab save room: two cool wall tubes and one warm desk lamp.",
             'inherit = "_MANSION"', 'source = "ROOM50E0"',
             'ambient = [0.350, 0.350, 0.330]', 'exposure = 1.70',
             'fog = [0.000001, 0.025, 0.027, 0.029, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for index in range(3):
        lines.extend(["", f'[override."light.{index}"]', 'enabled = false'])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM50E0") == profile_path(profile.parent, "ROOM50E1") == profile

    lab = R / "build/lighting-lab-50e0-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM50E0.toml").write_bytes(reading.read_bytes())
    for name in ("room50e0", "room50e1"):
        dst = lab / "rebake-owner-v2/built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and src.suffix not in (".lights", ".json") and (src.name.startswith(name) or src.name == "room50e0.mtl"):
                target = dst / src.name
                if not target.exists():
                    os.link(src, target)
        for line in (installed / "room50e0.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists():
                    os.link(installed / texture, target)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == 7
    rig = lab / "rebake-owner-v2/built/room50e0/room50e0.lights"
    assert sha(rig) == sha(lab / "rebake-owner-v2/built/room50e1/room50e1.lights")
    receipt = dict(status="source-bound lab save-room lighting; native cameras and free views reviewed",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, profile_sha256=sha(profile),
                   lights_sha256=sha(rig), source_proof=proof,
                   original_paks=[dict(path=f"assets/USA/Stage5/RC50E{i}.pak",
                                       sha256=sha(R / f"assets/USA/Stage5/RC50E{i}.pak"))
                                  for i in range(2)])
    (W / "room3d/qa/ROOM50E0_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
