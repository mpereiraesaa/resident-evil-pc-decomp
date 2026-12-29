"""Opt-in material dissolve: authoring isolation and composited preview controls."""
from pathlib import Path
import copy
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from room3d_handmade import material_opacity, write_mtl
from room3d_reading import Palette, SOLIDS, Builder
from room3d_render import load_scene, read_opacities, Renderer


class OpacityAuthoringTests(unittest.TestCase):
    def test_defaults_and_optional_metadata_are_isolated(self):
        original = copy.deepcopy(SOLIDS)
        palette = Palette({'materials': {'iron': {'opacity': .3},
                                        'iron.clear': {'opacity': 0},
                                        'glass': {'opacity': .6, 'color': [1, .8, .7]},
                                        'glass.blue': {'opacity': .4}}})
        for name, opacity in [('iron', .3), ('iron.clear', 0), ('glass', .6),
                              ('glass.blue', .4), ('glass.green', .6)]:
            palette.use(name)
            self.assertEqual(palette.spec[name]['opacity'], opacity)
            self.assertNotIn('opacity', palette.extra.get(name, {}))
        self.assertEqual(SOLIDS, original)
        untouched = Palette({}); untouched.use('iron')
        self.assertNotIn('opacity', untouched.spec['iron'])
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            write_mtl(out, 'default', untouched.spec)
            self.assertNotIn('\nd ', (out / 'default.mtl').read_text())
            write_mtl(out, 'glass', palette.spec)
            parsed = read_opacities(out / 'glass.mtl')
            self.assertEqual(parsed['glass.blue'], .4)
            self.assertEqual(parsed['iron.clear'], 0)

    def test_static_maps_and_rectified_window_leaf_keep_metadata(self):
        palette = Palette({'materials': {'iron': {'opacity': .2, 'tile': [1000, 1000]},
                                        'glass': {'opacity': .65}}})
        palette.static['iron'] = 1
        palette.use('iron')
        self.assertEqual(palette.spec['iron']['kd'], (1, 1, 1))
        self.assertEqual(palette.spec['iron']['opacity'], .2)
        builder = Builder.__new__(Builder)
        builder.palette, builder.door_leaves = palette, []
        name = builder._art_leaf((0,0,0), (1,0,0), (0,-1,0), 100, 200, {}, 'glass')
        self.assertEqual(palette.spec[name]['opacity'], .65)
        self.assertTrue(palette.spec[name]['emissive'])
        with tempfile.TemporaryDirectory() as folder:
            palette.write_textures(Path(folder), 1)  # opacity must never leak into texture kwargs
            self.assertTrue((Path(folder) / palette.spec[name]['map']).is_file())

    def test_bad_authoring_fails_before_export(self):
        for value in [True, False, None, '.5', [], {}, float('nan'), float('inf'), -.01, 1.01]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    Palette({'materials': {'glass': {'opacity': value}}})
                with tempfile.TemporaryDirectory() as folder:
                    with self.assertRaises(ValueError):
                        write_mtl(Path(folder), 'bad', {'glass': {'opacity': value}})
        self.assertEqual(material_opacity(1), 1.)

    def test_invalid_mtl_retains_previous_dissolve(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'test.mtl'
            p.write_text('d .1\nnewmtl glass\nd .35 # comment\nd nan\nd 2\nd -.1\nd .2 garbage\nd nope\nnewmtl opaque\nKd 1 1 1\n')
            self.assertEqual(read_opacities(p), {'glass': .35, 'opaque': 1})


def pane_fixture(out, dissolve=.5):
    lines = ['mtllib room1060.mtl']; offset = 0
    # Same material on separate objects: reversing the camera must reverse order.
    for label, z, material, half in [('red', 40, 'red', 30), ('blue', 60, 'blue', 30),
                                    ('front', 20, 'white', 2), ('back', 80, 'white', 2),
                                    ('red-far', 90, 'red', 2)]:
        lines += [f'# obj {label} pane', f'g object-{label}', f'usemtl {material}']
        shift = 100 if label == 'red-far' else 0
        lines += [f'v {x + shift} {y} {z} 1 1 1' for x, y in [(-half,-half),(half,-half),(half,half),(-half,half)]]
        lines += [f'f {offset+1} {offset+2} {offset+3} {offset+4}']; offset += 4
    (out / 'room1060.obj').write_text('\n'.join(lines)+'\n')
    (out / 'room1060.mtl').write_text(f'newmtl red\nKd 1 0 0\nd {dissolve}\nnewmtl blue\nKd 0 0 1\nd {dissolve}\nnewmtl white\nKd 1 1 1\n')
    with patch('room3d_render.art_cameras', return_value=[]):
        return load_scene(out / 'room1060.obj', out / 'unused.RDT')


class OpacityPreviewSceneTests(unittest.TestCase):
    def test_material_draws_split_by_object(self):
        with tempfile.TemporaryDirectory() as folder:
            scene = pane_fixture(Path(folder))
            alpha = [d for d in scene.draws if d.dissolve]
            self.assertEqual(len(alpha), 3)
            for draw in alpha:
                self.assertEqual(len(set(draw.labels)), 1)
                self.assertTrue(np.all(draw.colors[..., 3] == .5))
            self.assertEqual(sum(d.positions.shape[0] for d in scene.draws), 10)


class OpacityPreviewGPUTests(unittest.TestCase):
    def test_panes_reverse_order_and_keep_opaque_occlusion(self):
        try:
            import moderngl
            moderngl.create_standalone_context(backend='egl').release()
        except Exception as error:
            self.skipTest(str(error))
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            renderer = Renderer(pane_fixture(out), 160, 120)
            front, labels, _ = renderer.render((0, 0, 0), (0, 0, 100), ids=True)
            back = renderer.render((0, 0, 120), (0, 0, 0))
            # Off centre: red over blue over magenta, then blue over red over magenta.
            np.testing.assert_allclose(front[60, 105], [191, 0, 128], atol=2)
            np.testing.assert_allclose(back[60, 105], [128, 0, 191], atol=2)
            np.testing.assert_array_equal(front[60, 80], [255, 255, 255])
            np.testing.assert_array_equal(back[60, 80], [255, 255, 255])
            self.assertTrue(renderer.fbo.depth_mask)
            # Fully clear still contributes geometry to source-ID diagnostics.
            clear_renderer = Renderer(pane_fixture(out, 0), 160, 120)
            clear, clear_labels, _ = clear_renderer.render((0, 0, 0), (0, 0, 100), ids=True)
            np.testing.assert_array_equal(clear[60, 105], [255, 0, 255])
            self.assertGreaterEqual(clear_labels[60, 105], 0)


if __name__ == '__main__':
    unittest.main()
