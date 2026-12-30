"""The rail of a flight: one straight piece on the nose line, however many
flights it is built of, that no tread cuts into."""

import unittest
from unittest import mock

import room3d_reading
from tests.test_room3d_quality_tools import build

FLIGHT = '''[[stair]]
x = [2000, 4000]
z = [{z0}, {z1}]
direction = "north"
base = {base}
top = {top}
steps = 5
tread_material = "wood"
rails = [{{ side = "west"{more} }}]
'''


def rails(text):
    calls = []
    with mock.patch.object(room3d_reading, "stair_rail",
                           lambda mesh, line, height, material, **kw: calls.append((line, height, kw))):
        build(text)
    return calls


class StairRailTests(unittest.TestCase):
    ONE = FLIGHT.format(z0=2000, z1=3500, base=0, top=-1000, more="")

    def test_runs_on_the_line_of_the_noses(self):
        (line, _, kw), = rails(self.ONE)
        slope = (line[-2][1] - line[0][1]) / (line[-2][2] - line[0][2])
        self.assertAlmostEqual(slope, -200 / 300)
        nose = [(2000 + 300 * i, -200 * (i + 1)) for i in range(5)]
        for z, y in nose[1:]:
            a, b = next((a, b) for a, b in zip(line, line[1:]) if a[2] <= z <= b[2])
            self.assertLessEqual(a[1] + (b[1] - a[1]) * (z - a[2]) / (b[2] - a[2]), y + 1e-6)
        self.assertEqual(kw["feet"], (0, -1000))
        self.assertEqual({p[0] for p in line}, {2060})

    def test_flights_that_run_on_share_one_rail(self):
        upper = FLIGHT.format(z0=3500, z1=5000, base=-1000, top=-2000, more="")
        for text in (self.ONE + upper, upper + self.ONE):
            (line, _, kw), = rails(text)
            self.assertEqual(kw["feet"], (0, -2000))
            self.assertLess(line[0][2], 2100)
            self.assertGreater(line[-1][2], 4900)
            self.assertEqual([p[2] for p in line], sorted(p[2] for p in line))

    def test_a_turn_or_another_side_starts_a_new_rail(self):
        upper = FLIGHT.format(z0=3500, z1=5000, base=-1000, top=-2000, more="")
        self.assertEqual(len(rails(self.ONE + upper.replace('"west"', '"east"'))), 2)
        self.assertEqual(len(rails(self.ONE + upper.replace("x = [2000, 4000]", "x = [4000, 6000]"))), 2)

    def test_ends_where_the_reading_says(self):
        (line, height, kw), = rails(FLIGHT.format(
            z0=2000, z1=3500, base=0, top=-1000,
            more=", foot = -100, head = 200, inset = 75, height = 1150, newels = [false, true]"))
        self.assertEqual((line[0][2], line[-1][2], line[0][0], height), (1900, 3300, 2075, 1150))
        self.assertEqual(kw["newels"], (False, True))

    def test_a_flight_with_its_own_board_gets_no_second_one(self):
        (_, _, kw), = rails(self.ONE.replace("steps = 5", "steps = 5\nstring = true\nstring_height = 260"))
        self.assertIsNone(kw["string"])
        self.assertAlmostEqual(kw["clear"], 60)
        (_, _, kw), = rails(self.ONE)
        self.assertAlmostEqual(kw["string"], 340)

    def test_nosing_and_rods_dress_every_step(self):
        _, plain = build(self.ONE)
        _, nosed = build(self.ONE.replace("steps = 5", "steps = 5\nnosing = 28"))
        _, rodded = build(self.ONE.replace("steps = 5", 'steps = 5\nrod = "wood"'))
        faces = lambda mesh: sum(line.startswith("f ") for line in mesh.lines)
        for dressed in (nosed, rodded):
            self.assertEqual((faces(dressed) - faces(plain)) % 5, 0)
            self.assertGreater(faces(dressed), faces(plain))


if __name__ == "__main__":
    unittest.main()
