#!/usr/bin/env python3
"""Check the ROOM40E0 lighting samples against the installed owner mesh."""
import hashlib
import subprocess
import sys
import tomllib
from pathlib import Path

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
    cwd=W, text=True).strip()).parent
sys.path.insert(0, str(W / "room3d/qa"))
from ROOM5080_geometry_20261024 import first_hit, geometry

OWNER_SHA = "5564ec0af73c8ada093e1fed289d8e34204191773b6d77a9de67e14317976d18"
CENTERS = {32: 9190, 38: 13210, 44: 8450, 50: 14170, 56: 19950,
           62: 9212, 68: 13410, 74: 17454, 80: 21612, 86: 25921}


def main():
    profile = tomllib.loads((W / "room3d/lighting/ROOM40E0.toml").read_text())
    lights = profile["light"]
    assert len(lights) == 30
    assert [int(light["fixture_ref"].split(".")[1]) for light in lights] == [
        22, 22, 24, 24, 26, 26, 88, 88, 90, 90,
        32, 32, 38, 38, 44, 44, 50, 50, 56, 56,
        62, 62, 68, 68, 74, 74, 80, 80, 86, 86]
    obj = R / "build/room3d-playtest/mods/Stage4/room40e0.obj"
    assert hashlib.sha256(obj.read_bytes()).hexdigest() == OWNER_SHA
    triangles, owners, materials = geometry(obj, OWNER_SHA)
    for light in lights:
        ref = int(light["fixture_ref"].split(".")[1])
        point = light["at"]
        if light["kind"] == "strip":
            toward_fixture = (-1, 0, 0) if ref == 90 else (0, 0, 1 if point[2] > 10000 else -1)
            expected_material, expected_distance = "glow", 18
        elif ref < 60:
            toward_fixture = (1 if point[0] < CENTERS[ref] else -1, 0, 0)
            expected_material, expected_distance = "glow.lamp", 83
        else:
            toward_fixture = (0, 0, 1 if point[2] < CENTERS[ref] else -1)
            expected_material, expected_distance = "glow.lamp", 83
        hit, distance, _ = first_hit(triangles, point, toward_fixture)
        assert owners[hit] == light["fixture_ref"], light["ref"]
        assert materials[hit] == expected_material, light["ref"]
        assert abs(distance - expected_distance) < 0.01, light["ref"]
        if light["kind"] == "tube":
            roomward = (0, 0, -1) if point[2] > 30000 else (
                (0, 0, 1) if point[2] < 3000 else (1, 0, 0))
            _, clear_distance, _ = first_hit(triangles, point, roomward)
            assert clear_distance > 3000, light["ref"]
    print(f"{len(lights)} source-bound samples; {len(triangles)} triangles; tube paths clear")


if __name__ == "__main__":
    main()
