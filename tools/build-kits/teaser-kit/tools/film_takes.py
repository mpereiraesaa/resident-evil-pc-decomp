#!/usr/bin/env python3
"""Record scripted takes of the game: its own window and its own sound, never the desktop.

    film_takes.py SHOTS.py OUT [names...]     record all or the named takes
    film_takes.py SHOTS.py OUT stop           close the game and remove the sound sink

SHOTS.py sets SAVE (a play-session save number) and SHOTS = {name: dict}, each with
  sec     length in seconds          setup   play_session steps before recording
  play    steps while recording      equip   items to equip first
  stage   gameplay-test commands (`enemy 0 x y z`), or `ahead SLOT DIST SIDE` of the player
  near    wait until enemy 0 has moved `moved` units (600) and is this close

The steps are those of docs/PLAY_SESSION.md; `film` is the camera. The game stays open
between runs with the same SAVE. The picture starts about 0.4 s before the steps, and
the sound lacks its last 1.5 s: record longer than the cut needs.
Needs X11, xdotool, xwininfo, PulseAudio tools and ffmpeg with h264_nvenc.
"""
import math
import os
import pathlib
import subprocess as sp
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[4]
SINK = 're1_teaser'
os.environ.setdefault('RE1_PLAY_SIZE', '1920x1080')
os.environ.update(RE1_PLAY_SMOOTH='1', PULSE_SINK=SINK)
sys.path.insert(0, str(ROOT / 'tools'))
import play_session as ps  # noqa: E402

STAGE = ps.SESSION / 'stage.txt'
sequence = int(time.time()) % 10**8 * 10
session_environment = ps.environment
ps.environment = lambda: {**session_environment(), 'RE1_GAMEPLAY_TEST_FILE': STAGE.name}


def text(*command):
    return sp.run(command, capture_output=True, text=True).stdout


def stage(command):
    global sequence
    if command.startswith('ahead'):
        slot, distance, side = map(float, command.split()[1:])
        p = ps.read_state()['player']
        yaw = p['heading'] * math.pi / 2048
        command = (f"enemy {int(slot)} {p['x'] + math.cos(yaw) * distance - math.sin(yaw) * side:.0f} {p['y']} "
                   f"{p['z'] - math.sin(yaw) * distance - math.cos(yaw) * side:.0f}")
    sequence += 1
    fresh = STAGE.with_suffix('.tmp')
    fresh.write_text(f'{sequence} -1 0 {command}\n')
    fresh.replace(STAGE)
    ps.send(['wait 2'], 10)


def window():
    for w in text('xdotool', 'search', '--name', '.*').split():
        try:
            mine = os.readlink(f"/proc/{text('xdotool', 'getwindowpid', w).strip()}/cwd") == str(ps.SESSION)
        except OSError:
            continue
        if mine and f"Width: {os.environ['RE1_PLAY_SIZE'].split('x')[0]}" in text('xwininfo', '-id', w):
            return w
    raise SystemExit('The game window was not found')


def close():
    ps.stop()
    for line in text('pactl', 'list', 'short', 'modules').splitlines():
        if SINK in line:
            sp.run(['pactl', 'unload-module', line.split()[0]])


def wait_near(shot):
    first = ps.read_state()['enemies'][0]
    for _ in range(70):
        state = ps.read_state()
        e, p = state['enemies'][0], state['player']
        if (abs(e[3] - first[3]) + abs(e[5] - first[5]) > shot.get('moved', 600)
                and abs(e[3] - p['x']) + abs(e[5] - p['z']) < shot['near']):
            return
        time.sleep(.1)


def record(name, shot, out, w):
    for item in shot.get('equip', []):
        if ps.ITEMS.get(ps.read_state()['player']['weapon']) != item:     # again would put it away
            ps.item(item, 'equip')
    ps.send(shot['setup'], 50)
    for command in shot.get('stage', []):
        stage(command)
    if 'near' in shot:
        wait_near(shot)
    sound = sp.Popen(['parecord', '-d', f'{SINK}.monitor', '--file-format=wav', '--rate=48000', '--channels=2',
                      str(out / f'{name}.wav')])
    picture = sp.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'x11grab', '-window_id', w, '-draw_mouse', '0',
                        '-framerate', '60', '-i', os.environ['DISPLAY'], '-t', str(shot['sec']), '-c:v', 'h264_nvenc',
                        '-preset', 'p4', '-rc', 'constqp', '-qp', '10', '-pix_fmt', 'yuv444p', str(out / f'{name}.mkv')])
    try:
        time.sleep(.25)
        result = ps.send(shot['play'], shot['sec'] + 15)
        picture.wait(shot['sec'] + 10)
    finally:
        for process in (picture, sound):
            process.terminate()
            process.wait()
    ps.send(['film 0'], 10)
    sp.run(['ffmpeg', '-v', 'error', '-y', '-i', str(out / f'{name}.mkv'), '-vf',
            f"fps={8 / shot['sec']},scale=480:-1,tile=4x2", '-frames:v', '1', str(out / f'{name}.jpg')])
    print(name, result['result'], 'shots', result['shots'], flush=True)


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    if sys.argv[3:] == ['stop']:
        return close()
    shots, out = {}, pathlib.Path(sys.argv[2]).resolve()
    exec(pathlib.Path(sys.argv[1]).read_text(), shots)
    out.mkdir(parents=True, exist_ok=True)
    os.chdir(ROOT)
    save, mark = str(shots['SAVE']), ps.SESSION / 'film-save'
    try:
        if not (ps.pid() and mark.exists() and mark.read_text() == save):
            close()
            STAGE.unlink(missing_ok=True)
            text('pactl', 'load-module', 'module-null-sink', f'sink_name={SINK}', 'rate=48000', 'channels=2')
            ps.start(ps.BUILT)
            mark.write_text(save)
        ps.resume(int(save))
        w = window()
        for name, shot in shots['SHOTS'].items():
            if not sys.argv[3:] or name in sys.argv[3:]:
                record(name, shot, out, w)
    except BaseException:
        close()
        raise


if __name__ == '__main__':
    main()
