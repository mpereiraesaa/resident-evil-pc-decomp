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
