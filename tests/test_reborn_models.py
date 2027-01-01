"""The .r1skin version 5 that tools/reborn_models.py writes: layout, and what packing costs."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
try:
    import numpy as np
    import reborn_models as reborn
except ImportError as missing:
    raise unittest.SkipTest(f"modelling packages not installed: {missing}")


def model(**change):
    v = np.zeros(3, reborn.V)
    v["p"] = [[1, 2, 3], [4, 5, 6.5], [-7, 8, 9]]
    v["n"] = [[0, 0, 1], [0, -1, 0], [.6, .8, 0]]
    v["uv"] = [[0, 0], [.5, .25], [1, 1]]
    v["w"] = [[1, 0, 0, 0], [.5, .5, 0, 0], [0, 1, 0, 0]]
    v["j"] = [[0, 1, 0, 0]] * 3
    for k, a in change.items():
        v[k] = a
    sub = dict(part=1, el=2, v=v, f=np.array([[0, 1, 2]]), mat=np.array([1, 2, 6]), tone=np.array([[1, .5, 2]] * 3))
    return dict(J=2, tab=0x194, bind=np.ones((2, 3, 4), "<f4"), virt=b"", K=0, subs=[sub])


class PackedSkin(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "x.r1skin"

    def test_layout(self):
        reborn.write(self.path, model())
        b = self.path.read_bytes()
        self.assertEqual(b[:8], b"R1SKIN05")
        self.assertEqual(struct.unpack_from("<4I", b, 8), (2, 0x194, 1, 0))
        self.assertEqual(struct.unpack_from("<4I", b, 24 + 96), (1, 2, 3, 1))
        self.assertEqual(reborn.V5.itemsize, 38)
        self.assertEqual(len(b), 24 + 96 + 16 + 3 * 38 + 6)

    def test_what_is_read_is_what_was_written(self):
        m = model()
        reborn.write(self.path, m)
        n = reborn.read(self.path)
        a, b = m["subs"][0], n["subs"][0]
        self.assertEqual((n["J"], n["tab"], b["part"], b["el"]), (2, 0x194, 1, 2))
        np.testing.assert_array_equal(a["v"]["p"], b["v"]["p"])
        np.testing.assert_array_equal(a["v"]["j"], b["v"]["j"])
        np.testing.assert_array_equal(a["f"], b["f"])
        np.testing.assert_array_equal(a["mat"], b["mat"])
        np.testing.assert_allclose(a["v"]["n"], b["v"]["n"], atol=2e-5)
        np.testing.assert_allclose(a["v"]["uv"], b["v"]["uv"], atol=4e-5)
        np.testing.assert_allclose(a["v"]["w"], b["v"]["w"], atol=.002)
        np.testing.assert_allclose(a["tone"], b["tone"], atol=4e-5)

    def test_a_place_outside_the_picture_range_is_refused(self):
        with self.assertRaises(AssertionError):
            reborn.write(self.path, model(uv=2.5))

    def test_a_strong_tone_is_held_at_the_largest(self):
        m = model()
        m["subs"][0]["tone"] = np.full((3, 3), 9.)
        reborn.write(self.path, m)
        self.assertAlmostEqual(float(reborn.read(self.path)["subs"][0]["tone"].max()), 65535 / 16384, places=6)


if __name__ == "__main__":
    unittest.main()
