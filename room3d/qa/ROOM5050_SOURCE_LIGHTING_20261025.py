#!/usr/bin/env python3
"""Bind the B3 passage lights to its installed wall panels and EXIT lens."""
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

OBJ_SHA = "147d6449ec163ab8a6432bb7fce93039ab5a8f02d24359a38f7b2c084a373db7"
CAMERAS_SHA = "46fb209ab6b3b6466c936648cb805c9c5faad29c91a452381a5a03fc40f282d4"
READING_SHA = "432b872f4d6d29185d1db4dc5cd7bc9b1d3f82afae69e57e163fc6452ae98bb9"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    reading = W / "room3d/readings/ROOM5050.toml"
    assert sha(reading) == READING_SHA
    owner = tomllib.loads(reading.read_text())
    assert owner["room"] == "ROOM5050" and owner["static_paint"] is True
    installed = R / "build/room3d-playtest/mods/Stage5"
    for name in ("room5050", "room5051"):
        assert sha(installed / (name + ".obj")) == OBJ_SHA
        assert sha(installed / (name + ".cameras")) == CAMERAS_SHA
    triangles, owners, materials = geometry(installed / "room5050.obj", OBJ_SHA)
    virtual = collect_sources(owner, R / "assets/USA/Stage5/ROOM5050.RDT")
    assert [s["ref"] for s in virtual] == [f"light.{i}" for i in range(6)]

    lights, proof = [], []
    for index, entry in enumerate(owner["object"]):
        if entry.get("kind") != "panel" or entry.get("material") != "glow":
            continue
        corners = np.asarray(entry["corners"], float)
        normal = np.cross(corners[1] - corners[0], corners[3] - corners[0])
        normal /= np.linalg.norm(normal)
        if normal[1] < 0:
            normal = -normal
        assert .45 < normal[1] < .51
        for sample, fraction in enumerate((.2, .5, .8)):
            centre = corners[0] + (corners[1] - corners[0]) * .5 + (corners[3] - corners[0]) * fraction
            at = np.asarray(centre + normal * 2, np.float32).astype(float)
            hit, offset, surface = first_hit(triangles, at, -normal)
            assert owners[hit] == f"object.{index}" and materials[hit] == "glow"
            assert abs(offset - 2) < .003
            ref = f"object.{index}.panel.{sample}"
            lights.append(dict(ref=ref, fixture_ref=f"object.{index}", kind="panel",
                               at=at.tolist(), color=[.86, .96, 1.0], intensity=.32,
                               range=7000, radius=55, flicker=0.0))
            proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                              triangle=int(hit), surface=surface.tolist(), source_offset=offset))
    assert len(lights) == 42

    for sample, x in enumerate((16350, 16650)):
        at = [float(x), -4040.0, 4238.0]
        hit, offset, surface = first_hit(triangles, at, [0, 0, 1])
        assert owners[hit] == "object.1" and materials[hit] == "glow.green"
        assert abs(offset - 2) < .003
        ref = f"object.1.exit.{sample}"
        lights.append(dict(ref=ref, fixture_ref="object.1", kind="exit", at=at,
                           color=[.20, .65, .32], intensity=.38, range=3600,
                           radius=35, flicker=0.0))
        proof.append(dict(ref=ref, owner=owners[hit], material=materials[hit],
                          triangle=int(hit), surface=surface.tolist(), source_offset=offset))
    # The sign's source art has a green pool on the adjacent wall. Its thin
    # direct lens samples stay on the glass; this bounded bounce proxy starts
    # 250 units out from that same face so the housing does not shadow all of
    # the spill back onto the wall.
    spill_at = [16550.0, -4040.0, 3990.0]
    hit, offset, surface = first_hit(triangles, spill_at, [0, 0, 1])
    assert owners[hit] == "object.1" and materials[hit] == "glow.green"
    assert abs(offset - 250) < .003
    lights.append(dict(ref="object.1.exit.wallwash", fixture_ref="object.1",
                       kind="exit", at=spill_at, color=[.15, .66, .28],
                       intensity=.6, range=2500, radius=400, flicker=0.0))
    proof.append(dict(ref="object.1.exit.wallwash", owner=owners[hit],
                      material=materials[hit], triangle=int(hit),
                      surface=surface.tolist(), source_offset=offset,
                      purpose="bounded green lens spill onto adjacent wall"))
    # The original green/yellow pool is left of the housing, where its own
    # front-facing source cannot see the wall behind it. A single local
    # reflected-light proxy remains in direct sight of the actual lens.
    rebound_at = [15800.0, -4250.0, 3950.0]
    to_lens = np.asarray([16550.0, -4040.0, 4240.0]) - rebound_at
    to_lens /= np.linalg.norm(to_lens)
    hit, offset, surface = first_hit(triangles, rebound_at, to_lens)
    assert owners[hit] == "object.1" and materials[hit] == "glow.green"
    assert 830 < offset < 832
    lights.append(dict(ref="object.1.exit.left_bounce", fixture_ref="object.1",
                       kind="exit", at=rebound_at, color=[.60, .86, .19],
                       intensity=1.8, range=3200, radius=500, flicker=0.0))
    proof.append(dict(ref="object.1.exit.left_bounce", owner=owners[hit],
                      material=materials[hit], triangle=int(hit),
                      surface=surface.tolist(), source_offset=offset,
                      purpose="bounded source-visible green/yellow wall bounce"))
    assert len(lights) == 46

    profile = W / "room3d/lighting/ROOM5050.toml"
    lines = ["# B3 passage: 14 physical sloped wall panels and the green EXIT lens.",
             'inherit = "_MANSION"', 'source = "ROOM5050"',
             'ambient = [0.150, 0.180, 0.230]', 'exposure = 2.95',
             'fog = [0.000001, 0.025, 0.032, 0.040, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for index in range(6):
        lines.extend(["", f'[override."light.{index}"]', 'enabled = false'])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity",
                    "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    profile.write_text("\n".join(lines) + "\n")
    assert profile_path(profile.parent, "ROOM5050") == profile_path(profile.parent, "ROOM5051") == profile

    lab = R / "build/lighting-lab-5050-current"
    (lab / "readings").mkdir(parents=True, exist_ok=True)
    (lab / "readings/ROOM5050.toml").write_bytes(reading.read_bytes())
    for name in ("room5050", "room5051"):
        dst = lab / "built" / name
        dst.mkdir(parents=True, exist_ok=True)
        for src in installed.iterdir():
            if src.is_file() and (src.name.startswith(name) or src.name == "room5050.mtl"):
                target = dst / src.name
                if not target.exists():
                    os.link(src, target)
        for line in (installed / "room5050.mtl").read_text().splitlines():
            if line.startswith("map_Kd "):
                texture = line.split(" ", 1)[1]
                target = dst / texture
                if not target.exists():
                    os.link(installed / texture, target)
        exported = export_profile(profile, lab / "readings", R / "assets",
                                  dst / (name + ".lights"))
        assert exported["exported_lights"] == 46
    rig = lab / "built/room5050/room5050.lights"
    assert sha(rig) == sha(lab / "built/room5051/room5051.lights")
    receipt = dict(status="private source-bound 46-sample candidate; native review pending",
                   owner_obj_sha256=OBJ_SHA, owner_cameras_sha256=CAMERAS_SHA,
                   owner_reading_sha256=READING_SHA, profile_sha256=sha(profile),
                   lights_sha256=sha(rig), source_proof=proof,
                   original_paks=[dict(path=f"assets/USA/Stage5/RC505{i}.pak",
                                       sha256=sha(R / f"assets/USA/Stage5/RC505{i}.pak"))
                                  for i in range(8)])
    (W / "room3d/qa/ROOM5050_SOURCE_LIGHTING_20261025.json").write_text(
        json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
