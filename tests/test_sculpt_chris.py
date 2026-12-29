"""Unit tests for the sculpt helpers in tools/sculpt_chris.py (no game assets)."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from collections import Counter

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import sculpt_chris as sc  # noqa: E402


def grid(n=4):
    """A flat n x n quad grid in the xy plane, triangulated, CCW from +z."""
    V = np.array([(x, y, 0.0) for y in range(n + 1) for x in range(n + 1)], float)
    F = []
    for y in range(n):
        for x in range(n):
            a, b, c, d = y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x
            F += [(a, b, c), (a, c, d)]
    return V, np.array(F)


def signed_area_z(V, F):
    return 0.5 * np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])[:, 2]


def boundary_edge_count(F):
    edges = Counter()
    for t in F:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            edges[(min(a, b), max(a, b))] += 1
    return sum(1 for c in edges.values() if c == 1)


class Frames(unittest.TestCase):
    def test_psx_and_reference_frames_are_inverse_proper_rotations(self):
        P = np.array([[1.0, 2.0, 3.0], [-4.0, 5.5, 0.25]])
        np.testing.assert_allclose(sc.hd_to_psx(sc.psx_to_hd(P)), P)
        M = np.stack([sc.psx_to_hd(e) for e in np.eye(3)], 1)
        self.assertAlmostEqual(np.linalg.det(M), 1.0)          # no mirror: a left hand stays a left hand


class CutAtLevel(unittest.TestCase):
    def test_cut_makes_an_exact_loop_and_keeps_winding_and_area(self):
        V, F = grid()
        V2, F2, (attr,), val, parent = sc.cut_at_level(V, F, V[:, 0].copy(), 1.5, (V.copy(),))
        np.testing.assert_allclose(attr, V2)                   # attributes interpolate with the positions
        self.assertTrue((signed_area_z(V2, F2) > 0).all())     # every piece keeps the CCW winding
        self.assertAlmostEqual(signed_area_z(V2, F2).sum(), signed_area_z(V, F).sum())
        on = np.isclose(V2[:, 0], 1.5)
        self.assertEqual(int(on.sum()), 9)                     # one vertex per crossed edge: 5 rows + 4 diagonals
        c = V2[F2].mean(1)[:, 0]                               # no triangle straddles the level any more
        side = np.sign(V2[F2][..., 0] - 1.5)
        self.assertTrue(((side >= 0).all(1) | (side <= 0).all(1)).all(), c)
        self.assertEqual(boundary_edge_count(F2), boundary_edge_count(F) + 2)  # only the rim's two crossings split

    def test_cut_through_existing_vertices_does_not_split(self):
        V, F = grid()
        _, F2, _, _, _ = sc.cut_at_level(V, F, V[:, 0].copy(), 2.0)
        self.assertEqual(len(F2), len(F))


def rim_edges(F):
    edges = Counter()
    for t in F:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            edges[(min(a, b), max(a, b))] += 1
    return {e for e, c in edges.items() if c == 1}


class Refine(unittest.TestCase):
    def test_red_green_refinement_is_conforming(self):
        V, F = grid()
        mark = np.zeros(len(F), bool)
        mark[[5, 12]] = True
        V2, F2, (A,), parent = sc.refine(V, F, mark, (V * 2,))
        np.testing.assert_allclose(A, V2 * 2)
        self.assertTrue((signed_area_z(V2, F2) > 0).all())
        self.assertAlmostEqual(signed_area_z(V2, F2).sum(), signed_area_z(V, F).sum())
        # conforming: every edge is shared by two triangles except the outer rim
        V0, F0 = grid()
        self.assertEqual(boundary_edge_count(F2) - boundary_edge_count(F0),
                         sum(1 for f in np.flatnonzero(mark) for k in range(3)
                             if (min(F[f, k], F[f, (k + 1) % 3]), max(F[f, k], F[f, (k + 1) % 3])) in rim_edges(F)))
        self.assertEqual(Counter(parent.tolist())[5], 4)
        self.assertEqual(Counter(parent.tolist())[12], 4)


class Islands(unittest.TestCase):
    def test_sub_texel_uv_offsets_do_not_split_an_island(self):
        V, F = grid(2)
        uv = V[F][..., :2] / 4.0
        uv[3, 1] += 0.4 / sc.PAGE                              # a sub-pixel offset on one shared corner
        self.assertEqual(len(set(sc.uv_islands(uv, F).tolist())), 1)
        uv2 = uv.copy()
        uv2[F.shape[0] // 2:] += 0.25                          # a real seam: half the faces moved on the page
        self.assertEqual(len(set(sc.uv_islands(uv2, F).tolist())), 2)


class Gear(unittest.TestCase):
    def test_polygon_distance_sign_and_value(self):
        sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
        d = sc.polygon_distance(np.array([[5.0, 5.0], [1.0, 5.0], [12.0, 5.0], [5.0, -3.0]]), sq)
        np.testing.assert_allclose(d, [-5.0, -1.0, 2.0, 3.0])
        d2 = sc.polygon_distance(np.array([[5.0, 5.0]]), sq[::-1])     # either winding
        np.testing.assert_allclose(d2, [-5.0])

    def test_gear_heights_bevel_and_layering(self):
        names = [g[0] for g in sc.GEAR_REGIONS]
        vest, strap = names.index("vest"), names.index("strap")
        hv, bv = sc.GEAR_REGIONS[vest][3], sc.GEAR_REGIONS[vest][4]
        hs = sc.GEAR_REGIONS[strap][3]
        D = np.full((4, len(names)), 1e3)
        D[0, vest] = -10 * bv                      # deep inside the vest
        D[1, vest] = 0.0                           # on its painted border
        D[2, vest] = -0.5 * bv                     # half way up the bevel
        D[3, vest] = -10 * bv
        D[3, strap] = -10 * bv                     # a strap on the vest
        dirs = np.tile([1.0, 0.0, 0.0], (4, 1))
        h = sc.gear_height(D, dirs)
        np.testing.assert_allclose(h, [hv, 0.0, 0.5 * hv, hv + hs])
        # knee pads are front caps: none where the surface faces backwards
        knee = names.index("kneepad")
        Dk = np.full((2, len(names)), 1e3)
        Dk[:, knee] = -100.0
        hk = sc.gear_height(Dk, np.array([[1.0, 0, 0], [-1.0, 0, 0]]))
        self.assertAlmostEqual(hk[0], sc.GEAR_REGIONS[knee][3])
        self.assertAlmostEqual(hk[1], 0.0)


class ReplacementFile(unittest.TestCase):
    def test_r1mesh_layout_flips_y_and_writes_tmd_order(self):
        V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], float)
        F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])     # outward in PSX coordinates
        uv = np.tile(np.array([[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]]), (4, 1, 1))
        h = dict(V_local=V, F=F, N_local=V / max(np.linalg.norm(V[1]), 1), corner_uv=uv,
                 face_row=np.zeros(4, np.int64), face_elem=np.zeros(4, np.int64))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.r1mesh"
            sc.write_r1mesh(h, path)
            b = path.read_bytes()
        magic, _, elements = struct.unpack_from("<8sII", b, 0)
        self.assertEqual((magic, elements), (b"R1MESH01", 1))
        nv, nt = struct.unpack_from("<II", b, 16)
        self.assertEqual(nt, 4)
        verts = np.frombuffer(b, "<f4", nv * 11, 24).reshape(nv, 11)
        idx = np.frombuffer(b, "<u2", nt * 3, 24 + nv * 44).reshape(nt, 3)
        self.assertEqual(len(b), 24 + nv * 44 + nt * 6)
        np.testing.assert_allclose(verts[:, 6:9], 1.0)                 # vertex colour
        P = verts[:, :3]
        self.assertTrue(set(np.round(P[:, 1], 3)) <= {0.0, -10.0})     # y flipped to the engine's frame
        c = P.mean(0)
        vol = np.einsum("ij,ij->i", P[idx[:, 0]] - c, np.cross(P[idx[:, 1]] - c, P[idx[:, 2]] - c)).sum()
        self.assertGreater(vol, 0)                                     # TMD order: positive volume once y is flipped


if __name__ == "__main__":
    unittest.main()
