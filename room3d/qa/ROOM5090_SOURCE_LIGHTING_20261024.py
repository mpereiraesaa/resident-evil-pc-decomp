#!/usr/bin/env python3
"""Export source-bound B3 office lights from the installed owner geometry."""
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

OBJ_SHA = "6dfd187b4fecf533bd7a57ca639f9bcd5f781f731313f62e5e9024671861db9d"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def geometry(path):
    if sha(path) != OBJ_SHA:
        raise ValueError("ROOM5090 owner OBJ changed: resample actual sources")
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
    installed = R / "build/room3d-playtest/mods/Stage5"
    obj = installed / "room5090.obj"
    assert sha(obj) == sha(installed / "room5091.obj") == OBJ_SHA
    reading = R / "room3d/readings/ROOM5090.toml"
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM5090" and len(owner["light"]) == 2
    triangles, owners, materials = geometry(obj)
    assert len(triangles[(owners == "object.38") & (materials == "glow")]) == 120
    assert len(triangles[(owners == "object.8") & (materials == "iron")]) == 60
    lights, proof = [], []

    def add(ref, fixture, kind, x, y, z, material, color, intensity, reach, radius):
        hit, gap, surface = first_hit(triangles, (x, y, z), (0, -1, 0))
        assert owners[hit] == fixture and materials[hit] == material, (ref, owners[hit], materials[hit])
        point = np.asarray(surface + [0, 2, 0], np.float32).astype(float)
        again, distance, _ = first_hit(triangles, point, (0, -1, 0))
        assert owners[again] == fixture and materials[again] == material and abs(distance - 2) < .002
        lights.append(dict(ref=ref, fixture_ref=fixture, kind=kind, at=point.tolist(),
                           color=color, intensity=intensity, range=reach, radius=radius,
                           flicker=0.0))
        proof.append(dict(ref=ref, object=fixture, material=material, triangle=hit,
                          surface=np.asarray(surface).tolist(), source_offset=distance))

    # The twin fitting runs along X. Each tube is sampled at three locations
    # on its exposed underside; the tray's opaque center is not a source.
    for tube, z in enumerate((5895, 6105)):
        for index, x in enumerate((6466.667, 7000, 7533.333)):
            add(f"object.38.tube.{tube}.{index}", "object.38", "strip", x, -5500, z,
                "glow", [1.0, .94, .79], .65, 8500, 40)

    # The desk fixture has an opaque iron shade, not a modelled emissive lens.
    # Its original camera 2/4 light pool still originates at that underside.
    for index, x in enumerate((11645, 11680, 11715)):
        add(f"object.8.underside.{index}", "object.8", "lamp", x, -1100, 2800,
            "iron", [1.0, .83, .59], .12, 3400, 55)
    assert len(lights) == 9

    profile = W / "room3d/lighting/ROOM5090.toml"
    lab = R / "build/lighting-lab-5090-current"
    assert not profile.exists() and not lab.exists()
    lines = ["# Private source-bound B3 office candidate; native review pending.",
             'inherit = "_MANSION"', 'source = "ROOM5090"',
             'ambient = [0.095, 0.085, 0.069]', 'exposure = 1.40',
             'fog = [0.000001, 0.025, 0.027, 0.029, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]', '',
             '[override."light.0"]', 'enabled = false', '',
             '[override."light.1"]', 'enabled = false']
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM5090") == profile_path(profile.parent, "ROOM5091") == profile

    (lab / "readings").mkdir(parents=True)
    os.link(reading, lab / "readings/ROOM5090.toml")
    for room in ("room5090", "room5091"):
        dst = lab / "built" / room
        dst.mkdir(parents=True)
        for suffix in (".obj", ".cameras", ".proj"):
            os.link(installed / (room + suffix), dst / (room + suffix))
        os.link(installed / "room5090.mtl", dst / "room5090.mtl")
        for line in (installed / "room5090.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                if not (dst / texture).exists():
                    os.link(installed / texture, dst / texture)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (room + ".lights"))
        assert result["exported_lights"] == 9
    rig = lab / "built/room5090/room5090.lights"
    assert sha(rig) == sha(lab / "built/room5091/room5091.lights")

    art = []
    for camera in range(5):
        pak = R / f"assets/USA/Stage5/RC509{camera}.pak"
        raw = PakDecoder(pak.read_bytes()).run()
        offsets = find_tims(raw)
        assert len(offsets) == 1
        pixels, width, height, _, _ = parse_tim(raw, offsets[0])
        assert (width, height) == (320, 240)
        art.append(dict(pak=str(pak.relative_to(R)), sha256=sha(pak),
                        rgb_sha256=hashlib.sha256(np.asarray(pixels, np.uint8).tobytes()).hexdigest()))
    inputs = [reading, R / "room3d/lighting/_MANSION.toml",
              R / "assets/USA/Stage5/ROOM5090.RDT", R / "assets/USA/Stage5/ROOM5091.RDT",
              installed / "room5090.mtl"]
    for room in ("room5090", "room5091"):
        inputs.extend(installed / (room + suffix) for suffix in (".obj", ".cameras", ".proj"))
    for line in (installed / "room5090.mtl").read_text().splitlines():
        if line.startswith("map_Kd "):
            inputs.append(installed / line.split(" ", 1)[1])
    manifest = {str(path.relative_to(R)): sha(path) for path in dict.fromkeys(inputs)}
    (lab / "owner-inputs.json").write_text(json.dumps(manifest, indent=2) + "\n")
    receipt = dict(status="private nine-source rig exported; bake/native review pending",
                   owner_obj_sha256=OBJ_SHA, owner_inputs=manifest, original_art=art,
                   surface_samples=proof, profile_sha256=sha(profile),
                   lights_sha256=sha(rig), alias_equal=True)
    (W / "room3d/qa/ROOM5090_SOURCE_LIGHTING_20261024.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
