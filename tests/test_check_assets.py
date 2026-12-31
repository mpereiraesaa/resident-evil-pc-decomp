"""The game's data keeps its compact formats and size limits (tools/check_assets.py)."""
import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import check_assets
import texture_library
from room3d_storage import compact_mods

ROOT = Path(__file__).resolve().parents[1]
ROOM = b"R1ROOM01\2\0\0\0" + b"room"


class Formats(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.stage = self.root / "assets/room3d/Stage1"
        self.library = self.root / "assets/room3d-textures"
        for path in (self.stage, self.root / "assets/room3d/lib", self.library):
            path.mkdir(parents=True)

    def problems(self, **limits):
        return check_assets.problems(self.root, {k.replace("_", "/"): v for k, v in limits.items()})

    def test_compact_files_pass(self):
        (self.stage / "room1050.r1m").write_bytes(ROOM)
        os.link(self.stage / "room1050.r1m", self.stage / "room1051.r1m")
        (self.root / "assets/room3d/lib/a.dds").write_bytes(b"R1LZ....")
        texture_library.save(Image.new("RGB", (64, 32)), "wall", self.library)
        texture_library.save(Image.new("RGBA", (64, 32), (9, 90, 9, 0)), "foliage-fern", self.library)
        self.assertEqual(self.problems(assets_room3d=1), [])

    def test_bulky_files_are_named(self):
        (self.stage / "room1050.r1m").write_bytes(b"R1ROOM01\1\0\0\0")
        (self.root / "assets/room3d/lib/a.dds").write_bytes(b"DDS ....")
        (self.stage / "room1050.obj").write_bytes(b"v")
        Image.new("RGB", (8, 8)).save(self.library / "wall.png")
        Image.new("RGB", (8, 8)).save(self.library / "floor.webp", lossless=True)
        found = self.problems()
        self.assertEqual([line.split(" ", 1)[0] for line in found], ["1", "1", "1", "2"])
        self.assertIn("texture_library.py tidy", found[3])

    def test_a_room_stored_once_per_player(self):
        for name in ("room1050.r1m", "room1051.r1m", "room1060.r1m"):
            (self.stage / name).write_bytes(ROOM + (b"x" if "106" in name else b""))
        (self.stage / "room1061.r1m").write_bytes(ROOM + b"y")            # a room of her own
        found = self.problems()
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("1 rooms stored once per player"))
        compact_mods(self.root / "assets/room3d", apply=True)
        self.assertEqual(self.problems(), [])

    def test_a_rig_with_too_many_lamps(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "Stage5").mkdir()
            rig = Path(folder) / "Stage5/room5050.lights"
            rig.write_text("modern_lighting 1\n" + "light 0 0 0 500 1 1 1 1 0 0 35 0\n" * 64)
            self.assertEqual(list(check_assets.light_problems(folder)), [])
            rig.write_text(rig.read_text() + "light 0 0 0 500 1 1 1 1 0 0 35 0\n")
            self.assertEqual(list(check_assets.light_problems(folder)), ["room5050.lights: 65 lamps, the game holds 64"])

    def test_a_folder_over_its_limit(self):
        (self.stage / "room1050.space").write_bytes(b"x" * 2_100_000)
        os.link(self.stage / "room1050.space", self.stage / "room1051.space")
        self.assertEqual(self.problems(assets_room3d=3), [])                 # two names, one file
        self.assertIn("assets/room3d takes 2 MB, over its 1 MB", self.problems(assets_room3d=1)[0])


class Pictures(unittest.TestCase):
    def test_a_dropped_png_is_used_then_converted(self):
        with tempfile.TemporaryDirectory() as folder:
            library = Path(folder)
            texture_library.save(Image.new("RGB", (16, 16), "red"), "wall", library)
            Image.new("RGB", (4096, 1024), "blue").save(library / "wall.png")
            self.assertEqual(texture_library.load("wall", library).size, (4096, 1024))     # the newer work
            self.assertEqual(texture_library.tidy(library), ["wall"])
            self.assertEqual([p.name for p in library.iterdir()], ["wall.webp"])
            image = texture_library.load("wall", library)
            self.assertEqual(image.size, (2048, 512))
            red, green, blue = image.getpixel((100, 100))
            self.assertTrue(red < 6 and green < 6 and blue > 249)
            self.assertEqual(check_assets.webp_side(library / "wall.webp"), 2048)
            self.assertEqual(texture_library.tidy(library), [])

    def test_a_broken_picture_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "wall.png").write_bytes(b"not a picture")
            with self.assertRaises(OSError):
                texture_library.tidy(folder)
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["wall.png"])

    def test_missing_picture_and_the_ones_in_git(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "no picture nothing"):
                texture_library.load("nothing", Path(folder))
            self.assertEqual(texture_library.find("terrace-night-forest-v1", Path(folder)),
                             ROOT / "room3d/textures/terrace-night-forest-v1.png")


@unittest.skipUnless((ROOT / "assets/room3d/lib").is_dir(), "needs the installed game data")
class InstalledData(unittest.TestCase):
    def test_formats_and_sizes(self):
        self.assertEqual(check_assets.problems(), [])


if __name__ == "__main__":
    unittest.main()
