"""Foliage must remain finite, closed and visible from its reverse side."""
import sys
import unittest
import tempfile
from unittest.mock import patch
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from room3d_botanical import sword_plant, ivy_trail


class Surface:
    def __init__(self):
        self.faces = []
        self.phase = (0., 0., 0.)
        self._vertex_precision = 0

    def poly(self, points, material):
        self.faces.append(np.asarray(points, float))

    def poly_away(self, points, material, inside):
        self.poly(points, material)


class BotanicalTests(unittest.TestCase):
    def assert_closed(self, mesh):
        edges = Counter()
        for face in mesh.faces:
            self.assertTrue(np.isfinite(face).all())
            self.assertGreaterEqual(len(face), 3)
            area = sum(np.linalg.norm(np.cross(face[j]-face[0], face[j+1]-face[0]))
                       for j in range(1, len(face)-1))
            self.assertGreater(area, 1e-6)
            points = [tuple(np.round(v, 5)) for v in face]
            for a, b in zip(points, points[1:]+points[:1]):
                self.assertNotEqual(a, b)
                edges[tuple(sorted((a,b)))] += 1
        self.assertTrue(edges)
        self.assertEqual(set(edges.values()), {2}, 'each leaf and stem must have a closed boundary')

    def test_sword_leaves_root_in_soil_without_pot(self):
        mesh = Surface()
        sword_plant(mesh, dict(at=[7000,5000], base=-620, height=2000, leaves=7), 0, lambda x:x)
        self.assert_closed(mesh)
        vertices = np.vstack(mesh.faces)
        self.assertAlmostEqual(vertices[:,1].max(), -620)
        self.assertLess(vertices[:,1].min(), -2500)
        self.assertGreater(np.ptp(vertices[:,0]), 300)
        self.assertGreater(np.ptp(vertices[:,2]), 300)

    def test_every_supported_leaf_count_keeps_a_range_of_leaf_heights(self):
        for count in range(3,25):
            with self.subTest(leaves=count), patch('room3d_botanical._blade') as blade:
                sword_plant(Surface(), dict(at=[0,0],height=2000,leaves=count), 0, lambda x:x)
                heights=[-min(p[1] for p in call.args[1]) for call in blade.call_args_list]
                self.assertEqual(len(heights),count)
                self.assertGreater(max(heights)-min(heights),400)
                self.assertGreaterEqual(max(heights),1900)

    def test_ivy_wall_and_ceiling_have_closed_lobed_leaves(self):
        for points, normal in [([[0,0,0],[30,700,40],[0,1600,90]], [1,0,0]),
                               ([[0,0,0],[700,0,30],[1600,0,0]], [0,1,0])]:
            with self.subTest(normal=normal):
                mesh=Surface()
                ivy_trail(mesh, dict(points=points,normal=normal), 0, lambda x:x)
                self.assert_closed(mesh)
                self.assertGreater(len(mesh.faces), 200)

    def test_rejects_collapsed_or_invalid_authored_geometry(self):
        for values in [dict(at=[0,0],leaves=2), dict(at=[float('nan'),0]),
                       dict(at=[0,0],height=-1), dict(at=[0,0],thickness=0)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                sword_plant(Surface(), values, 0, lambda x:x)
        for values in [dict(points=[[0,0,0],[0,0,0]]),
                       dict(points=[[0,0,0],[0,900,0]],normal=[0,0,0]),
                       dict(points=[[0,0,0],[900,0,0]],normal=[1,0,0])]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                ivy_trail(Surface(), values, 0, lambda x:x)


class BotanicalReadingTests(unittest.TestCase):
    def test_inherited_foliage_translates_without_changing_shape(self):
        from room3d_reading import Builder, load_reading
        root=Path(__file__).resolve().parents[1]
        assets=next((p/'assets/USA' for p in (root,*root.parents) if (p/'assets/USA/Stage1').is_dir()), None)
        if assets is None:
            self.skipTest('original RDT assets unavailable')
        text = '''room = "ROOMBASE"
[shell]
floor = 0
[[zone]]
box = [0,0,3000,3000]
[[object]]
kind = "plant"
style = "sword"
at = [1200,1400]
base = -300
height = 1600
[[object]]
kind = "plant"
style = "ivy"
points = [[2000,-2500,400],[2010,-1500,450],[2000,-500,400]]
normal = [1,0,0]
'''
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/'ROOMBASE.toml';base.write_text(text)
            upper=Path(d)/'ROOMUPPER.toml';upper.write_text('room="ROOMUPPER"\nbase={reading="ROOMBASE",y=6800}\n')
            meshes=[]
            for path in [base,upper]:
                b=Builder(load_reading(path), assets/'Stage1/ROOM10C0.RDT')
                b.objects()
                vertices=np.array([[float(v) for v in line.split()[1:4]] for line in b.mesh.lines if line.startswith('v ')])
                self.assertGreater(len(vertices),1000)
                meshes.append(vertices)
            np.testing.assert_allclose(meshes[1]-meshes[0], np.broadcast_to([0,6800,0],meshes[0].shape),atol=.001)

    def test_room_widening_moves_ivy_support_path(self):
        from room3d_reading import _stretch_reading
        reading=dict(stretch_x=[[1000,500]], object=[dict(kind='plant',style='ivy',points=[[200,-1200,100],[2000,-1000,200]])])
        result=_stretch_reading(reading)
        self.assertEqual(result['object'][0]['points'],[[200,-1200,100],[2500,-1000,200]])


if __name__ == '__main__':
    unittest.main()
