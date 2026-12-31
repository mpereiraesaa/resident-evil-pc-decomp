"""The shared models of common furniture (tools/room3d_props.py), sculpture and
the tones that make repeated things differ."""
import re
import sys
import tomllib
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import room3d_props as props  # noqa: E402
import room3d_reading as reading  # noqa: E402
import room3d_relief as relief  # noqa: E402
from room3d_handmade import Mesh  # noqa: E402
from room3d_sculpt import wrapped_uvs  # noqa: E402


class Materials(dict):
    def __missing__(self, name):
        self[name] = {"kd": (1, 1, 1), "map": name + ".png", "tile": (600, 600)}
        return self[name]


def built(build, o, floor=0):
    """(corner points, material names) of a prop on a floor."""
    materials = Materials()
    mesh = Mesh("t", materials, lambda p, n: (1, 1, 1))
    build(mesh, o, floor, lambda name: (materials[name], name)[1])
    points = np.array([[float(v) for v in line.split()[1:4]] for line in mesh.lines if line.startswith("v ")])
    return points, {line.split()[1] for line in mesh.lines if line.startswith("usemtl ")}, mesh


CRATE = {"kind": "box", "style": "crate", "box": [0, 0, 1000, 800], "top": -900, "material": "crate"}
CARTON = {"kind": "box", "style": "carton", "box": [0, 0, 500, 400], "top": -400, "material": "card"}


class Props(unittest.TestCase):
    def test_a_crate_fills_its_box_and_no_more(self):
        points, _, _ = built(props.crate, CRATE)
        low, high = points.min(0), points.max(0)
        self.assertGreaterEqual(low[0], -60)
        self.assertLessEqual(high[0], 1060)
        self.assertAlmostEqual(high[1], 0, delta=1)
        self.assertAlmostEqual(low[1], -900, delta=60)

    def test_a_carton_has_tape(self):
        _, materials, _ = built(props.carton, dict(CARTON, tape="tape"))
        self.assertIn("tape", materials)

    def test_a_turned_box_turns_about_its_middle(self):
        straight, _, _ = built(props.carton, CARTON)

        def turned(mesh, o, floor, use):
            mesh.turned = (250, 200, np.pi / 2)
            props.carton(mesh, o, floor, use)
        points, _, _ = built(turned, CARTON)
        size, was = np.ptp(points, axis=0), np.ptp(straight, axis=0)
        self.assertAlmostEqual(size[0], was[2], delta=1)
        self.assertAlmostEqual(size[2], was[0], delta=1)
        np.testing.assert_allclose((points.max(0) + points.min(0))[[0, 2]] / 2,
                                   (straight.max(0) + straight.min(0))[[0, 2]] / 2, atol=1)


class Tones(unittest.TestCase):
    def test_the_game_has_every_tone_the_tools_hand_out(self):
        source = (ROOT / "src/game/Room3D.cpp").read_text(encoding="utf-8")
        table = re.search(r"const Tone kTones\[\] = \{(.*?)\};", source, re.S).group(1)
        self.assertEqual(len(re.findall(r"\{[^{}]+\}", table)), reading.TONES + 1)
        self.assertEqual(sorted(reading.DEALT_TONES), list(range(1, reading.TONES + 1)))
        self.assertTrue(set(relief.STONE_TONES) <= set(range(reading.TONES + 1)))

    def test_the_return_visit_has_the_same_suits(self):
        def suits(room):
            objects = tomllib.loads((ROOT / f"room3d/readings/{room}.toml").read_text(encoding="utf-8"))["object"]
            return [(o["at"], o["tone"], o["height"], o["turn"]) for o in objects if "plate-armour" in o.get("asset", "")]
        first = suits("ROOM2050")
        self.assertEqual(len(first), 16)
        self.assertEqual(first, suits("ROOM7050"))
        self.assertGreaterEqual(len({tone for _, tone, _, _ in first}), 5)


class Wrapped(unittest.TestCase):
    def test_no_seam_round_a_limb(self):
        """Neighbouring faces of a tube agree on the picture where they meet."""
        n, rows = 16, 5
        ring = np.linspace(0, 2 * np.pi, n, endpoint=False)
        V = np.array([(80 * np.sin(a), -200.0 * r, 80 * np.cos(a)) for r in range(rows) for a in ring])
        F = [t for r in range(rows - 1) for i in range(n) for t in
             ((r * n + i, r * n + (i + 1) % n, r * n + n + i), (r * n + (i + 1) % n, r * n + n + (i + 1) % n, r * n + n + i))]
        F = np.array(F)
        uv = wrapped_uvs(V, F, [("tube", "steel", 0, len(F))], 2400.0)
        seen = {}
        for face, corners in zip(F, uv):
            for v, c in zip(face, corners):
                seen.setdefault(int(v), []).append(c)
        self.assertLess(max(np.ptp(c, axis=0).max() for c in seen.values()), 1e-6)


class Rubble(unittest.TestCase):
    def test_stones_lie_at_the_wall_and_out_of_the_way(self):
        walls = [{"points": [(x, 0, 0), (x + 500, 0, 0), (x + 500, -900, 0), (x, -900, 0)], "normal": (0, 0, 1)}
                 for x in range(0, 20000, 500)]
        found = relief.rubble(walls, np.zeros((0, 3)), 0.9, 0.0, 5)
        self.assertGreater(len(found), 50)
        points = np.concatenate([p for p, _, _ in found])
        self.assertLess(points[:, 2].max(), 1000)
        self.assertGreater(len({tone for _, _, tone in found}), 2)
        door = np.array([[x, 0.0, 0.0] for x in range(0, 20000, 100)])
        self.assertEqual(relief.rubble(walls, door, 0.9, 0.0, 5), [])


if __name__ == "__main__":
    unittest.main()
