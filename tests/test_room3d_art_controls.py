"""Picture controls survive the builder, rectification and donor copy."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
from tests.test_room3d_quality_tools import build, room3d_door_art as art


class ArtControlTests(unittest.TestCase):
    def test_door_forwards_camera_exclusivity_occlusion_and_gain(self):
        b, _ = build('[[door]]\nwall="south"\nspan=[3000,4200]\ntop=-3000\n'
                     'art_camera=2\nart_exclusive=true\nart_occlusion=false\nart_gain=2.5\n',
                     top='door_art=true\n')
        leaf, = b.door_leaves
        self.assertEqual(leaf['art_camera'],2)
        self.assertTrue(leaf['art_exclusive'])
        self.assertFalse(leaf['occlusion'])
        self.assertEqual(leaf['gain'],2.5)

    def paint(self, gain=None, donor=False):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            leaf=dict(material='doorart.0',map='target.png')
            if gain is not None:leaf['gain']=gain
            Image.new('RGB',(512,512),'red').save(out/'target.png')
            pixels=np.full((512,512,3),[100,60,20],np.float32)
            if donor:
                Image.new('RGB',(512,512),(40,80,120)).save(out/'donor.png')
                leaf['art_from']='donor.png'
            with patch.object(art,'rectify',return_value=(pixels,np.ones((512,512),bool),1)):
                art.paint(out,[leaf],[],lambda _: {},lambda *_: None)
            return np.asarray(Image.open(out/'target.png')).copy()

    def test_default_preserves_pixels_and_gain_scales_actual_source(self):
        np.testing.assert_array_equal(self.paint()[100,100],[100,60,20])
        np.testing.assert_array_equal(self.paint(2.5)[100,100],[250,150,50])
        np.testing.assert_array_equal(self.paint(4)[100,100],[255,240,80])

    def test_borrowed_texture_is_exposed_after_copying(self):
        np.testing.assert_array_equal(self.paint(2,donor=True)[100,100],[80,160,240])

    def test_invalid_gain_fails_instead_of_destroying_the_picture(self):
        for gain in [0,-1,float('nan'),float('inf'),True,'2']:
            with self.subTest(gain=gain),self.assertRaisesRegex(ValueError,'finite positive'):
                self.paint(gain)


if __name__ == '__main__':
    unittest.main()
