"""A hidden door can sample its lit counterpart without touching that room."""

import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from tests.test_room3d_quality_tools import build, Builder, ASSETS
import room3d_reading
import room3d_door_art


class DoorSourceTests(unittest.TestCase):
    SOURCE = dict(room="ROOM4020", shell=dict(floor=0, ceiling=-4200, auto_ceiling=False),
                  zone=[dict(box=[0, 0, 1500, 1500])],
                  door=[dict(wall="north", span=[300, 1200], top=-2800)])
    TARGET = ('[[door]]\nwall = "south"\nspan = [3000, 4500]\ntop = -3300\n'
              'art_from = { room = "ROOM4020", door = 0 }\n')

    def target(self, source=None, text=None):
        given = copy.deepcopy(source or self.SOURCE)
        with patch.object(room3d_reading, "load_reading", return_value=given):
            return build(text or self.TARGET, top="door_art = true\n")

    def test_texture_uses_the_donor_frame_but_the_target_keeps_its_geometry(self):
        before = copy.deepcopy(self.SOURCE)
        builder, mesh = self.target()
        leaf, = builder.door_leaves
        self.assertEqual(leaf["origin"], (300, 0, 1360))
        self.assertEqual((leaf["lu"], leaf["lv"], leaf["art_room"]), (900, 2800, "ROOM4020"))
        self.assertIsNone(leaf["art_from"])
        self.assertEqual(self.SOURCE, before)
        # The target still has its wider leaf at its south wall, 160 recessed.
        points = [tuple(map(float, l.split()[1:4])) for l in mesh.lines if l.startswith("v ")]
        self.assertIn((3000, 0, 2090), points)
        self.assertIn((4500, -3300, 2090), points)

    def test_sampling_uses_donor_occluders_not_target_room_geometry(self):
        builder, mesh = self.target()
        leaf, = builder.door_leaves
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            Image.new("RGB", (512, 512), "red").save(out / leaf["map"])
            sampled = np.full((512, 512, 3), [20, 40, 60], np.float32)
            with patch.object(room3d_door_art, "rectify", return_value=(sampled, np.ones((512,512), bool), 1)) as rectify:
                room3d_door_art.paint(out, [leaf], mesh.lines, lambda _: {}, lambda *_: None)
            occluders = rectify.call_args.args[3]
            # A ray through the donor's west wall must be blocked. The target
            # room starts elsewhere and cannot supply that occlusion.
            start, end = np.array([[750, -1500, 750]], float), np.array([-500, -1500, 750], float)
            self.assertTrue(room3d_door_art.segment_blocked(start, end, occluders)[0])
            self.assertFalse(room3d_door_art.segment_blocked(
                start, end, room3d_door_art.mesh_triangles(mesh.lines))[0])
            np.testing.assert_array_equal(np.asarray(Image.open(out / leaf["map"]))[20,20], [20,40,60])

    def test_donor_frame_ignores_target_storey_offset_and_original_widening(self):
        source = copy.deepcopy(self.SOURCE)
        source["stretch_x"] = [[1200, 800]]
        text = self.TARGET.replace('top = -3300', 'top = 3500\nbottom = 6800\nart_dy = 6800\nart_room = "ROOM1060"')
        builder, _ = self.target(source, text)
        leaf, = builder.door_leaves
        self.assertEqual(leaf["origin"], (300, 0, 1360))
        self.assertEqual(leaf["art_dy"], 0)
        self.assertEqual(leaf["art_room"], "ROOM4020")

    def test_invalid_source_indices_and_unsafe_room_names_fail(self):
        for value in ('{ room = "../ROOM4020", door = 0 }', '{ room = "ROOM4020", door = -1 }',
                      '{ room = "ROOM4020", door = 2 }'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.target(text=self.TARGET.replace('{ room = "ROOM4020", door = 0 }', value))

    def test_source_leaf_measurements_are_local_and_cached_separately(self):
        second = self.TARGET.replace('span = [3000, 4500]', 'span = [4800, 6000]').replace(
            '{ room = "ROOM4020", door = 0 }',
            '{ room = "ROOM4020", door = 0, span = [400, 1100], top = -2500 }')
        builder, _ = self.target(text=self.TARGET + second)
        a, b = builder.door_leaves
        self.assertEqual((a["origin"], a["lu"], a["lv"]), ((300,0,1360), 900,2800))
        self.assertEqual((b["origin"], b["lu"], b["lv"]), ((400,0,1360), 700,2500))
        self.assertEqual(self.SOURCE["door"][0]["span"], [300,1200])


if __name__ == "__main__":
    unittest.main()
