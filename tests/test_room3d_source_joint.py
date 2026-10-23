"""Source-authored joint texture survives periodic wrapping without repainting."""
import copy
import unittest

import numpy as np

from tools import room3d_reading as reading


class SourceJointTests(unittest.TestCase):
    def setUp(self):
        y, x = np.mgrid[:8, :12]
        self.source = np.stack((x * 11, y * 17, x + y), axis=-1).astype(np.uint8)
        self.entry = {'tile': [1200, 800],
                      'grout': {'width': [400, 200], 'source_joint': [0.5, 0.5]}}

    def test_real_pixels_reach_correct_edges_and_corner_quadrants(self):
        original = self.source.copy()
        output = reading._library_grout(self.source, self.entry)
        # A four-pixel vertical band and two-pixel horizontal band copied
        # around the source cross at x6/y4, with no resampling.
        for destination, source in [((3, 0), (3, 6)), ((3, 1), (3, 7)),
                                    ((3, 10), (3, 4)), ((3, 11), (3, 5)),
                                    ((0, 7), (4, 7)), ((7, 7), (3, 7)),
                                    ((0, 0), (4, 6)), ((0, 11), (4, 5)),
                                    ((7, 0), (3, 6)), ((7, 11), (3, 5))]:
            with self.subTest(destination=destination):
                np.testing.assert_array_equal(output[destination], original[source])
        np.testing.assert_array_equal(output[1:7, 2:10], original[1:7, 2:10])
        np.testing.assert_array_equal(self.source, original)
        self.assertEqual(output.dtype, np.uint8)

    def test_scalar_square_period_can_copy_source_detail_too(self):
        source = self.source[:, :8]
        entry = {'tile': 800, 'grout': {'width': 200, 'source_joint': [0.5, 0.5]}}
        output = reading._library_grout(source, entry)
        np.testing.assert_array_equal(output[0, 0], source[4, 4])
        np.testing.assert_array_equal(output[-1, -1], source[3, 3])
        np.testing.assert_array_equal(output[1:-1, 1:-1], source[1:-1, 1:-1])

    def test_invalid_crosses_and_incompatible_repainting_are_refused(self):
        for value in [None, [], [0.5], [0.5, 0.5, 0.5], [True, 0.5],
                      [0, 0.5], [1, 0.5], [float('nan'), 0.5],
                      [float('inf'), 0.5], [0.01, 0.5], [0.99, 0.5]]:
            entry = copy.deepcopy(self.entry)
            entry['grout']['source_joint'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                reading._library_grout(self.source, entry)
        for key, value in [('color', [20, 30, 40]), ('boards', True),
                           ('every', [600, 400]), ('butts', 2), ('tones', 0.2)]:
            entry = copy.deepcopy(self.entry)
            entry['grout'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                reading._library_grout(self.source, entry)

    def test_invalid_image_shapes_are_refused(self):
        for source in (np.zeros((0, 12, 3), np.uint8), np.zeros((8, 12), np.uint8),
                       np.zeros((8, 12, 4), np.uint8)):
            with self.subTest(shape=source.shape), self.assertRaises(ValueError):
                reading._library_grout(source, self.entry)


if __name__ == '__main__':
    unittest.main()
