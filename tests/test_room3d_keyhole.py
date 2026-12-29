"""Keyholes stay open, rim and well are closed solids, including float32 exports."""
from collections import Counter
import copy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from tests.test_room3d_quality_tools import build, Builder, load_reading, ASSETS
from room3d_handmade import Mesh
from room3d_keyhole import emit_keyhole_plate
from room3d_door_art import segment_blocked


SPEC = dict(at=[3686.125, 2760], y=-8509.625, wall='south', radii=[30, 38],
            thickness=7, hole_radius=8, hole_y=-6, stem_half_width=4,
            stem_bottom=16, segments=64)
BODY = ('[[object]]\nkind="keyhole_plate"\nat=[3686.125,2760]\ny=-8509.625\n'
        'wall="south"\nradii=[30,38]\nthickness=7\nhole_radius=8\nhole_y=-6\n'
        'stem_half_width=4\nstem_bottom=16\nsegments=64\nmaterial="steel.test"\n')


def parse(mesh):
    vertices, uvs, faces, material = [], [], [], None
    for line in mesh.lines:
        w = line.split()
        if w[0] == 'v': vertices.append(tuple(map(float, w[1:4])))
        elif w[0] == 'vt': uvs.append(tuple(map(float, w[1:3])))
        elif w[0] == 'usemtl': material = w[1]
        elif w[0] == 'f':
            refs = [list(map(int, t.split('/')[:2])) for t in w[1:]]
            faces.append((material, [(vertices[a-1], uvs[b-1]) for a, b in refs]))
    return faces


def make(spec=None, well=False):
    mesh = Mesh('fixture', {'metal': {}, 'well': {}}, lambda p, n: (.6, .5, .4))
    s = dict(SPEC if spec is None else spec)
    if well: s.update(well_material='well', well_depth=4.5, well_thickness=1)
    emit_keyhole_plate(mesh, s, 'metal', 'well' if well else None)
    return mesh


def triangles(faces):
    return np.array([[f[0][0], f[i][0], f[i+1][0]] for _, f in faces for i in range(1, len(f)-1)])


class KeyholeTests(unittest.TestCase):
    def test_rim_and_optional_well_are_closed_after_float32_at_all_four_facings(self):
        for wall in ['south', 'north', 'west', 'east']:
            for well in [False, True]:
                with self.subTest(wall=wall, well=well):
                    faces = parse(make(dict(SPEC, wall=wall), well))
                    self.assertEqual(len(faces), 256 + (6 if well else 0))
                    edges = Counter()
                    for mat, f in faces:
                        points = [tuple(np.float32(p).astype(float)) for p, uv in f]
                        self.assertEqual(len(set(points)), len(points))
                        for i in range(1, len(points)-1):
                            a, b, c = np.array([points[0], points[i], points[i+1]])
                            self.assertGreater(np.linalg.norm(np.cross(b-a, c-a)), 1e-8)
                        for a, b in zip(points, points[1:]+points[:1]): edges[(mat, tuple(sorted((a, b))))] += 1
                        self.assertTrue(np.isfinite([uv for p, uv in f]).all())
                    self.assertTrue(all(n == 2 for n in edges.values()))

    def test_opening_rim_and_recessed_well_rays(self):
        for wall, normal in [('south', (0,0,1)), ('north', (0,0,-1)),
                             ('west', (1,0,0)), ('east', (-1,0,0))]:
            normal = np.array(normal); u = np.array([normal[2], 0, -normal[0]])
            origin = np.array([*SPEC['at'][:1], SPEC['y'], SPEC['at'][1]])
            for local, blocked in [((0,-6),False), ((0,12),False), ((22,0),True), ((10,12),True)]:
                with self.subTest(wall=wall, point=local):
                    point = origin + u*local[0] + [0,local[1],0]
                    tri = triangles(parse(make(dict(SPEC, wall=wall))))
                    self.assertEqual(bool(segment_blocked(np.array([point+normal*20]), point-normal*20, tri)[0]), blocked)
            tri = triangles(parse(make(dict(SPEC, wall=wall), True)))
            point = origin + [0,-6,0]
            self.assertFalse(segment_blocked(np.array([point+normal*20]), point-normal*3, tri)[0])
            self.assertTrue(segment_blocked(np.array([point+normal*20]), point-normal*6, tri)[0])

    def test_winding_is_outward_including_inside_slot_walls_and_well(self):
        # Consistent directed edges prove adjacent faces have opposite edge
        # directions; positive signed volume then selects outward orientation.
        for wall in ['south','north','west','east']:
            faces = parse(make(dict(SPEC, wall=wall), True))
            directed = Counter(); volumes = Counter()
            centre = np.array([SPEC['at'][0], SPEC['y'], SPEC['at'][1]])
            for mat, f in faces:
                ps = [p for p, uv in f]
                for a,b in zip(ps,ps[1:]+ps[:1]):directed[(mat,a,b)] += 1
                for i in range(1,len(ps)-1):
                    a,b,c=np.asarray([ps[0],ps[i],ps[i+1]])-centre
                    volumes[mat] += np.dot(a,np.cross(b,c))/6
            for (mat,a,b), count in directed.items():self.assertEqual(count,directed[(mat,b,a)])
            self.assertGreater(volumes['metal'],0);self.assertGreater(volumes['well'],0)

    def test_validation_rejects_invalid_controls_without_emitting_geometry(self):
        bad = [dict(wall='up'),dict(wall=[]),dict(at=[0]),dict(at=[True,0]),
               dict(y=float('nan')),dict(radii=[0,38]),dict(radii=[30,float('inf')]),
               dict(thickness=-1),dict(hole_radius=True),dict(stem_half_width=8),
               dict(stem_bottom=0),dict(hole_y=-35),dict(hole_radius=28),
               dict(segments=31),dict(segments=257),dict(segments=True),dict(segments=64.0),
               dict(well_depth=2),dict(well_material=''),dict(well_material=None)]
        for changes in bad:
            s=dict(SPEC,**changes);m=Mesh('fixture',{'metal':{}},lambda p,n:(1,1,1));before=m.lines[:]
            with self.subTest(changes=changes),self.assertRaisesRegex(ValueError,'keyhole_plate'):
                emit_keyhole_plate(m,s,'metal')
            self.assertEqual(m.lines,before);self.assertEqual(m._vertex_precision,0)
        for value in [0,-1,True,float('inf')]:
            for key in ['well_depth','well_thickness']:
                s=dict(SPEC,well_material='well',**{key:value})
                with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                    emit_keyhole_plate(Mesh('fixture',{},lambda p,n:(1,1,1)),s,'metal','well')

    def test_export_collapse_is_rejected_before_writing(self):
        for changes in [dict(thickness=.0001),dict(at=[1e20,2760]),dict(y=-1e20)]:
            m=Mesh('fixture',{'metal':{}},lambda p,n:(1,1,1));before=m.lines[:]
            with self.subTest(changes=changes),self.assertRaisesRegex(ValueError,'collapse'):
                emit_keyhole_plate(m,dict(SPEC,**changes),'metal')
            self.assertEqual(m.lines,before)

    def test_precision_is_restored_after_emitter_error(self):
        m=Mesh('fixture',{'metal':{}},lambda p,n:(1,1,1))
        with patch.object(m,'poly',side_effect=RuntimeError('emit')):
            with self.assertRaises(RuntimeError):emit_keyhole_plate(m,SPEC,'metal')
        self.assertEqual(m._vertex_precision,0)

    def test_default_readings_do_not_enter_the_new_emitter(self):
        with patch('room3d_keyhole.emit_keyhole_plate',side_effect=AssertionError('legacy changed')):
            build('[[object]]\nkind="globe"\nat=[4000,5000]\ny=-1800\nradius=70\n')

    def test_builder_object_marker_materials_and_widening(self):
        b,m=build(BODY+'well_material="steel.well"\nwell_depth=4.5\n',
                  top='static_paint=true\nstretch_x=[[3600,500]]\n')
        self.assertEqual(b.reading['object'][0]['at'],[4186.125,2760])
        self.assertIn('# obj object.0 keyhole_plate',m.lines)
        faces=[f for mat,f in parse(m)if mat in ['steel.test','steel.well']]
        self.assertEqual(len(faces),262)
        xs=[p[0]for f in faces for p,uv in f]
        self.assertAlmostEqual((min(xs)+max(xs))/2,4186.125,places=2)

    def test_storey_shift_preserves_geometry_and_uvs_at_emitted_precision(self):
        with tempfile.TemporaryDirectory()as tmp:
            p=Path(tmp);(p/'ROOM4020.toml').write_text('room="ROOM4020"\nstatic_paint=true\n'
                '[shell]\nfloor=0\nceiling=-4200\nauto_ceiling=false\n'
                '[[zone]]\nbox=[1764,2250,7074,8136]\n'+BODY)
            a=parse(Builder(load_reading(p/'ROOM4020.toml'),ASSETS/'Stage4/ROOM4020.RDT').build())
            a=[f for mat,f in a if mat=='steel.test']
            for dy in [6800,-6500]:
                (p/'ROOM7030.toml').write_text(f'room="ROOM7030"\nbase={{reading="ROOM4020",y={dy}}}\n')
                b=parse(Builder(load_reading(p/'ROOM7030.toml'),ASSETS/'Stage4/ROOM4020.RDT').build())
                b=[f for mat,f in b if mat=='steel.test']
                self.assertEqual(len(a),len(b))
                for fa,fb in zip(a,b):
                    self.assertEqual([uv for p,uv in fa],[uv for p,uv in fb])
                    np.testing.assert_array_equal([p for p,uv in fa],np.round(np.array([p for p,uv in fb])-[0,dy,0],3))


class RectangularKeyholeTests(unittest.TestCase):
    def test_default_and_explicit_ellipse_match_pre_extension_export_bytes(self):
        expected = {False:'235b0fb8ffe4299bb88d148c68cf758d4eda06dd80fed4d28f80f2d830dda316',
                    True:'724ea1e97c9da4f341a4c45615a4cbf2327043bfb6e2b076f64e1f884c1c1565'}
        for well in [False,True]:
            for spec in [SPEC,dict(SPEC,outline='ellipse')]:
                data=('\n'.join(make(spec,well).lines)+'\n').encode()
                self.assertEqual(hashlib.sha256(data).hexdigest(),expected[well])

    def test_rectangles_have_exact_corners_and_closed_outward_float32_surfaces(self):
        shapes=[SPEC,dict(SPEC,at=[10447.5,13146],y=-1723,radii=[52.5,143],
                         thickness=6,hole_radius=12,hole_y=-54,stem_half_width=5,stem_bottom=-4),
                dict(SPEC,radii=[38,38],hole_y=0)]
        for shape in shapes:
            for wall,normal in [('south',(0,0,1)),('north',(0,0,-1)),
                                ('west',(1,0,0)),('east',(-1,0,0))]:
                for well in [False,True]:
                    with self.subTest(shape=shape,wall=wall,well=well):
                        faces=parse(make(dict(shape,outline='rectangle',wall=wall),well))
                        centre=np.array([shape['at'][0],shape['y'],shape['at'][1]])
                        u=np.array([normal[2],0,-normal[0]])
                        corners={tuple(centre+u*a+[0,b,0])
                                 for a in [-shape['radii'][0],shape['radii'][0]]
                                 for b in [-shape['radii'][1],shape['radii'][1]]}
                        positions={p for mat,f in faces if mat=='metal'for p,uv in f}
                        self.assertTrue(corners<=positions)
                        edges=Counter();directed=Counter();volumes=Counter()
                        for mat,f in faces:
                            ps=np.array([np.float32(p).astype(float)for p,uv in f])
                            points=list(map(tuple,ps));self.assertEqual(len(set(points)),len(points))
                            for a,b in zip(points,points[1:]+points[:1]):
                                edges[mat,tuple(sorted((a,b)))]+=1;directed[mat,a,b]+=1
                            q=ps-centre
                            for j in range(1,len(ps)-1):
                                self.assertGreater(np.linalg.norm(np.cross(ps[j]-ps[0],ps[j+1]-ps[0])),1e-8)
                                volumes[mat]+=np.dot(q[0],np.cross(q[j],q[j+1]))/6
                            self.assertTrue(np.isfinite([uv for p,uv in f]).all())
                        self.assertTrue(all(n==2 for n in edges.values()))
                        self.assertTrue(all(n==directed[mat,b,a]for(mat,a,b),n in directed.items()))
                        self.assertTrue(all(v>0 for v in volumes.values()))

    def test_rectangular_aperture_stem_corners_and_well_depth_rays(self):
        spec=dict(SPEC,outline='rectangle',radii=[52.5,143],thickness=6,
                  hole_radius=12,hole_y=-54,stem_half_width=5,stem_bottom=-4)
        for wall,normal in [('south',(0,0,1)),('north',(0,0,-1)),
                            ('west',(1,0,0)),('east',(-1,0,0))]:
            normal=np.array(normal);u=np.array([normal[2],0,-normal[0]])
            centre=np.array([spec['at'][0],spec['y'],spec['at'][1]])
            tri=triangles(parse(make(dict(spec,wall=wall))))
            for local,blocked in [((0,-54),False),((0,-15),False),((52,142),True),
                                  ((-52,-142),True),((53,0),False),((20,-15),True)]:
                point=centre+u*local[0]+[0,local[1],0]
                with self.subTest(wall=wall,point=local):
                    self.assertEqual(bool(segment_blocked(np.array([point+normal*20]),point-normal*10,tri)[0]),blocked)
            tri=triangles(parse(make(dict(spec,wall=wall),True)))
            for y in [-54,-15]:
                point=centre+[0,y,0]
                self.assertFalse(segment_blocked(np.array([point+normal*20]),point-normal*3,tri)[0])
                self.assertTrue(segment_blocked(np.array([point+normal*20]),point-normal*6,tri)[0])

    def test_corner_rays_coincident_with_uniform_angles_are_not_duplicated(self):
        spec=dict(SPEC,outline='rectangle',radii=[38,38],hole_y=0)
        faces=parse(make(spec))
        self.assertEqual(len(faces),256)

    def test_rectangular_margin_can_fit_where_ellipse_margin_cannot(self):
        spec=dict(SPEC,hole_radius=12,hole_y=-24)
        with self.assertRaisesRegex(ValueError,'leave metal'):make(spec)
        self.assertTrue(parse(make(dict(spec,outline='rectangle'))))

    def test_invalid_outlines_and_rectangular_margins_emit_nothing(self):
        changes=[dict(outline=v)for v in [None,True,1,[],{},'','oval','Rectangle']]
        changes += [dict(outline='rectangle',radii=[8,38]),
                    dict(outline='rectangle',hole_y=-30)]
        for change in changes:
            mesh=Mesh('fixture',{'metal':{}},lambda p,n:(1,1,1));before=mesh.lines[:]
            with self.subTest(change=change),self.assertRaises(ValueError):
                emit_keyhole_plate(mesh,dict(SPEC,**change),'metal')
            self.assertEqual(mesh.lines,before);self.assertEqual(mesh._vertex_precision,0)

    def test_builder_widening_and_storey_preserve_rectangle_geometry_uvs_and_colours(self):
        body=BODY+'outline="rectangle"\nwell_material="steel.well"\nwell_depth=4.5\n'
        b,m=build(body,top='static_paint=true\nstretch_x=[[3600,500]]\n')
        self.assertEqual(b.reading['object'][0]['outline'],'rectangle')
        positions=[p for mat,f in parse(m)if mat=='steel.test'for p,uv in f]
        self.assertEqual(min(p[0]for p in positions),4156.125)
        self.assertEqual(max(p[0]for p in positions),4216.125)

        def signatures(mesh,dy):
            vertices=[];uvs=[];mat='';result=Counter()
            for line in mesh.lines:
                w=line.split()
                if not w:continue
                if w[0]=='v':
                    p=list(map(float,w[1:]));p[1]=round(p[1]-dy,3);vertices.append(tuple(p))
                elif w[0]=='vt':uvs.append(tuple(map(float,w[1:])))
                elif w[0]=='usemtl':mat=w[1]
                elif w[0]=='f'and mat in ['steel.test','steel.well']:
                    refs=[list(map(int,t.split('/')[:2]))for t in w[1:]]
                    result[mat,tuple((vertices[i-1],uvs[j-1])for i,j in refs)]+=1
            return result

        with tempfile.TemporaryDirectory()as tmp:
            p=Path(tmp);(p/'ROOM4020.toml').write_text('room="ROOM4020"\nstatic_paint=true\n'
                '[shell]\nfloor=0\nceiling=-4200\nauto_ceiling=false\n'
                '[[zone]]\nbox=[1764,2250,7074,8136]\n'+body)
            a=Builder(load_reading(p/'ROOM4020.toml'),ASSETS/'Stage4/ROOM4020.RDT').build()
            for dy in [6800,-6500]:
                (p/'ROOM7030.toml').write_text(f'room="ROOM7030"\nbase={{reading="ROOM4020",y={dy}}}\n')
                b=Builder(load_reading(p/'ROOM7030.toml'),ASSETS/'Stage4/ROOM4020.RDT').build()
                self.assertEqual(signatures(a,0),signatures(b,dy))


if __name__=='__main__':unittest.main()
