"""The lip-sync rig of tools/sculpt_chris.py on synthetic faces (no game
assets): the jaw's weights and hinge, the lips told apart along the surface,
the mouth lining and the texel that paints it, the lips, the eyelids, the
packed joint weights, the throat's paint and the UV inset off the islands'
edges."""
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



class LipCorners(unittest.TestCase):
    def test_the_lips_follow_whole_and_the_cheeks_fade(self):
        P = np.array([LM["mouth"], LM["mouthL"], LM["mouthR"] + (0, 2, 0), (0, 60, 120), (80, 20, 60),
                      (12.5, 20, 104), (25, 20, 70), (40, 20, 100)])
        w = sc.lip_corner_weights(np.vstack([P, P[:1]]), LM, len(P))
        self.assertAlmostEqual(w[0], 1.0)                 # the middle of the mouth (a stretch leaves it)
        self.assertAlmostEqual(w[1], 1.0)                 # the corners
        self.assertGreater(w[2], 0.95)
        self.assertEqual(w[3], 0.0)                       # the nose
        self.assertEqual(w[4], 0.0)                       # far out on the cheek
        self.assertEqual(w[6], 0.0)                       # deep inside the head
        self.assertTrue(0.0 < w[7] < 1.0)                 # just past a corner
        self.assertEqual(w[8], 0.0)                       # an attachment (the teeth)


class FaceWeights(unittest.TestCase):
    def test_jaw_lips_and_lids_pack_into_four(self):
        jaw = np.array([0.0, 1.0, 1.0, 0.0, 0.5, 0.0])
        lip = np.array([0.0, 0.0, 1.0, 1.0, 0.5, 0.0])
        lid = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 1.0])
        joints = (1, 16, 15, 17, 18)                      # head, upper lips, jaw, lower lips, lids
        J, W = sc.face_weights(jaw, lip, lid, joints)
        self.assertEqual(J.shape, (6, 4))
        np.testing.assert_allclose(W.sum(1), 1.0)

        def weight(v, j):
            return float(W[v][J[v] == j].sum())
        self.assertEqual(weight(0, 1), 1.0)               # the scalp: the head
        self.assertEqual(weight(1, 15), 1.0)              # the chin: the jaw
        self.assertEqual(weight(2, 17), 1.0)              # the lower lip: on the jaw, with the lips
        self.assertEqual(weight(3, 16), 1.0)              # the upper lip
        for j in (1, 16, 15, 17):
            self.assertAlmostEqual(weight(4, j), 0.25)    # halfway on every count
        self.assertEqual(weight(5, 18), 1.0)              # an eyelid


def sphere(c, r, n=24):
    """A closed UV sphere (outward faces)."""
    V, F = [], []
    for i in range(n + 1):
        th = np.pi * i / n
        for k in range(n):
            ph = 2 * np.pi * k / n
            V.append(c + r * np.array([np.sin(th) * np.cos(ph), np.cos(th), np.sin(th) * np.sin(ph)]))
    for i in range(n):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            F += [(a, a + n, b), (b, a + n, b + n)]
    return np.array(V), np.array(F)


def plate_with_holes(holes, z=100.0, step=1.0):
    """A face plate (y up, z forward), x -80..80, y 60..140, with
    rectangular openings (x0, x1, y0, y1) the eyes show through."""
    xs, ys = np.arange(-80, 80 + step, step), np.arange(60, 140 + step, step)
    V = np.array([(x, y, z) for y in ys for x in xs])
    nx = len(xs)
    F = []
    for j in range(len(ys) - 1):
        for i in range(nx - 1):
            cx, cy = xs[i] + step / 2, ys[j] + step / 2
            if any(x0 < cx < x1 and y0 < cy < y1 for x0, x1, y0, y1 in holes):
                continue
            a, b, c, d = j * nx + i, j * nx + i + 1, (j + 1) * nx + i, (j + 1) * nx + i + 1
            F += [(a, b, d), (a, d, c)]
    return V, np.array(F)


class Eyelids(unittest.TestCase):
    def setUp(self):
        # openings 18 wide and 12 tall over eyeballs of radius 16, as on a face
        self.V, self.F = plate_with_holes([(-59, -41, 94, 106), (41, 59, 94, 106)])
        eyes = [sphere(np.array([s * 50.0, 100.0, 82.0]), 16.0) for s in (-1, 1)]
        self.eV = np.vstack([eyes[0][0], eyes[1][0]])
        self.eF = np.vstack([eyes[0][1], eyes[1][1] + len(eyes[0][0])])

    def test_shut_the_lid_covers_the_opening_outside_the_eyeball(self):
        lid = sc.eyelid(self.V, self.F, self.eV, self.eF, 1)
        self.assertAlmostEqual(lid["top"], 106.0, delta=0.5)
        self.assertAlmostEqual(lid["height"], 12.0, delta=1.0)
        r = np.linalg.norm(lid["shut"] - lid["c"], axis=1)
        np.testing.assert_allclose(r, 1.04 * 16.0, rtol=1e-3)         # just outside the eyeball
        # seen from the front, the shut lid spans the opening corner to corner
        self.assertLess(lid["shut"][:, 1].min(), 94.0)
        self.assertGreater(lid["shut"][:, 1].max(), 106.0)
        self.assertLess(lid["shut"][:, 0].min(), 41.5)
        self.assertGreater(lid["shut"][:, 0].max(), 58.5)
        # open, it is the shut lid turned up about the eyeball's centre by `turn`
        q = sc.proto.rotate_about(lid["V"][0], lid["c"], np.array([1.0, 0, 0]), lid["turn"])
        np.testing.assert_allclose(q, lid["shut"][0], atol=1e-6)
        middle = np.abs(lid["V"][:, 0] - 50.0) < 4.0
        self.assertGreater(lid["V"][middle, 1].min(), 106.0)            # tucked above the opening
        n = np.cross(lid["V"][lid["F"][:, 1]] - lid["V"][lid["F"][:, 0]], lid["V"][lid["F"][:, 2]] - lid["V"][lid["F"][:, 0]])
        self.assertTrue((((lid["V"][lid["F"]].mean(1) - lid["c"]) * n).sum(1) > 0).all())   # outward

    def test_no_opening_no_lid(self):
        V, F = plate_with_holes([])
        self.assertIsNone(sc.eyelid(V, F, self.eV, self.eF, 1))



class Throat(unittest.TestCase):
    def test_the_throat_below_the_chin_in_front_of_the_ears(self):
        P = np.array([(0, -60, 80), (0, LM["chin"][1] + 30, 100), (0, -60, -80), (40, -40, 0)], float)
        w = sc.neck_front_mask(P, LM)
        self.assertAlmostEqual(w[0], 1.0)                 # the throat
        self.assertEqual(w[1], 0.0)                       # the chin and above
        self.assertEqual(w[2], 0.0)                       # the nape, behind the ears
        self.assertAlmostEqual(w[3], 1.0)                 # the side of the neck, ahead of the ears
        up = sc.neck_front_mask(P[1:2], LM, top=LM["mouth"][1] + 60)
        self.assertAlmostEqual(up[0], 1.0)                # a higher start takes the jaw's sides in


class InsetUvs(unittest.TestCase):
    def test_lookups_near_an_edge_move_inside_and_shared_corners_stay_shared(self):
        island = np.array([[[0.25, 0.25], [0.75, 0.25], [0.25, 0.75]], [[0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]])
        uv = np.array([[[0.5, 0.5], [0.2495, 0.5], [0.5, 0.2496]],           # two corners on the edge
                       [[0.2495, 0.5], [0.5, 0.5], [0.6, 0.6]]])             # one shared with the face above
        out = sc.inset_uvs(uv, island, size=1024, margin=2)
        np.testing.assert_allclose(out[0, 0], uv[0, 0])                      # well inside: kept
        np.testing.assert_allclose(out[1, 2], uv[1, 2])
        self.assertGreater(out[0, 1, 0], 0.25 + 2 / 1024)                    # pulled off the edge
        self.assertGreater(out[0, 2, 1], 0.25 + 2 / 1024)
        self.assertLess(abs(out[0, 1, 1] - 0.5), 2 / 1024)                   # ... straight in, not to the middle
        np.testing.assert_allclose(out[0, 1], out[1, 0])                     # the same corner, the same place


if __name__ == "__main__":
    unittest.main()
