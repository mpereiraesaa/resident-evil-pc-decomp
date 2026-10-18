"""Separate 3D hardware can replace its photo without synthesizing wood."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from tests.test_room3d_quality_tools import build,Builder,load_reading,ASSETS
import room3d_door_art as art


class ArtRepairTests(unittest.TestCase):
    def test_default_is_unchanged_and_hardware_uses_only_its_leaf_wood(self):
        colour=np.arange(48,dtype=np.float32).reshape(4,4,3);known=np.ones((4,4),bool)
        self.assertIs(art.repair_regions(colour,known,[])[0],colour)
        original=colour.copy();colour[1:3,2:4]=[255,200,0]
        result,mask=art.repair_regions(colour,known,[dict(source=[0,.25,.5,.75],target=[.5,.25,1,.75])])
        np.testing.assert_array_equal(result[1:3,2:4],original[1:3,0:2])
        np.testing.assert_array_equal(result[:,:2],colour[:,:2])
        np.testing.assert_array_equal(result[[0,3]],colour[[0,3]])
        np.testing.assert_array_equal(mask,known)

    def test_overlapping_copy_takes_a_snapshot_and_repairs_run_in_order(self):
        colour=np.broadcast_to(np.arange(4,dtype=np.float32)[None,:,None],(4,4,3)).copy()
        known=np.ones((4,4),bool)
        repairs=[dict(source=[0,0,.75,1],target=[.25,0,1,1]),dict(source=[.75,0,1,.5],target=[0,.5,.25,1])]
        result,_=art.repair_regions(colour,known,repairs)
        np.testing.assert_array_equal(result[0,:,0],[0,0,1,2])
        np.testing.assert_array_equal(result[2,:,0],[2,0,1,2])

    def test_feather_keeps_known_edges_but_never_blends_unknown_pixels(self):
        colour=np.full((12,12,3),30,np.float32);colour[6:,6:]=200
        known=np.ones((12,12),bool);known[6,6]=False
        result,mask=art.repair_regions(colour,known,[dict(source=[0,0,.5,.5],target=[.5,.5,1,1],feather=.25)])
        np.testing.assert_array_equal(result[6,6],[30]*3) # no unknown destination in the blend
        np.testing.assert_array_equal(result[6,7],[200]*3) # known outer border
        np.testing.assert_array_equal(result[9,9],[30]*3) # replacement interior
        np.testing.assert_array_equal(result[-1,-1],[30]*3) # no ghost at picture border
        self.assertTrue(30<result[7,7,0]<200)
        self.assertTrue(mask.all())
        for value in [-1,.5,True,'0.1',float('nan')]:
            with self.subTest(feather=value),self.assertRaisesRegex(ValueError,'feather'):
                art.repair_regions(colour,known,[dict(source=[0,0,.5,.5],target=[.5,.5,1,1],feather=value)])

    def test_unknown_source_and_invalid_rectangles_fail(self):
        colour=np.zeros((4,4,3),np.float32);known=np.ones((4,4),bool);known[0,0]=False
        good=dict(source=[0,0,.5,.5],target=[.5,.5,1,1])
        with self.assertRaisesRegex(ValueError,'unknown pixels'):art.repair_regions(colour,known,[good])
        for repairs in [True,{},[{}],[dict(good,extra=1)],[dict(good,source=[-1,0,.5,.5])],
                        [dict(good,source=[0,0,0,.5])],[dict(good,source=[0,0,float('nan'),1])],
                        [dict(good,source=[False,0,1,1])],[dict(good,source=[0,0,.01,.01])]]:
            with self.subTest(repairs=repairs),self.assertRaises(ValueError):art.repair_regions(colour,known,repairs)

    def test_light_match_uses_known_boundary_not_the_hardware_and_keeps_hue(self):
        colour=np.full((16,16,3),[40,20,10],np.float32)
        colour[:8,:8]=[20,10,5];colour[10:14,10:14]=[250,230,0]
        rule=dict(source=[0,0,.5,.5],target=[.5,.5,1,1],feather=.15)
        known=np.ones((16,16),bool)
        result,_=art.repair_regions(colour,known,[dict(rule,match_light=True)])
        np.testing.assert_array_equal(result[12,12],[40,20,10])
        plain,_=art.repair_regions(colour,known,[rule])
        np.testing.assert_array_equal(plain[12,12],[20,10,5])
        known[8:,8:]=False
        with self.assertRaisesRegex(ValueError,'known boundary'):
            art.repair_regions(colour,known,[dict(rule,match_light=True)])
        with self.assertRaisesRegex(ValueError,'true or false'):
            art.repair_regions(colour,np.ones((16,16),bool),[dict(rule,match_light=1)])
        colour[8:]=0
        with self.assertRaisesRegex(ValueError,'too dark'):
            art.repair_regions(colour,np.ones((16,16),bool),[dict(rule,match_light=True)])

    def test_pipeline_repairs_before_gain_and_refuses_unverifiable_built_donor(self):
        pixels=np.full((512,512,3),[30,20,10],np.float32);pixels[:256,256:]=[200,180,0]
        repair=dict(source=[0,0,.5,.5],target=[.5,0,1,.5])
        leaf=dict(material='doorart.0',map='target.png',repairs=[repair],gain=2)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);Image.new('RGB',(512,512),'red').save(out/'target.png')
            with patch.object(art,'rectify',return_value=(pixels,np.ones((512,512),bool),1)):
                art.paint(out,[leaf],[],lambda _: {},lambda *_: None)
            result=np.asarray(Image.open(out/'target.png'))
            np.testing.assert_array_equal(result[100,400],[60,40,20])
            with self.assertRaisesRegex(ValueError,'rectified source'):
                art.paint(out,[dict(leaf,art_from='donor.png')],[],lambda _: {},lambda *_: None)

    def test_builder_forwards_repairs_to_doors_and_flat_art(self):
        rule='art_repairs=[{source=[0,0,0.25,1],target=[0.75,0,1,1]}]\n'
        b,_=build('[[door]]\nwall="south"\nspan=[3000,4200]\ntop=-3000\n'+rule+
                  '[[object]]\nkind="rug"\nbox=[3000,4000,5000,5000]\n'+rule,
                  top='door_art=true\nstatic_paint=true\n')
        self.assertEqual(len(b.door_leaves),2)
        for leaf in b.door_leaves:
            self.assertEqual(leaf['repairs'],[dict(source=[0,0,.25,1],target=[.75,0,1,1])])

    def test_storey_inheritance_does_not_translate_picture_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'ROOM4020.toml').write_text('room="ROOM4020"\ndoor_art=true\n[shell]\nfloor=0\nceiling=-20000\nauto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n[[door]]\nwall="south"\nspan=[3000,4200]\ntop=-3000\nart_repairs=[{source=[0,0,0.25,1],target=[0.75,0,1,1]}]\n')
            (root/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
            leaves=[]
            for name in ['ROOM4020','ROOM4021']:
                b=Builder(load_reading(root/f'{name}.toml'),ASSETS/'Stage4/ROOM4020.RDT');b.build();leaves.append(b.door_leaves[0])
            self.assertEqual(leaves[0]['repairs'],leaves[1]['repairs'])
            self.assertEqual(leaves[1]['origin'][1]-leaves[0]['origin'][1],6800)


if __name__=='__main__':unittest.main()
