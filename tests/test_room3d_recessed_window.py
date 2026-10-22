"""Private recessed-window adapter controls, using real shell clipping.

Production Builder does not import this adapter yet; CandidateBuilder supplies
only the proposed hooks in this test process.
"""
from pathlib import Path
import sys,tempfile,unittest,copy
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
r=next((p for p in (ROOT,*ROOT.parents) if (p/'assets/USA/Stage1/ROOM1060.RDT').is_file()),ROOT)
HAS_ASSETS=(r/'assets/USA/Stage1/ROOM1060.RDT').is_file()
sys.path.insert(0,str(ROOT/'tools'))
import room3d_recessed_window as proposal
from room3d_reading import Builder,SIDES,load_reading
from room3d_render import read_obj

class CandidateBuilder(Builder):
 def _openings(self):
  return list(super()._openings())+[proposal.opening(self,w)for w in self.reading.get('window',[])if w.get('kind')=='recessed_arch']
 def windows(self):
  for w in self.items('window'):proposal.build(self,w)

TEXT='''room="ROOM1060"
seed=1
static_paint=false
enclosure=false
[shell]
floor=0
ceiling=-15000
auto_ceiling=false
dado=0
[[zone]]
box=[0,0,30000,30000]
[[window]]
kind="recessed_arch"
wall="north"
at=15000
sill=-7250
'''

def mesh(side='north',dy=0):
 with tempfile.TemporaryDirectory()as d:
  p=Path(d);(p/'ROOM1060.toml').write_text(TEXT.replace('wall="north"',f'wall="{side}"'))
  path=p/'ROOM1060.toml'
  if dy:
   path=p/'ROOM2030.toml';path.write_text(f'room="ROOM2030"\nbase={{reading="ROOM1060",y={dy}}}\n')
  b=CandidateBuilder(load_reading(path),r/'assets/USA/Stage1/ROOM1060.RDT');result=b.build();obj=p/'room1060.obj';obj.write_text('\n'.join(result.lines)+'\n');return b,read_obj(obj)

def hits(m,origin,direction,material=None):
 p=m.positions.astype(float);a=p[:,0];e1=p[:,1]-a;e2=p[:,2]-a;h=np.cross(direction,e2);det=np.einsum('ij,ij->i',e1,h);inv=np.divide(1,det,out=np.zeros_like(det),where=abs(det)>1e-8);s=origin-a;u=inv*np.einsum('ij,ij->i',s,h);c=np.cross(s,e1);v=inv*(c@direction);t=inv*np.einsum('ij,ij->i',e2,c);mask=(abs(det)>1e-8)&(u>=-1e-7)&(v>=-1e-7)&(u+v<=1+1e-7)&(t>1e-6)
 if material:mask&=np.array(m.material)==material
 i=np.flatnonzero(mask)
 if not len(i):return None
 k=i[np.argmin(t[i])];return m.material[k],float(t[k]),origin+direction*t[k]

class RecessedWindowTests(unittest.TestCase):
 @unittest.skipUnless(HAS_ASSETS,"requires original game assets")
 def test_four_walls_have_recessed_glass_and_opaque_frame(self):
  for side in SIDES:
   with self.subTest(side=side):
    b,m=mesh(side);normal=np.array(SIDES[side],float);line=b._wall_line(side,15000)
    for u,y,material,distance in [(500,-9000,'glass',750),(1700,-9000,'stone',490),(2020,-9000,'wood',480)]:
     origin=np.array(b._wall_point(side,(y,15000+u),line))+normal*500
     result=hits(m,origin,-normal);self.assertIsNotNone(result);self.assertEqual(result[0],material);self.assertAlmostEqual(result[1],distance,places=4)
 @unittest.skipUnless(HAS_ASSETS,"requires original game assets")
 def test_arch_spandrel_restores_plaster_but_leaves_the_pane_clear(self):
  b,m=mesh();normal=np.array(SIDES['north'],float);line=b._wall_line('north',15000)
  for u,y,expected in [(1200,-11025,True),(500,-9000,False)]:
   origin=np.array(b._wall_point('north',(y,15000+u),line))-normal*100
   result=hits(m,origin,normal,'plaster')
   self.assertEqual(result is not None and abs(result[1]-100)<1e-4,expected)
 @unittest.skipUnless(HAS_ASSETS,"requires original game assets")
 def test_storey_pair_moves_all_new_geometry_and_preserves_uvs(self):
  _,a=mesh();_,b=mesh(dy=6800);p=b.positions.copy();p[:,:,1]-=6800
  np.testing.assert_allclose(a.positions,p,atol=.001,rtol=0)
  np.testing.assert_allclose(a.uvs,b.uvs,atol=.00001,rtol=0)
  self.assertEqual(a.material,b.material)
 @unittest.skipUnless(HAS_ASSETS,"requires original game assets")
 def test_new_assembly_adds_no_degenerate_triangles(self):
  for side in SIDES:
   _,m=mesh(side);p=m.positions;area=np.linalg.norm(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=1)
   self.assertTrue((area>1e-5).all(),(side,int((area<=1e-5).sum())))
 @unittest.skipUnless(HAS_ASSETS,"requires original game assets")
 def test_camera_shell_filter_keeps_the_glazing_and_reveals(self):
  for side in SIDES:
   _,m=mesh(side)
   materials=np.array(m.material)
   pane=materials=='glass'
   self.assertTrue(pane.any())
   self.assertTrue(m.shell[pane].all())
   labels=np.array([m.labels[i][0] if i>=0 else '' for i in m.label])
   self.assertTrue(m.shell[labels=='window.0'].all())
 def test_bad_dimensions_are_rejected_before_geometry_is_emitted(self):
  bad=[dict(half=True),dict(outer_border=900),dict(frame_drop=100),dict(frame_rise=1000),dict(mullion_width=3000),dict(transom_width=4000),dict(recess=0),dict(frame_depth=float('nan')),dict(sash_width=2000),dict(height=500),dict(frame_rise=100),dict(transoms=[0]),dict(transoms=[1]),dict(transoms=[float('inf')])]
  for w in bad:
   with self.subTest(window=w),self.assertRaises(ValueError):proposal.dimensions(w)

if __name__=='__main__':unittest.main()
