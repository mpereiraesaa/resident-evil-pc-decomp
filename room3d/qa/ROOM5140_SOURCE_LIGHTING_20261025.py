#!/usr/bin/env python3
"""Bind main-lab-entry light samples to the installed luminous faces."""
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

OBJ_SHA = "43039267599dc7304d8202cbbc31cb9aa3ba99f919ebac6fcdd849e779006106"
CAMERAS_SHA = "2d8e53bfeaf59462d7f73a2a818968e2292ad6f30f7b276945aeebc5d494e26e"
READING_SHA = "76e1242afef030cbc785eef442d9a59a82d5900de2fc72f16ac85e93956580df"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM5140.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM5140" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room5140", "room5141"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room5140.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM5140.RDT")
    assert [source["ref"] for source in virtual] == ["light.0", "light.1", "light.2", "light.3"]
    samples = [
        ("object.1", "glow", [13680, -4080, 9600], [1, 0, 0], "panel", [.90, .94, 1.0], .95, 8000, 90, 28),
        ("object.1", "glow", [13680, -4080, 10400], [1, 0, 0], "panel", [.90, .94, 1.0], .95, 8000, 90, 28),
        ("object.6", "glow.red", [3600, -3890, 2000], [0, 0, -1], "panel", [1.0, .22, .22], .28, 3500, 80, 54),
        ("object.18", "glow", [3150, -4100, 11300], [0, -1, 0], "strip", [.88, .94, 1.0], .68, 6500, 100, 40),
        ("object.18", "glow", [4050, -4100, 11300], [0, -1, 0], "strip", [.88, .94, 1.0], .68, 6500, 100, 40),
        ("object.19", "glow", [3150, -4100, 4500], [0, -1, 0], "strip", [.88, .94, 1.0], .68, 6500, 100, 40),
        ("object.19", "glow", [4050, -4100, 4500], [0, -1, 0], "strip", [.88, .94, 1.0], .68, 6500, 100, 40),
        ("object.20", "glow", [8550, -4100, 10000], [0, -1, 0], "strip", [.88, .94, 1.0], .68, 6500, 100, 40),
        ("object.20", "glow", [9450, -4100, 10000], [0, -1, 0], "strip", [.88, .94, 1.0], .68, 6500, 100, 40),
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
    gate_light_clearance = []
    for point in ([13680, -4080, 9600], [13680, -4080, 10400]):
        for target in ([12000, 0, 10000], [9000, 0, 10000]):
            at = np.asarray(point, np.float32)
            ray = np.asarray(target, np.float32) - at
            ray /= np.linalg.norm(ray)
            hit, offset, surface = first_hit(triangles, at, ray)
            assert owners[hit] == "zone.1" and materials[hit] == "concrete.floor"
            assert offset > 4000
            gate_light_clearance.append(dict(source=point, target=target,
                                   first_hit=owners[hit], material=materials[hit],
                                   distance=offset, surface=surface.tolist()))
    profile = W / "room3d/lighting/ROOM5140.toml"
    lines = ["# Main lab entry: gate light box, red door sign, three ceiling strips.",
             'inherit = "_MANSION"', 'source = "ROOM5140"',
             'ambient = [0.090, 0.095, 0.105]', 'exposure = 1.55',
             'fog = [0.000001, 0.012, 0.018, 0.024, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for source in virtual:
        lines.extend(["", '[override."' + source["ref"] + '"]', "enabled = false"])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM5140") == profile_path(profile.parent, "ROOM5141") == profile
    lab = R / "build/lighting-lab-5140-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM5140.toml").write_bytes(reading.read_bytes())
    for name in ("room5140", "room5141"):
        dst = lab / "trial-v1/built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and src.suffix not in (".lights", ".json") and (src.name.startswith(name) or src.name == "room5140.mtl"):
                target = dst / src.name
                if not target.exists(): os.link(src, target)
        for line in (installed / "room5140.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists(): os.link(installed / texture, target)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == len(lights)
    rig = lab / "trial-v1/built/room5140/room5140.lights"
    assert sha(rig) == sha(lab / "trial-v1/built/room5141/room5141.lights")
    receipt = dict(status="private source-bound trial; gate light clearance verified",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, triangles=len(triangles),
                   profile_sha256=sha(profile), lights_sha256=sha(rig),
                   source_proof=proof, gate_light_clearance=gate_light_clearance)
    (W / "room3d/qa/ROOM5140_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("triangles", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
