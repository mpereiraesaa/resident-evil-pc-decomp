"""Uneven rock (tools/room3d_relief.py) and changing the light of installed rooms."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import room3d_relief as relief  # noqa: E402
import room_light  # noqa: E402


def face(points, normal, material="rock"):
    return {"points": points, "uvs": [(0, 0), (1, 0), (1, 1), (0, 1)], "material": material, "normal": normal, "group": "walls"}


# Two walls that meet at x 4000 and the ceiling over them: the walls at z 0 and x 4000.
WALL = face([(0, 0, 0), (4000, 0, 0), (4000, -4000, 0), (0, -4000, 0)], (0, 0, 1))
SIDE = face([(4000, 0, 0), (4000, 0, 4000), (4000, -4000, 4000), (4000, -4000, 0)], (-1, 0, 0))
CEILING = face([(0, -4000, 0), (4000, -4000, 0), (4000, -4000, 4000), (0, -4000, 4000)], (0, 1, 0))
OPTIONS = {**relief.DEFAULTS, "materials": ["rock"]}


def cut(others=np.zeros((0, 3)), faces=(WALL, SIDE, CEILING)):
    return relief.displaced(list(faces), others, OPTIONS, {}, 0, 7)


class Relief(unittest.TestCase):
    def test_neighbours_stay_joined(self):
        """Every edge inside the rock is shared by two faces: no cracks."""
        edges = {}
        for _, points, _ in cut():
            p = [tuple(np.round(q, 2)) for q in points]
            for a, b in zip(p, p[1:] + p[:1]):
                edges[frozenset((a, b))] = edges.get(frozenset((a, b)), 0) + 1
        self.assertLessEqual(max(edges.values()), 2)
        rows = round(4000 / (4000 / np.ceil(4000 / OPTIONS["step"])))
        self.assertEqual(sum(n == 1 for n in edges.values()), 6 * rows)      # only the outline is open

    def test_rock_keeps_out_of_the_walked_space(self):
        z = np.array([q[2] for f, points, _ in cut() if f is WALL for q in points if -2400 < q[1] < -500 and q[0] < 2000])
        self.assertGreater(np.ptp(z), 80)                       # it is uneven
        self.assertLessEqual(z.max(), relief.INWARD + 0.01)
        self.assertGreaterEqual(z.min(), -OPTIONS["hollow"] - OPTIONS["stone"])

    def test_foot_meets_the_floor_inside_the_room(self):
        foot = [q for f, points, _ in cut() if f is WALL for q in points if q[1] > -1]
        self.assertTrue(foot)
        self.assertTrue(all(q[1] == 0 and q[2] > 0 for q in foot))

    def test_flat_beside_other_things(self):
        door = relief.points_on([[(1000, 0, 0), (2000, 0, 0), (2000, -3000, 0), (1000, -3000, 0)]])
        near = [q for f, points, _ in cut(door) if f is WALL for q in points if 1000 <= q[0] <= 2000 and q[1] >= -3000]
        self.assertTrue(near)
        self.assertTrue(all(abs(q[2]) < 0.01 for q in near))

    def test_settings_are_checked(self):
        self.assertIsNone(relief.settings({}))
        for bad in ({}, {"materials": ["rock"], "depth": 3}, {"materials": ["rock"], "step": 5},
                    {"materials": ["rock"], "arch": -1}):
            with self.assertRaises(ValueError):
                relief.settings({"relief": bad})

    def test_picture_wraps(self):
        heights = np.array([[0.0, 1.0], [0.0, 1.0]])
        uv = np.array([[0.25, 0.5], [0.75, 0.5], [1.25, 1.5]])
        np.testing.assert_allclose(relief.sample(heights, uv), [0, 1, 0])


class InstalledLight(unittest.TestCase):
    OLD = ("modern_lighting 1\nambient 0.1 0.1 0.1\nexposure 1\nfog 0 0 0 0 0\neffects 0 0\n"
           "light 10 20 30 5000 1 1 1 2 0 0 45 0\nlight 99 98 97 100 1 0 0 1 0 0 1 0\nlamp_gain 1.5\n")
    NEW = ("modern_lighting 1\nambient 0.2 0.3 0.4\nexposure 1.5\nfog 0 0 0 0 0\neffects 0 0\n"
           "light 1 2 3 6000 1 0.8 0.5 3 0 0 45 0\n")

    def test_takes_air_and_lamps_but_no_positions(self):
        lines = room_light.with_profile(self.OLD, self.NEW).splitlines()
        self.assertEqual(lines[1:3], ["ambient 0.2 0.3 0.4", "exposure 1.5"])
        self.assertEqual(lines[5], "light 10 20 30 6000 1 0.8 0.5 3 0 0 45 0")
        self.assertEqual(lines[6:], self.OLD.splitlines()[6:])      # the joined room's lamp, the gain

    def test_refuses_a_room_with_fewer_lamps(self):
        with self.assertRaises(ValueError):
            room_light.with_profile(self.NEW, self.OLD)


class Hanging(unittest.TestCase):
    """A tapestry in folds (room3d_furniture.hanging)."""

    class Mesh:
        def __init__(self):
            self.faces, self.tubes = [], []

        def poly_away(self, points, material, inside):
            self.faces.append((points, material))

        def tube(self, a, b, radius, material, segments=8):
            self.tubes.append((a, b, material))

        def sphere(self, *args, **options):
            pass

    def hang(self, out):
        import room3d_furniture
        mesh = self.Mesh()
        room3d_furniture.hanging(mesh, "west", 1000, out, 0, 3000, -2000, -4000, {"folds": 5, "fold_depth": 90, "rod": "iron"},
                                 "cloth", str)
        return mesh

    def test_waves_on_the_room_side_and_deepest_at_the_hem(self):
        for out in (1, -1):
            points = np.array([p for face, _ in self.hang(out).faces for p in face])
            off = (points[:, 0] - 1000) * out
            self.assertGreaterEqual(off.min(), 0)
            self.assertLessEqual(off.max(), 90)
            self.assertGreater(np.ptp(off[points[:, 1] == -2000]), 3 * np.ptp(off[points[:, 1] == -4000]))
            self.assertEqual((points[:, 2].min(), points[:, 2].max()), (0, 3000))

    def test_rod_is_longer_than_the_cloth(self):
        (a, b, material), = self.hang(1).tubes
        self.assertEqual((a[2], b[2], material), (-130, 3130, "iron"))


if __name__ == "__main__":
    unittest.main()
