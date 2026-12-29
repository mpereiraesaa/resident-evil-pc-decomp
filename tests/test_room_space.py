"""Room proportions: the game's side (RoomSpace.h) and the tool's push check."""
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


class RoomSpaceTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "linux" and shutil.which("g++"), "32-bit portable runtime harness")
    def test_runtime_moves_collision_triggers_and_walk_zones(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "build").mkdir()
            program = Path(folder) / "room-space-test"
            subprocess.run(["g++", "-m32", "-std=c++17", f"-I{ROOT / 'src'}", str(ROOT / "tests/room_space_test.cpp"),
                            "-o", str(program)], check=True)
            subprocess.run([str(program)], check=True, cwd=folder, timeout=30)

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "the room tools' environment")
    def test_pushed_object_stops_at_the_first_box_in_its_way(self):
        from room_space import travel
        crate, half = (1000, 1000), (400, 400)
        ahead, aside, touching = (2000, 0, 3000, 2000), (2000, 1500, 3000, 2000), (1300, 0, 3000, 2000)
        self.assertEqual(travel([ahead], crate, half, 0, 1), 600)
        self.assertEqual(travel([aside], crate, half, 0, 1), 6000)
        self.assertEqual(travel([touching], crate, half, 0, 1), 0)
        self.assertEqual(travel([ahead], crate, half, 0, -1), 6000)


if __name__ == "__main__":
    unittest.main()
