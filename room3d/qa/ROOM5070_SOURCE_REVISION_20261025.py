#!/usr/bin/env python3
"""Rebind ROOM5070 lighting to the changed operating-lamp and fitting mesh."""
import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path

from ROOM5080_geometry_20261024 import geometry, first_hit

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'],
    cwd=W, text=True).strip()).parent
OBJ_SHA = '80761d10833a5b2b6c4efaebd59621942ed9c48b9c8aba6357c8b1a316de681e'
MAPPING = {'object.66':'object.91', 'object.67':'object.92',
           'object.80':'object.107', 'object.70':'object.97'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    installed = R/'build/room3d-playtest/mods/Stage5'
    assert sha(installed/'room5070.obj') == sha(installed/'room5071.obj') == OBJ_SHA
    triangles, owners, materials = geometry(installed/'room5070.obj', OBJ_SHA)
    profile = W/'room3d/lighting/ROOM5070.toml'
    original = profile.read_text()
    lights = tomllib.loads(original)['light']
    assert len(lights) == 30
    proof = []
    for light in lights:
        ref = light['ref']
        if '.wallwash' in ref:
            hit, clearance, _ = first_hit(triangles, light['at'], [0,0,1])
            assert clearance > 798 and light['fixture_ref'] == 'object.3'
            proof.append(dict(ref=ref, source='object.3/glow.green',
                              proxy_clearance=clearance, first_object=str(owners[hit])))
            continue
        if '.underside.' in ref:
            assert light['fixture_ref'] == 'object.70'
            continue
        direction = [0,-1,0] if '.tube.' in ref else [0,0,-1]
        hit, offset, _ = first_hit(triangles, light['at'], direction)
        expected = MAPPING.get(light['fixture_ref'], light['fixture_ref'])
        material = ('glow' if '.tube.' in ref else
                    'glow.red' if ref.startswith('object.1.') else 'glow.green')
        assert owners[hit] == expected and materials[hit] == material
        assert abs(offset-2) < .002
        proof.append(dict(old_ref=ref, new_ref=ref.replace(light['fixture_ref'],expected,1),
                          object=expected, material=material, source_offset=offset))
    updated = original
    for old, new in MAPPING.items():
        updated = updated.replace(old, new)
    updated = updated.replace('object.97.underside.', 'object.97.lens.')
    blocks = updated.split('[[light]]')
    assert len(blocks) == 31
    for i,(x,z) in enumerate(((24380,7486),(24130,7486),(24630,7486),
                              (24380,7236),(24380,7736))):
        at=[float(x),-3386.0,float(z)]
        hit, offset, surface = first_hit(triangles, at, [0,-1,0])
        assert owners[hit] == 'object.97' and materials[hit] == 'glow'
        assert abs(offset-2) < .002
        block=blocks[25+i]
        assert f'ref = "object.97.lens.{i}"' in block
        block,count=re.subn(r'(?m)^at = \[[^\n]+\]$',
                            'at = '+json.dumps(at),block,count=1)
        assert count == 1
        blocks[25+i]=block
        proof.append(dict(old_ref=f'object.70.underside.{i}',
                          new_ref=f'object.97.lens.{i}', object='object.97',
                          material='glow', surface=surface.tolist(), at=at,
                          source_offset=offset))
    updated='[[light]]'.join(blocks).replace(
        'Private morgue candidate: two dim bunk strips, bright operating strip, door lenses and lamp head.',
        'Morgue source revision: operating-lamp lens and shifted fixture IDs.')
    parsed=tomllib.loads(updated)
    assert len(parsed['light']) == 30
    assert [x['fixture_ref'] for x in parsed['light'][24:29]] == ['object.97']*5
    profile.write_text(updated)
    record=dict(status='source-bound operating-lens revision; bake/native review pending',
                owner_obj_sha256=OBJ_SHA, profile_sha256=sha(profile),
                source_proof=proof, lights=30)
    (W/'room3d/qa/ROOM5070_SOURCE_REVISION_20261025.json').write_text(
        json.dumps(record,indent=2)+'\n')
    print(json.dumps({k:record[k] for k in ('status','owner_obj_sha256','profile_sha256')}))


if __name__ == '__main__':
    main()
