import copy
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from room3d_mansion_lighting import deep_merge,load_profile,profile_path,calibrate,encode_resolved,collect_sources

class MansionLightingTests(unittest.TestCase):
 def base(self):
  return dict(source='ROOM1000',ambient=[.01,.02,.03],exposure=1.4,fog=[.000008,.03,.04,.06,.02],effects=[.08,.003],fixture_intensity=2.5,fixture_min_reach=6000,fixture_reach_scale=1.1,fixture_flicker=.02,fixture_radius=80)
 def test_inheritance_keeps_nested_window_settings(self):
  with tempfile.TemporaryDirectory() as temp:
   p=Path(temp);(p/'base.toml').write_text('source="ROOM1060"\n[kind.window]\ncolor=[0.2,0.4,0.7]\nflicker=0\n')
   (p/'child.toml').write_text('inherit="base"\nshift_y=6800\n[kind.window]\nintensity=2\n')
   r=load_profile(p/'child.toml');self.assertEqual(r['kind']['window'],dict(color=[0.2,0.4,0.7],flicker=0,intensity=2))
   self.assertEqual(r['shift_y'],6800)
 def test_return_and_character_share_source_profile(self):
  self.assertEqual(profile_path(Path('profiles'),'ROOM7031'),Path('profiles/ROOM2030.toml'))
 def test_calibration_does_not_mutate_sources(self):
  p=self.base();p['kind']={'window':dict(color=[0.2,0.4,0.7],flicker=0)}
  src=[dict(ref='window.0',kind='window',at=[100,-4000,1000],color=[1,1,1],strength=.3,reach=9000,inward=[0,0,-1])]
  old=copy.deepcopy(src);light=calibrate(p,src)[0];self.assertEqual(src,old);self.assertEqual(light['flicker'],0);self.assertEqual(light['color'],[.2,.4,.7]);self.assertIn('direction',light)
 def test_unknown_override_rejected(self):
  p=self.base();p['override']={'sconce.99':dict(intensity=1)}
  with self.assertRaisesRegex(ValueError,'unknown fixture'):calibrate(p,[])
 def test_static_shadow_override_targets_one_fixture(self):
  p=self.base();p['override']={'sconce.1':dict(static_shadow=False)}
  src=[dict(ref=f'sconce.{i}',kind='sconce',at=[i*100,-4000,1000],color=[1,1,1],strength=.3,reach=9000) for i in range(2)]
  lights=calibrate(p,src)
  self.assertEqual([x['static_shadow'] for x in lights],[True,False])
  self.assertEqual([x for x in encode_resolved(p,lights).splitlines() if x.startswith('static_shadow ')],['static_shadow 1 0'])
 def test_storey_translation_does_not_change_other_fields(self):
  p=self.base();light=dict(at=[100,-4000,1000],range=6000,color=[1,.7,.4],intensity=2,radius=80)
  a=encode_resolved(p,[light]);p['shift_y']=6800;b=encode_resolved(p,[light])
  x=next(l.split()for l in a.splitlines()if l.startswith('light '));y=next(l.split()for l in b.splitlines()if l.startswith('light '));self.assertEqual(float(y[2])-float(x[2]),6800);x[2]=y[2];self.assertEqual(x,y)
 def test_all_mansion_profiles_resolve(self):
  root=Path(__file__).resolve().parents[1]
  rooms=sorted((root/'room3d/readings').glob('ROOM[12]*.toml'));self.assertEqual(len(rooms),44)
  for room in rooms:
   p=load_profile(root/'room3d/lighting'/room.name);self.assertTrue((root/'room3d/readings'/(p['source']+'.toml')).exists())

 def test_installer_preserves_rig_and_jill_alias(self):
  from room3d_readings_batch import install
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);built=root/'built';built.mkdir()
   for suffix,text in [('.obj','mtllib room1000.mtl\n'),('.mtl','newmtl wood\n'),('.cameras','camera data'),('.lights','modern_lighting 1\n'),('.lighting.json','{"source":"ROOM1000"}')]:
    (built/('room1000'+suffix)).write_text(text)
   install(built,'room1000',root/'mods',1)
   for suffix in ['.lights','.lighting.json']:
    self.assertEqual((root/'mods/Stage1'/('room1000'+suffix)).read_bytes(),(root/'mods/Stage1'/('room1001'+suffix)).read_bytes())
