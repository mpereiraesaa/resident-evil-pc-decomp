#!/usr/bin/env python3
"""Run one modern-gameplay scenario (tests/fixtures/modern-gameplay/scenarios/*.json
or a JSON file of your own) against the play folder's mods, HD models and the
prepared Wine 9 / DXVK runtime that normal play uses (play_mod.environment),
so what the harness measures is what the player sees.

    python3 tools/play_scenario.py SCENARIO.json OUT_DIR STAGE ROOM_HEX [EXE]

EXE defaults to build/room3d-playtest/residentevil.exe. The run writes
re1_debug.log, result.json and the scenario's captures under OUT_DIR (fresh).
RE1_BUILT=1 plays the room in build/rooms (tools/room.py build) instead of the
installed one; RE1_ROOMS=DIR takes rooms from another folder first (for example
build/room-space, tools/room_space.py build). RUN_EXTRA_ENV="RE1_POSE_TRACE=1,..." adds environment for the game. One game
instance per Wine prefix: run scenarios one after another.
The run's copy of the game is deleted afterwards; RE1_KEEP_RUN=1 keeps it.
"""
import json, os, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
os.chdir(ROOT)
import play_mod
from check_room3d_runtime import run
from check_modern_gameplay_runtime import Driver

def main():
    scenario, out, stage, room = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4], 16)
    exe = Path(sys.argv[5]) if len(sys.argv) > 5 else ROOT / 'build/room3d-playtest/residentevil.exe'
    env = play_mod.environment()
    env['RE1_GAMEPLAY_TEST_FILE'] = 'gameplay-command.txt'
    env.pop('RE1_DEBUGLOG', None)
    for key in list(env):
        if key.startswith('DXVK_STATE_CACHE'): env.pop(key)
    os.environ.update(env)
    # RE1_WINEPREFIX: a copy of build/wine9-prefix, so a scenario can run beside a live play session.
    os.environ['WINEPREFIX'] = os.environ.get('RE1_WINEPREFIX') or str(ROOT / 'build/wine9-prefix')
    steps = json.loads(Path(scenario).read_text()) if scenario.endswith('.json') else json.loads(scenario)
    driver = Driver(steps, stage, room)
    mods = ROOT / 'build/room3d-playtest/mods'
    # RE1_BUILT=1: a room straight from tools/room.py build, before it is installed.
    built = ROOT / f'build/rooms/room{stage}{room:02x}0/mods'
    roots = [built, mods] if os.environ.get('RE1_BUILT') == '1' else [mods]
    if os.environ.get('RE1_ROOMS'):
        roots = [Path(os.environ['RE1_ROOMS']).resolve(), mods]
    mesh = roots[0] / f'Stage{stage}' / f'room{stage}{room:02x}0.obj'
    if not mesh.exists():
        mesh = mesh.with_suffix('.r1m')   # packed room
    result = run(exe, ROOT / 'assets', mesh, out, timeout=240, target_room=room, stage=stage, character='chris',
                 extra_mods=[*roots, ROOT / 'assets/hd-backgrounds', ROOT / 'build/hd-graphics'],
                 gameplay_driver=driver, modern_camera=True,
                 extra_env=dict({'RE1_HD_MODELS': '1', 'RE1_HD_MODELS_DIR': str(ROOT / 'assets/hd-models'), 'RE1_PROFILE': '1'}, **dict(kv.split('=',1) for kv in os.environ.get('RUN_EXTRA_ENV','').split(',') if kv)))
    result['scenario_steps_completed'] = driver.index
    # A player killed on the way ends in the title's demo, where every later step "succeeds".
    log = out / 're1_debug.log'
    died = log.exists() and b'in the attract demo' in log.read_bytes()
    if died:
        result['passed'] = False
        print('the player died: the later steps ran in the title demo', file=sys.stderr)
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    # The run's own copy of the game is up to 300 MB; pictures and logs stay.
    if os.environ.get('RE1_KEEP_RUN') != '1':
        for name in ('mods', 'texture-cache'):
            shutil.rmtree(out / name, ignore_errors=True)
        (out / 'residentevil.exe').unlink(missing_ok=True)
    print(json.dumps({k: result[k] for k in ('passed', 'scenario_steps_completed') if k in result}))
    if died:
        raise SystemExit(1)

main()
