"""An explicit HD exemplar can replace a solid's Kd without a flat fallback."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from room3d_reading import SOLIDS, cut_static_tiles
from room3d_handmade import write_mtl
from tests.test_room3d_quality_tools import build


class StaticSolidTests(unittest.TestCase):
    def make(self, material="iron"):
        return build(
            '[[object]]\nkind = "box"\nbox = [3000,4000,3300,4300]\ntop = -1500\n'
            f'material = "{material}"\n'
            f'[[exemplar]]\nmaterial = "{material}"\ncamera = 0\n'
            'at = [3000,-1000,2250]\na = [3900,-1000,2250]\nb = [3000,-1900,2250]\nside = 900\n',
            top="static_paint = true\n")

    def test_explicit_metal_exemplar_writes_actual_art_and_white_kd(self):
        original = dict(SOLIDS["iron"])
        builder, _ = self.make()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write_mtl(out, "room4020", builder.palette.spec)
            builder.palette.write_textures(out, 1)
            self.assertFalse((out / "iron.png").exists())
            # A nonuniform real source survives the complete tile extraction.
            yy, xx = np.mgrid[:960, :1280]
            art = np.stack([40 + xx / 10, 70 + yy / 20, 60 + xx / 30], axis=-1)
            with patch("room3d_reading.ArtSource.image", return_value=art):
                cut_static_tiles(builder, Path("ROOM4020.RDT"), out)
            pixels = np.asarray(Image.open(out / "iron.png"))
            self.assertGreater(float(pixels.std()), 5)
            self.assertTrue((out / "room4020.mtl").read_text().split("newmtl iron\n")[1]
                            .startswith("Kd 1.000 1.000 1.000\nmap_Kd iron.png\n"))
            self.assertEqual(builder.palette.spec["iron"]["tile"], (1800, 1800))
        self.assertEqual(SOLIDS["iron"], original)  # another room keeps its normal solid

    def test_no_square_keeps_existing_solid_and_emission_is_preserved(self):
        builder, _ = build('[[object]]\nkind = "box"\nbox = [3000,4000,3300,4300]\n'
                           'top = -1500\nmaterial = "iron"\n', top="static_paint = true\n")
        self.assertEqual(builder.palette.spec["iron"], SOLIDS["iron"])
        builder, _ = self.make("glow")
        self.assertTrue(builder.palette.spec["glow"]["emissive"])
        self.assertEqual(builder.palette.spec["glow"]["map"], "glow.png")

    def test_missing_art_fails_instead_of_leaving_a_plain_substitute(self):
        builder, _ = self.make("iron.bracket")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            builder.palette.write_textures(out, 1)
            with patch("room3d_reading.ArtSource.image", return_value=None):
                with self.assertRaisesRegex(ValueError, "no art for its explicit static square"):
                    cut_static_tiles(builder, Path("ROOM4020.RDT"), out)
            self.assertFalse((out / "iron-bracket.png").exists())


if __name__ == "__main__":
    unittest.main()
