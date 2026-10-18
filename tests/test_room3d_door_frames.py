"""Measured trim can fit a doorway beside a wall without moving its leaf."""
import tempfile,unittest
from pathlib import Path
import numpy as np
from tests.test_room3d_quality_tools import build
from room3d_audit import audit,read_marked


class DoorFrameTests(unittest.TestCase):
    def door(self,width=None,side='south'):
        body=f'[[door]]\nwall="{side}"\nspan=[1900,3200]\ntop=-3000\n'
        if width is not None:body+=f'frame_width={width}\n'
        return build(body,top='door_art=true\n')

    def test_default_170_emits_identical_geometry_for_all_wall_directions(self):
        for side in ['south','north','east','west']:
            with self.subTest(side=side):
                b,m=self.door(side=side);other,n=self.door(170,side)
                self.assertEqual(m.lines,n.lines);self.assertEqual(b.door_leaves,other.door_leaves)

    def test_narrow_trim_fits_the_corner_without_changing_the_leaf(self):
        old,wide=self.door();new,narrow=self.door(120)
        self.assertEqual(old.door_leaves,new.door_leaves)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'door.obj'
            p.write_text('\n'.join(narrow.lines));self.assertNotIn('open-edges',audit(p)['door.0']['failures'])
            vs,fs,labels,_,_=read_marked(p)
            ps=vs[sorted({i for f,label in zip(fs,labels) if label=='door.0' for i in f})]
            np.testing.assert_allclose(ps[:,0].min(),1730) # head cap projects50 beyond trim
            np.testing.assert_allclose(ps[:,0].max(),3370)
            stiles=ps[ps[:,1]>=-3000]
            self.assertGreater(stiles[:,0].min(),1764) # the corner's floor begins here

    def test_invalid_trim_width_fails(self):
        for w in ['0','-1','nan','inf','true','"120"']:
            with self.subTest(width=w),self.assertRaisesRegex(ValueError,'door frame_width must be a finite positive'):
                self.door(w)


if __name__=='__main__':unittest.main()
