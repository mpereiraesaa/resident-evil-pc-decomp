"""The fast room build must give what the Python reference gives."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import room3d_images as images  # noqa: E402
import room3d_native  # noqa: E402
import room3d_pack  # noqa: E402
import room3d_preview as preview  # noqa: E402
import room3d_projection as projection  # noqa: E402

CAMERA = dict(index=0, origin=[0, -800, -3000], target=[0, -500, 0], fov=200, roll=0)
OBJ = """mtllib room.mtl
v -900 0 0 1 0.5 0.25
v 900 0 0
v 900 -1500 300
v -900 -1500 300
v 0 0 -5000
vt 0 0
vt 2.5 0
vt 2.5 1.5
vt 0 1.5
g wall front
usemtl tiled
f 1/1 2/2 3/3 4/4
g hidden_1
usemtl plain
f 1/1 2/2 5/3
g
f -5 -4 -1
"""


class RoomFiles(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.obj = self.folder / "room.obj"
        self.obj.write_text(OBJ)
        (self.folder / "room.mtl").write_text(
            "newmtl tiled\nKd 0.9 0.8 0.7\nmap_Kd a.png\nre1_sampler linear_wrap\nnewmtl plain\nKd 0.2 0.4 0.6\n")
        (self.folder / "room.cameras").write_text("hide 0 hidden_1\n")
        pixels = np.random.default_rng(1).integers(0, 256, (37, 53, 3), dtype=np.uint8)
        Image.fromarray(pixels).save(self.folder / "a.png")


@unittest.skipUnless(room3d_native.library(), "needs a C++ compiler")
class NativeRaster(RoomFiles):
    def check(self, **filters):
        image, covered, depth = preview.render(self.obj, CAMERA, 640, 480, return_depth=True, **filters)
        reference, expected, reference_depth = preview._render_python(self.obj, CAMERA, 640, 480, **filters)
        np.testing.assert_array_equal(covered, expected)
        np.testing.assert_allclose(depth, reference_depth, rtol=1e-12)
        a, b = np.asarray(image).astype(int), np.asarray(reference).astype(int)
        # A sample exactly between two texels may take either.
        self.assertLess((np.abs(a - b) > 1).any(axis=-1).mean(), 0.002)
        return covered

    def test_matches_reference_with_near_clip_and_hidden_group(self):
        self.assertTrue(self.check().any())

    def test_filters(self):
        self.assertTrue(self.check(only_groups={"front"}).any())
        self.assertTrue(self.check(only_materials={"plain"}).any())
        self.assertFalse(self.check(only_materials={"absent"}).any())

    def test_depth_only_reads_no_texture(self):
        (self.folder / "a.png").unlink()
        image, covered, _ = preview.render(self.obj, CAMERA, return_depth=True, depth_only=True)
        self.assertIsNone(image)
        self.assertTrue(covered.any())

    def test_edited_mesh_is_read_again(self):
        self.assertTrue(preview.render(self.obj, CAMERA, depth_only=True)[1].any())
        self.obj.write_text("mtllib room.mtl\nv 0 0 0\n")
        self.assertFalse(preview.render(self.obj, CAMERA, depth_only=True)[1].any())


class StaticPaint(RoomFiles):
    def test_direct_records_match_the_general_path(self):
        self.obj.write_text(OBJ.replace("f -5 -4 -1", "f 1 2 5"))
        (self.folder / "room.cameras").write_text("nopaint tiled\nnopaint plain\n")
        with mock.patch.object(projection, "art_cameras", return_value=[CAMERA]):
            records, assignment, _, split = projection.assign(self.obj, None)
        direct, corners = projection.unpainted_records(self.obj, self.obj)
        self.assertEqual(direct, records)
        self.assertEqual(corners, [len(piece) for piece in split["pieces"]])
        self.assertTrue((assignment == -1).all())

    def test_a_material_that_takes_art_uses_the_general_path(self):
        (self.folder / "room.cameras").write_text("nopaint tiled\n")
        self.assertIsNone(projection.unpainted_records(self.obj, self.obj))

    def test_cross3(self):
        a, b = np.array([1.5, -2, 3]), np.array([4, 5.25, -6])
        np.testing.assert_array_equal(projection.cross3(a, b), np.cross(a, b))


class Images(unittest.TestCase):
    def test_flush_writes_final_set_only(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            first, second = Image.new("RGB", (4, 4), (1, 2, 3)), Image.new("RGB", (4, 4), (4, 5, 6))
            with images.deferred():
                images.save(first, folder / "a.png")
                images.save(second, folder / "a-lit.png")
                self.assertTrue(images.exists(folder / "a.png"))
                self.assertIs(images.load(folder / "a.png"), first)
                self.assertEqual(images.flush(folder, {"a.png"}), 1)
            self.assertEqual([p.name for p in folder.iterdir()], ["a-lit.png"])
            self.assertEqual(images.load(folder / "a-lit.png").getpixel((0, 0)), (4, 5, 6))
            self.assertFalse(images.exists(folder / "a.png"))

    def test_without_deferring_files_are_written_and_failures_leave_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.png"
            with self.assertRaises(RuntimeError), images.deferred():
                images.save(Image.new("RGB", (2, 2)), path)
                raise RuntimeError
            self.assertFalse(images.exists(path))
            images.save(Image.new("RGB", (2, 2)), path)
            self.assertTrue(path.exists())


class LibraryNames(unittest.TestCase):
    def test_same_bytes_take_the_installed_name_and_new_ones_their_own(self):
        with tempfile.TemporaryDirectory() as folder:
            built, installed = Path(folder) / "built", Path(folder) / "installed"
            built.mkdir()
            installed.mkdir()
            (installed / "old.dds").write_bytes(b"same")
            (built / "x.dds").write_bytes(b"same")
            (built / "y.dds").write_bytes(b"else")
            hashes = {"1": "x", "2": "y"}
            room3d_pack.reuse_names(built, installed, hashes)
            self.assertEqual(hashes["1"], "old")
            self.assertEqual({p.stem for p in built.iterdir()}, set(hashes.values()))
            self.assertNotIn("y", hashes.values())

    @unittest.skipUnless(room3d_pack.dds_encoder_available(), "needs Pillow's DXT writer")
    def test_the_installed_size_of_a_shared_picture_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            pixels = np.random.default_rng(2).integers(0, 256, (64, 64, 3), dtype=np.uint8)
            Image.fromarray(pixels).save(folder / "a.png")
            (folder / "built").mkdir()
            small, large = folder / "installed/shared.dds", folder / "built/x.dds"
            room3d_pack.encode_texture((str(folder / "a.png"), str(small), 32))
            job = (str(folder / "a.png"), str(large), 64)
            room3d_pack.encode_texture(job)
            hashes = {"1": "x"}
            room3d_pack.reuse_names(large.parent, small.parent, hashes, {"x": job}, (64, 32))
            self.assertEqual(hashes, {"1": "shared"})
            self.assertEqual([p.name for p in large.parent.iterdir()], ["shared.dds"])
            self.assertEqual((large.parent / "shared.dds").read_bytes(), small.read_bytes())


if __name__ == "__main__":
    unittest.main()
