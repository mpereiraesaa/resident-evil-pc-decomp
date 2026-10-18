"""Floor-level casing clearance for baseboards and their decorative blocks."""
from pathlib import Path
from collections import Counter,defaultdict
from unittest.mock import patch
import copy,tempfile,unittest,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import numpy as np
from room3d_reading import Builder,load_reading
from room3d_orbit import first_hit


def reading(flag=None):
 d=dict(wall='south',line=0,span=[-350,350],top=-1100,bottom=0,frame_width=160,frame_depth=10,frame_cap=False,frame='wood.frame',frame_profile=[[0,.8],[.1,1],[.3,.4],[.7,.65],[1,.25]])
 if flag is not None:d['frame_cuts_skirting']=flag
 return dict(room='fixture',seed=1,shell=dict(floor=0,ceiling=-1500,auto_ceiling=False,skirting=180,cornice=0),lighting=dict(ambient=[1,1,1]),zone=[dict(box=[-800,0,800,1500],open_ceiling=True,open_sides=['north','west','east'])],door=[d])


def build(spec):
 with patch('room3d_reading.survey',return_value=dict(cameras=[],boundaries=[])):
  b=Builder(spec,Path('no-assets.RDT'))
 b.shell();b.doors();return b,b.mesh


def emitted(mesh):
 points=[];uvs=[];label='';material='';rows=defaultdict(Counter);tri=[];labels=[]
 for line in mesh.lines:
  w=line.split()
  if w[:2]==['#','obj']:label=w[2]
  elif w and w[0]=='v':points.append(tuple(map(float,w[1:])))
  elif w and w[0]=='vt':uvs.append(tuple(map(float,w[1:])))
  elif w and w[0]=='usemtl':material=w[1]
  elif w and w[0]=='f':
   ps=[];values=[]
   for token in w[1:]:
    i,j=map(int,token.split('/')[:2]);ps.append(points[i-1][:3]);values.append((points[i-1],uvs[j-1]))
   rows[label][material,tuple(values)]+=1
   for i in range(1,len(ps)-1):tri.append([ps[0],ps[i],ps[i+1]]);labels.append(label)
 return rows,np.asarray(tri,float),labels


class SkirtingBuilderTests(unittest.TestCase):
 def test_omitted_and_false_keep_entire_output_byte_identical(self):
  _,a=build(reading());_,b=build(reading(False));self.assertEqual(a.lines,b.lines)

 def test_enabled_frame_feet_are_visible_but_wall_leaf_and_other_trim_stay(self):
  _,old=build(reading());_,new=build(reading(True));a,at,al=emitted(old);b,bt,bl=emitted(new)
  self.assertEqual(a['door.0'],b['door.0'])
  # Actual plaster triangles, colours and UVs remain unchanged.
  for label in a:
   if label.startswith('wall.'):
    wall=lambda c:Counter({k:v for k,v in c.items()if k[0]!='wood'})
    self.assertEqual(wall(a[label]),wall(b[label]))
  for x in [-450,450]:
   old_hit,oi=first_hit(np.array([x,-90,100]),np.array([0,0,-1]),at,120)
   new_hit,ni=first_hit(np.array([x,-90,100]),np.array([0,0,-1]),bt,120)
   self.assertAlmostEqual(100-old_hit,55);self.assertTrue(al[oi].startswith('wall.'))
   self.assertLessEqual(100-new_hit,10);self.assertEqual(bl[ni],'door.0')
  for x in [-600,600]:
   distance,_=first_hit(np.array([x,-90,100]),np.array([0,0,-1]),bt,120)
   self.assertAlmostEqual(100-distance,55)

 def test_raised_other_storey_and_other_wall_masks_do_not_cut(self):
  spec=reading(True);spec['door'][0].update(bottom=-200,top=-1300)
  b,_=build(spec);self.assertEqual(b._skirting_spans('south',0,-800,800,0),[(-800,800)])
  spec=reading(True);b,_=build(spec)
  for side,line,floor in [('north',0,0),('south',201,0),('south',0,6800)]:
   self.assertEqual(b._skirting_spans(side,line,-800,800,floor),[(-800,800)])

 def test_stacked_and_overlapping_masks_keep_only_correct_floor_union(self):
  spec=reading(True);other=copy.deepcopy(spec['door'][0]);other.update(span=[-300,450],bottom=-6800,top=-7900,frame_width=100);spec['door'].append(other)
  b,_=build(spec);self.assertEqual(b._skirting_spans('south',0,-800,800,0),[(-800,-510),(510,800)])
  self.assertEqual(b._skirting_spans('south',0,-800,800,-6800),[(-800,-400),(550,800)])
  spec['door'][1].update(bottom=0,top=-1100);b,_=build(spec)
  self.assertEqual(b._skirting_spans('south',0,-800,800,0),[(-800,-510),(550,800)])

 def test_enabled_clearance_exposes_the_frame_foot_on_all_four_walls(self):
  cases=[('south',0,[-350,350],[0,-90,100],[0,0,-1]),
         ('north',1500,[-350,350],[0,-90,1400],[0,0,1]),
         ('west',-800,[400,1100],[-700,-90,0],[-1,0,0]),
         ('east',800,[400,1100],[700,-90,0],[1,0,0])]
  for side,line,opening,eye,direction in cases:
   with self.subTest(side=side):
    spec=reading(True);spec['door'][0].update(wall=side,line=line,span=opening)
    spec['zone'][0]['open_sides']=[s for s in ['south','north','west','east']if s!=side]
    eye=np.array(eye,float);eye[0 if side in ['south','north']else 2]=opening[0]-80
    _,new=build(spec);_,tri,labels=emitted(new)
    hit,index=first_hit(eye,np.array(direction),tri,120)
    self.assertGreaterEqual(hit,90);self.assertLessEqual(hit,100);self.assertEqual(labels[index],'door.0')
    spec['door'][0]['frame_cuts_skirting']=False;_,old=build(spec);_,tri,labels=emitted(old)
    hit,index=first_hit(eye,np.array(direction),tri,120)
    self.assertAlmostEqual(hit,45);self.assertTrue(labels[index].startswith('wall.'))

 def test_widened_door_casing_keeps_its_width_and_moves_the_baseboard_ends(self):
  with tempfile.TemporaryDirectory()as tmp:
   p=Path(tmp)/'ROOM4020.toml';p.write_text('room="ROOM4020"\nseed=1\nstretch_x=[[0,500]]\n[shell]\nfloor=0\nceiling=-1500\nauto_ceiling=false\nskirting=180\ncornice=0\n[[zone]]\nbox=[-800,0,800,1500]\nopen_ceiling=true\nopen_sides=["north","west","east"]\n[[door]]\nwall="south"\nline=0\nspan=[-350,350]\ntop=-1100\nbottom=0\nframe_width=160\nframe_cuts_skirting=true\n')
   spec=load_reading(p);b,_=build(spec)
   self.assertEqual(spec['door'][0]['span'],[-350,850]);self.assertEqual(spec['door'][0]['frame_width'],160)
   self.assertEqual(b._skirting_spans('south',0,-800,1300,0),[(-800,-510),(1010,1300)])

 def test_dentils_clear_both_frame_feet_with_and_without_baseboards(self):
  for skirt in [0,180]:
   with self.subTest(skirting=skirt):
    spec=reading(True);spec['shell'].update(skirting=skirt,dentils=dict(width=100,gap=10,height=90,depth=80,bottom=30))
    _,new=build(spec);rows,tri,labels=emitted(new)
    for values in rows.values():
     for (material,vertices),count in values.items():
      if material!='wood':continue
      xs=[p[0]for p,uv in vertices]
      for lo,hi in [(-510,-350),(350,510)]:
       self.assertLessEqual(min(max(xs),hi)-max(min(xs),lo),1e-6)
    for x in [-450,450]:
     hit,index=first_hit(np.array([x,-60,100]),np.array([0,0,-1]),tri,120)
     self.assertGreaterEqual(hit,90);self.assertEqual(labels[index],'door.0')
    spec['door'][0]['frame_cuts_skirting']=False;_,old=build(spec);_,tri,labels=emitted(old)
    for x in [-450,450]:
     hit,index=first_hit(np.array([x,-60,100]),np.array([0,0,-1]),tri,120)
     self.assertAlmostEqual(hit,20);self.assertTrue(labels[index].startswith('wall.'))

 def test_dentil_defaults_remain_byte_identical_and_zone_override_is_clipped(self):
  spec=reading();spec['shell']['dentils']=dict(width=100,gap=10,height=90,depth=80,bottom=30)
  _,a=build(copy.deepcopy(spec));spec['door'][0]['frame_cuts_skirting']=False;_,b=build(spec)
  self.assertEqual(a.lines,b.lines)
  spec=reading(True);spec['shell']['skirting']=0
  spec['zone'][0]['dentils']=dict(width=100,gap=10,height=90,depth=80,bottom=30)
  _,mesh=build(spec);_,tri,labels=emitted(mesh)
  for x in [-450,450]:
   hit,index=first_hit(np.array([x,-60,100]),np.array([0,0,-1]),tri,120)
   self.assertGreaterEqual(hit,90);self.assertEqual(labels[index],'door.0')

 def test_flags_and_enabled_width_are_validated_even_without_visible_skirt(self):
  for bad in [0,1,'true',None,[]]:
   spec=reading();spec['shell']['skirting']=0;spec['door'][0]['frame_cuts_skirting']=bad
   with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,'boolean'):build(spec)
  for bad in [True,0,-1,float('inf'),float('nan'),'300']:
   spec=reading(True);spec['door'][0]['frame_width']=bad
   with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,'frame_width'):build(spec)

 def test_storey_inheritance_preserves_option_and_uv_colour_geometry(self):
  with tempfile.TemporaryDirectory()as tmp:
   p=Path(tmp)
   (p/'ROOM4020.toml').write_text('room="ROOM4020"\nseed=1\n[shell]\nfloor=0\nceiling=-1500\nauto_ceiling=false\nskirting=180\ncornice=0\n[lighting]\nambient=[1,1,1]\n[[zone]]\nbox=[-800,0,800,1500]\nopen_ceiling=true\nopen_sides=["north","west","east"]\n[[door]]\nwall="south"\nline=0\nspan=[-350,350]\ntop=-1100\nbottom=0\nframe_width=160\nframe_depth=10\nframe_cap=false\nframe_cuts_skirting=true\n')
   (p/'ROOM7030.toml').write_text('room="ROOM7030"\nbase={reading="ROOM4020",y=6800}\n')
   lower=load_reading(p/'ROOM4020.toml');upper=load_reading(p/'ROOM7030.toml')
   self.assertTrue(upper['door'][0]['frame_cuts_skirting']);self.assertEqual(upper['door'][0]['bottom'],6800)
   a,_=build(lower);b,_=build(upper)
   self.assertEqual(a._skirting_spans('south',0,-800,800,0),b._skirting_spans('south',0,-800,800,6800))
   def normalized(builder,dy):
    rows,_,_=emitted(builder.mesh);result={}
    for label,values in rows.items():
     count=Counter()
     for (material,vertices),n in values.items():
      moved=tuple(((point[0],round(point[1]-dy,4),*point[2:]),uv)for point,uv in vertices)
      count[material,moved]+=n
     result[label]=count
    return result
   self.assertEqual(normalized(a,0),normalized(b,6800))


if __name__=='__main__':unittest.main()
