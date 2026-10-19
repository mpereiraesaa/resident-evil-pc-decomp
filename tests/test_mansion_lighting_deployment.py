import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import install_mansion_lighting as installer
from verify_mansion_lighting import verify, sha


class DeploymentTests(unittest.TestCase):
    def test_variant_identity_allows_names_but_rejects_geometry_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); profiles = root / 'profiles'; profiles.mkdir()
            (profiles / 'ROOM1000.toml').write_text('source="ROOM1000"\n')
            records = []
            for name in ['room1000', 'room1001', 'room6000', 'room6001']:
                folder = root / 'mods' / ('Stage' + name[4]); folder.mkdir(parents=True, exist_ok=True)
                mesh = folder / (name + '.obj'); mesh.write_text(f'# {name}\nmtllib {name}.mtl\nv 1 2 3\n')
                mtl = folder / (name + '.mtl'); mtl.write_text(f'newmtl wall\nmap_Kd {name}.png\n')
                texture = folder / (name + '.png'); texture.write_bytes(b'same albedo')
                rig = mesh.with_suffix('.lights'); rig.write_text('modern_lighting 1\nlight same source\n')
                records.append(dict(room=name.upper(), mesh_sha256=sha(mesh), lights_sha256=sha(rig), lights=1,
                                    sidecars={}, materials={mtl.name: sha(mtl), texture.name: sha(texture)}))
            manifest = root / 'snapshot.json'; manifest.write_text(json.dumps(dict(rooms=records)))
            self.assertTrue(verify(root, profiles)['paired_physical_identity'])
            changed = root / 'mods/Stage6/room6001.obj'
            changed.write_text(changed.read_text().replace('v 1 2 3', 'v 4 5 6'))
            records[-1]['mesh_sha256'] = sha(changed)  # Internally valid hashes do not excuse a stale room.
            manifest.write_text(json.dumps(dict(rooms=records)))
            with self.assertRaisesRegex(ValueError, 'physical source/return/character mismatch'):
                verify(root, profiles)

    def test_offline_cache_rejects_changed_rig_and_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            verified = dict(snapshot_sha256='frozen', pairs=[dict(source='room1000')],
                            files={'mods/Stage1/room1000.obj': 'geometry',
                                   'mods/Stage1/room1000.lights': 'lighting'})
            manifest = dict(snapshot_sha256='frozen', rooms=[dict(room='ROOM1000',
                            mesh_sha256='geometry', rig_sha256='different lighting')])
            path = root / 'cache-manifest.json'
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, 'cache source changed'):
                installer.verified_caches(verified, path)
            manifest['snapshot_sha256'] = 'another snapshot'
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, 'another snapshot'):
                installer.verified_caches(verified, path)

    def make_plan(self, root):
        target = root / 'play'; target.mkdir(); snapshot = root / 'snapshot'; snapshot.mkdir()
        (snapshot / 'snapshot.json').write_text('{}')
        (snapshot / 'a').write_bytes(b'new a'); (snapshot / 'b').write_bytes(b'new b')
        (target / 'a').write_bytes(b'old a'); (target / 'unrelated').write_bytes(b'keep')
        entries = [dict(relative=name, source=str(snapshot / name), sha256=sha(snapshot / name),
                        before=installer.current_sha(target / name)) for name in ['a', 'b']]
        plan = dict(target=str(target), snapshot=str(snapshot), snapshot_sha256=sha(snapshot / 'snapshot.json'),
                    sources=1, variants=4, changed_files=2, entries=entries)
        path = root / 'plan.json'; path.write_text(json.dumps(plan))
        return plan, path

    def test_install_backups_and_preserves_unrelated_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); plan, path = self.make_plan(root)
            receipt = installer.apply_install(plan, path)
            self.assertEqual(receipt['status'], 'installed_verified')
            self.assertEqual((Path(receipt['backup']) / 'a').read_bytes(), b'old a')
            self.assertEqual((root / 'play/a').read_bytes(), b'new a')
            self.assertEqual((root / 'play/unrelated').read_bytes(), b'keep')

    def test_changed_destination_refuses_before_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); plan, path = self.make_plan(root)
            (root / 'play/a').write_bytes(b'newer user work')
            with self.assertRaisesRegex(ValueError, 'changed since planning'):
                installer.apply_install(plan, path)
            self.assertEqual((root / 'play/a').read_bytes(), b'newer user work')
            self.assertFalse(list((root / 'play').glob('backup-*')))

    def test_copy_failure_rolls_back_completed_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); plan, path = self.make_plan(root)
            real = installer.atomic_copy
            def fail_second(source, destination, digest):
                if source == root / 'snapshot/b':
                    raise OSError('simulated full disk')
                return real(source, destination, digest)
            with patch.object(installer, 'atomic_copy', side_effect=fail_second):
                with self.assertRaisesRegex(OSError, 'full disk'):
                    installer.apply_install(plan, path)
            self.assertEqual((root / 'play/a').read_bytes(), b'old a')
            self.assertFalse((root / 'play/b').exists())
            receipt = json.loads(next((root / 'play').glob('backup-*/receipt.json')).read_text())
            self.assertEqual(receipt['status'], 'failed_rolled_back')
            self.assertFalse(list((root / 'play').glob('.*.lighting-*')))


if __name__ == '__main__':
    unittest.main()
