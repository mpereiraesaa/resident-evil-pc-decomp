#!/usr/bin/env python3
"""Bind lab B3 room B lighting to the sink bar and ceiling strip."""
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

OBJ_SHA = "a9beac43074de704d242e17d2f79063a990665df14ebd3579e54100b3534b740"
CAMERAS_SHA = "36e22c7ecb046535bb8f2676ff5e4ec401493913c0257e521a4d54942de412c2"
READING_SHA = "618255b74fe9a977f48a6c582dd95787abe7cde8d824f994c36cbd226b3c0b22"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM50A0.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM50A0" and owner["static_paint"] is True
    assert owner["shade"] == {"0": .19, "1": .2, "2": .16}
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room50a0", "room50a1"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room50a0.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM50A0.RDT")
    assert [source["ref"] for source in virtual] == ["light.0", "light.1"]
    samples = [
        ("object.5", "glow", [7050, -2900, 10650], [0, 0, 1], "strip", [1.0, .97, .87], .75, 4500, 90, 50),
        ("object.5", "glow", [7750, -2900, 10650], [0, 0, 1], "strip", [1.0, .97, .87], .75, 4500, 90, 50),
        ("object.26", "glow", [5000, -5100, 6300], [0, -1, 0], "strip", [1.0, .96, .87], 1.15, 7800, 110, 40),
        ("object.26", "glow", [6000, -5100, 6300], [0, -1, 0], "strip", [1.0, .96, .87], 1.15, 7800, 110, 40),
        ("object.11", "glow.blue", [8550, -2415, 2030], [0, 0, -1], "panel", [.24, .52, 1.0], .38, 1700, 65, 34),
    ]
    lights, proof = [], []
    counts = {}
    for fixture, material, point, direction, kind, color, intensity, reach, radius, distance in samples:
        at = np.asarray(point, np.float32)
        hit, offset, surface = first_hit(triangles, at, direction)
        assert owners[hit] == fixture and materials[hit] == material
        assert abs(offset - distance) < .003
        index = counts.get(fixture, 0)
        counts[fixture] = index + 1
        ref = f"{fixture}.emitter.{index}"
        lights.append(dict(ref=ref, fixture_ref=fixture, kind=kind,
                           at=at.astype(float).tolist(), color=color,
                           intensity=intensity, range=reach, radius=radius,
                           flicker=0.0))
        proof.append(dict(ref=ref, owner=fixture, material=material,
                          source_offset=offset, surface=surface.tolist()))
    profile = W / "room3d/lighting/ROOM50A0.toml"
    lines = ["# Lab B3 room B: sink bar stays lit when the ceiling strip switches off.",
             'inherit = "_MANSION"', 'source = "ROOM50A0"',
             'ambient = [0.270, 0.240, 0.190]', 'exposure = 1.70',
             'fog = [0.000001, 0.014, 0.011, 0.008, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    lines.extend(["", "[[camera_override]]", "cameras = [0, 1, 2]",
                  "ambient = [0.002, 0.002, 0.001]", "shade = 1.0",
                  'light_scale = { "object.26" = 0.0 }'])
    for source in virtual:
        lines.extend(["", '[override."' + source["ref"] + '"]', "enabled = false"])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM50A0") == profile_path(profile.parent, "ROOM50A1") == profile
    lab = R / "build/lighting-lab-50a0-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM50A0.toml").write_bytes(reading.read_bytes())
    for name in ("room50a0", "room50a1"):
        dst = lab / "trial-v1/built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and src.suffix not in (".lights", ".json") and (src.name.startswith(name) or src.name == "room50a0.mtl"):
                target = dst / src.name
                if target.exists() and sha(target) != sha(src): target.unlink()
                if not target.exists(): os.link(src, target)
        for line in (installed / "room50a0.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if target.exists() and sha(target) != sha(installed / texture): target.unlink()
                if not target.exists(): os.link(installed / texture, target)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == len(lights)
    rig = lab / "trial-v1/built/room50a0/room50a0.lights"
    assert sha(rig) == sha(lab / "trial-v1/built/room50a1/room50a1.lights")
    receipt = dict(status="source-bound; native review recorded separately",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, triangles=len(triangles),
                   profile_sha256=sha(profile), lights_sha256=sha(rig),
                   lights_off_camera_shades=owner["shade"],
                   native_review="room3d/qa/ROOM50A0_LIGHTING_NATIVE_20261025.md",
                   source_proof=proof)
    (W / "room3d/qa/ROOM50A0_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("triangles", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
