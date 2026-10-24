"""A library texture exemplar's `tile = [across, up]`: a repeat that is not square."""
import unittest
from tests.test_room3d_quality_tools import build
from room3d_handmade import Mesh

BOX = ('[[object]]\nkind="box"\nbox=[3000,3000,4000,3400]\ntop=-1500\n'
       'material="brass.test"\nomit=["bottom"]\n')


def exemplar(tile, extra=''):
    return f'[[exemplar]]\nmaterial="brass.test"\ntexture="wallpaper-test"\ntile={tile}\n{extra}'


class LibraryTileTests(unittest.TestCase):
    def make(self, tile, extra=''):
        return build(BOX + exemplar(tile, extra), top='static_paint=true\n')

    def test_two_sizes_reach_the_material(self):
        b, _ = self.make('[1000, 500]')
        self.assertEqual(b.palette.spec['brass.test']['tile'], (1000.0, 500.0))
        b, _ = self.make('1000')
        self.assertEqual(b.palette.spec['brass.test']['tile'], (1000, 1000))

    def test_up_size_scales_only_the_second_uv(self):
        def face_uvs(tile, corners, normal):
            spec = {'static_light': 1.0, 'tile': tile, 'sampler': 'linear_wrap'}
            mesh = Mesh('fixture', {'paper.test': spec}, lambda p, n: (1.0, 1.0, 1.0))
            mesh.emit(corners, [(0, 0)] * 4, 'paper.test', normal)
            return [tuple(map(float, l.split()[1:])) for l in mesh.lines if l.startswith('vt ')]
        extent = lambda uv, k: round(max(t[k] for t in uv) - min(t[k] for t in uv), 6)
        wall = [(0, 0, 0), (1000, 0, 0), (1000, -1000, 0), (0, -1000, 0)]   # facing -z, 1000 x 1000
        floor = [(0, 0, 0), (0, 0, 500), (1000, 0, 500), (1000, 0, 0)]      # facing up, 1000 along x, 500 along z
        uv = face_uvs((1000.0, 500.0), wall, (0, 0, -1))
        self.assertEqual((extent(uv, 0), extent(uv, 1)), (1.0, 2.0))     # one stripe across, two motifs up
        self.assertEqual(face_uvs((1000.0, 1000.0), wall, (0, 0, -1)), face_uvs((1000,), wall, (0, 0, -1)))
        uv = face_uvs((1000.0, 500.0), floor, (0, -1, 0))
        self.assertEqual((extent(uv, 0), extent(uv, 1)), (1.0, 1.0))     # across on x, up on z

    def test_malformed_sizes_and_grout_are_refused(self):
        for tile in ('[1000]', '[1000, 0]', '[1000, 500, 2]', '[1000, true]'):
            with self.subTest(tile=tile), self.assertRaisesRegex(ValueError, 'two finite positive sizes'):
                self.make(tile)
        with self.assertRaisesRegex(ValueError, 'width needs one or two finite positive numbers'):
            self.make('[1000, 500]', 'grout={width=-20}\n')

    def test_rectangular_tile_accepts_valid_grout_without_changing_its_period(self):
        builder, _ = self.make('[1000, 500]', 'grout={width=20}\n')
        self.assertEqual(builder.palette.spec['brass.test']['tile'], (1000.0, 500.0))



class CorniceMaterialTests(unittest.TestCase):
    """`cornice_material` (shell or zone): a painted cornice over wooden skirting."""
    def materials(self, zone):
        _, mesh = build(zone)          # build()'s extra text lands in its zone
        return {line.split()[1] for line in mesh.lines if line.startswith('usemtl ')}

    def test_the_cornice_takes_its_own_material(self):
        plain = self.materials('cornice = 300\n')
        painted = self.materials('cornice = 300\ncornice_material = "plaster.cornice"\n')
        self.assertNotIn('plaster.cornice', plain)
        self.assertIn('plaster.cornice', painted)
        self.assertEqual(plain - {'wood'}, painted - {'plaster.cornice', 'wood'})


if __name__ == '__main__':
    unittest.main()
