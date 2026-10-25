#!/usr/bin/env python3
"""Bind the main lab's trial lights to its six tank cores and capsule."""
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

OBJ_SHA = "a5c72a3650a7ea1a95d580b039a334f0d266ea7202b2f1a12d1cec82910cf862"
CAMERAS_SHA = "2b79b1134c23ce513848622362d2eb0b7f0ce1568fc8aaf563cba37659b33a32"
READING_SHA = "030b14b9e95f9cfbaa8fd560a36a4b6a7e3d966931c5a4d7887c66ae99dd64db"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM5130.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM5130" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room5130", "room5131"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room5130.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM5130.RDT")
    assert [source["ref"] for source in virtual] == [f"light.{i}" for i in range(6)]

    lights, proof = [], []
    tanks = ((8400, 13000, "object.9"), (8400, 17500, "object.15"),
             (8400, 22300, "object.21"), (13000, 13000, "object.27"),
             (13000, 17500, "object.33"), (13000, 22300, "object.39"))
    for x, z, owner_ref in tanks:
        center = np.asarray([x, -2200, z], np.float32).astype(float)
        for sign, side in ((-1, "west"), (1, "east")):
            direction = np.asarray([sign, 0, 0], float)
            hit, offset, surface = first_hit(triangles, center, direction)
            assert owners[hit] == owner_ref and materials[hit] == "glow.tank"
            assert abs(offset - 640) < .003
            # Effective source sits just outside the clear 850-radius glass;
            # the emissive core is 260 units behind that source point.
            at = (center + direction * 900).tolist()
            ref = f"{owner_ref}.core.{side}"
            lights.append(dict(ref=ref, fixture_ref=owner_ref, kind="panel", at=at,
                               color=[.48, 1.0, .69], intensity=.72,
                               range=6300, radius=110, flicker=0.0))
            proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                              triangle=int(hit), surface=surface.tolist(),
                              core_radius=offset, source_offset=900-offset,
                              glass_radius=850))

    center = np.asarray([11600, -2600, 3800], np.float32).astype(float)
    for index, dx in enumerate((-600, 0, 600)):
        direction = np.asarray([dx, 0, (1150*1150-dx*dx) ** .5], float)
        direction /= np.linalg.norm(direction)
        hit, offset, surface = first_hit(triangles, center, direction)
        assert owners[hit] == "object.49" and materials[hit] == "glow.capsule"
        assert 1130 < offset < 1150
        at = (center + direction * 1240).tolist()
        ref = f"object.49.core.north.{index}"
        lights.append(dict(ref=ref, fixture_ref="object.49", kind="panel", at=at,
                           color=[1.0, .98, .83], intensity=1.15,
                           range=8000, radius=140, flicker=0.0))
        proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                          triangle=int(hit), surface=surface.tolist(),
                          core_radius=offset, source_offset=1240-offset))

    # The owner added two real diffuser faces, recessed behind cross louvres.
    # Put effective emitters below the louvre mouth and sample halfway between
    # their 700-unit crossbars, with one position moved to clear a duct.
    for owner_ref, z in (("object.73", 9900), ("object.96", 15900)):
        for index, x in enumerate((4750, 7550, 10350, 12450, 15250, 18000)):
            at = np.asarray([x, -5438, z], np.float32)
            hit, offset, surface = first_hit(triangles, at, [0, -1, 0])
            assert owners[hit] == owner_ref and materials[hit] == "glow"
            assert abs(offset - 74) < .003
            ref = f"{owner_ref}.diffuser.{index}"
            lights.append(dict(ref=ref, fixture_ref=owner_ref, kind="strip",
                               at=at.astype(float).tolist(), color=[.78, .90, 1.0],
                               intensity=.62, range=8500, radius=100, flicker=0.0))
            proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                              triangle=int(hit), surface=surface.tolist(),
                              source_offset=offset))

    profile = W / "room3d/lighting/ROOM5130.toml"
    lines = ["# Main lab: six tank cores, capsule, and two real louvred ceiling strips.",
             'inherit = "_MANSION"', 'source = "ROOM5130"',
             'ambient = [0.115, 0.135, 0.155]', 'exposure = 1.55',
             'fog = [0.000001, 0.019, 0.026, 0.030, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for index in range(6):
        lines += ["", f'[override."light.{index}"]', 'enabled = false']
    for light in lights:
        lines += ["", "[[light]]"]
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM5130") == profile_path(profile.parent, "ROOM5131") == profile

    lab = R / "build/lighting-lab-5130-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM5130.toml").write_bytes(reading.read_bytes())
    for name in ("room5130", "room5131"):
        dst = lab / "rebake-v2/built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and src.suffix not in (".lights", ".json") and (src.name.startswith(name) or src.name == "room5130.mtl"):
                target = dst / src.name
                if not target.exists(): os.link(src, target)
        for line in (installed / "room5130.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists(): os.link(installed / texture, target)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == 27
    rig = lab / "rebake-v2/built/room5130/room5130.lights"
    assert sha(rig) == sha(lab / "rebake-v2/built/room5131/room5131.lights")
    receipt = dict(status="private source-bound core and ceiling trial; native review and owner publication open",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, profile_sha256=sha(profile),
                   lights_sha256=sha(rig), source_proof=proof,
                   original_paks=[dict(path=f"assets/USA/Stage5/RC513{i}.pak",
                                       sha256=sha(R / f"assets/USA/Stage5/RC513{i}.pak"))
                                  for i in range(8)])
    (W / "room3d/qa/ROOM5130_SOURCE_LIGHTING_20261025.json").write_text(
        json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
