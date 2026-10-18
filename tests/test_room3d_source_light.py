"""Source shadows survive panel repairs without losing reconstructed detail."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
from tests.test_room3d_quality_tools import build, room3d_door_art as art


class SourceLightTests(unittest.TestCase):
    def test_repaired_grain_survives_the_photographed_shadow(self):
        yy, xx = np.mgrid[:64, :64]
        repaired = np.repeat((100 + (xx % 2) * 40)[..., None], 3, axis=2).astype(np.float32)
        shadow = np.linspace(1, .2, 64)[:, None, None]
        source = repaired * shadow
        result = art.preserve_source_light(repaired, source, np.ones((64, 64), bool), [8, .25, 1.5])
        self.assertLess(result[-1].mean(), result[0].mean() * .4)
        self.assertGreater(result[-1, 31, 0], result[-1, 30, 0] * 1.3)
        self.assertGreater(result.min(), 0)
        np.testing.assert_allclose(result[..., 0], result[..., 1])
        np.testing.assert_array_equal(repaired[0, 0], [100, 100, 100])

    def test_gain_limits_preserve_colour_and_cannot_blacken_a_repair(self):
        repaired = np.full((16, 16, 3), [80, 100, 120], np.float32)
        known = np.ones((16, 16), bool)
        dark = art.preserve_source_light(repaired, np.zeros_like(repaired), known, [2, .25, 1.5])
        bright = art.preserve_source_light(repaired, np.full_like(repaired, 255), known, [2, .25, 1.5])
        np.testing.assert_allclose(dark, repaired * .25)
        np.testing.assert_allclose(bright, repaired * 1.5)

    def test_unknown_source_and_invalid_controls_fail(self):
        colour = np.full((16, 16, 3), 80, np.float32)
        known = np.ones((16, 16), bool)
        for controls in [True, [], [2, 1], [0, .25, 1], [17, .25, 1], [2, 0, 1],
                         [2, 1, .25], [float('nan'), .25, 1], [2, .25, float('inf')], [True, .25, 1]]:
            with self.subTest(controls=controls), self.assertRaisesRegex(ValueError, 'art_preserve_light'):
                art.preserve_source_light(colour, colour, known, controls)
        known[0, 0] = False
        with self.assertRaisesRegex(ValueError, 'unknown pixels'):
            art.preserve_source_light(colour, colour, known, [2, .25, 1])

    def test_builder_forwards_the_opt_in_to_the_rectified_leaf(self):
        b, _ = build('[[door]]\nwall="south"\nspan=[3000,4200]\ntop=-3000\n'
                     'art_preserve_light=[32,0.25,1.5]\n', top='door_art=true\n')
        self.assertEqual(b.door_leaves[0]['preserve_light'], [32, .25, 1.5])

    def test_rectified_donor_keeps_source_controls_unless_target_overrides(self):
        import copy
        import room3d_reading
        from tests.test_room3d_door_sources import DoorSourceTests
        source = copy.deepcopy(DoorSourceTests.SOURCE)
        source['door'][0]['art_preserve_light'] = [16, .4, 1.2]
        for extra, expected in [('', [16, .4, 1.2]), ('art_preserve_light=[32,0.25,1.5]\n', [32, .25, 1.5])]:
            with self.subTest(extra=extra), patch.object(room3d_reading, 'load_reading', return_value=source):
                b, _ = build(DoorSourceTests.TARGET + extra, top='door_art=true\n')
            self.assertIsNone(b.door_leaves[0]['art_from'])
            self.assertEqual(b.door_leaves[0]['preserve_light'], expected)

    def paint(self, controls=None, donor=False):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            Image.new('RGB', (512, 512), 'red').save(out/'target.png')
            leaf = dict(material='doorart.0', map='target.png', rebuild_below=[.56, .47])
            if controls is not None:
                leaf['preserve_light'] = controls
            if donor:
                leaf['art_from'] = 'donor.png'
            source = np.full((512, 512, 3), 120, np.float32)
            source[280:] *= .25
            with patch.object(art, 'rectify', return_value=(source, np.ones((512,512), bool), 1)):
                art.paint(out, [leaf], [], lambda _: {}, lambda *_: None)
            return np.asarray(Image.open(out/'target.png')).copy()

    def test_pipeline_captures_source_before_rebuild_mutates_it(self):
        default = self.paint()
        restored = self.paint([32, .25, 1.5])
        self.assertGreater(default[450].mean(), 85)
        self.assertLess(restored[450].mean(), 40)
        np.testing.assert_allclose(restored[50].mean(), default[50].mean(), atol=1)

    def test_omitted_control_preserves_existing_output(self):
        with patch.object(art, 'preserve_source_light', side_effect=AssertionError('opt-in only')):
            self.paint()

    def test_file_donor_cannot_silently_discard_requested_source_light(self):
        with self.assertRaisesRegex(ValueError, 'rectified source'):
            self.paint([32, .25, 1.5], donor=True)


if __name__ == '__main__':
    unittest.main()
