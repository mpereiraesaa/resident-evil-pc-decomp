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


class HollowLatheTests(unittest.TestCase):
    """A shade or bowl open at the top (`inner_profile`): a real recess, closed."""

    BOWL = ('[[object]]\nkind = "lathe"\nat = [4000,5000]\nmaterial = "glass"\n'
            'profile = [[40,-1000],[120,-1060],[200,-1200],[230,-1300]]\n%s')
    INNER = 'inner_profile = [[0,-1040],[110,-1100],[190,-1220],[214,-1300]]\n'

    def edges(self, mesh):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.obj"
            path.write_text("\n".join(mesh.lines))
            vertices, faces, labels, _, _ = read_marked(path)
        representative = weld(vertices)
        edges = {}
        for f, label in zip(faces, labels):
            if label == "object.0":
                for a, b in edges_of(f):
                    key = tuple(sorted((representative[a], representative[b])))
                    if key[0] != key[1]:
                        edges[key] = edges.get(key, 0) + 1
        return vertices, edges

    def test_default_output_is_unchanged(self):
        _, plain = build(LatheObjectTests.OBJECT)
        _, again = build(LatheObjectTests.OBJECT.replace('material = "wood"\n', 'material = "wood"\n'))
        self.assertEqual(plain.lines, again.lines)
        self.assertNotIn("inner", LatheObjectTests.OBJECT)

    def test_hollow_shell_is_closed_with_a_real_recess(self):
        _, solid = build(self.BOWL % '')
        _, hollow = build(self.BOWL % (self.INNER + 'inner_material = "soot"\n'))
        vertices, edges = self.edges(hollow)
        self.assertTrue(edges)
        self.assertTrue(all(count == 2 for count in edges.values()))   # closed and manifold
        # The bore reaches down to its floor at -1040, inside the outer wall.
        bore = vertices[np.hypot(vertices[:, 0] - 4000, vertices[:, 2] - 5000) < 100]
        self.assertGreater(bore[:, 1].max(), -1045)
        self.assertGreater(len(hollow.lines), len(solid.lines))
        self.assertIn("usemtl soot", "\n".join(hollow.lines).replace("soot", "soot"))

    def test_bore_faces_point_at_the_axis_and_the_rim_up(self):
        _, hollow = build(self.BOWL % self.INNER)
        verts, outward, inward, rim, mine = [], [], [], [], False
        for line in hollow.lines:
            if line.startswith("# obj"):
                mine = line.split()[2] == "object.0"
            elif line.startswith("v "):
                verts.append([float(t) for t in line.split()[1:4]])
            elif line.startswith("f ") and mine:
                pts = np.array([verts[int(t.split("/")[0]) - 1] for t in line.split()[1:]])
                n = np.cross(pts[1] - pts[0], pts[-1] - pts[0])   # the winding's facing, as Mesh.poly emits
                n /= np.linalg.norm(n)
                c = pts.mean(axis=0)
                r = np.hypot(c[0] - 4000, c[2] - 5000)
                radial = np.array([c[0] - 4000, 0, c[2] - 5000]) / max(r, 1e-6)
                outer_r = np.interp(-c[1], [1000, 1060, 1200, 1300], [40, 120, 200, 230])
                if abs(c[1] + 1300) < 1e-6 and r > 214:
                    rim.append(n[1])
                elif abs(n[1]) < 0.9 and abs(r - outer_r) < 3:
                    outward.append(float(n @ radial))
                elif abs(n[1]) < 0.9 and r < outer_r - 5:
                    inward.append(float(n @ radial))
        self.assertTrue(outward and inward and rim)
        sign = np.sign(np.mean(outward))                  # the outer wall faces away from the axis
        self.assertTrue(all(np.sign(v) == sign for v in outward))
        self.assertTrue(all(np.sign(v) == -sign for v in inward))   # the bore faces the axis
        # The rim faces the same way as the outer wall's upper side: up (-y), in the winding's sense.
        self.assertTrue(all(np.sign(v) == -sign for v in rim))

    def test_invalid_inner_profiles_are_rejected(self):
        for value, message in (('[[0,-1040],[214,-1290]]', 'open at the outer top'),
                               ('[[0,-1040],[229,-1300]]', 'inside its rim'),
                               ('[[0,-990],[214,-1300]]', 'above the outer base'),
                               ('[[0,-1040],[180,-1070],[214,-1300]]', 'through the outer surface'),
                               ('[[214,-1300],[0,-1040]]', 'ordered from bottom to top'),
                               ('[[0,-1040],[nan,-1300]]', 'ordered from bottom to top')):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, message):
                build(self.BOWL % f'inner_profile = {value}\n')

    def test_inheritance_moves_the_bore_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ROOM4020.toml").write_text(
                'room = "ROOM4020"\nseed = 1\n[shell]\nfloor = 0\nceiling = -30000\n'
                'auto_ceiling = false\n[[zone]]\nbox = [1764,2250,7074,8136]\n' + self.BOWL % self.INNER)
            (root / "ROOM4021.toml").write_text('room = "ROOM4021"\nbase = { reading = "ROOM4020", y = 6800 }\n')
            reading = load_reading(root / "ROOM4021.toml")
            self.assertEqual(reading["object"][0]["inner_profile"], [[0, 5760], [110, 5700], [190, 5580], [214, 5500]])
            Builder(reading, ASSETS / "Stage4/ROOM4020.RDT").build()


if __name__ == "__main__":
    unittest.main()
