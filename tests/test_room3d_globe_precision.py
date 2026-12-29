"""Thin hardware stays closed after OBJ export and the runtime's float32 parse."""
from collections import Counter
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from tests.test_room3d_quality_tools import build,Builder,load_reading,ASSETS
from room3d_handmade import Mesh


# The eight measured door globes, not a large easy-to-quantize sphere.
HARDWARE=[((2523,-1844,5600),72,[1,1.67,.15],24),
          ((2523,-1844,5700),65,1,32),
          ((29744,-8479,4040),60,[1,1.3,.18],24),
          ((16710,-8867,10635),26,1,24),
          ((16710,-8402,10635),26,1,24),
          ((3686,-8663,2760),38,[1,1.4,.15],24),
          ((3686,-8663,2840),25,1,32),
          ((1772,-8598,12270),15,[.2,8.33,1],24)]


def mesh():return Mesh('fixture',{'metal':{}},lambda p,n:(.5,.6,.7))


def parse(lines):
    vertices=[];uvs=[];faces=[]
    for l in lines:
        w=l.split()
        if w and w[0]=='v':vertices.append(tuple(map(float,w[1:])))
        elif w and w[0]=='vt':uvs.append(tuple(map(float,w[1:])))
        elif w and w[0]=='f':faces.append([int(s.split('/')[0])-1 for s in w[1:]])
    return np.array(vertices),np.array(uvs),faces


class GlobePrecisionTests(unittest.TestCase):
    def test_integer_default_keeps_the_committed_ascii_output(self):
        a=mesh();a.sphere((3686,-8663,2760),38,'metal',rings=24,segments=48,stretch=[1,1.4,.15]);a.box((0,-20,0),(20,0,20),'metal')
        self.assertEqual(hashlib.sha256(('\n'.join(a.lines)+'\n').encode()).hexdigest(),
                         '3f9e9df7703ecbcf013ea47a9737266901348d805b54ad30aeaec9633cc34927')
        b=mesh();b.sphere((3686,-8663,2760),38,'metal',rings=24,segments=48,stretch=[1,1.4,.15],precision=0);b.box((0,-20,0),(20,0,20),'metal')
        self.assertEqual(a.lines,b.lines)

    def test_actual_dense_hardware_is_closed_without_degenerate_float32_faces(self):
        for centre,radius,stretch,rings in HARDWARE:
            with self.subTest(centre=centre):
                m=mesh();m.sphere(centre,radius,'metal',rings=rings,segments=48,stretch=stretch,precision=3)
                vertices,uvs,faces=parse(m.lines);ps=vertices[:,:3].astype(np.float32).astype(float);edges=Counter()
                for f in faces:
                    points=[tuple(ps[i])for i in f]
                    self.assertEqual(len(points),len(set(points)))
                    p0=np.array(points[0]);area=sum((np.cross(np.array(points[i])-p0,np.array(points[i+1])-p0)for i in range(1,len(points)-1)),np.zeros(3))
                    self.assertGreater(np.linalg.norm(area),1e-8)
                    self.assertGreater(np.dot(area,np.mean(points,axis=0)-centre),0)
                    for a,b in zip(points,points[1:]+points[:1]):edges[tuple(sorted((a,b)))]+=1
                self.assertTrue(all(n==2 for n in edges.values()))
                self.assertTrue(np.isfinite(uvs).all());self.assertTrue(((uvs>=0)&(uvs<=1)).all())
                np.testing.assert_array_equal(vertices[:,3:],np.tile([.5,.6,.7],(len(vertices),1)))

    def test_precision_is_scoped_and_restored_after_emit_errors(self):
        m=mesh();m.sphere((10,-20,30),15,'metal',rings=24,segments=48,stretch=[.2,8.33,1],precision=3)
        self.assertEqual(m._vertex_precision,0)
        with patch.object(m,'poly_away',side_effect=RuntimeError('test emitter failure')):
            with self.assertRaises(RuntimeError):m.sphere((0,0,0),10,'metal',precision=3)
        self.assertEqual(m._vertex_precision,0)
        start=len(m.lines);m.box((.2,-20.2,.2),(20.2,.2,20.2),'metal')
        self.assertTrue(all('.' not in l.split()[1] for l in m.lines[start:] if l.startswith('v ')))

    def test_builder_forwards_precision_without_shifting_it_between_storeys(self):
        body=('room="ROOM4020"\nstatic_paint=true\n[shell]\nfloor=0\nceiling=-30000\nauto_ceiling=false\n'
              '[[zone]]\nbox=[1764,2250,7074,8136]\n[[object]]\nkind="globe"\nat=[1772,12270]\n'
              'y=-8598\nradius=15\nstretch=[0.2,8.33,1]\nrings=24\nsegments=48\nprecision=3\nmaterial="brass"\n')
        models=[]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'ROOM4020.toml').write_text(body)
            (root/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
            for room,dy in [('ROOM4020',0),('ROOM4021',6800)]:
                reading=load_reading(root/f'{room}.toml');self.assertEqual(reading['object'][0]['precision'],3)
                b=Builder(reading,ASSETS/'Stage4/ROOM4020.RDT');m=b.build();label=None;lines=[]
                for l in m.lines:
                    if l.startswith('# obj '):label=l.split()[2]
                    if label=='object.0':lines.append(l)
                v,uv,f=parse(lines);v[:,1]=np.round(v[:,1]-dy,3);models.append((v,uv))
        np.testing.assert_array_equal(models[0][0],models[1][0]);np.testing.assert_array_equal(models[0][1],models[1][1])

    def test_invalid_precision_does_not_change_mesh_state(self):
        for value in [True,-1,4,1.5,float('nan'),'3']:
            m=mesh()
            with self.subTest(value=value),self.assertRaisesRegex(ValueError,'globe precision'):
                m.sphere((0,0,0),15,'metal',precision=value)
            self.assertEqual(m._vertex_precision,0)
        _,m=build('[[object]]\nkind="globe"\nat=[4000,5000]\ny=-2000\nradius=15\nprecision=3\n')
        self.assertEqual(m._vertex_precision,0)


if __name__=='__main__':unittest.main()
