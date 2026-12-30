"""A body narrowing in height (a chimney's hood): closed, and moved with an inherited storey."""

import tempfile
import unittest
from pathlib import Path

from tests.test_room3d_quality_tools import build, load_reading
from room3d_audit import edges_of, read_marked, weld


class TaperTests(unittest.TestCase):
    LEVELS = 'levels = [[-3000,4500,5200,5500,6000],[-2000,4000,5000,6000,6000]]\n'
    OBJECT = '[[object]]\nkind = "taper"\nmaterial = "stone"\n' + LEVELS

    def faces(self, text):
        _, mesh = build(text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mesh.obj"
            path.write_text("\n".join(mesh.lines))
            vertices, faces, labels, _, _ = read_marked(path)
        return vertices, [f for f, label in zip(faces, labels) if label == "object.0"]

    def test_is_a_closed_body_through_both_plans(self):
        vertices, faces = self.faces(self.OBJECT)
        same, edges = weld(vertices), {}
        for f in faces:
            for a, b in edges_of(f):
                key = tuple(sorted((same[a], same[b])))
                if key[0] != key[1]:
                    edges[key] = edges.get(key, 0) + 1
        self.assertTrue(edges)
        self.assertEqual(set(edges.values()), {2})
        corners = {tuple(round(float(v)) for v in vertices[i]) for f in faces for i in f}
        self.assertEqual(corners, {(x, -2000, z) for x in (4000, 6000) for z in (5000, 6000)} |
                         {(x, -3000, z) for x in (4500, 5500) for z in (5200, 6000)})

    def test_omits_the_side_on_the_wall(self):
        vertices, faces = self.faces(self.OBJECT + 'omit = ["north"]\n')
        self.assertTrue(faces)
        self.assertFalse([f for f in faces if all(abs(vertices[i][2] - 6000) < 1 for i in f)])

    def test_needs_two_full_levels(self):
        for levels in ("[[-2000,4000,5000,6000,6000]]", "[[-2000,4000,5000,6000,6000],[-3000,4500]]"):
            with self.subTest(levels=levels), self.assertRaisesRegex(ValueError, "taper needs"):
                build('[[object]]\nkind = "taper"\nmaterial = "stone"\nlevels = ' + levels + "\n")

    def test_moves_with_an_inherited_storey(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ROOM4020.toml").write_text(
                'room = "ROOM4020"\nseed = 1\n[shell]\nfloor = 0\nceiling = -30000\n' + self.OBJECT)
            (root / "ROOM4021.toml").write_text('room = "ROOM4021"\nbase = { reading = "ROOM4020", y = 6800 }\n')
            reading = load_reading(root / "ROOM4021.toml")
        self.assertEqual(reading["object"][0]["levels"], [[3800, 4500, 5200, 5500, 6000], [4800, 4000, 5000, 6000, 6000]])


if __name__ == "__main__":
    unittest.main()
