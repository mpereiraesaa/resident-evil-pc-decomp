"""Retained assets move without copies, while legacy launch paths still work."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from organize_asset_layout import organize
from install_mansion_lighting import safe_destination
from install_mansion_lighting import apply_install, sha


class AssetLayoutTests(unittest.TestCase):
    def fixture(self, root):
        (root / 'assets').mkdir()
        for name in ['build/room3d-playtest/mods', 'mods']:
            directory = root / name; directory.mkdir(parents=True)
            (directory / 'payload').write_bytes(b'asset data')

    def test_move_keeps_inodes_and_old_paths_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); self.fixture(root)
            old = root / 'build/room3d-playtest/mods/payload'
            inode = old.stat().st_ino
            self.assertEqual(len(organize(root)['moves']), 2)
            organize(root, apply=True)
            self.assertEqual(old.stat().st_ino, inode)
            self.assertEqual((root / 'assets/room3d/payload').stat().st_ino, inode)
            self.assertEqual((root / 'mods/payload').read_bytes(), b'asset data')
            self.assertEqual(organize(root, apply=True)['moves'], [])

    def test_failed_link_rolls_back_the_move(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); self.fixture(root)
            with patch.object(Path, 'symlink_to', side_effect=OSError('no directory links')):
                with self.assertRaises(OSError): organize(root, apply=True)
            self.assertTrue((root / 'build/room3d-playtest/mods/payload').is_file())
            self.assertFalse((root / 'assets/room3d').exists())

    def test_installer_accepts_asset_mount_but_rejects_escaping_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); self.fixture(root); organize(root, apply=True)
            target = root / 'build/room3d-playtest'; assets = root / 'assets/room3d'
            self.assertTrue(safe_destination(target, 'mods/Stage1/room1000.obj', assets))
            self.assertFalse(safe_destination(target, 'mods/../saves/save.dat', assets))
            (assets / 'Stage1').symlink_to(root / 'mods', target_is_directory=True)
            self.assertFalse(safe_destination(target, 'mods/Stage1/room1000.obj', assets))

    def test_verified_install_updates_canonical_assets_and_pins_mount(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); self.fixture(root); organize(root, apply=True)
            target = root / 'build/room3d-playtest'; assets = root / 'assets/room3d'
            stage = assets / 'Stage1'; stage.mkdir()
            picture = stage / 'test.png'; picture.write_bytes(b'old texture')
            snapshot = root / 'snapshot'; snapshot.mkdir()
            (snapshot / 'snapshot.json').write_text('{}')
            source = snapshot / 'test.png'; source.write_bytes(b'new texture')
            entry = dict(relative='mods/Stage1/test.png', source=str(source),
                         sha256=sha(source), before=sha(picture))
            plan = dict(target=str(target), mods_root=str(assets), snapshot=str(snapshot),
                        snapshot_sha256=sha(snapshot / 'snapshot.json'), sources=1,
                        variants=1, changed_files=1, entries=[entry])
            path = root / 'plan.json'; path.write_text(json.dumps(plan))
            receipt = apply_install(plan, path)
            self.assertEqual(receipt['status'], 'installed_verified')
            self.assertEqual(picture.read_bytes(), b'new texture')
            other = root / 'other'; other.mkdir()
            (target / 'mods').unlink(); (target / 'mods').symlink_to(other, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'location changed'):
                apply_install(plan, path)


if __name__ == '__main__':
    unittest.main()
