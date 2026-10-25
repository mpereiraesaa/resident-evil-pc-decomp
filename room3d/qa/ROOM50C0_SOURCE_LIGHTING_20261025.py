#!/usr/bin/env python3
"""Bind the B3 elevator corridor's lighting to its installed luminous meshes."""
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

OBJ_SHA = "2efdaa7918f6087b29bba63815209cf0199bb2e3b63da8bcc524abb6a7ebfeeb"
CAMERAS_SHA = "4c7a70f3d363200eaff10dc3a56b8058326e8e59554b89b8b5e5a82f7d74d766"
READING_SHA = "b69025ffd4701dead6213c61a363044a7198eddf1439101c3fab4e5f8006d9b6"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = Path(os.environ.get("ROOM50C0_OWNER_READING",
                                  W / "room3d/readings/ROOM50C0.toml"))
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM50C0" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room50c0", "room50c1"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room50c0.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM50C0.RDT")
    assert [source["ref"] for source in virtual] == [f"light.{i}" for i in range(6)]

    # Sources sit in front of their exact glow surfaces; the first ray hit
    # must be the owner fixture, not a corridor wall or another lamp.
    samples = [
        ("object.5", "flatart.8", [17440, -2000, 27800], [1, 0, 0], [1.0, .91, .73], 1.1, 7000, 150, 28),
        ("object.12", "glow.red", [4000, -2250, 16210], [0, 0, -1], [1.0, .25, .12], .24, 1900, 110, 30),
        ("object.14", "glow.red", [17230, -2050, 25450], [1, 0, 0], [1.0, .25, .12], .24, 1900, 100, 30),
        ("object.16", "glow.green", [10500, -1100, 13150], [-1, 0, 0], [.35, .75, .53], .13, 2500, 90, 30),
        ("object.18", "glow.green", [11750, -1100, 30180], [0, 0, 1], [.35, .75, .53], .13, 2500, 90, 50),
    ]
    ceilings = [
        (21, 11600, 6000, -5100), (22, 13600, 6000, -5100),
        (23, 11600, 12000, -5100), (24, 13600, 12000, -5100),
        (25, 11600, 18000, -5100), (26, 13600, 18000, -5100),
        (27, 11600, 23500, -5100), (28, 13600, 23500, -5100),
        (29, 6000, 17600, -5732), (30, 14000, 27700, -5100),
    ]
    for index, x, z, y in ceilings:
        samples.append((f"object.{index}", "glow", [x, y, z], [0, -1, 0],
                        [.78, .91, 1.0], .60, 6400, 180, 50))

    lights, proof = [], []
    for fixture, material, point, direction, color, intensity, reach, radius, distance in samples:
        at = np.asarray(point, np.float32)
        hit, offset, surface = first_hit(triangles, at, direction)
        assert owners[hit] == fixture and materials[hit] == material
        assert abs(offset - distance) < .003
        ref = fixture + ".emitter"
        lights.append(dict(ref=ref, fixture_ref=fixture, kind="bulb",
                           at=at.astype(float).tolist(), color=color,
                           intensity=intensity, range=reach, radius=radius,
                           flicker=0.0))
        proof.append(dict(ref=ref, owner=fixture, material=material,
                          source_offset=offset, surface=surface.tolist()))

    profile = W / "room3d/lighting/ROOM50C0.toml"
    lines = ["# Ten ceiling discs, two alarms, two EXIT faces and cam7 lift plate.",
             'inherit = "_MANSION"', 'source = "ROOM50C0"',
             'ambient = [0.045, 0.060, 0.067]', 'exposure = 1.50',
             'fog = [0.000001, 0.010, 0.017, 0.019, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    lines.extend(['', '[[camera_override]]',
                  'cameras = [0, 1, 2, 3, 4, 5, 6]',
                  'light_scale = { "object.5" = 0.0 }'])
    for source in virtual:
        lines.extend(["", '[override."' + source["ref"] + '"]', "enabled = false"])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity",
                    "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM50C0") == profile_path(profile.parent, "ROOM50C1") == profile

    lab = R / "build/lighting-lab-50c0-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM50C0.toml").write_bytes(reading.read_bytes())
    for name in ("room50c0", "room50c1"):
        dst = lab / "trial-v2/built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and src.suffix not in (".lights", ".json") and (
                    src.name.startswith(name) or src.name == "room50c0.mtl"):
                target = dst / src.name
                if not target.exists(): os.link(src, target)
        for line in (installed / "room50c0.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists(): os.link(installed / texture, target)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == len(lights)
    rig = lab / "trial-v2/built/room50c0/room50c0.lights"
    assert sha(rig) == sha(lab / "trial-v2/built/room50c1/room50c1.lights")
    receipt = dict(status="private source-bound trial; owner publication/native review pending",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, triangles=len(triangles),
                   profile_sha256=sha(profile), lights_sha256=sha(rig),
                   native_review="room3d/qa/ROOM50C0_LIGHTING_NATIVE_20261025.md",
                   source_proof=proof)
    (W / "room3d/qa/ROOM50C0_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("triangles", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
