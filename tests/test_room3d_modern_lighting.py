import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from room3d_modern_lighting import encode
class ModernRigTests(unittest.TestCase):
 def profile(self):return dict(ambient=[.01,.02,.03],exposure=2,fog=[.00001,.05,.06,.08,.03],effects=[.1,.004],fixture_min_reach=8000,fixture_reach_scale=2,fixture_intensity=4,fixture_radius=80,fixture_flicker=.02)
 def test_storeys_share_physical_rig(self):
  r={'light':[dict(at=[100,-3000,200],color=[1,.8,.6],reach=4000,strength=.5)]}
  a=encode(self.profile(),r);b=encode(self.profile(),r,6800)
  la=next(x.split() for x in a.splitlines() if x.startswith('light '));lb=next(x.split() for x in b.splitlines() if x.startswith('light '))
  self.assertEqual(float(lb[2])-float(la[2]),6800);la[2]=lb[2];self.assertEqual(la,lb)
 def test_bounds_and_nonfinite(self):
  with self.assertRaises(ValueError):encode(self.profile(),{})
  p=self.profile();p['exposure']=float('nan')
  with self.assertRaises(ValueError):encode(p,{})
 def test_spot_direction_normalized(self):
  p=self.profile();p['light']=[dict(at=[0,0,0],color=[.2,.4,.8],range=10000,intensity=2,radius=100,direction=[0,0,-2],cone=.5)]
  self.assertIn('spot 0 0 0 -1 0.5',encode(p,{}))
 def test_static_shadow_opt_out_is_explicit(self):
  p=self.profile();p['light']=[dict(at=[0,0,0],color=[1,1,1],range=10000,intensity=2,radius=80)]
  self.assertNotIn('static_shadow',encode(p,{}))
  p['light'][0]['static_shadow']=False
  self.assertIn('static_shadow 0 0',encode(p,{}))
  p['light'][0]['static_shadow']='false'
  with self.assertRaisesRegex(ValueError,'static_shadow'):encode(p,{})
 def test_camera_light_state_targets_fixture_samples(self):
  p=self.profile()
  p['light']=[dict(ref=f'strip.{i}',fixture_ref='strip',at=[i*100,0,0],
                   color=[1,1,1],range=3000,intensity=.5,radius=90) for i in range(2)]
  p['camera_override']=[dict(cameras=[0,1],ambient=[.001,.002,.003],shade=1,
                             light_scale={'strip':0})]
  rig=encode(p,{})
  self.assertIn('camera_ambient 0 0.001 0.002 0.003',rig)
  self.assertIn('camera_shade 1 1',rig)
  self.assertIn('camera_light 0 0 0',rig)
  self.assertIn('camera_light 0 1 0',rig)
  self.assertIn('camera_light 1 0 0',rig)
  p['camera_override'][0]['light_scale']={'missing':0}
  with self.assertRaises(ValueError):encode(p,{})
