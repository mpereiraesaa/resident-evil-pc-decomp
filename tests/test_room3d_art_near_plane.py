"""A camera inside a long runner may paint the portion in front of it."""

import unittest
import numpy as np

from tests.test_room3d_quality_tools import room3d_door_art as art


class ArtNearPlaneTests(unittest.TestCase):
    CAMERA = {'origin':[0,-1000,0], 'target':[0,-1000,1000], 'roll':0, 'fov':230}

    def paint(self, origin, length):
        leaf = dict(material='flatart.0', origin=origin, eu=(1,0,0), ev=(0,0,1),
                    lu=1000, lv=length, mirror=False, margin=0, min_density=0.001)
        image = np.full((960,1280,3), [180,90,40], dtype=np.float32)
        return art.rectify(leaf, {0:self.CAMERA}, {0:image}, np.zeros((0,3,3)))

    def test_visible_runner_survives_a_corner_behind_the_camera(self):
        colour, filled, share = self.paint((-500,0,-500),2500)
        self.assertGreater(share,0.1)
        self.assertTrue(filled.any())
        np.testing.assert_allclose(colour[filled],np.tile([180,90,40],(filled.sum(),1)),atol=0.001)

    def test_a_surface_wholly_behind_the_camera_remains_unseen(self):
        _, filled, share = self.paint((-500,0,-2500),1000)
        self.assertEqual(share,0)
        self.assertFalse(filled.any())


if __name__ == '__main__':
    unittest.main()
