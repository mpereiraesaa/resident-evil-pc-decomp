"""Physical lamp emitters must conserve fixture energy and existing point rigs."""
import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from room3d_mansion_lighting import calibrate,sconce_emitters,encode_resolved
from room3d_modern_lighting import encode

class FixtureEmitterTests(unittest.TestCase):
 def profile(self):
  return dict(ambient=[.1,.08,.06],exposure=1.65,fog=[0,.04,.05,.06,0],effects=[0,0],fixture_intensity=12,fixture_min_reach=14000,fixture_reach_scale=2,fixture_radius=80,fixture_flicker=.018)
 def source(self,ref='sconce.0'):
  return dict(ref=ref,kind='sconce',at=[420,0,1000],color=[1,.8,.6],strength=.3,reach=6000,emitter_positions=sconce_emitters({},[0,0,1000],[1,0,0]))
 def test_candle_centres_follow_cups_and_wall_orientation(self):
  self.assertEqual(sconce_emitters({},[0,0,1000],[1,0,0]),[[300,-220,760],[300,-340,1000],[300,-220,1240]])
  self.assertEqual(sconce_emitters({'candles':1},[100,200,300],[0,0,-1]),[[100,-140,0]])
 def test_twin_globes_follow_scaled_mesh_centres(self):
  self.assertEqual(sconce_emitters({'style':'twin_globe','scale':2},[0,0,1000],[1,0,0]),[[540,-456,460],[540,-456,1540]])
 def test_unsupported_geometry_is_not_silently_invented(self):
  self.assertIsNone(sconce_emitters({'style':'swan'},[0,0,0],[1,0,0]))
  p=self.profile();p['emitters']='geometry';s=self.source();s.pop('emitter_positions')
  with self.assertRaisesRegex(ValueError,'no physical emitter'):calibrate(p,[s])
 def test_point_output_ignores_additional_geometry_metadata(self):
  p=self.profile();s=self.source();old=copy.deepcopy(s);old.pop('emitter_positions');s['emitter_sphere']=[1,2,3,40]
  self.assertEqual(encode_resolved(p,calibrate(p,[s])),encode_resolved(p,calibrate(p,[old])))
 def test_geometry_conserves_energy_phase_and_calibration(self):
  p=self.profile();src=[self.source(),self.source('sconce.1')];old=copy.deepcopy(src)
  point=calibrate(p,src);p['kind']={'sconce':dict(emitters='geometry')};p['override']={'sconce.0':dict(offset=[10,20,30])}
  expanded=calibrate(p,src);self.assertEqual(len(expanded),6);self.assertEqual(src,old)
  for i in range(2):
   group=expanded[i*3:i*3+3];self.assertAlmostEqual(sum(x['intensity'] for x in group),point[i]['intensity'])
   for child in group:
    for key in ('color','radius','range','flicker','phase'):self.assertEqual(child[key],point[i][key])
    self.assertEqual(child['fixture_ref'],src[i]['ref'])
  self.assertEqual(expanded[0]['at'],[310,-200,790])
  self.assertEqual(expanded[-1]['ref'],'sconce.1.bulb.2')
 def test_invalid_emitter_mode_rejected(self):
  p=self.profile();p['emitters']='invent'
  with self.assertRaisesRegex(ValueError,'unknown emitter mode'):calibrate(p,[self.source()])
 def test_64_sources_roundtrip_and_65_rejected(self):
  p=self.profile();p['light']=[dict(at=[i,0,0],color=[1,1,1],range=2000,intensity=1,radius=80) for i in range(64)]
  self.assertEqual(sum(x.startswith('light ') for x in encode(p,{}).splitlines()),64)
  p['light'].append(p['light'][0])
  with self.assertRaises(ValueError):encode(p,{})
 def test_disabled_fixture_preserves_remaining_phase(self):
  p=self.profile();src=[self.source(),self.source('sconce.1')];p['emitters']='geometry';p['override']={'sconce.0':dict(enabled=False)}
  out=calibrate(p,src);self.assertEqual(len(out),3);self.assertTrue(all(l['phase']==0 for l in out))

 def test_candle_sources_match_actual_arms_and_conserve_fixture_energy(self):
  import math
  from room3d_reading import load_reading
  from room3d_mansion_lighting import collect_sources
  root=Path(__file__).resolve().parents[1]
  reading=load_reading(root/'room3d/readings/ROOM1080.toml')
  assets=next((p/'assets/USA' for p in (root,*root.parents) if (p/'assets/USA/Stage1').is_dir()),None)
  if assets is None:self.skipTest('original USA assets unavailable')
  rdt=assets/'Stage1/ROOM1080.RDT'
  old=collect_sources(reading,rdt);new=collect_sources(reading,rdt,'geometry')
  self.assertEqual(len(new),len(old)+3)
  self.assertEqual(sum(s['kind']=='object' for s in new),6)
  for i,ch in enumerate(reading['chandelier']):
   a=[s for s in old if s['ref'].startswith(f'chandelier.{i}.bulb.')]
   b=[s for s in new if s['ref'].startswith(f'chandelier.{i}.bulb.')]
   self.assertEqual((len(a),len(b)),(4,5))
   self.assertAlmostEqual(sum(s['strength'] for s in a),sum(s['strength'] for s in b))
   for arm,source in enumerate(b):
    angle=math.tau*(arm+.5)/5+ch.get('phase',0)
    self.assertAlmostEqual(source['at'][0],ch['at'][0]+300*math.cos(angle))
    self.assertAlmostEqual(source['at'][2],ch['at'][1]+300*math.sin(angle))
    self.assertEqual(source['at'][1],ch['y']-22)
  self.assertEqual(collect_sources(reading,rdt),old)
  with self.assertRaisesRegex(ValueError,'unknown chandelier'):collect_sources(reading,rdt,'invent')

 def test_sphere_quadrature_is_bounded_and_conserves_fixture_energy(self):
  import math
  from room3d_mansion_lighting import sphere_samples
  sphere=[312,-3879,11000,112.5];points=sphere_samples(sphere,16)
  self.assertEqual(len(points),16)
  self.assertTrue(all(math.isclose(math.dist(p,sphere[:3]),112.5*.85,rel_tol=1e-12) for p in points))
  source=self.source();source.update(kind='wall_lamp',ref='wall_lamp.0',emitter_sphere=sphere)
  p=self.profile();old=calibrate(p,[source])[0];p['kind']={'wall_lamp':dict(emitters='sphere',samples=16)}
  result=calibrate(p,[source]);self.assertEqual(len(result),16)
  self.assertAlmostEqual(sum(n['intensity'] for n in result),old['intensity'])
  self.assertEqual([n['at'] for n in result],points)
  self.assertTrue(all(n['fixture_ref']=='wall_lamp.0' and n['phase']==old['phase'] for n in result))
  for count in (0,65,1.5):
   with self.assertRaises(ValueError):sphere_samples(sphere,count)
  with self.assertRaises(ValueError):sphere_samples([0,0,0,-1])

 def test_sphere_offsets_and_disable_keep_parent_semantics(self):
  from room3d_mansion_lighting import sphere_samples
  source=self.source();source.update(kind='wall_lamp',ref='wall_lamp.0',emitter_sphere=[10,20,30,75])
  p=self.profile();p['kind']={'wall_lamp':dict(emitters='sphere',samples=16)}
  p['override']={'wall_lamp.0':dict(offset=[100,200,300],intensity=8)}
  nodes=calibrate(p,[source]);self.assertAlmostEqual(sum(n['intensity'] for n in nodes),8)
  self.assertEqual(nodes[0]['at'],[x+y for x,y in zip(sphere_samples(source['emitter_sphere'])[0],[100,200,300])])
  p['override']['wall_lamp.0']['enabled']=False
  with self.assertRaisesRegex(ValueError,'profile has 0 sources'):calibrate(p,[source])
  p['override']['wall_lamp.0']['enabled']=True;source.pop('emitter_sphere')
  with self.assertRaisesRegex(ValueError,'no emitter sphere geometry'):calibrate(p,[source])

 def test_frosted_chandelier_samples_stay_inside_actual_shade_mesh(self):
  import math,numpy as np
  from room3d_reading import load_reading
  from room3d_mansion_lighting import collect_sources,sphere_samples
  from room3d_furniture import candle_chandelier
  from room3d_handmade import Mesh
  root=Path(__file__).resolve().parents[1]
  assets=next((p/'assets/USA' for p in(root,*root.parents) if(p/'assets/USA/Stage2').is_dir()),None)
  if assets is None:self.skipTest('original USA assets unavailable')
  reading=load_reading(root/'room3d/readings/ROOM2080.toml');sources=collect_sources(reading,assets/'Stage2/ROOM2080.RDT','geometry')
  self.assertEqual(len(sources),8)
  source=sources[0];centre=np.array(source['at']);self.assertEqual(source['emitter_sphere'][:3],source['at'])
  mesh=Mesh('fixture',{m:{} for m in('brass','paper','glow','shade')},lambda p,n:(1,1,1),cell=100000)
  candle_chandelier(mesh,reading['chandelier'][0],lambda m:m)
  vertices=[];planes=[];material=None
  for line in mesh.lines:
   a=line.split()
   if not a:continue
   if a[0]=='v':vertices.append(np.array(list(map(float,a[1:4]))))
   elif a[0]=='usemtl':material=a[1]
   elif a[0]=='f' and material=='shade':
    face=[vertices[int(v.split('/')[0])-1] for v in a[1:]]
    if any(np.linalg.norm((v-centre)[[0,2]])>150 for v in face):continue
    normal=np.cross(face[1]-face[0],face[2]-face[0]);length=np.linalg.norm(normal)
    if length<1e-8:continue
    normal/=length
    if np.dot(centre-face[0],normal)>0:normal=-normal
    planes.append((face[0],normal))
  self.assertGreater(len(planes),12)
  self.assertTrue(all(-np.dot(centre-v,n)>=64.0 for v,n in planes))
  points=sphere_samples(source['emitter_sphere'],8)
  for point in points:
   self.assertTrue(all(np.dot(np.array(point)-v,n)<-.1 for v,n in planes))
  profile=self.profile();point=calibrate(profile,sources);profile['kind']={'chandelier':dict(emitters='sphere',samples=8)}
  expanded=calibrate(profile,sources);self.assertEqual(len(expanded),64)
  self.assertAlmostEqual(sum(v['intensity'] for v in point),sum(v['intensity'] for v in expanded))

 def test_table_lamp_samples_fit_actual_bulb_and_preserve_point_defaults(self):
  import numpy as np
  from room3d_reading import load_reading
  from room3d_mansion_lighting import collect_sources,sphere_samples
  from room3d_furniture import table_lamp
  from room3d_handmade import Mesh
  root=Path(__file__).resolve().parents[1]
  assets=next((p/'assets/USA' for p in(root,*root.parents) if(p/'assets/USA/Stage2').is_dir()),None)
  if assets is None:self.skipTest('original USA assets unavailable')
  reading=load_reading(root/'room3d/readings/ROOM20A0.toml')
  sources=collect_sources(reading,assets/'Stage2/ROOM20A0.RDT','geometry')
  source=next(s for s in sources if s['ref']=='object.1')
  lamp=reading['object'][1];self.assertEqual(lamp['style'],'table')
  centre=np.array([*lamp['at'][:1],lamp['base']-lamp['height']+210,lamp['at'][1]])
  self.assertEqual(source['emitter_sphere'],[*centre,40.0])
  self.assertEqual(source['at'][1],lamp['base']-lamp['height']+100)
  mesh=Mesh('lamp',{m:{} for m in('brass','linen.shade','lacquer.black','glow')},lambda p,n:(1,1,1),cell=100000)
  table_lamp(mesh,lamp,lamp['base'],lambda m:m)
  vertices=[];planes=[];material=None
  for line in mesh.lines:
   a=line.split()
   if not a:continue
   if a[0]=='v':vertices.append(np.array(list(map(float,a[1:4]))))
   elif a[0]=='usemtl':material=a[1]
   elif a[0]=='f' and material=='glow':
    face=[vertices[int(v.split('/')[0])-1] for v in a[1:]]
    normal=np.cross(face[1]-face[0],face[2]-face[0]);length=np.linalg.norm(normal)
    if length<1e-8:continue
    normal/=length
    if np.dot(centre-face[0],normal)>0:normal=-normal
    planes.append((face[0],normal))
  self.assertGreater(len(planes),24)
  for point in sphere_samples(source['emitter_sphere'],16):
   self.assertTrue(all(np.dot(np.array(point)-v,n)<-.01 for v,n in planes))
  profile=self.profile();legacy=copy.deepcopy(source);legacy.pop('emitter_sphere')
  self.assertEqual(encode_resolved(profile,calibrate(profile,[source])),encode_resolved(profile,calibrate(profile,[legacy])))
  point=calibrate(profile,[source]);profile['kind']={'object':dict(emitters='sphere',samples=16)}
  area=calibrate(profile,[source]);self.assertEqual(len(area),16)
  self.assertAlmostEqual(sum(p['intensity'] for p in area),point[0]['intensity'])
