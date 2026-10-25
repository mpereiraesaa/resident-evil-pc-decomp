"""The remastered body's paint and gear on synthetic meshes (no game
assets): one UV per vertex and texture island (no sawtooth across a
crease), Jill's crisp shoulder-pad overlay, the body tucked and repainted
under it, and the bare neck skin hidden."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import proto_skinned_entity as p  # noqa: E402
import sculpt_chris as sc  # noqa: E402

NAVY, GREY, SKIN = (0.15, 0.15, 0.25), (0.6, 0.62, 0.65), (0.85, 0.65, 0.55)
RULE = dict(part=0, max_lum=0.35, blue=0.02)


def page(regions, size=64):
    """A one-row atlas: (u0, u1) column bands of colour."""
    tex = np.zeros((size, size, 4), np.float32)
    for (u0, u1), rgb in regions:
        tex[:, int(u0 * size):int(u1 * size), :3] = rgb
        tex[:, int(u0 * size):int(u1 * size), 3] = 1
    return tex


class IslandUvs(unittest.TestCase):
    def test_a_vertex_shares_one_uv_across_a_crease_in_one_island(self):
        # an L of two original triangles meeting at the x=0 crease, one island
        part = np.array([[[0, 0, 0], [0, 100, 0], [0, 0, 100]], [[0, 0, 0], [100, 0, 0], [0, 100, 0]]], float)
        uvs = [[(0, np.array([[0.5, 0.0], [0.5, 1.0], [0.0, 0.0]]), 0),
                (0, np.array([[0.5, 0.0], [1.0, 0.0], [0.5, 1.0]]), 0)]]
        islands = [[0, 0]]
        # two welded faces either side of the crease, sharing the edge 0-1
        V = np.array([[0, 10, 10], [0, 60, 10], [5, 30, 40], [30, 30, 0.5]], float)
        F = np.array([[0, 1, 2], [0, 3, 1]])
        out = p.island_vertex_uvs(V, F, np.array([0, 0]), np.array([0, 1]), [part], uvs, islands)
        np.testing.assert_allclose(out[0][0], out[1][0])       # vertex 0 in both faces
        np.testing.assert_allclose(out[0][1], out[1][2])       # vertex 1 in both faces
        # vertex 0 lies on the first triangle at (y 10, z 10): u = 0.5 - 0.5 * 0.1, v = 0.1
        np.testing.assert_allclose(out[0][0], [0.45, 0.1], atol=1e-6)

    def test_closest_points_clamp_to_the_triangle(self):
        tris = np.array([[[0, 0, 0], [10, 0, 0], [0, 10, 0]]], float)
        t, b = p.closest_points_bary(np.array([[2.0, 2.0, 5.0], [-5.0, 0.0, 0.0]]), tris)
        np.testing.assert_allclose(b[0], [0.6, 0.2, 0.2], atol=1e-9)
        self.assertTrue((b[1] >= 0).all())
        np.testing.assert_allclose(b[1].sum(), 1.0)


class GearOverlay(unittest.TestCase):
    def setUp(self):
        # part 0: a box whose top (y = 0, PSX y down: the top face points to -y)
        # is navy, its sides grey
        s = 100.0
        Vb = np.array([[x, y, z] for x in (0, s) for y in (0, s) for z in (0, s)], float)
        Fb = np.array([[0, 4, 5], [0, 5, 1],
                       [0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 2, 6], [0, 6, 4],
                       [1, 5, 7], [1, 7, 3], [2, 3, 7], [2, 7, 6]])
        top = np.all(Vb[Fb][..., 1] == 0, axis=1)
        self.emd = SimpleNamespace(parts=[dict(V=Vb, F=Fb)], joint_count=1)
        self.gr = dict(bindR=np.eye(3)[None], bindT=np.zeros((1, 3)))
        uv_navy, uv_grey = np.array([[0.1, 0.1], [0.2, 0.1], [0.1, 0.2]]), np.array([[0.6, 0.1], [0.7, 0.1], [0.6, 0.2]])
        self.uvs = [[(0, uv_navy if t else uv_grey, 0) for t in top]]
        self.tex = page([((0.0, 0.5), NAVY), ((0.5, 1.0), GREY)])
        self.top = top

    def test_only_the_gear_is_kept_crisp_outside_the_part(self):
        o = sc.gear_overlay(self.emd, self.gr, self.uvs, self.tex, 1, RULE, lift=2.0)
        self.assertEqual(len(o["F"]), int(self.top.sum()))
        self.assertTrue((o["J"][:, 0] == 0).all() and (o["W"][:, 0] == 1).all())
        np.testing.assert_allclose(o["V"][:, 1], -2.0)          # lifted out of the top face
        n = np.cross(o["V"][o["F"][:, 1]] - o["V"][o["F"][:, 0]], o["V"][o["F"][:, 2]] - o["V"][o["F"][:, 0]])
        self.assertTrue((n[:, 1] < 0).all())                    # wound outward
        np.testing.assert_allclose(o["N"][:, 1], -1.0)          # flat shaded as the original

    def test_the_body_under_the_gear_is_tucked_and_repainted(self):
        o = sc.gear_overlay(self.emd, self.gr, self.uvs, self.tex, 1, RULE, lift=2.0)
        # a welded body sheet bulging 3 units above the pad's top, and a far vertex
        V = np.array([[50, -3, 50], [20, -1.5, 20], [80, 0.5, 30], [50, -3, 300]], float)
        F = np.array([[0, 1, 2], [0, 2, 3]])
        face = dict(V=np.array([[-900, 50, -900], [-905, 60, -900], [-900, 70, -905]], float),
                    virtual=[dict(probe=np.array([0.0, 40.0, 0.0]))])
        body = dict(V=V, F=F, corner_uv=np.array([[[0.15, 0.15]] * 3, [[0.65, 0.15]] * 3]),
                    face_row=np.zeros(2, int), face_elem=np.zeros(2, int), face_part=np.zeros(2, int))
        tucked, n = sc.tuck_under_gear(body, o, face, lift=2.0, depth=1.0)
        self.assertEqual(n, 2)                                  # the two poking up inside the outline
        np.testing.assert_allclose(tucked["V"][:2, 1], 1.0)     # just under the original top
        np.testing.assert_allclose(tucked["V"][2:], V[2:])      # under it already / outside: kept
        repainted, k = sc.repaint_under_gear(body, self.tex, 1, RULE)
        self.assertEqual(k, 1)
        np.testing.assert_allclose(repainted["corner_uv"][0], [[0.65, 0.15]] * 3)   # the grey beneath


class NeckSkin(unittest.TestCase):
    def test_bare_skin_beside_the_neck_takes_the_collar(self):
        tex = page([((0.0, 0.5), SKIN), ((0.5, 1.0), NAVY)])
        # the sculpted neck: a ring of radius 30 around the y axis from y 0 (chin) to 100
        ang = np.linspace(0, 2 * np.pi, 16, endpoint=False)
        ring = np.array([[30 * np.cos(a), y, 30 * np.sin(a)] for y in range(5, 101, 5) for a in ang], float)
        Ff = np.array([[0, 1, 2]] * 4)
        face = dict(V=ring, F=Ff, corner_uv=np.full((4, 3, 2), 0.2), face_row=np.zeros(4, int),
                    virtual=[dict(probe=np.array([0.0, 0.0, 0.0]))])
        # body faces: skin beside the neck (bare), skin far out, collar, skin inside the neck
        def tri(c):
            return np.array([c, c + (2, 0, 0), c + (0, 0, 2)], float)
        V = np.vstack([tri(np.array(c, float)) for c in ((50, 90, 0), (300, 90, 0), (60, 90, 10), (0, 90, 0))])
        F = np.arange(12).reshape(4, 3)
        uv = np.array([[[0.2, 0.5]] * 3, [[0.2, 0.5]] * 3, [[0.7, 0.5]] * 3, [[0.2, 0.5]] * 3])
        body = dict(V=V, F=F, corner_uv=uv, face_row=np.zeros(4, int), face_elem=np.zeros(4, int),
                    face_part=np.zeros(4, int))
        out, n = sc.hide_neck_skin(body, face, tex, 1, reach=80.0)
        self.assertEqual(n, 1)
        np.testing.assert_allclose(out["corner_uv"][0], [[0.7, 0.5]] * 3)
        np.testing.assert_allclose(out["corner_uv"][[1, 3]], uv[[1, 3]])


if __name__ == "__main__":
    unittest.main()
