#!/usr/bin/env python3
"""Rebind the accepted 5080 lighting to the owner's revised, installed emitters."""
import hashlib
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

import numpy as np

from ROOM5080_geometry_20261024 import geometry, first_hit

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
    cwd=W, text=True).strip()).parent
OBJ_SHA = "7c0babdbd7304eadb6bb5965f862fd845dbf227116d5638c7e755eafbb26dec4"
OLD = {"object.10": "object.11", "object.11": "object.12",
       "object.12": "object.13", "object.13": "object.14",
       "object.3": "object.4", "object.6": "object.7"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    installed = R / "build/room3d-playtest/mods/Stage5"
    assert sha(installed / "room5080.obj") == sha(installed / "room5081.obj") == OBJ_SHA
    profile = W / "room3d/lighting/ROOM5080.toml"
    original = profile.read_text()
    parsed = tomllib.loads(original)
    assert len(parsed["light"]) == 27
    triangles, owners, materials = geometry(installed / "room5080.obj", OBJ_SHA)
    proof = []
    for light in parsed["light"]:
        ref = light["fixture_ref"]
        direction = ([0, -1, 0] if ".disc." in light["ref"] else
                     [0, 0, 1] if ".button." in light["ref"] else [0, 0, -1])
        if ".floorwash" in light["ref"]:
            assert ref == "object.6"  # aimed proxy, source belongs to the EXIT sign
            continue
        hit, distance, _ = first_hit(triangles, light["at"], direction)
        assert owners[hit] == OLD[ref]
        assert materials[hit] == ("glow" if ".disc." in light["ref"] else
                                  "glow.red" if ".button." in light["ref"] else "glow.green")
        assert abs(distance - 2.0) < .001
        proof.append(dict(ref=light["ref"], new_ref=OLD[ref],
                          source_material=str(materials[hit]), offset=distance))
    updated = re.sub(r'(?<=")object\.(?:10|11|12|13|3|6)(?=(?:\.|"))',
                     lambda match: OLD[match.group()], original)
    for i, (x, y) in enumerate(((16900, -1850), (17140, -1850), (16600, -1650))):
        hit, distance, surface = first_hit(triangles, [x, y, 5400], [0, 0, 1])
        assert owners[hit] == "object.3" and materials[hit] == "glow.alarm"
        assert abs(distance - 222) < .001
        at = np.asarray(surface, np.float32).astype(float).tolist()
        at[2] -= 2
        proof.append(dict(ref=f"object.3.alarm.{i}", new_ref="object.3",
                          source_material="glow.alarm", surface=surface.tolist(),
                          at=at))
        updated += ("\n[[light]]\n" + f'ref = "object.3.alarm.{i}"\n'
                    'fixture_ref = "object.3"\nkind = "globe"\n'
                    f"at = {json.dumps(at)}\ncolor = [1.0, 0.16, 0.10]\n"
                    "intensity = 0.20\nrange = 2200\nradius = 100\nflicker = 0.0\n")
    assert len(tomllib.loads(updated)["light"]) == 30
    assert sum(x["new_ref"] == "object.3" for x in proof) == 3
    profile.write_text(updated)
    receipt = dict(status="source-bound 30-light revision; native review pending",
                   owner_obj_sha256=OBJ_SHA, profile_sha256=sha(profile),
                   source_proof=proof, prior_lights=27, current_lights=30)
    (W / "room3d/qa/ROOM5080_SOURCE_REVISION_20261025.json").write_text(
        json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({k: receipt[k] for k in ("status", "owner_obj_sha256", "profile_sha256")}))


if __name__ == "__main__":
    main()
