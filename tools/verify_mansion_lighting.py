#!/usr/bin/env python3
"""Verify a frozen mansion's assets and physical identity across all variants.

This checks deployment data, not room aesthetics. Native image review remains
necessary. Return visits and characters must have the same geometry, material
content and rig as their source; filenames and descriptive comments may differ.
"""
import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def mesh_identity(path):
    lines = (line for line in path.read_text().splitlines()
             if line.strip() and not line.startswith(('#', 'mtllib ')))
    return hashlib.sha256('\n'.join(lines).encode()).hexdigest()


def material_identity(mesh):
    libraries = [line[7:] for line in mesh.read_text().splitlines() if line.startswith('mtllib ')]
    if len(libraries) != 1:
        raise ValueError(f'{mesh}: expected one material library')
    lines = []
    for line in (mesh.parent / libraries[0]).read_text().splitlines():
        if line.startswith('map_Kd '):
            line = 'map_Kd ' + sha(mesh.parent / line[7:])
        if line.strip() and not line.startswith('#'):
            lines.append(line)
    return hashlib.sha256('\n'.join(lines).encode()).hexdigest()


def room_variants(room):
    """Character copies, plus mansion returns only for stage1/2 sources."""
    stages = (0, 5) if room[4] in '12' else (0,)
    return [room[:4] + str(int(room[4]) + delta) + room[5:-1] + str(character)
            for delta in stages for character in (0, 1)]


def verify(snapshot, profiles):
    root = Path(snapshot).resolve()
    manifest = json.loads((root / 'snapshot.json').read_text())
    records = {entry['room'].lower(): entry for entry in manifest['rooms']}
    if len(records) != len(manifest['rooms']):
        raise ValueError('duplicate room records')
    sources = sorted(path.stem.lower() for path in Path(profiles).glob('ROOM*.toml'))
    expected = {name for room in sources for name in room_variants(room)}
    if set(records) != expected:
        raise ValueError(f'variant coverage mismatch: missing={sorted(expected-set(records))}, '
                         f'extra={sorted(set(records)-expected)}')
    files = {}
    for name, record in records.items():
        mesh = root / 'mods' / ('Stage' + name[4]) / (name + '.obj')
        dependencies = {mesh: record['mesh_sha256'], mesh.with_suffix('.lights'): record['lights_sha256']}
        dependencies.update({mesh.parent / key: value for key, value in record['materials'].items()})
        dependencies.update({mesh.with_suffix(key): value for key, value in record['sidecars'].items()})
        for path, expected_sha in dependencies.items():
            if not path.resolve().is_relative_to(root) or sha(path) != expected_sha:
                raise ValueError(f'asset hash mismatch: {path}')
            files[path.relative_to(root).as_posix()] = expected_sha
        if sum(line.startswith('light ') for line in mesh.with_suffix('.lights').read_text().splitlines()) != record['lights']:
            raise ValueError(f'light count mismatch: {name}')
    pairs = []
    for room in sources:
        names = room_variants(room)
        paths = [root / 'mods' / ('Stage' + name[4]) / (name + '.obj') for name in names]
        identities = [dict(geometry=mesh_identity(path), materials=material_identity(path),
                           lighting=sha(path.with_suffix('.lights'))) for path in paths]
        if not all(identity == identities[0] for identity in identities):
            raise ValueError(f'physical source/return/character mismatch: {room}: {identities}')
        pairs.append(dict(source=room, variants=names, identity=identities[0]))
    return dict(schema=1, snapshot_sha256=sha(root / 'snapshot.json'), sources=len(sources),
                variants=len(records), paired_physical_identity=True, pairs=pairs, files=files,
                scope='Asset hashes and physical identity; no image, gameplay or visual acceptance.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--profiles', type=Path, default=Path(__file__).resolve().parents[1] / 'room3d/lighting')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.snapshot, args.profiles)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(f"{result['sources']} physical rooms, {result['variants']} variants: hashes and identities match")


if __name__ == '__main__':
    main()
