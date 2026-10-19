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
