"""Optional PBR authoring survives solids, textures and rectified window leaves."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from room3d_handmade import validate_surface, write_mtl
from room3d_reading import Palette, SOLIDS, Builder


class SurfaceAuthoringTests(unittest.TestCase):
    def test_water_preserves_albedo_and_exports_runtime_surface(self):
        palette = Palette({'materials': {'water': {'color': [.05, .08, .07], 'surface': [.08, 0, 0, 0]}}})
        palette.use('water')
        self.assertEqual(palette.spec['water']['kd'], (.05, .08, .07))
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder); write_mtl(out, 'water', palette.spec)
            self.assertIn('newmtl water\nKd 0.050 0.080 0.070\nre1_surface 0.08 0 0 0\n', (out / 'water.mtl').read_text())

    def test_variants_static_textures_and_global_isolation(self):
        original = copy.deepcopy(SOLIDS)
        palette = Palette({'materials': {'water': {'surface': [.08, 0, 0, 0]},
                                        'water.pool': {'surface': [.3, 0, .1, 0], 'color': [.1, .2, .3]},
                                        'iron': {'surface': [.4, .8, 0, 0], 'tile': [100, 100]}}})
        palette.use('water.pool'); palette.use('water.other')
        self.assertEqual(palette.spec['water.pool']['kd'], (.1, .2, .3))
        self.assertEqual(palette.spec['water.pool']['surface'], (.3, 0, .1, 0))
        self.assertEqual(palette.spec['water.other']['surface'], (.08, 0, 0, 0))
        palette.static['iron'] = 1; palette.use('iron')
        self.assertEqual(palette.spec['iron']['kd'], (1, 1, 1))
        self.assertEqual(palette.spec['iron']['surface'], (.4, .8, 0, 0))
        self.assertEqual(SOLIDS, original)
        self.assertNotIn('surface', Palette({}).spec['water'])

    def test_rectified_window_keeps_opacity_and_surface_without_generator_kwargs(self):
        palette = Palette({'materials': {'glass': {'opacity': .7, 'surface': [.08, 0, 0, 0]}}})
        builder = Builder.__new__(Builder); builder.palette = palette; builder.door_leaves = []
        name = builder._art_leaf((0,0,0), (1,0,0), (0,-1,0), 100, 200, {}, 'glass')
        self.assertEqual(palette.spec[name]['surface'], (.08, 0, 0, 0))
        self.assertEqual(palette.spec[name]['opacity'], .7)
        self.assertNotIn('surface', palette.extra['glass'])
        with tempfile.TemporaryDirectory() as folder:
            palette.use('glass'); palette.write_textures(Path(folder), 1)
            self.assertTrue((Path(folder) / palette.spec['glass']['map']).is_file())

    def test_invalid_authoring_fails_both_reader_and_writer(self):
        values = [None, [], [.08,0,0], [.08,0,0,0,0], [True,0,0,0], ['.08',0,0,0],
                  [float('nan'),0,0,0], [float('inf'),0,0,0], [.079,0,0,0], [1.001,0,0,0],
                  [.5,-.01,0,0], [.5,1.01,0,0], [.5,0,-.01,0], [.5,0,1.01,0],
                  [.5,0,0,-.01], [.5,0,0,20.01]]
        for value in values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    Palette({'materials': {'water': {'surface': value}}})
                with tempfile.TemporaryDirectory() as folder:
                    with self.assertRaises(ValueError):
                        write_mtl(Path(folder), 'bad', {'water': {'surface': value}})
        self.assertEqual(validate_surface([1,1,1,20]), (1.,1.,1.,20.))

    def test_default_mtl_remains_exact(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            write_mtl(out, 'plain', {'stone': {'kd': (.2,.3,.4), 'map': 'stone.png'}})
            self.assertEqual((out / 'plain.mtl').read_text(), '# Materials for the hand-authored plain mesh.\nnewmtl stone\nKd 0.200 0.300 0.400\nmap_Kd stone.png\n')


if __name__ == '__main__':
    unittest.main()
