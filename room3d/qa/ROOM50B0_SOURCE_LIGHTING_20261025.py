#!/usr/bin/env python3
"""Bind the cell-entry room lights to installed glow faces."""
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

OBJ_SHA = "919a8821079e3f373e0af8252de56417ec7d52ab188c6f5a54eb5ef868e4776c"
CAMERAS_SHA = "26859b5312a226f4722e43cdb0f0da81a576c74ee72b5fe3daa0e2198b600684"
READING_SHA = "0879d6537b8dc388f6024bb9a2bbf024be96d53a5fb9ff5f8662e09751a83277"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM50B0.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM50B0" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room50b0", "room50b1"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room50b0.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM50B0.RDT")
    assert [source["ref"] for source in virtual] == ["light.0", "light.1", "light.2"]
    samples = [
        ("object.6", "glow.amber", [2152, -3500, 8500], [-1, 0, 0], "bulb", [1.0, .50, .17], .20, 2800, 100),
        ("object.7", "glow", [1962, -700, 6400], [-1, 0, 0], "bulb", [.72, .90, 1.0], .15, 2600, 70),
        ("object.8", "glow", [1962, -700, 8900], [-1, 0, 0], "bulb", [.72, .90, 1.0], .15, 2600, 70),
        ("object.9", "glow", [1962, -700, 11100], [-1, 0, 0], "bulb", [.72, .90, 1.0], .15, 2600, 70),
        ("object.10", "glow", [8364, -400, 14762], [0, 0, -1], "bulb", [.72, .90, 1.0], .15, 2600, 70),
        ("object.11", "glow", [13259, -400, 14762], [0, 0, -1], "bulb", [.72, .90, 1.0], .15, 2600, 70),
        ("object.16", "glow", [4000, -4148, 5000], [0, -1, 0], "bulb", [.82, .93, 1.0], .85, 6800, 180),
        ("object.17", "glow", [4000, -4148, 10500], [0, -1, 0], "bulb", [.82, .93, 1.0], .85, 6800, 180),
        ("object.18", "glow", [4000, -4148, 16800], [0, -1, 0], "bulb", [.82, .93, 1.0], .85, 6800, 180),
        ("object.19", "glow", [9000, -4148, 17100], [0, -1, 0], "bulb", [.82, .93, 1.0], .85, 6800, 180),
        ("object.20", "glow", [12500, -4148, 17100], [0, -1, 0], "bulb", [.82, .93, 1.0], .85, 6800, 180),
    ]
    lights, proof = [], []
    for fixture, material, point, direction, kind, color, intensity, reach, radius in samples:
        at = np.asarray(point, np.float32)
        hit, offset, surface = first_hit(triangles, at, direction)
        assert owners[hit] == fixture and materials[hit] == material
        assert abs(offset - 2) < .003
        ref = fixture + ".emitter"
        lights.append(dict(ref=ref, fixture_ref=fixture, kind=kind,
                           at=at.astype(float).tolist(), color=color,
                           intensity=intensity, range=reach, radius=radius,
                           flicker=0.0))
        proof.append(dict(ref=ref, owner=fixture, material=material,
                          source_offset=offset, surface=surface.tolist()))
    profile = W / "room3d/lighting/ROOM50B0.toml"
    lines = ["# Five ceiling discs, five low wall lamps and one amber beacon.",
             'inherit = "_MANSION"', 'source = "ROOM50B0"',
             'ambient = [0.085, 0.100, 0.115]', 'exposure = 1.50',
             'fog = [0.000001, 0.012, 0.018, 0.024, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for source in virtual:
        lines.extend(["", '[override."' + source["ref"] + '"]', "enabled = false"])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity",
                    "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM50B0") == profile_path(profile.parent, "ROOM50B1") == profile
    lab = R / "build/lighting-lab-50b0-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM50B0.toml").write_bytes(reading.read_bytes())
    for name in ("room50b0", "room50b1"):
        dst = lab / "trial-v1/built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and src.suffix not in (".lights", ".json") and (src.name.startswith(name) or src.name == "room50b0.mtl"):
                target = dst / src.name
                if not target.exists(): os.link(src, target)
        for line in (installed / "room50b0.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists(): os.link(installed / texture, target)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == len(lights)
    rig = lab / "trial-v1/built/room50b0/room50b0.lights"
    assert sha(rig) == sha(lab / "trial-v1/built/room50b1/room50b1.lights")
    receipt = dict(status="source-bound and native-reviewed; installation recorded separately",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, triangles=len(triangles),
                   profile_sha256=sha(profile), lights_sha256=sha(rig),
                   source_proof=proof)
    (W / "room3d/qa/ROOM50B0_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("triangles", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
