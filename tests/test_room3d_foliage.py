"""Leaf cards: their sheets, their geometry and the mips that keep them full."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

import foliage_cards
import room3d_foliage as foliage
import texture_library
from room3d_pack import half, keep_coverage


class Recorder:
    """Collects the polygons a builder emits."""

    def __init__(self):
        self.cards = []

    def poly(self, points, material, flip=False, authored_uvs=None):
        self.cards.append((np.array(points, float), material, authored_uvs))

    def poly_away(self, points, material, inside):
        self.poly(points, material)

    def emit(self, points, uvs, material, normal, authored_uv=False):
        self.cards.append((np.array(points, float), material, None))

    def of(self, material):
        return [c for c in self.cards if c[1] == material]


def built(builder, **settings):
    mesh = Recorder()
    builder(mesh, settings, 0, lambda name: name)
    return mesh


class Mips(unittest.TestCase):
    def test_the_edge_of_a_leaf_keeps_its_colour(self):
        green = Image.new("RGBA", (64, 64), (80, 110, 60, 0))
        rng = np.random.default_rng(1)
        green.putalpha(Image.fromarray((rng.random((64, 64)) > .8).astype(np.uint8) * 255))
        for level in (half(green, True), half(half(green, True), True)):
            colours = np.asarray(level)[..., :3].astype(int)
            self.assertLessEqual(np.abs(colours - [80, 110, 60]).max(), 2)


class Geometry(unittest.TestCase):
    TREE = dict(at=[1000, 2000], base=1400, height=9000, spread=1900, bark="bark")

    def test_a_tree_is_the_same_every_time(self):
        one, two = (built(foliage.tree, **self.TREE) for _ in range(2))
        self.assertEqual(len(one.cards), len(two.cards))
        for a, b in zip(one.cards, two.cards):
            np.testing.assert_array_equal(a[0], b[0])

    def test_a_crown_starts_above_a_bare_trunk_and_stays_round_it(self):
        points = np.concatenate([c[0] for c in built(foliage.tree, **self.TREE).of("foliage.tree")])
        self.assertLess(points[:, 1].max(), 1400 - 500)                       # clear of the ground
        self.assertLess(points[:, 1].min(), 1400 - 8000)                      # up to the top
        reach = np.hypot(points[:, 0] - 1000, points[:, 2] - 2000)
        self.assertLess(reach.max(), 1900 * 2)
        self.assertGreater(reach.max(), 1900 * .8)

    def test_a_card_shows_one_quarter_of_its_sheet(self):
        for _, _, uvs in built(foliage.tree, **self.TREE).of("foliage.tree"):
            low, high = np.min(uvs, 0), np.max(uvs, 0)
            self.assertTrue(np.all(np.floor(low * 2) == np.floor(high * 2 - 1e-6)))

    def test_grass_stands_on_its_ground_the_right_way_up(self):
        for points, _, uvs in built(foliage.grass, box=[0, 0, 3000, 3000], height=400, clear=0).cards:
            lowest, highest = points[:, 1].argmax(), points[:, 1].argmin()
            self.assertAlmostEqual(points[lowest, 1], 12)
            self.assertLess(uvs[lowest][1], uvs[highest][1])

    def test_a_hedge_grows_to_the_side_it_is_told(self):
        for flip, sign in ((False, 1), (True, -1)):
            mesh = built(foliage.hedge, start=[0, 0], end=[8000, 0], top=-6000, flip=flip)
            self.assertGreater(sign * np.mean([c[0][:, 2].mean() for c in mesh.cards]), 100)

    def test_a_round_crown_keeps_to_its_spread(self):
        points = np.concatenate([c[0] for c in built(foliage.tree, crown="round", **self.TREE).of("foliage.tree")])
        self.assertLess(points[:, 1].max(), 1400 - 500)
        self.assertLess(np.hypot(points[:, 0] - 1000, points[:, 2] - 2000).max(), 1900 * 2)

    VINE = dict(points=[[0, -4000, 0], [40, -3000, 0], [-40, -2000, 0], [0, -1000, 0]], normal=[0, 0, 1], leaf_length=100,
                material="foliage.vine")

    def test_a_vine_hangs_off_its_wall_facing_the_room(self):
        mesh = built(foliage.vine, **self.VINE)
        self.assertEqual(len(mesh.cards), 6)
        for points, _, uvs in mesh.cards:
            self.assertGreater(points[:, 2].min(), 0)
            self.assertGreater(np.cross(points[1] - points[0], points[2] - points[0])[2], 0)
            self.assertLess(np.ptp([u for u, _ in uvs]), .26)                 # one of the four trails
        self.assertEqual(len(built(foliage.vine, **dict(self.VINE, offsets=[[0, 0, 0], [300, 0, 0]])).cards), 12)

    def test_a_vine_may_not_run_through_its_wall(self):
        with self.assertRaisesRegex(ValueError, "along its wall"):
            built(foliage.vine, **dict(self.VINE, points=[[0, -4000, 0], [0, -4000, 500]]))

    def test_a_bed_is_rooted_in_its_box(self):
        mesh = built(foliage.bed, box=[0, 0, 4000, 2000], base=-500, height=600, spread=300, material="foliage.shrub")
        points = np.concatenate([c[0] for c in mesh.cards])
        self.assertAlmostEqual(points[:, 1].max(), -490, delta=60)
        self.assertGreater(points[:, [0, 2]].min(), -900)
        self.assertLess(points[:, 0].max(), 4900)

    def test_no_card_stands_before_an_original_camera(self):
        class Watched(Recorder):
            foliage_cameras = [(np.array([1000., -6000., 2000.]), np.array([0., 0., 1.]))]
        seen, free = Watched(), Recorder()
        for mesh in (seen, free):
            foliage.tree(mesh, self.TREE, 0, lambda name: name)
        self.assertLess(len(seen.of("foliage.tree")), len(free.of("foliage.tree")))
        for points, _, _ in seen.of("foliage.tree"):
            self.assertGreater(np.linalg.norm(points.mean(0) - [1000, -6000, 2000]), 500)

    def test_a_potted_plant_keeps_its_pot_solid(self):
        pots = []

        class Potter(Recorder):
            def lathe(self, x, z, profile, material, segments):
                pots.append(material)

            def cylinder(self, *args, **named):
                pots.append(args[5])

            def tube(self, *args, **named):
                pots.append(args[3])
        mesh = Potter()
        foliage.potted(mesh, dict(at=[0, 0], height=1500, material="foliage.still-strap"), 0, lambda name: name)
        self.assertEqual({c[1] for c in mesh.cards}, {"foliage.still-strap"})
        self.assertFalse([p for p in pots if p.startswith("foliage")])

    def test_bad_settings_are_named(self):
        with self.assertRaisesRegex(ValueError, "clear"):
            built(foliage.tree, **dict(self.TREE, clear=.95))
        with self.assertRaisesRegex(ValueError, "two different ends"):
            built(foliage.hedge, start=[0, 0], end=[0, 0], top=-6000)
        with self.assertRaisesRegex(ValueError, "grass box"):
            built(foliage.grass, box=[0, 0, 0, 10])


class Pictures(unittest.TestCase):
    def test_only_leaf_cards_keep_their_alpha(self):
        picture = Image.new("RGBA", (8, 8), (10, 200, 10, 0))
        with tempfile.TemporaryDirectory() as folder:
            for name, mode in (("foliage-branch", "RGBA"), ("wall", "RGB")):
                texture_library.save(picture, name, Path(folder))
                self.assertEqual(texture_library.load(name, Path(folder)).mode, mode)

    def test_small_mips_keep_as_much_leaf_as_the_picture(self):
        alpha = np.zeros((64, 64), np.uint8)
        alpha[::4] = 255                                     # thin blades: a quarter is leaf
        image = Image.fromarray(np.dstack([np.full((64, 64, 3), 90, np.uint8), alpha]), "RGBA")
        small = image.resize((16, 16), Image.BOX)
        noisy = np.asarray(small).copy()
        noisy[..., 3] = np.linspace(20, 110, 256).reshape(16, 16)
        small = Image.fromarray(noisy, "RGBA")
        self.assertEqual((noisy[..., 3] > 127).mean(), 0)                     # all lost at the cut
        kept = np.asarray(keep_coverage(small, .25))
        self.assertAlmostEqual((kept[..., 3] > 127).mean(), .25, delta=.03)
        np.testing.assert_array_equal(kept[..., :3], noisy[..., :3])

    def test_clear_pixels_take_the_nearest_leaf_colour(self):
        picture = np.zeros((9, 9, 4), np.uint8)
        picture[4, 4] = (40, 120, 30, 255)
        out = np.asarray(foliage_cards.bleed(Image.fromarray(picture, "RGBA")))
        self.assertTrue((out[..., :3] == (40, 120, 30)).all())
        self.assertEqual(out[..., 3].sum(), 255)


if __name__ == "__main__":
    unittest.main()
