#!/usr/bin/env python3
"""Give the red power-room lamps local wall pools while keeping source proof."""
import importlib.util
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("room5110_source", HERE / "ROOM5110_SOURCE_LIGHTING_20261024.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
ROOT = module.R


def main():
    profile = HERE.parent / "lighting/ROOM5110.toml"
    lab = ROOT / "build/lighting-lab-5110-current"
    triangles, owners, materials = module.geometry(ROOT / "build/room3d-playtest/mods/Stage5/room5110.obj")
    contents = profile.read_text()
    if contents.count("[[light]]") == 28:
        contents = contents.split('\n[[light]]\nref = "object.68.red.wallwash"')[0].rstrip() + "\n"
    assert contents.count("[[light]]") == 26
    for old in ("ambient = [0.125, 0.080, 0.065]", "ambient = [0.085, 0.055, 0.048]"):
        contents = contents.replace(old, "ambient = [0.085, 0.055, 0.048]", 1)
    contents = contents.replace('intensity = 0.8\nrange = 12500', 'intensity = 0.35\nrange = 12500')
    assert contents.count('intensity = 0.35\nrange = 12500') == 10
    proof = []
    for number, x in ((68, 16600), (71, 9400)):
        hit, _, surface = module.first_hit(triangles, (x, -7700, 4950), (0, -1, 0))
        assert owners[hit] == f"object.{number}" and materials[hit] == "glow.red"
        point = np.asarray(surface + [0, 2, 0], np.float32).astype(float)
        again, gap, _ = module.first_hit(triangles, point, (0, -1, 0))
        assert owners[again] == f"object.{number}" and materials[again] == "glow.red" and abs(gap - 2) < .002
        light = dict(ref=f"object.{number}.red.wallwash", fixture_ref=f"object.{number}",
                     kind="lamp", at=point.tolist(), color=[1.0, .55, .27],
                     intensity=4.0, range=11000, radius=150,
                     direction=[0, .72, -.69], cone=.45, flicker=0.0)
        contents += "\n[[light]]\n" + "\n".join(
            key + " = " + json.dumps(value) for key, value in light.items()) + "\n"
        proof.append(dict(ref=light["ref"], owner=light["fixture_ref"], material="glow.red",
                          triangle=int(again), source=np.asarray(surface).tolist(), source_offset=float(gap)))
    assert contents.count("[[light]]") == 28
    profile.write_text(contents)
    for room in ("room5110", "room5111"):
        result = module.export_profile(profile, lab / "readings", ROOT / "assets",
                                       lab / "built" / room / (room + ".lights"))
        assert result["exported_lights"] == 28
    rig = lab / "built/room5110/room5110.lights"
    assert module.sha(rig) == module.sha(lab / "built/room5111/room5111.lights")
    receipt_path = HERE / "ROOM5110_SOURCE_LIGHTING_20261024.json"
    receipt = json.loads(receipt_path.read_text())
    receipt.update(status="private V2 28-source red-wall-pool rig; native review pending",
                   red_wall_pool_samples=proof, profile_sha256=module.sha(profile),
                   lights_sha256=module.sha(rig), aliases_equal=True)
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"profile_sha256": receipt["profile_sha256"],
                      "lights_sha256": receipt["lights_sha256"]}))


if __name__ == "__main__":
    main()
