"""Default preservation and source/fixture contracts for opt-in authoring."""
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import room3d_reading as reading
from room3d_mansion_lighting import sconce_emitters


class AuthoringOptionsTests(unittest.TestCase):
    def setUp(self):
        self.baseline = json.loads((ROOT / 'room3d/qa/AUTHORING_DEFAULT_BASELINE_20261024.json').read_text())
        self.fixture = self.baseline['fixture']
        self.survey = patch.object(reading, 'survey', return_value={'cameras': []})
        self.survey.start()
        self.addCleanup(self.survey.stop)

    def builder(self, extra):
        data = copy.deepcopy(self.fixture)
        data.update(extra)
        return reading.Builder(data, Path('/fixture/Stage1/ROOM1110.RDT'))

    def test_legacy_default_meshes_and_scalar_grout_match_prechange_bytes(self):
        for name in ('sconce', 'chandelier'):
            record = self.baseline['records'][name]
            builder = self.builder(record['entry'])
            getattr(builder, record['method'])()
            self.assertEqual(hashlib.sha256('\n'.join(builder.mesh.lines).encode()).hexdigest(), record['sha256'])
            self.assertEqual(builder.mesh.triangles, record['triangles'])
        record = self.baseline['records']['grout']
        pixels = np.arange(32 * 32 * 3, dtype=np.uint8).reshape(32, 32, 3)
        self.assertEqual(hashlib.sha256(reading._library_grout(pixels, record['exemplar']).tobytes()).hexdigest(), record['sha256'])

    def test_globe_material_density_preserves_fixture_light_rig(self):
        entry = copy.deepcopy(self.baseline['records']['chandelier']['entry'])
        default = self.builder(entry)
        default.chandeliers()
        entry['chandelier'][0].update(globe_material='glow.orb', globe_rings=24, globe_segments=48)
        selected = self.builder(entry)
        selected.chandeliers()
        self.assertIn('usemtl glow.orb', selected.mesh.lines)
        self.assertTrue(selected.palette.spec['glow.orb']['emissive'])
        freeze = lambda value: json.dumps(value, sort_keys=True, default=lambda v: v.tolist())
        self.assertEqual(freeze(default.rig.__dict__), freeze(selected.rig.__dict__))
        self.assertGreater(selected.mesh.triangles, default.mesh.triangles)

    def test_malformed_globe_and_new_candle_options_are_rejected(self):
        for key, value in [('globe_material', ''), ('globe_material', None), ('globe_rings', True),
                           ('globe_rings', 1), ('globe_rings', 129), ('globe_rings', 2.5),
                           ('globe_segments', 2), ('globe_segments', 257), ('globe_segments', False)]:
            with self.subTest(key=key, value=value):
                data = copy.deepcopy(self.baseline['records']['chandelier']['entry'])
                data['chandelier'][0][key] = value
                with self.assertRaises(ValueError):
                    self.builder(data).chandeliers()
        for count in (0, 2, 4, True, '3', 3.0):
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.builder({'sconce': [{'wall': 'north', 'at': [-2000, 5000], 'style': 'bare_candles', 'candles': count}]}).sconces()

    def test_bare_candle_geometry_centres_match_independent_lighting_resolver(self):
        for wall in ('north', 'south', 'east', 'west'):
            for count in (1, 3):
                entry = {'wall': wall, 'at': [-2000, 5000], 'style': 'bare_candles', 'candles': count}
                builder = self.builder({'sconce': [entry]})
                with patch.object(builder.mesh, 'sphere', wraps=builder.mesh.sphere) as spheres:
                    builder.sconces()
                actual = [list(call.args[0]) for call in spheres.call_args_list]
                expected = sconce_emitters(entry, builder._wall_point(wall, entry['at']), reading.SIDES[wall])
                self.assertEqual(actual, expected)
                self.assertEqual(len(actual), count)

    def test_rectangular_wrap_joints_leave_all_interior_pixels_unchanged(self):
        pixels = np.arange(100 * 200 * 3, dtype=np.uint8).reshape(100, 200, 3)
        exemplar = {'tile': [2000, 1000], 'grout': {'width': [40, 20], 'color': [125, 124, 114]}}
        output = reading._library_grout(pixels, exemplar)
        np.testing.assert_array_equal(output[1:-1, 2:-2], pixels[1:-1, 2:-2])
        np.testing.assert_array_equal(output[:, :2], np.broadcast_to([125, 124, 114], output[:, :2].shape))
        np.testing.assert_array_equal(output[-1], np.broadcast_to([125, 124, 114], output[-1].shape))
        # Equivalent paired sizes preserve the scalar grid/board result.
        for boards in (False, True):
            legacy = {'tile': 2000, 'grout': {'width': 18, 'every': 1000, 'boards': boards, 'butts': 2, 'tones': 0.1}}
            paired = copy.deepcopy(legacy)
            paired['tile'] = [2000, 2000]
            paired['grout'].update(width=[18, 18], every=[1000, 1000])
            square = pixels[:100, :100]
            np.testing.assert_array_equal(reading._library_grout(square, legacy), reading._library_grout(square, paired))

    def test_malformed_rectangular_grout_is_rejected(self):
        base = {'tile': [2200, 1660], 'grout': {'width': [14, 10.6]}}
        for key, value in [('width', [0, 2]), ('width', True), ('width', [3000, 3]),
                           ('every', [100, 0]), ('every', [1e-300, 1000]), ('color', [0, 0, 256]), ('boards', 1),
                           ('butts', 0), ('tones', float('nan'))]:
            entry = copy.deepcopy(base)
            entry['grout'][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                reading._library_grout(np.zeros((32, 32, 3), dtype=np.uint8), entry)

    def test_original_source_is_native_cached_return_mapped_and_never_falls_back_to_hd(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'Stage1/RC1110.pak'
            path.parent.mkdir()
            path.write_bytes(struct.pack('<IIIhhHHHH', 16, 2, 4, 0, 0, 2, 1, 31, 31 << 5))
            builder = SimpleNamespace(reading={'room': 'ROOM6110', 'art_source': 'original'})
            with patch('room3d_render.default_hd_root', side_effect=AssertionError('HD lookup')), \
                 patch('room3d_render.art_path', side_effect=AssertionError('HD fallback')):
                source = reading.ArtSource(builder, root / 'Stage6/ROOM6110.RDT')
                image = source.image(None, 0)
                np.testing.assert_array_equal(image, [[[255, 0, 0], [0, 255, 0]]])
                self.assertEqual(image.dtype, np.float32)
                self.assertIs(source.image(None, 0), image)
                self.assertIsNone(source.image(None, 1))
                for room, camera in [('ROOM6110', True), ('../ROOM6110', 0), ('ROOM8110', 0), ('ROOM6110', -1)]:
                    with self.assertRaises(ValueError):
                        source.image(room, camera)

    def test_source_mode_validation_and_legacy_hd_lookup(self):
        for value in (None, True, 'auto', 'ORIGINAL', 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.builder({'art_source': value})
        builder = SimpleNamespace(reading={'room': 'ROOM1110'})
        with patch('room3d_render.default_hd_root', return_value=Path('/legacy-pack')), \
             patch('room3d_render.art_path', return_value=None) as lookup:
            self.assertIsNone(reading.ArtSource(builder, Path('/assets/Stage1/ROOM1110.RDT')).image(None, 2))
            lookup.assert_called_once_with(1, 0x11, 2, Path('/legacy-pack'), None)


if __name__ == '__main__':
    unittest.main()
