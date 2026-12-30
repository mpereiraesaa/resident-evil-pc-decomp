"""The redrawn text (tools/hd_font.py) must sit where the original's does."""
import re
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import hd_font  # noqa: E402

S = hd_font.S


@unittest.skipUnless((hd_font.DATA / "fontus.tim").exists() and Path(hd_font.SLAB).exists(),
                     "needs the game's data and the source typefaces")
class HdFontTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sheets = hd_font.sheets()

    def test_game_asks_for_these_sheets(self):
        source = (ROOT / "src/marni/MarniSystem.cpp").read_text(errors="replace")
        body = source[source.index("static bool IsTextSheet"):][:300]
        self.assertEqual(set(re.findall(r"0x([0-9A-F]{8})u", body)), set(self.sheets))

    def test_every_letter_keeps_its_cell_and_box(self):
        pixels, palette = hd_font.read_tim(hd_font.DATA / "fontus.tim")
        old = hd_font.ink_of(pixels, palette)
        new = self.sheets[hd_font.sheet_hash(pixels, palette)]
        self.assertEqual(new.shape, (256 * S, 256 * S, 4))
        light = (new[..., 0] > 150) & (new[..., 3] > 128)
        for index in range(127):
            u, v = index % 18 * 8, 28 + index // 18 * 14
            was = hd_font.box_of(old[v:v + 14, u:u + 8])
            now = hd_font.box_of(light[v * S:(v + 14) * S, u * S:(u + 8) * S].astype(float))
            self.assertEqual(was is None, now is None, index)
            if was:
                self.assertLess(np.abs(np.array(now) / S - was).max(), 1, index)

    def test_empty_cells_stay_empty(self):
        pixels, palette = hd_font.read_tim(hd_font.DATA / "fontus.tim")
        new = self.sheets[hd_font.sheet_hash(pixels, palette)]
        for index in (*range(2), *range(127, 144)):
            u, v = index % 18 * 8 * S, (28 + index // 18 * 14) * S
            self.assertEqual(new[v:v + 14 * S, u:u + 8 * S, 3].max(), 0, index)

    def test_title_words_keep_their_lines(self):
        for name in ("t_press.tim", "t_start.tim"):
            pixels, palette = hd_font.read_tim(hd_font.DATA / name)
            alpha = self.sheets[hd_font.sheet_hash(pixels, palette)][..., 3] > 128
            was, now = (pixels != 0).any(1), alpha.reshape(256, S, -1).any((1, 2))
            np.testing.assert_array_equal(was, now)


if __name__ == "__main__":
    unittest.main()
