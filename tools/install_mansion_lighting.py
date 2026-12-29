#!/usr/bin/env python3
"""Plan or apply a backed-up mansion lighting installation from a verified snapshot.

Planning binds every source file and destination preimage. Applying refuses a
changed plan, changed assets, a running game in the target, or a newer room mesh
than the reviewed baseline. Existing unrelated mod files and config are retained.
"""
import argparse
from datetime import datetime, timezone
import json
import re
import struct
from pathlib import Path
import shutil
from verify_mansion_lighting import sha, verify
from room3d_modern_lighting import MAX_LIGHTS
from room3d_storage import atomic_copy2, maintain

# These explicitly reviewed replacements repair the complete right-stair model
# and the stale upper-left return model. Other room geometry must match baseline.
REPLACED_LAYOUTS = {'room10b', 'room207', 'room60b', 'room707', 'room701'}


def current_sha(path):
    return sha(path) if path.is_file() else None


def safe_destination(target, relative, mods_root=None):
    """Allow the explicit installed mod mount, but no dependency escaping it."""
    parts = Path(relative).parts
    if not parts or Path(relative).is_absolute() or '..' in parts or '\\' in relative:
        return False
    root = Path(mods_root) if parts[0] == 'mods' and mods_root else (
        (target / 'mods').resolve() if parts[0] == 'mods' else target)
    return (target / relative).resolve().is_relative_to(root)


def game_processes(target):
    result = []
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            argv = (proc / 'cmdline').read_bytes().split(b'\0')
            name = argv[0].decode(errors='replace').replace('\\', '/').rsplit('/', 1)[-1].lower()
            if name == 'residentevil.exe' and (proc / 'cwd').resolve() == target:
                result.append(int(proc.name))
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            pass
    return result


def verified_caches(verified, manifest_path):
    """Bind offline caches to this exact frozen source geometry and rig."""
    manifest_path = Path(manifest_path).resolve()
    manifest = json.loads(manifest_path.read_text())
    if manifest['snapshot_sha256'] != verified['snapshot_sha256']:
        raise ValueError('Lighting cache belongs to another snapshot')
    expected = {pair['source'] for pair in verified['pairs']}
    rows = manifest['rooms']
    if len(rows) != len(expected) or {row['room'].lower() for row in rows} != expected:
        raise ValueError('Incomplete or duplicate lighting cache coverage')
    files = {}
    for row in rows:
        room = row['room'].lower()
        prefix = f'mods/Stage{room[4]}/{room}'
        if (row['mesh_sha256'] != verified['files'][prefix + '.obj'] or
                row['rig_sha256'] != verified['files'][prefix + '.lights']):
            raise ValueError(f'Lighting cache source changed: {room}')
        name = row['cache']
        if not re.fullmatch(r'room-v1-[0-9a-f]{8}-[0-9a-f]{8}\.bin', name):
            raise ValueError('Unsafe lighting cache filename')
        path = manifest_path.parent / name
        if not path.resolve().is_relative_to(manifest_path.parent) or sha(path) != row['sha256']:
            raise ValueError('Lighting cache hash mismatch')
        with path.open('rb') as handle:
            raw_header = handle.read(32)
        if len(raw_header) != 32:
            raise ValueError('Invalid lighting cache layout')
        header = struct.unpack('<8I', raw_header)
        light_bytes = 6 * 128 * 128 * 4
        raw = header[1] == 1 and header[5] in (32 * light_bytes, MAX_LIGHTS * light_bytes)
        compact = header[1] == 2 and header[5] <= MAX_LIGHTS * light_bytes and header[5] % light_bytes == 0
        if (header[0] != 0x424c3152 or not (raw or compact) or
                header[2:4] != tuple(int(part, 16) for part in name[8:-4].split('-')) or
                not 0 < header[4] <= 600000 or header[4] != row['triangles'] * 3 or
                path.stat().st_size != 32 + header[4] * 16 + header[5]):
            raise ValueError('Invalid lighting cache layout')
        files['lighting-cache/' + name] = (path, row['sha256'])
    return files


def texture_mip_bytes(width, height):
    count = 0
    while True:
        count += width * height * 4
        if width == height == 1:
            return count
        width, height = max(1, width // 2), max(1, height // 2)


def verified_texture_caches(verified, manifest_path):
    """Accept only complete lossless caches prepared from this snapshot's PNGs."""
    manifest_path = Path(manifest_path).resolve()
    manifest = json.loads(manifest_path.read_text())
    expected = {name: digest for name, digest in verified['files'].items() if name.lower().endswith('.png')}
    if manifest.get('schema') != 1 or manifest['snapshot_sha256'] != verified['snapshot_sha256']:
        raise ValueError('Texture cache belongs to another snapshot')
    if manifest['sources'] != expected:
        raise ValueError('Texture cache source coverage changed')
    rows = manifest['textures']
    if len(rows) != len(set(expected.values())) or {row['source_sha256'] for row in rows} != set(expected.values()):
        raise ValueError('Incomplete or duplicate texture cache coverage')
    files = {}
    for row in rows:
        name = row['cache']
        if not re.fullmatch(r'rgba-v3-[0-9a-f]{8}-[0-9a-f]{8}-[0-9a-f]{8}\.bin', name):
            raise ValueError('Unsafe texture cache filename')
        path = manifest_path.parent / name
        if not path.resolve().is_relative_to(manifest_path.parent) or sha(path) != row['sha256']:
            raise ValueError('Texture cache hash mismatch')
        with path.open('rb') as handle:
            h = struct.unpack('<15I', handle.read(60))
        if (h[:2] != (0x58543152, 3) or list(h[2:5]) != row['key'] or
                h[2:5] != tuple(int(part, 16) for part in name[8:-4].split('-')) or
                not 0 < h[5] <= 16384 or not 0 < h[6] <= 16384 or h[5] * h[6] > 16 * 1024 * 1024 or
                h[5] != row['width'] or h[6] != row['height'] or h[7] != texture_mip_bytes(h[5], h[6]) or
                not 0 < h[8] <= h[7] + h[7] // 255 + 16 or h[10] != 0 or not 0 < h[11] <= 512 or not 0 < h[12] <= 512 or
                h[13] != h[11] * h[12] * 4 or path.stat().st_size != 60 + h[13] + h[8]):
            raise ValueError('Invalid texture cache layout')
        files['texture-cache/' + name] = (path, row['sha256'])
    return files


def plan_install(snapshot, baseline, target, executable, profiles, cache_manifest=None, texture_cache_manifest=None):
    snapshot, target, executable = snapshot.resolve(), target.resolve(), executable.resolve()
    mods_root = (target / 'mods').resolve()
    verified = verify(snapshot, profiles)
    if executable.read_bytes()[:2] != b'MZ':
        raise ValueError('The play folder requires the Windows executable')
    base = json.loads((baseline / 'snapshot.json').read_text())
    for record in base['rooms']:
        name = record['room'].lower()
        if name[:-1] in REPLACED_LAYOUTS:
            continue
        mesh = target / 'mods' / ('Stage' + name[4]) / (name + '.obj')
        desired = verified['files']['mods/' + ('Stage' + name[4]) + '/' + name + '.obj']
        if current_sha(mesh) not in (record['mesh_sha256'], desired):
            raise ValueError(f'Room changed since the reviewed baseline: {mesh}')
        dependencies = {mesh.parent / key: value for key, value in record['materials'].items()}
        dependencies.update({mesh.with_suffix(key): value for key, value in record['sidecars'].items()})
        for path, digest in dependencies.items():
            relative = path.relative_to(target).as_posix()
            if current_sha(path) not in (digest, verified['files'].get(relative)):
                raise ValueError(f'Room dependency changed since the reviewed baseline: {path}')
    files = dict(verified['files'])
    # Provenance is not consumed by the renderer, but travels with its rig.
    for record in json.loads((snapshot / 'snapshot.json').read_text())['rooms']:
        name = record['room'].lower()
        relative = f'mods/Stage{name[4]}/{name}.lighting.json'
        files[relative] = sha(snapshot / relative)
    entries = []
    for relative, digest in sorted(files.items()):
        destination = target / relative
        if not safe_destination(target, relative, mods_root):
            raise ValueError(f'Unsafe target path: {destination}')
        entries.append(dict(relative=relative, source=str(snapshot / relative),
                            sha256=digest, before=current_sha(destination)))
    if cache_manifest:
        for relative, (source, digest) in sorted(verified_caches(verified, cache_manifest).items()):
            destination = target / relative
            if not safe_destination(target, relative, mods_root):
                raise ValueError('Unsafe lighting cache destination')
            entries.append(dict(relative=relative, source=str(source), sha256=digest,
                                before=current_sha(destination)))
    if texture_cache_manifest:
        for relative, (source, digest) in sorted(verified_texture_caches(verified, texture_cache_manifest).items()):
            destination = target / relative
            if not safe_destination(target, relative, mods_root):
                raise ValueError('Unsafe texture cache destination')
            entries.append(dict(relative=relative, source=str(source), sha256=digest,
                                before=current_sha(destination)))
    license_file = Path(__file__).resolve().parents[1] / 'src/third_party/texture-cache-LICENSE.txt'
    entries.append(dict(relative='texture-cache-LICENSE.txt', source=str(license_file),
                        sha256=sha(license_file), before=current_sha(target / 'texture-cache-LICENSE.txt')))
    entries.append(dict(relative='residentevil.exe', source=str(executable),
                        sha256=sha(executable), before=current_sha(target / 'residentevil.exe')))
    return dict(schema=1, snapshot=str(snapshot), snapshot_sha256=verified['snapshot_sha256'], mods_root=str(mods_root),
                baseline=str(baseline.resolve()), target=str(target), sources=verified['sources'],
                variants=verified['variants'], entries=entries,
                changed_files=sum(entry['before'] != entry['sha256'] for entry in entries))


def atomic_copy(source, destination, digest):
    atomic_copy2(source, destination, digest=digest)


def apply_install(plan, plan_path):
    target = Path(plan['target'])
    mods_root = (target / 'mods').resolve()
    if plan.get('mods_root', str(mods_root)) != str(mods_root):
        raise ValueError('Installed mod location changed since planning')
    running = game_processes(target)
    if running:
        raise ValueError(f'Close the game in the play folder before installing: {running}')
    for entry in plan['entries']:
        destination = target / entry['relative']
        if not safe_destination(target, entry['relative'], mods_root):
            raise ValueError('Unsafe planned destination')
        if current_sha(destination) != entry['before'] or sha(entry['source']) != entry['sha256']:
            raise ValueError(f'Source or destination changed since planning: {entry["relative"]}')
    if sha(Path(plan['snapshot']) / 'snapshot.json') != plan['snapshot_sha256']:
        raise ValueError('Snapshot manifest changed since planning')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    backup = target / ('backup-' + stamp + '-mansion-lighting')
    backup.mkdir()
    shutil.copy2(plan_path, backup / 'plan.json')
    completed = []
    receipt = dict(status='installing', backup=str(backup), plan_sha256=sha(plan_path),
                   sources=plan['sources'], variants=plan['variants'], changed_files=plan['changed_files'])
    try:
        for entry in plan['entries']:
            if entry['before'] == entry['sha256']:
                continue
            destination = target / entry['relative']
            if entry['before'] is not None:
                atomic_copy(destination, backup / entry['relative'], entry['before'])
            completed.append(entry)
            atomic_copy(Path(entry['source']), destination, entry['sha256'])
        for entry in plan['entries']:
            if sha(target / entry['relative']) != entry['sha256']:
                raise ValueError(f'Installed hash mismatch: {entry["relative"]}')
        receipt['status'] = 'installed_verified'
    except BaseException as error:
        receipt.update(status='failed_rolled_back', error=str(error))
        for entry in reversed(completed):
            destination = target / entry['relative']
            if current_sha(destination) == entry['before']:
                continue
            if current_sha(destination) != entry['sha256']:
                receipt['status'] = 'failed_external_change_during_rollback'
                continue
            if entry['before'] is None:
                destination.unlink()
            else:
                atomic_copy(backup / entry['relative'], destination, entry['before'])
        raise
    finally:
        (backup / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    # Asset hashes remain identical after linking. Failure leaves a verified
    # installation usable and can be retried with room3d_storage.py.
    try:
        if (target / 'mods').is_dir():
            receipt['storage'] = maintain(target, apply=True)
    except (OSError, ValueError) as error:
        receipt['storage_error'] = str(error)
    (backup / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, indent=2))
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--texture-cache-manifest', type=Path)
    parser.add_argument('--cache-manifest', type=Path)
    for key in ('snapshot', 'baseline', 'target', 'exe'):
        parser.add_argument('--' + key, type=Path)
    parser.add_argument('--profiles', type=Path, default=Path(__file__).resolve().parents[1] / 'room3d/lighting')
    args = parser.parse_args()
    if args.apply:
        apply_install(json.loads(args.plan.read_text()), args.plan)
    else:
        if not all((args.snapshot, args.baseline, args.target, args.exe)):
            parser.error('Planning requires --snapshot, --baseline, --target and --exe')
        plan = plan_install(args.snapshot, args.baseline, args.target, args.exe, args.profiles, args.cache_manifest, args.texture_cache_manifest)
        args.plan.parent.mkdir(parents=True, exist_ok=True)
        args.plan.write_text(json.dumps(plan, indent=2) + '\n')
        print(f"Planned {plan['changed_files']} changed files for {plan['variants']} room variants")


if __name__ == '__main__':
    main()
