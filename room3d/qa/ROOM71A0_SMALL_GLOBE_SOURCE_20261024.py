#!/usr/bin/env python3
"""Resample the owner's small emissive corridor bulbs for a private rig."""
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
sys.path.insert(0, str(R / "tools"))
from ROOM5080_geometry_20261024 import first_hit
from room3d_mansion_lighting import export_profile, profile_path
from pak_view import PakDecoder, find_tims, parse_tim

OBJ_SHA = "1b7f0bfe93dc8ea0adad6cd3b9b65721ce8b7ea519aa9edb243adacf0d1abf7b"
OUTWARD = ([0, 0, -1], [0, 0, -1], [0, 0, 1], [0, 0, -1], [0, 0, 1], [1, 0, 0])


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def geometry(path):
    if sha(path) != OBJ_SHA:
        raise ValueError("71A0 bulb owner OBJ changed; resample current surfaces")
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
    installed = R / "build/room3d-playtest/mods/Stage7"
    obj = installed / "room71a0.obj"
    assert sha(obj) == sha(installed / "room71a1.obj") == OBJ_SHA
    reading = R / "room3d/readings/ROOM71A0.toml"
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM71A0" and len(owner["wall_lamp"]) == 6
    assert all(f["style"] == "gas_globe" and f["scale"] == .6 for f in owner["wall_lamp"])
    triangles, owners, materials = geometry(obj)
    lights, proof = [], []

    for number, normal in enumerate(OUTWARD):
        ref = f"wall_lamp.{number}"
        bulb = triangles[(owners == ref) & (materials == "glass.glow")]
        assert len(bulb) == 248
        lo, hi = bulb.min((0, 1)), bulb.max((0, 1))
        assert np.allclose(hi - lo, [90, 90, 88]) or np.allclose(hi - lo, [90, 90, 90])
        centre = (lo + hi) / 2
        outward = np.asarray(normal, float)
        tangent = np.asarray([outward[2], 0, -outward[0]])
        directions = (outward, outward + tangent, outward - tangent,
                      -outward + tangent, -outward - tangent)
        for index, direction in enumerate(directions):
            direction = direction / np.linalg.norm(direction)
            probe = centre + direction * 100
            hit, distance, surface = first_hit(triangles, probe, -direction)
            assert owners[hit] == ref and materials[hit] == "glass.glow"
            point = np.asarray(surface + direction * 2, np.float32).astype(float)
            again, gap, _ = first_hit(triangles, point, -direction)
            assert owners[again] == ref and materials[again] == "glass.glow" and abs(gap - 2) < .002
            lights.append(dict(ref=f"{ref}.glass.{index}", fixture_ref=ref,
                               kind="globe", at=point.tolist(), color=[.84, .93, 1.0],
                               intensity=.40, range=6500, radius=55, flicker=0.0))
            proof.append(dict(ref=ref, triangle=hit, material="glass.glow",
                              sample=point.tolist(), surface=np.asarray(surface).tolist(),
                              source_offset=gap))
    assert len(lights) == 30

    profile = W / "room3d/lighting/ROOM71A0.toml"
    lab = R / "build/lighting-lab-71a0-small-globe-current"
    assert not profile.exists() and not lab.exists()
    lines = ["# Private B1 small-globe source rig; native review pending.",
             'inherit = "_MANSION"', 'source = "ROOM71A0"',
             'ambient = [0.070, 0.080, 0.090]', 'exposure = 1.40',
             'fog = [0.000001, 0.025, 0.032, 0.042, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for number in range(6):
        lines.extend(["", f'[override."wall_lamp.{number}"]', "enabled = false"])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM71A0") == profile_path(profile.parent, "ROOM71A1") == profile

    (lab / "readings").mkdir(parents=True)
    os.link(reading, lab / "readings/ROOM71A0.toml")
    for room in ("room71a0", "room71a1"):
        dst = lab / "built" / room
        dst.mkdir(parents=True)
        for suffix in (".obj", ".cameras", ".proj"):
            os.link(installed / (room + suffix), dst / (room + suffix))
        os.link(installed / "room71a0.mtl", dst / "room71a0.mtl")
        for line in (installed / "room71a0.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                if not (dst / texture).exists():
                    os.link(installed / texture, dst / texture)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (room + ".lights"))
        assert result["exported_lights"] == 30
    rig = lab / "built/room71a0/room71a0.lights"
    assert sha(rig) == sha(lab / "built/room71a1/room71a1.lights")

    original = []
    for camera in range(6):
        pak = R / f"assets/USA/Stage2/RC21A{camera}.pak"
        raw = PakDecoder(pak.read_bytes()).run()
        offsets = find_tims(raw)
        assert len(offsets) == 1
        pixels, width, height, _, _ = parse_tim(raw, offsets[0])
        assert (width, height) == (320, 240)
        original.append(dict(pak=str(pak.relative_to(R)), sha256=sha(pak),
                             rgb_sha256=hashlib.sha256(np.asarray(pixels, np.uint8).tobytes()).hexdigest()))
    inputs = [reading, R / "room3d/lighting/_MANSION.toml",
              R / "assets/USA/Stage7/ROOM71A0.RDT", R / "assets/USA/Stage7/ROOM71A1.RDT",
              installed / "room71a0.mtl"]
    for room in ("room71a0", "room71a1"):
        inputs.extend(installed / (room + suffix) for suffix in (".obj", ".cameras", ".proj"))
    for line in (installed / "room71a0.mtl").read_text().splitlines():
        if line.startswith("map_Kd "):
            inputs.append(installed / line.split(" ", 1)[1])
    manifest = {str(path.relative_to(R)): sha(path) for path in dict.fromkeys(inputs)}
    (lab / "owner-inputs.json").write_text(json.dumps(manifest, indent=2) + "\n")
    receipt = dict(status="private small-globe 30-source rig exported; bake/native review pending",
                   owner_obj_sha256=OBJ_SHA, owner_inputs=manifest,
                   original_art=original, surface_samples=proof,
                   profile_sha256=sha(profile), lights_sha256=sha(rig), aliases_equal=True)
    (W / "room3d/qa/ROOM71A0_SMALL_GLOBE_SOURCE_20261024.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
