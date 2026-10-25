"""The lip-sync jaw of tools/sculpt_chris.py on synthetic faces (no game
assets): weights and hinge, the lips told apart along the surface, the
mouth lining, and the dark texel that paints it."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import sculpt_chris as sc  # noqa: E402

# fitted frame: y up, z forward; face height (eyes to chin) 120
LM = {k: np.array(v, float) for k, v in dict(
    eyeR=(-50, 100, 90), eyeL=(50, 100, 90), nose=(0, 60, 120), mouthR=(-25, 20, 100), mouthL=(25, 20, 100),
    mouth=(0, 20, 105), chin=(0, -20, 98), earR=(-110, 90, -40), earL=(110, 90, -40)).items()}


def slit_plate():
    """A plate at z=105 from y=-30 to 60, 2-unit grid, slit along y=20 for
    |x| < 20 (the faces below take copies of the slit's vertices)."""
    xs, ys = np.arange(-30, 31, 2.0), np.arange(-30, 61, 2.0)
    V = np.array([(x, y, 105.0) for y in ys for x in xs])
    nx = len(xs)
    F = []
    for j in range(len(ys) - 1):
        for i in range(nx - 1):
            a, b, c, d = j * nx + i, j * nx + i + 1, (j + 1) * nx + i, (j + 1) * nx + i + 1
            F += [(a, b, d), (a, d, c)]
    F = np.array(F)
    row = int(np.flatnonzero(ys == 20.0)[0])
    slit = [row * nx + i for i in range(nx) if abs(xs[i]) < 20]
    copies = {v: len(V) + k for k, v in enumerate(slit)}
    V = np.vstack([V, V[slit]])
    below = V[F].mean(1)[:, 1] < 20
    F[below] = np.vectorize(lambda v: copies.get(v, v))(F[below])
    return V, F, slit, [copies[v] for v in slit]


class JawWeights(unittest.TestCase):
    def test_chin_follows_the_jaw_and_the_rest_of_the_head_stays(self):
        P = np.array([LM["chin"], (0, 40, 110), (0, 90, 95), (100, 60, -40), (0, -80, 60), (0, -5, 100)])
        w, pivot = sc.jaw_rig(P, LM)
        np.testing.assert_allclose(w, [1, 0, 0, 0, 0, 1], atol=1e-9)
        # the hinge: in front of the ears, a little below them, on the midline
        self.assertEqual(pivot[0], 0.0)
        self.assertAlmostEqual(pivot[1], 90 - 0.15 * 110)
        self.assertAlmostEqual(pivot[2], -40 + 0.12 * 145)

    def test_the_border_climbs_from_the_lips_towards_the_hinge(self):
        # at the cheek (halfway back) the jaw starts higher than at the lips,
        # and the weight changes over a wider band there
        ys_lips, ys_cheek = np.arange(10, 30, 0.5), np.arange(10, 60, 0.5)
        lips = sc.jaw_rig(np.array([(0, y, 105.0) for y in ys_lips]), LM)[0]
        cheek = sc.jaw_rig(np.array([(70, y, 32.0) for y in ys_cheek]), LM)[0]
        partial = (lips > 0.05) & (lips < 0.95), (cheek > 0.05) & (cheek < 0.95)
        self.assertLess(np.count_nonzero(partial[0]), np.count_nonzero(partial[1]))
        half_lips = ys_lips[np.argmin(np.abs(lips - 0.5))]
        half_cheek = ys_cheek[np.argmin(np.abs(cheek - 0.5))]
        self.assertGreater(half_cheek, half_lips + 5)

    def test_the_lips_part_along_the_surface(self):
        V, F, upper, lower = slit_plate()
        w, _ = sc.jaw_rig(V, LM, F, len(V))
        mid = [k for k, v in enumerate(upper) if abs(V[v, 0]) < 12]
        # the slit's two sides share their position but not their side
        np.testing.assert_allclose(V[[upper[k] for k in mid]], V[[lower[k] for k in mid]])
        self.assertTrue(np.all(w[[upper[k] for k in mid]] < 0.05))
        self.assertTrue(np.all(w[[lower[k] for k in mid]] > 0.95))
        # by height alone both would be halfway
        h, _ = sc.jaw_rig(V, LM)
        self.assertTrue(np.all(np.abs(h[[upper[k] for k in mid]] - 0.5) < 0.2))


class MouthLining(unittest.TestCase):
    def test_lining_faces_back_behind_the_lips_between_the_corners(self):
        V = np.array([(0, 20, 100), (0, 20, 100), (24, 20, 100), (0, 20, 110), (0, 40, 100)], float)
        N = np.array([(0, 0, -1), (0, 0, 1), (0, 0, -1), (0, 0, -1), (0, 0, -1)], float)
        np.testing.assert_array_equal(sc.mouth_interior(V, N, LM), [True, False, False, False, False])

    def test_darkest_warm_texel_not_the_black_one(self):
        rows, H = 2, 256
        tex = np.full((H, rows * H, 4), 0.6, np.float32)
        page = slice(H, 2 * H)                                  # row 1
        yy, xx = np.mgrid[0:H, 0:H]
        red = (np.hypot(xx - 0.3 * H, yy - 0.6 * H) < 20)
        black = (np.hypot(xx - 0.7 * H, yy - 0.2 * H) < 20)
        tex[:, page][red] = (0.25, 0.05, 0.05, 1)
        tex[:, page][black] = (0.02, 0.02, 0.03, 1)
        uv = np.array([[[0, 0], [1, 0], [0, 1]], [[1, 0], [1, 1], [0, 1]]], float)
        q = sc.darkest_face_uv(tex, rows, 1, uv)
        self.assertLess(np.hypot(q[0] - 0.3, q[1] - 0.6), 20 / H)
        # a pale face: its only warm paint is light pink lips - the black wins
        tex[:, page][red] = (0.85, 0.55, 0.6, 1)
        q = sc.darkest_face_uv(tex, rows, 1, uv)
        self.assertLess(np.hypot(q[0] - 0.7, q[1] - 0.2), 20 / H)


if __name__ == "__main__":
    unittest.main()
