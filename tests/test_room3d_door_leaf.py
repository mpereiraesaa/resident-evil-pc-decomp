"""A leaf's actual surface, topology and texture mapping, independent of its frame."""
from collections import Counter
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from tests.test_room3d_quality_tools import build, Builder, load_reading
from room3d_door_art import segment_blocked


PANELS = [dict(outer=[.1,.1,.4,.4],inner=[.15,.15,.35,.35],depth=25),
          dict(outer=[.55,.55,.9,.9],inner=[.6,.6,.85,.85],depth=20)]


def leaf_faces(mesh):
    vertices, texcoords, faces = [], [], []
    material = None
    for line in mesh.lines:
        w = line.split()
        if w and w[0] == 'v':vertices.append(tuple(map(float,w[1:4])))
        elif w and w[0] == 'vt':texcoords.append(tuple(map(float,w[1:3])))
        elif w and w[0] == 'usemtl':material=w[1]
        elif w and w[0] == 'f' and material=='doorart.0':
            refs=[s.split('/')for s in w[1:]]
            faces.append([(vertices[int(r[0])-1],texcoords[int(r[1])-1])for r in refs])
    return faces


def triangles(faces):
    return np.asarray([[f[0][0],f[i][0],f[i+1][0]]
                       for f in faces for i in range(1,len(f)-1)],float)


class DoorLeafTests(unittest.TestCase):
    def door(self,side='south',panels=PANELS,thickness=80,art=True):
        b,_=build(f'[[door]]\nwall="{side}"\nline=5000\nspan=[3000,4200]\ntop=-3000\n',
                  top='door_art=true\n')
        reading=copy.deepcopy(b.reading)
        reading['door'][0].update(leaf_panels=copy.deepcopy(panels),leaf_thickness=thickness)
        reading['door_art']=art
        builder=Builder(reading,b.rdt_path)
        return builder,builder.build()

    def test_closed_leaf_edges_winding_and_noncollapsed_uvs_on_all_walls(self):
        for side,normal in [('south',(0,0,1)),('north',(0,0,-1)),
                            ('west',(1,0,0)),('east',(-1,0,0))]:
            for panels in [[],PANELS]:
                with self.subTest(side=side,panels=bool(panels)):
                    _,mesh=self.door(side,panels)
                    faces=leaf_faces(mesh);edges=Counter();n=np.array(normal);front=max(np.dot(p,n)for f in faces for p,uv in f)
                    uv_at={}
                    for f in faces:
                        ps=[p for p,uv in f]
                        for a,b in zip(ps,ps[1:]+ps[:1]):
                            self.assertNotEqual(a,b)
                            edges[tuple(sorted((a,b)))]+=1
                        uv=np.array([uv for p,uv in f]);p0=np.array(ps[0])
                        area=sum((np.cross(np.array(ps[i])-p0,np.array(ps[i+1])-p0)
                                  for i in range(1,len(ps)-1)),np.zeros(3))
                        self.assertGreater(np.linalg.norm(area),0)
                        self.assertTrue(((uv>=0)&(uv<=1)).all())
                        uv_area=abs(sum(a[0]*b[1]-a[1]*b[0]
                                        for a,b in ((uv[i]-uv[0],uv[i+1]-uv[0])
                                                    for i in range(1,len(uv)-1))))
                        self.assertGreater(uv_area,1e-8) # caps sample real grain across depth
                        depths=[np.dot(p,n)for p in ps]
                        if min(depths)>=front-25:
                            self.assertGreater(np.dot(area,n),0)
                            for p,tex in f:
                                if p in uv_at:self.assertEqual(uv_at[p],tex)
                                uv_at[p]=tex
                        if max(depths)<=front-80+25:self.assertLess(np.dot(area,n),0)
                    self.assertTrue(edges)
                    self.assertTrue(all(c==2 for c in edges.values()))
                    self.assertEqual(min(np.dot(p,n)for f in faces for p,uv in f),front-80)

    def test_panel_rays_hit_the_recessed_fields_not_an_overpainted_flat_card(self):
        _,mesh=self.door();tri=triangles(leaf_faces(mesh))
        start=np.array([[3924.,-2280.,4850.]])
        self.assertFalse(segment_blocked(start,np.array([3924.,-2280.,4816.]),tri)[0])
        self.assertTrue(segment_blocked(start,np.array([3924.,-2280.,4810.]),tri)[0])
        back=np.array([[3924.,-2280.,4750.]])
        self.assertFalse(segment_blocked(back,np.array([3924.,-2280.,4784.]),tri)[0])
        self.assertTrue(segment_blocked(back,np.array([3924.,-2280.,4790.]),tri)[0])

    def test_other_storey_keeps_the_panel_distances_uvs_and_picture_frame(self):
        lower,_=self.door()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            text=('room="ROOM4020"\ndoor_art=true\n[shell]\nfloor=0\nceiling=-4200\n'
                  'auto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n[[door]]\n'
                  'wall="south"\nline=5000\nspan=[3000,4200]\ntop=-3000\nleaf_thickness=80\n'
                  'leaf_panels=[{outer=[0.1,0.1,0.4,0.4],inner=[0.15,0.15,0.35,0.35],depth=25}]\n')
            (root/'ROOM4020.toml').write_text(text)
            (root/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
            a=Builder(load_reading(root/'ROOM4020.toml'),lower.rdt_path)
            shifted=load_reading(root/'ROOM4021.toml')
            self.assertEqual(shifted['door'][0]['leaf_thickness'],80)
            self.assertEqual(shifted['door'][0]['leaf_panels'][0]['depth'],25)
            b=Builder(shifted,lower.rdt_path)
            fa,fb=leaf_faces(a.build()),leaf_faces(b.build())
            self.assertEqual(len(fa),len(fb))
            for x,y in zip(fa,fb):
                self.assertEqual([uv for p,uv in x],[uv for p,uv in y])
                np.testing.assert_array_equal([p for p,uv in x],np.array([p for p,uv in y])-[0,6800,0])
            self.assertEqual(b.door_leaves[0]['origin'][1]-a.door_leaves[0]['origin'][1],6800)

    def test_existing_readings_never_enter_the_new_emitter(self):
        with patch('room3d_door_leaf.emit_closed_leaf',side_effect=AssertionError('unexpected leaf change')):
            for side in ['south','north','west','east']:
                build(f'[[door]]\nwall="{side}"\nspan=[3000,4200]\ntop=-3000\n',top='door_art=true\n')

    def test_measured_white_bevels_round_in_the_same_frame_in_both_storeys(self):
        # These photo measurements produce half-unit profile coordinates;
        # rounding after adding6800 previously moved some vertices by1 unit.
        panels=[dict(outer=[x0/512,y0/512,x1/512,y1/512],
                     inner=[a/512,b/512,c/512,d/512],depth=25)
                for x0,x1,a,c in [(66,225,86,205),(281,441,301,423)]
                for y0,y1,b,d in [(25,248,42,233),(269,477,287,459)]]
        lower,_=self.door()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for side in ['south','north','west','east']:
                text=('room="ROOM4020"\ndoor_art=true\n[shell]\nfloor=0\nceiling=-4200\n'
                      'auto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n[[door]]\n'
                      f'wall="{side}"\nline=5750\nspan=[2400,4075]\ntop=-3840\n'
                      'leaf_thickness=80\nleaf_panels=[\n')
                text+=''.join(f'{{outer={p["outer"]},inner={p["inner"]},depth=25}},\n'for p in panels)+']\n'
                (root/'ROOM4020.toml').write_text(text)
                base=leaf_faces(Builder(load_reading(root/'ROOM4020.toml'),lower.rdt_path).build())
                for dy in [6800,-6500]:
                    with self.subTest(side=side,dy=dy):
                        (root/'ROOM4021.toml').write_text(f'room="ROOM4021"\nbase={{reading="ROOM4020",y={dy}}}\n')
                        other=leaf_faces(Builder(load_reading(root/'ROOM4021.toml'),lower.rdt_path).build())
                        self.assertEqual(len(base),len(other))
                        for a,b in zip(base,other):
                            self.assertEqual([uv for p,uv in a],[uv for p,uv in b])
                            np.testing.assert_array_equal([p for p,uv in a],np.array([p for p,uv in b])-[0,dy,0])

    def test_invalid_leaf_data_fails_before_publishing_geometry(self):
        bad=[None,True,{},[True],[dict(PANELS[0],depth=True)],
             [dict(PANELS[0],depth=float('nan'))],[dict(PANELS[0],depth=40)],
             [dict(PANELS[0],outer=[0,.1,.4,.4])],
             [dict(PANELS[0],inner=[.05,.15,.35,.35])],
             [PANELS[0],PANELS[0]],[dict(PANELS[0],outer=[.1,.4,.4,.1])],
             [dict(PANELS[0],inner=[.15,.15,float('inf'),.35])]]
        # None deliberately selects a valid solid flat leaf when thickness is explicit.
        self.door(panels=bad.pop(0))
        for panels in bad:
            with self.subTest(panels=panels),self.assertRaises(ValueError):self.door(panels=panels)
        for thickness in [0,-1,True,float('nan'),float('inf'),'80',1200,50]:
            with self.subTest(thickness=thickness),self.assertRaises(ValueError):self.door(thickness=thickness)
        with self.assertRaisesRegex(ValueError,'require door_art'):self.door(art=False)


if __name__=='__main__':unittest.main()
