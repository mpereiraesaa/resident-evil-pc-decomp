"""Rooms joined by a stair: the frames, the enemies' routes and the joined model."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from adapt_stair_navigation import seam_fields, seam_line  # noqa: E402
from room3d_join import join_lights, join_objects  # noqa: E402

FACE = """g {group}
usemtl planks
v 0 0 0 1 1 1
vt 0 0
v 10 0 0 1 1 1
vt 1 0
v 10 0 10 1 1 1
vt 1 1
f 1/1 2/2 3/3
# obj enclosure void
g void
usemtl soot
v -5 -5 -5 1 1 1
vt 0 0
v 15 5 15 1 1 1
vt 1 1
"""


class StairRoomTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "linux" and shutil.which("g++"), "32-bit portable runtime harness")
    def test_runtime_frames_and_routes(self):
        profiles = sorted(str(p) for p in (ROOT / "assets/room3d").glob("Stage*/room???0.stairs"))
        with tempfile.TemporaryDirectory() as folder:
            for name, arguments in (("stair_frame_test", []), ("stair_route_test", profiles)):
                program = Path(folder) / name
                subprocess.run(["g++", "-m32", "-O1", "-std=c++17", f"-I{ROOT / 'src'}", str(ROOT / f"tests/{name}.cpp"),
                                "-o", str(program)], check=True)
                subprocess.run([str(program), *arguments], check=True, timeout=60)

    def test_joined_model_is_moved_and_renumbered(self):
        text, groups = join_objects(FACE.format(group="floor"), FACE.format(group="wall_1"), [100, -6000, 7], "_up")
        lines = text.splitlines()
        self.assertEqual(groups, ["wall_1_up"])
        self.assertIn("usemtl planks_up", lines)
        self.assertIn("v 110 -6000 17 1 1 1", lines)
        self.assertIn("f 4/4 5/5 6/6", lines)
        self.assertEqual(lines.count("g void"), 1)      # one enclosure, round both rooms
        x = [float(line.split()[1]) for line in lines[lines.index("g void"):] if line.startswith("v ")]
        self.assertEqual((min(x), max(x), len(x)), (-5, 115, 24))
        self.assertEqual(lines[-1], "f 27/27 28/28 29/29 30/30")

    def test_joined_lights_keep_their_spots(self):
        joined = join_lights("exposure 1\nlight 1 2 3 500\n", "exposure 2\nlight 1 2 3 500\nspot 0 0 1 0 0.2\n", [10, 20, 30])
        self.assertEqual(joined, "exposure 1\nlight 1 2 3 500\nlight 11 22 33 500\nspot 1 0 1 0 0.2\n")

    def test_joined_lights_fit_the_game(self):
        lamp = "light {} 0 0 500 1 1 1 0.4 0 {} 35 0\n"
        own = "".join(lamp.format(i, i) for i in range(50))
        tubes = "".join(lamp.format(10000 * t + 400 * k, t) for t in range(4) for k in range(3))
        self.assertEqual(join_lights(own, tubes, [0, 0, 0]).count("light "), 62)     # it fits: nothing merged
        spot = lamp.format(90000, 9) + "spot 24 0 1 0 0.2\n"
        more = "".join(lamp.format(10000 * t + 400 * k, t) for t in range(8) for k in range(3))
        joined = join_lights(own, more + spot, [5, 0, 0]).splitlines()
        lamps = [line for line in joined if line.startswith("light ")]
        self.assertEqual(len(lamps), 50 + 8 + 1)
        self.assertEqual(lamps[51], "light 10405 0 0 500 1 1 1 1.2 0 1 35 0")        # the tube's middle, its whole strength
        self.assertEqual(joined[-1], "spot 58 0 1 0 0.2")
        with self.assertRaises(ValueError):
            join_lights(own, own, [0, 0, 0])

    def test_seam_lines(self):
        for line in ("seam 3 6500", "seam 3 6000 shifted 1650 7032", "seam 2 -4800 turned 23000 -100"):
            slot, *seam = seam_fields(line.split())
            self.assertEqual(seam_line(slot, seam), line)
        with self.assertRaises(ValueError):
            seam_fields("seam 3 6000 1650 7032".split())


if __name__ == "__main__":
    unittest.main()
