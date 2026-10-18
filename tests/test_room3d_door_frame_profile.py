"""Profiled casing topology, measured relief and unchanged legacy door leaves."""
from collections import Counter
from pathlib import Path
import copy
import tempfile
import unittest

import numpy as np

from tests.test_room3d_quality_tools import build, Builder, load_reading, ASSETS
from room3d_handmade import Mesh
from room3d_door_frame import emit_profiled_frame
from room3d_orbit import first_hit

PROFILE = [[0,.35],[.12,.4],[.24,1],[.43,.9],[.58,.5],[.78,.55],[1,.25]]


def make(side='south', profile=PROFILE, dy=0, **changes):
    mesh = Mesh('fixture', {'jamb': {}, 'head': {}}, lambda p,n:(.6,.5,.4))
    mesh.phase = (0,-dy,0)
    args = dict(side=side,line=2944,a=2250,b=3725,bottom=-6800+dy,
                top=-10250+dy,width=120,head=120,depth=30,
                profile=copy.deepcopy(profile),jamb_material='jamb',head_material='head')
    args.update(changes)
    emit_profiled_frame(mesh, **args)
    return mesh


def faces(mesh):
    vs=[];result=[];material=''
    for line in mesh.lines:
        w=line.split()
        if w[0]=='v':vs.append(tuple(map(float,w[1:4])))
        elif w[0]=='usemtl':material=w[1]
        elif w[0]=='f':result.append((material,np.array([vs[int(t.split('/')[0])-1]for t in w[1:]])))
    return result


class DoorFrameProfileTests(unittest.TestCase):
    def test_closed_outward_solid_at_all_four_wall_directions_in_float32(self):
        for side in ['south','north','east','west']:
            with self.subTest(side=side):
                fs=faces(make(side));edges=Counter();directed=Counter();volume=0
                self.assertEqual(len(fs),(4*6+2*3+2)*(len(PROFILE)-1)+2*(2*6+3))
                for mat,face in fs:
                    p=face.astype(np.float32).astype(float);self.assertEqual(len(set(map(tuple,p))),4)
                    for i in range(1,len(p)-1):
                        cross=np.cross(p[i]-p[0],p[i+1]-p[0]);self.assertGreater(np.linalg.norm(cross),1e-8)
                        volume+=np.dot(p[0],np.cross(p[i],p[i+1]))/6
                    pts=list(map(tuple,p))
                    for a,b in zip(pts,pts[1:]+pts[:1]):
                        edges[tuple(sorted((a,b)))]+=1;directed[(a,b)]+=1
                self.assertTrue(all(n==2 for n in edges.values()))
                self.assertTrue(all(directed[(a,b)]==directed[(b,a)]==1 for a,b in edges))
                self.assertGreater(volume,0)

    def test_long_bars_have_shared_lighting_cells_instead_of_one_tall_quad(self):
        fs=faces(make())
        for material,p in fs:
            # Miter bands have sloped end cuts: their overall Y range also
            # includes the band's width. The actual bar edges are the cell.
            for a,b in zip(p,np.roll(p,-1,axis=0)):
                self.assertLessEqual(np.linalg.norm(b-a),600.001)
        # A horizontal cut through a jamb meets matching front/back bands.
        heights={round(v,3)for mat,p in fs for v in p[:,1]}
        self.assertGreater(len(heights),20)

    def test_jamb_and_head_depths_follow_profile_and_opening_stays_empty(self):
        for side in ['south','north','east','west']:
            fs=faces(make(side));tri=np.array([[p[0],p[i],p[i+1]]for _,p in fs for i in range(1,len(p)-1)])
            along_x=side in ['south','north'];sign=1 if side in ['south','west']else -1
            def point(u,y,d):return np.array((u,y,2944+sign*d)if along_x else(2944+sign*d,y,u),float)
            direction=(point(0,0,0)-point(0,0,1));direction/=np.linalg.norm(direction)
            for t in [.05,.18,.35,.5,.7,.9]:
                expected=np.interp(t,*np.array(PROFILE).T)*30
                for u,y in [(2250-t*120,-8500),(3725+t*120,-8500),(3000,-10250-t*120)]:
                    with self.subTest(side=side,t=t,u=u,y=y):
                        distance,_=first_hit(point(u,y,500),direction,tri,1000)
                        self.assertAlmostEqual(distance,500-expected,places=3)
            self.assertTrue(np.isinf(first_hit(point(3000,-8500,500),direction,tri,1000)[0]))

    def test_materials_split_only_at_miters_and_caps_are_painted(self):
        fs=faces(make());self.assertEqual(set(m for m,p in fs),{'jamb','head'})
        # Both foot ends have positive-Y normals and use the jamb material.
        bottoms=[(m,p)for m,p in fs if np.all(p[:,1]==-6800)]
        self.assertEqual(len(bottoms),2*(len(PROFILE)-1))
        self.assertTrue(all(m=='jamb' and np.cross(p[1]-p[0],p[-1]-p[0])[1]>0 for m,p in bottoms))

    def test_storey_rounding_preserves_all_faces(self):
        for side in ['south','north','east','west']:
            a=faces(make(side,a=2250.125,b=3725.625,width=120.125,depth=30.375))
            b=faces(make(side,dy=6800,a=2250.125,b=3725.625,width=120.125,depth=30.375))
            for (ma,pa),(mb,pb)in zip(a,b):
                self.assertEqual(ma,mb);np.testing.assert_array_equal(np.round(pa,3),np.round(pb-[0,6800,0],3))

    def test_invalid_and_precision_collapsed_profiles_write_nothing(self):
        bad=[None,[],[[0,.5]],[[0,.5],[1,0]],[[0,.5],[1,2]],[[0,.5],[0,1],[1,.5]],
             [[.1,.5],[1,.5]],[[0,.5],[.9,.5]],[[0,.5],[True,.5]],[[0,.5],[1,float('nan')]],
             [[0,.5],[1]],[[0,.5],[.00000000001,.5],[1,.5]],[[0,1e-12],[1,1e-12]]]
        for profile in bad:
            mesh=Mesh('fixture',{'jamb':{},'head':{}},lambda p,n:(1,1,1));before=list(mesh.lines)
            with self.subTest(profile=profile),self.assertRaises(ValueError):
                emit_profiled_frame(mesh,'south',2944,2250,3725,-6800,-10250,120,120,30,profile,'jamb','head')
            self.assertEqual(mesh.lines,before)
        for changes in [dict(depth=0),dict(width=-1),dict(head=float('inf')),dict(top=-6000),dict(side='up'),dict(jamb_material='')]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):make(**changes)

    def test_opt_in_preserves_original_leaf_and_legacy_explicit_none(self):
        body='[[door]]\nwall="south"\nspan=[2250,3725]\ntop=-3450\nframe_width=120\nframe_depth=30\nframe_cap=false\n'
        old,_=build(body,top='door_art=true\n');new,mesh=build(body+'frame_profile='+repr(PROFILE)+'\n',top='door_art=true\n')
        self.assertEqual(old.door_leaves,new.door_leaves)
        self.assertTrue(any(l.startswith('v ')and'.000'in l for l in mesh.lines))
        with self.assertRaisesRegex(ValueError,'frame_cap=false'):build(body.replace('frame_cap=false','frame_cap=true')+'frame_profile='+repr(PROFILE)+'\n',top='door_art=true\n')
        with self.assertRaisesRegex(ValueError,'require frame_profile'):build(body+'frame_head="wood"\n',top='door_art=true\n')

    def test_inherited_profile_and_materials_preserve_builder_storey(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'ROOM4020.toml').write_text('room="ROOM4020"\ndoor_art=true\n[shell]\nfloor=0\nceiling=-4200\nauto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n[[door]]\nwall="south"\nspan=[2250,3725]\ntop=-3450\nframe_width=120\nframe_depth=30\nframe_cap=false\nframe_profile='+repr(PROFILE)+'\nframe_jamb="wood.jamb"\nframe_head="wood.head"\n')
            (p/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
            frames=[]
            for name,dy in [('ROOM4020',0),('ROOM4021',6800)]:
                b=Builder(load_reading(p/(name+'.toml')),ASSETS/'Stage4/ROOM4020.RDT');m=b.build()
                frames.append([(mat,np.round(pts-[0,dy,0],3))for mat,pts in faces(m)if mat in ['wood.jamb','wood.head']])
            self.assertTrue(frames[0]);self.assertEqual(len(frames[0]),len(frames[1]))
            for (ma,a),(mb,b)in zip(*frames):self.assertEqual(ma,mb);np.testing.assert_array_equal(a,b)


if __name__=='__main__':unittest.main()
