#!/usr/bin/env python3
"""Run original stair routes through normal input in isolated Wine sessions.

Checks logged crossings, destination room, final grounded placement and input
transport. Screenshots still require visual review; this does not certify mesh
fidelity. Each invocation uses one session at a time and the shared harness's
two-per-worktree/four-global limits. Never pass another agent's Wine prefix.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from check_stair_mesh_surfaces import walk_surfaces, floor_heights

# Source stage/room, destination stage/room, normal-input scenario.
ROUTES = {
    'mainhall-up': (1, 0x06, 2, 0x03, 'stairs-up'),
    'mainhall-down': (2, 0x03, 1, 0x06, 'stairs-down'),
    'west-up': (1, 0x01, 2, 0x01, 'stairs-west-up'),
    'west-down': (2, 0x01, 1, 0x01, 'stairs-west-down'),
    'east-up': (1, 0x0b, 2, 0x07, 'stairs-east-up'),
    'east-down': (2, 0x07, 1, 0x0b, 'stairs-east-down'),
    'lab-up': (5, 0x05, 5, 0x03, 'stairs-lab-up'),
    'lab-down': (5, 0x03, 5, 0x05, 'stairs-lab-down'),
    'return-mainhall-up': (6, 0x06, 7, 0x03, 'stairs-up'),
    'return-mainhall-down': (7, 0x03, 6, 0x06, 'stairs-down'),
    'return-west-up': (6, 0x01, 7, 0x01, 'stairs-west-up'),
    'return-west-down': (7, 0x01, 6, 0x01, 'stairs-west-down'),
    'return-east-up': (6, 0x0b, 7, 0x07, 'stairs-east-up'),
    'return-east-down': (7, 0x07, 6, 0x0b, 'stairs-east-down'),
}


def assess(output, source, destination, character=None):
    """Gameplay assertions independent of the transport harness's passed flag."""
    logpath = output / 're1_debug.log'
    log = logpath.read_text(errors='replace') if logpath.exists() else ''
    resultpath = output / 'result.json'
    result = json.loads(resultpath.read_text()) if resultpath.exists() else {}
    crossings = [tuple(map(int, (s, int(r, 16), slot))) for s, r, slot in
                 re.findall(r'\[modern-stairs\] crossing stage=(\d+) room=([0-9A-F]+) slot=(\d+)', log)]
    inspections = [(int(s), int(r, 16), tuple(map(int, (x, y, z))))
                   for s, r, x, y, z in re.findall(
                       r'\[gameplay-test\] seq=\d+ op=inspect stage=(\d+) room=([0-9A-F]+) player=\((-?\d+),(-?\d+),(-?\d+)\)', log)]
    errors = []
    if not result.get('passed') or result.get('scenario_steps_completed') != result.get('scenario_steps'):
        errors.append('Scenario transport did not complete')
    if len(crossings) != 1 or crossings[0][:2] != source:
        errors.append('Expected exactly one automatic crossing from source room')
    if not inspections or inspections[-1][:2] != destination:
        errors.append('Final inspection did not reach expected destination')
    else:
        character=character or result.get('character','chris')
        stem=f'room{destination[0]:x}{destination[1]:02x}{int(character=="jill")}'
        mesh=output/'mods'/f'Stage{destination[0]}'/(stem+'.obj')
        if not mesh.is_file():mesh=mesh.with_suffix('.r1m')   # packed room
        if not mesh.is_file():errors.append('Destination mesh is missing from runtime evidence')
        elif mesh.suffix=='.obj':   # a packed room's walk surfaces are checked by the game's own floor snap
            x,y,z=inspections[-1][2]
            floors=floor_heights(walk_surfaces(mesh),x,z)
            if not any(abs(h-y)<=200 for h in floors):
                errors.append('Final inspection lacks nearby walkable floor support')
    frames = sorted(p.name for p in output.glob('gameplay-*.ppm'))
    if not frames:
        errors.append('No gameplay screenshots captured')
    return dict(logged_navigation_passed=not errors, errors=errors,
                crossings=crossings, inspections=inspections, frames=frames,
                executable_sha256=result.get('executable_sha256'),
                mesh_sha256=result.get('mesh_sha256'),
                navigation_profiles=result.get('navigation_profiles',{}),visual_review='pending')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('exe', 'assets', 'fixtures', 'out', 'prefix'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--character', choices=('chris', 'jill', 'both'), default='both')
    parser.add_argument('--route', choices=tuple(ROUTES), action='append')
    parser.add_argument('--hall-free-roam', action='store_true',
                        help='Explicitly acknowledge hall story scenes in fixture state (not a save/playthrough)')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.out.exists():
        parser.error('--out must be a fresh directory')
    characters = ('chris', 'jill') if args.character == 'both' else (args.character,)
    routes = args.route or list(ROUTES)
    # Resolve everything before the subprocess can select its own directory.
    exe, assets, fixtures, output, prefix = (p.resolve() for p in
        (args.exe, args.assets, args.fixtures, args.out, args.prefix))
    planned = []
    for character in characters:
        for name in routes:
            stage, room, ds, dr, scenario = ROUTES[name]
            variant = int(character == 'jill')
            stem = f'room{stage:x}{room:02x}{variant}'
            mesh = fixtures / stem / (stem + '.obj')
            if not mesh.is_file():
                parser.error(f'Missing frozen source mesh: {mesh}')
            destination_stem = f'room{ds:x}{dr:02x}{variant}'
            for required in (mesh.with_suffix('.stairs'),
                             fixtures / destination_stem / (destination_stem + '.obj'),
                             fixtures / destination_stem / (destination_stem + '.stairs')):
                if not required.is_file():
                    parser.error(f'Missing frozen connected-room fixture: {required}')
            steps = json.loads((root / 'tests/fixtures/modern-gameplay/scenarios' /
                                (scenario + '.json')).read_text())
            if stage in (6, 7):
                steps.insert(1, {'command': 'stage-variant'})
            if args.hall_free_roam and 'mainhall' in name:
                # ROOM1061/6061 init @2fc44..2fdf0 gates Barry/Wesker scenes
                # on bank-1 bits 0/2/3/5/0a. ROOM6060 @2fcbe..2fd68 uses
                # 0/2/3. These explicit fixture flags prevent replaying early
                # story branches after debug jumps skipped their events.
                # Production transitions still execute unmodified scripts.
                steps[1:1] = [{'command': f'scenario-bit 1 {bit} 1'}
                              for bit in (0, 2, 3, 5, 10)]
            for step in steps:
                if step.get('keys'):
                    step['stop_on_room'] = [ds, f'{dr:02x}']
            # Release movement and inspect again after the source scenario.
            # A retained input/return transition cannot pass just by briefly
            # appearing in the destination at an earlier inspection.
            steps.extend([{'keys': [], 'after': 0.2},
                          {'command': 'inspect', 'current': True, 'after': 1},
                          {'command': 'capture', 'current': True}])
            planned.append((character, name, stage, room, ds, dr, mesh, steps))
    output.mkdir(parents=True)
    env = dict(os.environ, RE1_TEST_CONNECTED_FIXTURES=str(fixtures))
    report = {'scope': 'Logged navigation and transport; visual review required.',
              'hall_free_roam_fixture': args.hall_free_roam, 'cases': []}
    for character, name, stage, room, ds, dr, mesh, steps in planned:
        run_dir = output / f'{character}-{name}'
        scenario = output / f'{character}-{name}.json'
        scenario.write_text(json.dumps(steps, indent=2) + '\n')
        command = [sys.executable, str(root / 'tools/check_modern_gameplay_runtime.py'),
                   '--exe', str(exe), '--assets', str(assets), '--mesh', str(mesh),
                   '--out', str(run_dir), '--scenario', str(scenario),
                   '--prefix', str(prefix), '--stage', str(stage), '--room', f'{room:x}',
                   '--character', character]
        with (output / f'{character}-{name}.log').open('w') as stream:
            process = subprocess.run(command, cwd=root, env=env, stdout=stream, stderr=subprocess.STDOUT)
        evidence = assess(run_dir, (stage, room), (ds, dr), character)
        evidence.update(character=character, route=name, process_exit=process.returncode)
        if process.returncode:
            evidence['logged_navigation_passed'] = False
        report['cases'].append(evidence)
        (output / 'navigation-results.json').write_text(json.dumps(report, indent=2) + '\n')
        print(f'{character} {name}: ' + ('logged navigation passed' if evidence['logged_navigation_passed']
                                       else '; '.join(evidence['errors']) or 'process failed'), flush=True)
    return 0 if all(c['logged_navigation_passed'] for c in report['cases']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
