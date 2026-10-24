#!/usr/bin/env python3
"""Broaden the office's ceiling and desk pools from its existing sources."""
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
sys.path.insert(0, str(W / "room3d/qa"))
sys.path.insert(0, str(R / "tools"))
from ROOM5090_SOURCE_LIGHTING_20261024 import geometry, sha
from ROOM5080_geometry_20261024 import first_hit
from room3d_mansion_lighting import export_profile

V1_SHA = "92d07fd9851b0866b3e049082327a8db456b667912ce2688c11e24506ae74a11"


def main():
    profile = W / "room3d/lighting/ROOM5090.toml"
    assert sha(profile) == V1_SHA
    parsed = tomllib.loads(profile.read_text())
    assert len(parsed["light"]) == 9
    parsed["ambient"] = [.105, .095, .079]
    lights = [dict(light) for light in parsed["light"]]
    for light in lights[6:]:
        assert light["fixture_ref"] == "object.8" and light["intensity"] == .12
        light["intensity"] = .30

    obj = R / "build/room3d-playtest/mods/Stage5/room5090.obj"
    triangles, owners, materials = geometry(obj)
    proxies = []
    for number, z in enumerate((5895, 6105)):
        at = [7000, -5400, z]
        hit, distance, surface = first_hit(triangles, at, [0, -1, 0])
        assert owners[hit] == "object.38" and materials[hit] == "glow"
        assert abs(distance - 284) < .002
        lights.append(dict(ref=f"object.38.roomwash.{number}", fixture_ref="object.38",
                           kind="strip", at=at, color=[1.0, .94, .79],
                           intensity=1.0, range=8500, radius=160, flicker=0.0))
        proxies.append(dict(at=at, source="object.38/glow", first_hit_triangle=hit,
                            source_distance=distance, source_surface=surface.tolist()))
    assert len(lights) == 11
    lines = ["# Private B3 office V2 source balance; native review pending."]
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
    receipt = dict(status="private V2 source balance; bake/native review pending",
                   v1_profile_sha256=V1_SHA, profile_sha256=sha(profile),
                   lights_sha256=sha(rig), active_lights=11,
                   ceiling_roomwash=proxies, desk_underside_intensity=.30,
                   ambient=parsed["ambient"])
    (W / "room3d/qa/ROOM5090_SOURCE_BALANCE_V2_20261024.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "profile_sha256", "lights_sha256")}, indent=2))


if __name__ == "__main__":
    main()
