#!/usr/bin/env python3
"""Export authored stair sidecars for both characters and mansion return stages.

Checks each original RDT stair-action binding before writing a fresh output tree.
This checks bindings, not visual geometry or runtime completion. The source
profiles currently target frozen development meshes; see MODERN_GAMEPLAY.md.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from inventory_stair_connections import inventory

ROOMS = ('101', '106', '10b', '201', '203', '207', '503', '505',
         '601', '606', '60b', '701', '703', '707')

def export(assets, output, profiles):
    assets, output, profiles = assets.resolve(), output.resolve(), profiles.resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError('Output must be a fresh directory')
    rdts = {p.name.lower(): p for p in assets.rglob('*') if p.suffix.lower() == '.rdt'}
    planned, manifest = [], []
    for room in ROOMS:
        base = ('1' if room[0] == '6' else '2' if room[0] == '7' else room[0]) + room[1:]
        source = profiles / f'room{base}0.stairs'
        text = source.read_text()
        slots = [int(m.group(1)) for m in re.finditer(r'^portal\s+(\d+)\s', text, re.M)]
        if not slots or len(set(slots)) != len(slots):
            raise ValueError(f'{source}: missing or duplicate portal slots')
        for character in range(2):
            name = f'room{room}{character}'
            rdt = rdts.get(name + '.rdt')
            if not rdt:
                raise ValueError(f'Missing original RDT: {name}')
            doors = [e for e in inventory(rdt) if e['kind'] == 'door']
            if set(slots) != {e['slot'] for e in doors}:
                raise ValueError(f'{name}: authored portals do not match original stair slots')
            relative = Path(f'Stage{room[0]}') / (name + '.stairs')
            planned.append((output / relative, text))
            manifest.append({'file': relative.as_posix(), 'source': source.name,
                             'profile_sha256': hashlib.sha256(text.encode()).hexdigest(),
                             'rdt_sha256': hashlib.sha256(rdt.read_bytes()).hexdigest(),
                             'door_records': doors})
    # Validate the complete set before writing any output.
    output.mkdir(parents=True, exist_ok=True)
    for path, text in planned:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    report = {'scope': 'Original stair bindings only; geometry/runtime verification remains separate.',
              'profiles': manifest}
    (output / 'navigation-manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    return len(planned)

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--assets', type=Path, required=True, help='Original USA asset root')
    p.add_argument('--out', type=Path, required=True, help='Fresh output directory')
    p.add_argument('--profiles', type=Path,
                   default=Path(__file__).resolve().parents[1] / 'tests/fixtures/modern-gameplay')
    a = p.parse_args()
    try:
        print(f'Exported {export(a.assets, a.out, a.profiles)} stair profiles to {a.out}')
    except (ValueError, OSError) as e:
        p.exit(1, f'{e}\n')
