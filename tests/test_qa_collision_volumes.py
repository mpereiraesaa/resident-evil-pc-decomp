"""A floor flag volume must not hide reachable room space from QA walks."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import qa_plan


def boundary(index, kind, bounds=(-1000, -1000, 1000, 1000), flags=0):
    x0, z0, x1, z1 = bounds
    return dict(index=index, type=kind, flags=flags, xmin=x0, zmin=z0, xmax=x1, zmax=z1)


class QaCollisionVolumeTests(unittest.TestCase):
    def test_only_flag_handlers_are_excluded_and_shape_uses_its_low_byte(self):
        records = [boundary(0, 4), boundary(1, 0x1204), boundary(2, 1, flags=768),
                   boundary(3, 3), boundary(4, 5, flags=512)]
        with patch.object(qa_plan, "survey", return_value={"boundaries": records}):
            collision = qa_plan.boxes("dummy.rdt")
        self.assertEqual([b[4] for b in collision], [2, 3, 4])
        self.assertFalse(qa_plan.segment_clear((-2000, 0), (2000, 0), collision, 0))

    def test_walk_visits_the_flag_volume_and_still_routes_around_a_solid(self):
        floor = np.array([[[-4000, 0, -4000], [4000, 0, -4000], [4000, 0, 4000]],
                          [[-4000, 0, -4000], [4000, 0, 4000], [-4000, 0, 4000]]], float)
        records = [boundary(0, 4, (-3500, -3500, 3500, 3500)),
                   boundary(1, 1, (-300, -300, 300, 300), 768)]
        with patch.object(qa_plan, "survey", return_value={"boundaries": records}), \
             patch.object(qa_plan, "load_mesh", return_value=(floor, np.array(["floor", "floor"]),
                                                              np.array(["wood", "wood"]))):
            points, _, collision, route = qa_plan.plan("mesh.obj", "dummy.rdt", (-3000, -3000), 1500)
        self.assertTrue(any(abs(x) < 3000 and abs(z) < 3000 for x, z in points))
        self.assertTrue(route)
        self.assertEqual(len(collision), 1)
        self.assertTrue(all(not qa_plan.in_box(x, z, collision[0], qa_plan.CLEARANCE) for x, z in points))


if __name__ == "__main__":
    unittest.main()
