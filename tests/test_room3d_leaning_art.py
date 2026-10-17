"""A tilted canvas keeps its HD picture in static paint and in both storeys."""

import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from room3d_reading import Builder, load_reading
from room3d_door_art import rectify, project, bilinear
from tests.test_room3d_quality_tools import ASSETS, build


class LeaningArtTests(unittest.TestCase):
    PAINTING = ('[[painting]]\nwall = "south"\nspan = [3000, 4200]\n'
                'y = [-3000, -2000]\nlean = 300\n')

    def test_static_canvas_cuts_on_its_real_plane_with_full_leaf_uvs(self):
        builder, mesh = build(self.PAINTING, top="static_paint = true\n")
        leaf, = builder.door_leaves
        self.assertEqual(leaf["origin"], (4200, -2000, 2320))
        far = np.array(leaf["origin"]) + np.array(leaf["ev"]) * leaf["lv"]
        np.testing.assert_allclose(far, [4200, -3000, 2620])
        self.assertAlmostEqual(leaf["lv"], math.hypot(1000, 300))
        self.assertIn(f"nopaint {leaf['material']}", builder.hides_text().splitlines())
        self.assertIn(f"notile {leaf['material']}", builder.hides_text().splitlines())
        # The actual emitted canvas uses its leaf frame, without repeated UVs.
        uv, active, used = [], None, []
        for line in mesh.lines:
            words = line.split()
            if words and words[0] == "vt":
                uv.append(tuple(map(float, words[1:3])))
            elif words and words[0] == "usemtl":
                active = words[1]
            elif words and words[0] == "f" and active == leaf["material"]:
                used.extend(uv[int(r.split("/")[1]) - 1] for r in words[1:])
        self.assertTrue(used)
        self.assertEqual(tuple(np.min(used, axis=0)), (0, 0))
        self.assertEqual(tuple(np.max(used, axis=0)), (1, 1))

    def test_rectified_pixels_match_the_tilted_canvas_not_its_wall(self):
        builder, _ = build(self.PAINTING, top="static_paint = true\n")
        leaf, = builder.door_leaves
        camera = dict(index=0, origin=[3600, -2200, 6500], target=[3600, -2500, 2400],
                      fov=230, roll=0)
        yy, xx = np.mgrid[:960, :1280]
        art = np.stack([xx / 5, yy / 4, 50 + xx * 0], axis=-1).astype(float)
        colour, filled, share = rectify(leaf, {0: camera}, {0: art}, np.zeros((0, 3, 3)))
        self.assertGreater(share, .99)
        for y, x in ((60, 60), (60, 450), (400, 80), (400, 430)):
            point = (np.array(leaf["origin"]) + (x + .5) / 512 * leaf["lu"] * np.array(leaf["eu"])
                     + (1 - (y + .5) / 512) * leaf["lv"] * np.array(leaf["ev"]))
            sx, sy, _ = project(point, camera)
            expected = bilinear(art, sx * 4 - .5, sy * 4 - .5)
            self.assertTrue(filled[y, x])
            np.testing.assert_allclose(colour[y, x], expected, atol=1)

    def test_inherited_storey_keeps_canvas_geometry_and_art_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ROOM4020.toml").write_text(
                'room = "ROOM4020"\nseed = 1\nstatic_paint = true\n[shell]\n'
                'floor = 0\nceiling = -30000\nauto_ceiling = false\n'
                '[[zone]]\nbox = [1764,2250,7074,8136]\n' + self.PAINTING)
            (root / "ROOM4021.toml").write_text(
                'room = "ROOM4021"\nbase = { reading = "ROOM4020", y = 6800 }\n')
            leaves = []
            for name in ("ROOM4020", "ROOM4021"):
                b = Builder(load_reading(root / f"{name}.toml"), ASSETS / "Stage4/ROOM4020.RDT")
                b.build()
                leaf, = b.door_leaves
                leaves.append(leaf)
            a, b = leaves
            np.testing.assert_allclose(np.array(b["origin"]) - a["origin"], [0, 6800, 0])
            self.assertEqual((a["eu"], a["ev"], a["lu"], a["lv"]),
                             (b["eu"], b["ev"], b["lu"], b["lv"]))
            self.assertEqual((b["art_room"], b["art_dy"]), ("ROOM4020", 6800))

    def test_a_second_camera_supplies_the_picture_head_before_extension(self):
        leaf = dict(material="flatart.0", origin=(0, 0, 0), eu=(1, 0, 0), ev=(0, -1, 0),
                    lu=4000, lv=3000, mirror=False, double=False, margin=0)
        cameras = {i: dict(index=i, origin=[2000, y, 3000], target=[2000, y, 0],
                           fov=230, roll=0) for i, y in enumerate((-500, -2500))}
        # The primary view sees the lower part; the other sees its cropped head.
        art = {0: np.full((960, 1280, 3), [180, 30, 20], dtype=float),
               1: np.full((960, 1280, 3), [20, 40, 190], dtype=float)}
        colour, filled, share = rectify(leaf, cameras, art, np.zeros((0, 3, 3)))
        self.assertGreater(share, .99)
        np.testing.assert_allclose(colour[20, 256], [20, 40, 190], atol=1)
        np.testing.assert_allclose(colour[490, 256], [180, 30, 20], atol=1)


if __name__ == "__main__":
    unittest.main()
