#!/usr/bin/env python3
"""Try the original ROOM5080 floor pools with the same 26 source samples."""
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

V1_SHA = "c69b4fc427229d04259b3c7140f5a561c9646229be85a5f3b18cc2aa59b1558e"
OBJ_SHA = "c60a47c5d69ff41e044f13c63d742d0ef69fd71d173923a95a67b8644a158773"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    profile = W / "room3d/lighting/ROOM5080.toml"
    assert sha(profile) == V1_SHA
    assert sha(R / "build/room3d-playtest/mods/Stage5/room5080.obj") == OBJ_SHA
    parsed = tomllib.loads(profile.read_text())
    assert len(parsed["light"]) == 26
    parsed["ambient"] = [.065, .074, .085]
    lights = [dict(light) for light in parsed["light"]]
    for number in range(4):
        light = lights[number * 5]
        assert light["ref"] == f"object.{10 + number}.disc.0" and light["intensity"] == .28
        light.update(intensity=2.0, range=7000, radius=130, direction=[0, 1, 0], cone=.35)
    for light in lights[20:23]:
        assert light["fixture_ref"] == "object.3" and light["intensity"] == .25
        light["intensity"] = .34
    for light in lights[23:]:
        assert light["fixture_ref"] == "object.6" and light["intensity"] == .20
        light.update(intensity=.50, range=2400)
    lines = ["# Private source-bound B3 passage rig; V2 source balance review pending."]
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
    assert len(tomllib.loads(candidate)["light"]) == 26
    profile.write_text(candidate)
    lab = R / "build/lighting-lab-5080-current"
    for room in ("room5080", "room5081"):
        result = export_profile(profile, lab / "readings", R / "assets", lab / "built" / room / (room + ".lights"))
        assert result["exported_lights"] == 26
    rig = lab / "built/room5080/room5080.lights"
    assert sha(rig) == sha(lab / "built/room5081/room5081.lights")
    receipt = dict(status="private V2 source balance rig; bake/native review pending",
                   v1_profile_sha256=V1_SHA, profile_sha256=sha(profile), lights_sha256=sha(rig),
                   ambient=parsed["ambient"], active_lights=26,
                   ceiling_centre=dict(intensity=2.0, range=7000, direction=[0, 1, 0], cone=.35),
                   red_sample_intensity=.34, green_sample_intensity=.50)
    (W / "room3d/qa/ROOM5080_SOURCE_BALANCE_V2_20261024.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
