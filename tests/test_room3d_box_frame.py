"""Exemplar `uv_box_frame` (Codex #220): normal-based box UVs in a rotated frame."""
from pathlib import Path
import tempfile
import unittest
from tests.test_room3d_quality_tools import build, Builder, load_reading, ASSETS
from room3d_handmade import Mesh
from room3d_reading import box_frame

# A rail rising along +x (-Y is up): local y runs along it, local z across.
ALONG = (0.8, -0.6, 0.0)
FRAME = {'origin': [1000.0, -900.0, 500.0], 'x': [-0.6, -0.8, 0.0], 'y': list(ALONG), 'z': [0.0, 0.0, 1.0]}
LENGTH, HALF_X, HALF_Z, SIZE = 1000.0, 40.0, 30.0, 260.0


def world(frame, lx, ly, lz):
    return tuple(frame['origin'][k] + lx * frame['x'][k] + ly * frame['y'][k] + lz * frame['z'][k] for k in range(3))


def bar_faces(frame):
    """The rail's six faces as (world corners, world normal), wound outward."""
    faces = []
    for axis, half in ((0, HALF_X), (2, HALF_Z)):
        other = 2 if axis == 0 else 0
        other_half = HALF_Z if axis == 0 else HALF_X
        for sign in (1, -1):
            corners = []
            for ly, lo in ((0, -1), (0, 1), (LENGTH, 1), (LENGTH, -1)):
                local = [0.0, ly, 0.0]
                local[axis], local[other] = sign * half, lo * other_half
                corners.append(world(frame, *local))
            normal = [sign * frame['xz'[axis == 2]][k] for k in range(3)]
            faces.append((corners, normal))
    for ly, sign in ((0, -1), (LENGTH, 1)):
        corners = [world(frame, sx * HALF_X, ly, sz * HALF_Z) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        faces.append((corners, [sign * v for v in frame['y']]))
    return faces


def emit_bar(frame, spec_frame, phase=(0.0, 0.0, 0.0)):
    spec = {'static_light': 1.0, 'tile': (SIZE, SIZE), 'sampler': 'linear_wrap'}
    if spec_frame is not None:
        spec['box_frame'] = spec_frame
    mesh = Mesh('fixture', {'wood.rail': spec}, lambda p, n: (1.0, 1.0, 1.0))
    mesh.phase = phase
    for corners, normal in bar_faces(frame):
        mesh.emit(corners, [(0, 0)] * 4, 'wood.rail', normal)
    uvs = [tuple(map(float, line.split()[1:])) for line in mesh.lines if line.startswith('vt ')]
    return [uvs[i:i + 4] for i in range(0, len(uvs), 4)], mesh


def extent(face, k):
    return max(uv[k] for uv in face) - min(uv[k] for uv in face)


def area(face):
    return abs(sum(face[i][0] * face[(i + 1) % 4][1] - face[(i + 1) % 4][0] * face[i][1] for i in range(4))) / 2


class BoxFrameUvTests(unittest.TestCase):
    def test_grain_runs_along_the_sloped_rail_on_every_long_side(self):
        faces, _ = emit_bar(FRAME, box_frame(FRAME))
        for face in faces[:4]:                     # the four long sides: top, bottom, front, back
            self.assertAlmostEqual(extent(face, 1), LENGTH / SIZE, places=3)
            self.assertLess(extent(face, 0), 2 * HALF_X / SIZE + 1e-3)
            self.assertGreater(area(face), 0.0)
        for face in faces[4:]:                     # end caps keep a valid square of the tile
            self.assertAlmostEqual(extent(face, 0), 2 * HALF_X / SIZE, places=3)
            self.assertAlmostEqual(extent(face, 1), 2 * HALF_Z / SIZE, places=3)

    def test_world_box_mapping_turns_the_top_grain_across_the_rail(self):
        faces, _ = emit_bar(FRAME, None)
        self.assertLess(extent(faces[1], 1), 2 * HALF_Z / SIZE + 1e-3)   # the upper face: grain across the rail

    def test_frame_changes_uvs_only(self):
        _, framed = emit_bar(FRAME, box_frame(FRAME))
        _, plain = emit_bar(FRAME, None)
        self.assertEqual([l for l in framed.lines if not l.startswith('vt ')],
                         [l for l in plain.lines if not l.startswith('vt ')])

    def test_identity_frame_matches_the_world_mapping(self):
        identity = {'origin': [0, 0, 0], 'x': [1, 0, 0], 'y': [0, 1, 0], 'z': [0, 0, 1]}
        _, framed = emit_bar(FRAME, box_frame(identity))
        _, plain = emit_bar(FRAME, None)
        self.assertEqual(framed.lines, plain.lines)

    def test_a_storey_with_its_origin_moved_gets_the_same_uvs(self):
        upper = dict(FRAME, origin=[FRAME['origin'][0], FRAME['origin'][1] + 6800, FRAME['origin'][2]])
        lower, _ = emit_bar(FRAME, box_frame(FRAME))
        moved, _ = emit_bar(upper, box_frame(upper), phase=(0.0, -6800.0, 0.0))
        self.assertEqual(lower, moved)

    def test_invalid_frames_are_rejected(self):
        bad = [None, [1, 2, 3], {'origin': [0, 0, 0], 'x': [1, 0, 0], 'y': [0, 1, 0]},
               dict(FRAME, w=[0, 0, 1]), dict(FRAME, origin=[0, 0]), dict(FRAME, origin=[0, float('inf'), 0]),
               dict(FRAME, x=[True, 0, 0]), dict(FRAME, x=['1', 0, 0]), dict(FRAME, x=[1.0, 0.1, 0.0]),
               dict(FRAME, x=[0.0, 0.0, 1.0]), dict(FRAME, x=[0.6, 0.8, 0.0])]   # last: left-handed
        for frame in bad:
            with self.subTest(frame=frame), self.assertRaisesRegex(ValueError, 'uv_box_frame'):
                box_frame(frame)


class BoxFrameReadingTests(unittest.TestCase):
    OBJECT = ('[[object]]\nkind="globe"\nat=[3300,4000]\ny=-1800\nradius=70\n'
              'rings=16\nsegments=32\nprecision=3\nmaterial="brass.test"\n')
    EXEMPLAR = ('[[exemplar]]\nmaterial="brass.test"\ncamera=0\nat=[3000,-1700,2250]\n'
                'a=[3200,-1700,2250]\nb=[3000,-1900,2250]\nside=130\n')
    FRAME = 'uv_box_frame={origin=[3300,-1800,4000],x=[-0.6,-0.8,0],y=[0.8,-0.6,0],z=[0,0,1]}\n'

    def make(self, controls='', top='static_paint=true\n'):
        return build(self.OBJECT + self.EXEMPLAR + controls, top=top)

    def test_reading_frame_reaches_the_material_and_changes_only_uvs(self):
        a, plain = self.make()
        b, framed = self.make(self.FRAME)
        self.assertNotIn('box_frame', a.palette.spec['brass.test'])
        self.assertEqual(b.palette.spec['brass.test']['box_frame'],
                         ((3300, -1800, 4000), (-0.6, -0.8, 0), (0.8, -0.6, 0), (0, 0, 1)))
        self.assertEqual([l for l in plain.lines if not l.startswith('vt ')],
                         [l for l in framed.lines if not l.startswith('vt ')])
        self.assertNotEqual(plain.lines, framed.lines)

    def test_frame_cannot_combine_with_planar_frames_or_like_or_projection(self):
        for controls in ['uv_origin=[1,2,3]\nuv_axes="xy"\n', 'uv_period=[140,140]\n']:
            with self.subTest(controls=controls), self.assertRaisesRegex(ValueError, 'cannot be combined'):
                self.make(self.FRAME + controls)
        with self.assertRaisesRegex(ValueError, 'cannot override a like'):
            self.make('[[exemplar]]\nmaterial="brass.alias"\nlike="brass.test"\n' + self.FRAME)
        with self.assertRaisesRegex(ValueError, 'require static_paint'):
            self.make(self.FRAME, top='')
        with self.assertRaisesRegex(ValueError, 'orthonormal'):
            self.make(self.FRAME.replace('z=[0,0,1]', 'z=[0,0,2]'))

    def test_storey_and_widening_move_the_frame_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'ROOM4020.toml').write_text(
                'room="ROOM4020"\nstatic_paint=true\nseed=1\n[shell]\nfloor=0\nceiling=-4200\nauto_ceiling=false\n'
                '[[zone]]\nbox=[1764,2250,7074,8136]\n' + self.OBJECT + self.EXEMPLAR + self.FRAME)
            (p / 'ROOM7030.toml').write_text('room="ROOM7030"\nbase={reading="ROOM4020",y=6800}\n')
            lower, upper = load_reading(p / 'ROOM4020.toml'), load_reading(p / 'ROOM7030.toml')
            self.assertEqual(upper['exemplar'][0]['uv_box_frame']['origin'], [3300, 5000, 4000])
            meshes = [Builder(r, ASSETS / 'Stage4/ROOM4020.RDT').build() for r in (lower, upper)]
            self.assertEqual([l for l in meshes[0].lines if l.startswith('vt ')],
                             [l for l in meshes[1].lines if l.startswith('vt ')])
        b, _ = self.make(self.FRAME, top='static_paint=true\nstretch_x=[[3200,500]]\n')
        self.assertEqual(b.reading['exemplar'][0]['uv_box_frame']['origin'], [3800, -1800, 4000])


if __name__ == '__main__':
    unittest.main()
