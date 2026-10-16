"""Background projection: face splitting, camera choice and the .proj sidecar."""

import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from room3d_projection import (View, _plane, _plane_key, _same_plane,  # noqa: E402
                               assign_polygon, box_axes, clip_polygon, fit_square,
                               art_cameras, material_patches, metal_shade, obj_groups, polygon_area,
                               read_art_offsets, read_paint_rules, read_shiny,
                               silhouette_band, write_proj)

SETTINGS = dict(min_density=0.000015, depth_slack=0.03, min_facing=0.2, max_depth=6,
                min_piece=150.0 ** 2, min_sharpness=0.004)


def camera(index=0, origin=(0, -1500, -6000), target=(0, -1500, 0), fov=300):
    return {'index': index, 'origin': list(origin), 'target': list(target), 'roll': 0, 'fov': fov}


def view(cam, depth=None, hides=()):
    if depth is None:
        depth = np.full((240, 320), np.inf)
    return View(cam, depth, set(hides), 1.0)


def wall(x0, x1, y0=0.0, y1=-3000.0, z=0.0):
    """A quad in the plane z (x, y, z, r, g, b, u, v per corner)."""
    return np.array([[x0, y0, z, 1, 1, 1, 0, 0], [x1, y0, z, 1, 1, 1, 1, 0],
                     [x1, y1, z, 1, 1, 1, 1, 1], [x0, y1, z, 1, 1, 1, 0, 1]], dtype=float)


def covered_area(pieces, camera_index):
    return sum(polygon_area(p[:, :3]) for p, c in pieces if c == camera_index)


class PatchFadeTests(unittest.TestCase):
    def test_material_fade_can_preserve_art_while_tiling_unseen_slivers(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            obj = root / 'room.obj'
            sidecar = obj.with_suffix('.cameras')
            donor = 'exemplar rock 0 1000 0 0 0 1000 0 0 0 -1000 0\n'
            sidecar.write_text(donor)
            Image.new('RGB', (320, 240), (100, 100, 100)).save(root / 'camera0-original.png')
            pieces = [wall(0, 1000), wall(1000, 1010)]
            split = dict(obj=obj, pieces=pieces, materials=['rock', 'rock'],
                         areas=np.array([polygon_area(p[:, :3]) for p in pieces]),
                         views={0: view(camera())}, vertex_records=[[1, 2, 3, 4], [5, 6, 7, 8]])
            choices = np.array([0, -1])
            default = material_patches(split, choices, root)[3]
            sidecar.write_text(donor + '# tilefade rock 0\n')
            _, tiles, _, fades = material_patches(split, choices, root)
        self.assertIn(0, default)
        self.assertNotIn(0, fades)
        self.assertGreaterEqual(tiles[1], 0)

    def test_backdrop_camera_can_supply_named_art_without_projecting_mesh(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            obj = root / 'room.obj'
            obj.with_suffix('.cameras').write_text(
                'backdrop 1\nexemplar sign 1 1000 0 0 0 1000 0 0 0 -1000 0\n')
            Image.new('RGB', (320, 240), (130, 65, 30)).save(root / 'camera1-original.png')
            piece = wall(0, 1000)
            split = dict(obj=obj, pieces=[piece], materials=['sign'],
                         areas=np.array([polygon_area(piece[:, :3])]),
                         cameras={1: camera(index=1)}, views={}, vertex_records=[[1, 2, 3, 4]])
            patches, tiles, colours, _ = material_patches(split, np.array([-1]), root)
        self.assertEqual(len(patches), 1)
        self.assertEqual(patches[0]['camera'], 1)
        self.assertEqual(tiles.tolist(), [0])
        self.assertEqual(len(colours), 4)


    def test_named_crop_blends_even_when_only_a_small_surface_sliver_is_unseen(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            obj = root / 'room.obj'
            obj.with_suffix('.cameras').write_text(
                'exemplar rock 0 1000 0 0 0 1000 0 0 0 -1000 0\n')
            Image.new('RGB', (320, 240), (100, 100, 100)).save(root / 'camera0-original.png')
            pieces = [wall(0, 1000), wall(1000, 1010)]
            split = dict(obj=obj, pieces=pieces, materials=['rock', 'rock'],
                         areas=np.array([polygon_area(p[:, :3]) for p in pieces]),
                         views={0: view(camera())}, vertex_records=[[1, 2, 3, 4], [5, 6, 7, 8]])
            _, tiles, _, fades = material_patches(split, np.array([0, -1]), root)
        self.assertEqual(tiles[0], tiles[1])
        self.assertGreaterEqual(tiles[0], 0)
        self.assertIn(0, fades)
        np.testing.assert_allclose(fades[0][1:3], [0, 0])


    def test_wider_fade_blends_art_before_the_tile_boundary(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            obj = root / 'room.obj'
            obj.with_suffix('.cameras').write_text(
                'exemplar rock 0 1000 0 0 0 1000 0 0 0 -1000 0\n')
            Image.new('RGB', (320, 240), (100, 100, 100)).save(root / 'camera0-original.png')
            pieces = [wall(0, 1000), wall(1000, 2000)]
            split = dict(obj=obj, pieces=pieces, materials=['rock', 'rock'],
                         areas=np.array([polygon_area(p[:, :3]) for p in pieces]),
                         views={0: view(camera())}, vertex_records=[[1, 2, 3, 4], [5, 6, 7, 8]])
            assignment = np.array([0, -1])
            narrow = material_patches(split, assignment, root, fade=450)[3][0]
            wide = material_patches(split, assignment, root, fade=1600)[3][0]
        np.testing.assert_allclose(narrow, [1, 0, 0, 1])
        np.testing.assert_allclose(wide, [0.625, 0, 0, 0.625])


class MaterialCameraTests(unittest.TestCase):
    def test_edge_exemption_keeps_depth_occlusion_gate(self):
        from room3d_projection import read_material_edge_exemptions
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'room.obj'
            obj.with_suffix('.cameras').write_text('# noedge door\n')
            self.assertEqual(read_material_edge_exemptions(obj), {'door'})
        surface = wall(-500, 500)[:, :3]
        v = view(camera())
        v.edges = np.ones((240, 320), dtype=bool)
        self.assertFalse(v.visible(surface, .03))
        self.assertTrue(v.visible(surface, .03, edge_guard=False))
        v.depth[:] = 1000
        self.assertFalse(v.visible(surface, .03, edge_guard=False))
    def test_material_facing_override_preserves_other_material_gate(self):
        from room3d_projection import assign
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'room.obj'
            obj.write_text('v -500 -1000 0\nv 500 -1000 0\n'
                           'v 500 -2000 0\nv -500 -2000 0\n'
                           'usemtl door\nf 1 2 3 4\nusemtl stone\nf 1 2 3 4\n')
            obj.with_suffix('.cameras').write_text('# minface door 0.1\n')
            with patch('room3d_projection.survey', return_value={'cameras': [camera(origin=(6000, -1500, -1000), target=(0, -1500, 0))]}), \
                 patch('room3d_projection.render', return_value=(None, None, np.full((240, 320), np.inf))):
                _, choices, _, split = assign(obj, obj.with_suffix('.rdt'), min_facing=0.3)
        self.assertEqual(choices.tolist(), [0, -1])

    def test_plane_coherence_uses_material_facing_override(self):
        from room3d_projection import coherent_cameras
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'room.obj'
            pieces = [wall(-2000, -1600), wall(1500, 2800)]
            near = camera(0, origin=(-1800, -1500, -3000), target=(-1800, -1500, 0))
            split = dict(obj=obj, pieces=pieces, materials=['door', 'stone'],
                         areas=np.array([polygon_area(p[:, :3]) for p in pieces]),
                         views={0: view(near), 1: view(camera(1))},
                         groups=[frozenset(), frozenset()], settings=dict(SETTINGS, min_facing=1.0))
            default = np.array([0, 1])
            coherent_cameras(split, default)
            obj.with_suffix('.cameras').write_text('# minface door 0.1\n# minface stone 0.1\n')
            overridden = np.array([0, 1])
            coherent_cameras(split, overridden)
        self.assertEqual(default.tolist(), [0, 1])
        self.assertEqual(overridden.tolist(), [1, 1])

    def test_material_sharpness_override_preserves_other_material_gate(self):
        from room3d_projection import assign
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'room.obj'
            obj.write_text('v -500 -1000 0\nv 500 -1000 0\n'
                           'v 500 -2000 0\nv -500 -2000 0\n'
                           'usemtl door\nf 1 2 3 4\nusemtl stone\nf 1 2 3 4\n')
            obj.with_suffix('.cameras').write_text('# minsharp door 0\n')
            with patch('room3d_projection.survey', return_value={'cameras': [camera()]}), \
                 patch('room3d_projection.render', return_value=(None, None, np.full((240, 320), np.inf))):
                _, choices, _, split = assign(obj, obj.with_suffix('.rdt'), min_sharpness=1.0)
        self.assertEqual(choices.tolist(), [0, -1])

    def test_plane_coherence_uses_material_sharpness_override(self):
        from room3d_projection import coherent_cameras
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'room.obj'
            pieces = [wall(-2000, -1600), wall(1500, 2800)]
            near = camera(0, origin=(-1800, -1500, -3000), target=(-1800, -1500, 0))
            split = dict(obj=obj, pieces=pieces, materials=['door', 'stone'],
                         areas=np.array([polygon_area(p[:, :3]) for p in pieces]),
                         views={0: view(near), 1: view(camera(1))},
                         groups=[frozenset(), frozenset()], settings=dict(SETTINGS, min_sharpness=1.0))
            default = np.array([0, 1])
            coherent_cameras(split, default)
            obj.with_suffix('.cameras').write_text('# minsharp door 0\n# minsharp stone 0\n')
            overridden = np.array([0, 1])
            coherent_cameras(split, overridden)
        self.assertEqual(default.tolist(), [0, 1])
        self.assertEqual(overridden.tolist(), [1, 1])

    def test_plane_coherence_cannot_restore_a_disallowed_camera(self):
        from room3d_projection import coherent_cameras
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'room.obj'
            obj.with_suffix('.cameras').write_text('# paintfrom door 0\n')
            pieces = [wall(-2000, -1600), wall(1500, 2800)]
            near = camera(0, origin=(-1800, -1500, -3000), target=(-1800, -1500, 0))
            split = dict(obj=obj, pieces=pieces, materials=['door', 'stone'],
                         areas=np.array([polygon_area(p[:, :3]) for p in pieces]),
                         views={0: view(near), 1: view(camera(1))},
                         groups=[frozenset(), frozenset()], settings=SETTINGS)
            choices = np.array([0, 1])
            coherent_cameras(split, choices)
            obj.with_suffix('.cameras').unlink()
            unrestricted = np.array([0, 1])
            coherent_cameras(split, unrestricted)
        self.assertEqual(choices.tolist(), [0, 1])
        self.assertEqual(unrestricted.tolist(), [1, 1])

    def test_bare_group_reset_does_not_hide_later_furniture_from_a_camera(self):
        from room3d_projection import assign
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'room.obj'
            obj.write_text('v -500 -1000 0\nv 500 -1000 0\n'
                           'v 500 -2000 0\nv -500 -2000 0\n'
                           'usemtl metal\ng door_0\nf 1 2 3 4\ng\nf 1 2 3 4\n')
            obj.with_suffix('.cameras').write_text('hide 0 door_0\n')
            with patch('room3d_projection.survey', return_value={'cameras': [camera()]}), \
                 patch('room3d_projection.render', return_value=(None, None, np.full((240, 320), np.inf))):
                _, choices, _, split = assign(obj, obj.with_suffix('.rdt'))
        self.assertEqual(choices.tolist(), [-1, 0])
        self.assertEqual(split['groups'], [frozenset({'door_0'}), frozenset()])

    def test_restricts_only_the_named_material_and_respects_backdrops(self):
        from room3d_projection import assign
        cams = [camera(), camera(1, origin=(0, -1500, -3000)),
                camera(2, origin=(0, -1500, -2000))]
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'room.obj'
            obj.write_text('v -500 -1000 0\nv 500 -1000 0\n'
                           'v 500 -2000 0\nv -500 -2000 0\n'
                           'usemtl door\nf 1 2 3 4\nusemtl other\nf 1 2 3 4\n')
            obj.with_suffix('.cameras').write_text('# paintfrom door 0 2\nbackdrop 2\n')
            with patch('room3d_projection.survey', return_value={'cameras': cams}), \
                 patch('room3d_projection.render', return_value=(None, None, np.full((240, 320), np.inf))):
                _, choices, _, split = assign(obj, obj.with_suffix('.rdt'))
        self.assertEqual([int(c) for m, c in zip(split['materials'], choices) if m == 'door'], [0])
        self.assertEqual([int(c) for m, c in zip(split['materials'], choices) if m == 'other'], [1])


class ClipPolygonTests(unittest.TestCase):
    def test_half_plane_keeps_area_and_interpolates_attributes(self):
        square = wall(0, 1000, 0, 1000)
        half = clip_polygon(square, np.array([1.0, 0, 0]), -500.0)
        self.assertAlmostEqual(polygon_area(half[:, :3]), 500_000.0)
        self.assertTrue(np.all(half[:, 0] >= 500.0 - 1e-9))
        # u runs with x across the square, so the cut edge sits at u = 0.5.
        on_cut = half[np.isclose(half[:, 0], 500.0)]
        np.testing.assert_allclose(on_cut[:, 6], 0.5)

    def test_fully_outside_is_empty_and_fully_inside_unchanged(self):
        square = wall(0, 1000, 0, 1000)
        self.assertEqual(len(clip_polygon(square, np.array([1.0, 0, 0]), -2000.0)), 0)
        np.testing.assert_array_equal(clip_polygon(square, np.array([1.0, 0, 0]), 10.0), square)


class AssignTests(unittest.TestCase):
    def test_face_inside_the_frame_takes_that_camera_whole(self):
        pieces = assign_polygon(wall(-1000, 1000), frozenset(['wall_0']), [view(camera())], SETTINGS)
        self.assertEqual([c for _, c in pieces], [0])

    def test_face_crossing_the_frame_edge_is_split_there(self):
        # At z = 6000 the 300-unit focal length sees x up to 159/300*6000 = 3180.
        face = wall(-1000, 8000)
        pieces = assign_polygon(face, frozenset(['wall_0']), [view(camera())], SETTINGS)
        inside = covered_area(pieces, 0)
        self.assertGreater(inside, 0.0)
        self.assertAlmostEqual(inside + covered_area(pieces, -1), polygon_area(face[:, :3]), delta=1.0)
        for piece, cam in pieces:
            if cam == 0:
                self.assertTrue(np.all(piece[:, 0] <= 3180.0 + 1.0))
        self.assertGreater(covered_area(pieces, -1), 0.0)

    def test_edge_on_face_keeps_the_procedural_material(self):
        side = np.array([[500, 0, 1000, 1, 1, 1, 0, 0], [500, 0, 3000, 1, 1, 1, 1, 0],
                         [500, -3000, 3000, 1, 1, 1, 1, 1], [500, -3000, 1000, 1, 1, 1, 0, 1]],
                        dtype=float)
        straight_down_the_wall = camera(origin=(500, -1500, -6000), target=(500, -1500, 0))
        pieces = assign_polygon(side, frozenset(['wall_1']), [view(straight_down_the_wall)], SETTINGS)
        self.assertTrue(all(c == -1 for _, c in pieces))

    def test_occluded_face_is_not_painted_and_hidden_groups_are_skipped(self):
        blocked = np.full((240, 320), 3000.0)  # something 3000 units out covers the frame
        pieces = assign_polygon(wall(-1000, 1000), frozenset(['wall_0']), [view(camera(), blocked)],
                                SETTINGS)
        self.assertEqual(covered_area(pieces, 0), 0.0)
        pieces = assign_polygon(wall(-1000, 1000), frozenset(['wall_0']),
                                [view(camera(), hides=['wall_0'])], SETTINGS)
        self.assertEqual([c for _, c in pieces], [-1])

    def test_closer_camera_wins(self):
        # Both see the whole panel; the nearer one gives it more texels.
        near = camera(index=1, origin=(0, -1500, -3000))
        panel = wall(-500, 500, -1000, -2000)
        pieces = assign_polygon(panel, frozenset(['wall_0']), [view(camera()), view(near)], SETTINGS)
        self.assertEqual([c for _, c in pieces], [1])


class GroupLineTests(unittest.TestCase):
    def test_bare_g_line_ends_the_group(self):
        # The builder writes a bare "g" after a grouped part (an auto-hidden
        # door): faces after it must not stay hidden with that door.
        self.assertEqual(obj_groups('g door_0'), frozenset(['door_0']))
        self.assertEqual(obj_groups('g'), frozenset())
        self.assertEqual(obj_groups('g a b'), frozenset(['a', 'b']))
        self.assertIsNone(obj_groups('usemtl g'))
        self.assertIsNone(obj_groups('f 1 2 3'))


class SharpnessTests(unittest.TestCase):
    def test_square_on_wall_is_sharp_and_a_grazing_floor_is_not(self):
        # camera 6000 in front of the wall plane z = 0, focal 300: 0.05 px per unit
        v = view(camera())
        self.assertAlmostEqual(v.sharpness(wall(-500, 500)[:, :3]), 300 / 6000, places=3)
        floor = np.array([[-500, 0, -400], [500, 0, -400], [500, 0, 400], [-500, 0, 400]], float)
        self.assertLess(v.sharpness(floor), 0.25 * v.sharpness(wall(-500, 500)[:, :3]))


class SilhouetteTests(unittest.TestCase):
    def test_grazing_floor_has_no_band_and_a_step_has_one_of_the_given_radius(self):
        rows = np.arange(240, dtype=float)[:, None]
        floor = np.repeat(1.0e6 / (rows + 10.0), 320, axis=1)   # 1/z linear in screen y
        self.assertFalse(silhouette_band(floor, 3).any())
        step = np.full((240, 320), 4000.0)
        step[:, 160:] = 9000.0                                    # a column's edge
        band = silhouette_band(step, 3)
        self.assertEqual(sorted(set(np.where(band[120])[0])), list(range(156, 164)))
        self.assertIsNone(silhouette_band(step, 0))

    def test_piece_touching_a_silhouette_is_not_seen_cleanly(self):
        depth = np.full((240, 320), 6000.0)
        depth[:, 200:] = 3000.0                                   # something nearer on the right
        cam = camera()
        v = View(cam, depth, set(), 1.0, edge_band=3)
        left = wall(-1800, -600)[:, :3]
        across = wall(-600, 600)[:, :3]
        self.assertFalse(v.near_silhouette(left))
        # depth jumps at screen x=200, i.e. x = (200 - 160) * 6000 / 300 = 800 room units: a
        # face reaching x=900 crosses it.
        self.assertTrue(v.near_silhouette(wall(0, 900)[:, :3]))
        self.assertFalse(v.near_silhouette(across))


class PatchTests(unittest.TestCase):
    def test_box_axes_follow_floors_and_wall_orientation(self):
        a, b = box_axes(np.array([0, -1.0, 0]))
        np.testing.assert_array_equal(a, [1, 0, 0])
        np.testing.assert_array_equal(b, [0, 0, 1])
        a, b = box_axes(np.array([1.0, 0, 0.2]))
        np.testing.assert_array_equal(a, [0, 0, 1])
        np.testing.assert_array_equal(b, [0, -1, 0])
        a, b = box_axes(np.array([0.1, 0, -1.0]))
        np.testing.assert_array_equal(a, [1, 0, 0])
        np.testing.assert_array_equal(b, [0, -1, 0])

    def test_fit_square_takes_the_largest_square_inside_the_face(self):
        face = wall(0, 2000, 0, -1000)[:, :3]  # 2000 wide, 1000 tall, facing -z
        side, origin, corner_a, corner_b = fit_square(face, np.array([0, 0, -1.0]))
        self.assertEqual(side, 900)
        for point in (origin, corner_a, corner_b):
            self.assertAlmostEqual(point[2], 0.0)
            self.assertTrue(0 <= point[0] <= 2000 and -1000 <= point[1] <= 0)
        np.testing.assert_allclose(corner_a - origin, [900, 0, 0])
        np.testing.assert_allclose(corner_b - origin, [0, -900, 0])

    def test_wall_pieces_group_by_plane(self):
        left, right = wall(0, 600)[:, :3], wall(600, 1200)[:, :3]
        offset = wall(0, 600, z=400)[:, :3]
        self.assertEqual(_plane_key(_plane(left)), _plane_key(_plane(right)))
        self.assertTrue(_same_plane(_plane(left), _plane(right)))
        self.assertFalse(_same_plane(_plane(left), _plane(offset)))
        floor = np.array([[0, 0, 0], [600, 0, 0], [600, 0, 600], [0, 0, 600]], dtype=float)
        self.assertFalse(_same_plane(_plane(left), _plane(floor)))

    def test_fit_square_with_a_view_spans_faces_on_the_seen_surface(self):
        # One 500-unit face, but the camera's depth map shows the whole wall
        # plane at z = 0: the square may grow past the face.
        cam = camera()
        depth = np.full((240, 320), 6000.0)
        face = wall(-250, 250, -1250, -1750)[:, :3]
        side, origin, corner_a, corner_b = fit_square(face, np.array([0, 0, -1.0]), view(cam, depth))
        self.assertEqual(side, 1600)
        # Nothing at that depth (an opening): no square at all.
        empty = np.full((240, 320), np.inf)
        self.assertIsNone(fit_square(face, np.array([0, 0, -1.0]), view(cam, empty)))

    def test_fit_square_rejects_faces_smaller_than_any_size(self):
        self.assertIsNone(fit_square(wall(0, 200, 0, -200)[:, :3], np.array([0, 0, -1.0])))


class SidecarTests(unittest.TestCase):
    def test_proj_lists_one_character_per_face_then_tints(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'room1000.proj'
            patch = dict(material='wallpaper', camera=3, side=500.0, origin=np.array([1.0, 2, 3]),
                         a=np.array([501.0, 2, 3]), b=np.array([1.0, -498, 3]),
                         tint=np.array([2.0, 2.5, 3.0]))
            write_proj(path, np.array([0, -1, 10, 31]), {'wallpaper': np.array([0.5, 0.25, 1.0])},
                       [patch], np.array([-1, 0, 0, -1]), {2: np.array([0.0, 0.5, 1.0])},
                       [4, 4, 3, 3])
            self.assertEqual(path.read_text().splitlines(),
                             ['proj1 4', '0-av', 'tint wallpaper 0.500 0.250 1.000',
                              'patch 0 wallpaper 3 500 1.0 2.0 3.0 501.0 2.0 3.0 1.0 -498.0 3.0 '
                              '2.000 2.500 3.000',
                              'tiles -00-',
                              'fade 99999999' + '059' + '999'])


    def test_paint_rules_name_unpainted_materials_and_their_squares(self):
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room1060.obj'
            obj.with_suffix('.cameras').write_text(
                'hide 2 stair\nnopaint runner\n'
                'exemplar runner 6 1200 17800 -12 10100 19000 -12 10100 17800 -12 11300\n')
            unpainted, exemplars = read_paint_rules(obj)
            self.assertEqual(unpainted, {'runner'})
            self.assertEqual(list(exemplars), ['runner'])
            self.assertEqual(exemplars['runner']['camera'], 6)
            self.assertEqual(exemplars['runner']['side'], 1200.0)
            np.testing.assert_array_equal(exemplars['runner']['b'], [17800, -12, 11300])

    def test_art_offsets_move_the_named_cameras_only(self):
        assets = next((q / 'assets' / 'USA' for q in Path(__file__).resolve().parents
                       if (q / 'assets' / 'USA' / 'Stage2').is_dir()), None)
        if assets is None:
            self.skipTest('no assets')
        rdt = assets / 'Stage2' / 'ROOM2030.RDT'
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room2030.obj'
            obj.with_suffix('.cameras').write_text('hide 0 stair\nartcam 1 0 3000 0\n')
            self.assertEqual(list(read_art_offsets(obj)), [1])
            plain = {c['index']: c for c in art_cameras(rdt, Path(tmp) / 'none.obj')}
            moved = {c['index']: c for c in art_cameras(rdt, obj)}
            np.testing.assert_array_equal(moved[0]['origin'], plain[0]['origin'])
            np.testing.assert_array_equal(np.subtract(moved[1]['origin'], plain[1]['origin']), [0, 3000, 0])
            np.testing.assert_array_equal(np.subtract(moved[1]['target'], plain[1]['target']), [0, 3000, 0])
            self.assertEqual(moved[1]['fov'], plain[1]['fov'])

    def test_shiny_materials_are_read_from_projset_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room2050.obj'
            obj.with_suffix('.cameras').write_text('nopaint brick\nprojset min_sharpness 0.008\n'
                                                   'projset shine.armor 1\nprojset shine.brass 1  # knobs\n')
            self.assertEqual(read_shiny(obj), {'armor', 'brass'})
            self.assertEqual(read_shiny(Path(tmp) / 'none.obj'), set())

    def test_metal_shade_lights_facets_toward_the_key_light(self):
        towards = np.array([1.0, 0.0, 0.0])
        up = metal_shade(np.array([0.0, -1.0, 0.0]), towards)
        lit_side = metal_shade(np.array([0.8, -0.6, 0.0]), towards)   # facing the light: highlight
        away = metal_shade(np.array([-1.0, 0.0, 0.0]), towards)
        below = metal_shade(np.array([0.0, 1.0, 0.0]), towards)
        self.assertAlmostEqual(away, 0.55)                              # ambient only
        self.assertAlmostEqual(below, 0.55)
        self.assertAlmostEqual(lit_side, 2.0)                           # full diffuse plus highlight
        self.assertGreater(lit_side, up)
        self.assertGreater(up, away)

    def test_paint_rules_without_sidecar_are_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(read_paint_rules(Path(tmp) / 'room1000.obj'), (set(), {}))


if __name__ == '__main__':
    unittest.main()
