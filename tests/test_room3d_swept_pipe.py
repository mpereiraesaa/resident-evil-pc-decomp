"""A smooth pipe keeps tapered bends closed, with stable frames in both storeys."""
from collections import Counter
from pathlib import Path
import copy,tempfile,unittest
import numpy as np
from tests.test_room3d_quality_tools import build,Builder,load_reading,ASSETS
from room3d_handmade import Mesh
from room3d_pipe import emit_swept_pipe

SPEC=dict(**{'from':[29800,-8500,4040],'via':[[29800,-8500,4100],[29810,-8510,4150],[29870,-8490,4160]],'to':[30020,-8460,4160]},radii=[[20,20],[22,20],[25,18],[18,12],[8,6]],segments=48,sweep_up=[0,0,1])

def make(spec=SPEC,dy=0):
 m=Mesh('fixture',{'metal':{}},lambda p,n:(.6,.5,.4));m.phase=(0,-dy,0);s=copy.deepcopy(spec)
 for k in ['from','to']:s[k][1]+=dy
 for p in s.get('via',[]):p[1]+=dy
 emit_swept_pipe(m,s,'metal');return m


def faces(mesh):
 vs=[];result=[]
 for l in mesh.lines:
  w=l.split()
  if w[0]=='v':vs.append(tuple(map(float,w[1:4])))
  elif w[0]=='f':result.append(np.array([vs[int(s.split('/')[0])-1]for s in w[1:]]))
 return result


class SweptPipeTests(unittest.TestCase):
 def test_curved_taper_is_closed_and_outward_at_float32(self):
  for rotation in range(4):
   s=copy.deepcopy(SPEC)
   for p in [s['from'],*s['via'],s['to']]:
    for _ in range(rotation):p[0],p[2]=p[2],-p[0]
   for _ in range(rotation):s['sweep_up'][0],s['sweep_up'][2]=s['sweep_up'][2],-s['sweep_up'][0]
   fs=faces(make(s));self.assertEqual(len(fs),4*48+2);edges=Counter();directed=Counter();volume=0
   for f in fs:
    p=f.astype(np.float32).astype(float);pts=list(map(tuple,p));self.assertEqual(len(set(pts)),len(pts))
    for i in range(1,len(p)-1):
     self.assertGreater(np.linalg.norm(np.cross(p[i]-p[0],p[i+1]-p[0])),1e-8)
     volume+=np.dot(p[0],np.cross(p[i],p[i+1]))/6
    for a,b in zip(pts,pts[1:]+pts[:1]):edges[tuple(sorted((a,b)))]+=1;directed[a,b]+=1
   self.assertTrue(all(n==2 for n in edges.values()));self.assertTrue(all(directed[a,b]==directed[b,a]==1 for a,b in edges));self.assertGreater(volume,0)

 def test_only_ends_are_capped_and_taper_matches_elliptical_radii(self):
  s=dict(**{'from':[0,0,0],'via':[[100,0,0]],'to':[200,0,0]},radii=[[30,20],[20,10],[8,5]],sweep_up=[0,0,1],segments=32)
  fs=faces(make(s));self.assertEqual([len(f)for f in fs].count(32),2)
  points=np.concatenate(fs)
  for x,ru,rv in [(0,30,20),(100,20,10),(200,8,5)]:
   ring=points[points[:,0]==x];self.assertAlmostEqual(np.abs(ring[:,2]).max(),ru);self.assertAlmostEqual(np.abs(ring[:,1]).max(),rv)

 def test_storey_rounding_preserves_every_exported_ring_and_cap(self):
  a,b=faces(make()),faces(make(dy=6800))
  for x,y in zip(a,b):np.testing.assert_array_equal(np.round(x,3),np.round(y-[0,6800,0],3))

 def test_straight_path_parallel_to_reference_has_a_stable_fallback_frame(self):
  s=dict(**{'from':[0,0,0],'to':[0,100,0]},radius=10,sweep_up=[0,1,0],segments=32)
  p=np.concatenate(faces(make(s)));self.assertTrue(np.isfinite(p).all());self.assertEqual(set(p[:,1]),{0,100});self.assertEqual(np.abs(p[:,0]).max(),10);self.assertEqual(np.abs(p[:,2]).max(),10)

 def test_invalid_controls_and_collapsed_exports_write_no_faces(self):
  invalid=[dict(segments=8),dict(segments=True),dict(caps=False),dict(radii=[]),dict(radii=[[1,1]]*5,sweep_up=[0,0,0]),dict(radii=[[1,-1]]*5),dict(radii=[[float('nan'),1]]*5),dict(radii=[[1e-8,1e-8]]*5),dict(**{'to':SPEC['via'][-1]}),dict(via='bad'),dict(**{'from':[0,0]}),dict(sweep_up=[True,0,1])]
  for bad in invalid:
   m=Mesh('fixture',{'metal':{}},lambda p,n:(1,1,1));before=list(m.lines);s=copy.deepcopy(SPEC);s.update(bad)
   with self.subTest(bad=bad),self.assertRaises(ValueError):emit_swept_pipe(m,s,'metal')
   self.assertEqual(m.lines,before)
  for s in [dict(**{'from':[0,0,0],'via':[[100,0,0]],'to':[0,0,0]},radius=10),dict(**{'from':[0,0,0],'via':[[1,0,0]],'to':[1,1,0]},radius=100)]:
   with self.subTest(s=s),self.assertRaisesRegex(ValueError,'reverse|folds'):make(s)

 def test_legacy_pipe_and_explicit_false_emit_identical_output(self):
  body='[[object]]\nkind="pipe"\nfrom=[3000,-1800,4000]\nto=[3300,-1700,4100]\nvia=[[3150,-1800,4000]]\nradius=20\nsegments=24\n'
  _,a=build(body);_,b=build(body+'sweep=false\n');self.assertEqual(a.lines,b.lines)
  with self.assertRaisesRegex(ValueError,'sweep must be a boolean'):build(body+'sweep=1\n')
  with self.assertRaisesRegex(ValueError,'require sweep=true'):build(body+'sweep_up=[0,0,1]\n')

 def test_sweep_releases_its_collision_group_before_other_object_kinds(self):
  body='[[object]]\nkind="pipe"\nfrom=[3000,-1800,4000]\nto=[3300,-1700,4100]\nradius=20\nsegments=24\nsweep=true\ngroup="solid"\n'
  b,_=build(body);b=Builder(b.reading,ASSETS/'Stage4/ROOM4020.RDT');b.objects();self.assertIsNone(b.mesh.group)

 def test_builder_sweep_inherits_path_but_not_radii_or_reference(self):
  with tempfile.TemporaryDirectory()as tmp:
   p=Path(tmp);body='room="ROOM4020"\n[shell]\nfloor=0\nceiling=-4200\nauto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n[[object]]\nkind="pipe"\nfrom=[3000,-1800,4000]\nto=[3300,-1700,4100]\nvia=[[3150,-1800,4000]]\nradius=20\nsegments=24\nsweep=true\nradii=[[20,15],[20,15],[10,8]]\nsweep_up=[0,0,1]\nmaterial="steel.test"\n';(p/'ROOM4020.toml').write_text(body);(p/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n');out=[]
   for name,dy in [('ROOM4020',0),('ROOM4021',6800)]:
    r=load_reading(p/(name+'.toml'));self.assertEqual(r['object'][0]['radii'],[[20,15],[20,15],[10,8]]);self.assertEqual(r['object'][0]['sweep_up'],[0,0,1]);m=Builder(r,ASSETS/'Stage4/ROOM4020.RDT').build();out.append([np.round(f-[0,dy,0],3)for f in faces(m)])
   for a,b in zip(*out):np.testing.assert_array_equal(a,b)


if __name__=='__main__':unittest.main()
