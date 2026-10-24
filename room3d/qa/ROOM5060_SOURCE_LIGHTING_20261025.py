#!/usr/bin/env python3
"""Bind the cryogenic lab lighting to the installed source surfaces."""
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

OBJ_SHA = "6513f0948fc7192077d4add49436de0e70ccfbdacd0f7710c9b200fbb507ed0c"
CAMERAS_SHA = "3558310c14b359ed3d1d12230eb5dc8689e9ef71dad4de140beb657557345654"
READING_SHA = "68c06e5dd415cb238191bb699545d720208bb0fbc48b1a8ac0453e231ad15aac"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM5060.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM5060" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room5060", "room5061"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room5060.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM5060.RDT")
    assert [source["ref"] for source in virtual] == [f"light.{i}" for i in range(3)]
    lights, proof = [], []

    def add(ref, fixture, kind, at, direction, material, color, intensity, reach, radius):
        at = np.asarray(at, np.float32).astype(float)
        hit, offset, surface = first_hit(triangles, at, direction)
        assert owners[hit] == fixture and materials[hit] == material
        assert abs(offset - 2) < .003
        lights.append(dict(ref=ref, fixture_ref=fixture, kind=kind,
                           at=at.tolist(), color=color, intensity=intensity,
                           range=reach, radius=radius, flicker=0.0))
        proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                          triangle=int(hit), surface=surface.tolist(), source_offset=offset))

    # Luminous back of the canister display, eight equal samples on its real
    # 7,300 by 3,200-unit panel. This replaces the old virtual canopy fill.
    for row, y in enumerate((-3500, -2000)):
        for column, x in enumerate((3400, 5000, 6600, 8200)):
            add(f"object.20.display.{row}.{column}", "object.20", "panel",
                [x, y, 11178], [0, 0, 1], "glow.display",
                [.68, .92, .76], .22, 6000, 85)

    # The long bright cryo cylinder is the visible source in cameras 0/1.
    # Both exposed sides contribute a bounded cool-green wash into the room.
    for side, origin_z, direction in (("north", 8000, [0, 0, -1]),
                                      ("south", 5000, [0, 0, 1])):
        ray = np.asarray(direction, float)
        for column, x in enumerate((9300, 9900, 10500, 11100, 11700, 12300)):
            hit, _, surface = first_hit(triangles, [x, -1700, origin_z], ray)
            assert owners[hit] == "object.5" and materials[hit] == "steel.cryo"
            at = np.asarray(surface - ray * 2, np.float32).astype(float)
            add(f"object.5.cryo.{side}.{column}", "object.5", "tube",
                at, ray, "steel.cryo", [.70, 1.0, .82], .20, 5500, 90)

    # The broad pendant shade has a real bottom face, above the west aisle.
    for index, (x, z) in enumerate(((7650, 8150), (8150, 8150),
                                   (7900, 7900), (7900, 8400))):
        add(f"object.38.pendant.{index}", "object.38", "pendant",
            [x, -4998, z], [0, -1, 0], "plastic.lamp",
            [.90, 1.0, .93], .20, 7000, 100)

    # Green EXIT lens on the north face of the southeast jut.
    for index, x in enumerate((15050, 15550)):
        add(f"object.1.exit.{index}", "object.1", "exit",
            [x, -4235, 3474], [0, 0, -1], "glow.green",
            [.30, .85, .45], .22, 3100, 45)
    assert len(lights) == 26

    profile = W / "room3d/lighting/ROOM5060.toml"
    lines = ["# Cryogenic lab: physical display, tube, pendant and EXIT sources.",
             'inherit = "_MANSION"', 'source = "ROOM5060"',
             'ambient = [0.120, 0.185, 0.140]', 'exposure = 2.10',
             'fog = [0.000001, 0.020, 0.028, 0.023, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for index in range(3):
        lines.extend(["", f'[override."light.{index}"]', 'enabled = false'])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity",
                    "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM5060") == profile_path(profile.parent, "ROOM5061") == profile

    lab = R / "build/lighting-lab-5060-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM5060.toml").write_bytes(reading.read_bytes())
    for name in ("room5060", "room5061"):
        dst = lab / "built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and (src.name.startswith(name) or src.name == "room5060.mtl"):
                target = dst / src.name
                if not target.exists():
                    os.link(src, target)
        for line in (installed / "room5060.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists():
                    os.link(installed / texture, target)
        exported = export_profile(profile, lab / "readings", R / "assets",
                                  dst / (name + ".lights"))
        assert exported["exported_lights"] == 26
    rig = lab / "built/room5060/room5060.lights"
    assert sha(rig) == sha(lab / "built/room5061/room5061.lights")
    receipt = dict(status="private 26-source cryogenic-lab candidate; native review pending",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, profile_sha256=sha(profile),
                   lights_sha256=sha(rig), source_proof=proof,
                   original_paks=[dict(path=f"assets/USA/Stage5/RC506{i}.pak",
                                       sha256=sha(R / f"assets/USA/Stage5/RC506{i}.pak"))
                                  for i in range(4)])
    (W / "room3d/qa/ROOM5060_SOURCE_LIGHTING_20261025.json").write_text(
        json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
