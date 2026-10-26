"""The greenhouse's pointed oval leaves remain solid under every placement."""
from collections import Counter
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from room3d_botanical import _ivy_leaf, ivy_trail
from room3d_handmade import Mesh


class OvateLeafTests(unittest.TestCase):
    def mesh(self):
        m = Mesh('leaf', {'leaf': dict(static_light=1., tile=(2000., 2000.), sampler='linear_wrap')},
                 lambda p, n: (1., 1., 1.))
        m._vertex_precision = 5
        return m

    def geometry(self, mesh):
        vertices = np.array([list(map(float, line.split()[1:4])) for line in mesh.lines if line.startswith('v ')])
        faces = [[int(p.split('/')[0])-1 for p in line.split()[1:]]
                 for line in mesh.lines if line.startswith('f ')]
        edges = Counter()
        volume = 0.
        centre = vertices.mean(0)
        for face in faces:
            p = vertices[face] - centre
            for j in range(1, len(p)-1):
                self.assertGreater(np.linalg.norm(np.cross(p[j]-p[0], p[j+1]-p[0])), 1e-7)
                volume += np.dot(p[0], np.cross(p[j], p[j+1]))/6
            points = [tuple(v) for v in vertices[face]]
            for a, b in zip(points, points[1:]+points[:1]):
                edges[tuple(sorted((a, b)))] += 1
        self.assertEqual(set(edges.values()), {2})
        self.assertGreater(volume, 0.)
        return vertices

    def test_closed_outward_leaf_and_whole_texture_in_every_wall_plane(self):
        reference = None
        for normal in ([1,0,0],[-1,0,0],[0,0,1],[0,0,-1],[0,1,0],[0,-1,0]):
            n = np.array(normal, float)
            along = np.array([0.,1.,0.]) if not n[1] else np.array([0.,0.,1.])
            side = np.cross(along, n)
            for shift in (0, 6800):
                root = np.array([5600.,-4700.+shift,8000.])
                mesh = self.mesh()
                _ivy_leaf(mesh, root, along, side, n, 120., 43., 'leaf', 1.8, 'ovate')
                with self.subTest(normal=normal, shift=shift):
                    v = self.geometry(mesh)
                    self.assertEqual(mesh.triangles, 20)
                    uv = np.array([list(map(float, line.split()[1:])) for line in mesh.lines if line.startswith('vt ')])
                    self.assertTrue(np.isfinite(v).all())
                    self.assertGreaterEqual(uv.min(), 0.)
                    self.assertLessEqual(uv.max(), 1.)
                    self.assertIn((.5, 0.), map(tuple, uv))
                    self.assertIn((.5, 1.), map(tuple, uv))
                    if reference is not None:
                        np.testing.assert_array_equal(uv, reference)
                    self.assertNotIn('leaf', mesh.materials['leaf'])
                    reference = uv

    def test_invalid_shape_is_rejected_before_a_stem_is_written(self):
        mesh = self.mesh()
        with self.assertRaisesRegex(ValueError, 'leaf_shape'):
            ivy_trail(mesh, dict(points=[[0,0,0],[0,1000,0]], leaf_shape='unknown'), 0, lambda x: 'leaf')
        self.assertFalse(any(line.startswith('v ') for line in mesh.lines))

    def test_default_outline_remains_the_explicit_lobed_outline(self):
        entry = dict(points=[[5000,-4500,2000],[5100,-3000,2000],[4950,-1600,2000]], normal=[0,0,1])
        a, b = self.mesh(), self.mesh()
        ivy_trail(a, entry, 0, lambda x: 'leaf')
        ivy_trail(b, dict(entry, leaf_shape='lobed'), 0, lambda x: 'leaf')
        self.assertEqual(a.lines, b.lines)

    def test_irregular_placement_is_repeatable_and_follows_storey_translation(self):
        entry = dict(points=[[5000,-4500,2000],[5100,-3000,2000],[4950,-1600,2000]],
                     normal=[0,0,1], leaf_shape='ovate', leaf_irregularity=.85,
                     material='leaf', stem_material='stem')
        a, repeat, shifted = self.mesh(), self.mesh(), self.mesh()
        for mesh in (a, repeat, shifted):
            mesh.materials['stem'] = dict(mesh.materials['leaf'])
        ivy_trail(a, entry, 0, lambda x: x)
        ivy_trail(repeat, entry, 0, lambda x: x)
        self.assertEqual(a.lines, repeat.lines)
        moved = dict(entry, points=[[x,y+6800,z] for x,y,z in entry['points']])
        ivy_trail(shifted, moved, 0, lambda x: x)
        self.assertEqual(a.triangles, shifted.triangles)
        def values(mesh, prefix):
            return np.array([list(map(float,l.split()[1:])) for l in mesh.lines if l.startswith(prefix)])
        before, after = values(a, 'v '), values(shifted, 'v ')
        np.testing.assert_allclose(before[:,:3] + [0,6800,0], after[:,:3], atol=1e-5, rtol=0)
        def leaf_uvs(mesh):
            coordinates, used, material = [], [], None
            for line in mesh.lines:
                words = line.split()
                if not words:
                    continue
                if words[0] == 'vt':
                    coordinates.append(list(map(float, words[1:])))
                elif words[0] == 'usemtl':
                    material = words[1]
                elif words[0] == 'f' and material == 'leaf':
                    used.extend(coordinates[int(ref.split('/')[1])-1] for ref in words[1:])
            return np.array(used)
        # Stem UVs are intentionally world-tiled; the whole-leaf frame is local.
        self.assertGreater(len(leaf_uvs(a)), 0)
        np.testing.assert_allclose(leaf_uvs(a), leaf_uvs(shifted), atol=1e-6, rtol=0)
        self.assertNotIn('leaf', a.materials['leaf'])

    def test_invalid_irregularity_is_rejected_before_geometry(self):
        for value in (-.1, 1.1, float('nan'), float('inf')):
            mesh = self.mesh()
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'leaf_irregularity'):
                ivy_trail(mesh, dict(points=[[0,0,0],[0,1000,0]], leaf_irregularity=value),
                          0, lambda x: 'leaf')
            self.assertFalse(any(l.startswith('v ') for l in mesh.lines))


if __name__ == '__main__':
    unittest.main()
