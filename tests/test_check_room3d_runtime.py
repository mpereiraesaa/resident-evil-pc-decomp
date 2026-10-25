"""Source-only checks for the character picker portion of the Wine runner."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from check_room3d_runtime import character_selection_keys, observed_target_variant


class CharacterPickerTests(unittest.TestCase):
    def test_jill_waits_for_picker_fade_before_confirming(self):
        keys = character_selection_keys()
        self.assertEqual(keys[:2], [(39, 3000, 500), (13, 5500, 300)])
        self.assertEqual(sum(vk == 39 for vk, _, _ in keys), 1)
        self.assertTrue(all(start >= 6500 for _, start, _ in keys[2:]))
        self.assertLessEqual(len(keys), 128)

    def test_wrong_variant_is_detected_even_when_no_mesh_is_staged(self):
        log = (
            "[room3d] no mesh at Z:/mods/Stage2/room2030.obj\n"
            "[room3d] loaded Z:/mods/Stage1/room1061.obj (100 triangles)\n"
        )
        self.assertEqual(observed_target_variant(log, 2, 0x03), 0)
        self.assertIsNone(observed_target_variant(log, 2, 0x04))

    def test_loaded_variant_and_latest_attempt(self):
        log = (
            "[room3d] no mesh at Z:/mods/Stage2/room2030.obj\n"
            "[room3d] loaded Z:/mods/Stage2/room2031.obj (100 triangles)\n"
        )
        self.assertEqual(observed_target_variant(log, 2, 0x03), 1)


if __name__ == "__main__":
    unittest.main()
