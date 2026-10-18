"""Static photo highlights and continuous UV frames on closed 3D hardware."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import tempfile
import unittest
import numpy as np
from PIL import Image
from tests.test_room3d_quality_tools import build, Builder, load_reading, ASSETS, room3d_render
from room3d_reading import cut_static_tiles


class StaticUvTests(unittest.TestCase):
    OBJECT = ('[[object]]\nkind="globe"\nat=[3300,4000]\ny=-1800\nradius=70\n'
              'rings=16\nsegments=32\nprecision=3\nmaterial="brass.test"\n')
    EXEMPLAR = ('[[exemplar]]\nmaterial="brass.test"\ncamera=0\nat=[3000,-1700,2250]\n'
                'a=[3200,-1700,2250]\nb=[3000,-1900,2250]\nside=130\n')
    FRAME = 'uv_origin=[3300,-1800,4000]\nuv_axes="xy"\n'

    def make(self, controls='', top='static_paint=true\n', material='brass.test'):
        return build((self.OBJECT+self.EXEMPLAR+controls).replace('brass.test',material),top=top)

    def test_default_uvs_and_explicit_flattening_are_unchanged(self):
        _, a=self.make();_, b=self.make('flatten_light=true\n')
        self.assertEqual(a.lines,b.lines)

    def test_continuous_frame_changes_uvs_only_and_joins_shared_vertices(self):
        a, plain=self.make();b, framed=self.make(self.FRAME)
        self.assertEqual([l for l in plain.lines if not l.startswith('vt ')],
                         [l for l in framed.lines if not l.startswith('vt ')])
        self.assertNotEqual(plain.lines,framed.lines)
        vertices=[];uvs=[];seen={};material=''
        for line in framed.lines:
            w=line.split()
            if w[0]=='v':vertices.append(tuple(map(float,w[1:4])))
            elif w[0]=='vt':uvs.append(tuple(map(float,w[1:3])))
            elif w[0]=='usemtl':material=w[1]
            elif w[0]=='f' and material=='brass.test':
                for token in w[1:]:
                    vi,ti=map(int,token.split('/')[:2]);seen.setdefault(vertices[vi-1],set()).add(uvs[ti-1])
        self.assertGreater(len(seen),400)
        self.assertTrue(all(len(v)==1 for v in seen.values()))
        self.assertNotIn('leaf',a.palette.spec['brass.test'])
        self.assertIn('leaf',b.palette.spec['brass.test'])

    def test_frame_works_for_solid_and_textured_material_families(self):
        for material in ['brass.test','wood.test']:
            with self.subTest(material=material):
                b,_=self.make(self.FRAME,material=material)
                self.assertEqual(b.palette.spec[material]['leaf'],((3300,-1800,4000),(1,0,0),(0,1,0),260,260))
                self.assertEqual(b.palette.spec[material]['sampler'],'linear_wrap')
                self.assertFalse(b.palette.spec[material].get('emissive',False))

    def test_all_axis_pairs_are_supported(self):
        unit={'x':(1,0,0),'y':(0,1,0),'z':(0,0,1)}
        for axes in ['xy','xz','yx','yz','zx','zy']:
            with self.subTest(axes=axes):
                b,_=self.make(self.FRAME.replace('"xy"',f'"{axes}"'))
                self.assertEqual(b.palette.spec['brass.test']['leaf'][1:3],(unit[axes[0]],unit[axes[1]]))

    def test_invalid_or_incomplete_frame_fails(self):
        for controls in ['uv_axes="xy"\n','uv_origin=[1,2,3]\n',
            self.FRAME.replace('"xy"','"xx"'),self.FRAME.replace('"xy"','"xyz"'),
            self.FRAME.replace('[3300,-1800,4000]','[true,2,3]'),
            self.FRAME.replace('[3300,-1800,4000]','[1,2]'),
            self.FRAME.replace('[3300,-1800,4000]','[1,inf,3]')]:
            with self.subTest(controls=controls),self.assertRaisesRegex(ValueError,'UV frame'):
                self.make(controls)

    def test_new_controls_cannot_be_silently_ignored_in_runtime_projection(self):
        for controls in [self.FRAME,'flatten_light=false\n']:
            with self.subTest(controls=controls),self.assertRaisesRegex(ValueError,'require static_paint'):
                self.make(controls,top='')

    def test_storey_frame_moves_once_and_uvs_remain_identical(self):
        with tempfile.TemporaryDirectory()as tmp:
            p=Path(tmp);(p/'ROOM4020.toml').write_text('room="ROOM4020"\nstatic_paint=true\nseed=1\n'
                '[shell]\nfloor=0\nceiling=-4200\nauto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n'+self.OBJECT+self.EXEMPLAR+self.FRAME)
            (p/'ROOM7030.toml').write_text('room="ROOM7030"\nbase={reading="ROOM4020",y=6800}\n')
            base=load_reading(p/'ROOM4020.toml');upper=load_reading(p/'ROOM7030.toml')
            self.assertEqual(upper['exemplar'][0]['uv_origin'],[3300,5000,4000])
            a=Builder(base,ASSETS/'Stage4/ROOM4020.RDT');b=Builder(upper,ASSETS/'Stage4/ROOM4020.RDT')
            am=a.build();bm=b.build()
            self.assertEqual([l for l in am.lines if l.startswith('vt ')],[l for l in bm.lines if l.startswith('vt ')])

    def test_explicit_square_period_keeps_every_emitted_byte(self):
        _, default = self.make(self.FRAME)
        _, explicit = self.make(self.FRAME + 'uv_period=[260,260]\n')
        self.assertEqual(default.lines, explicit.lines)

    def test_rectangular_period_changes_only_uvs_and_preserves_shared_vertices(self):
        _, square = self.make(self.FRAME)
        _, rectangular = self.make(self.FRAME + 'uv_period=[140,1400]\n')
        self.assertEqual([s for s in square.lines if not s.startswith('vt ')],
                         [s for s in rectangular.lines if not s.startswith('vt ')])
        # The actual closed sphere spans one U repeat but only one tenth of a V repeat.
        points=[];uvs=[];seen={};material=''
        for line in rectangular.lines:
            w=line.split()
            if w[0]=='v':points.append(tuple(map(float,w[1:4])))
            elif w[0]=='vt':uvs.append(tuple(map(float,w[1:3])))
            elif w[0]=='usemtl':material=w[1]
            elif w[0]=='f' and material=='brass.test':
                for token in w[1:]:
                    vi,ti=map(int,token.split('/')[:2]);seen.setdefault(points[vi-1],set()).add(uvs[ti-1])
        self.assertTrue(all(len(values)==1 for values in seen.values()))
        values=np.array([next(iter(value))for value in seen.values()])
        np.testing.assert_allclose(np.ptp(values,axis=0),[1,.1],atol=.0001)
        self.assertEqual(next(iter(seen[(3370.,-1800.,4000.)])),(.5,0.))
        self.assertEqual(next(iter(seen[(3300.,-1730.,4000.)])),(0.,.05))

    def test_invalid_rectangular_period_is_rejected(self):
        for period in ['0','[1]','[1,2,3]','[true,2]','[0,2]','[-1,2]',
                       '[1,inf]','[nan,2]','["1",2]']:
            with self.subTest(period=period),self.assertRaisesRegex(ValueError,'uv_period'):
                self.make(self.FRAME + f'uv_period={period}\n')
        with self.assertRaisesRegex(ValueError,'UV frame'):
            self.make('uv_period=[140,1400]\n')
        with self.assertRaisesRegex(ValueError,'requires its own camera'):
            build(self.OBJECT+self.EXEMPLAR.replace('camera=0\n','')+
                  self.FRAME+'uv_period=[140,1400]\n',top='static_paint=true\n')
        with self.assertRaisesRegex(ValueError,'require static_paint'):
            self.make(self.FRAME+'uv_period=[140,1400]\n',top='')

    def test_rectangular_period_survives_storey_shift_and_alias_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'ROOM4020.toml').write_text('room="ROOM4020"\nstatic_paint=true\nseed=1\n'
                '[shell]\nfloor=0\nceiling=-4200\nauto_ceiling=false\n'
                '[[zone]]\nbox=[1764,2250,7074,8136]\n'+self.OBJECT+self.EXEMPLAR+
                self.FRAME+'uv_period=[140,1400]\n[[exemplar]]\nmaterial="brass.alias"\nlike="brass.test"\n')
            (p/'ROOM7030.toml').write_text('room="ROOM7030"\nbase={reading="ROOM4020",y=6800}\n')
            lower=load_reading(p/'ROOM4020.toml');upper=load_reading(p/'ROOM7030.toml')
            self.assertEqual(upper['exemplar'][0]['uv_period'],[140,1400])
            builders=[Builder(s,ASSETS/'Stage4/ROOM4020.RDT')for s in [lower,upper]]
            meshes=[b.build()for b in builders]
            self.assertEqual([s for s in meshes[0].lines if s.startswith('vt ')],
                             [s for s in meshes[1].lines if s.startswith('vt ')])
            for b in builders:
                self.assertEqual(b.palette.static_frames['brass.alias'][-2:],(140,1400))
        with self.assertRaisesRegex(ValueError,'cannot override a like'):
            self.make(self.FRAME+'[[exemplar]]\nmaterial="brass.alias"\nlike="brass.test"\nuv_period=[140,1400]\n')

    def test_rectangular_period_leaves_photo_extraction_unchanged(self):
        a,_=self.make(self.FRAME)
        b,_=self.make(self.FRAME+'uv_period=[140,1400]\n')
        yy,xx=np.mgrid[:960,:1280];image=np.stack([20+xx/8,30+yy/12,10+xx/20],axis=-1)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);first=p/'square';second=p/'rectangular';first.mkdir();second.mkdir()
            with patch('room3d_reading.ArtSource.image',return_value=image):
                cut_static_tiles(a,ASSETS/'Stage4/ROOM4020.RDT',first)
                cut_static_tiles(b,ASSETS/'Stage4/ROOM4020.RDT',second)
            self.assertEqual((first/'brass-test.png').read_bytes(),(second/'brass-test.png').read_bytes())

    def test_widening_moves_frame_anchor_but_not_source_crop(self):
        b,_=self.make(self.FRAME,top='static_paint=true\nstretch_x=[[3200,500]]\n')
        e=b.reading['exemplar'][0]
        self.assertEqual(e['uv_origin'],[3800,-1800,4000])
        self.assertEqual(e['at'],[3000,-1700,2250])
        self.assertEqual(e['a'],[3200,-1700,2250])
        self.assertEqual(b.reading['object'][0]['at'],[3800,4000])

    def test_raw_light_keeps_gradient_mirroring_and_density(self):
        camera=dict(index=0,origin=[0,0,0],target=[0,0,1000],roll=0,fov=220)
        image=np.repeat(np.tile(np.linspace(10,240,256),(256,1))[...,None],3,axis=2).astype(np.float32)
        p=SimpleNamespace(origin=np.array([-300,-300,1000]),a=np.array([300,-300,1000]),b=np.array([-300,300,1000]))
        default,d=room3d_render.build_patch_texture(p,camera,image)
        explicit,e=room3d_render.build_patch_texture(p,camera,image,flatten_light=True)
        raw,r=room3d_render.build_patch_texture(p,camera,image,flatten_light=False)
        np.testing.assert_array_equal(default,explicit);self.assertEqual((d,e),(r,r))
        self.assertGreater(float(np.ptp(raw[...,0])),float(np.ptp(default[...,0]))*1.5)
        n=raw.shape[0]//2
        np.testing.assert_array_equal(raw[:n,:n],raw[:n,n:][:,::-1])
        np.testing.assert_array_equal(raw[:n,:n],raw[n:,:n][::-1])
        for invalid in [0,1,'false',None]:
            with self.subTest(invalid=invalid),self.assertRaisesRegex(ValueError,'flatten_light'):
                room3d_render.build_patch_texture(p,camera,image,flatten_light=invalid)

    def test_static_extraction_forwards_the_raw_light_option(self):
        b,_=self.make(self.FRAME+'flatten_light=false\n')
        yy,xx=np.mgrid[:960,:1280];image=np.stack([20+xx/8,30+yy/12,10+xx/20],axis=-1)
        with tempfile.TemporaryDirectory()as tmp:
            out=Path(tmp)
            with patch('room3d_reading.ArtSource.image',return_value=image),patch.object(
                    room3d_render,'build_patch_texture',wraps=room3d_render.build_patch_texture)as extract:
                cut_static_tiles(b,ASSETS/'Stage4/ROOM4020.RDT',out)
            self.assertFalse(extract.call_args.kwargs['flatten_light'])
            self.assertGreater(float(np.asarray(Image.open(out/'brass-test.png')).std()),5)


if __name__=='__main__':unittest.main()
