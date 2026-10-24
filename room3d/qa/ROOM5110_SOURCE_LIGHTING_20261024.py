#!/usr/bin/env python3
"""Export fixture-surface lights from the installed power-room mesh."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
import numpy as np

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
    cwd=W, text=True).strip()).parent
sys.path.insert(0, str(W / "room3d/qa"))
sys.path.insert(0, str(R / "tools"))
from ROOM5080_geometry_20261024 import first_hit
from room3d_mansion_lighting import export_profile, profile_path
from pak_view import PakDecoder, find_tims, parse_tim

OBJ_SHA = "2723cd0a9066e7b6dad2d9d996fe64e1ab702fd8db297eecd010af6a064cc7b3"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def geometry(path):
    if sha(path) != OBJ_SHA:
        raise ValueError("ROOM5110 owner OBJ changed; resample current source surfaces")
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
    return np.asarray(triangles, np.float32).astype(np.float64), np.asarray(owners), np.asarray(materials)


def main():
    installed = R / "build/room3d-playtest/mods/Stage5"
    assert sha(installed / "room5110.obj") == sha(installed / "room5111.obj") == OBJ_SHA
    triangles, owners, materials = geometry(installed / "room5110.obj")
    lights, proof = [], []

    def add(ref, fixture, material, start, direction, color, intensity, reach, radius):
        direction = np.asarray(direction, float)
        hit, _, surface = first_hit(triangles, start, direction)
        assert owners[hit] == fixture and materials[hit] == material, (ref, owners[hit], materials[hit])
        point = np.asarray(surface - direction * 2, np.float32).astype(float)
        again, gap, _ = first_hit(triangles, point, direction)
        assert owners[again] == fixture and materials[again] == material and abs(gap - 2) < .002
        lights.append(dict(ref=ref, fixture_ref=fixture, kind="lamp",
                           at=point.tolist(), color=color, intensity=intensity,
                           range=reach, radius=radius, flicker=0.0))
        proof.append(dict(ref=ref, owner=fixture, material=material,
                          triangle=int(hit), source=np.asarray(surface).tolist(), source_offset=float(gap)))

    # Red ceiling globes: five exposed underside samples each. Their warm pools
    # supply the generator's overhead orange light without a free-floating lamp.
    for number, cx in ((68, 16600), (71, 9400)):
        for index, (dx, dz) in enumerate(((0, 0), (-70, 0), (70, 0), (0, -70), (0, 70))):
            add(f"object.{number}.red.{index}", f"object.{number}", "glow.red",
                (cx + dx, -7700, 4950 + dz), (0, -1, 0),
                [1.0, .50, .26], .80, 12500, 130)

    # The aqua lenses and the lit sign look into the room from the north wall.
    for number, cx in ((1, 10600), (3, 14600)):
        for index, dx in enumerate((-75, 0, 75)):
            add(f"object.{number}.aqua.{index}", f"object.{number}", "glow.green",
                (cx + dx, -4425, 15600), (0, 0, 1),
                [.22, 1.0, .74], .75, 6500, 100)
    for index, x in enumerate((12300, 12550, 12800)):
        add(f"object.5.sign.{index}", "object.5", "glow",
            (x, -4510, 16000), (0, 0, 1),
            [1.0, .93, .78], .30, 4200, 75)
    add("object.7.reader", "object.7", "glow.green",
        (14950, -1910, 16050), (0, 0, 1),
        [.22, 1.0, .74], .18, 2500, 55)

    # Screen faces are physically modelled but not named glow; their small
    # local spill comes from their visible green glass, not the plastic cases.
    for index, x in enumerate((6800, 7150, 7500)):
        add(f"object.48.screen.{index}", "object.48", "glass_dark.green",
            (x, -1750, 4300), (0, 0, 1),
            [.40, 1.0, .84], .22, 3300, 60)
    for index, x in enumerate((19100, 19230, 19360)):
        add(f"object.58.screen.{index}", "object.58", "glass_dark.green",
            (x, -1640, 8700), (0, 0, -1),
            [.40, 1.0, .84], .22, 3300, 60)
    assert len(lights) == 26

    profile = W / "room3d/lighting/ROOM5110.toml"
    lab = R / "build/lighting-lab-5110-current"
    assert not profile.exists()
    lines = ["# Private source-bound power-room candidate; native review pending.",
             'inherit = "_MANSION"', 'source = "ROOM5110"',
             'ambient = [0.125, 0.080, 0.065]', 'exposure = 1.40',
             'fog = [0.000001, 0.024, 0.024, 0.026, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for number in range(3):
        lines.extend(["", f'[override."light.{number}"]', "enabled = false"])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key, value in light.items():
            lines.append(key + " = " + json.dumps(value))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM5110") == profile_path(profile.parent, "ROOM5111") == profile

    (lab / "readings").mkdir(parents=True, exist_ok=True)
    os.link(R / "room3d/readings/ROOM5110.toml", lab / "readings/ROOM5110.toml")
    for room in ("room5110", "room5111"):
        dst = lab / "built" / room
        dst.mkdir(parents=True)
        for suffix in (".obj", ".cameras", ".proj"):
            os.link(installed / (room + suffix), dst / (room + suffix))
        os.link(installed / "room5110.mtl", dst / "room5110.mtl")
        for line in (installed / "room5110.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                if not (dst / texture).exists():
                    os.link(installed / texture, dst / texture)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (room + ".lights"))
        assert result["exported_lights"] == 26
    rig = lab / "built/room5110/room5110.lights"
    assert sha(rig) == sha(lab / "built/room5111/room5111.lights")

    art = []
    for camera in range(6):
        pak = R / f"assets/USA/Stage5/RC511{camera}.pak"
        raw = PakDecoder(pak.read_bytes()).run()
        offsets = find_tims(raw)
        assert len(offsets) == 1
        pixels, width, height, _, _ = parse_tim(raw, offsets[0])
        assert (width, height) == (320, 240)
        art.append(dict(pak=str(pak.relative_to(R)), sha256=sha(pak),
                        rgb_sha256=hashlib.sha256(np.asarray(pixels, np.uint8).tobytes()).hexdigest()))
    receipt = dict(status="private 26-source rig; native review pending",
                   owner_obj_sha256=OBJ_SHA, original_art=art, surface_samples=proof,
                   profile_sha256=sha(profile), lights_sha256=sha(rig), aliases_equal=True)
    (W / "room3d/qa/ROOM5110_SOURCE_LIGHTING_20261024.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({k: receipt[k] for k in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
