"""The sculpting toolkit emits closed outward shells the asset loader accepts,
and every authored sculpt builds within its stated frame."""
from pathlib import Path
import importlib
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import room3d_sculpt as sc  # noqa: E402
from room3d_mesh_assets import load_asset  # noqa: E402


class PrimitiveTests(unittest.TestCase):
    def check(self, V, F, name):
        sc.check_closed(V, F, name)
        self.assertGreater(sc.signed_volume(V - V.mean(0), F), 0)

    def test_revolve_with_apexes_and_open_ends_is_closed(self):
        self.check(*sc.revolve([(0, 0), (100, 50), (80, 400), (0, 450)], 12), 'apex')
        self.check(*sc.revolve([(50, 0), (100, 50), (60, 450)], 9, axis_scale=(1, 0.5)), 'open')

    def test_revolve_loop_is_a_closed_band(self):
        V, F = sc.revolve_loop([(100, 0), (120, 50), (110, 52), (90, 2)], 16)
        self.check(V, F, 'loop')
        self.assertEqual(len(V), 4 * 16)

    def test_tube_to_a_point_and_with_an_ellipse_section_is_closed(self):
        path = np.column_stack([np.linspace(0, 300, 8), np.linspace(0, 500, 8), np.zeros(8)])
        self.check(*sc.tube(path, np.linspace(40, 0, 8)), 'point')
        self.check(*sc.tube(path, 30, ellipse=(1, 0.5)), 'ellipse')

    def test_plate_from_a_grid_is_closed_with_its_rim(self):
        u, v = np.meshgrid(np.linspace(-1, 1, 7), np.linspace(-1, 1, 5), indexing='ij')
        grid = np.stack([u * 100, 30 * (1 - u ** 2), v * 80], -1)
        V, F = sc.plate(grid, 10)
        self.check(V, F, 'plate')
        self.assertEqual(len(V), 2 * 7 * 5)

    def test_prism_accepts_either_outline_winding_and_concave_outlines(self):
        outline = [(0, 0), (200, 0), (200, 50), (60, 50), (60, 300), (0, 300)]
        a = sc.prism(outline, (0, 0, 0), (1, 0, 0), (0, 1, 0), 20)
        b = sc.prism(outline[::-1], (0, 0, 0), (1, 0, 0), (0, 1, 0), 20)
        self.check(*a, 'ccw')
        self.check(*b, 'cw')
        self.assertAlmostEqual(sc.signed_volume(*a), sc.signed_volume(*b))
        self.assertAlmostEqual(sc.signed_volume(*a), (200 * 50 + 60 * 250) * 20)

    def test_loft_rejects_two_apexes_in_a_row(self):
        with self.assertRaises(ValueError):
            sc.loft([np.zeros((1, 3)), np.ones((1, 3))])


class SculptTests(unittest.TestCase):
    def test_groups_survive_the_asset_loader_and_mirroring(self):
        s = sc.Sculpt()
        s.add(*sc.ellipsoid((0, 100, 0), (50, 80, 40)), 'steel', 'a')
        s.add(*sc.prism([(0, 0), (100, 0), (0, 100)], (200, 0, 0), (1, 0, 0), (0, 1, 0), 10), 'wood', 'b', mirror=True)
        s.validate()
        with tempfile.TemporaryDirectory() as root:
            s.save_npz(Path(root) / 'x.npz')
            V, F, G, names = load_asset(root, 'x')
            self.assertEqual(names, ['steel', 'wood'])
            self.assertEqual(int((G == 1).sum()), s.stats()['groups']['wood'])
            self.assertLess(V[F[G == 1]][:, :, 0].max(), 0)     # mirrored to -x

    def test_open_or_inverted_parts_are_rejected_at_add(self):
        V, F = sc.ellipsoid((0, 0, 0), (10, 10, 10))
        with self.assertRaises(ValueError):
            sc.Sculpt().add(V, F[:-1], 'steel')
        with self.assertRaises(ValueError):
            sc.Sculpt().add(V, np.vstack([F[:1, [0, 2, 1]], F[1:]]), 'steel')


class AuthoredSculptTests(unittest.TestCase):
    """Every sculpt_*.py builds a valid asset within its documented frame."""

    def build(self, module, *args, **kwargs):
        m = importlib.import_module(module)
        s = m.build(*args, **kwargs).validate()
        V = s.arrays()[0]
        return s, V.min(0), V.max(0)

    def test_plate_armour_stands_on_its_foot_at_the_stated_height(self):
        for weapon, top in (('halberd', 5320), ('lance', 5000)):
            s, lo, hi = self.build('sculpt_plate_armour', weapon)
            with self.subTest(weapon=weapon):
                self.assertAlmostEqual(lo[1], -2, delta=1)
                self.assertAlmostEqual(hi[1], top, delta=1)
                self.assertLess(s.stats()['faces'], 7000)        # 16 suits share one room budget
                self.assertEqual(set(s.names), {'steel', 'dark', 'leather', 'wood'} if weapon == 'halberd'
                                 else {'steel', 'dark', 'leather'})

    def test_deer_trophies_keep_their_back_plane_on_the_wall(self):
        for style, drape in (('stag', False), ('elk', True)):
            s, lo, hi = self.build('sculpt_deer_trophy', style, drape)
            with self.subTest(style=style):
                self.assertLess(lo[2], 0)                         # the plaque's back and the drape sit at/behind the wall
                self.assertGreater(lo[2], -200)
                self.assertIn('bone', s.names)
                self.assertEqual('cloth' in s.names, drape)

    def test_tiger_fits_the_source_tmd_frame(self):
        s, lo, hi = self.build('sculpt_tiger')
        self.assertTrue((lo >= np.array([-876, 0, -876]) - 1e-6).all())
        self.assertTrue((hi <= np.array([876, 2912, 876]) + 1e-6).all())
        self.assertAlmostEqual(lo[1], 0)

    def test_eagle_v3_cradles_the_globe_below_its_equator(self):
        m = importlib.import_module('sculpt_eagle_stand')
        s = m.build_v3().validate()
        V, F, _ = s.arrays()
        self.assertAlmostEqual(V[:, 1].min(), 0)
        self.assertEqual(V[:, 1].max(), 2380)                    # wing tips below the globe centre (2720)
        self.assertGreaterEqual(m.globe_clearance(V, F), 30)    # no triangle within 30 of the sphere
        self.assertLess(s.stats()['faces'], 12000)

    def test_eagle_v4_head_hooks_down_and_footprint_centres_on_the_foot(self):
        m = importlib.import_module('sculpt_eagle_stand')
        s = m.build_v4().validate()
        V, F, _ = s.arrays()
        lo, hi = V.min(0), V.max(0)
        self.assertEqual((lo[0] + hi[0], lo[2] + hi[2]), (0, 0))   # library_mesh centres x/z bounds
        self.assertEqual(hi[1], 2380)
        self.assertGreaterEqual(m.globe_clearance(V, F), 30)
        beak = next(V[np.unique(F[f:f + c])] for n, g, f, c in s.parts if n == 'beak')
        self.assertLess(beak[:, 1].min(), 2000)                      # the hook's tip points down, below the cere
        self.assertLess(s.stats()['faces'], 16000)

    def test_tiger_v4_is_the_closed_source_surface_on_the_v3_cabinet(self):
        m = importlib.import_module('sculpt_tiger')
        if not Path(m.SOURCE_DEFAULT).exists():
            self.skipTest('private source export not present')
        s = m.build_v4().validate()
        V, F, _ = s.arrays()
        self.assertEqual(V.min(0).tolist(), [-876, 0, -876])
        self.assertEqual(V.max(0).tolist(), [876, 2912, 876])
        names = [n for n, g, f, c in s.parts]
        self.assertEqual(sum(n.startswith('tooth') for n in names), 6)
        self.assertEqual(sum(n.startswith('fang') for n in names), 4)
        v3 = m.Sculpt()
        m.pedestal(v3)                                   # the cabinet is V3's, face for face
        cab = len(v3.arrays()[1])
        self.assertTrue(np.array_equal(F[:cab], v3.arrays()[1]))
        self.assertTrue(np.allclose(V[:len(v3.arrays()[0])], v3.arrays()[0]))

    def test_the_other_sculpts_build(self):
        for module, args in (('sculpt_vase_bearer', ()), ('sculpt_eagle_stand', ()), ('sculpt_birds', ()),
                             ('sculpt_medallion', ()), ('sculpt_shield', ()), ('sculpt_crest', ()), ('sculpt_bust', ('long-hair',)),
                             ('sculpt_bust', ('curls',)), ('sculpt_bust', ('bald',)), ('sculpt_bust', ('short-hair',))):
            with self.subTest(module=module, args=args):
                s, lo, hi = self.build(module, *args)
                self.assertLess(s.stats()['faces'], 100000)


if __name__ == '__main__':
    unittest.main()
