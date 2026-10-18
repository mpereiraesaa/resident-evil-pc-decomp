"""Thin oval fixtures retain closed geometry in both shared storeys."""
import tempfile
import unittest
from pathlib import Path
import numpy as np
from tests.test_room3d_quality_tools import build, ASSETS, Builder, load_reading
from room3d_audit import read_marked, weld, edges_of


class EllipsoidTests(unittest.TestCase):
    BODY='[[object]]\nkind="globe"\nat=[4000,5000]\ny=-2000\nradius=100\nmaterial="brass"\nrings=12\nsegments=32\n'

    def test_oval_has_measured_axis_bounds_and_closed_edges(self):
        _,mesh=build(self.BODY+'stretch=[1,2.5,0.2]\n')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'fixture.obj';p.write_text('\n'.join(mesh.lines))
            vs,fs,labels,_,_=read_marked(p);rep=weld(vs);edges={};ids=set()
            for face,label in zip(fs,labels):
                if label!='object.0':continue
                ids.update(face)
                for a,b in edges_of(face):
                    key=tuple(sorted((rep[a],rep[b])))
                    if key[0]!=key[1]:edges[key]=edges.get(key,0)+1
            self.assertTrue(edges)
            self.assertTrue(all(n==2 for n in edges.values()))
            points=vs[sorted(ids)]
            np.testing.assert_allclose(points.min(axis=0),[3900,-2250,4980])
            np.testing.assert_allclose(points.max(axis=0),[4100,-1750,5020])

    def test_scalar_stretch_keeps_the_existing_vertical_shape(self):
        _,scalar=build(self.BODY+'stretch=2.5\n')
        _,axes=build(self.BODY+'stretch=[1,2.5,1]\n')
        self.assertEqual([l for l in scalar.lines if l.startswith(('v ','f '))],
                         [l for l in axes.lines if l.startswith(('v ','f '))])

    def test_invalid_axis_scales_fail(self):
        for scales in ['[1,2]','[1,0,1]','[1,-1,1]','[1,nan,1]','[true,1,1]']:
            with self.subTest(scales=scales),self.assertRaisesRegex(ValueError,'three finite positive'):
                build(self.BODY+f'stretch={scales}\n')

    def test_inherited_ellipsoid_moves_with_its_storey(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp)
            (r/'ROOM4020.toml').write_text('room="ROOM4020"\n[shell]\nfloor=0\nceiling=-30000\nauto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n'+self.BODY+'stretch=[1,2.5,0.2]\n')
            (r/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
            models=[]
            for room,dy in [('ROOM4020',0),('ROOM4021',6800)]:
                builder=Builder(load_reading(r/f'{room}.toml'),ASSETS/'Stage4/ROOM4020.RDT')
                points=[];label=None
                for line in builder.build().lines:
                    if line.startswith('# obj '):label=line.split()[2]
                    elif line.startswith('v ') and label=='object.0':
                        x,y,z=map(float,line.split()[1:4]);points.append((x,y-dy,z))
                models.append(points)
            self.assertTrue(models[0]);self.assertEqual(models[0],models[1])


if __name__=='__main__':unittest.main()
