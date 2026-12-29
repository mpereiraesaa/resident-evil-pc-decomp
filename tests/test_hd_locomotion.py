"""Audit the actual private-source healthy movement, not just clip labels."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import hd_locomotion as loco

SOURCE = ROOT / 'build/hd-anim/pl00/model/pl/pl00/pl00_out.glb'


@unittest.skipUnless(SOURCE.exists(), 'private HD motion source is not bundled')
class HealthyLocomotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = loco.hdref.Gltf(str(SOURCE))
        cls.names = [a.get('name', '') for a in cls.source.j['animations']]

    def test_healthy_walk_and_run_do_not_pin_one_arm_against_abdomen(self):
        k = {v: i for i, v in enumerate(loco.POINTS)}
        for name, (_, original) in loco.CLIPS.items():
            with self.subTest(clip=name):
                points = loco.hd_frames(self.source, self.names.index(name))
                swings = np.ptp(points[:, [k['Lwr'], k['Rwr']], 2], axis=0)
                # The rejected cycles have 2-5 cm left wrist travel; healthy
                # cycles have over 40 cm, and comparable left/right reach.
                self.assertTrue(np.all(swings > .30), swings)
                self.assertLess(abs(float(swings[0] - swings[1])), .15)
                drops = points[:, [k['Lwr'], k['Rwr']], 1] - points[:, [k['Lsh'], k['Rsh']], 1]
                self.assertLess(abs(float(np.diff(drops.mean(axis=0))[0])), .10)
                self.assertIn(original, (2, 3))

    def test_export_keeps_original_timing_and_source_points(self):
        emd = loco.proto.Emd(str(ROOT / 'assets/USA/Enemy/Char10.emd'))
        clips = []
        for name, (tag, anim) in loco.CLIPS.items():
            frames = loco.hd_frames(self.source, self.names.index(name))
            og = loco.og_signal(emd, anim)
            offset, _ = loco.phase_offset(og, frames)
            clips.append(dict(tag=tag, anim=anim, og_frames=len(og), offset=offset, frames=frames))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'char10.r1anim'; loco.write_r1anim(path, clips)
            data = path.read_bytes()
        self.assertEqual(data[:8], b'R1ANIM01')
        self.assertEqual(struct.unpack_from('<I', data, 8)[0], 2)
        at = 12
        for expected in clips:
            tag, anim, count, phase, frames, points = struct.unpack_from('<IIIfII', data, at); at += 24
            self.assertEqual((tag, anim, count), (expected['tag'], expected['anim'], expected['og_frames']))
            self.assertEqual(points, len(loco.POINTS))
            self.assertAlmostEqual(phase, expected['offset'], places=6)
            restored = np.frombuffer(data, dtype='<f4', count=frames * points * 3, offset=at).reshape(frames, points, 3)
            np.testing.assert_array_equal(restored, expected['frames'].astype('<f4'))
            at += frames * points * 3 * 4
        self.assertEqual(at, len(data))

    def test_forward_gameplay_uses_weapon_cycles_instead_of_character_cycles(self):
        emd = loco.proto.Emd(str(ROOT / 'assets/USA/Enemy/Char10.emd'))
        for anim, expected in ((2, 28), (3, 20)):
            character = loco.og_signal(emd, anim)
            unarmed = loco.og_signal(emd, anim, ROOT / 'assets/USA/Players/W00.EMW')
            handgun = loco.og_signal(emd, anim, ROOT / 'assets/USA/Players/W02.EMW')
            self.assertEqual(len(unarmed), expected)
            self.assertNotEqual(len(character), len(unarmed))
            np.testing.assert_allclose(unarmed, handgun)
            name = next(name for name, (_, index) in loco.CLIPS.items() if index == anim)
            frames = loco.hd_frames(self.source, self.names.index(name))
            offset, score = loco.phase_offset(unarmed, frames)
            self.assertGreater(score, .3)
            self.assertTrue(0 <= offset < 1)


if __name__ == '__main__':
    unittest.main()
