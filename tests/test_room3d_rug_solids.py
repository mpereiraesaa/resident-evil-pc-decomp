"""A runner remains one HD picture and can close its edges and underside."""
import tempfile
import unittest
from pathlib import Path
import numpy as np
from tests.test_room3d_quality_tools import build, ASSETS, Builder, load_reading
from room3d_audit import audit, read_marked, weld, edges_of


class RugSolidTests(unittest.TestCase):
    BODY='[[object]]\nkind="rug"\nbox=[3000,3500,6000,5000]\nmaterial="carpet"\nborder=40\n'

    def test_thick_rug_is_closed_with_textured_edges_and_whole_picture_uvs(self):
        b,m=build(self.BODY+'thickness=16\nedge_material="linen"\n',top='static_paint=true\n[materials]\nlinen={tile=[]}\n')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'rug.obj';p.write_text('\n'.join(m.lines))
            self.assertNotIn('open-edges',audit(p)['object.0']['failures'])
            vs,fs,labels,_,_=read_marked(p)
            representatives=weld(vs);edges={}
            for face,label in zip(fs,labels):
                if label!='object.0':continue
                for a,c in edges_of(face):
                    edge=tuple(sorted((representatives[a],representatives[c])))
                    if edge[0]!=edge[1]:edges[edge]=edges.get(edge,0)+1
            self.assertTrue(edges);self.assertTrue(all(n==2 for n in edges.values()))
            points=vs[sorted({i for face,label in zip(fs,labels) if label=='object.0' for i in face})]
            np.testing.assert_allclose(points.min(axis=0),[2960,-12,3460])
            np.testing.assert_allclose(points.max(axis=0),[6040,4,5040])
        leaf,=b.door_leaves
        self.assertEqual((leaf['origin'],leaf['lu'],leaf['lv']),((2960,-12,3460),3080,1580))
        self.assertIn('usemtl linen',m.lines)
        # Top vertices all address their position in the complete runner, even
        # across cell boundaries. No repeated or stretched per-cell pictures.
        vs=[];uvs=[];mat=None;top=[]
        for line in m.lines:
            w=line.split()
            if not w:continue
            if w[0]=='v':vs.append(tuple(map(float,w[1:4])))
            elif w[0]=='vt':uvs.append(tuple(map(float,w[1:3])))
            elif w[0]=='usemtl':mat=w[1]
            elif w[0]=='f' and mat==leaf['material']:
                for ref in w[1:]:
                    i,j=map(int,ref.split('/')[:2]);p=vs[i-1];uv=uvs[j-1]
                    np.testing.assert_allclose(uv,[(p[0]-2960)/3080,(p[2]-3460)/1580],atol=.0001)
                    top.append(p)
        self.assertGreater(len(top),4)

    def test_default_stays_flat_and_common_art_controls_are_honoured(self):
        b,m=build(self.BODY+'mirror=false\nart_camera=2\nart_exclusive=true\nart_occlusion=false\nart_gain=1.7\nart_margin=0\n',top='static_paint=true\n')
        leaf,=b.door_leaves
        self.assertFalse(leaf['mirror']);self.assertEqual(leaf['art_camera'],2)
        self.assertTrue(leaf['art_exclusive']);self.assertFalse(leaf['occlusion'])
        self.assertEqual((leaf['gain'],leaf['margin']),(1.7,0))
        label=None;ys=[]
        for line in m.lines:
            if line.startswith('# obj '):label=line.split()[2]
            elif line.startswith('v ') and label=='object.0':ys.append(float(line.split()[2]))
        self.assertEqual(set(ys),{-12})

    def test_inherited_rug_and_picture_frame_move_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'ROOM4020.toml').write_text('room="ROOM4020"\nstatic_paint=true\n[shell]\nfloor=0\nceiling=-30000\nauto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n'+self.BODY+'thickness=16\n')
            (root/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
            points=[];origins=[]
            for name,dy in [('ROOM4020',0),('ROOM4021',6800)]:
                b=Builder(load_reading(root/f'{name}.toml'),ASSETS/'Stage4/ROOM4020.RDT')
                label=None;ps=[]
                for line in b.build().lines:
                    if line.startswith('# obj '):label=line.split()[2]
                    elif line.startswith('v ') and label=='object.0':
                        x,y,z=map(float,line.split()[1:4]);ps.append((x,y-dy,z))
                points.append(ps);o=b.door_leaves[0]['origin'];origins.append((o[0],o[1]-dy,o[2]))
            self.assertEqual(points[0],points[1]);self.assertEqual(origins[0],origins[1])

    def test_invalid_thickness_fails(self):
        for value in ['-1','nan','inf','true','"16"']:
            with self.subTest(value=value),self.assertRaisesRegex(ValueError,'rug thickness must be a finite nonnegative'):
                build(self.BODY+f'thickness={value}\n',top='static_paint=true\n')


if __name__=='__main__':unittest.main()
