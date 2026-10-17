"""Art-measured turned objects are closed and move with inherited storeys."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from tests.test_room3d_quality_tools import build, ASSETS, Builder, load_reading
from room3d_audit import read_marked, weld, edges_of


class LatheObjectTests(unittest.TestCase):
    OBJECT = ('[[object]]\nkind = "lathe"\nat = [4000,5000]\nmaterial = "wood"\n'
              'profile = [[70,-500],[160,-600],[300,-900],[320,-1000]]\n')

    def test_profile_emits_a_capped_round_solid(self):
        _, mesh = build(self.OBJECT)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.obj"
            path.write_text("\n".join(mesh.lines))
            vertices, faces, labels, _, _ = read_marked(path)
            representative = weld(vertices)
            edges = {}
            for f, label in zip(faces, labels):
                if label != "object.0":
                    continue
                for a, b in edges_of(f):
                    key = tuple(sorted((representative[a], representative[b])))
                    if key[0] != key[1]:
                        edges[key] = edges.get(key, 0) + 1
            self.assertTrue(edges)
            self.assertTrue(all(count == 2 for count in edges.values()))
            body = vertices[np.abs(vertices[:, 1] + 900) < .01]
            self.assertGreaterEqual(len(np.unique(np.round(body[:, [0, 2]], 2), axis=0)), 24)

    def test_invalid_profiles_and_faceted_segmentation_are_rejected(self):
        for value in ('[[0,-500],[0,-1000]]', '[[-10,-500],[100,-1000]]',
                      '[[100,-1000],[200,-500]]', '[[100,-500]]', '[[100,nan],[200,-900]]'):
            with self.subTest(profile=value), self.assertRaisesRegex(ValueError, "lathe needs"):
                build(self.OBJECT.replace('[[70,-500],[160,-600],[300,-900],[320,-1000]]', value))
        with self.assertRaisesRegex(ValueError, "16 segments"):
            build(self.OBJECT + 'segments = 8\n')

    def test_inheritance_moves_every_profile_ring(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ROOM4020.toml").write_text(
                'room = "ROOM4020"\nseed = 1\n[shell]\nfloor = 0\nceiling = -30000\n'
                'auto_ceiling = false\n[[zone]]\nbox = [1764,2250,7074,8136]\n' + self.OBJECT)
            (root / "ROOM4021.toml").write_text(
                'room = "ROOM4021"\nbase = { reading = "ROOM4020", y = 6800 }\n')
            reading = load_reading(root / "ROOM4021.toml")
            self.assertEqual(reading["object"][0]["profile"], [[70,6300],[160,6200],[300,5900],[320,5800]])
            builder = Builder(reading, ASSETS / "Stage4/ROOM4020.RDT")
            builder.build()  # validation also holds after a storey crosses Y=0


if __name__ == "__main__":
    unittest.main()
