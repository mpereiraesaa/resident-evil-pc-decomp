"""Data-only sculpture placement must preserve closed outward geometry."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from room3d_mesh_assets import library_mesh, load_asset


class Surface:
    def __init__(self):
        self.faces=[]
        self._vertex_precision=0
    def poly(self,points,material):
        self.faces.append(np.array(points))


class MeshAssetTests(unittest.TestCase):
    vertices=np.array([[0,0,0],[2,0,0],[0,3,0],[0,0,1]],float)
    faces=np.array([[0,2,1],[0,1,3],[0,3,2],[1,2,3]],np.int32)

    def save(self,root,vertices=None,faces=None):
        np.savez(Path(root)/'portrait.npz',vertices=self.vertices if vertices is None else vertices,
                 faces=self.faces if faces is None else faces)

    def test_all_facings_and_storey_changes_preserve_outward_volume_and_placement(self):
        with tempfile.TemporaryDirectory() as root:
            self.save(root)
            for facing in ['north','east','south','west']:
                for turn in (0,37):
                    emitted=[]
                    for dy in (0,6800):
                        mesh=Surface()
                        entry=dict(asset='portrait',at=[5000,8000],height=600,base=-1200+dy,
                                   facing=facing,turn=turn,material='stone')
                        library_mesh(mesh,entry,0,lambda m:m,root)
                        triangles=np.array(mesh.faces);v=triangles.reshape(-1,3)
                        with self.subTest(facing=facing,turn=turn,dy=dy):
                            self.assertAlmostEqual(v[:,1].min(),-1800+dy)
                            self.assertAlmostEqual(v[:,1].max(),-1200+dy)
                            volume=np.einsum('ij,ij->i',triangles[:,0],np.cross(triangles[:,1],triangles[:,2])).sum()/6
                            self.assertAlmostEqual(volume,8000000,places=4)
                            self.assertEqual(mesh._vertex_precision,0)
                        emitted.append(triangles)
                    np.testing.assert_allclose(emitted[1]-emitted[0],np.broadcast_to([0,6800,0],emitted[0].shape))

    def test_cardinal_facing_rotates_the_asymmetric_width_and_depth(self):
        with tempfile.TemporaryDirectory() as root:
            self.save(root)
            for facing,width,depth in [('north',400,200),('south',400,200),('east',200,400),('west',200,400)]:
                mesh=Surface();library_mesh(mesh,dict(asset='portrait',at=[10,20],height=600,facing=facing),0,lambda m:m,root)
                p=np.concatenate(mesh.faces)
                np.testing.assert_allclose(np.ptp(p[:,[0,2]],axis=0),[width,depth],atol=1e-9)
                np.testing.assert_allclose((p[:,[0,2]].min(0)+p[:,[0,2]].max(0))/2,[10,20])

    def test_back_origin_puts_the_asset_back_plane_on_at(self):
        with tempfile.TemporaryDirectory() as root:
            self.save(root)
            for facing,expect in [('north',(10,20)),('south',(10,20)),('east',(10,20)),('west',(10,20))]:
                mesh=Surface();library_mesh(mesh,dict(asset='portrait',at=[10,20],height=600,facing=facing,origin='back'),0,lambda m:m,root)
                p=np.concatenate(mesh.faces)
                # the tetrahedron's back (local z 0) lands on `at`; its depth (200) runs away along the facing
                d={'north':(0,1),'south':(0,-1),'east':(1,0),'west':(-1,0)}[facing]
                along=(p[:,0]-10)*d[0]+(p[:,2]-20)*d[1]
                with self.subTest(facing=facing):
                    self.assertAlmostEqual(along.min(),0);self.assertAlmostEqual(along.max(),200)
            with self.assertRaises(ValueError):
                library_mesh(Surface(),dict(asset='portrait',at=[0,0],height=600,origin='front'),0,lambda m:m,root)

    def test_pitch_tilts_about_the_asset_x_axis_keeping_the_foot_anchor(self):
        with tempfile.TemporaryDirectory() as root:
            self.save(root)
            # the tetrahedron's apex (local y 600 after scaling, z 0) leans forward by sin(pitch)
            for facing,d in [('north',(0,1)),('east',(1,0)),('south',(0,-1)),('west',(-1,0))]:
                mesh=Surface();library_mesh(mesh,dict(asset='portrait',at=[10,20],height=600,base=-100,facing=facing,
                                                      origin='back',pitch=-30),0,lambda m:m,root)
                p=np.concatenate(mesh.faces)
                top=p[np.argmin(p[:,1])]        # game y is negative up
                with self.subTest(facing=facing):
                    self.assertAlmostEqual(-top[1]-100,600*np.cos(np.radians(30)),places=6)
                    along=(top[0]-10)*d[0]+(top[2]-20)*d[1]
                    self.assertAlmostEqual(along,-600*np.sin(np.radians(30)),places=6)   # leans back, away from the front
                    # the back plane's foot stays on `at`
                    self.assertAlmostEqual(min((p[:,0]-10)*d[0]+(p[:,2]-20)*d[1]+0*p[:,1]),-600*np.sin(np.radians(30)),places=6)
            mesh=Surface();library_mesh(mesh,dict(asset='portrait',at=[10,20],height=600,origin='back'),0,lambda m:m,root)
            p0=np.concatenate(mesh.faces)
            mesh=Surface();library_mesh(mesh,dict(asset='portrait',at=[10,20],height=600,origin='back',pitch=0),0,lambda m:m,root)
            np.testing.assert_allclose(np.concatenate(mesh.faces),p0)
            with self.assertRaises(ValueError):
                library_mesh(Surface(),dict(asset='portrait',at=[0,0],height=600,pitch=float('nan')),0,lambda m:m,root)

    def test_malformed_or_open_asset_is_rejected_before_emission(self):
        with tempfile.TemporaryDirectory() as root:
            cases=[(self.vertices,self.faces[:-1]),(self.vertices,self.faces[:,::-1]),
                   (self.vertices,np.array([[0,1,9]]*4)),
                   (self.vertices,np.array([[0,1,1]]*4)),
                   (np.array([[float('nan'),0,0]]*4),self.faces),
                   (self.vertices,self.faces.astype(float))]
            for vertices,faces in cases:
                self.save(root,vertices,faces)
                mesh=Surface()
                with self.subTest(vertices=vertices,faces=faces),self.assertRaises(ValueError):
                    library_mesh(mesh,dict(asset='portrait',at=[0,0],height=600),0,lambda m:m,root)
                self.assertEqual(mesh.faces,[])

    def test_precision_is_restored_if_emission_fails(self):
        with tempfile.TemporaryDirectory() as root:
            self.save(root);mesh=Surface()
            with patch.object(mesh,'poly',side_effect=RuntimeError('emit failed')):
                with self.assertRaisesRegex(RuntimeError,'emit failed'):
                    library_mesh(mesh,dict(asset='portrait',at=[0,0],height=600),0,lambda m:m,root)
            self.assertEqual(mesh._vertex_precision,0)

    def test_material_groups_map_faces_to_reading_materials(self):
        with tempfile.TemporaryDirectory() as root:
            np.savez(Path(root)/'portrait.npz',vertices=self.vertices,faces=self.faces,
                     groups=np.array([0,1,1,0],np.int32),group_names=np.array(['steel','leather']))
            self.assertEqual(len(load_asset(root,'portrait')),4)
            used=[]
            class Recording(Surface):
                def poly(self,points,material):
                    used.append(material);super().poly(points,material)
            mesh=Recording()
            entry=dict(asset='portrait',at=[0,0],height=600,material='armor',materials={'leather':'black.leather'})
            library_mesh(mesh,entry,0,lambda m:'use:'+m,root)
            self.assertEqual(used,['use:armor','use:black.leather','use:black.leather','use:armor'])
            # A group the reading does not map falls back to `material`; a name
            # the asset lacks is ignored (one table serves every variant); a
            # non-string table is an error.
            mesh=Recording();used.clear()
            library_mesh(mesh,dict(asset='portrait',at=[0,0],height=600,material='armor',materials={'wood':'oak'}),0,lambda m:m,root)
            self.assertEqual(used,['armor']*4)
            for table in [{'steel':3},['steel']]:
                with self.subTest(table=table),self.assertRaises(ValueError):
                    library_mesh(Surface(),dict(asset='portrait',at=[0,0],height=600,materials=table),0,lambda m:m,root)

    def test_byte_string_group_names_decode_as_ascii(self):
        with tempfile.TemporaryDirectory() as root:
            np.savez(Path(root)/'portrait.npz',vertices=self.vertices,faces=self.faces,
                     groups=np.array([0,1,1,0],np.int32),group_names=np.array([b'steel',b'leather']))
            self.assertEqual(load_asset(root,'portrait')[3],['steel','leather'])
            np.savez(Path(root)/'portrait.npz',vertices=self.vertices,faces=self.faces,
                     groups=np.array([0,0,0,0],np.int32),group_names=np.array(['st\xe9el'.encode('latin-1')]))
            with self.assertRaises(ValueError):
                load_asset(root,'portrait')

    def test_malformed_material_groups_are_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            cases=[dict(groups=np.array([0,1,1],np.int32),group_names=np.array(['a','b'])),
                   dict(groups=np.array([0,2,1,0],np.int32),group_names=np.array(['a','b'])),
                   dict(groups=np.array([0,1,1,0],float),group_names=np.array(['a','b'])),
                   dict(groups=np.array([0,1,1,0],np.int32)),
                   dict(group_names=np.array(['a','b'])),
                   dict(groups=np.array([0,0,0,0],np.int32),group_names=np.array(['a','a'])),
                   dict(groups=np.array([0,0,0,0],np.int32),group_names=np.array(['../x']))]
            for extra in cases:
                np.savez(Path(root)/'portrait.npz',vertices=self.vertices,faces=self.faces,**extra)
                with self.subTest(extra=list(extra)),self.assertRaises(ValueError):
                    load_asset(root,'portrait')

    def test_asset_paths_and_invalid_placement_are_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            self.save(root)
            for name in ['../portrait','/portrait','portrait/other','']:
                with self.subTest(name=name),self.assertRaises(ValueError):load_asset(root,name)
            for values in [dict(height=0),dict(height=1e300),dict(base=float('inf')),dict(at=[float('nan'),0]),
                           dict(at=[0,0,0]),dict(turn=float('nan')),dict(facing='up')]:
                entry=dict(asset='portrait',at=[0,0],height=600);entry.update(values)
                with self.subTest(values=values),self.assertRaises(ValueError):
                    library_mesh(Surface(),entry,0,lambda m:m,root)
