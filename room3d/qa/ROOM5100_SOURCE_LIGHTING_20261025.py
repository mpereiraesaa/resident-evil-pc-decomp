#!/usr/bin/env python3
"""Bind the warehouse laboratory lighting to its installed lamps and panel."""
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

OBJ_SHA = "123b940e1be6e61a9d813c411347964f0a0779c9b25c665191ef0a77674a76f4"
CAMERAS_SHA = "d66cdb936f71cda542072795210eb75d2a23e5fdf722f06b4598968a40dfde11"
READING_SHA = "bd19e594ae986709cdd7f95b0a822880a21d202a249eedf038f7d84961c77ab3"
TUBES = ((123, 8000, -5100, 3300), (124, 6000, -5100, 8000),
         (125, 14000, -5100, 10200), (126, 22000, -6344, 14000))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM5100.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM5100" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room5100", "room5101"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room5100.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM5100.RDT")
    assert [light["ref"] for light in virtual] == [f"light.{i}" for i in range(5)]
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

    # Four visible pairs of long warm tubes, each sampled at three positions.
    for number, cx, cy, cz in TUBES:
        for tube, z in enumerate((cz - 105, cz + 105)):
            for index, x in enumerate((cx - 466.667, cx, cx + 466.667)):
                add(f"object.{number}.tube.{tube}.{index}", f"object.{number}", "strip",
                    [x, cy + 32, z], [0, -1, 0], "glow",
                    [1.0, .45, .20], .75, 8500, 45)

    # Two newly authored caged bulbs over the eastern aisle.
    for number, cx, cz in ((129, 21940, 11301), (132, 22072, 6671)):
        add(f"object.{number}.bulb", f"object.{number}", "bulb",
            [cx, -4768, cz], [0, -1, 0], "glow.bulb",
            [1.0, .48, .24], .65, 7000, 90)

    # The small pale control-box face is lit but does not turn green.
    for index, x in enumerate((11000, 11200)):
        add(f"object.47.panel.{index}", "object.47", "panel",
            [x, -2575, 4378], [0, 0, 1], "glow.panel",
            [.82, .86, .80], .24, 3000, 35)
    assert len(lights) == 28

    profile = W / "room3d/lighting/ROOM5100.toml"
    lines = ["# Warehouse laboratory: tube pairs, two caged bulbs, pale control panel.",
             'inherit = "_MANSION"', 'source = "ROOM5100"',
             'ambient = [0.180, 0.045, 0.018]', 'exposure = 1.55',
             'fog = [0.000001, 0.025, 0.026, 0.027, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for index in range(5):
        lines.extend(["", f'[override."light.{index}"]', 'enabled = false'])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM5100") == profile_path(profile.parent, "ROOM5101") == profile

    lab = R / "build/lighting-lab-5100-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM5100.toml").write_bytes(reading.read_bytes())
    for name in ("room5100", "room5101"):
        dst = lab / "built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and (src.name.startswith(name) or src.name == "room5100.mtl"):
                target = dst / src.name
                if not target.exists(): os.link(src, target)
        for line in (installed / "room5100.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists(): os.link(installed / texture, target)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (name + ".lights"))
        assert result["exported_lights"] == 28
    rig = lab / "built/room5100/room5100.lights"
    assert sha(rig) == sha(lab / "built/room5101/room5101.lights")
    receipt = dict(status="source-bound 28-source rig; native reviewed, install pending",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, profile_sha256=sha(profile),
                   lights_sha256=sha(rig), source_proof=proof,
                   original_paks=[dict(path=f"assets/USA/Stage5/RC510{i}.pak",
                                       sha256=sha(R / f"assets/USA/Stage5/RC510{i}.pak"))
                                  for i in range(8)])
    (W / "room3d/qa/ROOM5100_SOURCE_LIGHTING_20261025.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__": main()
