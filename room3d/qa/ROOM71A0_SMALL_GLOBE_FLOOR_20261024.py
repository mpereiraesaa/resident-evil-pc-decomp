#!/usr/bin/env python3
"""Add six globe-linked, softened floor-pool lights to the B1 rig."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "ROOM71A0_SMALL_GLOBE_SOURCE_20261024.py"
spec = importlib.util.spec_from_file_location("globe_source", SOURCE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
ROOT = module.R


def main():
    profile = HERE.parent / "lighting/ROOM71A0.toml"
    lab = ROOT / "build/lighting-lab-71a0-small-globe-current"
    obj = ROOT / "build/room3d-playtest/mods/Stage7/room71a0.obj"
    triangles, owners, materials = module.geometry(obj)
    contents = profile.read_text()
    if contents.count("[[light]]") == 36:
        contents = contents.split('\n[[light]]\nref = "wall_lamp.0.glass.lower"')[0].rstrip() + "\n"
    assert contents.count("[[light]]") == 30
    for old in ("ambient = [0.070, 0.080, 0.090]", "ambient = [0.090, 0.100, 0.110]",
                "ambient = [0.100, 0.110, 0.120]"):
        contents = contents.replace(old, "ambient = [0.090, 0.100, 0.110]", 1)
    proof = []
    for number, normal in enumerate(module.OUTWARD):
        ref = f"wall_lamp.{number}"
        bulb = triangles[(owners == ref) & (materials == "glass.glow")]
        center = (bulb.min((0, 1)) + bulb.max((0, 1))) / 2
        direction = np.asarray(normal, float) + np.asarray([0, 1, 0], float)
        direction /= np.linalg.norm(direction)
        hit, _, surface = module.first_hit(triangles, center + direction * 120, -direction)
        assert owners[hit] == ref and materials[hit] == "glass.glow"
        outward = np.asarray(normal, float)
        point = np.asarray(center + outward * 300 + np.asarray([0, 300, 0]),
                           np.float32).astype(float)
        toward_globe = center - point
        toward_globe /= np.linalg.norm(toward_globe)
        again, gap, linked_surface = module.first_hit(triangles, point, toward_globe)
        assert owners[again] == ref and materials[again] == "glass.glow"
        light = dict(ref=f"{ref}.glass.lower", fixture_ref=ref, kind="globe",
                     at=point.tolist(), color=[.84, .93, 1.0], intensity=7.5,
                     range=7000, radius=180, direction=[0, 1, 0], cone=0.50,
                     flicker=0.0)
        contents += "\n[[light]]\n" + "\n".join(
            key + " = " + json.dumps(value) for key, value in light.items()) + "\n"
        proof.append(dict(ref=ref, triangle=int(again), material="glass.glow",
                          sample=point.tolist(), surface=np.asarray(linked_surface).tolist(),
                          source_offset=float(gap), source_surface_probe=np.asarray(surface).tolist()))
    assert contents.count("[[light]]") == 36
    profile.write_text(contents)
    for name in ("room71a0", "room71a1"):
        result = module.export_profile(profile, lab / "readings", ROOT / "assets",
                                       lab / "built" / name / (name + ".lights"))
        assert result["exported_lights"] == 36
    lights = lab / "built/room71a0/room71a0.lights"
    assert module.sha(lights) == module.sha(lab / "built/room71a1/room71a1.lights")
    receipt_path = HERE / "ROOM71A0_SMALL_GLOBE_SOURCE_20261024.json"
    receipt = json.loads(receipt_path.read_text())
    receipt.pop("floor_surface_samples", None)
    receipt.update(status="private V8 36-source rig exported; remaining native review pending",
                   floor_fixture_linked_samples=proof, profile_sha256=module.sha(profile),
                   lights_sha256=module.sha(lights), aliases_equal=True)
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"profile_sha256": receipt["profile_sha256"],
                      "lights_sha256": receipt["lights_sha256"], "lower_samples": len(proof)}))


if __name__ == "__main__":
    main()
