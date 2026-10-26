"""Room readings: inheritance, evidence helpers, variant install and new kinds."""

import math
import sys
import tempfile
import unittest

import numpy as np
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from room3d_evidence import floor_points, project  # noqa: E402
from room3d_reading import Builder, load_reading  # noqa: E402
from room3d_readings_batch import install  # noqa: E402
from room3d_sync_returns import regenerate, return_copies  # noqa: E402

ASSETS = next((p / 'assets' / 'USA' for p in (ROOT, *ROOT.parents) if (p / 'assets' / 'USA' / 'Stage1').is_dir()), None)

CAMERA = {'index': 0, 'origin': [4000, -4000, 2000], 'target': [6000, 0, 9000], 'roll': 0, 'fov': 230}


class HazardPaintTests(unittest.TestCase):
    def test_warning_bands_run_diagonally_with_equal_world_axes(self):
        from room3d_reading import tex_hazard
        paint = tex_hazard(np.random.default_rng(5050), 128, (0.10, 0.10, 0.09))
        yellow = paint[..., 0] > paint[..., 2] * 2
        self.assertFalse(yellow[4, 4])
        self.assertTrue(yellow[4, 44])
        self.assertTrue(yellow[44, 4])
        self.assertFalse(yellow[44, 44])
        np.testing.assert_array_equal(yellow[16], np.roll(yellow[0], -16))

    def test_new_warning_family_keeps_existing_wallpaper_family(self):
        from room3d_reading import FAMILIES, tex_hazard, tex_stripes
        self.assertIs(FAMILIES['stripes'][0], tex_stripes)
        self.assertIs(FAMILIES['hazard'][0], tex_hazard)


class LoadReadingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        (self.dir / 'ROOMBASE.toml').write_text(
            'room = "ROOMBASE"\nseed = 1\nbackdrop = [2]\n'
            '[shell]\nfloor = 0\nceiling = -9000\ndado = 1200\n'
            '[materials]\nplaster = [0.5, 0.5, 0.5]\nwood = [0.2, 0.1, 0.1]\n'
            '[[zone]]\nbox = [0, 0, 1000, 1000]\nceiling = -8000\n'
            '[[door]]\nwall = "west"\nspan = [100, 900]\ntop = -3300\n'
            '[[sconce]]\nwall = "north"\nat = [-3000, 500]\n'
            '[[light]]\nat = [500, -4000, 500]\n'
            '[[painting]]\nwall = "east"\nspan = [100, 400]\ny = [-3000, -2000]\n'
            '[[object]]\nkind = "rail"\nfrom = [0, 0]\nto = [100, 0]\ny = -6000\nto_y = -5000\n'
            '[[object]]\nkind = "sofa"\nbox = [0, 0, 10, 10]\nback = "west"\n'
            '[[object]]\nkind = "panel"\ncorners = [[1,-20,3],[1,-10,3],[1,-10,5],[1,-20,5]]\n'
            '[[hide]]\ncamera = 0\ngroups = ["walls"]\n'
            '[[arcade]]\naxis = "x"\nline = 0\ncolumns = [500]\nspring = -3000\ntop = -5000\nfrieze = -6000\n'
        )

    def test_base_is_shifted_and_extended(self):
        path = self.dir / 'ROOMUP.toml'
        path.write_text(
            'room = "ROOMUP"\nbase = { reading = "ROOMBASE", y = 6000 }\n'
            '[materials]\nplaster = [0.9, 0.9, 0.8]\n'
            '[[door]]\nwall = "east"\nspan = [100, 900]\nbottom = 0\ntop = -3300\n'
        )
        r = load_reading(path)
        self.assertEqual(r['room'], 'ROOMUP')
        self.assertEqual(r['shell']['floor'], 6000)
        self.assertEqual(r['shell']['ceiling'], -3000)
        self.assertEqual(r['shell']['dado'], 1200)            # a height, not moved
        self.assertEqual(r['zone'][0]['ceiling'], -2000)
        self.assertEqual(r['door'][0]['top'], 2700)
        self.assertEqual(r['door'][1], {'wall': 'east', 'span': [100, 900], 'bottom': 0, 'top': -3300})
        self.assertEqual(r['sconce'][0]['at'], [3000, 500])  # [y, along]
        self.assertEqual(r['light'][0]['at'], [500, 2000, 500])  # [x, y, z]
        self.assertEqual(r['painting'][0]['y'], [3000, 4000])
        self.assertEqual((r['arcade'][0]['spring'], r['arcade'][0]['top'], r['arcade'][0]['frieze']),
                         (3000, 1000, 0))
        self.assertEqual(r['object'][0]['y'], 0)
        self.assertEqual(r['object'][0]['to_y'], 1000)
        self.assertEqual(r['object'][2]['corners'], [[1,5980,3],[1,5990,3],[1,5990,5],[1,5980,5]])
        self.assertEqual(r['object'][1]['back'], 'west')     # a side name stays
        self.assertEqual(r['materials']['plaster'], [0.9, 0.9, 0.8])
        self.assertEqual(r['materials']['wood'], [0.2, 0.1, 0.1])
        self.assertNotIn('hide', r)
        self.assertNotIn('backdrop', r)

    def test_plain_reading_is_unchanged(self):
        r = load_reading(self.dir / 'ROOMBASE.toml')
        self.assertEqual(r['shell']['floor'], 0)
        self.assertEqual(r['backdrop'], [2])
        self.assertEqual(len(r['hide']), 1)


class EvidenceTests(unittest.TestCase):
    def test_edge_exemption_is_build_metadata(self):
        builder = Builder.__new__(Builder)
        builder.auto_hides = []
        builder.reading = {'projection_edge_exempt': ['door']}
        self.assertEqual(builder.hides_text(), '# noedge door\n')
    def test_material_facing_override_is_written_as_metadata(self):
        builder = Builder.__new__(Builder)
        builder.auto_hides = []
        builder.reading = {'projection_facing': {'door': 0.1}}
        self.assertEqual(builder.hides_text(), '# minface door 0.1\n')

    def test_material_fade_override_is_written_as_metadata(self):
        builder = Builder.__new__(Builder)
        builder.auto_hides = []
        builder.reading = {'projection_fade': {'chest': 0.0}}
        self.assertEqual(builder.hides_text(), '# tilefade chest 0\n')

    def test_material_sharpness_override_is_written_as_metadata(self):
        builder = Builder.__new__(Builder)
        builder.auto_hides = []
        builder.reading = {'projection_sharpness': {'door': 0.0}}
        self.assertEqual(builder.hides_text(), '# minsharp door 0\n')

    def test_material_camera_allowlist_is_written_without_hiding_geometry(self):
        builder = Builder.__new__(Builder)
        builder.auto_hides = []
        builder.reading = {'projection_cameras': {'door': [2], 'grating': [1, 3]}}
        self.assertEqual(builder.hides_text(), '# paintfrom door 2\n# paintfrom grating 1 3\n')

    def test_floor_point_projects_back_to_its_pixel(self):
        for point in ((5000, 0, 6000), (7000, 0, 8000), (4500, 0, 4000)):
            pixel = project(CAMERA, point)
            self.assertIsNotNone(pixel)
            (hit,) = floor_points(CAMERA, [pixel])
            self.assertAlmostEqual(hit[0], point[0], delta=1)
            self.assertAlmostEqual(hit[1], point[2], delta=1)

    def test_points_on_a_raised_plane_and_behind_the_camera(self):
        pixel = project(CAMERA, (5200, -900, 7000))
        (hit,) = floor_points(CAMERA, [pixel], y=-900)
        self.assertAlmostEqual(hit[0], 5200, delta=1)
        self.assertAlmostEqual(hit[1], 7000, delta=1)
        self.assertIsNone(project(CAMERA, (4000, 0, -5000)))
        (above,) = floor_points(CAMERA, [(160, -400)])          # far above the horizon
        self.assertIsNone(above)


class InstallTests(unittest.TestCase):
    def test_jill_variant_gets_the_same_mesh_and_cameras(self):
        with tempfile.TemporaryDirectory() as tmp:
            built, mods = Path(tmp) / 'built', Path(tmp) / 'mods'
            built.mkdir()
            (built / 'room1040.obj').write_text('mtllib room1040.mtl\nv 0 0 0\n')
            (built / 'room1040.mtl').write_text('newmtl a\nmap_Kd a.png\n')
            (built / 'a.png').write_bytes(b'png')
            (built / 'room1040.cameras').write_text('backdrop 3\n')
            install(built, 'room1040', mods, 1)
            stage = mods / 'Stage1'
            self.assertEqual((stage / 'room1041.obj').read_text(), (stage / 'room1040.obj').read_text())
            self.assertEqual((stage / 'room1041.cameras').read_text(), 'backdrop 3\n')
            self.assertEqual((stage / 'room1040.mtl').read_text(), 'newmtl a\nmap_Kd room1040-a.png\n')
            self.assertTrue((stage / 'room1040-a.png').exists())
            self.assertFalse((stage / 'room1041.mtl').exists())    # shared library


@unittest.skipUnless(ASSETS, 'game assets not present')
class BuilderKindTests(unittest.TestCase):
    def build(self, extra, top=''):
        reading = load_reading_text(
            'room = "ROOM4020"\nseed = 1\nbackdrop = [1]\n' + top +
            '[shell]\nfloor = 0\nceiling = -4200\n'
            '[[zone]]\nbox = [1764, 2250, 7074, 8136]\n' + extra)
        builder = Builder(reading, ASSETS / 'Stage4' / 'ROOM4020.RDT')
        mesh = builder.build()
        return builder, mesh

    def test_tilted_panel_has_front_back_and_closed_edges(self):
        _, mesh = self.build('[[object]]\nkind = "panel"\ngroup = "test_panel"\n'
                            'corners = [[4100,-200,3000],[4080,0,3000],[4080,0,3300],[4100,-200,3300]]\n'
                            'thickness = 80\nmaterial = "paper"\nback_material = "wood"\nedge_material = "iron"\n')
        active, material, vertices, faces = False, None, [], {}
        for line in mesh.lines:
            if line.startswith('g '):
                active = line == 'g test_panel'
            elif line.startswith('v '):
                vertices.append(tuple(map(float, line.split()[1:4])))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif active and line.startswith('f '):
                faces.setdefault(material, []).extend(vertices[int(ref.split('/')[0]) - 1] for ref in line.split()[1:])
        self.assertEqual(set(faces), {'paper', 'wood', 'iron'})
        for material, offset in [('paper', 4080), ('wood', 4080 - 80 * (1.01 ** 0.5))]:
            for x, y, z in faces[material]:
                self.assertAlmostEqual(x + 0.1 * y, offset, delta=0.6)
                self.assertGreaterEqual(z, 3000)
                self.assertLessEqual(z, 3300)
        self.assertEqual(set(round(p[2]) for p in faces['iron']), {3000, 3300})

    def test_panel_rejects_invalid_geometry(self):
        for corners, thickness in [
            ('[[0,0,0],[0,0,0],[0,0,0],[0,0,0]]', 80),
            ('[[0,0,0],[0,1,0],[0,1,1],[1,0,1]]', 80),
            ('[[0,0,0],[0,1,0],[0,1,1],[0,0,1]]', -1),
        ]:
            with self.assertRaises(ValueError):
                self.build(f'[[object]]\nkind = "panel"\ncorners = {corners}\nthickness = {thickness}\n')

    def test_rail_end_height_slopes_and_omitting_it_preserves_flat_default(self):
        for end_y in (None, 0):
            extra = ('[[object]]\nkind = "rail"\nfrom = [4000, 3000]\nto = [4000, 7000]\n'
                     'y = 3000\nheight = 1000\nmaterial = "steel"\nnewels = [false, false]\ngroup = "test_rail"\n')
            if end_y is not None:
                extra += f'to_y = {end_y}\n'
            _, mesh = self.build(extra)
            active, vertices = False, []
            for line in mesh.lines:
                if line.startswith('g'):
                    active = line == 'g test_rail'
                if active and line.startswith('v '):
                    vertices.append([float(v) for v in line.split()[1:4]])
            start = [v[1] for v in vertices if v[2] < 3100]
            end = [v[1] for v in vertices if v[2] > 6900]
            self.assertAlmostEqual(min(start), 2000)
            self.assertAlmostEqual(min(end), 2000 if end_y is None else -1000)

    def test_cylinder_front_art_arc_keeps_side_facets_and_caps_separate(self):
        import math
        _, mesh = self.build('[[object]]\nkind = "cylinder"\nat = [5000, 5000]\n'
                             'radius = 500\ntop = -2000\nsegments = 8\n'
                             'material = "rust.art"\nside_material = "rust.side"\nart_arc = [45, 135]\n')
        vertices, material, front = [], None, []
        for line in mesh.lines:
            if line.startswith('v '):
                vertices.append(tuple(map(float, line.split()[1:4])))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f ') and material == 'rust.art':
                points = [vertices[int(ref.split('/')[0]) - 1] for ref in line.split()[1:]]
                self.assertGreater(max(p[1] for p in points), min(p[1] for p in points))
                x = sum(p[0] for p in points) / len(points) - 5000
                z = sum(p[2] for p in points) / len(points) - 5000
                angle = math.degrees(math.atan2(z, x)) % 360
                self.assertTrue(45 <= angle <= 135)
                front.append(angle)
        self.assertTrue(front)

    def test_backdrop_cameras_are_listed(self):
        builder, _ = self.build('')
        self.assertIn('backdrop 1', builder.hides_text().splitlines())

    def test_unpainted_materials_and_exemplars_are_listed(self):
        builder, _ = self.build('[[exemplar]]\nmaterial = "runner"\ncamera = 6\nat = [100, -12, 200]\nside = 1000\n',
                                top='unpainted = ["runner"]\n')
        lines = builder.hides_text().splitlines()
        self.assertIn('nopaint runner', lines)
        self.assertIn('exemplar runner 6 1000 100 -12 200 1100 -12 200 100 -12 1200', lines)

    def test_shiny_materials_are_listed(self):
        builder, _ = self.build('', top='shiny = ["armor"]\n')
        self.assertIn('projset shine.armor 1', builder.hides_text().splitlines())

    def test_wall_exemplars_name_their_corners(self):
        builder, _ = self.build('[[exemplar]]\nmaterial = "plaster"\ncamera = 2\nat = [7000, -3900, 3000]\n'
                                'side = 900\na = [7000, -3900, 3900]\nb = [7000, -4800, 3000]\n')
        self.assertIn('exemplar plaster 2 900 7000 -3900 3000 7000 -3900 3900 7000 -4800 3000',
                      builder.hides_text().splitlines())

    def test_art_offset_moves_every_or_named_cameras(self):
        builder, _ = self.build('', top='art_offset = [0, 3000, 0]\n')
        lines = builder.hides_text().splitlines()
        cameras = [c['index'] for c in builder.room['cameras']]
        self.assertEqual([l for l in lines if l.startswith('artcam')],
                         [f'artcam {c} 0 3000 0' for c in cameras])
        builder, _ = self.build('', top='art_offset = { "1" = [10, -20, 30] }\n')
        self.assertEqual([l for l in builder.hides_text().splitlines() if l.startswith('artcam')],
                         ['artcam 1 10 -20 30'])

    def test_leaning_painting_tilts_out_from_its_wall(self):
        _, mesh = self.build('[[painting]]\nwall = "south"\nspan = [3000, 4000]\ny = [-3000, -2000]\nlean = 300\n')
        verts, material, canvas = [], None, set()
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(tuple(float(x) for x in line.split()[1:4]))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f ') and material == 'painting':
                face = [verts[int(ref.split('/')[0]) - 1] for ref in line.split()[1:]]
                canvas.update(face)
        # Bottom 70 off the south wall (z 2250), the top 300 further in.
        self.assertEqual({round(z) for x, y, z in canvas if round(y) == -2000}, {2320})
        self.assertEqual({round(z) for x, y, z in canvas if round(y) == -3000}, {2620})
        self.assertEqual({round(x) for x, y, z in canvas}, {3000, 3500, 4000})

    def test_rotated_painting_turns_in_its_wall_plane(self):
        _, mesh = self.build('[[painting]]\nwall = "south"\nspan = [3000, 4000]\ny = [-3000, -2000]\nrotate = 90\n'
                             'frame_bar = 30\n')
        verts, material, canvas = [], None, set()
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(tuple(float(x) for x in line.split()[1:4]))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f ') and material == 'painting':
                canvas.update(verts[int(ref.split('/')[0]) - 1] for ref in line.split()[1:])
        # A quarter turn round its centre (3500, -2500): 1000 wide becomes 1000 tall, still 70 off the wall.
        self.assertEqual({round(z) for _, _, z in canvas}, {2320})
        self.assertEqual((min(round(x) for x, _, _ in canvas), max(round(x) for x, _, _ in canvas)), (3000, 4000))
        self.assertEqual((min(round(y) for _, y, _ in canvas), max(round(y) for _, y, _ in canvas)), (-3000, -2000))
        corners = {(round(x), round(y)) for x, y, _ in canvas}
        self.assertIn((3000, -3000), corners)
        self.assertIn((4000, -2000), corners)

    def test_recessed_hatch_can_leave_out_its_sill_board(self):
        def reach(extra):
            _, mesh = self.build('[[window]]\nwall = "west"\nkind = "rect"\nat = 4000\nhalf = 450\nsill = -2700\n'
                                 'height = 900\nrecess = 300\npanes = 1\n' + extra)
            vs = [tuple(map(float, l.split()[1:4])) for l in mesh.lines if l.startswith('v ')]
            # The furthest any part round the hatch stands into the room.
            return max(x for x, y, z in vs if -2750 < y < -2550 and 3400 < z < 4600)
        self.assertEqual(round(reach('')), 1764 + 150)
        self.assertLess(reach('sill_board = false\n'), 1764 + 1)

    def test_spotlight_scale_and_barn_doors_are_opt_in(self):
        spot = '[[object]]\nkind = "spotlight"\nat = [4000, -3000, 5000]\nceiling = -3400\naim = [4000, -3000, 7000]\n'

        def faces(extra):
            _, mesh = self.build(spot + extra)
            vs = [tuple(map(float, l.split()[1:4])) for l in mesh.lines if l.startswith('v ')]
            can = [v for v in vs if abs(v[1] + 3000) < 200 and 4800 < v[2] < 5300]
            return sum(l.startswith('f ') for l in mesh.lines), max(abs(x - 4000) for x, _, _ in can)
        plain, plain_r = faces('')
        big, big_r = faces('scale = 1.4\n')
        doors, _ = faces('scale = 1.4\nbarn_doors = true\n')
        self.assertEqual(big, plain)
        self.assertAlmostEqual(big_r / plain_r, 1.4, places=2)
        self.assertEqual(doors - big, 8)
        with self.assertRaises(ValueError):
            faces('scale = 9\n')

    def test_domes_cut_the_ceiling_and_face_the_room(self):
        _, mesh = self.build('fixed_ceiling = true\ndomes = [{ at = [4400, 5200], radii = [1500, 1200], rise = 600, material = "plaster.dome",'
                             ' rim = 80, rim_material = "brass" }]\n'
                             '[materials]\n"plaster.dome" = [0.8, 0.7, 0.5]\n')
        verts, material, faces = [], None, []
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(tuple(float(x) for x in line.split()[1:4]))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f '):
                faces.append((material, [verts[int(ref.split('/')[0]) - 1] for ref in line.split()[1:]]))

        def normal(face):
            a, b, c = (np.array(p) for p in face[:3])
            n = np.cross(b - a, c - a)
            return n / np.linalg.norm(n)
        ceiling = [f for m, f in faces if m == 'plaster' and all(abs(p[1] + 4200) < 1e-6 for p in f)]
        dome = [f for m, f in faces if m == 'plaster.dome']
        self.assertTrue(ceiling and dome)
        # No ceiling face covers the oval: every plate face's centre lies outside it.
        for f in ceiling:
            cx, cz = np.mean([p[0] for p in f]), np.mean([p[2] for p in f])
            self.assertGreaterEqual(((cx - 4400) / 1500) ** 2 + ((cz - 5200) / 1200) ** 2, 1 - 1e-6)
            self.assertGreater(normal(f)[1], 0.99)      # faces down (+y), into the room
        # The dome rises 600 above the plate to its crown and faces down and inward.
        self.assertAlmostEqual(min(p[1] for f in dome for p in f), -4800)
        for f in dome:
            c = np.mean(f, axis=0)
            self.assertGreater(normal(f) @ (np.array([4400, -4200, 5200]) - c), 0)
        self.assertTrue(any(m == 'brass' for m, _ in faces))

    def test_arcade_columns_stand_on_their_base_in_their_material(self):
        _, mesh = self.build('[[arcade]]\naxis = "z"\nline = 3000\ncolumns = [4000, 5200]\nspring = -4800\n'
                             'top = -5500\nbase = -3700\nradius = 200\nsquare = "pier"\nmaterial = "stone.pier"\n'
                             '[materials]\n"stone.pier" = [0.7, 0.7, 0.66]\n')
        self.assertIn('# obj arcade.0.column0 pier', mesh.lines)
        self.assertIn('# obj arcade.0.column1 pier', mesh.lines)
        verts, material, ys = [], None, []
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(tuple(float(x) for x in line.split()[1:4]))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f ') and material == 'stone.pier':
                ys += [verts[int(ref.split('/')[0]) - 1][1] for ref in line.split()[1:]]
        self.assertTrue(ys)
        self.assertEqual(max(ys), -3700)   # nothing reaches down to the floor
        self.assertEqual(min(ys), -5500)

    def test_round_arcade_column_keeps_round_audit_kind(self):
        _, mesh = self.build('[[arcade]]\naxis = "z"\nline = 3000\ncolumns = [4000, 5200]\nspring = -4800\n'
                             'top = -5500\nbase = -3700\nradius = 200\nmaterial = "stone.pier"\n'
                             '[materials]\n"stone.pier" = [0.7, 0.7, 0.66]\n')
        self.assertIn('# obj arcade.0.column0 column', mesh.lines)
        self.assertIn('# obj arcade.0.column1 column', mesh.lines)

    def test_vertical_exemplar_preserves_camera_plane(self):
        builder, _ = self.build('[[exemplar]]\nmaterial = "rock"\ncamera = 2\n'
                                'at = [24000, -3000, 17500]\nside = 900\n'
                                'a = [24900, -3000, 17500]\nb = [24000, -3900, 17500]\n')
        from room3d_projection import read_paint_rules
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'wall.obj'
            obj.with_suffix('.cameras').write_text(builder.hides_text())
            _, rules = read_paint_rules(obj)
        self.assertEqual(rules['rock']['camera'], 2)
        self.assertEqual(list(rules['rock']['origin']), [24000, -3000, 17500])
        self.assertEqual(list(rules['rock']['a']), [24900, -3000, 17500])
        self.assertEqual(list(rules['rock']['b']), [24000, -3900, 17500])

    def test_exemplar_rejects_incomplete_plane(self):
        builder, _ = self.build('[[exemplar]]\nmaterial = "rock"\ncamera = 2\n'
                                'at = [0, 0, 0]\nside = 900\na = [900, 0, 0]\n')
        with self.assertRaisesRegex(ValueError, 'both adjacent corners'):
            builder.hides_text()

    def test_new_kinds_add_geometry(self):
        _, empty = self.build('')
        for kind in (
            '[[object]]\nkind = "tub"\nbox = [1800, 2300, 3400, 5000]\n',
            '[[object]]\nkind = "toilet"\nat = [2600, 7700]\nback = "north"\n',
            '[[object]]\nkind = "sink"\nwall = "north"\nat = 6300\n',
            '[[object]]\nkind = "bookcase"\nbox = [4000, 7600, 6000, 8136]\nfront = ["south", "west"]\n',
            '[[object]]\nkind = "ladder"\nbox = [6900, 4000, 7074, 5000]\ntop = -4200\n',
            '[[object]]\nkind = "trophy"\nwall = "west"\nat = [-3000, 5000]\nscale = 1.4\n',
            '[[window]]\nkind = "rect"\nwall = "north"\nat = 4000\nsill = -1200\nheight = 2000\npanes = 3\ntransom = -2600\n',
            '[[object]]\nkind = "table_round"\nat = [4000, 5000]\nradius = 500\ntop = -800\ncloth = "linen"\n',
            '[[object]]\nkind = "plant"\nat = [4000, 5000]\nheight = 1400\n',
            '[[object]]\nkind = "globe"\nat = [4000, 5000]\ny = -2000\nradius = 400\nstretch = 1.6\n',
            '[[object]]\nkind = "pipe"\nfrom = [2000, -3000, 3000]\nto = [6000, -3000, 3000]\nvia = [[4000, -3000, 6000]]\nradius = 150\n',
            '[[object]]\nkind = "ring"\nat = [4000, 5000]\ninner = 900\nouter = 1200\ntop = -500\nfill = "water"\n',
            '[[object]]\nkind = "spiral_stair"\nat = [4000, 5000]\nradius = 1400\ntop = -3000\nbase = 3000\nsteps = 20\n',
        ):
            with self.subTest(kind=kind.split('\n')[1]):
                _, mesh = self.build(kind)
                self.assertGreater(mesh.triangles, empty.triangles)

    def test_quad_is_a_sloped_rectangle_facing_u_cross_v(self):
        _, mesh = self.build('[[object]]\nkind = "quad"\nat = [2000, -3000, 3000]\nu = [6000, -3000, 3000]\n'
                             'v = [2000, -4000, 4000]\nmaterial = "coffer"\n')
        verts, faces, material = [], [], None
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(np.array([float(c) for c in line.split()[1:4]]))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f ') and material == 'coffer':
                faces.append([verts[int(r.split('/')[0]) - 1] for r in line.split()[1:]])
        self.assertTrue(faces)
        pts = np.array([p for f in faces for p in f])
        self.assertEqual((pts[:, 0].min(), pts[:, 0].max()), (2000, 6000))
        self.assertEqual((pts[:, 1].min(), pts[:, 1].max()), (-4000, -3000))
        # every point lies on the slope y = -3000 - (z - 3000)
        np.testing.assert_allclose(pts[:, 1], -3000 - (pts[:, 2] - 3000), atol=1)
        for f in faces:  # faces along u x v = (0, -1, -1) direction: up and south
            n = np.cross(f[1] - f[0], f[2] - f[0])
            self.assertGreater(float(np.dot(n, [0, -1, -1])), 0)

    def test_armor_stands_on_its_base_at_its_height_facing_its_side(self):
        def bounds(extra):
            _, mesh = self.build('[[object]]\nkind = "armor"\nat = [4000, 5000]\nbase = -500\nheight = 3500\n' + extra)
            verts, material, pts = [], None, []
            for line in mesh.lines:
                if line.startswith('v '):
                    verts.append([float(c) for c in line.split()[1:4]])
                elif line.startswith('usemtl '):
                    material = line.split()[1]
                elif line.startswith('f ') and material == 'armor':
                    pts += [verts[int(r.split('/')[0]) - 1] for r in line.split()[1:]]
            return np.array(pts)
        bare = bounds('facing = "south"\nweapon = "none"\n')
        self.assertAlmostEqual(bare[:, 1].max(), -500, delta=10)     # feet on the base
        self.assertAlmostEqual(bare[:, 1].min(), -4020, delta=40)    # helmet crest
        self.assertLess(bare[:, 2].min(), 5000 - 400)                # toes and visor point south
        self.assertLess(bare[:, 2].max(), 5000 + 420)
        north = bounds('facing = "north"\nweapon = "none"\n')
        self.assertGreater(north[:, 2].max(), 5000 + 400)
        halberd = bounds('facing = "south"\n')
        self.assertAlmostEqual(halberd[:, 1].min(), -5500, delta=40)  # spike tip

    def test_trophy_head_and_antlers_stand_off_the_wall(self):
        _, mesh = self.build('[[object]]\nkind = "trophy"\nwall = "west"\nat = [-3000, 5000]\n')
        verts, material, horn = [], None, []
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append([float(c) for c in line.split()[1:4]])
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f ') and material == 'paper':
                horn += [verts[int(r.split('/')[0]) - 1] for r in line.split()[1:]]
        horn = np.array(horn)
        self.assertLess(horn[:, 1].min(), -3000 - 600)               # antlers rise above the mount
        self.assertGreater(horn[:, 0].min(), 1764)                     # all in front of the west wall
        self.assertGreater(np.ptp(horn[:, 2]), 1100)                   # and spread wide both ways

    def test_pool_light_lights_its_own_wall_not_the_opposite_one(self):
        from room3d_reading import Rig
        plain, pool = Rig({'lighting': {'ambient': [0, 0, 0]}}), Rig({'lighting': {'ambient': [0, 0, 0]}})
        light = (5000, -3000, 4350)                     # 420 in front of a wall at z 4770
        plain.add(light, (1, 1, 1), 0.6, 800)
        pool.add(light, (1, 1, 1), 0.6, 800, wall=(0, 0, 1), spill=1000)
        own = ((5000, -2500, 4770), (0, 0, -1))         # its wall, facing the room
        opposite = ((5000, -2500, 1998), (0, 0, 1))     # 2352 in front of it
        mid = ((5000, -2500, 3850), (0, 0, 1))          # 500 in front: half the spill left
        near = ((5000, -3000, 4770), (0, 0, -1))        # on its wall, right behind the lamp
        far = ((7400, -3000, 4770), (0, 0, -1))         # on its wall, 2400 along
        self.assertGreater(pool(*near)[0], plain(*near)[0])   # the steeper falloff: brighter centre,
        self.assertLess(pool(*far)[0], plain(*far)[0] * 0.5)  # much darker beyond the reach
        self.assertGreater(plain(*opposite)[0], 0.0)
        self.assertEqual(pool(*opposite)[0], 0.0)
        d = math.dist(mid[0], light)
        expected = 0.6 * (max(0, 500 / d + 0.35) / 1.35) / (1 + (d / 800) ** 4) * 0.5
        self.assertAlmostEqual(pool(*mid)[0], expected, places=6)

    def test_sconce_pool_key_makes_a_wall_pool_light(self):
        builder, _ = self.build('[[sconce]]\nwall = "north"\nat = [-3000, 4000]\npool = 900\n')
        light = builder.rig.lights[-1]
        self.assertEqual(light[4], (0.0, 0.0, 1.0))
        self.assertEqual(light[5], 900.0)

    def test_zone_can_turn_the_dado_off(self):
        reading = 'room = "ROOM4020"\nseed = 1\n[shell]\nfloor = 0\nceiling = -4200\ndado = 1200\n'
        a = Builder(load_reading_text(reading + '[[zone]]\nbox = [1764, 2250, 7074, 8136]\n'), ASSETS / 'Stage4' / 'ROOM4020.RDT')
        b = Builder(load_reading_text(reading + '[[zone]]\nbox = [1764, 2250, 7074, 8136]\ndado = 0\n'), ASSETS / 'Stage4' / 'ROOM4020.RDT')
        self.assertIn('usemtl panel', a.build().lines)
        self.assertNotIn('usemtl panel', b.build().lines)

    def test_open_sides_drop_a_zone_wall(self):
        reading = 'room = "ROOM4020"\nseed = 1\n[shell]\nfloor = 0\nceiling = -4200\nskirting = 0\ncornice = 0\n'
        walls = Builder(load_reading_text(reading + '[[zone]]\nbox = [1764, 2250, 7074, 8136]\n'), ASSETS / 'Stage4' / 'ROOM4020.RDT').build()
        open_ = Builder(load_reading_text(reading + '[[zone]]\nbox = [1764, 2250, 7074, 8136]\nopen_sides = ["west", "north"]\n'), ASSETS / 'Stage4' / 'ROOM4020.RDT').build()
        self.assertLess(open_.triangles, walls.triangles)

    def test_solid_variants_take_their_own_tint(self):
        builder, _ = self.build('[materials]\n"iron.tread" = [0.5, 0.4, 0.3]\n'
                                '[[object]]\nkind = "box"\nbox = [2000, 3000, 2500, 3500]\ntop = -300\nmaterial = "iron.tread"\n')
        self.assertEqual(builder.palette.spec['iron.tread']['kd'], (0.5, 0.4, 0.3))
        self.assertNotEqual(builder.palette.spec['iron']['kd'], (0.5, 0.4, 0.3))

    def test_north_south_flight_takes_a_string_soffit_and_side_rail(self):
        flight = ('[[stair]]\nx = [3000, 5000]\nz = [3000, 7000]\ndirection = "south"\n'
                  'base = -3000\ntop = -6000\nsteps = 8\ntread_material = "wood"\n')

        def faces(mesh):
            material, verts, out = None, [], []
            for line in mesh.lines:
                if line.startswith('v '):
                    verts.append(tuple(float(c) for c in line.split()[1:4]))
                elif line.startswith('usemtl '):
                    material = line.split()[1]
                elif line.startswith('f '):
                    out.append((material, [verts[int(ref.split('/')[0]) - 1] for ref in line.split()[1:]]))
            return out
        _, bare = self.build(flight + 'open = true\n')   # solid by default; the open flight is the baseline
        _, strung = self.build(flight + 'string = true\nsoffit_material = "panel"\n')
        _, railed = self.build(flight + 'string = true\nsoffit_material = "panel"\nrails = [{ side = "west" }]\n')
        self.assertGreater(strung.triangles, bare.triangles)
        self.assertGreater(railed.triangles, strung.triangles)
        # The soffit spans the flight's width and climbs from the foot (z1, at
        # the base) to the head (z0, near the top).
        soffit = [p for m, pts in faces(strung) if m == 'panel' for p in pts]
        self.assertEqual((min(p[0] for p in soffit), max(p[0] for p in soffit)), (3000, 5000))
        self.assertGreater(min(p[1] for p in soffit if p[2] == 7000), max(p[1] for p in soffit if p[2] == 3000))
        # The rail stands on the west side, 60 in from x0.
        before = {p for _, pts in faces(strung) for p in pts}
        rail = [p for _, pts in faces(railed) for p in pts if p not in before and p[1] > -9000]  # not the enclosure
        self.assertTrue(rail)
        self.assertTrue(all(3060 - 140 <= p[0] <= 3060 + 140 for p in rail))

    def test_door_can_start_above_the_floor(self):
        _, mesh = self.build('[[door]]\nwall = "north"\nspan = [3000, 4000]\nbottom = -1000\ntop = -3000\n')
        verts, material, door_y = [], None, []
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(float(line.split()[2]))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f ') and material == 'door':
                door_y += [verts[int(ref.split('/')[0]) - 1] for ref in line.split()[1:]]
        self.assertEqual((min(door_y), max(door_y)), (-3000, -1000))

    def material_points(self, mesh, name):
        verts, material, points = [], None, []
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(tuple(float(v) for v in line.split()[1:4]))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f ') and material == name:
                points += [verts[int(ref.split('/')[0]) - 1] for ref in line.split()[1:]]
        return points

    def test_raked_wall_band_runs_from_one_height_to_the_other(self):
        _, mesh = self.build('[[object]]\nkind = "wall_band"\nwall = "north"\nspan = [3000, 6000]\n'
                             'y = [-2400, 0]\ny_to = [-3600, -1200]\nmaterial = "velvet"\n')
        points = self.material_points(mesh, 'velvet')
        at = {x: sorted(y for px, y, _ in points if abs(px - x) < 1) for x in (3000, 6000)}
        self.assertEqual((at[3000][0], at[3000][-1]), (-2400, 0))
        self.assertEqual((at[6000][0], at[6000][-1]), (-3600, -1200))
        self.assertTrue(all(abs(z - (8136 - 20)) < 1 for _, _, z in points))   # on the wall, inset 20
        self.assertTrue(all(3000 - 1 <= x <= 6000 + 1 for x, _, _ in points))
        for k in range(0, len(points), 4):   # each piece faces into the room (south)
            a, b, d = (np.array(points[k + i]) for i in (0, 1, 3))
            self.assertLess(np.cross(b - a, d - a)[2], 0)

    def test_round_table_and_lamp_post_stand_on_a_moved_floor(self):
        for kind, material, height in (('table_round', 'paper', 1550), ('lamp_post', 'glow', 4600)):
            tops = []
            for floor in (0, 6800):
                reading = load_reading_text(
                    f'room = "ROOM4020"\nseed = 1\n[shell]\nfloor = {floor}\nceiling = -4200\n'
                    '[[zone]]\nbox = [1764, 2250, 7074, 8136]\n'
                    f'[[object]]\nkind = "{kind}"\nat = [4000, 5000]\nwith = "typewriter"\n')
                mesh = Builder(reading, ASSETS / 'Stage4' / 'ROOM4020.RDT').build()
                tops.append(min(y for _, y, _ in self.material_points(mesh, material)))
            with self.subTest(kind=kind):
                self.assertEqual(tops[1] - tops[0], 6800)     # moves with its floor
                self.assertLess(tops[0], -height + 1000)        # and stands its height above it

    def test_flight_sides_close_down_to_its_foot(self):
        flight = ('[[stair]]\nx = [3000, 6000]\nz = [4000, 6000]\ndirection = "west"\nbase = -1000\n'
                  'top = -3000\nsteps = 4\ntread_material = "velvet"\nunder_material = "linen"\n')
        # Flights are solid by default (docs/ROOM3D_QUALITY_PLAN.md 4.5); `open`
        # keeps one open, and under_sides then closes only the sides named.
        _, open_ = self.build(flight + 'open = true\n')
        _, closed = self.build(flight + 'open = true\nunder_sides = ["south"]\n')
        self.assertEqual(self.material_points(open_, 'linen'), [])
        points = self.material_points(closed, 'linen')
        self.assertTrue(all(abs(z - 4000) < 1 for _, _, z in points))      # the south side only
        self.assertEqual(max(y for _, y, _ in points), -1000)                 # down to the foot's level
        self.assertEqual(min(y for _, y, _ in points), -3000)                 # up to the head's tread
        # climbing west: the step at the head (x 3000-3750) is the highest
        self.assertEqual(min(y for x, y, _ in points if x < 3749), -3000)
        self.assertEqual(min(y for x, y, _ in points if x > 5251), -1500)


def load_reading_text(text):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'ROOMTEST.toml'
        path.write_text(text)
        return load_reading(path)


class TubeTests(unittest.TestCase):
    def test_cylinder_and_tube_sides_face_outward(self):
        from room3d_handmade import Mesh
        for build, centre, axis in (
            (lambda m: m.cylinder(0, 0, 100, -200, 0, 'steel', segments=8, caps=False), (0, -100, 0), 1),
            (lambda m: m.tube((0, -500, 0), (1000, -500, 0), 100, 'steel', segments=8, caps=False), (500, -500, 0), 0),
        ):
            seen = []
            mesh = Mesh('t', {'steel': {'kd': (0.5, 0.5, 0.5)}}, lambda p, n: seen.append((p, n)) or (1, 1, 1))
            build(mesh)
            for p, n in seen:
                radial = [p[k] - centre[k] for k in range(3)]
                radial[axis] = 0
                self.assertGreater(sum(radial[k] * n[k] for k in range(3)), 0)

    def test_tube_vertices_lie_on_the_cylinder(self):
        from room3d_handmade import Mesh
        mesh = Mesh('t', {'steel': {'kd': (0.5, 0.5, 0.5)}}, lambda p, n: (1, 1, 1))
        mesh.tube((0, 0, 0), (1000, 0, 0), 100, 'steel', segments=8)
        verts = [tuple(map(float, line.split()[1:4])) for line in mesh.lines if line.startswith('v ')]
        self.assertTrue(verts)
        for x, y, z in verts:
            self.assertIn(round(x), (0, 1000))
            self.assertAlmostEqual((y * y + z * z) ** 0.5, 100, delta=1)


class ReturnCopyTests(unittest.TestCase):
    def test_regenerate_keeps_own_room_and_title(self):
        copy = '# Return-visit copy of ROOM1000.toml: stage 6.\nroom = "ROOM6000"\ntitle = "Hall (return)"\nseed = 1\n'
        source = '# Hall.\nroom = "ROOM1000"\ntitle = "Hall"\nseed = 1\n[shell]\nfloor = -100\n'
        self.assertEqual(regenerate(copy, source),
                         '# Return-visit copy of ROOM1000.toml: stage 6.\n# Hall.\nroom = "ROOM6000"\n'
                         'title = "Hall (return)"\nseed = 1\n[shell]\nfloor = -100\n')

    def test_every_return_copy_matches_its_source(self):
        pairs = return_copies()
        self.assertGreater(len(pairs), 40)
        stale = [c.name for c, s in pairs if regenerate(c.read_text(), s.read_text()) != c.read_text()]
        self.assertEqual(stale, [], 'run tools/room3d_sync_returns.py')


if __name__ == '__main__':
    unittest.main()
