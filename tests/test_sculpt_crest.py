"""The dining room's niche must hold the emblem the game draws there."""
import sys
import tomllib
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import sculpt_crest as crest  # noqa: E402

# ROOM1050's items 0x1f and 0x20: position, and the model's extent about it.
EMBLEM_X, EMBLEM_DEPTH, EMBLEM_Z = 2320, 84, 8200


class Crest(unittest.TestCase):
    def setUp(self):
        reading = tomllib.loads((ROOT / "room3d/readings/ROOM1050.toml").read_text())
        self.entry, = [o for o in reading["object"] if o.get("asset") == crest.NAME]
        self.sculpt = crest.build().validate()
        self.vertices, self.faces, self.groups = self.sculpt.arrays()

    def test_reading_places_the_asset_at_scale_on_the_emblem(self):
        self.assertEqual(self.entry["base"], crest.FOOT_Y)
        self.assertEqual(self.entry["at"], [EMBLEM_X - crest.EMBLEM_BACK, EMBLEM_Z])
        self.assertEqual(self.entry["height"], np.ptp(self.vertices[:, 1]))
        self.assertEqual(self.vertices[:, 0].min(), -self.vertices[:, 0].max())
        self.assertEqual(self.vertices[:, 2].min(), 0)

    def test_the_emblem_clears_the_niche_and_stands_just_proud_of_the_wall(self):
        for (x, y), (nx, ny) in zip(crest.EMBLEM, crest.niche(crest.CLEARANCE)):
            above = crest.FOOT_Y - crest.EMBLEM_Y - y
            self.assertGreaterEqual(np.hypot(nx - x, ny - above), 10)
            self.assertLess(np.hypot(nx - x, ny - above), 2 * crest.CLEARANCE)
        front = crest.EMBLEM_BACK + EMBLEM_DEPTH
        self.assertTrue(0 < front - crest.FACE <= 10)
        back = self.vertices[self.faces[self.groups == self.sculpt.names.index("small")]]
        self.assertLess(back[..., 2].max(), crest.EMBLEM_BACK)

    def test_nothing_covers_the_emblem(self):
        """No shield, sword or scroll in front of the opening."""
        half = crest.EMBLEM[-1][0]
        low, high = (crest.FOOT_Y - crest.EMBLEM_Y - y for y in (366, -266))
        corners = self.vertices[self.faces[~np.isin(self.groups, [self.sculpt.names.index(n) for n in ("wall", "small")])]]
        centre = corners.mean(axis=1)
        inside = (abs(centre[:, 0]) < half) & (centre[:, 1] > low + 200) & (centre[:, 1] < high)
        self.assertFalse(inside.any())


if __name__ == "__main__":
    unittest.main()
