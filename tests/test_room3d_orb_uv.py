"""Bare orb geometry and opt-in angular charts use the production exporter."""
from pathlib import Path
import copy,hashlib,sys,unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from room3d_handmade import Mesh
from room3d_reading import Builder

class OrbUvTests(unittest.TestCase):
    def mesh(self, frame='plain'):
        spec={'kd':(1,1,1)}
        if frame=='box':spec.update(static_light=1,tile=(1600,1600),sampler='linear_wrap')
        if frame=='leaf':spec['leaf']=((7281,-2720,5461),(1,0,0),(0,1,0),1600,1600)
        return Mesh('sphere',{'glow.orb':spec},lambda p,n:(1,1,1))

    def sphere(self, frame='plain', **extra):
        mesh=self.mesh(frame)
        mesh.sphere((7281,-2720,5461),560,'glow.orb',rings=24,segments=48,**extra)
        return mesh

    def test_defaults_match_pre_change_canonical_obj_bytes(self):
        expected={'plain':'f5e2d9e4c69ae3d90587cf7cfdbd58e8d55e36138d71652c1f7c1d96d19dac3c',
                  'box':'151c63a3faed010cd8cbe598dbe1468a64e15368884d618f51ef0d8269197e80',
                  'leaf':'eaee224178b67238f34a2690a84a9641870da05fc0c05959b0c64a731d600a78'}
        for frame,digest in expected.items():
            self.assertEqual(hashlib.sha256('\n'.join(self.sphere(frame).lines).encode()).hexdigest(),digest)

    def test_angular_charts_override_both_frames_without_geometry_changes(self):
        angular=self.sphere(uv='angular')
        for frame in ('plain','leaf','box'):
            before=self.sphere(frame);after=self.sphere(frame,uv='angular')
            self.assertEqual([s for s in before.lines if not s.startswith('vt ')],
                             [s for s in after.lines if not s.startswith('vt ')])
            self.assertEqual(angular.lines,after.lines)

    def test_seam_pole_midpoints_and_triangle_spans(self):
        mesh=self.sphere(uv='angular');points=[];uvs=[];spans=[]
        for line in mesh.lines:
            a=line.split()
            if a[0]=='v':points.append(list(map(float,a[1:4])))
            elif a[0]=='vt':uvs.append(list(map(float,a[1:3])))
            elif a[0]=='f':
                coords=[uvs[int(c.split('/')[1])-1][0] for c in a[1:]]
                spans.append(max(coords)-min(coords))
        self.assertLessEqual(max(spans),1/48+.000101)
        seam={0:[],1:[]};poles={-3280:[],-2160:[]}
        for point,uv in zip(points,uvs):
            if uv[0] in seam:seam[int(uv[0])].append(point)
            if point[1] in poles:poles[point[1]].append(uv)
        self.assertEqual(sorted(seam[0]),sorted(seam[1]))
        for y,v in ((-3280,1),(-2160,0)):
            self.assertEqual(len(poles[y]),48)
            self.assertEqual({uv[1] for uv in poles[y]},{v})
            np.testing.assert_allclose(sorted(uv[0] for uv in poles[y]),(np.arange(48)+.5)/48,rtol=0,atol=.00005001)

    def builder(self, entry):
        builder=Builder.__new__(Builder)
        builder.mesh=Mesh('fixture',{n:{'kd':(1,1,1)} for n in ('iron','brass','glow','glow.orb')},lambda p,n:(1,1,1))
        builder.use=lambda name:name
        builder.items=lambda kind:[entry]
        return builder

    def test_bare_orb_emits_only_globe_geometry_at_all_source_positions(self):
        entry=dict(at=[7281,5461],ceiling=-5600,y=-2720,style='orb',radius=0,globes=1,
                   globe_radius=560,globe_material='glow.orb',globe_rings=24,globe_segments=48,globe_uv='angular')
        builder=self.builder(entry);builder.chandeliers()
        expected=self.sphere(uv='angular')
        self.assertEqual(builder.mesh.lines[1:],expected.lines[1:])
        self.assertEqual(builder.mesh.triangles,2208)
        self.assertEqual({line for line in builder.mesh.lines if line.startswith('usemtl ')},{'usemtl glow.orb'})
        many=dict(entry,at=[5000,6000],radius=700,globes=5)
        builder=self.builder(many);builder.chandeliers()
        self.assertEqual(builder.mesh.triangles,5*2208)

    def test_invalid_uvs_reject_before_emitting_geometry(self):
        for bad in (False,True,0,1,'','world','spherical',[],{}):
            mesh=self.mesh();before=mesh.lines[:]
            with self.assertRaises(ValueError):mesh.sphere((0,0,0),1,'glow.orb',uv=bad)
            self.assertEqual(mesh.lines,before)
            builder=self.builder(dict(at=[0,0],ceiling=-5600,y=-2720,style='orb',globe_uv=bad))
            before=builder.mesh.lines[:]
            with self.assertRaises(ValueError):builder.chandeliers()
            self.assertEqual(builder.mesh.lines,before)

if __name__=='__main__':unittest.main()
