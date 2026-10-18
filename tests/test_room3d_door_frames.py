"""Measured trim can fit a doorway beside a wall without moving its leaf."""
import tempfile,unittest
from pathlib import Path
import numpy as np
from tests.test_room3d_quality_tools import build, Builder, load_reading, ASSETS
from room3d_audit import audit,read_marked


class DoorFrameTests(unittest.TestCase):
    def door(self,width=None,side='south',cap=None,head=None):
        body=f'[[door]]\nwall="{side}"\nspan=[1900,3200]\ntop=-3000\n'
        if width is not None:body+=f'frame_width={width}\n'
        if cap is not None:body+=f'frame_cap={cap}\n'
        if head is not None:body+=f'frame_head_height={head}\n'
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

    def test_default_cap_preserves_geometry_for_every_wall(self):
        for side in ['south','north','east','west']:
            with self.subTest(side=side):
                old, m = self.door(side=side)
                new, n = self.door(side=side, cap='true')
                self.assertEqual(m.lines, n.lines)
                self.assertEqual(old.door_leaves, new.door_leaves)

    def test_plain_casing_keeps_leaf_and_three_sided_trim(self):
        for side in ['south','north','east','west']:
            with self.subTest(side=side), tempfile.TemporaryDirectory() as tmp:
                old, m = self.door(width=120, side=side)
                new, n = self.door(width=120, side=side, cap='false')
                self.assertEqual(old.door_leaves, new.door_leaves)
                p = Path(tmp) / 'door.obj'
                p.write_text('\n'.join(n.lines))
                self.assertNotIn('open-edges', audit(p)['door.0']['failures'])
                vs, fs, labels, _, _ = read_marked(p)
                ps = vs[sorted({i for f, label in zip(fs, labels) if label == 'door.0' for i in f})]
                along = 0 if side in ('south','north') else 2
                np.testing.assert_allclose(ps[:, along].min(), 1780)
                np.testing.assert_allclose(ps[:, along].max(), 3320)
                np.testing.assert_allclose(ps[:, 1].min(), -3120)

    def test_invalid_cap_fails(self):
        for value in ['0','1','"false"','[]']:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'frame_cap must be a boolean'):
                self.door(cap=value)

    def test_default_head_matches_jamb_width_for_each_wall_and_cap(self):
        for side in ['south','north','east','west']:
            for cap in ['true','false']:
                with self.subTest(side=side, cap=cap):
                    old, m = self.door(width=300, side=side, cap=cap)
                    new, n = self.door(width=300, side=side, cap=cap, head=300)
                    self.assertEqual(m.lines, n.lines)
                    self.assertEqual(old.door_leaves, new.door_leaves)

    def test_measured_thin_head_preserves_wide_jambs_and_leaf(self):
        for side in ['south','north','east','west']:
            for cap in ['true','false']:
                with self.subTest(side=side, cap=cap), tempfile.TemporaryDirectory() as tmp:
                    old, _ = self.door(width=300, side=side, cap=cap)
                    new, mesh = self.door(width=300, side=side, cap=cap, head=110)
                    self.assertEqual(old.door_leaves, new.door_leaves)
                    p=Path(tmp)/'door.obj'; p.write_text('\n'.join(mesh.lines))
                    self.assertNotIn('open-edges', audit(p)['door.0']['failures'])
                    vs, fs, labels, _, _=read_marked(p)
                    ps=vs[sorted({i for f,label in zip(fs,labels) if label=='door.0' for i in f})]
                    along=0 if side in ('south','north') else 2
                    extra=50 if cap=='true' else 0
                    np.testing.assert_allclose([ps[:,along].min(),ps[:,along].max()], [1600-extra,3500+extra])
                    np.testing.assert_allclose(ps[:,1].min(), -3180 if cap=='true' else -3110)

    def test_invalid_head_height_fails(self):
        for value in ['0','-1','nan','inf','true','"110"','[]']:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError,'frame_head_height must be a finite positive'):
                self.door(head=value)

    def test_plain_casing_inherits_the_storey_translation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for side in ['south','north','east','west']:
                (root/'ROOM4020.toml').write_text(
                    'room="ROOM4020"\ndoor_art=true\n[shell]\nfloor=0\nceiling=-4200\n'
                    'auto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n'
                    f'[[door]]\nwall="{side}"\nspan=[1900,3200]\ntop=-3000\n'
                    'frame_cap=false\nframe_width=120\nframe_head_height=110\n')
                (root/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
                points = []
                for name, dy in [('ROOM4020',0), ('ROOM4021',6800)]:
                    b = Builder(load_reading(root/f'{name}.toml'), ASSETS/'Stage4/ROOM4020.RDT')
                    p = root/f'{name}.obj'; p.write_text('\n'.join(b.build().lines))
                    vs, fs, labels, _, _ = read_marked(p)
                    ps = vs[sorted({i for f, label in zip(fs, labels) if label == 'door.0' for i in f})].copy()
                    ps[:, 1] -= dy
                    points.append(ps)
                with self.subTest(side=side):
                    np.testing.assert_array_equal(points[0], points[1])


if __name__=='__main__':unittest.main()
