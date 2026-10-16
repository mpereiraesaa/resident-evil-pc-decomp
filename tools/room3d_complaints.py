#!/usr/bin/env python3
"""Render complaint poses with the game, retaining every pixel in comparison sheets.

room3d_complaints.py ROOM1060 --ingame --fixtures DIR --out build/qa/i-complaints
The lead's offline renders can be supplied with --offline DIR (IMAGE_STEM.png).
Missing poses or captures are failures, never silently accepted fixtures.
"""
import argparse
import json
import math
from pathlib import Path
import re
import sys
import tomllib

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_room3d_runtime
import qa_plan
import qa_playtest

ROOT = qa_playtest.ROOT
BUILD = qa_playtest.BUILD


def fixture_pose(fixture):
    """Validate the shared explicit pose, before creating a game session."""
    pose = fixture.get('pose')
    if not isinstance(pose, dict):
        raise ValueError(f"{fixture['image']}: pose has not been reconstructed")
    if not re.fullmatch(r'ROOM[1-7][0-9A-Fa-f]{2}0', pose.get('room', '')):
        raise ValueError(f"{fixture['image']}: pose needs an unambiguous ROOMxxxx")
    fields = [('player', 2), ('target', 3)] + ([('eye', 3)] if 'eye' in pose else [])
    for field, count in fields:
        value = pose.get(field)
        if not isinstance(value, list) or len(value) != count or not all(
                isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in value):
            raise ValueError(f"{fixture['image']}: invalid {field}")
    if any(v != round(v) or not -32768 <= v <= 32767 for v in pose['player']):
        raise ValueError(f"{fixture['image']}: player needs 16-bit integer coordinates")
    for field in ('distance', 'pitch'):
        value = pose.get(field)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            raise ValueError(f"{fixture['image']}: invalid {field}")
    if pose['distance'] <= 0 or abs(pose['pitch']) >= math.pi/2:
        raise ValueError(f"{fixture['image']}: invalid boom")
    return pose


def comparison_sheet(paths, labels, output):
    """No resize, crop, or thumbnail: screenshots and frames stay at 1:1."""
    images = []
    for path in paths:
        with Image.open(path) as image:
            images.append(image.convert('RGB'))
    height = max(image.height for image in images)
    sheet = Image.new('RGB', (sum(image.width for image in images), height+24), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    x = 0
    for image, label in zip(images, labels):
        sheet.paste(image, (x, 24)); draw.text((x+4, 5), label, fill='white')
        x += image.width
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output)


def fixture_grid(triangles, collision):
    return qa_plan.WalkGrid(triangles[qa_plan.classify(triangles)], collision,
                            grow=qa_plan.PATH_CLEARANCE)


def fixture_route(grid, looks):
    # Return through the first fixture's reached ground position. Independent
    # close-ups must not be joined across a stair or rear wall merely because
    # its footprint has floor underneath. The anchor is never photographed.
    positions = [p for q in looks for p in (q['player'], looks[0]['player'])]
    return [(x,z,k//2 if k >= 0 and k % 2 == 0 else -1)
            for x,z,k in grid.route(positions)]


def render_complaints(fixtures, fixture_dir, out, exe, assets, built, mods,
                      extra_mods, prefix, offline=None, analyze_only=False):
    grouped = {}
    for fixture in fixtures:
        pose = fixture_pose(fixture)
        if not (fixture_dir / fixture['image']).is_file():
            raise ValueError(f"missing reference: {fixture_dir / fixture['image']}")
        grouped.setdefault(pose['room'].upper(), []).append(fixture)
    results = []
    for room_name, room_fixtures in grouped.items():
        stage, room = int(room_name[4]), int(room_name[5:7], 16)
        mesh = built / room_name.lower() / (room_name.lower()+'.obj')
        rdt = assets / 'USA' / f'Stage{stage}' / (room_name+'.RDT')
        triangles, _, _ = qa_plan.load_mesh(mesh)
        grid = fixture_grid(triangles, qa_plan.boxes(rdt))
        looks = [{**fixture_pose(f), 'object': f['image'], 'view': 'fixture'} for f in room_fixtures]
        route = fixture_route(grid, looks)
        lines = [f'room {stage} {room:02X}', *qa_plan.look_lines(looks, route)]
        room_out = out / room_name.lower(); room_out.mkdir(parents=True, exist_ok=True)
        plan_path = room_out / 'plan.txt'
        plan_text = '\n'.join(lines)+'\n'
        if analyze_only and (not plan_path.exists() or plan_path.read_text() != plan_text):
            raise ValueError('pose plan differs from captured session; render again')
        plan_path.write_text(plan_text)
        session = room_out / 'session'
        if not analyze_only:
            if session.exists():
                raise ValueError(f'use a fresh output directory: {session}')
            check_room3d_runtime.run(exe, assets, mesh, session, target_room=room, stage=stage,
                timeout=300+len(looks)*30, extra_mods=[mods, *extra_mods], hold_until='[qa] done',
                extra_env={'RE1_QA': '1', 'RE1_QA_PLAN': qa_playtest.windows_path(plan_path),
                           'WINEPREFIX': str(BUILD/'qa'/f'wineprefix-{prefix}')})
        log_path = session/'re1_debug.log'
        log = log_path.read_text(errors='replace') if log_path.exists() else ''
        evidence = qa_playtest.inspect_sheets({'stage': stage, 'room': room, 'name': room_name.lower(),
            'out': room_out, 'looks': looks, 'objects': []}, session, log)
        for index, fixture in enumerate(room_fixtures):
            stem = Path(fixture['image']).stem
            frame = room_out/'inspect/frames'/f'qa-s{stage}-r{room:02X}-l{index:02d}-v0.png'
            result = {'image': fixture['image'], 'room': room_name, 'pose': fixture['pose'],
                      'frame': str(frame), 'event': evidence['events'].get(index),
                      'camera': evidence['cameras'].get(index),
                      'done': '[qa] done' in log and frame.exists() and
                              evidence['events'].get(index, ['missing'])[0] == 'reached'}
            if frame.exists():
                paths, labels = [fixture_dir/fixture['image']], ['User screenshot']
                if offline is not None:
                    paths.append(offline/(stem+'.png')); labels.append('Current offline')
                paths.append(frame); labels.append('Current in-game')
                sheet = out/'sheets'/(stem+'.png')
                comparison_sheet(paths, labels, sheet)
                result['sheet'] = str(sheet)
            results.append(result)
    (out/'report.json').write_text(json.dumps({'fixtures': results}, indent=1)+'\n')
    return results


def update_pose_fields(path, updates):
    """Replace only pose assignments; preserve status, room labels and comments."""
    text = Path(path).read_text()
    parts = re.split(r'(?m)(?=^\[\[fixture\]\])', text)
    for index, part in enumerate(parts):
        if not part.startswith('[[fixture]]'):
            continue
        fixture = tomllib.loads(part)['fixture'][0]
        pose = updates.get(fixture['image'])
        if pose is None:
            continue
        # JSON scalars/arrays are also valid inside this TOML inline table.
        value = '{ ' + ', '.join(key+' = '+json.dumps(value, allow_nan=False)
                                 for key, value in pose.items()) + ' }'
        parts[index], count = re.subn(r'(?m)^pose\s*=.*$', 'pose = '+value, part)
        if count != 1:
            raise ValueError(f"expected one pose field for {fixture['image']}")
    Path(path).write_text(''.join(parts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('room', nargs='?', default='ALL', help='ROOMxxxx or ALL')
    parser.add_argument('--ingame', action='store_true', required=True)
    parser.add_argument('--fixtures', type=Path, default=ROOT/'tests/fixtures/room3d-complaints/2026-10-17-hall')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--exe', type=Path, default=ROOT/'build/windows-cross/residentevil.exe')
    parser.add_argument('--assets', type=Path, default=BUILD.parent/'assets')
    parser.add_argument('--built', type=Path, default=BUILD/'qa-all/built')
    parser.add_argument('--mods', type=Path, default=BUILD/'qa-all/mods')
    parser.add_argument('--extra-mod', type=Path, action='append', default=[])
    parser.add_argument('--prefix', type=int, choices=(2, 3), required=True)
    parser.add_argument('--offline', type=Path)
    parser.add_argument('--analyze-only', action='store_true')
    args = parser.parse_args()
    fixtures = tomllib.loads((args.fixtures/'poses.toml').read_text())['fixture']
    if args.room.upper() != 'ALL':
        fixtures = [f for f in fixtures if fixture_pose(f)['room'].upper() == args.room.upper()]
    if not fixtures:
        parser.error('no matching fixtures')
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        results = render_complaints(fixtures, args.fixtures, args.out, args.exe, args.assets,
                                   args.built, args.mods, args.extra_mod, args.prefix,
                                   args.offline, args.analyze_only)
    except ValueError as error:
        parser.error(str(error))
    print(f"{sum(r['done'] for r in results)}/{len(results)} in-game fixture poses rendered")
    return 0 if all(r['done'] for r in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
