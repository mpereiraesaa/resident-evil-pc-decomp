"""Foliage must remain finite, closed and visible from its reverse side."""
import sys
import unittest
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


if __name__ == '__main__':
    unittest.main()
