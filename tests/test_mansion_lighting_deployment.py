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
from room3d_mansion_lighting import profile_path


class DeploymentTests(unittest.TestCase):
    def test_outdoor_lab_and_independent_revisit_profiles_need_no_invented_returns(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); profiles = root / 'profiles'; profiles.mkdir()
            records = []
            for room in ['3010', '4010', '5010', '6190', '71C0']:
                (profiles / ('ROOM' + room + '.toml')).write_text('source="ROOM' + room + '"\n')
                for character in '01':
                    name = 'room' + room[:-1].lower() + character
                    folder = root / 'mods' / ('Stage' + room[0]); folder.mkdir(parents=True, exist_ok=True)
                    mesh = folder / (name + '.obj'); mesh.write_text('mtllib ' + name + '.mtl\nv 1 2 3\n')
                    mtl = mesh.with_suffix('.mtl'); mtl.write_text('newmtl stone\n')
                    rig = mesh.with_suffix('.lights'); rig.write_text('modern_lighting 1\nlight same source\n')
                    records.append(dict(room=name, mesh_sha256=sha(mesh), lights_sha256=sha(rig),
                                        lights=1, sidecars={}, materials={mtl.name: sha(mtl)}))
            manifest = root / 'snapshot.json'; manifest.write_text(json.dumps(dict(rooms=records)))
            result = verify(root, profiles)
            self.assertEqual(result['sources'], 5)
            self.assertEqual(result['variants'], 10)
            self.assertTrue(result['paired_physical_identity'])
            records.pop(1)  # Jill is still mandatory; only fictitious returns are omitted.
            manifest.write_text(json.dumps(dict(rooms=records)))
            with self.assertRaisesRegex(ValueError, 'variant coverage mismatch: missing=.*room3011'):
                verify(root, profiles)

    def test_explicit_revisit_profile_precedes_mansion_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            profiles = Path(directory)
            source = profiles / 'ROOM1130.toml'; source.touch()
            self.assertEqual(profile_path(profiles, 'ROOM6131'), source)
            revisit = profiles / 'ROOM6130.toml'; revisit.touch()
            self.assertEqual(profile_path(profiles, 'ROOM6131'), revisit)
            independent = profiles / 'ROOM6190.toml'; independent.touch()
            self.assertEqual(profile_path(profiles, 'ROOM6191'), independent)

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

    def test_texture_cache_binding_and_layout(self):
        import struct
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            name = 'rgba-v3-12345678-9abcdef0-00000003.bin'
            path = root / name
            path.write_bytes(struct.pack('<15I', 0x58543152, 3, 0x12345678, 0x9abcdef0, 3,
                                         2, 1, 12, 5, 123, 0, 2, 1, 8, 456) + b'preview!' + b'block')
            sources = {'mods/Stage1/picture.png': 'source-png'}
            row = dict(cache=name, source_sha256='source-png', sha256=sha(path),
                       key=[0x12345678, 0x9abcdef0, 3], width=2, height=1)
            manifest = dict(schema=1, snapshot_sha256='snapshot', sources=sources, textures=[row])
            manifest_path = root / 'texture-manifest.json'
            def publish():
                manifest_path.write_text(json.dumps(manifest))
            verified = dict(snapshot_sha256='snapshot', files=dict(sources))
            publish()
            self.assertEqual(list(installer.verified_texture_caches(verified, manifest_path)), ['texture-cache/' + name])
            manifest['snapshot_sha256'] = 'changed'; publish()
            with self.assertRaisesRegex(ValueError, 'another snapshot'):
                installer.verified_texture_caches(verified, manifest_path)
            manifest['snapshot_sha256'] = 'snapshot'; manifest['sources'] = {}; publish()
            with self.assertRaisesRegex(ValueError, 'coverage changed'):
                installer.verified_texture_caches(verified, manifest_path)
            manifest['sources'] = sources; row['cache'] = '../' + name; publish()
            with self.assertRaisesRegex(ValueError, 'Unsafe'):
                installer.verified_texture_caches(verified, manifest_path)
            row['cache'] = name; path.write_bytes(path.read_bytes()[:-1]); publish()
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                installer.verified_texture_caches(verified, manifest_path)
            row['sha256'] = sha(path); publish()
            with self.assertRaisesRegex(ValueError, 'layout'):
                installer.verified_texture_caches(verified, manifest_path)

    def test_raw_and_compact_lighting_cache_layouts(self):
        import struct
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);name='room-v1-12345678-9abcdef0.bin';cache=root/name
            verified=dict(snapshot_sha256='frozen',pairs=[dict(source='room1000')],
                          files={'mods/Stage1/room1000.obj':'mesh','mods/Stage1/room1000.lights':'rig'})
            row=dict(room='ROOM1000',mesh_sha256='mesh',rig_sha256='rig',cache=name,triangles=1)
            manifest=root/'caches.json';light_bytes=6*128*128*4
            def publish(version,stored):
                header=struct.pack('<8I',0x424c3152,version,0x12345678,0x9abcdef0,3,stored,0,0)
                # Layout validation is separate from the runtime payload checksum.
                with cache.open('wb') as f:
                    f.write(header+bytes(3*16))
                    if stored:f.seek(32+3*16+stored-1);f.write(b'0')
                row['sha256']=sha(cache)
                manifest.write_text(json.dumps(dict(snapshot_sha256='frozen',rooms=[row])))
            for version,stored in ((1,32*light_bytes),(1,64*light_bytes),(2,0),(2,3*light_bytes),(2,64*light_bytes)):
                with self.subTest(version=version,stored=stored):
                    publish(version,stored)
                    self.assertEqual(list(installer.verified_caches(verified,manifest)),['lighting-cache/'+name])
            for version,stored in ((1,3*light_bytes),(2,1),(2,65*light_bytes),(3,3*light_bytes)):
                with self.subTest(version=version,stored=stored):
                    publish(version,stored)
                    with self.assertRaisesRegex(ValueError,'layout'):installer.verified_caches(verified,manifest)
            cache.write_bytes(b'truncated');row['sha256']=sha(cache)
            manifest.write_text(json.dumps(dict(snapshot_sha256='frozen',rooms=[row])))
            with self.assertRaisesRegex(ValueError,'layout'):installer.verified_caches(verified,manifest)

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
