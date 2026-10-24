"""Authored cloth charts survive placement without changing legacy OBJ output."""
from pathlib import Path
import hashlib
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from room3d_handmade import Mesh
from room3d_mesh_assets import library_mesh, load_asset


class AuthoredUvTests(unittest.TestCase):
    vertices = np.array([[0,0,0],[2,0,0],[0,3,0],[0,0,1]], float)
    faces = np.array([[0,2,1],[0,1,3],[0,3,2],[1,2,3]], np.int32)
    uv = np.arange(24).reshape(4,3,2) / 7

    def save(self, folder, **extra):
        data = dict(vertices=self.vertices, faces=self.faces, groups=[0,1,0,1],
                    group_names=['sheet','blanket'], face_uv=self.uv)
        data.update(extra)
        if data['face_uv'] is None:
            del data['face_uv']
        np.savez(Path(folder) / 'fixture.npz', **data)

    def mesh(self, leaf=False):
        blanket = dict(kd=(1,1,1), static_light=.5, tile=(10,10), sampler='linear_wrap')
        if leaf:
            blanket['leaf'] = ((0,0,0),(1,0,0),(0,0,1),100,100)
        return Mesh('fixture', {'sheet': {'kd': (1,1,1)}, 'blanket': blanket},
                    lambda p,n: (.7,.8,.9))

    def entry(self, **extra):
        return dict(asset='fixture', at=[5131,7587], height=530, base=-420,
                    material='sheet', materials={'blanket':'blanket'}, **extra)

    def test_default_bytes_match_pre_change_canonical_export(self):
        with tempfile.TemporaryDirectory() as folder:
            self.save(folder)
            mesh = self.mesh()
            library_mesh(mesh, self.entry(), 0, lambda x:x, folder)
            # Captured from canonical 18cc968 before implementing authored UVs.
            self.assertEqual(hashlib.sha256('\n'.join(mesh.lines).encode()).hexdigest(),
                             '6ec0b211589fc588c79e243c6e1e2e3d11138ee28388e899942a545593b83f20')
            self.assertEqual(len(load_asset(folder, 'fixture')), 4)
            self.save(folder, face_uv=np.array(['ignored without opt-in']))
            unchanged = self.mesh()
            library_mesh(unchanged, self.entry(), 0, lambda x:x, folder)
            self.assertEqual(mesh.lines, unchanged.lines)

    def test_selected_corners_follow_y_reflection_and_other_groups_keep_mapping(self):
        with tempfile.TemporaryDirectory() as folder:
            self.save(folder)
            for leaf in (False, True):
                before, after = self.mesh(leaf), self.mesh(leaf)
                library_mesh(before, self.entry(), 0, lambda x:x, folder)
                library_mesh(after, self.entry(authored_uv_groups=['blanket']), 0, lambda x:x, folder)
                self.assertEqual([l for l in before.lines if not l.startswith('vt ')],
                                 [l for l in after.lines if not l.startswith('vt ')])
                old_uv = [l for l in before.lines if l.startswith('vt ')]
                new_uv = [l for l in after.lines if l.startswith('vt ')]
                self.assertEqual(old_uv[:3], new_uv[:3])
                self.assertEqual(old_uv[6:9], new_uv[6:9])
                for face in (1,3):
                    actual = np.array([[float(v) for v in line.split()[1:]]
                                       for line in new_uv[face*3:face*3+3]])
                    np.testing.assert_allclose(actual, self.uv[face][[0,2,1]], atol=5.01e-5)

    def test_invalid_opt_in_is_transactional(self):
        with tempfile.TemporaryDirectory() as folder:
            for groups in ([], True, ['missing'], ['blanket','blanket'], [['blanket']], ['blanket']*33):
                self.save(folder)
                output = self.mesh(); before = output.__dict__.copy()
                with self.assertRaises(ValueError):
                    library_mesh(output, self.entry(authored_uv_groups=groups), 0, lambda x:x, folder)
                self.assertEqual(output.__dict__, before)
            for uv in (None, np.zeros((1,3,2)), np.full((4,3,2),np.nan),
                       np.full((4,3,2),np.inf), np.full((4,3,2),65537),
                       np.full((4,3,2),-2147483648,dtype=np.int32),
                       np.full((4,3,2),'bad'), np.zeros((4,3,2),complex)):
                self.save(folder, face_uv=uv)
                output = self.mesh(); before = output.lines[:]
                with self.assertRaises(ValueError):
                    library_mesh(output, self.entry(authored_uv_groups=['blanket']), 0, lambda x:x, folder)
                self.assertEqual(output.lines, before)
                self.assertEqual(output.vertex_count, 0)
                self.assertEqual(output._vertex_precision, 0)

    def test_polygon_flip_keeps_uvs_paired_with_vertices(self):
        mesh = self.mesh()
        mesh.poly([(0,0,0),(2,0,0),(0,2,0)], 'sheet', flip=True,
                  authored_uvs=[(2,3),(4,5),(6,7)])
        self.assertEqual([l for l in mesh.lines if l.startswith('vt ')],
                         ['vt 6.0000 7.0000','vt 4.0000 5.0000','vt 2.0000 3.0000'])

if __name__ == '__main__':
    unittest.main()
