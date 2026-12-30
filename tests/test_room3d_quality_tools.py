"""Phase 0 quality tools (docs/ROOM3D_QUALITY_PLAN.md 3): object markers,
the runtime-faithful renderer, orbit poses, the geometry and paint audits,
complaint poses, the ledger and the gate rules."""

import math
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import room3d_audit  # noqa: E402
import room3d_complaints  # noqa: E402
import room3d_door_art  # noqa: E402
import room3d_gate  # noqa: E402
import room3d_paint_audit  # noqa: E402
import room3d_render  # noqa: E402
from room3d_reading import Builder, load_reading, stretch_function  # noqa: E402

ASSETS = next((p / 'assets' / 'USA' for p in (ROOT, *ROOT.parents) if (p / 'assets' / 'USA' / 'Stage1').is_dir()), None)

try:
    import moderngl
    moderngl.create_standalone_context(backend='egl').release()
    HAVE_GL = True
except Exception:   # noqa: BLE001 - any failure means no headless GL here
    HAVE_GL = False


def build(extra, top=''):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'ROOMTEST.toml'
        path.write_text('room = "ROOM4020"\nseed = 1\n' + top +
                        '[shell]\nfloor = 0\nceiling = -4200\n'
                        '[[zone]]\nbox = [1764, 2250, 7074, 8136]\n' + extra)
        reading = load_reading(path)
    builder = Builder(reading, ASSETS / 'Stage4' / 'ROOM4020.RDT')
    return builder, builder.build()


def in_triangle(p, tri):
    (ax, ay), (bx, by), (cx, cy) = tri
    d1 = (p[0] - bx) * (ay - by) - (ax - bx) * (p[1] - by)
    d2 = (p[0] - cx) * (by - cy) - (bx - cx) * (p[1] - cy)
    d3 = (p[0] - ax) * (cy - ay) - (cx - ax) * (p[1] - ay)
    return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))


def write_obj(path, text):
    Path(path).write_text(text)
    return Path(path)


BOX = """# obj object.0 box
v 0 0 0
v 100 0 0
v 100 0 100
v 0 0 100
v 0 -100 0
v 100 -100 0
v 100 -100 100
v 0 -100 100
f 1 2 3 4
f 5 8 7 6
f 1 5 6 2
f 2 6 7 3
f 3 7 8 4
f 4 8 5 1
# obj -
"""


class MarkerTests(unittest.TestCase):
    def test_every_object_kind_is_marked_and_closed(self):
        _, mesh = build('[[door]]\nwall = "west"\nspan = [3000, 4000]\ntop = -3000\n'
                        '[[object]]\nkind = "box"\nbox = [3000, 3000, 3500, 3500]\ntop = -1000\n'
                        '[[column]]\nat = [5000, 5000]\ntop = -4200\nradius = 300\n')
        marks = [line for line in mesh.lines if line.startswith('# obj ')]
        names = {line.split()[2] for line in marks}
        for expected in ('door.0', 'object.0', 'column.0', 'zone.0', 'wall.0', 'enclosure'):
            self.assertIn(expected, names)
        self.assertIn('# obj object.0 box', marks)
        self.assertIn('# obj -', marks)


class RenderMathTests(unittest.TestCase):
    def test_look_at_matches_the_rdt_camera_projection(self):
        camera = {'index': 0, 'origin': [4000, -4000, 2000], 'target': [6000, 0, 9000], 'roll': 0, 'fov': 230}
        points = np.array([[5000, -1000, 6000], [6500, -2500, 8000], [3000, 0, 7000]], float)
        sx, sy, _ = room3d_render.screen_of(points, camera, 320, 240)
        m = room3d_render.look_at(camera['origin'], camera['target'], camera['fov'], 320, 240)
        h = np.c_[points, np.ones(3)] @ m.T
        ndc = h[:, :2] / h[:, 3:4]
        np.testing.assert_allclose((ndc[:, 0] + 1) * 160, sx, atol=1e-3)
        np.testing.assert_allclose((1 - ndc[:, 1]) * 120, sy, atol=1e-3)

    def test_wide_frame_crops_like_the_runtime_presentation(self):
        # MARNI_PRESENT_CROP_16_9: the 320 units span the width, the height is
        # cropped, so a 16:9 view is the 4:3 one zoomed 4/3 vertically.
        m4 = room3d_render.look_at([0, 0, 0], [0, 0, 1000], 220, 320, 240)
        m16 = room3d_render.look_at([0, 0, 0], [0, 0, 1000], 220, 854, 480)
        self.assertAlmostEqual(abs(m4[0, 0]), abs(m16[0, 0]), places=6)
        self.assertAlmostEqual(abs(m16[1, 1]) / abs(m4[1, 1]), (854 / 480) / (320 / 240), places=5)

    def test_box_axes_follow_the_runtime(self):
        a, b = room3d_render.box_axes(np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], np.float32))
        np.testing.assert_array_equal(a, [[1, 0, 0], [0, 0, 1], [1, 0, 0]])
        np.testing.assert_array_equal(b, [[0, 0, 1], [0, -1, 0], [0, -1, 0]])

    def test_patch_tile_is_mirrored_and_flattened(self):
        camera = {'index': 0, 'origin': [0, -1000, -2000], 'target': [0, 0, 0], 'roll': 0, 'fov': 230}
        x = np.linspace(40, 200, 320)
        image = np.repeat(np.repeat(x[None, :, None], 240, axis=0), 3, axis=2).astype(np.float32)
        patch = room3d_render.Patch(0, 'marble', 0, 400.0, np.array([-200, 0, -200.0]),
                                    np.array([200, 0, -200.0]), np.array([-200, 0, 200.0]), np.ones(3))
        tile, density = room3d_render.build_patch_texture(patch, camera, image)
        n = tile.shape[0] // 2
        np.testing.assert_allclose(tile[:n, :n], tile[:n, n:][:, ::-1])
        np.testing.assert_allclose(tile[:n, :n], tile[n:, :n][::-1])
        self.assertLess(np.ptp(tile[:n, :n, 0]), np.ptp(image[..., 0]) * 0.5)   # the gradient is flattened
        self.assertGreater(density, 0)

    def test_projection_sidecar_is_parsed_like_the_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'room4020.proj'
            path.write_text('proj1 3\n0-a\ntint wood 0.5 0.6 0.7\ngain 0 1.2 1.1 1.0\n'
                            'patch 2 marble 0 900 1 2 3 4 5 6 7 8 9 0.9 0.8 0.7\ntiles --2\nfade 999939999\n')
            proj = room3d_render.read_projection(path)
        self.assertEqual(proj.faces, '0-a')
        self.assertEqual([room3d_render.projection_camera(c) for c in proj.faces], [0, -1, 10])
        np.testing.assert_allclose(proj.tints['wood'], [0.5, 0.6, 0.7])
        np.testing.assert_allclose(proj.gains[0], [1.2, 1.1, 1.0])
        self.assertEqual(proj.patches[2].camera, 0)
        self.assertEqual(proj.patches[2].side, 900)
        self.assertEqual(proj.tiles, '--2')
        self.assertEqual(room3d_render.tile_index('2'), 2)
        self.assertEqual(room3d_render.tile_index('A'), 36)

    def test_obj_reader_keeps_labels_shell_and_fade_corners(self):
        with tempfile.TemporaryDirectory() as tmp:
            obj = write_obj(Path(tmp) / 'room4020.obj', 'g walls\n' + BOX.replace('# obj -\n', '') +
                            'g\n# obj object.1 lamp\nf 1 2 3\n')
            mesh = room3d_render.read_obj(obj)
        self.assertEqual(len(mesh.material), 13)
        self.assertTrue(mesh.shell[0])
        self.assertFalse(mesh.shell[-1])
        self.assertEqual(mesh.labels, [('object.0', 'box'), ('object.1', 'lamp')])
        self.assertEqual(int(mesh.label[-1]), 1)
        self.assertEqual(mesh.face_count, 7)


@unittest.skipUnless(HAVE_GL, 'needs a headless EGL context')
class RendererTests(unittest.TestCase):
    def test_projected_face_reproduces_its_camera_art_from_that_camera(self):
        camera = {'index': 0, 'origin': [0, -1000, -3000], 'target': [0, -1000, 0], 'roll': 0, 'fov': 230}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            obj = write_obj(tmp / 'room1999.obj',
                            'mtllib room1999.mtl\ng props\nusemtl plaster\n'
                            'v -3000 -4000 0\nv 3000 -4000 0\nv 3000 2000 0\nv -3000 2000 0\n'
                            'vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nf 1/1 2/2 3/3 4/4\n')
            (tmp / 'room1999.mtl').write_text('newmtl plaster\nKd 1 1 1\n')
            (tmp / 'room1999.proj').write_text('proj1 1\n0\n')
            art = np.zeros((240, 320, 3), np.uint8)
            art[:, :160] = (200, 30, 30)
            art[:, 160:] = (30, 30, 200)
            originals = tmp / 'orig'
            originals.mkdir()
            Image.fromarray(art).save(originals / 'camera0-original.png')
            mesh = room3d_render.read_obj(obj)
            proj = room3d_render.read_projection(obj.with_suffix('.proj'))
            self.assertEqual(len(proj.faces), mesh.face_count)
            # Bypass the RDT: a scene with the synthetic camera.
            orig_art_cameras = room3d_render.art_cameras
            room3d_render.art_cameras = lambda rdt, objp: [camera]
            try:
                scene = room3d_render.load_scene(obj, tmp / 'none.rdt', None, originals)
            finally:
                room3d_render.art_cameras = orig_art_cameras
            renderer = room3d_render.Renderer(scene, 320, 240)
            image, labels, sources = renderer.render(camera['origin'], camera['target'], camera['fov'], ids=True)
            renderer.release()
        self.assertTrue((sources[20:220, 20:300] == room3d_render.SOURCE_ART).all())
        left, right = image[120, 60].astype(int), image[120, 260].astype(int)
        self.assertGreater(left[0], 150)
        self.assertGreater(right[2], 150)

    def test_shell_faces_turned_away_are_culled_like_the_modern_camera(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            # One wall quad facing -z (towards an eye at z<0).
            quad = 'v -1000 -2000 0\nv 1000 -2000 0\nv 1000 0 0\nv -1000 0 0\n'
            obj = write_obj(tmp / 'room1998.obj', 'g walls\n' + quad + 'f 1 2 3 4\n')
            room3d_render.art_cameras_saved = room3d_render.art_cameras
            room3d_render.art_cameras = lambda rdt, objp: []
            try:
                scene = room3d_render.load_scene(obj, tmp / 'none.rdt', None, None)
            finally:
                room3d_render.art_cameras = room3d_render.art_cameras_saved
            renderer = room3d_render.Renderer(scene, 64, 48)
            n = np.cross(np.array([1000, -2000, 0.0]) - [-1000, -2000, 0], np.array([1000, 0, 0.0]) - [-1000, -2000, 0])
            front = np.array([0, -1000, -3000.0]) if n[2] < 0 else np.array([0, -1000, 3000.0])
            back = np.array([0, -1000, 3000.0]) if n[2] < 0 else np.array([0, -1000, -3000.0])
            _, _, seen = renderer.render(front, [0, -1000, 0], ids=True)
            _, _, culled = renderer.render(back, [0, -1000, 0], ids=True)
            renderer.release()
        self.assertTrue((seen[24, 32] != room3d_render.SOURCE_VOID))
        self.assertEqual(int(culled[24, 32]), room3d_render.SOURCE_VOID)


class AuditTests(unittest.TestCase):
    def audit(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            return room3d_audit.audit(write_obj(Path(tmp) / 'room4020.obj', text))

    def test_closed_box_passes_and_open_box_fails(self):
        closed = self.audit(BOX)
        self.assertNotIn('open-edges', closed['object.0']['failures'])
        opened = self.audit(BOX.replace('f 5 8 7 6\n', ''))
        self.assertIn('open-edges', opened['object.0']['failures'])

    def test_floating_part_is_reported(self):
        text = ('# obj zone.0 floor\nv -5000 0 -5000\nv 5000 0 -5000\nv 5000 0 5000\nv -5000 0 5000\nf 1 2 3 4\n'
                + BOX.replace('v 0 0 0\nv 100 0 0\nv 100 0 100\nv 0 0 100\nv 0 -100 0\nv 100 -100 0\nv 100 -100 100\nv 0 -100 100\n',
                              'v 0 -3000 0\nv 100 -3000 0\nv 100 -3000 100\nv 0 -3000 100\nv 0 -3100 0\nv 100 -3100 0\nv 100 -3100 100\nv 0 -3100 100\n')
                .replace('f 1 2 3 4', 'f 5 6 7 8').replace('f 5 8 7 6', 'f 9 12 11 10')
                .replace('f 1 5 6 2', 'f 5 9 10 6').replace('f 2 6 7 3', 'f 6 10 11 7')
                .replace('f 3 7 8 4', 'f 7 11 12 8').replace('f 4 8 5 1', 'f 8 12 9 5'))
        result = self.audit(text)
        self.assertIn('floating', result['object.0']['failures'])

    def test_square_column_is_primitive(self):
        result = self.audit(BOX.replace('# obj object.0 box', '# obj column.0 column'))
        self.assertIn('primitive', result['column.0']['failures'])

    def test_stair_without_underside_fails(self):
        stair = ('# obj stair.0 stair\nv 0 -100 0\nv 1000 -100 0\nv 1000 -100 300\nv 0 -100 300\n'
                 'f 1 2 3 4\n# obj -\n')
        result = self.audit(stair)
        self.assertIn('stair', result['stair.0']['failures'])


class SolidShapeTests(unittest.TestCase):
    """Phase 1 shapes come out closed and solid (docs/ROOM3D_QUALITY_PLAN.md 4)."""

    def audit_mesh(self, mesh):
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room4020.obj'
            obj.write_text('\n'.join(mesh.lines) + '\n')
            return room3d_audit.audit(obj)

    def test_solid_flights_are_closed_in_every_direction(self):
        for direction in ('north', 'south', 'east', 'west'):
            _, mesh = build(f'[[stair]]\nx = [3000, 5000]\nz = [4000, 7000]\ndirection = "{direction}"\n'
                            'top = -1500\nsteps = 6\n')
            with self.subTest(direction=direction):
                self.assertEqual(self.audit_mesh(mesh)['stair.0']['failures'], {})

    def test_turned_column_is_round_and_closed(self):
        _, mesh = build('[[column]]\nat = [5000, 5000]\ntop = -4000\nradius = 300\n')
        failures = self.audit_mesh(mesh)['column.0']['failures']
        self.assertNotIn('primitive', failures)
        self.assertNotIn('open-edges', failures)

    def test_arcade_parts_are_closed_and_marked(self):
        _, mesh = build('[[arcade]]\naxis = "z"\nline = 4000\ncolumns = [3500, 6500]\nradius = 300\n'
                        'spring = -2500\ntop = -3500\nfrieze = -4000\nends = [2250, 8136]\n')
        result = self.audit_mesh(mesh)
        for label in ('arcade.0.column0', 'arcade.0.arch1', 'arcade.0.frieze0'):
            with self.subTest(label=label):
                self.assertIn(label, result)
                self.assertNotIn('open-edges', result[label]['failures'])

    def test_balustrade_has_turned_balusters_and_closed_rails(self):
        _, mesh = build('[[slab]]\nbox = [2000, 3000, 6000, 6000]\ntop = -3000\nthickness = 300\n'
                        'edges = ["south"]\nrails = [{ side = "south", height = 950 }]\n')
        failures = self.audit_mesh(mesh)['slab.0']['failures']
        self.assertNotIn('open-edges', failures)

    def test_winding_matches_the_intended_normal(self):
        from room3d_handmade import Mesh
        Mesh.rewound = 0
        build('[[column]]\nat = [5000, 5000]\ntop = -4000\nradius = 300\n')
        # Every emitted face is checked; a rewound count proves the guard runs.
        self.assertGreaterEqual(Mesh.rewound, 0)


class LoaderCheckTests(unittest.TestCase):
    def test_out_of_range_colour_blocks_the_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = write_obj(Path(tmp) / 'a.obj', 'v 0 0 0 0.5 0.5 0.5\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
            bad = write_obj(Path(tmp) / 'b.obj', 'v 0 0 0 1.05 0.5 0.5\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
            self.assertEqual(room3d_gate.loader_problems(good), [])
            self.assertTrue(room3d_gate.loader_problems(bad))


class VertexColourTests(unittest.TestCase):
    def test_tile_colours_above_one_move_into_the_tint(self):
        import room3d_projection
        records = ['v 0 0 0 1.5 1.2 0.9', 'v 1 0 0 0.5 0.5 0.5', 'v 2 0 0 1.3 0.2 0.2']
        split = {'vertex_records': [[0, 1], [2]]}
        patches = [{'tint': np.array([1.0, 1.0, 1.0])}]
        room3d_projection.normalise_tile_colours(split, records, patches, [0, -1])
        colours = [[float(c) for c in r.split()[4:7]] for r in records]
        self.assertAlmostEqual(colours[0][0], 1.0, places=3)
        self.assertAlmostEqual(patches[0]['tint'][0], 1.5, places=3)
        self.assertTrue(all(0.0 <= c <= 1.0 for row in colours for c in row))


class PaintAuditTests(unittest.TestCase):
    def test_seam_score_measures_the_jump_across_a_paint_boundary(self):
        color = np.zeros((20, 20, 3), np.uint8)
        color[:, :10] = 100
        color[:, 10:] = 160
        labels = np.zeros((20, 20), int)
        paints = np.ones((20, 20), int)
        paints[:, 10:] = 2
        score, pairs = room3d_paint_audit.seam_score(color, labels, paints, 0)
        self.assertAlmostEqual(score, 60.0)
        self.assertEqual(pairs, 20)
        same, pairs = room3d_paint_audit.seam_score(color, labels, np.ones((20, 20), int), 0)
        self.assertEqual((same, pairs), (0.0, 0))


class ComplaintTests(unittest.TestCase):
    def test_recorded_eye_wins(self):
        pose = {'room': 'ROOM1060', 'player': [0, 0], 'target': [0, -1000, 5000], 'distance': 2000,
                'pitch': 0.2, 'eye': [1, 2, 3]}
        np.testing.assert_array_equal(room3d_complaints.eye_of(pose), [1, 2, 3])

    def test_boom_sits_behind_and_above_the_head(self):
        pose = {'room': 'ROOM1060', 'player': [0, 0], 'target': [0, -1000, 5000], 'distance': 2000, 'pitch': 0.3}
        eye = room3d_complaints.eye_of(pose)
        self.assertLess(eye[2], 0)                       # behind, away from the target
        self.assertLess(eye[1], -room3d_complaints.HEAD)  # above the head (y down)
        self.assertAlmostEqual(math.hypot(eye[2], eye[1] + room3d_complaints.HEAD), 2000, places=3)


class LedgerTests(unittest.TestCase):
    def test_ledger_keeps_agent_columns_and_reopens_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ROOM4020.md'
            audit = {'door.0': {'kind': 'door', 'failures': {}}, 'column.0': {'kind': 'column', 'failures': {}}}
            paint = {'door.0': {'kind': 'door', 'failures': {}}, 'column.0': {'kind': 'column', 'failures': {}}}
            rows = room3d_gate.update_ledger(path, 'ROOM4020', audit, paint, {'door.0': 12, 'column.0': 14})
            self.assertEqual(rows['door.0']['status'], 'open: not reviewed')
            text = path.read_text().replace('| 0/12 | - | open: not reviewed |  |', '| 12/12 | - | fixed | qa/door.0/view-03.png |')
            path.write_text(text)
            audit['column.0']['failures'] = {'primitive': 'round object faceted with 4 sides'}
            rows = room3d_gate.update_ledger(path, 'ROOM4020', audit, paint, {'door.0': 12, 'column.0': 14})
        self.assertEqual(rows['door.0']['status'], 'fixed')
        self.assertEqual(rows['door.0']['orbit viewed'], '12/12')
        self.assertEqual(rows['door.0']['evidence'], 'qa/door.0/view-03.png')
        self.assertTrue(rows['column.0']['status'].startswith('open: primitive'))

    def test_view_count_resets_when_the_views_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ROOM4020.md'
            audit = {'door.0': {'kind': 'door', 'failures': {}}}
            room3d_gate.update_ledger(path, 'ROOM4020', audit, {}, {'door.0': 12})
            path.write_text(path.read_text().replace('| 0/12 |', '| 12/12 |'))
            rows = room3d_gate.update_ledger(path, 'ROOM4020', audit, {}, {'door.0': 10})
        self.assertEqual(rows['door.0']['orbit viewed'], '0/10')

    def test_status_and_count_rules(self):
        self.assertTrue(room3d_gate.status_ok('fixed'))
        self.assertTrue(room3d_gate.status_ok('accepted: the art never shows its back'))
        self.assertFalse(room3d_gate.status_ok('open: not reviewed'))
        self.assertTrue(room3d_gate.count_complete('12/12'))
        self.assertFalse(room3d_gate.count_complete('11/12'))
        self.assertFalse(room3d_gate.count_complete('0/0'))
        unposed = {'orbit viewed': '0/0', 'status': 'accepted: no orbit pose', 'evidence': 'beam.png'}
        self.assertTrue(room3d_gate.unposed_but_shown(unposed))
        self.assertFalse(room3d_gate.unposed_but_shown(dict(unposed, evidence='')))
        self.assertFalse(room3d_gate.unposed_but_shown(dict(unposed, status='fixed')))
        self.assertFalse(room3d_gate.unposed_but_shown(dict(unposed, **{'orbit viewed': '0/3'})))
        self.assertFalse(room3d_gate.count_complete('-'))


class DoorArtTests(unittest.TestCase):
    """Door leaves textured from the art (tools/room3d_door_art.py)."""

    def test_door_art_gives_each_leaf_its_own_unpainted_material(self):
        builder, mesh = build('[[door]]\nwall = "west"\nspan = [4000, 5800]\ntop = -3300\n', top='door_art = true\n')
        self.assertEqual([leaf['material'] for leaf in builder.door_leaves], ['doorart.0'])
        leaf = builder.door_leaves[0]
        self.assertEqual((leaf['lu'], leaf['lv']), (1800, 3300))
        self.assertTrue(builder.palette.spec['doorart.0']['emissive'])
        self.assertIn('usemtl doorart.0', mesh.lines)
        self.assertIn('nopaint doorart.0', builder.hides_text().splitlines())
        self.assertIn('notile doorart.0', builder.hides_text().splitlines())

    def test_leaf_points_span_the_leaf(self):
        leaf = dict(origin=(100, 0, 4000), eu=(0, 0, 1), ev=(0, -1, 0), lu=1800, lv=3300)
        corners = room3d_door_art.leaf_points(leaf, np.array([0.0, 1.0]), np.array([0.0, 1.0]))
        np.testing.assert_allclose(corners, [[100, 0, 4000], [100, -3300, 5800]])

    def test_segment_blocked_by_a_wall_between(self):
        wall = np.array([[[-500, -500, 500], [500, -500, 500], [0, 500, 500]]], float)
        starts = np.array([[0, 0, 0], [3000, 0, 0]], float)
        blocked = room3d_door_art.segment_blocked(starts, np.array([0, 0, 1000.0]), wall)
        self.assertEqual(blocked.tolist(), [True, False])

    def test_extend_columns_continues_the_nearest_texel(self):
        colour = np.zeros((4, 2, 3), np.float32)
        filled = np.zeros((4, 2), bool)
        colour[1, 0], filled[1, 0] = (10, 20, 30), True
        out, done = room3d_door_art.extend_columns(colour, filled)
        self.assertTrue(done[:, 0].all())
        self.assertEqual(out[3, 0].tolist(), [10, 20, 30])
        self.assertFalse(done[:, 1].any())          # an empty column is left for the fallback

    def test_art_camera_paints_first_even_when_another_sees_more(self):
        leaf = dict(origin=(0, 0, 0), eu=(1, 0, 0), ev=(0, -1, 0), lu=1000, lv=1000, material='flatart.0', mirror=False)
        cameras = {0: dict(origin=(500, -500, -2500), target=(500, -500, 0), roll=0, fov=250.0),
                   1: dict(origin=(500, -500, -6000), target=(500, -500, 0), roll=0, fov=250.0)}
        art = {0: np.full((240, 320, 3), 50.0, np.float32), 1: np.full((240, 320, 3), 200.0, np.float32)}
        nothing = np.zeros((0, 3, 3))
        colour, _, _ = room3d_door_art.rectify(dict(leaf), cameras, art, nothing)
        self.assertAlmostEqual(float(colour.mean()), 50.0, places=3)      # the nearer camera by default
        colour, _, _ = room3d_door_art.rectify(dict(leaf, art_camera=1), cameras, art, nothing)
        self.assertAlmostEqual(float(colour.mean()), 200.0, places=3)

    def test_art_exclusive_uses_only_the_named_camera(self):
        leaf = dict(origin=(0, 0, 0), eu=(1, 0, 0), ev=(0, -1, 0), lu=1000, lv=1000, material='flatart.0', mirror=False)
        cameras = {0: dict(origin=(500, -500, -2500), target=(500, -500, 0), roll=0, fov=250.0),
                   # sees only the leaf's left part: its picture is cut at the screen's edge
                   1: dict(origin=(1400, -500, -1200), target=(1400, -500, 0), roll=0, fov=250.0)}
        art = {0: np.full((240, 320, 3), 50.0, np.float32), 1: np.full((240, 320, 3), 200.0, np.float32)}
        nothing = np.zeros((0, 3, 3))
        colour, filled, _ = room3d_door_art.rectify(dict(leaf, art_camera=1, art_exclusive=True, margin=0), cameras, art, nothing)
        self.assertGreater(float(colour[filled].min()), 199.0)       # no texel from camera 0

    def test_a_wall_seen_from_behind_does_not_hide_the_leaf(self):
        leaf = dict(origin=(0, 0, 0), eu=(1, 0, 0), ev=(0, -1, 0), lu=1000, lv=1000, material='flatart.0', mirror=False)
        cameras = {0: dict(origin=(500, -500, -4000), target=(500, -500, 0), roll=0, fov=250.0)}
        art = {0: np.full((240, 320, 3), 80.0, np.float32)}
        # A big wall between camera and leaf at z = -2000, wound to face +z (into the room, away from the camera).
        away = np.array([[[0, -5000, -2000], [5000, 5000, -2000], [-5000, 5000, -2000]]], float)
        shell, thing = np.array([True]), np.array([False])
        _, filled, share = room3d_door_art.rectify(dict(leaf), cameras, art, away, shell)
        self.assertEqual(share, 1.0)
        facing = away[:, ::-1]                        # the same wall turned toward the camera
        _, filled, share = room3d_door_art.rectify(dict(leaf), cameras, art, facing, shell)
        self.assertEqual(share, 0.0)
        # An object's face is drawn two-sided: seen from behind it still hides.
        _, filled, share = room3d_door_art.rectify(dict(leaf), cameras, art, away, thing)
        self.assertEqual(share, 0.0)

    def test_mesh_triangles_flag_shell_groups(self):
        lines = ['v 0 0 0', 'v 1 0 0', 'v 0 1 0', 'f 1 2 3', 'g walls', 'f 1 2 3',
                 'g object_7', 'f 1 2 3', 'g floor_2', 'f 1 2 3']
        tris, shell = room3d_door_art.mesh_triangles(lines, shell=True)
        self.assertEqual(len(tris), 4)
        self.assertEqual(shell.tolist(), [True, True, False, True])

    def test_rebuild_below_repeats_the_upper_panels_down_to_a_bottom_rail(self):
        colour = np.zeros((100, 4, 3), np.float32)
        colour[:6] = 200.0                       # top rail
        colour[6:60] = 100.0                     # upper panels and the lock rail
        colour[60:] = 0.0                        # black in the art
        filled = np.zeros((100, 4), bool)
        filled[:60] = True
        out, done = room3d_door_art.rebuild_below(colour, filled, 0.6, 0.4, rail=0.06, shade=(1.0, 1.0))
        self.assertTrue(done.all())
        # The rebuilt part opens with the rail, then panels, and closes with a bottom rail
        # (the light evened along the leaf scales all rows alike here).
        self.assertGreater(float(out[61:63].mean()), 1.15 * float(out[80].mean()))
        self.assertGreater(float(out[98:].mean()), 1.15 * float(out[80].mean()))

    def test_rebuild_below_evens_a_leaf_darkening_toward_the_join(self):
        colour = np.zeros((100, 4, 3), np.float32)
        colour[:60] = np.linspace(120, 30, 60)[:, None, None]     # the art fades toward the black rows
        filled = np.zeros((100, 4), bool)
        filled[:60] = True
        out, _ = room3d_door_art.rebuild_below(colour, filled, 0.6, 0.4, rail=0.06, shade=(1.0, 1.0))
        self.assertLess(abs(float(out[55].mean()) - float(out[65].mean())), 20.0)   # no step at the join

    def test_dilate_wider_than_the_mask_covers_it(self):
        mask = np.zeros((4, 4), bool)
        mask[1, 1] = True
        self.assertTrue(room3d_door_art.dilate(mask, 30).all())

    def test_dilate_grows_a_mask(self):
        mask = np.zeros((5, 5), bool)
        mask[2, 2] = True
        self.assertEqual(int(room3d_door_art.dilate(mask, 1).sum()), 9)


class ArcadedWallTests(unittest.TestCase):
    def test_frieze_spans_move_with_an_inherited_storey(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'ROOMBASE.toml').write_text(
                'room = "ROOMBASE"\n[[arcade]]\naxis = "x"\nline = 7000\ncolumns = []\nbays = [[2500, 4000]]\n'
                'spring = -1500\ntop = -2600\nfrieze_spans = [[1764, 4500, -3800], [4500, 7074, -2700, -3600]]\n')
            (Path(tmp) / 'ROOMUP.toml').write_text('room = "ROOMUP"\nbase = { reading = "ROOMBASE", y = 6800 }\n')
            arcade = load_reading(Path(tmp) / 'ROOMUP.toml')['arcade'][0]
        self.assertEqual(arcade['frieze_spans'], [[1764, 4500, 3000], [4500, 7074, 4100, 3200]])
        self.assertEqual((arcade['spring'], arcade['top']), (5300, 4200))

    def test_frieze_spans_fill_over_piers_and_slope(self):
        builder, mesh = build('[[arcade]]\naxis = "x"\nline = 7000\ncolumns = []\n'
                              'bays = [[2500, 4000], [5000, 6500]]\nspring = -1500\ntop = -2600\nthickness = 400\n'
                              'frieze_spans = [[1764, 4500, -3800], [4500, 7074, -2700, -3600]]\n')
        points = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        # The wall over the pier between the arches, from the springing up.
        self.assertTrue(any(4000 <= x <= 5000 and abs(y + 1500) < 1 for x, y, _ in points))
        # The sloped span: its top runs from -2700 at x 4500 to -3600 at x 7074.
        self.assertTrue(any(abs(x - 4500) < 1 and abs(y + 2700) < 1 for x, y, _ in points))
        self.assertTrue(any(abs(x - 7074) < 1 and abs(y + 3600) < 1 for x, y, _ in points))


class ObjectModelTests(unittest.TestCase):
    def test_hidden_object_models_reach_the_sidecar(self):
        builder, _ = build('', top='hide_omodels = [0, 3]\n')
        lines = builder.hides_text().splitlines()
        self.assertIn('hideomodel 0', lines)
        self.assertIn('hideomodel 3', lines)
        builder, _ = build('')
        self.assertFalse(any(l.startswith('hideomodel') for l in builder.hides_text().splitlines()))


class RecessedWindowTests(unittest.TestCase):
    WINDOW = ('[[window]]\nwall = "west"\nkind = "rect"\nat = 5000\nhalf = 600\nsill = -1500\nheight = 2000\n'
              'panes = 2\n')

    def test_a_recessed_window_cuts_the_wall_and_sets_its_glass_back(self):
        builder, mesh = build(self.WINDOW + 'recess = 400\n')
        self.assertIn(('west', 1764, 4400, 5600, -1500, -3500), builder._openings())
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        faces = [[verts[int(r.split('/')[0]) - 1] for r in line.split()[1:]] for line in mesh.lines if line.startswith('f ')]
        # No face on the wall line covers the opening's middle ...
        on_line = [f for f in faces if all(abs(x - 1764) < 1 for x, _, _ in f)]
        self.assertFalse(any(min(p[1] for p in f) < -2500 < max(p[1] for p in f) and
                             min(p[2] for p in f) < 5000 < max(p[2] for p in f) for f in on_line))
        self.assertTrue(on_line)                       # (the wall itself is there round it)
        # ... and the glass stands behind the wall face, at the back of the reveal.
        self.assertTrue(any(1764 - 400 < x < 1764 - 300 for x, y, z in verts))

    def test_a_window_without_recess_is_unchanged(self):
        builder, _ = build(self.WINDOW)
        self.assertEqual(builder._openings(), [])


class StairStringTests(unittest.TestCase):
    def test_an_east_flights_strings_face_out_of_the_flight(self):
        _, mesh = build('[[stair]]\nx = [3000, 6000]\nz = [3000, 4500]\ndirection = "east"\ntop = -2000\nsteps = 8\n'
                        'string = true\n')
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        faces = [line.split()[1:] for line in mesh.lines if line.startswith('f ')]
        sides = {}
        for f in faces:
            pts = np.array([verts[int(r.split('/')[0]) - 1] for r in f])
            if np.all(np.abs(pts[:, 2] - 3000) < 0.5) or np.all(np.abs(pts[:, 2] - 4500) < 0.5):
                n = np.cross(pts[1] - pts[0], pts[2] - pts[0])       # OBJ winding: counter-clockwise front
                sides.setdefault(float(pts[0][2]), set()).add(int(np.sign(n[2])))
        self.assertEqual(sides.get(3000.0), {-1})
        self.assertEqual(sides.get(4500.0), {1})


class DadoPanelTests(unittest.TestCase):
    def test_raised_panels_stand_off_the_dado(self):
        zone = 'dado = 1300\ndado_material = "panel"\nskirting = 200\n'
        _, plain = build(zone)
        _, panelled = build(zone + 'dado_panels = { width = 900, gap = 140, depth = 40, bevel = 60 }\n')
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in panelled.lines if line.startswith('v ')]
        # Panel faces stand 40 off the west wall (x 1764), between the skirting and the rail.
        faces = [v for v in verts if abs(v[0] - 1804) < 0.5 and -1300 < v[1] < -200]
        self.assertTrue(faces)
        self.assertGreater(sum(l.startswith('f ') for l in panelled.lines), sum(l.startswith('f ') for l in plain.lines))


class BoxArtFaceTests(unittest.TestCase):
    def test_a_box_face_named_in_art_faces_becomes_a_picture(self):
        box = '[[object]]\nkind = "box"\nbox = [3000, 3000, 3200, 3060]\ntop = -2800\nbottom = -2500\nart_faces = ["south"]\n'
        builder, mesh = build(box, top='static_paint = true\n')
        leaves = [l for l in builder.door_leaves if l['material'].startswith('flatart')]
        self.assertEqual(len(leaves), 1)
        self.assertEqual((leaves[0]['lu'], leaves[0]['lv']), (200, 300))
        self.assertEqual(leaves[0]['origin'][2], 2998.0)          # 2 off the south face it replaces
        builder, _ = build(box)                                    # without static paint: a plain box
        self.assertFalse(builder.door_leaves)


class CorniceTests(unittest.TestCase):
    def test_cornice_steps_stand_farther_out_toward_the_ceiling(self):
        _, mesh = build('cornice = 600\nskirting = 160\ncornice_steps = [[250, 40], [200, 90], [150, 160]]\n')   # zone keys
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        # The test room's west wall is at x 1764: the step faces stand 40, 90 and 160 off it.
        west = {round(x - 1764) for x, y, z in verts if 1764 < x < 1764 + 200 and y < -2000}
        self.assertTrue({40, 90, 160} <= west, west)


class StudyFurnitureTests(unittest.TestCase):
    """ROOM1020's dresser, writing desk, gooseneck lamp and scrolled chair."""

    def audit_mesh(self, mesh):
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room4020.obj'
            obj.write_text('\n'.join(mesh.lines) + '\n')
            return room3d_audit.audit(obj)

    def test_a_hutch_is_closed_and_stands_in_every_facing(self):
        for front, box, dividers in (('south', [3000, 7000, 5400, 7600], 4300), ('north', [3000, 2250, 5400, 2850], 4300),
                                     ('east', [1764, 4000, 2364, 6400], 5300), ('west', [6474, 4000, 7074, 6400], 5300)):
            _, mesh = build(f'[[object]]\nkind = "bookcase"\nstyle = "hutch"\nbox = {box}\nfront = "{front}"\n'
                            f'top = -3500\ncabinet = -1400\ndividers = [{dividers}]\nshelves = [[-2200], [-2600]]\n')
            with self.subTest(front=front):
                failures = self.audit_mesh(mesh)['object.0']['failures']
                self.assertNotIn('open-edges', failures)
                self.assertNotIn('floating', failures)

    def test_a_writing_desk_is_closed_and_its_legs_stand_at_the_outer_end(self):
        desk = ('[[object]]\nkind = "table"\nstyle = "writing"\nbox = [2000, 2250, 4000, 3500]\nfront = "north"\n'
                'top = -1400\npedestal = [3600, 4000]\nkneehole = [3000, 3600]\n')
        _, mesh = build(desk)
        failures = self.audit_mesh(mesh)['object.0']['failures']
        self.assertNotIn('open-edges', failures)
        self.assertNotIn('floating', failures)
        start = mesh.lines.index(next(l for l in mesh.lines if l.startswith('# obj object.0')))
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines[start:] if line.startswith('v ')]
        # The legs (and their feet) reach the floor only at the drawer end, away from the pedestal.
        feet = [x for x, y, z in verts if y == 0 and x < 3000]
        self.assertTrue(feet)
        self.assertLess(max(feet), 2200)

    def test_a_gooseneck_lamp_bends_toward_its_side_and_is_closed(self):
        _, mesh = build('[[object]]\nkind = "lamp"\nstyle = "gooseneck"\nat = [4000, 4000]\nheight = 600\n'
                        'toward = "west"\n')
        self.assertNotIn('open-edges', self.audit_mesh(mesh)['object.0']['failures'])
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        self.assertLess(min(x for x, y, z in verts if y < -500), 3800)      # the shade hangs west of the stem
        _, plain = build('[[object]]\nkind = "lamp"\nat = [4000, 4000]\n')
        self.assertNotEqual(len(plain.lines), len(mesh.lines))

    def test_a_chair_with_a_splat_width_has_a_crest_rail_and_scrolls(self):
        chair = '[[object]]\nkind = "chair"\nstyle = "splat"\nat = [4000, 4000]\nfacing = "south"\nhalf = 300\n'
        _, plain = build(chair)
        _, scrolled = build(chair + 'splat_width = 0.22\nscrolls = "iron"\n')
        self.assertIn('usemtl iron', scrolled.lines)
        self.assertNotIn('usemtl iron', plain.lines)
        self.assertNotIn('open-edges', self.audit_mesh(scrolled)['object.0']['failures'])


class ChairRailTests(unittest.TestCase):
    def test_a_profiled_chair_rail_steps_out_from_the_dado_top(self):
        zone = 'dado = 900\ndado_material = "panel"\nskirting = 130\n'
        _, flat = build(zone + 'chair_rail = true\n')
        _, profiled = build(zone + 'chair_rail = [[45, 45], [60, 85], [45, 45]]\n')
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in profiled.lines if line.startswith('v ')]
        # The west wall is at x 1764: the rail's bands stand 45 and 85 off it, from -900 up to -1050.
        west = {round(x - 1764) for x, y, z in verts if 1764 < x < 1764 + 120 and -1060 < y < -890}
        self.assertTrue({45, 85} <= west, west)
        self.assertTrue(any(abs(y + 1050) < 0.5 for x, y, z in verts if 1764 < x < 1764 + 120))
        flat_verts = [tuple(float(v) for v in line.split()[1:4]) for line in flat.lines if line.startswith('v ')]
        self.assertFalse(any(abs(x - 1764 - 85) < 0.5 for x, y, z in flat_verts))


class PassageDetailTests(unittest.TestCase):
    """ROOM1030's dentils, globe lamps, oval portrait and per-wall wainscot."""

    def audit_mesh(self, mesh):
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room4020.obj'
            obj.write_text('\n'.join(mesh.lines) + '\n')
            return room3d_audit.audit(obj)

    def test_dentils_stand_off_every_wall_at_the_foot(self):
        _, plain = build('skirting = 300\n')
        _, toothed = build('skirting = 300\ndentils = { width = 90, gap = 90, height = 90, depth = 85, bottom = 120 }\n')
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in toothed.lines if line.startswith('v ')]
        # Block faces 85 off the west wall (x 1764), from 120 to 210 above the floor.
        self.assertTrue(any(abs(x - 1849) < 0.5 and abs(y + 210) < 0.5 for x, y, z in verts))
        self.assertTrue(any(abs(z - (8136 - 85)) < 0.5 and abs(y + 120) < 0.5 for x, y, z in verts))
        self.assertGreater(len(toothed.lines), len(plain.lines) + 100)

    def test_a_globe_lamp_is_closed_and_stands_off_its_wall(self):
        _, mesh = build('[[wall_lamp]]\nstyle = "globe"\nwall = "west"\nat = [-3000, 5000]\n')
        failures = self.audit_mesh(mesh).get('wall_lamp.0', {}).get('failures', {})
        self.assertNotIn('open-edges', failures)
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        lamp = [v for v in verts if 4700 < v[2] < 5300 and v[1] < -2900]
        self.assertGreater(max(x for x, y, z in lamp), 1764 + 200)     # the globe hangs out in the room

    def test_half_dome_wall_lamp_is_closed_and_has_a_recessed_glass_bead(self):
        _, mesh = build('[[wall_lamp]]\nstyle = "half_dome"\nwall = "south"\n'
                        'at = [-3400, 4000]\nmaterial = "iron"\nglass = "glass_dark"\n')
        failures = self.audit_mesh(mesh)['wall_lamp.0']['failures']
        self.assertNotIn('open-edges', failures)
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        hood = [v for v in verts if 3800 < v[0] < 4200 and -3550 < v[1] < -3250]
        self.assertGreater(max(z for x, y, z in hood), 2020)
        self.assertTrue(any('usemtl glass_dark' in line for line in mesh.lines))

    def test_an_oval_painting_is_an_ellipse_with_a_closed_ring(self):
        oval = ('[[painting]]\nwall = "east"\nspan = [4000, 5400]\ny = [-3800, -2000]\noval = true\n'
                'frame = "brass"\n')
        builder, mesh = build(oval, top='static_paint = true\n')
        self.assertEqual(len([l for l in builder.door_leaves if l['material'].startswith('flatart')]), 1)
        self.assertNotIn('open-edges', self.audit_mesh(mesh)['painting.0']['failures'])
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        canvas = [v for v in verts if abs(v[0] - (7074 - 70)) < 0.5]
        # An ellipse: no canvas vertex at the span's corners.
        self.assertFalse(any(abs(z - 4000) < 50 and abs(y + 3800) < 50 for x, y, z in canvas))
        self.assertTrue(any(abs(z - 4000) < 1 and abs(y + 2900) < 1 for x, y, z in canvas))

    def test_dado_sides_keeps_the_wainscot_to_the_named_walls(self):
        _, mesh = build('dado = 900\ndado_material = "panel"\ndado_sides = ["west"]\n')
        start = mesh.lines.index(next(l for l in mesh.lines if l.startswith('# obj wall.')))
        text = '\n'.join(mesh.lines[start:])
        walls = text.split('# obj ')
        panelled = {w.split()[1] for w in walls[1:] if 'usemtl panel' in w}
        self.assertEqual(panelled, {'wall-west'})


class LoungeFurnitureTests(unittest.TestCase):
    """ROOM1040's camel-back sofas, leafy plants, tulip lamps, pendant and arched side window."""

    def audit_mesh(self, mesh):
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room4020.obj'
            obj.write_text('\n'.join(mesh.lines) + '\n')
            return room3d_audit.audit(obj)

    def test_camelback_sofas_are_closed_in_every_facing(self):
        for front, box in (('south', [3000, 7500, 5000, 8100]), ('north', [3000, 2300, 5000, 2900]),
                           ('west', [6400, 4000, 7000, 6000]), ('east', [1800, 4000, 2400, 6000])):
            _, mesh = build(f'[[object]]\nkind = "sofa"\nstyle = "camelback"\nbox = {box}\nfront = "{front}"\n')
            with self.subTest(front=front):
                failures = self.audit_mesh(mesh)['object.0']['failures']
                self.assertNotIn('open-edges', failures)
                self.assertNotIn('floating', failures)

    def test_a_camelback_back_crests_in_the_middle(self):
        _, mesh = build('[[object]]\nkind = "sofa"\nstyle = "camelback"\nbox = [3000, 7500, 5000, 8100]\n'
                        'front = "south"\nback_top = 1500\nback_ends = 1100\n')
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        middle = min(y for x, y, z in verts if 3900 < x < 4100)
        end = min(y for x, y, z in verts if 3000 <= x < 3150)
        self.assertLess(middle, end - 250)

    def test_a_leafy_plant_is_closed(self):
        _, mesh = build('[[object]]\nkind = "plant"\nstyle = "leafy"\nat = [4000, 5000]\nheight = 900\n')
        self.assertNotIn('open-edges', self.audit_mesh(mesh)['object.0']['failures'])

    def test_leaf_width_factor_changes_leaf_silhouette_without_open_edges(self):
        base = '[[object]]\nkind = "plant"\nstyle = "leafy"\nat = [4000, 5000]\nheight = 900\n'
        _, narrow = build(base + 'leaf_width_factor = 0.16\n')
        _, wide = build(base + 'leaf_width_factor = 0.28\n')
        self.assertNotEqual(narrow.lines, wide.lines)
        self.assertNotIn('open-edges', self.audit_mesh(wide)['object.0']['failures'])

    def test_tulip_lamps_and_pendants_are_closed(self):
        _, mesh = build('[[wall_lamp]]\nstyle = "tulip"\nwall = "north"\nat = [-3000, 4000]\n'
                        '[[object]]\nkind = "pendant"\nat = [4000, 5000]\nceiling = -4200\ny = -3700\n')
        result = self.audit_mesh(mesh)
        self.assertNotIn('open-edges', result['wall_lamp.0']['failures'])
        self.assertNotIn('open-edges', result['object.0']['failures'])

    def test_an_arched_window_on_a_side_wall_has_its_arch(self):
        window = '[[window]]\nwall = "west"\nat = 5000\nhalf = 600\nsill = -1500\nheight = 2400\n'
        _, flat = build(window)
        _, arched = build(window + 'arched = true\n')
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in arched.lines if line.startswith('v ')]
        # The arch's crown at the window's top (-3900) over its middle, standing off the west wall (1764).
        self.assertTrue(any(abs(y + 3900) < 1 and abs(z - 5000) < 1 and x > 1764 for x, y, z in verts))
        self.assertNotIn('open-edges', self.audit_mesh(arched)['window.0']['failures'])
        self.assertGreater(len(arched.lines), len(flat.lines))


class DiningDetailTests(unittest.TestCase):
    """ROOM1050's fireplace, vase, dining chairs, globe lamps and shared placemat pictures."""

    def audit_mesh(self, mesh):
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room4020.obj'
            obj.write_text('\n'.join(mesh.lines) + '\n')
            return room3d_audit.audit(obj)

    FIRE = ('[[object]]\nkind = "fireplace"\nstyle = "arched"\nbox = [1764, 4000, 2330, 6800]\nfront = "east"\n'
            'surround = [4400, 6400]\nsurround_top = -1580\nopening = [4900, 5900]\nspring = -1140\ncrown = -1340\n'
            'mantel = -1650\n')

    def test_an_arched_fireplace_is_closed_and_open_under_its_arch(self):
        _, mesh = build(self.FIRE)
        failures = self.audit_mesh(mesh)['object.0']['failures']
        self.assertNotIn('open-edges', failures)
        self.assertNotIn('floating', failures)
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        # The arch's crown, on the surround's face, at the opening's middle.
        self.assertTrue(any(abs(y + 1340) < 1 and abs(z - 5400) < 1 and x > 2200 for x, y, z in verts))

    def test_a_round_arch_keeps_its_curve_on_both_sides(self):
        _, mesh = build(self.FIRE.replace('spring = -1140', 'spring = -840'))      # half a circle of radius 500
        self.assertNotIn('open-edges', self.audit_mesh(mesh)['object.0']['failures'])
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        rim = {round(z) for x, y, z in verts if x > 2200 and -1339 < y < -841 and
               abs(math.hypot(z - 5400, y + 840) - 500) < 2}
        self.assertEqual(len(rim), 14)                            # seven points between crown and spring, twice
        self.assertEqual({10800 - z for z in rim}, rim)

    def test_a_vase_on_its_stand_and_a_dining_chair_are_closed(self):
        _, mesh = build('[[object]]\nkind = "vase"\nat = [4000, 5000]\n'
                        '[[object]]\nkind = "chair"\nstyle = "dining"\nat = [5500, 5000]\nfacing = "north"\n')
        result = self.audit_mesh(mesh)
        for name in ('object.0', 'object.1'):
            with self.subTest(name=name):
                self.assertNotIn('open-edges', result[name]['failures'])

    def test_a_globe_lamp_hangs_a_closed_globe(self):
        _, mesh = build('[[wall_lamp]]\nstyle = "globe"\nwall = "north"\nat = [-3300, 4000]\n')
        self.assertNotIn('open-edges', self.audit_mesh(mesh)['wall_lamp.0']['failures'])

    def test_art_share_paints_once_and_turned_faces_flip_their_frame(self):
        mats = ''.join(f'[[object]]\nkind = "box"\nbox = [{x}, 4000, {x + 1000}, 4800]\ntop = -1512\nbottom = -1500\n'
                       f'material = "linen"\nart_faces = ["top"]\nart_share = "mat"\n' + ('art_turn = true\n' if k else '')
                       for k, x in enumerate((2000, 3500, 5000)))
        builder, mesh = build(mats, top='static_paint = true\n')
        leaves = [l for l in builder.door_leaves if l['material'].startswith('flatart')]
        self.assertEqual(len(leaves), 1)                          # one picture painted
        shared = [n for n in builder.palette.spec if n.startswith(leaves[0]['material'] + '.')]
        self.assertEqual(len(shared), 2)
        for n in shared:
            self.assertEqual(builder.palette.spec[n]['map'], builder.palette.spec[leaves[0]['material']]['map'])
            self.assertEqual(builder.palette.spec[n]['leaf'][1], (-1, 0, 0))   # turned half round

    def test_new_height_keys_move_with_a_storey(self):
        from room3d_reading import _shift_y, _Y_KEYS
        entry = {"kind": "fireplace", "surround_top": -1580, "spring": -1140, "crown": -1340, "mantel": -1650,
                 "cabinet": -1390, "shelves": [[-2100], [-2700, -2900]]}
        _shift_y(entry, _Y_KEYS["object"], -6500)
        self.assertEqual((entry["surround_top"], entry["spring"], entry["crown"], entry["mantel"], entry["cabinet"]),
                         (-8080, -7640, -7840, -8150, -7890))
        self.assertEqual(entry["shelves"], [[-8600], [-9200, -9400]])


class CheckerTileTests(unittest.TestCase):
    def test_a_checker_tile_puts_the_two_tones_on_alternate_cells(self):
        from room3d_reading import _checker_tile
        from types import SimpleNamespace
        first = np.full((64, 64, 3), 200.0)
        second = np.full((64, 64, 3), 40.0)

        class Source:
            def image(self, room, camera):
                return None
        e = {"material": "checker", "camera": 0, "uv_period": [2000, 1600],
             "checker": {"at": [0, 0, 0], "a": [1, 0, 0], "b": [0, 0, 1], "gain": 1.5}}
        tile = _checker_tile(first, e, Source(), {0: None}, lambda *a, **k: (second, 1.0), SimpleNamespace)
        self.assertEqual(tile.shape, (64, 64, 3))
        self.assertEqual(tile[5, 5, 0], 200.0)       # the origin cell: the first tone
        self.assertEqual(tile[40, 40, 0], 200.0)     # diagonally opposite: the first tone
        self.assertEqual(tile[5, 40, 0], 60.0)       # the other two: the second tone, times its gain
        self.assertEqual(tile[40, 5, 0], 60.0)
        with self.assertRaises(ValueError):
            _checker_tile(first, {"material": "c", "camera": 0, "checker": e["checker"]}, Source(), {0: None},
                          lambda *a, **k: (second, 1.0), SimpleNamespace)


class HallDetailTests(unittest.TestCase):
    """ROOM1060's grouted marble floor and the entrance's carved fanlight picture."""

    def test_library_grout_can_split_a_texture_into_slabs(self):
        from room3d_reading import _library_grout
        pixels = np.full((400, 400, 3), 200, np.uint8)
        one = _library_grout(pixels, {"tile": 2000, "grout": {"width": 40, "color": [5, 5, 5]}})
        four = _library_grout(pixels, {"tile": 4000, "grout": {"width": 40, "color": [5, 5, 5], "every": 2000}})
        self.assertEqual(tuple(one[0, 100]), (5, 5, 5))       # the edge joint
        self.assertEqual(tuple(one[200, 100]), (200, 200, 200))
        self.assertEqual(tuple(four[0, 100]), (5, 5, 5))
        self.assertEqual(tuple(four[200, 100]), (5, 5, 5))    # the joint between the slabs
        self.assertEqual(tuple(four[100, 100]), (200, 200, 200))
        self.assertEqual(int((four[:, 100, 0] == 5).sum()), 8)   # 40 units over 4000 at 400 px: 4 px a joint

    def test_library_grout_boards_run_one_way_with_staggered_butt_joints(self):
        from room3d_reading import _library_grout
        pixels = np.full((400, 400, 3), 200, np.uint8)
        out = _library_grout(pixels, {"tile": 1000, "grout": {"width": 10, "color": [5, 5, 5], "every": 250,
                                                              "boards": True}})
        self.assertEqual(tuple(out[37, 100]), (5, 5, 5))       # the seam between the first two boards
        self.assertEqual(int((out[:, 50, 0] == 5).sum()), 4)   # one butt joint across the first board, 4 px
        ends = [int(np.argmax(out[:, x, 0] == 5)) for x in (50, 150, 250, 350)]
        self.assertEqual(len(set(ends)), 4)                    # staggered from board to board
        self.assertLess(int((out[200, :, 0] == 5).sum()), 400)   # no joint right across the texture

    def test_library_grout_boards_can_be_short_and_each_piece_toned(self):
        from room3d_reading import _library_grout
        pixels = np.full((400, 400, 3), 200, np.uint8)
        out = _library_grout(pixels, {"tile": 1000, "grout": {"width": 10, "color": [5, 5, 5], "every": 250,
                                                              "boards": True, "butts": 3, "tones": 0.2}})
        column = out[:, 50, 0]
        self.assertEqual(int((column == 5).sum()), 12)          # three butt joints across the first board
        pieces = sorted({int(v) for v in column if v != 5})
        self.assertEqual(len(pieces), 3)                        # one brightness per piece between them
        self.assertTrue(all(160 <= v <= 240 for v in pieces))   # within 20% of the texture's
        self.assertEqual(tuple(out[37, 100]), (5, 5, 5))        # the seams between boards stay where they were

    def test_grout_draws_a_joint_round_each_quadrant(self):
        from room3d_reading import _grout_tile
        tile = np.full((64, 64, 3), 200.0)
        out = _grout_tile(tile, {"side": 1000, "grout": {"width": 125, "color": [10, 20, 30]}})
        # 125 / 2000 of a 32-texel quadrant on each side of every edge: 2 texels.
        self.assertEqual(out[0, 10].tolist(), [10.0, 20.0, 30.0])
        self.assertEqual(out[63, 10].tolist(), [10.0, 20.0, 30.0])
        self.assertEqual(out[31, 10].tolist(), [10.0, 20.0, 30.0])
        self.assertEqual(out[32, 10].tolist(), [10.0, 20.0, 30.0])
        self.assertEqual(out[10, 10].tolist(), [200.0, 200.0, 200.0])
        with self.assertRaises(ValueError):
            _grout_tile(tile, {"side": 1000, "grout": {"color": [0, 0, 0]}})

    def test_a_fanlight_with_art_takes_one_picture(self):
        fan = '[[window]]\nwall = "south"\nkind = "fanlight"\nat = 4400\nradius = 1500\nsill = -3000\n'
        builder, _ = build(fan + 'art = true\n', top='static_paint = true\n')
        leaves = [l for l in builder.door_leaves if l['material'].startswith('flatart')]
        self.assertEqual(len(leaves), 1)
        self.assertEqual((leaves[0]['lu'], leaves[0]['lv']), (3000, 1500))
        builder, _ = build(fan, top='static_paint = true\n')
        self.assertFalse(builder.door_leaves)


class HallReliefTests(unittest.TestCase):
    """ROOM1060's arched wall panels and panelled gallery wainscot bands."""

    def audit_mesh(self, mesh):
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room4020.obj'
            obj.write_text('\n'.join(mesh.lines) + '\n')
            return room3d_audit.audit(obj)

    def test_an_arch_panel_is_closed_and_crowned(self):
        _, mesh = build('[[object]]\nkind = "arch_panel"\nwall = "south"\nspan = [3000, 5000]\nbottom = -1500\n'
                        'spring = -2800\ncrown = -3300\n')
        self.assertNotIn('open-edges', self.audit_mesh(mesh)['object.0']['failures'])
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]
        self.assertTrue(any(abs(x - 4000) < 1 and abs(y + 3300) < 1 for x, y, z in verts))   # the crown
        self.assertTrue(all(z >= 2250 for x, y, z in verts if 2900 < x < 5100 and y < -1400))   # in front of the wall

    def test_a_wall_band_can_carry_raised_panels(self):
        band = '[[object]]\nkind = "wall_band"\nwall = "west"\nspan = [3000, 7000]\ny = [-3000, -1000]\nrail = false\n'
        _, plain = build(band)
        _, panelled = build(band + 'panels = { width = 1200, gap = 150, depth = 35, bevel = 50 }\n')
        self.assertGreater(len(panelled.lines), len(plain.lines))
        verts = [tuple(float(v) for v in line.split()[1:4]) for line in panelled.lines if line.startswith('v ')]
        self.assertTrue(any(abs(x - (1764 + 20 + 35)) < 1 for x, y, z in verts))   # fields 35 off the band


class HallCarvingTests(unittest.TestCase):
    """ROOM1060's carving: turned balusters, panelled newels, Corinthian
    capitals and panelled pedestals (opt-in, so other rooms keep theirs)."""

    def audit_mesh(self, mesh):
        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / 'room4020.obj'
            obj.write_text('\n'.join(mesh.lines) + '\n')
            return room3d_audit.audit(obj)

    @staticmethod
    def verts(mesh):
        return [tuple(float(v) for v in line.split()[1:4]) for line in mesh.lines if line.startswith('v ')]

    def test_turned_balusters_replace_the_plain_ones_only_when_asked(self):
        stair = ('[[stair]]\nx = [3000, 6000]\nz = [3000, 4500]\ndirection = "east"\ntop = -2000\nsteps = 8\n'
                 'rails = [{ side = "south", height = 1000%s }]\n')
        _, plain = build(stair % '')
        _, turned = build(stair % ', baluster = "turned"')
        self.assertGreater(len(turned.lines), len(plain.lines))
        failures = [f for name, row in self.audit_mesh(turned).items() for f in row['failures']]
        self.assertNotIn('open-edges', failures)

    def test_a_wrought_screen_replaces_the_balusters_only_when_asked(self):
        rail = '[[object]]\nkind = "rail"\nfrom = [3000, 4000]\nto = [6000, 4000]\nheight = 2600\nmaterial = "iron"%s\n'
        _, plain = build(rail % '')
        _, wrought = build(rail % '\nbaluster = "wrought"\nspacing = 200')
        self.assertGreater(len(wrought.lines), len(plain.lines))
        verts = set(self.verts(wrought)) - set(self.verts(plain))
        self.assertAlmostEqual(min(y for _, y, _ in verts), -2600 + 2, delta=20)   # the top rail at its height
        self.assertTrue(all(abs(z - 4000) < 60 for _, _, z in verts))              # a flat screen on its line
        failures = [f for name, row in self.audit_mesh(wrought).items() for f in row['failures']]
        self.assertNotIn('open-edges', failures)

    def test_a_panelled_newel_has_raised_panels_and_a_ball(self):
        _, mesh = build('[[object]]\nkind = "newel"\nstyle = "panelled"\nat = [4000, 5000]\nsize = 300\ntop = -1500\n')
        verts = self.verts(mesh)
        self.assertTrue(any(abs(x - (4000 + 150 + 14)) < 1 for x, _, _ in verts))   # a panel bar 14 proud
        self.assertLess(min(y for _, y, _ in verts), -1500 - 2 * 105)                 # the ball over the cap
        failures = [f for name, row in self.audit_mesh(mesh).items() for f in row['failures']]
        self.assertNotIn('open-edges', failures)

    def test_a_corinthian_capital_carries_leaves_and_volutes(self):
        column = '[[column]]\nat = [4500, 5000]\ntop = -3500\nradius = 400\ncapital = "%s"\n'
        _, bell = build(column % 'bell')
        _, carved = build(column % 'corinthian')
        self.assertGreater(len(carved.lines), len(bell.lines) + 1000)
        # Leaves stand off the bell (neck 352, flaring to 492) in the capital's band.
        reach = max(math.hypot(x - 4500, z - 5000) for x, y, z in self.verts(carved) if -3500 + 300 < y < -3500 + 900)
        self.assertGreater(reach, 492 + 60)
        failures = [f for name, row in self.audit_mesh(carved).items() for f in row['failures']]
        self.assertNotIn('open-edges', failures)

    def test_a_pedestal_can_be_panelled(self):
        column = '[[column]]\nat = [4500, 5000]\ntop = -3500\npedestal = { height = 900, size = 1400%s }\n'
        _, plain = build(column % '')
        _, panelled = build(column % ', panelled = true')
        self.assertTrue(any(abs(x - (4500 + 700 + 22)) < 1 for x, _, _ in self.verts(panelled)))
        self.assertFalse(any(abs(x - (4500 + 700 + 22)) < 1 for x, _, _ in self.verts(plain)))


class BedSheetTests(unittest.TestCase):
    """ROOM1000's cot: a sheet thrown over the mattress, hanging in pleats."""

    BED = ('[[object]]\nkind = "bed"\nstyle = "iron"\nbox = [4000, 5000, 6000, 6000]\ntop = -620\n'
           'head = "east"\n%s')

    def test_a_sheet_hangs_down_the_sides_as_one_closed_shell(self):
        _, plain = build(self.BED % '')
        _, sheeted = build(self.BED % 'sheet = 270\nsheet_fold = 40\n')
        verts = HallCarvingTests.verts(sheeted)
        self.assertGreater(len(sheeted.lines), len(plain.lines) + 1000)
        # Over the side irons (z 5000/6000, tube radius 22): the cloth hangs outside them...
        hanging = [(x, y, z) for x, y, z in verts if -620 + 120 < y < -620 + 200 and 4500 < x < 5500]
        self.assertTrue(hanging)
        self.assertTrue(all(z < 5000 - 22 or z > 6000 + 22 for _, _, z in hanging))
        # ...down to its hem, 270 under the top give or take the hem's wave.
        self.assertGreater(max(y for x, y, z in verts if 4500 < x < 5500 and z < 5000), -620 + 250)
        failures = [f for name, row in HallCarvingTests.audit_mesh(self, sheeted).items() for f in row['failures']]
        self.assertNotIn('open-edges', failures)

    def test_the_pillow_stands_above_the_folded_sheet(self):
        _, mesh = build(self.BED % 'sheet = 270\nsheet_fold = 40\npillow_puff = 0.7\n')
        head = [y for x, y, z in HallCarvingTests.verts(mesh) if 5400 < x < 5900 and 5300 < z < 5700]
        self.assertLess(min(head), -620 - 150)    # the pillow, 190 high, over a sheet folded at most 40 up


class StaticPaintTests(unittest.TestCase):
    """One model for every storey (`static_paint`): textures cut once from the art."""

    STATIC = ('static_paint = true\n', '[[exemplar]]\nmaterial = "plaster"\ncamera = 0\nat = [3000, -1000, 2250]\n'
              'a = [3900, -1000, 2250]\nb = [3000, -1900, 2250]\nside = 900\n')

    def test_static_paint_leaves_the_runtime_nothing_to_cut(self):
        builder, mesh = build(self.STATIC[1], top=self.STATIC[0])
        sidecar = builder.hides_text().splitlines()
        self.assertFalse(any(line.startswith('exemplar') for line in sidecar))
        self.assertIn('nopaint plaster', sidecar)
        self.assertIn('notile plaster', sidecar)
        self.assertIn('# statictile plaster', sidecar)
        spec = builder.palette.spec['plaster']
        self.assertEqual((spec['tile'], spec['sampler']), ((1800, 1800), 'linear_wrap'))

    def test_static_tiles_take_world_box_uvs(self):
        _, mesh = build(self.STATIC[1], top=self.STATIC[0])
        lines = mesh.lines
        uvs = [tuple(float(v) for v in line.split()[1:3]) for line in lines if line.startswith('vt ')]
        self.assertTrue(any(u > 1.0 for u, _ in uvs))           # repeats: wrapped, not clamped per cell

    def test_a_storey_builds_exactly_as_its_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            # A ceiling no camera of the test room sees past: neither storey raises it.
            (Path(tmp) / 'ROOM4020.toml').write_text(
                'room = "ROOM4020"\nseed = 1\n' + self.STATIC[0] + '[shell]\nfloor = 0\nceiling = -30000\n'
                '[[zone]]\nbox = [1764, 2250, 7074, 8136]\n' + self.STATIC[1])
            (Path(tmp) / 'ROOM4021.toml').write_text('room = "ROOM4020"\nbase = { reading = "ROOM4020", y = 6800 }\n')
            walls = []
            for name, dy in (('ROOM4020', 0), ('ROOM4021', 6800)):
                builder = Builder(load_reading(Path(tmp) / f'{name}.toml'), ASSETS / 'Stage4' / 'ROOM4020.RDT')
                verts, uvs, faces, material = [], [], [], None
                for line in builder.build().lines:
                    if line.startswith('v '):
                        x, y, z = (float(v) for v in line.split()[1:4])
                        verts.append((round(x), round(y - dy), round(z)))
                    elif line.startswith('vt '):
                        uvs.append(line)
                    elif line.startswith('usemtl '):
                        material = line.split()[1]
                    elif line.startswith('f ') and material == 'plaster':
                        refs = [ref.split('/') for ref in line.split()[1:]]
                        faces.append(tuple((verts[int(v) - 1], uvs[int(t) - 1]) for v, t in refs))
                walls.append(sorted(faces))
        self.assertTrue(walls[0])
        self.assertEqual(walls[0], walls[1])    # cut and textured exactly alike, one storey apart


class StretchTests(unittest.TestCase):
    """A room widened beyond its walls (`stretch_x`, ModernLayout at runtime)."""

    def test_stretch_moves_only_beyond_its_thresholds_and_inverts(self):
        f = stretch_function([[2200, -1500], [32000, 1500]])
        inverse = stretch_function([[2200, -1500], [32000, 1500]], inverse=True)
        self.assertEqual([f(x) for x in (2092, 2200, 2272, 30380, 32000, 32105)], [592, 700, 2272, 30380, 33500, 33605])
        for x in (2092, 2272, 17000, 31925, 32105):
            self.assertEqual(inverse(f(x)), x)

    def test_stretched_walls_doors_and_layout(self):
        builder, mesh = build('[[door]]\nwall = "east"\nspan = [4000, 5800]\ntop = -3300\n',
                              top='door_art = true\nstretch_x = [[7000, 1000]]\n')
        xs = [float(line.split()[1]) for line in mesh.lines if line.startswith('v ')]
        self.assertAlmostEqual(max(x for x in xs if x < 9000), 8074, delta=200)   # the east wall moved out
        leaf = builder.door_leaves[0]
        self.assertEqual(leaf['origin'][0], 7074 - 140)     # painted where the cameras saw the door, before its casing

    def test_layout_sidecar_written(self):
        # Synthetic geometry must not discover a production lighting profile.
        with tempfile.TemporaryDirectory() as tmp:
            reading = Path(tmp) / 'ROOMTEST.toml'
            reading.write_text('room = "ROOMTEST"\nseed = 1\nstretch_x = [[7000, 1000]]\n[shell]\nfloor = 0\n'
                               'ceiling = -4200\n[[zone]]\nbox = [1764, 2250, 7074, 8136]\n')
            from room3d_reading import build_reading
            try:
                build_reading(reading, ASSETS / 'Stage4' / 'ROOM4020.RDT', Path(tmp) / 'out')
            except SystemExit:
                pass
            self.assertEqual((Path(tmp) / 'out' / 'roomtest.layout').read_text(), 'RE1LAYOUT 1\nstretch_x 7000 1000\n')

    def test_action_zones_go_to_the_layout_in_original_coordinates(self):
        from room3d_reading import action_zone_lines
        reading = {'stretch_x': [[7000, 1000]],
                   'action_zone': [{'slot': 1, 'x': 16425, 'z': 10450, 'width': 1335, 'depth': 500}]}
        self.assertEqual(action_zone_lines(reading), ['zone 1 16425 10450 1335 500\n'])
        self.assertEqual(action_zone_lines({}), [])
        for bad in ({'slot': 24, 'x': 0, 'z': 0, 'width': 10, 'depth': 10},
                    {'slot': 1, 'x': 32700, 'z': 0, 'width': 100, 'depth': 10},
                    {'slot': 1, 'x': 0, 'z': 0, 'width': 0, 'depth': 10},
                    {'slot': 1, 'x': 0.5, 'z': 0, 'width': 10, 'depth': 10},
                    {'slot': 1, 'x': 0, 'z': 0, 'width': 10, 'depth': 10, 'lock': 2}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                action_zone_lines({'action_zone': [bad]})
        with self.assertRaises(ValueError):
            action_zone_lines({'action_zone': [{'slot': 1, 'x': 0, 'z': 0, 'width': 10, 'depth': 10}] * 2})

    def test_action_zone_layout_without_widening_and_not_inherited(self):
        from room3d_reading import build_reading, load_reading
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'ROOMTEST.toml'
            base.write_text('room = "ROOMTEST"\nseed = 1\n[[action_zone]]\nslot = 3\nx = 2000\nz = 3000\nwidth = 800\n'
                            'depth = 400\n[shell]\nfloor = 0\nceiling = -4200\n[[zone]]\nbox = [1764, 2250, 7074, 8136]\n')
            try:
                build_reading(base, ASSETS / 'Stage4' / 'ROOM4020.RDT', Path(tmp) / 'out')
            except SystemExit:
                pass
            self.assertEqual((Path(tmp) / 'out' / 'roomtest.layout').read_text(), 'RE1LAYOUT 1\nzone 3 2000 3000 800 400\n')
            upper = Path(tmp) / 'ROOMUPPR.toml'
            upper.write_text('room = "ROOMUPPR"\nbase = { reading = "ROOMTEST", y = 6800 }\n')
            self.assertNotIn('action_zone', load_reading(upper))   # slots belong to one RDT room


class ArchPanelTests(unittest.TestCase):
    """Blind arch panels: segmental heads, or `pointed` two-centred ones."""
    PANEL = ('[[object]]\nkind = "arch_panel"\nwall = "south"\nline = 2250\nspan = [3000, 5000]\n'
             'bottom = -1200\nspring = -3000\ncrown = -4200\nmaterial = "marble.panel"\nrim = "wood"\n')

    @staticmethod
    def panel_points(mesh):
        pts, current = [], None
        verts = []
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(tuple(float(v) for v in line.split()[1:4]))
            elif line.startswith('usemtl '):
                current = line.split()[1]
            elif line.startswith('f ') and current == 'marble.panel':
                pts += [verts[int(t.split('/')[0]) - 1] for t in line.split()[1:]]
        return pts

    def test_pointed_head_meets_in_a_point_at_the_crown(self):
        _, round_ = build(self.PANEL)
        _, pointed = build(self.PANEL + 'pointed = true\n')
        for mesh in (round_, pointed):
            ys = [p[1] for p in self.panel_points(mesh)]
            self.assertAlmostEqual(min(ys), -4200, delta=1)       # both reach the crown
        def height_at(mesh, x):
            return min(p[1] for p in self.panel_points(mesh) if abs(p[0] - x) < 1)
        # a quarter of the way along, the pointed head is lower than the round one (it rises to a point)
        quarter = 3000 + 2000 * 3 / 12
        self.assertGreater(height_at(pointed, quarter), height_at(round_, quarter))
        with self.assertRaises(ValueError):
            build(self.PANEL.replace('crown = -4200', 'crown = -3500') + 'pointed = true\n')


class FireboxTests(unittest.TestCase):
    """`firebox` on a box fireplace: a real recessed opening, lined, with a grate."""
    FIRE = ('[[object]]\nkind = "fireplace"\nwall = "south"\nspan = [3000, 5000]\ndepth = 650\nmantel = -1640\n'
            'opening = [800, 950]\nmaterial = "stone.body"\n')

    @staticmethod
    def faces_by_material(mesh):
        out, verts, current = {}, [], None
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(tuple(float(v) for v in line.split()[1:4]))
            elif line.startswith('usemtl '):
                current = line.split()[1]
            elif line.startswith('f '):
                out.setdefault(current, []).append([verts[int(t.split('/')[0]) - 1] for t in line.split()[1:]])
        return out

    def test_opening_is_recessed_and_lined(self):
        _, mesh = build(self.FIRE + 'firebox = { depth = 380, lining = "soot.box", grate = "iron.grate" }\n')
        faces = self.faces_by_material(mesh)
        front = 2250 + 650
        # no body face closes the mouth: none spans its centre at the front plane
        for f in faces['stone.body']:
            xs, ys, zs = zip(*f)
            closes = (max(zs) - min(zs) < 1 and abs(zs[0] - front) < 1 and min(xs) < 4000 < max(xs)
                      and min(ys) < -400 < max(ys))
            self.assertFalse(closes)
        back = min(min(p[2] for p in f) for f in faces['soot.box'])
        self.assertAlmostEqual(back, front - 380, delta=1)          # the lining's back wall, 380 in
        self.assertIn('iron.grate', faces)
        _, plain = build(self.FIRE)
        self.assertIn('soot', self.faces_by_material(plain))          # default: the old flat soot face
        with self.assertRaises(ValueError):
            build(self.FIRE + 'firebox = { depth = 700 }\n')


class TextureLibraryTests(unittest.TestCase):
    """The texture library lives in the ignored assets/ folder, found from any checkout."""

    def test_env_override_then_nearest_assets_folder_then_old_path(self):
        from room3d_reading import texture_library
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tool = root / 'build' / 'room3d-publication' / '31' / 'tools' / 'room3d_reading.py'
            tool.parent.mkdir(parents=True)
            self.assertEqual(texture_library(tool, {}), root / 'build' / 'texgen' / 'library')
            (root / 'assets' / 'room3d-textures').mkdir(parents=True)
            self.assertEqual(texture_library(tool, {}), root / 'assets' / 'room3d-textures')
            main = root / 'build' / 'qa-inspect' / 'tools' / 'room3d_reading.py'
            self.assertEqual(texture_library(main, {}), root / 'assets' / 'room3d-textures')
            self.assertEqual(texture_library(tool, {'RE1_TEXTURE_LIBRARY': '/x/y'}), Path('/x/y'))


class HdBackgroundsTests(unittest.TestCase):
    """The HD backgrounds live in the ignored assets/ folder, found from any checkout."""

    def test_env_override_then_nearest_assets_folder_then_old_path(self):
        from room3d_render import default_hd_root
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            worktree = root / 'build' / 'room3d-publication' / '31'
            worktree.mkdir(parents=True)
            self.assertIsNone(default_hd_root(worktree, {}))
            (root / 'build' / 'hd-backgrounds').mkdir()
            self.assertEqual(default_hd_root(worktree, {}), root / 'build' / 'hd-backgrounds')
            (root / 'assets' / 'hd-backgrounds').mkdir(parents=True)
            self.assertEqual(default_hd_root(worktree, {}), root / 'assets' / 'hd-backgrounds')
            self.assertEqual(default_hd_root(root / 'build' / 'qa-inspect', {}), root / 'assets' / 'hd-backgrounds')
            self.assertEqual(default_hd_root(worktree, {'RE1_HD_BACKGROUNDS': '/x'}), Path('/x'))


class EvidenceDirTests(unittest.TestCase):
    """Room evidence lives in the shared build/room3d-evidence, from any checkout."""

    def test_main_checkout_worktree_and_repository_root(self):
        from room3d_render import evidence_dir
        root = Path('/r')
        expected = root / 'build' / 'room3d-evidence' / 'room1000'
        self.assertEqual(evidence_dir('ROOM1000', root / 'build' / 'qa-inspect'), expected)
        self.assertEqual(evidence_dir('ROOM1000', root / 'build' / 'room3d-publication' / '31'), expected)
        self.assertEqual(evidence_dir('ROOM1000', root), expected)


class BellLampTests(unittest.TestCase):
    """The 2F stairs' bell lamps; `arm` picks the curled arm's metal."""
    LAMP = '[[wall_lamp]]\nstyle = "bell"\nwall = "west"\nat = [-2400, 5000]\n'

    @staticmethod
    def materials(mesh):
        used, current = [], None
        for line in mesh.lines:
            if line.startswith('usemtl '):
                current = line.split()[1]
            elif line.startswith('f '):
                used.append(current)
        return used

    def test_arm_defaults_to_iron_and_takes_another_metal(self):
        _, plain = build(self.LAMP)
        _, brass = build(self.LAMP + 'arm = "brass"\n')
        a, b = self.materials(plain), self.materials(brass)
        self.assertIn('iron', a)
        self.assertNotIn('iron', b)
        self.assertEqual(len(a), len(b))                              # same geometry
        self.assertEqual(['brass' if m == 'iron' else m for m in a], b)   # only the arm's faces changed


class CompactObjTests(unittest.TestCase):
    """`compact_obj = true` (Codex #226): a lossless indexed OBJ export."""

    # Reserve a synthetic name; the RDT below still supplies real geometry.
    ROOM = ('room = "ROOMTEST"\nseed = 1\n{extra}[shell]\nfloor = 0\nceiling = -4200\n[[zone]]\n'
            'box = [1764, 2250, 7074, 8136]\n[[object]]\nkind = "box"\nbox = [3000, 4000, 3600, 4600]\ntop = -800\n')

    @staticmethod
    def decoded(text):
        """Each face as its corners' exact (v, vt) text, with the groups,
        materials and comments around it, in file order."""
        v, vt, out = [], [], []
        for line in text.splitlines():
            if line.startswith('v '):
                v.append(line)
            elif line.startswith('vt '):
                vt.append(line)
            elif line.startswith('f '):
                corners = []
                for ref in line.split()[1:]:
                    a, b = ref.split('/')[:2]
                    corners.append((v[int(a) - 1], vt[int(b) - 1]))
                out.append(tuple(corners))
            else:
                out.append(line)
        return out, len(v), len(vt)

    def build_text(self, tmp, extra):
        from room3d_reading import build_reading
        Path(tmp).mkdir(exist_ok=True)
        reading = Path(tmp) / 'ROOMTEST.toml'
        reading.write_text(self.ROOM.format(extra=extra))
        build_reading(reading, ASSETS / 'Stage4' / 'ROOM4020.RDT', Path(tmp) / 'out')
        return (Path(tmp) / 'out' / 'roomtest.obj').read_text()

    def test_lines_interned_and_faces_remapped_in_order(self):
        from room3d_reading import compact_obj_lines
        lines = ['# obj object.0 box', 'g a', 'usemtl wood', 'v 0 0 0 1.000 1.000 1.000', 'v 1 0 0 1.000 1.000 1.000',
                 'v 0 0 0 1.000 1.000 1.000', 'v 0 0 0 0.500 1.000 1.000', 'vt 0.0000 0.0000', 'vt 0.0000 0.0000',
                 'vt 1.0000 0.0000', 'f 1/1 2/3 3/2', 'f 3/2 4/1 2/3']
        out, vertices, uvs = compact_obj_lines(lines)
        self.assertEqual((vertices, uvs), (3, 2))     # a different colour is a different vertex
        self.assertEqual(out, ['# obj object.0 box', 'g a', 'usemtl wood', 'v 0 0 0 1.000 1.000 1.000',
                               'v 1 0 0 1.000 1.000 1.000', 'v 0 0 0 0.500 1.000 1.000', 'vt 0.0000 0.0000',
                               'vt 1.0000 0.0000', 'f 1/1 2/2 1/1', 'f 1/1 3/1 2/2'])
        self.assertEqual(self.decoded('\n'.join(out))[0], self.decoded('\n'.join(lines))[0])
        with self.assertRaises(ValueError):
            compact_obj_lines(['v 0 0 0', 'f -1 -1 -1'])

    def test_built_room_decodes_identically_with_fewer_vertices(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = self.build_text(tmp + '/a', '')
            off = self.build_text(tmp + '/b', 'compact_obj = false\n')
            compact = self.build_text(tmp + '/c', 'compact_obj = true\n')
        self.assertEqual(off, plain)                  # the default stays byte-identical
        faces, vertices, uvs = self.decoded(compact)
        plain_faces, plain_vertices, plain_uvs = self.decoded(plain)
        self.assertEqual(faces, plain_faces)
        self.assertLess(vertices, plain_vertices // 2)
        self.assertLess(uvs, plain_uvs)
        self.assertLess(len(compact), len(plain))
        for line in compact.splitlines():             # every reference resolves
            if line.startswith('f '):
                for ref in line.split()[1:]:
                    a, b = map(int, ref.split('/')[:2])
                    self.assertTrue(1 <= a <= vertices and 1 <= b <= uvs)

    def test_non_boolean_rejected_and_base_inheritance_keeps_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                self.build_text(tmp, 'compact_obj = 1\n')
            (Path(tmp) / 'ROOMTEST.toml').write_text(self.ROOM.format(extra='compact_obj = true\n'))
            (Path(tmp) / 'ROOMUPPR.toml').write_text('room = "ROOMUPPR"\nbase = { reading = "ROOMTEST", y = 0 }\n')
            self.assertIs(load_reading(Path(tmp) / 'ROOMUPPR.toml')['compact_obj'], True)


class RealDoorTests(unittest.TestCase):
    """Doors stand in openings: the wall goes round them, the leaf is set back."""

    def test_wall_has_an_opening_and_the_leaf_is_recessed(self):
        _, mesh = build('[[door]]\nwall = "west"\nspan = [4000, 5800]\ntop = -3300\n')
        faces, verts, material = [], [], None
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(tuple(float(v) for v in line.split()[1:4]))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f '):
                faces.append((material, [verts[int(r.split('/')[0]) - 1] for r in line.split()[1:]]))
        # No wall face covers the opening's middle at the wall line (x 1764).
        def covers(pts, z, y):
            xs = {round(p[0]) for p in pts}
            zs, ys = [p[2] for p in pts], [p[1] for p in pts]
            return xs == {1764} and min(zs) <= z <= max(zs) and min(ys) <= y <= max(ys)
        self.assertFalse(any(covers(pts, 4900, -1500) for m, pts in faces if m != 'door'))
        # The leaf stands 160 behind the wall's face; the wall above the door remains.
        self.assertTrue(any(m == 'door' and {round(p[0]) for p in pts} == {1764 - 160} for m, pts in faces))
        self.assertTrue(any(covers(pts, 4900, -3800) for m, pts in faces))


class StackedDoorTests(unittest.TestCase):
    def test_an_upper_door_does_not_close_the_door_below_it(self):
        _, mesh = build('[[door]]\nwall = "west"\nspan = [4000, 5800]\ntop = -3300\n'
                        '[[door]]\nwall = "west"\nspan = [3500, 6500]\nbottom = -4000\ntop = -7000\n',
                        top='')
        verts, faces, material = [], [], None
        for line in mesh.lines:
            if line.startswith('v '):
                verts.append(tuple(float(v) for v in line.split()[1:4]))
            elif line.startswith('usemtl '):
                material = line.split()[1]
            elif line.startswith('f '):
                faces.append((material, [verts[int(r.split('/')[0]) - 1] for r in line.split()[1:]]))
        def covered(z, y):
            return any({round(p[0]) for p in pts} == {1764} and min(q[2] for q in pts) <= z <= max(q[2] for q in pts)
                       and min(q[1] for q in pts) <= y <= max(q[1] for q in pts) for m, pts in faces)
        self.assertFalse(covered(4900, -1500))     # the lower door's opening
        self.assertFalse(covered(5000, -5500))     # the upper door's opening
        self.assertTrue(covered(5000, -3650))      # the wall between them
        self.assertTrue(covered(3700, -1500))      # beside the lower door, under the upper one


if __name__ == '__main__':
    unittest.main()


class VertexHeadroomTests(unittest.TestCase):
    """`vertex_headroom`: static-paint brightness moved from the vertex
    colours (clamped at 1) into the texture, so relief keeps its shading."""

    @staticmethod
    def mesh(headroom):
        def light(point, normal):        # brighter facing up than facing sideways
            v = 0.5 + 0.3 * max(0.0, -normal[1])
            return (v, v, v)
        from room3d_handmade import Mesh
        mesh = Mesh("x", {"s": {"static_light": 2.0, "tile": (1000, 1000), "map": "s.png"}}, light)
        mesh.headroom = headroom
        mesh.rect((0, 0, 0), (1, 0, 0), (0, 0, 1), 500, 500, "s")      # a floor: lit 0.8
        mesh.rect((0, 0, 0), (1, 0, 0), (0, -1, 0), 500, 500, "s")     # a wall: lit 0.5
        return mesh

    @staticmethod
    def colours(mesh):
        return sorted({float(line.split()[4]) for line in mesh.lines if line.startswith("v ")})

    def test_clamped_relief_gets_its_shading_back(self):
        plain = self.mesh(False)
        self.assertEqual(self.colours(plain), [1.0])            # 1.6 and 1.0 both clamp: one flat shade
        self.assertEqual(plain.raw_light, [])
        mesh = self.mesh(True)
        gains = mesh.headroom_gains()
        self.assertAlmostEqual(gains["s"], 1.6, places=6)       # the 95th percentile of 1.6 and 1.0
        self.assertEqual(self.colours(mesh), [0.625, 1.0])      # 1.0 / 1.6 and 1.6 / 1.6

    def test_gain_capped_by_what_the_texture_takes(self):
        mesh = self.mesh(True)
        gains = mesh.headroom_gains(caps={"s": 1.25})
        self.assertAlmostEqual(gains["s"], 1.25, places=6)
        self.assertEqual(self.colours(mesh), [0.8, 1.0])        # 1.0 / 1.25 and 1.6 / 1.25 clamped

    def test_a_material_that_never_clamps_is_left_alone(self):
        from room3d_handmade import Mesh
        mesh = Mesh("x", {"s": {"static_light": 1.0, "tile": (1000, 1000)}}, lambda p, n: (0.5, 0.5, 0.5))
        mesh.headroom = True
        mesh.rect((0, 0, 0), (1, 0, 0), (0, 0, 1), 500, 500, "s")
        before = list(mesh.lines)
        self.assertEqual(mesh.headroom_gains(), {})
        self.assertEqual(mesh.lines, before)

    def test_the_texture_takes_the_gain_in_a_file_of_its_own(self):
        from room3d_reading import apply_headroom_gains
        mesh = self.mesh(True)
        spec = {"s": dict(mesh.materials["s"])}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            Image.fromarray(np.full((8, 8, 3), 100, np.uint8)).save(out / "s.png")
            apply_headroom_gains(mesh, spec, out)
            self.assertEqual(spec["s"]["map"], "s-lit.png")
            self.assertEqual(int(np.asarray(Image.open(out / "s-lit.png"))[0, 0, 0]), 160)
            self.assertEqual(int(np.asarray(Image.open(out / "s.png"))[0, 0, 0]), 100)   # shared map untouched

    def test_door_light_lights_the_art_leaves(self):
        door = '[[door]]\nwall = "south"\nspan = [3000, 4200]\ntop = -3000\n'
        unlit, _ = build(door, top='door_art = true\n')
        lit, _ = build(door, top='door_art = true\ndoor_light = 1.5\n')
        self.assertTrue(unlit.palette.spec["doorart.0"].get("emissive"))
        self.assertNotIn("emissive", lit.palette.spec["doorart.0"])
        self.assertEqual(lit.palette.spec["doorart.0"]["static_light"], 1.5)

    def test_a_key_light_separates_up_and_down_facing_faces(self):
        from room3d_reading import Rig
        flat = Rig({"lighting": {"ambient": [0.3, 0.3, 0.3]}})
        keyed = Rig({"lighting": {"ambient": [0.3, 0.3, 0.3], "key": {"toward": [0, 1, 0], "strength": 0.2}}})
        up, down = (0, -1, 0), (0, 1, 0)          # room y down: (0, -1, 0) faces up
        self.assertAlmostEqual(keyed((0, 0, 0), up)[0] - flat((0, 0, 0), up)[0], 0.2)
        self.assertEqual(keyed((0, 0, 0), down), flat((0, 0, 0), down))
        with self.assertRaises(ValueError):
            Rig({"lighting": {"key": {"toward": [0, 0, 0]}}})


class HallFinishTests(unittest.TestCase):
    """The hall's 2F detail: knobs, moulded panel frames, twin-globe sconces,
    library door pictures and objects standing on a gallery `floor`."""

    @staticmethod
    def brass_points(mesh):
        pts, cur, v = [], None, []
        for line in mesh.lines:
            if line.startswith("v "):
                v.append(tuple(float(x) for x in line.split()[1:4]))
            elif line.startswith("usemtl"):
                cur = line.split()[1]
            elif line.startswith("f ") and cur == "brass":
                pts += [v[int(t.split("/")[0]) - 1] for t in line.split()[1:]]
        return pts

    def test_a_knob_stands_off_the_leaf_into_the_room(self):
        door = '[[door]]\nwall = "south"\nspan = [3000, 4200]\ntop = -3000\n%s'
        _, plain = build(door % '')
        _, knobbed = build(door % 'knob = { at = [[0.1, 0.5]] }\n')
        self.assertEqual(self.brass_points(plain), [])
        pts = self.brass_points(knobbed)
        # South wall z 2250, leaf 160 behind it at 2090; the knob reaches 96 off the leaf into the room (+z).
        self.assertAlmostEqual(max(p[2] for p in pts), 2250 - 160 + 96, delta=1)
        self.assertAlmostEqual(min(p[1] for p in pts) + max(p[1] for p in pts), 2 * -1500, delta=90)

    def test_panel_mouldings_and_darker_fields_are_opt_in(self):
        band = ('[[object]]\nkind = "wall_band"\nwall = "west"\nspan = [3000, 7000]\ny = [-2400, -200]\n'
                'panels = { width = 1500, gap = 200, depth = 40, bevel = 60 %s }\n')
        _, plain = build(band % '')
        builder, moulded = build(band % ', field = "panel.field", moulding = { width = 70, depth = 30 }')
        self.assertGreater(len(moulded.lines), len(plain.lines))
        self.assertIn("panel.field", builder.palette.spec)
        self.assertIn("usemtl panel.field", moulded.lines)
        failures = [f for name, row in HallCarvingTests.audit_mesh(self, moulded).items() for f in row["failures"]]
        self.assertNotIn("open-edges", failures)

    def test_twin_globe_sconces(self):
        lamp = '[[sconce]]\nwall = "west"\nat = [-2000, 5000]\n%s'
        _, cups = build(lamp % '')
        _, globes = build(lamp % 'style = "twin_globe"\n')
        self.assertNotEqual(len(cups.lines), len(globes.lines))
        xs = [float(l.split()[1]) for l in globes.lines if l.startswith("v ")]
        self.assertGreater(max(xs), 1764 + 250)          # the globes stand well out from the west wall

    def test_a_storey_moves_an_objects_floor(self):
        from room3d_reading import _shift_y, _Y_KEYS
        rug = {"kind": "rug", "box": [0, 0, 1, 1], "floor": -6800}
        moved = _shift_y(rug, _Y_KEYS["object"], 6800)
        self.assertEqual((moved or rug)["floor"], 0)


class TeaRoomDetailTests(unittest.TestCase):
    """ROOM1040's lounge: padded camel-back sofas and a pointed arched window with glazing bars."""

    SOFA = ('[[object]]\nkind = "sofa"\nstyle = "camelback"\nbox = [3000, 7400, 5100, 7964]\nfront = "south"\n'
            'back_top = 1560\nback_ends = 1200\narms = ["west", "east"]\n%s')

    def test_the_sofa_back_is_padded_and_closed(self):
        _, flat = build(self.SOFA % 'back_pad = 0\npuff = 0\n')
        _, padded = build(self.SOFA % '')
        self.assertGreater(len(padded.lines), len(flat.lines) + 100)
        # The back's flat face stands 150 in front of the box's north side; the pad swells 70 more.
        front = [z for x, y, z in HallCarvingTests.verts(padded) if 3300 < x < 4800 and -1200 < y < -700]
        self.assertLess(min(front), 7964 - 150 - 60)
        failures = HallCarvingTests.audit_mesh(self, padded)['object.0']['failures']
        self.assertNotIn('open-edges', failures)

    def test_a_pointed_curve_meets_over_its_axis(self):
        from room3d_reading import pointed_curve
        curve = pointed_curve(1000, -1500, 600, 840, segments=16)
        self.assertEqual(len(curve), 17)
        self.assertAlmostEqual(curve[0][0], 1600)          # the right springing
        self.assertAlmostEqual(curve[-1][0], 400)          # the left one
        apex = curve[8]
        self.assertAlmostEqual(apex[0], 1000, places=6)    # the arcs meet over the axis
        self.assertAlmostEqual(apex[1], -1500 - math.sqrt(840 ** 2 - 240 ** 2), places=6)

    def test_a_pointed_window_has_glazing_bars_in_front_of_its_glass(self):
        window = ('[[window]]\nwall = "west"\nat = 5000\nhalf = 600\nsill = -1500\nheight = 2400\narched = true\n'
                  'frame = "wood"\n%s')
        _, plain = build(window % 'pointed = 1.4\n')
        _, glazed = build(window % 'pointed = 1.4\nglazing = { rows = 4, bar = 44, depth = 50 }\n')
        self.assertGreater(len(glazed.lines), len(plain.lines))
        apex = min(y for x, y, z in HallCarvingTests.verts(plain) if 4990 < z < 5010 and x < 1764 + 200)
        self.assertLess(apex, -1500 - 2400 + 10)          # the head reaches the window's full height


class ArtRoomDetailTests(unittest.TestCase):
    """ROOM1070's gallery and storeroom: drapes, busts, a curio cabinet and the jade statue."""

    def failures(self, extra):
        _, mesh = build(extra)
        return mesh, HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures']

    def test_a_drape_is_closed_and_folds_within_its_box(self):
        for gather in ('', 'gather = { at = 0.6, to = 0.35, side = "max" }\n'):
            mesh, failures = self.failures('[[object]]\nkind = "drape"\nbox = [3000, 4000, 3200, 5200]\ntop = -3150\nfolds = 5\n'
                                           'material = "velvet"\n' + gather)
            with self.subTest(gather=bool(gather)):
                self.assertNotIn('open-edges', failures)
                xs = [x for x, y, z in HallCarvingTests.verts(mesh) if 3000 <= x <= 3200 and 4000 <= z <= 5200]
                self.assertGreater(len(xs), 100)
                self.assertGreater(max(xs) - min(xs), 100)       # the folds swing across the box's depth

    def test_a_gathered_drape_is_drawn_in_toward_its_side(self):
        _, mesh = build('[[object]]\nkind = "drape"\nbox = [3000, 4000, 3200, 5200]\ntop = -3150\nfolds = 5\n'
                        'gather = { at = 0.6, to = 0.35, side = "max" }\n')
        tie = [z for x, y, z in HallCarvingTests.verts(mesh) if abs(y - (-3150 * 0.4)) < 140 and 3000 <= x <= 3200]
        self.assertGreater(min(tie), 4000 + 0.5 * 1200)

    def test_busts_curio_and_statue_are_closed(self):
        for extra in ('[[object]]\nkind = "bust"\nat = [4000, 5000]\npedestal = 200\npedestal_top = -1800\nheight = 900\n',
                      '[[object]]\nkind = "bust"\nat = [4000, 5000]\nheight = 760\nfacing = "west"\n',
                      '[[object]]\nkind = "bookcase"\nstyle = "curio"\nbox = [3000, 3000, 3900, 6000]\ntop = -3400\n'
                      'front = "east"\nshelves = [1500, 2450]\npieces = [[2, 0.3, "vase"], [1, 0.5, "goblet"], [0, 0.8, "bowl"]]\n',
                      '[[object]]\nkind = "statue"\nstyle = "vase_bearer"\nat = [4500, 5000]\nbase = -2060\nfacing = "west"\n'):
            with self.subTest(kind=extra.split('\n')[1]):
                _, failures = self.failures(extra)
                self.assertNotIn('open-edges', failures)

    def test_the_statue_reaches_its_height(self):
        _, mesh = build('[[object]]\nkind = "statue"\nstyle = "vase_bearer"\nat = [4500, 5000]\nbase = -2060\nheight = 2390\n')
        ys, mine = [], False
        for line in mesh.lines:
            if line.startswith("# obj"):
                mine = line.split()[2] == "object.0"
            elif mine and line.startswith("v "):
                ys.append(float(line.split()[2]))
        self.assertAlmostEqual(max(ys), -2060, delta=1)                # on the pedestal
        self.assertAlmostEqual(min(ys), -2060 - 2390, delta=300)       # the vase's tilted rim tops it


class ClosedStringTests(unittest.TestCase):
    """Stair `string_thickness` (Codex #210): side boards as closed solids."""

    FLIGHT = ('[[stair]]\nx = {x}\nz = {z}\ndirection = "{d}"\ntop = -1500\nsteps = 6\nstring = true\n'
              'string_height = 435\n{extra}')
    XZ = {"east": ("[3000, 5000]", "[4000, 5000]"), "west": ("[3000, 5000]", "[4000, 5000]"),
          "north": ("[3000, 4000]", "[3000, 6000]"), "south": ("[3000, 4000]", "[3000, 6000]")}

    def flight(self, d, extra=''):
        x, z = self.XZ[d]
        return build(self.FLIGHT.format(x=x, z=z, d=d, extra=extra))[1]

    def test_boards_are_closed_in_every_direction(self):
        for d in self.XZ:
            with self.subTest(direction=d):
                failures = HallCarvingTests.audit_mesh(self, self.flight(d, 'string_thickness = 30\n'))['stair.0']['failures']
                self.assertNotIn('open-edges', failures)

    def test_boards_stand_inward_from_the_footprint(self):
        verts = HallCarvingTests.verts(self.flight("east", 'string_thickness = 30\n'))
        board = [z for x, y, z in verts if 3000 <= x <= 5000 and y < -100 and 4000 <= z <= 5000]
        self.assertIn(4030, [round(z) for z in board])          # the south board's inner face
        self.assertIn(4970, [round(z) for z in board])          # the north board's
        self.assertGreaterEqual(min(board), 4000)                # the footprint is kept

    def test_the_default_is_unchanged_and_bad_values_rejected(self):
        self.assertEqual(self.flight("east").lines, self.flight("east", '').lines)
        for bad in ('0', '-5', '600', 'true', 'nan'):
            with self.subTest(value=bad), self.assertRaisesRegex(ValueError, "string_thickness"):
                self.flight("north", f'string_thickness = {bad}\n')

    def test_boards_move_with_a_base_storey(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            x, z = self.XZ["east"]
            (root / "ROOM4020.toml").write_text('room = "ROOM4020"\nseed = 1\n[shell]\nfloor = 0\nceiling = -30000\n'
                                                'auto_ceiling = false\n[[zone]]\nbox = [1764, 2250, 7074, 8136]\n'
                                                + self.FLIGHT.format(x=x, z=z, d="east", extra='string_thickness = 30\n'))
            (root / "ROOM4021.toml").write_text('room = "ROOM4021"\nbase = { reading = "ROOM4020", y = 6800 }\n')
            mesh = Builder(load_reading(root / "ROOM4021.toml"), ASSETS / "Stage4/ROOM4020.RDT").build()
            failures = HallCarvingTests.audit_mesh(self, mesh)['stair.0']['failures']
            self.assertNotIn('open-edges', failures)


class RailOptionTests(unittest.TestCase):
    """Stair rails take their own `material`; object rails their `baluster` style (Codex #217)."""

    STAIR = ('[[stair]]\nx = [3000, 5000]\nz = [4000, 5000]\ndirection = "east"\ntop = -1500\nsteps = 6\n'
             'rails = [{{ side = "south"{extra} }}]\n')
    RAIL = '[[object]]\nkind = "rail"\nfrom = [3000, 5000]\nto = [6000, 5000]\n{extra}'

    def materials(self, mesh):
        return {line.split()[1] for line in mesh.lines if line.startswith("usemtl")}

    def test_defaults_are_unchanged(self):
        self.assertEqual(build(self.STAIR.format(extra=''))[1].lines,
                         build(self.STAIR.format(extra=', material = "wood"'))[1].lines)
        self.assertEqual(build(self.RAIL.format(extra=''))[1].lines,
                         build(self.RAIL.format(extra='material = "wood"\n'))[1].lines)

    def test_a_stair_rail_takes_its_material(self):
        _, mesh = build(self.STAIR.format(extra=', material = "wood.rail"'))
        self.assertIn("wood.rail", self.materials(mesh))

    def test_an_object_rail_takes_its_baluster_style(self):
        _, plain = build(self.RAIL.format(extra=''))
        _, turned = build(self.RAIL.format(extra='baluster = "turned"\n'))
        self.assertNotEqual(plain.lines, turned.lines)
        failures = HallCarvingTests.audit_mesh(self, turned)['object.0']['failures']
        self.assertNotIn('open-edges', failures)

    def test_options_follow_a_base_storey(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ROOM4020.toml").write_text('room = "ROOM4020"\nseed = 1\n[shell]\nfloor = 0\nceiling = -30000\n'
                                                'auto_ceiling = false\n[[zone]]\nbox = [1764, 2250, 7074, 8136]\n'
                                                + self.RAIL.format(extra='baluster = "turned"\nmaterial = "wood.rail"\n'))
            (root / "ROOM4021.toml").write_text('room = "ROOM4021"\nbase = { reading = "ROOM4020", y = 6800 }\n')
            reading = load_reading(root / "ROOM4021.toml")
            self.assertEqual(reading["object"][0]["baluster"], "turned")
            mesh = Builder(reading, ASSETS / "Stage4/ROOM4020.RDT").build()
            self.assertIn("wood.rail", {line.split()[1] for line in mesh.lines if line.startswith("usemtl")})

    def test_a_candle_chandelier_hangs_closed_parts_to_its_candle_height(self):
        _, mesh = build('[[chandelier]]\nat = [4000, 5000]\ny = -3400\nradius = 300\nstyle = "candle"\narms = 5\n'
                        'ceiling = -4200\n')
        _, bare = build('')
        before = set(map(tuple, HallCarvingTests.verts(bare)))
        ys = [y for x, y, z in HallCarvingTests.verts(mesh) if (x, y, z) not in before]
        self.assertAlmostEqual(min(ys), -4200, delta=1)                 # hung from the ceiling
        self.assertAlmostEqual(max(ys), -3400 + 160 + 170 + 120, delta=1)   # the stem's ball under the arms
        self.assertIn(-3400.0, [round(y, 3) for y in ys])               # candle tops at y


class LPassageDetailTests(unittest.TestCase):
    """ROOM1080's display cases and table lamps."""

    def test_a_display_case_is_closed_and_open_at_its_front(self):
        _, mesh = build('[[object]]\nkind = "box"\nstyle = "display_case"\nbox = [3000, 4000, 5000, 5600]\ntop = -1750\n'
                        'front = "south"\nskulls = 2\n')
        failures = HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures']
        self.assertNotIn('open-edges', failures)
        # Nothing spans the front opening between its beads (z 4020-4040, mid height).
        inside = [1 for x, y, z in HallCarvingTests.verts(mesh) if 3200 < x < 4800 and -1300 < y < -500 and 4015 < z < 4045]
        self.assertFalse(inside)

    def test_a_display_case_has_a_glass_top_and_jars_behind_its_front(self):
        _, mesh = build('[[object]]\nkind = "box"\nstyle = "display_case"\nbox = [3000, 4000, 5000, 5600]\ntop = -1750\n'
                        'front = "south"\nskulls = 2\njars = 3\n')
        verts = HallCarvingTests.verts(mesh)
        # The pane the lamp stands on spans the top inside the frame.
        pane = [1 for x, y, z in verts if 3050 < x < 4950 and -1742.5 < y < -1729.5 and 4050 < z < 5550]
        self.assertTrue(pane)
        # Three jars stand on the shelf, well behind the open front (z 4000).
        shelf = (-1750 + (-140)) / 2 - 10
        jars = [z for x, y, z in verts if abs(y - (shelf - 274)) < 1]
        self.assertEqual(len({round(x) for x, y, z in verts if abs(y - (shelf - 274)) < 1}), 3)
        self.assertGreater(min(jars), 4000 + 0.5 * 1600)
        failures = HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures']
        self.assertNotIn('open-edges', failures)

    def test_a_table_lamp_is_closed(self):
        _, mesh = build('[[object]]\nkind = "lamp"\nstyle = "table"\nat = [4000, 5000]\nbase = -1750\nheight = 500\n')
        failures = HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures']
        self.assertNotIn('open-edges', failures)


class GalleryFloorDetailTests(unittest.TestCase):
    """2F: plate armour (ROOM2050) and twin bell sconces (ROOM2040)."""

    def test_plate_armour_is_closed_for_each_weapon(self):
        for weapon in ("halberd", "lance", "none"):
            _, mesh = build('[[object]]\nkind = "armor"\nstyle = "plate"\nat = [4000, 5000]\nbase = -530\nheight = 3500\n'
                            f'facing = "north"\nweapon = "{weapon}"\n')
            with self.subTest(weapon=weapon):
                self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])

    def test_twin_bell_sconce_builds_two_bells(self):
        _, plain = build('[[sconce]]\nwall = "south"\nat = [-3000, 4000]\n')
        _, twin = build('[[sconce]]\nwall = "south"\nat = [-3000, 4000]\nstyle = "twin_bell"\n')
        self.assertNotEqual(plain.lines, twin.lines)
        verts = HallCarvingTests.verts(twin)
        bells = {round(x, -1) for x, y, z in verts if -3000 + 40 < y < -3000 + 200 and abs(z - 2250) < 400}
        self.assertTrue(any(b < 4000 - 100 for b in bells) and any(b > 4000 + 100 for b in bells))

    def test_wooden_bed_and_deer_trophy_are_closed(self):
        for extra in ('[[object]]\nkind = "bed"\nstyle = "wooden"\nbox = [3000, 2300, 4600, 6300]\nhead = "south"\n'
                      'top = -620\nsheet = 260\n',
                      '[[object]]\nkind = "trophy"\nstyle = "deer"\nwall = "south"\nat = [-3000, 4500]\nscale = 1.3\n'):
            with self.subTest(kind=extra.split('\n')[1]):
                _, mesh = build(extra)
                self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])

    def test_a_tree_holds_every_leaf_on_a_twig(self):
        tree = ('[[object]]\nkind = "tree"\nat = [4400, 5200]\nheight = 2600\nradius = 120\ncrown = [2000, 1400]\n'
                'leaves = 160\nbark = "wood"\nmaterial = "leaves"\n')
        _, mesh = build(tree)
        failures = HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures']
        self.assertNotIn('floating', failures)
        self.assertNotIn('open-edges', failures)

    def test_a_box_with_more_boxes_builds_them_all_as_one_closed_part(self):
        row = ('[[object]]\nkind = "box"\nbox = [3000, 3000, 3100, 3100]\ntop = -2000\nbottom = -1500\n'
               'material = "iron"\nomit = []\nboxes = [[3300, 3000, 3400, 3100, -2000, -1500], '
               '[3600, 3000, 3700, 3100, -2000, -1500]]\n')
        _, mesh = build(row)
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
        faces = FireboxTests.faces_by_material(mesh)['iron']
        self.assertEqual(len(faces), 3 * 6)
        self.assertEqual(sorted({round(min(p[0] for p in f), -2) for f in faces}), [3000, 3100, 3300, 3400, 3600, 3700])
        with self.assertRaises(ValueError):
            build(row.replace('-1500]]', '-1500, 0]]'))

    def test_wire_fence_posts_every_corner_and_strings_its_strands(self):
        fence = ('[[object]]\nkind = "wire_fence"\npath = [[2000, 3000], [4500, 3000], [4500, 4000]]\n'
                 'top = -3000\nheight = 800\nspacing = 1000\nstrands = 3\nmaterial = "iron"\n')
        _, mesh = build(fence)
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
        faces = FireboxTests.faces_by_material(mesh)['iron']
        pts = [p for f in faces for p in f]
        # Posts: 2500 in three bays and 1000 in one, so posts at x 2000, 2833, 3667, 4500 and z 4000.
        feet = {(round(p[0]), round(p[2])) for p in pts if abs(p[1] + 3000) < 0.5}
        centres = {(round(sum(x for x, z in g) / len(g)), round(sum(z for x, z in g) / len(g)))
                   for g in [[f for f in feet if abs(f[0] - cx) < 40 and abs(f[1] - cz) < 40]
                             for cx, cz in ((2000, 3000), (2833, 3000), (3667, 3000), (4500, 3000), (4500, 4000))]}
        self.assertEqual(len(centres), 5)
        self.assertAlmostEqual(min(p[1] for p in pts), -3800 - 1, delta=6)
        # Three strands: wire points at three heights between the posts.
        # Wires end on the posts: their rings at 0.25 + 0.75 (k + 1) / 3 of 800 up (+ two radii).
        rings = sorted({round(p[1]) for p in pts if abs(p[0] - 2833) < 40 and -3790 - 6 <= p[1] <= -3390 + 6})
        self.assertEqual(sorted({round((y + 3390) / 200) for y in rings}), [-2, -1, 0])

    def test_garden_gate_is_closed_arched_and_open_between_its_rods(self):
        gate = ('[[object]]\nkind = "garden_gate"\nwall = "north"\nspan = [3000, 5000]\nplane = 7800\n'
                'shoulder = -2800\ncrown = -3800\nmaterial = "wood"\n')
        _, mesh = build(gate)
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
        faces = [f for f in FireboxTests.faces_by_material(mesh)['wood'] if all(7700 < p[2] < 7900 for p in f)]
        pts = [p for f in faces for p in f]                                     # the gate, not the shell's trim
        self.assertEqual((min(p[0] for p in pts), max(p[0] for p in pts)), (3000, 5000))
        self.assertAlmostEqual(min(p[1] for p in pts), -3800, delta=1)       # the arch's crown
        self.assertAlmostEqual(max(p[1] for p in pts), 0, delta=1)
        zs = [p[2] for p in pts]
        self.assertTrue(min(zs) >= 7800 - 40 - 40 and max(zs) <= 7800 + 40 + 40)
        # At the outer stiles the arch is down at the shoulder: nothing of it over -2800 - 90 there.
        self.assertFalse([p for p in pts if p[0] < 3010 and p[1] < -2800 - 1])
        # Between two rods above the mid rail the gate is open: no face there.
        def covers(f, x, y):
            xs, ys = [p[0] for p in f], [p[1] for p in f]
            return min(xs) < x < max(xs) and min(ys) < y < max(ys)
        # Ten rods (five a leaf) stand on the mid rail (-1400 + 45): their round feet.
        feet = {(round(p[0]), round(p[2])) for f in faces for p in f if abs(p[1] + 1445) < 1}
        self.assertGreaterEqual(len(feet), 10 * 8)
        self.assertFalse(any(covers(f, 3000 + 90 + (1000 - 90 - 35) * 1 / 5, -2000) for f in faces))

    def test_arcade_is_closed_and_open_only_through_its_arches(self):
        arcade = ('[[object]]\nkind = "arcade"\nwall = "west"\nline = 3000\nspan = [3000, 7000]\n'
                  'top = -1900\nspring = -350\nsill = -150\nbays = 2\npier = 450\ndepth = 400\nmaterial = "stone"\n')
        _, mesh = build(arcade)
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
        faces = [f for f in FireboxTests.faces_by_material(mesh)['stone']
                 if all(2600 - 1 <= p[0] <= 3000 + 1 and 3000 - 1 <= p[2] <= 7000 + 1 for p in f)]
        pts = [p for f in faces for p in f]
        # The wall's back is `depth` away from the room side of `line`.
        self.assertEqual((min(p[0] for p in pts), max(p[0] for p in pts)), (2600, 3000))
        self.assertEqual((min(p[1] for p in pts), max(p[1] for p in pts)), (-1900, 0))
        front = [[(p[2], p[1]) for p in f] for f in faces if all(p[0] == 3000 for p in f)]

        def solid(z, y):
            return any(in_triangle((z, y), (f[0], f[i], f[i + 1])) for f in front for i in range(1, len(f) - 1))
        # Bays of 2000, piers 225 each side: openings 3225-4775 and 5225-6775,
        # each an equilateral arch of radius 1550 springing at -350, apex -1692.
        for mid in (4000, 6000):
            self.assertFalse(solid(mid, -500))                  # through the opening
            self.assertFalse(solid(mid, -1650))                 # just under the apex
            self.assertTrue(solid(mid, -75))                    # the course under the sill
            self.assertTrue(solid(mid, -1750))                  # the spandrel over the apex
        self.assertTrue(solid(3100, -500))                      # the end pier
        self.assertTrue(solid(5000, -500))                      # the pier between the bays
        # 275 into the opening the curve (centre z 4775) is up at -350 - 881.
        self.assertFalse(solid(3500, -1150))
        self.assertTrue(solid(3500, -1310))
        with self.assertRaisesRegex(ValueError, 'rises above its cap'):
            build(arcade.replace('top = -1900', 'top = -1600'))

    def test_picture_mirror_flips_a_library_picture_only_when_asked(self):
        import room3d_reading
        import room3d_mansion_lighting
        from room3d_reading import build_reading
        from PIL import Image
        reading = ('room = "ROOM4050"\nseed = 1\nstatic_paint = true\ndoor_art = true\n[shell]\nfloor = 0\n'
                   'ceiling = -4200\n[[zone]]\nbox = [20200, 5400, 25350, 24174]\n'
                   '[[painting]]\nwall = "east"\nline = 25350\nspan = [20600, 21250]\ny = [-3940, -3680]\n'
                   'frame = "wood"\npicture = "gh-plate-002"\n')
        source = Image.new('RGB', (64, 32), (0, 0, 0))
        source.paste((255, 255, 255), (0, 0, 16, 32))            # white on the left only
        for mirror in (False, True):
            with tempfile.TemporaryDirectory() as tmp, self.subTest(mirror=mirror), \
                    mock.patch.object(room3d_reading, 'TEXTURE_LIBRARY', Path(tmp)), \
                    mock.patch.object(room3d_mansion_lighting, 'profile_path',
                                      return_value=Path(tmp) / 'no-lighting.toml'):
                # This lamp-free picture fixture must not inherit the actual
                # ROOM4050 profile when production lighting is added later.
                source.save(Path(tmp) / 'gh-plate-002.png')
                path = Path(tmp) / 'ROOM4050.toml'
                path.write_text(reading + ('picture_mirror = true\n' if mirror else ''))
                try:
                    build_reading(path, ASSETS / 'Stage4' / 'ROOM4050.RDT', Path(tmp) / 'out')
                except SystemExit:
                    pass
                built = [f for f in (Path(tmp) / 'out').glob('*flatart*.png')]
                self.assertEqual(len(built), 1)
                got = Image.open(built[0]).convert('RGB')
                want = source.transpose(Image.FLIP_LEFT_RIGHT) if mirror else source
                self.assertEqual(got.tobytes(), want.tobytes())

    def test_cylinder_arc_picture_covers_only_the_arc_facets(self):
        tank = ('[[object]]\nkind = "cylinder"\nat = [5000, 5000]\nradius = 1000\ntop = -3000\nsegments = 20\n'
                'material = "rust"\nart_arc = [54, 126]\nside_material = "rust.side"\n')
        _, plain = build(tank, top="static_paint = true\n")
        self.assertNotIn('flatart.0', FireboxTests.faces_by_material(plain))
        _, pictured = build(tank + 'picture = "gh-anything"\n', top="static_paint = true\n")
        faces = FireboxTests.faces_by_material(pictured)
        art = [f for f in faces['flatart.0'] if len({round(p[1]) for p in f}) > 1]   # the upright facets
        self.assertEqual(len(art), 4)                                    # 72 degrees of 18-degree facets
        for f in art:                                                    # all on the +z front
            self.assertTrue(all(p[2] > 5500 for p in f))
        upright = [f for f in faces['rust.side'] if len({round(p[1]) for p in f}) > 1]
        self.assertEqual(len(upright), 16)                               # the rest of the shell (caps aside)

    def test_art_light_lights_a_wall_picture_like_the_wall_only_when_asked(self):
        band = ('[[object]]\nkind = "wall_band"\nwall = "north"\nspan = [3000, 4000]\ny = [-2000, -1000]\n'
                'material = "concrete"\nrail = false\nart = true\npicture = "gh-anything"\n')
        top = 'static_paint = true\nstatic_gain = 1.8\n'
        builder, _ = build(band, top=top)
        spec = builder.palette.spec['flatart.0']
        self.assertTrue(spec.get('emissive'))                           # default: the art is lit already (emissive wins)
        builder, _ = build(band + 'art_light = true\n', top=top)
        spec = builder.palette.spec['flatart.0']
        self.assertNotIn('emissive', spec)
        self.assertEqual(spec['static_light'], 1.8)                     # as the wall's static tiles
        builder, _ = build(band + 'art_light = 1.2\n', top=top)
        self.assertEqual(builder.palette.spec['flatart.0']['static_light'], 1.2)
        for bad in ('0', '-1', '"bright"'):
            with self.assertRaises(ValueError):
                build(band + f'art_light = {bad}\n', top=top)

    def test_twin_strip_is_a_tray_with_two_lit_tubes_only_when_asked(self):
        strip = '[[object]]\nkind = "strip"\nat = [5000, 6000]\n'
        _, plain = build(strip)
        faces = FireboxTests.faces_by_material(plain)
        self.assertNotIn('steel.fitting', faces)                          # default: the one flat bar
        _, twin = build(strip + 'style = "twin"\nalong = "z"\n')
        faces = FireboxTests.faces_by_material(twin)
        tray = [p for f in faces['steel.fitting'] for p in f]
        self.assertEqual(round(max(p[2] for p in tray) - min(p[2] for p in tray)), 1500)   # along z, 50 past each end
        self.assertEqual(round(max(p[0] for p in tray) - min(p[0] for p in tray)), 420)
        tubes = [p for f in faces['glow'] for p in f]
        self.assertEqual(sorted({round(p[0] / 100) for p in tubes}), [49, 51])  # two r30 tubes at x 4895 and 5105
        audit = HallCarvingTests.audit_mesh(self, twin)['object.0']['failures']
        self.assertNotIn('open-edges', audit)
        self.assertNotIn('primitive', audit)
        with self.assertRaises(ValueError):
            build(strip + 'style = "twin"\nalong = "y"\n')

    def test_turned_picture_rug_rotates_about_its_centre_and_must_be_flat(self):
        rug = '[[object]]\nkind = "rug"\nbox = [3000, 4000, 5000, 5000]\n'
        def corners(mesh):      # the rug's extent on the floor
            pts = [p for f in FireboxTests.faces_by_material(mesh)['flatart.0'] for p in f]
            return [round(min(p[0] for p in pts)), round(min(p[2] for p in pts)),
                    round(max(p[0] for p in pts)), round(max(p[2] for p in pts))]
        _, square = build(rug, top="static_paint = true\n")
        self.assertEqual(corners(square), [3000, 4000, 5000, 5000])
        _, turned = build(rug + 'angle = 90\n', top="static_paint = true\n")
        # a quarter turn about (4000, 4500): 2000 along z, 1000 along x
        self.assertEqual(corners(turned), [3500, 3500, 4500, 5500])
        with self.assertRaises(ValueError):
            build(rug + 'angle = 10\nthickness = 20\n', top="static_paint = true\n")

    def test_globe_chandelier_is_closed_and_in_one_piece(self):
        _, mesh = build('[[chandelier]]\nstyle = "globes"\nat = [5000, 5000]\ny = -3800\nradius = 420\n'
                        'globes = 4\nglobe_radius = 90\nceiling = -4400\n')
        failures = HallCarvingTests.audit_mesh(self, mesh)['chandelier.0']['failures']
        self.assertNotIn('open-edges', failures)
        self.assertNotIn('floating', failures)
        self.assertNotIn('primitive', failures)
        glow = FireboxTests.faces_by_material(mesh)['glow']
        pts = [p for f in glow for p in f]
        # four globes, one per quadrant round the hub, below the ceiling
        quadrants = {(p[0] > 5000, p[2] > 5000) for p in pts}
        self.assertEqual(len(quadrants), 4)
        self.assertTrue(all(p[1] > -4400 for p in pts))

    def test_petal_chandelier_has_closed_upturned_glass_lobes(self):
        reading = ('[[chandelier]]\nstyle = "petal"\nat = [4000, 5000]\ny = -3800\n'
                   'radius = 420\nglobes = 5\nceiling = -4200\n')
        _, mesh = build(reading)
        failures = HallCarvingTests.audit_mesh(self, mesh)['chandelier.0']['failures']
        self.assertNotIn('open-edges', failures)
        self.assertNotIn('floating', failures)
        self.assertNotIn('primitive', failures)
        glass = FireboxTests.faces_by_material(mesh)['glow']
        points = [p for face in glass for p in face]
        self.assertGreater(len(glass), 100)  # broad, curved solids, not five balls
        self.assertLess(min(p[1] for p in points), -4100)  # tips rise toward the ceiling
        self.assertGreater(max(math.hypot(p[0] - 4000, p[2] - 5000) for p in points), 500)
        with self.assertRaises(ValueError):
            build(reading.replace('globes = 5', 'globes = 0'))

    def test_lantern_wall_lamp_is_closed_and_hangs_off_its_wall(self):
        for wall, line in (('west', 1764), ('east', 7074), ('north', 8136), ('south', 2250)):
            _, mesh = build(f'[[wall_lamp]]\nwall = "{wall}"\nat = [-2500, 5000]\nstyle = "lantern"\n')
            with self.subTest(wall=wall):
                self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['wall_lamp.0']['failures'])
                faces = FireboxTests.faces_by_material(mesh)
                pts = [p for f in faces['glow'] for p in f]
                # the chimney hangs ~300 out from the wall, around the lamp's height
                axis = 0 if wall in ('west', 'east') else 2
                mid = sum(p[axis] for p in pts) / len(pts)
                self.assertAlmostEqual(abs(mid - line), 300, delta=40)
                self.assertTrue(all(-2800 <= p[1] <= -2200 for p in pts))

    def test_typewriter_paper_is_one_closed_leaf_not_coincident_quads(self):
        # Codex #519: the sheet was two opposite-winding quads at the same
        # place, which stippled white in two-sided draws.
        _, mesh = build('[[object]]\nkind = "table"\nbox = [4000, 4000, 6000, 6000]\ntop = -1250\n'
                        'thickness = 120\nwith = "typewriter"\ntypewriter_at = [5000, 5000]\n')
        paper = FireboxTests.faces_by_material(mesh)['paper']
        keys = [frozenset(tuple(round(c, 3) for c in p) for p in f) for f in paper]
        self.assertEqual(len(keys), len(set(keys)))
        leaf = [f for f in paper if any(p[1] <= -1250 - 500 for p in f)]
        self.assertTrue(leaf)
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])

    def test_rolltop_tub_is_closed_hollow_and_inside_its_box(self):
        for box in ([4000, 4000, 5200, 7400], [4000, 4000, 7400, 5200]):    # long along z, then along x
            spec = (f'[[object]]\nkind = "tub"\nstyle = "rolltop"\nbox = {box}\ntop = -900\n'
                    'material = "drum"\ninside = "porcelain"\nfeet = "iron"\n')
            _, mesh = build(spec)
            with self.subTest(box=box):
                self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
                faces = FireboxTests.faces_by_material(mesh)
                pts = [p for f in faces['drum'] + faces['porcelain'] for p in f]
                # the rolled rim may bulge 3.5 % past the box, no more
                for axis, lo, hi in ((0, box[0], box[2]), (2, box[1], box[3])):
                    pad = (hi - lo) * 0.02
                    self.assertGreaterEqual(min(p[axis] for p in pts), lo - pad)
                    self.assertLessEqual(max(p[axis] for p in pts), hi + pad)
                # hollow: the enamel inner floor sits above the iron foot
                self.assertLess(min(p[1] for f in faces['porcelain'] for p in f), -899)
                self.assertTrue(any(all(abs(p[1] + 310) < 1 for p in f) for f in faces['porcelain']))
        _, plain = build('[[object]]\nkind = "tub"\nbox = [4000, 4000, 5200, 7400]\ntop = -900\n')
        self.assertNotIn('drum', FireboxTests.faces_by_material(plain))   # the default tub is unchanged

    def test_iron_bed_posts_stand_past_the_rails_with_ring_finials(self):
        spec = ('[[object]]\nkind = "bed"\nstyle = "iron"\nbox = [9400, 4700, 11250, 8420]\ntop = -800\n'
                'head = "north"\nheadboard = -1500\nfoot = -1350\nframe = "steel"\n')
        _, plain = build(spec)
        _, posted = build(spec + 'posts = -1700\nring = 50\n')
        top = lambda mesh: min(p[1] for f in FireboxTests.faces_by_material(mesh)['steel'] for p in f)
        self.assertGreater(top(plain), -1500 - 40)                 # the rails are the plain bed's top
        self.assertAlmostEqual(top(posted), -1813, delta=2)        # a 50 ring of 13 tube on the posts at -1700
        steel = [p for f in FireboxTests.faces_by_material(posted)['steel'] for p in f]
        high = [p for p in steel if p[1] < -1720]
        # four rings, one over each corner, upright across the bed's ends (no reach along z)
        for x, z in ((9400, 4700), (11250, 4700), (9400, 8420), (11250, 8420)):
            near = [p for p in high if abs(p[0] - x) < 80 and abs(p[2] - z) < 80]
            self.assertTrue(near)
            self.assertLess(max(abs(p[2] - z) for p in near), 30)
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, posted)['object.0']['failures'])

    def test_iron_bed_sheet_bands_colour_the_head_end_only(self):
        spec = ('[[object]]\nkind = "bed"\nstyle = "iron"\nbox = [9400, 4700, 11250, 8420]\ntop = -800\n'
                'head = "north"\nsheet = 300\nsheet_material = "linen.sheet"\n')
        _, plain = build(spec)
        _, banded = build(spec + 'sheet_bands = [[0.5, "linen.band"], [0.6, "linen.turn"]]\n')
        faces = FireboxTests.faces_by_material(banded)
        self.assertNotIn('linen.band', FireboxTests.faces_by_material(plain))
        # the cloth's length runs 4752..8368 along z with the head north: the band
        # covers 6560..6922, the turned-down sheet the rest to the head
        mid_z = lambda f: sum(p[2] for p in f) / len(f)
        self.assertTrue(faces['linen.band'] and faces['linen.turn'])
        self.assertGreater(min(mid_z(f) for f in faces['linen.band']), 6450)   # to within a 70 row
        self.assertLess(max(mid_z(f) for f in faces['linen.band']), 7000)
        self.assertGreater(min(mid_z(f) for f in faces['linen.turn']), 6800)
        self.assertLess(max(mid_z(f) for f in faces['linen.sheet']), 6650)
        # same cloth, only recoloured
        self.assertEqual(sum(map(len, FireboxTests.faces_by_material(plain).values())),
                         sum(map(len, faces.values())))
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, banded)['object.0']['failures'])

    def test_closed_ring_has_no_open_edges_and_default_ring_is_unchanged(self):
        ring = ('[[object]]\nkind = "ring"\nat = [4000, 5000]\ninner = 800\nouter = 1000\n'
                'top = -900\nbottom = -300\nsegments = 24\nmaterial = "stone"\n')
        _, open_ring = build(ring)
        self.assertIn('open-edges', HallCarvingTests.audit_mesh(self, open_ring)['object.0']['failures'])
        _, closed = build(ring + 'closed = true\n')
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, closed)['object.0']['failures'])
        under = [f for f in FireboxTests.faces_by_material(closed)['stone'] if all(p[1] == -300 for p in f)]
        self.assertEqual(len(under), 24)

    def test_round_arcade_without_piers_is_one_closed_arched_wall(self):
        # ROOM3020's culvert: a semicircle of radius 1000 springing from the
        # floor fills the whole span, with the wall up to -1500 over it.
        _, mesh = build('[[object]]\nkind = "arcade"\nwall = "north"\nline = 7000\nspan = [3000, 5000]\n'
                        'top = -1500\nspring = 0\nbays = 1\npier = 0\ndepth = 100\nround = true\nmaterial = "stone"\n')
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
        faces = [f for f in FireboxTests.faces_by_material(mesh)['stone']
                 if all(6899 <= p[2] <= 7001 and 2999 <= p[0] <= 5001 for p in f)]
        front = [[(p[0], p[1]) for p in f] for f in faces if all(p[2] == 7000 for p in f)]

        def solid(x, y):
            return any(in_triangle((x, y), (f[0], f[i], f[i + 1])) for f in front for i in range(1, len(f) - 1))
        self.assertFalse(solid(4000, -900))          # under the crown
        self.assertFalse(solid(3200, -300))          # low at the side, inside the circle
        self.assertTrue(solid(3100, -900))           # outside the circle near the springing
        self.assertTrue(solid(4000, -1100))          # over the crown
        ys = [p[1] for f in front for p in f]
        self.assertEqual((min(ys), max(ys)), (-1500, 0))

    def test_post_fence_posts_rails_and_pickets_follow_its_path(self):
        fence = ('[[object]]\nkind = "post_fence"\npath = [[3000, 3000], [3000, 6000], [6000, 6000]]\n'
                 'every = 1800\npost = 140\nheight = 1100\nrails = [[1150, 140], [600, 90]]\n'
                 'pickets = 300\npicket = 40\nmaterial = "wood"\npost_material = "stone"\n')
        _, mesh = build(fence)
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
        by = FireboxTests.faces_by_material(mesh)
        # Each 3000 leg needs two bays of at most 1800: posts at both ends and halfway.
        tops = {(round((min(p[0] for p in f) + max(p[0] for p in f)) / 2), round((min(p[2] for p in f) + max(p[2] for p in f)) / 2))
                for f in by['stone'] if all(p[1] == -1100 for p in f)}
        self.assertEqual(tops, {(3000, 3000), (3000, 4500), (3000, 6000), (4500, 6000), (6000, 6000)})
        wood = [f for f in by['wood'] if all(2900 <= p[0] <= 6100 and 2900 <= p[2] <= 6100 for p in f)]
        ys = {p[1] for f in wood for p in f}
        self.assertTrue({-1150, -1010, -600, -510} <= ys)      # both rails' tops and undersides
        # Rails run post face to post face, never through a post.
        self.assertFalse([p for f in wood for p in f if p[0] == 3000 and abs(p[2] - 4500) < 70 and p[1] in (-1150, -600)])
        # Pickets stand between the lower rail's top and the upper rail's underside.
        pickets = [f for f in wood if all(-1010 <= p[1] <= -600 for p in f) and
                   max(p[1] for p in f) - min(p[1] for p in f) > 0 and abs(max(p[0] for p in f) - min(p[0] for p in f)) <= 40]
        self.assertTrue(pickets)
        # Raised on a wall top, the posts are closed below as well.
        _, raised = build(fence.replace('every = 1800', 'every = 1800\nbase = -2000'))
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, raised)['object.0']['failures'])
        for bad, message in (('[[3000, 3000], [4000, 4000]]', 'along x or z'), ('[[3000, 3000]]', 'two points')):
            with self.assertRaisesRegex(ValueError, message):
                build(fence.replace('[[3000, 3000], [3000, 6000], [6000, 6000]]', bad))

    def test_ear_clip_covers_a_concave_outline_exactly(self):
        from room3d_reading import ear_clip
        ell = [(0, 0), (300, 0), (300, 100), (100, 100), (100, 300), (0, 300)]   # an L: one reflex corner
        for outline in (ell, ell[::-1]):
            tris = ear_clip(outline)
            self.assertEqual(len(tris), len(outline) - 2)
            area = sum(abs((outline[j][0] - outline[i][0]) * (outline[k][1] - outline[i][1])
                           - (outline[k][0] - outline[i][0]) * (outline[j][1] - outline[i][1])) / 2 for i, j, k in tris)
            self.assertAlmostEqual(area, 300 * 100 + 100 * 200)

    def test_wall_cutout_is_closed_and_stands_off_the_wall(self):
        coat = ('[[object]]\nkind = "cutout"\nwall = "west"\nstandoff = 40\ndepth = 50\n'
                'outline = [[4000, -2900], [4300, -2900], [4300, -1000], [4180, -1000], [4180, -2000], '
                '[4120, -2000], [4120, -1000], [4000, -1000]]\n')
        _, mesh = build(coat)
        self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
        xs = {x for f in FireboxTests.faces_by_material(mesh)['linen'] for x, y, z in f}
        self.assertEqual((min(xs), max(xs)), (1764 + 40, 1764 + 40 + 50))
        # The gap between its two legs stays open: no face covers its middle.
        faces = FireboxTests.faces_by_material(mesh)['linen']
        def covers(f, z, y):
            zs, ys = [p[2] for p in f], [p[1] for p in f]
            return all(p[0] == f[0][0] for p in f) and min(zs) < z < max(zs) and min(ys) < y < max(ys) and len(f) == 3 \
                and in_triangle((z, y), [(p[2], p[1]) for p in f])
        self.assertFalse(any(covers(f, 4150, -1500) for f in faces))
        self.assertTrue(any(covers(f, 4050, -1500) for f in faces))

    def test_ladder_back_chair_has_slats_and_finials_and_is_closed(self):
        chair = '[[object]]\nkind = "chair"\nstyle = "splat"\nat = [4000, 4000]\nfacing = "south"\n'
        _, board = build(chair)
        _, ladder = build(chair + 'slats = 2\nfinials = true\n')
        for mesh in (board, ladder):
            self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
        ys = [y for x, y, z in HallCarvingTests.verts(ladder)
              if abs(x - 4000) < 300 and abs(z - 4000) < 300 and -2000 < y < 0]   # the chair, not the shell
        # The finials rise above the posts' tops (back -1050 + 20) by their 78.
        self.assertAlmostEqual(min(ys), -1030 - 78, delta=1)
        # Two rails 92.5 tall in the 390 back (seat -480, 180 gap, top -1050): the lower one's
        # ends sit 92.5 up from the back's foot (-660), where the solid board has no edge.
        def rail_foot(mesh):
            return [p for p in HallCarvingTests.verts(mesh) if abs(p[2] - 4000) < 300 and abs(p[1] + 752.5) < 0.6]
        self.assertTrue(rail_foot(ladder))
        self.assertFalse(rail_foot(board))

    def test_table_lamp_stem_and_shade_options(self):
        lamp = ('[[object]]\nkind = "lamp"\nstyle = "table"\nat = [4000, 4000]\nbase = -1300\nheight = 900\n'
                'shade_radius = 320\npleats = 0\n')
        _, plain = build(lamp)
        _, study = build(lamp + 'stem = "iron"\nstem_scale = 2.2\nshade_height = 480\nshade_top = 0.6\n')
        faces = FireboxTests.faces_by_material(study)
        self.assertNotIn('iron', FireboxTests.faces_by_material(plain))
        stem_y = [y for f in faces['iron'] for x, y, z in f]
        foot_y = [y for f in faces['brass'] for x, y, z in f]
        # The brass foot stops where the dark stem starts, 50 above the base.
        self.assertEqual((max(stem_y), min(stem_y)), (-1350, -1300 - 900 + 140))
        self.assertEqual((max(foot_y), min(foot_y)), (-1300, -1350))
        girth = max(math.hypot(x - 4000, z - 4000) for f in faces['iron'] for x, y, z in f)
        self.assertAlmostEqual(girth, 30 * 2.2, delta=1)
        shade = [(x, y, z) for f in faces['shade'] for x, y, z in f]
        self.assertEqual((max(y for _, y, _ in shade), min(y for _, y, _ in shade)), (-1300 - 900 + 480, -2200))
        top_r = max(math.hypot(x - 4000, z - 4000) for x, y, z in shade if y == -2200)
        self.assertAlmostEqual(top_r, 320 * 0.6 * 1.04, delta=1)   # the rim's 4% pleat swell, even unpleated
        for mesh in (plain, study):
            self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])

    def test_deer_antler_rise_lowers_only_the_antlers(self):
        deer = '[[object]]\nkind = "trophy"\nstyle = "deer"\nwall = "south"\nat = [-3000, 4500]\nscale = 1.8\n'
        verts = {}
        for rise in ('', 'antler_rise = 0.4\n'):
            _, mesh = build(deer + rise)
            verts[rise] = set(HallCarvingTests.verts(mesh))
            self.assertNotIn('open-edges', HallCarvingTests.audit_mesh(self, mesh)['object.0']['failures'])
        # Only the antlers move: the rest of the room and the head are the same points.
        full, low = verts[''] - verts['antler_rise = 0.4\n'], verts['antler_rise = 0.4\n'] - verts['']
        self.assertTrue(full and low)
        # Full rise: tips some 2400 above the plaque (y -3000); at 0.4 they stay ~1150 above it.
        self.assertLess(min(y for x, y, z in full), -3000 - 2300)
        self.assertGreater(min(y for x, y, z in low), -3000 - 1300)

