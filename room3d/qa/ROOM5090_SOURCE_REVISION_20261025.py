#!/usr/bin/env python3
"""Rebind the accepted ROOM5090 rig to the installed emissive desk lens."""
import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path

import numpy as np

from ROOM5080_geometry_20261024 import geometry, first_hit

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'],
    cwd=W, text=True).strip()).parent
OBJ_SHA = '123b987aeb5a19dea01395c8a6d7011fc0b6399a7b75979e743bd5d88b41091a'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    installed = R / 'build/room3d-playtest/mods/Stage5'
    assert sha(installed/'room5090.obj') == sha(installed/'room5091.obj') == OBJ_SHA
    triangles, owners, materials = geometry(installed/'room5090.obj', OBJ_SHA)
    profile = W/'room3d/lighting/ROOM5090.toml'
    original = profile.read_text()
    lights = tomllib.loads(original)['light']
    assert len(lights) == 11
    proof = []
    for light in lights:
        ref = light['ref']
        if '.tube.' in ref:
            hit, distance, _ = first_hit(triangles, light['at'], [0,-1,0])
            assert owners[hit] == 'object.41' and materials[hit] == 'glow'
            assert abs(distance-2) < .002
            proof.append(dict(old_ref=ref, new_ref=ref.replace('object.38','object.41'),
                              object='object.41', material='glow', offset=distance))
        elif '.roomwash.' in ref:
            assert light['fixture_ref'] == 'object.38'
        else:
            assert ref.startswith('object.8.underside.')
    text = original.replace('object.38', 'object.41')
    text = text.replace('object.8.underside.', 'object.11.lens.')
    text = text.replace('fixture_ref = "object.8"', 'fixture_ref = "object.11"')
    positions = []
    for i, x in enumerate((11640,11680,11720)):
        hit, distance, surface = first_hit(triangles, [x,-1470,3000], [0,0,-1])
        assert owners[hit] == 'object.11' and materials[hit] == 'glow'
        assert 180 < distance < 195
        at = np.asarray(surface + [0,0,2], np.float32).astype(float).tolist()
        again, gap, _ = first_hit(triangles, at, [0,0,-1])
        assert owners[again] == 'object.11' and materials[again] == 'glow'
        assert abs(gap-2) < .002
        positions.append(at)
        proof.append(dict(old_ref=f'object.8.underside.{i}',
                          new_ref=f'object.11.lens.{i}', object='object.11',
                          material='glow', surface=surface.tolist(), at=at,
                          source_offset=gap))
    blocks = text.split('[[light]]')
    assert len(blocks) == 12
    for i in range(3):
        index = 7+i  # header + six ceiling samples + desk lens 0..2
        block = blocks[index]
        assert f'ref = "object.11.lens.{i}"' in block
        block, count = re.subn(r'(?m)^at = \[[^\n]+\]$',
                               'at = '+json.dumps(positions[i]), block, count=1)
        assert count == 1
        blocks[index] = block
    updated = '[[light]]'.join(blocks).replace(
        'Private B3 office V3 warm source balance; native review pending.',
        'B3 office source revision: real desk lens and shifted fixture IDs.')
    parsed = tomllib.loads(updated)
    assert len(parsed['light']) == 11
    assert [light['fixture_ref'] for light in parsed['light'][6:9]] == ['object.11']*3
    profile.write_text(updated)
    receipt = dict(status='source-bound lens revision; bake/native review pending',
                   owner_obj_sha256=OBJ_SHA, profile_sha256=sha(profile),
                   source_proof=proof, lights=11)
    (W/'room3d/qa/ROOM5090_SOURCE_REVISION_20261025.json').write_text(
        json.dumps(receipt, indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ('status','profile_sha256','owner_obj_sha256')}))


if __name__ == '__main__':
    main()
