"""The alpha of a photographed floor detail must vanish at its mesh edge."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from room3d_door_art import fade_alpha_at_polygon_edge  # noqa: E402
from room3d_reading import Builder, load_reading  # noqa: E402


class AlphaCutoutTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
