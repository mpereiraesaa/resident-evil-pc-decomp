"""Installed asset sharing must preserve independent future room updates."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from room3d_storage import compact_mods, atomic_copy2, atomic_write_bytes, sha, trim_cache, cache_limit_mib


class StorageTests(unittest.TestCase):
    def test_shared_variants_keep_bytes_and_separate_on_update(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); mods = root / 'mods'
            a = mods / 'Stage1/room1000-wall.png'; a.parent.mkdir(parents=True)
            b = mods / 'Stage6/room6000-wall.png'; b.parent.mkdir(parents=True)
            a.write_bytes(b'original pixels'); b.write_bytes(a.read_bytes())
            untouched = mods / 'Stage1/other.png'; untouched.write_bytes(b'unique pixels')
            config = mods / 'Stage1/room1000.mtl'; config.write_bytes(a.read_bytes())
            external = root / 'source.png'; external.write_bytes(a.read_bytes())
            link = mods / 'Stage1/external.png'; link.symlink_to(external)
            before = {p: sha(p) for p in [a, b, untouched, config, external]}
            preview = compact_mods(mods)
            self.assertEqual(preview['duplicate_bytes'], len(a.read_bytes()))
            self.assertFalse(a.samefile(b))
            report = compact_mods(mods, apply=True)
            self.assertEqual(report['files_linked'], 1)
            self.assertTrue(a.samefile(b))
            self.assertFalse(a.samefile(external)); self.assertFalse(a.samefile(config))
            self.assertTrue(link.is_symlink())
            self.assertEqual(before, {p: sha(p) for p in before})
            if os.name != 'nt' and os.geteuid() != 0:
                with self.assertRaises(PermissionError):
                    a.write_bytes(b'accidental in-place edit')
            fixture = root / 'qa-copy.png'
            atomic_copy2(a, fixture)
            fixture.write_bytes(b'independent QA edit')
            self.assertEqual(a.read_bytes(), b'original pixels')
            self.assertEqual(compact_mods(mods, apply=True)['files_linked'], 0)
            replacement = root / 'new.png'; replacement.write_bytes(b'new pixels')
            atomic_copy2(replacement, a, digest=sha(replacement))
            self.assertEqual(a.read_bytes(), b'new pixels')
            self.assertEqual(b.read_bytes(), b'original pixels')
            a.unlink(); os.link(b, a)
            atomic_write_bytes(b, b'other revision')
            self.assertEqual(a.read_bytes(), b'original pixels')
            self.assertEqual(b.read_bytes(), b'other revision')

    def test_the_two_players_rooms_are_stored_once(self):
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory) / 'Stage1'; stage.mkdir()
            for name, data in (('room1050.r1m', b'room'), ('room1051.r1m', b'room'), ('room1050.space', b'field'),
                               ('room1051.space', b'field'), ('room1060.r1m', b'hall')):
                (stage / name).write_bytes(data)
            self.assertEqual(compact_mods(directory, apply=True)['files_linked'], 2)
            self.assertTrue((stage / 'room1050.r1m').samefile(stage / 'room1051.r1m'))
            atomic_write_bytes(stage / 'room1051.r1m', b'only hers')
            self.assertEqual((stage / 'room1050.r1m').read_bytes(), b'room')

    def test_failed_copy_or_link_preserves_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); stage = root / 'mods/Stage1'; stage.mkdir(parents=True)
            a = stage / 'a.obj'; b = stage / 'b.obj'
            a.write_bytes(b'mesh'); b.write_bytes(b'mesh')
            with self.assertRaisesRegex(ValueError, 'Source changed'):
                atomic_copy2(a, b, digest='wrong')
            with patch('room3d_storage.os.link', side_effect=OSError('disk failure')):
                with self.assertRaises(OSError): compact_mods(root / 'mods', apply=True)
            self.assertEqual(a.read_bytes(), b'mesh'); self.assertEqual(b.read_bytes(), b'mesh')
            self.assertEqual(sorted(p.name for p in stage.iterdir()), ['a.obj', 'b.obj'])

    def test_cache_scope_and_oldest_use_eviction(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            names = [f'rgba-v3-{i:08x}-00000000-00000001.bin' for i in range(3)]
            for i, name in enumerate(names):
                p = root / name; p.write_bytes(bytes(600 * 1024)); os.utime(p, (i + 1, i + 1))
            unrelated = root / 'save.bin'; unrelated.write_bytes(b'keep me')
            symlink = root / 'rgba-v3-ffffffff-00000000-00000001.bin'; symlink.symlink_to(unrelated)
            dry = trim_cache(root, 'texture', 1)
            self.assertEqual(dry['entries_removed'], 2)
            self.assertTrue((root / names[0]).exists())
            result = trim_cache(root, 'texture', 1, apply=True)
            self.assertEqual(result['after_bytes'], 600 * 1024)
            self.assertFalse((root / names[0]).exists()); self.assertTrue((root / names[2]).exists())
            self.assertTrue(symlink.is_symlink()); self.assertEqual(unrelated.read_bytes(), b'keep me')
            trim_cache(root, 'texture', 0, apply=True)
            self.assertFalse((root / names[2]).exists())

    def test_environment_budget_validation(self):
        for value, expected in [('0', 0), ('4096', 4096), ('8192', 8192),
                                ('-1', 4096), ('oops', 4096), ('1048577', 4096)]:
            with self.subTest(value=value), patch.dict(os.environ, RE1_TEXTURE_CACHE_MB=value):
                self.assertEqual(cache_limit_mib('texture'), expected)


if __name__ == '__main__':
    unittest.main()
