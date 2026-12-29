#!/usr/bin/env python3
"""Sample the installed study lamp and glazing for the return-visit rig."""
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
sys.path.insert(0, str(R / "tools"))
from ROOM5080_geometry_20261024 import first_hit
from room3d_mansion_lighting import export_profile, profile_path
from pak_view import PakDecoder, find_tims, parse_tim

OBJ_SHA = "591776a29f6487c0458dc55e9f2a27b3ba72ad5ce3aec4c0c17057981d57df58"
WINDOW_SAMPLES = (("window.0", x, y) for x in (2600, 3400, 3800)
                  for y in (-3600, -1850))
NARROW_SAMPLES = (("window.1", 6400, y) for y in (-3600, -1850))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def geometry(path):
    if sha(path) != OBJ_SHA:
        raise ValueError("6190 owner OBJ changed; resample installed sources")
    vertices, triangles, owners, materials = [], [], [], []
    owner = material = None
    for line in path.read_text().splitlines():
        if line.startswith("# obj "):
            owner = line.split()[2]
        elif line.startswith("v "):
            vertices.append(list(map(float, line.split()[1:4])))
        elif line.startswith("usemtl "):
            material = line.split()[1]
        elif line.startswith("f "):
            face = [int(token.split("/")[0]) - 1 for token in line.split()[1:]]
            for i in range(1, len(face) - 1):
                triangles.append([vertices[j] for j in (face[0], face[i], face[i + 1])])
                owners.append(owner)
                materials.append(material)
    return (np.asarray(triangles, np.float32).astype(np.float64),
            np.asarray(owners), np.asarray(materials))


def main():
    installed = R / "build/room3d-playtest/mods/Stage6"
    obj = installed / "room6190.obj"
    assert sha(obj) == sha(installed / "room6191.obj") == OBJ_SHA
    reading = R / "room3d/readings/ROOM6190.toml"
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM6190" and len(owner["window"]) == 2
    assert owner["shade"] == {"2": .008, "3": .012}
    assert len(owner["light"]) == 1
    triangles, owners, materials = geometry(obj)
    lights, proof = [], []

    centre = np.array([4850, -1210, 8750.], float)
    directions = ([0, 1, 0], [1, 1, 0], [-1, 1, 0], [0, 1, 1], [0, 1, -1])
    for index, direction in enumerate(directions):
        direction = np.asarray(direction, float)
        direction /= np.linalg.norm(direction)
        hit, _, surface = first_hit(triangles, centre + direction * 120, -direction)
        assert owners[hit] == "object.14" and materials[hit] == "glow"
        point = np.asarray(surface + direction * 2, np.float32).astype(float)
        again, gap, _ = first_hit(triangles, point, -direction)
        assert owners[again] == "object.14" and materials[again] == "glow" and abs(gap - 2) < .002
        lights.append(dict(ref=f"object.14.bulb.{index}", fixture_ref="object.14",
                           kind="lamp", at=point.tolist(), color=[1.0, .72, .45],
                           intensity=.32, range=5200, radius=40, flicker=0.0))
        proof.append(dict(ref=lights[-1]["ref"], owner="object.14", material="glow",
                          triangle=int(again), surface=np.asarray(surface).tolist(),
                          source_offset=float(gap)))

    for ref, x, y in (*WINDOW_SAMPLES, *NARROW_SAMPLES):
        hit, _, surface = first_hit(triangles, (x, y, 8400), (0, 0, 1))
        assert owners[hit] == ref and materials[hit] == "glass"
        point = np.asarray(surface + [0, 0, -2], np.float32).astype(float)
        again, gap, _ = first_hit(triangles, point, (0, 0, 1))
        assert owners[again] == ref and materials[again] == "glass" and abs(gap - 2) < .002
        index = sum(light["fixture_ref"] == ref for light in lights)
        lights.append(dict(ref=f"{ref}.pane.{index}", fixture_ref=ref,
                           kind="window", at=point.tolist(), color=[.50, .68, 1.0],
                           intensity=.16, range=6000, radius=180,
                           direction=[0, .22, -.97], cone=.45, flicker=0.0))
        proof.append(dict(ref=lights[-1]["ref"], owner=ref, material="glass",
                          triangle=int(again), surface=np.asarray(surface).tolist(),
                          source_offset=float(gap)))
    assert len(lights) == 13

    profile = W / "room3d/lighting/ROOM6190.toml"
    lab = R / "build/lighting-lab-6190-current"
    assert profile.exists() == (lab / "built").exists()
    lines = ["# Study desk/window source rig; dark-camera shades verified against RC1192/3.",
             'inherit = "_MANSION"', 'source = "ROOM6190"',
             'ambient = [0.090, 0.090, 0.110]', 'exposure = 1.30',
             'fog = [0.000001, 0.018, 0.022, 0.036, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for number in range(2):
        lines.extend(["", f'[override."window.{number}"]', "enabled = false"])
    lines.extend(["", '[override."object.14"]', "enabled = false"])
    for light in lights:
        lines.extend(["", "[[light]]"])
        keys = ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius")
        if "direction" in light:
            keys += ("direction", "cone")
        keys += ("flicker",)
        for key in keys:
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM6190") == profile_path(profile.parent, "ROOM6191") == profile

    (lab / "readings").mkdir(parents=True, exist_ok=True)
    if not (lab / "readings/ROOM6190.toml").exists():
        os.link(reading, lab / "readings/ROOM6190.toml")
    for room in ("room6190", "room6191"):
        dst = lab / "built" / room
        dst.mkdir(parents=True, exist_ok=True)
        for suffix in (".obj", ".cameras", ".proj"):
            if not (dst / (room + suffix)).exists():
                os.link(installed / (room + suffix), dst / (room + suffix))
        if not (dst / "room6190.mtl").exists():
            os.link(installed / "room6190.mtl", dst / "room6190.mtl")
        for line in (installed / "room6190.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                if not (dst / texture).exists():
                    os.link(installed / texture, dst / texture)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (room + ".lights"))
        assert result["exported_lights"] == 14
    rig = lab / "built/room6190/room6190.lights"
    assert sha(rig) == sha(lab / "built/room6191/room6191.lights")

    original = []
    for camera in range(4):
        pak = R / f"assets/USA/Stage1/RC119{camera}.pak"
        raw = PakDecoder(pak.read_bytes()).run()
        offsets = find_tims(raw)
        assert len(offsets) == 1
        pixels, width, height, _, _ = parse_tim(raw, offsets[0])
        assert (width, height) == (320, 240)
        original.append(dict(pak=str(pak.relative_to(R)), sha256=sha(pak),
                             rgb_sha256=hashlib.sha256(np.asarray(pixels, np.uint8).tobytes()).hexdigest()))
    receipt = dict(status="14-source desk/moonlight rig on published shade; native source review recorded separately",
                   owner_obj_sha256=OBJ_SHA, original_art=original, surface_samples=proof,
                   profile_sha256=sha(profile), lights_sha256=sha(rig), aliases_equal=True,
                   camera_shades=owner["shade"])
    (W / "room3d/qa/ROOM6190_SOURCE_LIGHTING_20261024.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
