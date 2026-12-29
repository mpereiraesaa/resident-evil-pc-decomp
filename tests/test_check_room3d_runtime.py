"""Source-only checks for the character picker portion of the Wine runner."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from check_room3d_runtime import (
    character_selection_keys,
    controlled_start_room,
    direct_start_ready,
    install_room_fixture,
    observed_target_variant,
)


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

    def test_direct_start_requires_control_ack_mesh_and_stable_room(self):
        header = "[gameplay-test] seq=0 op=control stage=1 room=06 player=(18500,0,2500)\n"
        loaded = "[room3d] loaded Z:/mods/Stage1/room1061.obj (160390 triangles)\n"
        unstable = "[room3d-test] stage=1 room=06 camera=0 menu=0 door=1 standalone=1\n"
        stable = "[room3d-test] stage=1 room=06 camera=0 menu=0 door=0 standalone=0\n"
        self.assertEqual(controlled_start_room(header), (1, 0x06))
        self.assertFalse(direct_start_ready(header + loaded + unstable, 1, 0x06, 1))
        self.assertTrue(direct_start_ready(header + loaded + unstable + stable, 1, 0x06, 1))
        self.assertFalse(direct_start_ready(header + loaded + stable, 1, 0x06, 0))
        self.assertFalse(direct_start_ready(header + loaded + stable, 2, 0x06, 1))

    def test_cross_room_start_still_needs_debug_menu(self):
        log = (
            "[gameplay-test] seq=0 op=control stage=1 room=06 player=(18500,0,2500)\n"
            "[room3d] loaded Z:/mods/Stage2/room2031.obj (100 triangles)\n"
            "[room3d-test] stage=2 room=03 camera=0 menu=0 door=0 standalone=0\n"
        )
        self.assertFalse(direct_start_ready(log, 2, 0x03, 1))


class FixturePreviewTests(unittest.TestCase):
    def test_material_preview_follows_renamed_texture(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            source.mkdir()
            (source / 'room10e0.obj').write_text('mtllib room10e0.mtl\n')
            (source / 'room10e0.mtl').write_text(
                'newmtl wall\nmap_Kd wallpaper.png\n'
                'newmtl floor\nmap_Kd planks.png\n')
            (source / 'wallpaper.png').write_bytes(b'wall image')
            (source / 'wallpaper.png.r1p').write_bytes(b'keyed wall preview')
            (source / 'planks.png').write_bytes(b'floor image')
            destination = root / 'mods' / 'Stage1'
            install_room_fixture(source / 'room10e0.obj', destination, 'room10e0')
            self.assertIn('room10e0-wallpaper.png',
                          (destination / 'room10e0.mtl').read_text())
            self.assertEqual((destination / 'room10e0-wallpaper.png.r1p').read_bytes(),
                             b'keyed wall preview')
            self.assertFalse((destination / 'room10e0-planks.png.r1p').exists())


if __name__ == "__main__":
    unittest.main()
