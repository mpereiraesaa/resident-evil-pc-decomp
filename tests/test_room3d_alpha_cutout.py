"""The alpha of a photographed floor detail must vanish at its mesh edge."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from room3d_door_art import fade_alpha_at_polygon_edge, red_chroma_coverage  # noqa: E402
from room3d_reading import Builder, load_reading, wall_cutout  # noqa: E402


class AlphaCutoutTests(unittest.TestCase):
    def test_wall_mask_rejects_warm_plaster_but_keeps_red_blood(self):
        pixels = np.array([[[75, 65, 45], [60, 25, 18], [40, 22, 16]]], np.float32)
        carpet = red_chroma_coverage(pixels, "red_chroma")
        wall = red_chroma_coverage(pixels, "red_chroma_wall")
        self.assertAlmostEqual(float(carpet[0, 0]), 7 / 24)
        self.assertEqual(float(wall[0, 0]), 0)
        self.assertEqual(float(wall[0, 1]), 1)
        self.assertGreater(float(wall[0, 2]), 0)
        self.assertLess(float(wall[0, 2]), 0.5)
        with self.assertRaisesRegex(ValueError, "unknown art alpha mask"):
            red_chroma_coverage(pixels, "unknown")

    def test_fade_reaches_irregular_mesh_edge_without_dimming_centre(self):
        alpha = np.full((64, 64), 255, np.uint8)
        # The diagonal is inside the texture rectangle: fading its four
        # borders would leave a visible triangle edge in the room.
        result = fade_alpha_at_polygon_edge(
            alpha, [(0.2, 0.2), (0.8, 0.2), (0.2, 0.8)], feather=6)
        self.assertLessEqual(int(result[32, 32]), 10)
        self.assertEqual(int(result[22, 22]), 255)
        self.assertLess(int(result[13, 32]), 255)

    def test_floor_cutout_carries_its_actual_polygon_into_art_leaf(self):
        assets = next(p / "assets" / "USA" for p in (ROOT, *ROOT.parents)
                      if (p / "assets" / "USA" / "Stage4" / "ROOM4020.RDT").is_file())
        with tempfile.TemporaryDirectory() as directory:
            reading_path = Path(directory) / "ROOM4020.toml"
            reading_path.write_text(
                'room = "ROOM4020"\nseed = 1\n'
                '[shell]\nfloor = 0\nceiling = -4200\n'
                '[[zone]]\nbox = [1764, 2250, 7074, 8136]\n'
                '[[object]]\nkind = "floor_cutout"\n'
                'outline = [[3000, 3000], [3300, 3000], [3000, 3300]]\n'
                'material = "floor"\nart_alpha = "red_chroma"\n')
            builder = Builder(load_reading(reading_path), assets / "Stage4" / "ROOM4020.RDT")
            builder.build()
        leaf = next(item for item in builder.door_leaves if item.get("alpha_outline"))
        self.assertEqual(leaf["alpha_outline"], [(0.0, 1.0), (1.0, 1.0), (0.0, 0.0)])
        self.assertEqual(builder.palette.spec[leaf["material"]]["opacity"], 0.999)

    def test_wall_blood_cutout_fades_at_its_shaped_edge(self):
        assets = next(p / "assets" / "USA" for p in (ROOT, *ROOT.parents)
                      if (p / "assets" / "USA" / "Stage2" / "ROOM2110.RDT").is_file())
        reading = ROOT / "room3d" / "readings" / "ROOM2110.toml"
        builder = Builder(load_reading(reading), assets / "Stage2" / "ROOM2110.RDT")
        builder.build()
        leaves = [leaf for leaf in builder.door_leaves
                  if leaf.get("alpha_mask") == "red_chroma_wall"]
        self.assertEqual(len(leaves), 1)
        outline = leaves[0]["alpha_outline"]
        self.assertEqual(len(outline), 18)
        self.assertTrue(all(0 <= u <= 1 and 0 <= v <= 1 for u, v in outline))
        self.assertEqual(leaves[0]["alpha_feather"], 12)

    def test_alpha_wall_decal_has_no_opaque_back_or_edge(self):
        class Mesh:
            def __init__(self):
                self.materials = []

            def poly_away(self, points, material, away):
                self.materials.append(material)

        outline = [(0, -100), (100, -100), (100, 0), (0, 0)]
        solid, decal = Mesh(), Mesh()
        wall_cutout(solid, "east", 3900, 1, outline, "art", "plaster")
        wall_cutout(decal, "east", 3900, 1, outline, "art", "plaster", front_only=True)
        self.assertEqual(decal.materials, ["art", "art"])
        self.assertGreater(len(solid.materials), len(decal.materials))
        self.assertIn("plaster", solid.materials)


if __name__ == "__main__":
    unittest.main()
