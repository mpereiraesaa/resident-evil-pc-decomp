#!/usr/bin/env python3
"""Balance ROOM5080 floor light and low EXIT spill against the original art."""
import hashlib
import json
import subprocess
import sys
import tomllib
from pathlib import Path

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
    cwd=W, text=True).strip()).parent
sys.path.insert(0, str(R / "tools"))
from room3d_mansion_lighting import export_profile
from ROOM5080_geometry_20261024 import geometry, first_hit

V2_SHA = "6a5dfccb9c370f98566766fe59732996b5ef17a2eb31deb65ce11e11e43be421"
OBJ_SHA = "c60a47c5d69ff41e044f13c63d742d0ef69fd71d173923a95a67b8644a158773"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    profile = W / "room3d/lighting/ROOM5080.toml"
    assert sha(profile) == V2_SHA
    obj = R / "build/room3d-playtest/mods/Stage5/room5080.obj"
    assert sha(obj) == OBJ_SHA
    parsed = tomllib.loads(profile.read_text())
    assert len(parsed["light"]) == 26
    parsed["ambient"] = [.046, .055, .068]
    lights = [dict(light) for light in parsed["light"]]
    for number in range(4):
        light = lights[number * 5]
        assert light["ref"] == f"object.{10 + number}.disc.0" and light["intensity"] == 2.0
        light["intensity"] = 2.4
    assert all(light["fixture_ref"] == "object.6" for light in lights[23:])
    triangles, owners, materials = geometry(obj)
    at = [7200, -950, 1850]
    hit, distance, point = first_hit(triangles, at, [0, 0, -1])
    assert owners[hit] == "object.6" and materials[hit] == "glow.green"
    assert abs(distance - 290) < .002 and abs(point[2] - 1560) < .002
    lights.append(dict(ref="object.6.floorwash", fixture_ref="object.6", kind="globe",
                       at=at, color=[.25, 1.0, .35], intensity=1.8,
                       range=2300, radius=180, flicker=0.0,
                       direction=[0, 1, .35], cone=.25))
    lines = ["# Private source-bound B3 passage rig; V3 source balance review pending."]
    for key in ("inherit", "source", "ambient", "exposure", "fog", "effects", "fixture_flicker", "tint"):
        lines.append(key + " = " + json.dumps(parsed[key]))
    for name, override in parsed["override"].items():
        lines.extend(["", f'[override."{name}"]', "enabled = " + json.dumps(override["enabled"])])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker",
                    "direction", "cone"):
            if key in light:
                lines.append(key + " = " + json.dumps(light[key]))
    candidate = "\n".join(lines) + "\n"
    assert len(tomllib.loads(candidate)["light"]) == 27
    profile.write_text(candidate)
    lab = R / "build/lighting-lab-5080-current"
    for room in ("room5080", "room5081"):
        result = export_profile(profile, lab / "readings", R / "assets", lab / "built" / room / (room + ".lights"))
        assert result["exported_lights"] == 27
    rig = lab / "built/room5080/room5080.lights"
    assert sha(rig) == sha(lab / "built/room5081/room5081.lights")
    receipt = dict(status="private V3 27-light source balance; bake/native review pending",
                   v2_profile_sha256=V2_SHA, profile_sha256=sha(profile), lights_sha256=sha(rig),
                   ambient=parsed["ambient"], ceiling_centre_intensity=2.4,
                   green_floorwash=dict(at=at, first_hit_owner=str(owners[hit]),
                                        first_hit_material=str(materials[hit]),
                                        first_hit_distance=distance, surface=point.tolist(),
                                        intensity=1.8, range=2300, direction=[0, 1, .35], cone=.25),
                   active_lights=27)
    (W / "room3d/qa/ROOM5080_SOURCE_BALANCE_V3_20261024.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
