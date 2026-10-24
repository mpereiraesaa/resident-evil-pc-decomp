#!/usr/bin/env python3
"""Tune the source-linked office pools against the native and original views."""
import json
import subprocess
import sys
import tomllib
from pathlib import Path

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
    cwd=W, text=True).strip()).parent
sys.path.insert(0, str(W / "room3d/qa"))
sys.path.insert(0, str(R / "tools"))
from ROOM5090_SOURCE_LIGHTING_20261024 import sha
from room3d_mansion_lighting import export_profile

V2_SHA = "054bf46aa4f173746ad6bb4a6c6b196dd3d4adaaec23d825cf256c000f253edb"


def main():
    profile = W / "room3d/lighting/ROOM5090.toml"
    assert sha(profile) == V2_SHA
    parsed = tomllib.loads(profile.read_text())
    lights = [dict(light) for light in parsed["light"]]
    assert len(lights) == 11
    for light in lights:
        if light["ref"].startswith("object.38.roomwash."):
            assert light["intensity"] == 1.0
            light["intensity"] = 3.0
        if light["ref"].startswith("object.8.underside."):
            assert light["intensity"] == .30
            light["intensity"] = .70
    lines = ["# Private B3 office V3 warm source balance; native review pending."]
    for key in ("inherit", "source", "ambient", "exposure", "fog", "effects", "fixture_flicker", "tint"):
        lines.append(key + " = " + json.dumps(parsed[key]))
    for name, override in parsed["override"].items():
        lines.extend(["", f'[override."{name}"]', "enabled = " + json.dumps(override["enabled"])])
    for light in lights:
        lines.extend(["", "[[light]]"])
        for key in ("ref", "fixture_ref", "kind", "at", "color", "intensity", "range", "radius", "flicker"):
            lines.append(key + " = " + json.dumps(light[key]))
    candidate = "\n".join(lines) + "\n"
    assert len(tomllib.loads(candidate)["light"]) == 11
    profile.write_text(candidate)
    lab = R / "build/lighting-lab-5090-current"
    for room in ("room5090", "room5091"):
        result = export_profile(profile, lab / "readings", R / "assets", lab / "built" / room / (room + ".lights"))
        assert result["exported_lights"] == 11
    rig = lab / "built/room5090/room5090.lights"
    assert sha(rig) == sha(lab / "built/room5091/room5091.lights")
    receipt = dict(status="private V3 source balance; bake/native review pending",
                   v2_profile_sha256=V2_SHA, profile_sha256=sha(profile),
                   lights_sha256=sha(rig), active_lights=11,
                   ceiling_roomwash_intensity=3.0, desk_underside_intensity=.70)
    (W / "room3d/qa/ROOM5090_SOURCE_BALANCE_V3_20261024.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
