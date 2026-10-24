#!/usr/bin/env python3
"""Build a source-bound private lighting rig for ROOM5080 and its return."""
import hashlib
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "LP_NUM_THREADS"):
    os.environ[key] = "1"
import numpy as np

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
    cwd=W, text=True).strip()).parent
sys.path.insert(0, str(R / "tools"))
from room3d_mansion_lighting import export_profile, profile_path
from pak_view import PakDecoder, find_tims, parse_tim
from ROOM5080_geometry_20261024 import geometry, first_hit

OBJ_SHA = "c60a47c5d69ff41e044f13c63d742d0ef69fd71d173923a95a67b8644a158773"
CEILING = ((6000, 3800), (10500, 3800), (15000, 3800), (19000, 3800))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def memory_available():
    return int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
                    if line.startswith("MemAvailable:"))) * 1024


def main():
    assert memory_available() >= 8 * 1024 ** 3
    installed = R / "build/room3d-playtest/mods/Stage5"
    obj = installed / "room5080.obj"
    assert sha(obj) == sha(installed / "room5081.obj") == OBJ_SHA
    reading = R / "room3d/readings/ROOM5080.toml"
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM5080" and len(owner["light"]) == 3
    triangles, owners, materials = geometry(obj)
    lights, proof = [], []

    def sample(ref, at, toward, material, color, intensity, reach, radius):
        hit, distance, point = first_hit(triangles, at, toward)
        assert owners[hit] == ref and materials[hit] == material
        surface = np.asarray(point, np.float32).astype(float)
        outward = -np.asarray(toward, float)
        origin = np.asarray(surface + outward * 2, np.float32).astype(float)
        second, gap, _ = first_hit(triangles, origin, toward)
        assert owners[second] == ref and materials[second] == material and abs(gap - 2) < .002
        return origin.tolist(), dict(object=ref, material=material, hit_triangle=hit,
                                     probe=list(at), direction=list(toward), distance=distance,
                                     surface=surface.tolist(), source_offset=gap)

    for number, (cx, cz) in enumerate(CEILING):
        ref = f"object.{10 + number}"
        disc = triangles[(owners == ref) & (materials == "glow")]
        assert len(disc) == 60
        assert np.allclose(disc.min((0, 1)), [cx - 260, -4600, cz - 260])
        assert np.allclose(disc.max((0, 1)), [cx + 260, -4540, cz + 260])
        for index, (dx, dz) in enumerate(((0, 0), (130, 0), (-130, 0), (0, 130), (0, -130))):
            origin, hit = sample(ref, [cx + dx, -4300, cz + dz], [0, -1, 0],
                                 "glow", [.88, .94, 1.0], .28, 6500, 75)
            lights.append(dict(ref=f"{ref}.disc.{index}", fixture_ref=ref, kind="globe",
                               at=origin, color=[.88, .94, 1.0], intensity=.28,
                               range=6500, radius=75, flicker=0.0))
            proof.append(hit)

    for index, x in enumerate((16710, 16760, 16810)):
        ref = "object.3"
        origin, hit = sample(ref, [x, -1850, 5400], [0, 0, 1], "glow.red",
                             [1.0, .20, .12], .25, 1800, 90)
        lights.append(dict(ref=f"{ref}.button.{index}", fixture_ref=ref, kind="globe",
                           at=origin, color=[1.0, .20, .12], intensity=.25,
                           range=1800, radius=90, flicker=0.0))
        proof.append(hit)
    for index, x in enumerate((7080, 7200, 7320)):
        ref = "object.6"
        origin, hit = sample(ref, [x, -850, 1800], [0, 0, -1], "glow.green",
                             [.48, 1.0, .58], .20, 1600, 100)
        lights.append(dict(ref=f"{ref}.exit.{index}", fixture_ref=ref, kind="globe",
                           at=origin, color=[.48, 1.0, .58], intensity=.20,
                           range=1600, radius=100, flicker=0.0))
        proof.append(hit)
    assert len(lights) == 26

    profile = W / "room3d/lighting/ROOM5080.toml"
    lab = R / "build/lighting-lab-5080-current"
    assert not profile.exists() and not lab.exists()
    lines = ["# Private source-bound B3 passage rig; bake and native review pending.",
             'inherit = "_MANSION"', 'source = "ROOM5080"',
             'ambient = [0.030, 0.038, 0.048]', 'exposure = 1.40',
             'fog = [0.000001, 0.023, 0.030, 0.038, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for number in range(3):
        lines.extend(["", f'[override."light.{number}"]', 'enabled = false'])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert len(tomllib.loads(profile.read_text())["light"]) == 26
    assert profile_path(profile.parent, "ROOM5080") == profile_path(profile.parent, "ROOM5081") == profile

    (lab / "readings").mkdir(parents=True)
    os.link(reading, lab / "readings/ROOM5080.toml")
    for room in ("room5080", "room5081"):
        dst = lab / "built" / room
        dst.mkdir(parents=True)
        for suffix in (".obj", ".cameras", ".proj"):
            os.link(installed / (room + suffix), dst / (room + suffix))
        os.link(installed / "room5080.mtl", dst / "room5080.mtl")
        for line in (installed / "room5080.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                if not (dst / texture).exists():
                    os.link(installed / texture, dst / texture)
        result = export_profile(profile, lab / "readings", R / "assets", dst / (room + ".lights"))
        assert result["exported_lights"] == 26
    rig0 = lab / "built/room5080/room5080.lights"
    assert sha(rig0) == sha(lab / "built/room5081/room5081.lights")

    original = []
    for camera in range(5):
        pak = R / f"assets/USA/Stage5/RC508{camera}.pak"
        raw = PakDecoder(pak.read_bytes()).run()
        offsets = find_tims(raw)
        assert len(offsets) == 1
        pixels, width, height, _, _ = parse_tim(raw, offsets[0])
        assert (width, height) == (320, 240)
        original.append(dict(pak=str(pak.relative_to(R)), sha256=sha(pak),
                             rgb_sha256=hashlib.sha256(np.asarray(pixels, np.uint8).tobytes()).hexdigest()))
    inputs = [reading, R / "room3d/lighting/_MANSION.toml",
              R / "assets/USA/Stage5/ROOM5080.RDT", R / "assets/USA/Stage5/ROOM5081.RDT",
              installed / "room5080.mtl"]
    for room in ("room5080", "room5081"):
        inputs.extend(installed / (room + suffix) for suffix in (".obj", ".cameras", ".proj"))
    for line in (installed / "room5080.mtl").read_text().splitlines():
        if line.startswith("map_Kd "):
            inputs.append(installed / line.split(" ", 1)[1])
    manifest = {str(path.relative_to(R)): sha(path) for path in dict.fromkeys(inputs)}
    (lab / "owner-inputs.json").write_text(json.dumps(manifest, indent=2) + "\n")
    receipt = dict(status="private source-bound 26-light rig exported; bake/native review pending",
                   owner_obj_sha256=OBJ_SHA, owner_reading_sha256=sha(reading),
                   owner_inputs=manifest, original_art=original, surface_samples=proof,
                   profile_sha256=sha(profile), lights_sha256=sha(rig0), alias_equal=True)
    (W / "room3d/qa/ROOM5080_SOURCE_LIGHTING_20261024.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
