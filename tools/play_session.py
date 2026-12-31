#!/usr/bin/env python3
"""Play the real game from the command line, one step at a time.

The game runs in its own folder (build/play-session, own saves) with enemies,
events, doors and menus as in normal play. src/game/PlayBot.cpp presses the
buttons and reports; this file starts it, plans walks on the live collision
data and waits for each step.

    play_session.py start [--exe PATH]     start in the background
    play_session.py state                  room, player, enemies, items, zones
    play_session.py go X Z                 plan a path and walk it
    play_session.py route ROOM [LOSS]      walk there through open doors, accepting LOSS health per door
    play_session.py use N [--press]        walk to action zone N and use it
    play_session.py fight [ticks]          shoot what is in the room
    play_session.py kill [bosses]          every enemy in the room dies as if shot
    play_session.py item NAME use|equip|examine|combine [OTHER]
    play_session.py talk [ticks]           confirm through dialogue
    play_session.py do "press 4000 3" ...  raw play-bot steps
    play_session.py shot NAME              saves NAME.png
    play_session.py stop
"""
import argparse
import heapq
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from decode_re1 import decode_formatted_text                      # noqa: E402
from play_mod import PLAY, WINE, environment                      # noqa: E402
from room3d_storage import atomic_copy2                           # noqa: E402

SESSION = Path(os.environ.get('RE1_PLAY_SESSION', ROOT / 'build/play-session'))
BUILT = ROOT / 'build/windows-cross/residentevil.exe'
COMMAND = SESSION / 'bot.txt'
STATE = SESSION / 'bot.txt.state'
BODY = 440             # the player's collision radius
PROBE = 600            # how far ahead the game looks for an action zone
CELL = 100
KINDS = {1: 'door', 2: 'message', 3: 'key', 4: 'item', 5: 'door-turn', 6: 'door-side', 7: 'flag', 8: 'itembox',
         9: 'event', 10: 'none', 11: 'effect', 12: 'stairs', 13: 'file', 14: 'desk', 15: 'map', 16: 'typewriter',
         17: 'height'}


def item_names():
    names = {}
    for line in (ROOT / 'src/game/Types.h').read_text(errors='replace').splitlines():
        found = re.match(r'#define ITEM_(\w+)\s+0x([0-9A-Fa-f]{2})\b', line)
        if found:
            names.setdefault(int(found[2], 16), found[1].lower())
    return names


ITEMS = item_names()
ENEMIES = {}
for _line in (ROOT / 'src/game/entities/EntityCommon.h').read_text(errors='replace').splitlines():
    _found = re.match(r'#define (?:ENEMY|NPC)_(\w+)\s+\(?(0x[0-9A-Fa-f]+|\d+)', _line)
    if _found:
        ENEMIES.setdefault(int(_found[2], 0), _found[1].lower())


# ---- talking to the game ---------------------------------------------------

def read_state():
    for _ in range(100):
        try:
            return json.loads(STATE.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            time.sleep(0.02)
    raise SystemExit('No state from the game (is it running? see build/play-session/wine.log)')


def pid():
    try:
        number = int((SESSION / 'pid').read_text())
        os.kill(number, 0)
        return number
    except (OSError, ValueError):
        return None


def send(steps, timeout=60.0):
    """Queue steps, wait until they end; returns the state after them."""
    sequence = read_state()['seq'] + 1
    temp = COMMAND.with_suffix('.tmp')
    temp.write_text('\n'.join([str(sequence), *steps]) + '\n')
    temp.replace(COMMAND)
    limit, last_tick, last_change = time.time() + timeout, -1, time.time()
    while time.time() < limit:
        state = read_state()
        if state['tick'] != last_tick:
            last_tick, last_change = state['tick'], time.time()
        elif time.time() - last_change > 20 or not pid():
            raise SystemExit(f'The game stopped ticking (tick {last_tick}, pid {pid()})')
        if state['seq'] >= sequence and state['result'] != 'running':
            return state
        time.sleep(0.03)
    state = read_state()
    state['result'] = 'timeout'
    return state


def start(executable):
    if pid():
        raise SystemExit('Already running; stop it first')
    (SESSION / 'saves').mkdir(parents=True, exist_ok=True)
    (SESSION / 'shader-cache').mkdir(exist_ok=True)
    atomic_copy2(Path(executable), SESSION / 'residentevil.exe')
    for name in ('mods', 'smaa'):
        link = SESSION / name
        if not link.exists():
            link.symlink_to((PLAY / name).resolve())
    wide, high = os.environ.get('RE1_PLAY_SIZE', '960x540').split('x')
    smooth = int(os.environ.get('RE1_PLAY_SMOOTH') == '1')     # 60 frames a second, for filming
    win = lambda path: 'Z:' + str(path).replace('/', '\\')     # noqa: E731
    mods = ';'.join(['mods', win(ROOT / 'assets/hd-backgrounds'), win(ROOT / 'build/hd-graphics')])
    (SESSION / 'config.ini').write_text(
        f'[Display]\nFullScreen=0\nWidth={wide}\nHeight={high}\nBitDepth=32\nVSync={smooth}\nFrameInterpolation={smooth}\nWidescreen=1\n'
        f'[Assets]\nPath={win(ROOT / "assets")}\nVersion=USA\nMods={mods}\n[Save]\nPath=saves\n'
        '[Game]\nModernCamera=1\nMode=OG\nSkipUnskippableFmv=1\nSkipDoorAnimations=1\n[Debug]\nEnableDebug=1\n')
    COMMAND.write_text('0\n')
    STATE.unlink(missing_ok=True)
    (SESSION / 're1_debug.log').unlink(missing_ok=True)
    env = environment()
    env.update(RE1_PLAYBOT='bot.txt', RE1_TEST_BACKGROUND='1', RE1_DEBUGLOG='1', DXVK_FRAME_RATE='0',
               RE1_TEST_KEYS_FILE='no-keys.txt', DXVK_STATE_CACHE_PATH=str(SESSION / 'shader-cache'))
    if os.environ.get('RE1_PLAY_TRACE'):
        env['RE1_GAMEPLAY_TEST_FILE'] = 'no-test.txt'        # extra load traces, no commands
    if os.environ.get('RE1_WINEPREFIX'):
        env['WINEPREFIX'] = os.environ['RE1_WINEPREFIX']
    # A crash is reported in crash.log; no debugger window on the desktop.
    env['WINEDLLOVERRIDES'] = ';'.join(filter(None, [env.get('WINEDLLOVERRIDES'), 'winedbg.exe=d']))
    with (SESSION / 'wine.log').open('w') as log:
        process = subprocess.Popen([str(WINE), './residentevil.exe'], cwd=SESSION, env=env, stdout=log, stderr=log,
                                   stdin=subprocess.DEVNULL, start_new_session=True)
    (SESSION / 'pid').write_text(str(process.pid))
    limit = time.time() + 40
    while not STATE.exists():
        if process.poll() is not None or time.time() > limit:
            raise SystemExit('The game did not start: ' + (SESSION / 'wine.log').read_text()[-800:])
        time.sleep(0.2)
    print('running, pid', process.pid)


def newgame(who='jill'):
    """From the title screen to the first room, by the same buttons a player presses."""
    for _ in range(40):                          # movies, title, "new game"
        if read_state()['selecting'] == 1:
            break
        send(['raw 80 4', 'wait 25'], 60)
    for _ in range(12):
        if who != 'jill' or read_state()['chosen'] == 1:
            break
        send(['raw 2000 3'])
        for _ in range(8):                      # the cards take a moment to swap
            if send(['wait 12'])['chosen'] == 1:
                break
    if who == 'jill' and read_state()['chosen'] != 1:
        raise SystemExit('The character screen did not answer')
    send(['wait 20', 'raw 80 3', 'wait 40'])
    for _ in range(60):
        state = send(['raw 80 4', 'wait 30'], 60)
        if state['active'] and state.get('boxes'):
            if state['player']['id'] != (1 if who == 'jill' else 0):
                raise SystemExit('The wrong character was chosen')
            return state
    raise SystemExit('The new game did not reach the first room')


def resume(slot=0):
    """Any state to a save: the title's Load Game first if no game runs, then the slot."""
    for _ in range(60):
        state = read_state()
        if state['active'] and state.get('boxes') and state['control']:
            break
        send(['raw 80 4', 'wait 25'], 60)
    else:
        raise SystemExit('No game could be loaded from the title screen')
    send([f'load {slot}', 'wait 20'])
    for _ in range(100):
        state = read_state()
        if state['control'] and state.get('boxes'):
            return send(['wait 20'])
        time.sleep(0.2)
    raise SystemExit('The save did not come up')


def stop():
    number = pid()
    if number:
        os.killpg(number, signal.SIGTERM)
        time.sleep(1.5)
        if pid():
            os.killpg(number, signal.SIGKILL)
    (SESSION / 'pid').unlink(missing_ok=True)


# ---- reading the room ------------------------------------------------------

def words(record, count, signed=False):
    raw = bytes.fromhex(record)
    return [int.from_bytes(raw[i * 2:i * 2 + 2], 'little', signed=signed) for i in range(count)]


def flag(state, bank, bit):
    """One bit of a flag bank, numbered as the room scripts do (32-bit words, top bit first)."""
    raw = bytes.fromhex(state[bank])
    word = int.from_bytes(raw[(bit >> 5) * 4:(bit >> 5) * 4 + 4], 'little')
    return bool(word >> (31 - (bit & 31)) & 1)


def zones(state):
    """The room's action zones: number, kind, box, what it holds."""
    out = []
    for slot, kind, flags, a, b, c, record in state.get('actions', []):
        x, z, w, d = words(record, 4)
        raw = bytes.fromhex(record)
        zone = dict(slot=slot, kind=KINDS.get(kind, kind), flags=flags, box=(x, z, x + w, z + d), press=bool(flags & 0x80),
                    on_body=bool(flags & 0x40), args=(a, b, c))
        if kind == 1:
            # +0x0a door type, +0x0c lock, +0x0d destination, +0x0e arrival x/y/z, +0x14 heading, +0x16 key
            stage, room = state['stage'], raw[0xd]
            if room >= 0x20:
                stage, room = room >> 5, room & 0x1f
                if stage < 3 and flag(state, 'scenario', 0):
                    stage += 5              # the return to the mansion
            lock = raw[0xc]
            opened = not lock & 0x80 or flag(state, 'locks', lock & 0x3f)
            zone.update(to=f'{stage}{room:02X}', open=opened, key=ITEMS.get(raw[0x16], hex(raw[0x16])), type=raw[0xa],
                        arrival=words(record, 10, True)[7:10])
        elif kind in (4, 13, 15):
            zone['item'] = ITEMS.get(raw[8], hex(raw[8]))
            zone['count'] = raw[9]
        out.append(zone)
    return out


def inventory(state):
    raw = bytes.fromhex(state.get('items', ''))[:16 if state['player']['id'] & 3 == 1 else 12]    # Jill 8 slots, others 6
    return [(ITEMS.get(raw[i], hex(raw[i])), raw[i + 1]) for i in range(0, len(raw), 2) if raw[i]]


def message(state):
    if not state.get('text'):
        return ''
    parts = decode_formatted_text(bytes.fromhex(state['text']))
    if isinstance(parts, str):
        return parts
    return ''.join(p[0] if isinstance(p, tuple) else str(p) for p in parts)


def describe(state):
    p = state['player']
    print(f"[{state['result']}] room {state['stage']}{state['room']:02X} cam {state['camera']} "
          f"at ({p['x']},{p['y']},{p['z']}) facing {p['heading']} health {p['health']} weapon {p['weapon']}"
          f"{'' if state['control'] else ' NO CONTROL anim %d beh %d msf %08x msg %04x' % (p['anim'], p['behavior'], state['msf'], state['msgflags'])}"
          f"{' GRABBED' if p['grabbed'] else ''}")
    if state['message']:
        print(f"  message (state {state['msgstate']}, choice {state['choice']}): {message(state)}")
    print('  items:', ', '.join(f'{n}x{c}' for n, c in inventory(state)))
    for e in state['enemies']:
        far = math.hypot(e[3] - p['x'], e[5] - p['z'])
        print(f"  actor {e[0]}: {ENEMIES.get(e[1], e[1])} health {e[2]} at ({e[3]},{e[4]},{e[5]}) {far:.0f} away beh {e[7]}")


def describe_zones(state):
    for zone in zones(state):
        extra = {k: v for k, v in zone.items() if k in ('item', 'count', 'to', 'open', 'key', 'arrival')}
        print(f"  zone {zone['slot']}: {zone['kind']} {zone['box']} flags {zone['flags']:02x} args {zone['args']} {extra}")
    for o in state.get('objects', []):
        print('  object', o)


# ---- planning walks --------------------------------------------------------

def stair_portals(state):
    """Where a walk on this floor would cross into the room at the other end of a flight."""
    name = f"room{state['stage']:X}{state['room']:02x}{state['player']['id'] & 1}.stairs"
    path = ROOT / f"assets/room3d/Stage{state['stage']:X}" / name
    found = []
    for line in path.read_text().splitlines() if path.exists() else []:
        q = line.split()
        if q[:1] == ['portal'] and abs(float(q[3]) - state['player']['y']) < 700:
            found.append((float(q[2]), float(q[4])))
    return found


class Grid:
    """Free floor for the player's body, from the live collision records."""

    def __init__(self, state, clearance, avoid=0):
        boxes = [b for b in state.get('boxes', []) if b[6] & 0x300 and (b[5] & 0xff) not in (4, 5)]
        self.boxes, self.clearance = boxes, clearance
        self.cell = state.get('cell', [0, 0])
        xs = [v for b in boxes for v in (b[1], b[3])] + [state['player']['x']]
        zs = [v for b in boxes for v in (b[2], b[4])] + [state['player']['z']]
        self.x0, self.z0 = min(xs) - 500, min(zs) - 500
        self.w = int((max(xs) + 500 - self.x0) // CELL) + 1
        self.h = int((max(zs) + 500 - self.z0) // CELL) + 1
        self.objects = [o for o in state.get('objects', []) if not o[1] & 2]    # bit 1: intangible
        self.enemies = [(e[3], e[5]) for e in state['enemies'] if e[2] >= 0 and e[1] < 0x14] if avoid else []
        self.avoid = avoid
        self.portals = stair_portals(state)
        self.cache = {}

    def centre(self, c):
        return self.x0 + (c[0] + .5) * CELL, self.z0 + (c[1] + .5) * CELL

    def of(self, x, z):
        return int((x - self.x0) // CELL), int((z - self.z0) // CELL)

    def blocked(self, x, z):
        if any(abs(x - q[0]) < 700 and abs(z - q[1]) < 750 for q in self.portals):
            return True                             # the foot of a flight belongs to the room upstairs
        grow = self.clearance
        for b in self.boxes:
            if not (b[1] - grow < x < b[3] + grow and b[2] - grow < z < b[4] + grow):
                continue
            if (b[5] & 0xff) == 3:
                cx, cz, r = (b[1] + b[3]) / 2, (b[2] + b[4]) / 2, (b[3] - b[1]) / 2
                if math.hypot(x - cx, z - cz) >= r + grow:
                    continue
            return True
        for o in self.objects:                      # things to push, or to walk around
            if len(o) > 6 and (o[1] & 1) and o[3] < 600 and o[5] > 0 and o[6] > 0 and abs(x - o[2]) < o[5] + grow and abs(z - o[4]) < o[6] + grow:
                return True
        return False

    def free(self, c):
        if c not in self.cache:
            inside = 0 <= c[0] < self.w and 0 <= c[1] < self.h
            self.cache[c] = inside and not self.blocked(*self.centre(c))
        return self.cache[c]

    def nearest_free(self, c, radius=8):
        best = None
        for i in range(-radius, radius + 1):
            for j in range(-radius, radius + 1):
                n = (c[0] + i, c[1] + j)
                if self.free(n) and (best is None or i * i + j * j < best[0]):
                    best = (i * i + j * j, n)
        return best and best[1]

    def path(self, start, goals):
        """Shortest way from start (x, z) to any goal cell."""
        first = self.nearest_free(self.of(*start))
        if first is None or not goals:
            return None
        goals = set(goals)
        cost, came, heap = {first: 0.0}, {}, [(0.0, first)]
        while heap:
            d, c = heapq.heappop(heap)
            if c in goals:
                cells = [c]
                while c != first:
                    c = came[c]
                    cells.append(c)
                return [self.centre(q) for q in reversed(cells)]
            if d > cost[c]:
                continue
            for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = (c[0] + i, c[1] + j)
                if not self.free(n) or (i and j and not (self.free((c[0] + i, c[1])) and self.free((c[0], c[1] + j)))):
                    continue
                step = math.hypot(i, j)
                if self.enemies:
                    x, z = self.centre(n)
                    near = min(math.hypot(x - ex, z - ez) for ex, ez in self.enemies)
                    if near < self.avoid:
                        step *= 1 + 6 * (1 - near / self.avoid)
                if d + step < cost.get(n, 1e18):
                    cost[n] = d + step
                    came[n] = c
                    heapq.heappush(heap, (d + step, n))
        return None

    def clear(self, a, b):
        steps = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 60))
        return not any(self.blocked(a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps)
                       for k in range(1, steps + 1))

    def corners(self, start, path):
        out, here, i = [], start, 0
        while i < len(path):
            k = len(path) - 1
            while k > i and not self.clear(here, path[k]):
                k -= 1
            out.append(path[k])
            here, i = path[k], k + 1
        return out


def plan(state, goals_of, avoid=0):
    here = (state['player']['x'], state['player']['z'])
    for clearance in (BODY + 110, BODY + 50, BODY + 5, BODY - 60):
        grid = Grid(state, clearance, avoid)
        path = grid.path(here, goals_of(grid))
        if path:
            return grid.corners(here, path)
    return None


def walk(goals_of, tries=4, avoid=1800, reach=130, run=1):
    state = read_state()
    room = (state['stage'], state['room'])
    for _ in range(tries):
        route = plan(state, goals_of, avoid)
        if route is None:
            state['result'] = 'no-path'
            return state
        steps = [f'walk {x:.0f} {z:.0f} {min(reach, 130)} {run}' for k, (x, z) in enumerate(route)]
        state = send(steps)
        if state['result'] in ('done', 'room', 'message', 'dead') or (state['stage'], state['room']) != room:
            return state
        send(['press 4 12'])            # step back from whatever it caught on
        state = read_state()
    state['result'] = 'stuck'
    return state


def go(x, z, **options):
    return walk(lambda grid: [c for c in [grid.nearest_free(grid.of(x, z), 6)] if c], **options)


def settle_player():
    """Wait until she stands still; returns the state."""
    state = read_state()
    for _ in range(12):
        before = state['player']
        state = send(['wait 15'])
        if all(state['player'][k] == before[k] for k in 'xyz'):
            break
    return state


def step(slot=None):
    """Take the short steps of a door-turn zone (kind 5): stand square before them, press the action key."""
    state = read_state()
    p = state['player']
    found = [q for q in zones(state) if q['kind'] == 'door-turn' and slot in (None, q['slot'])]
    if not found:
        return state
    x0, z0, x1, z1 = min(found, key=lambda q: abs(p['x'] - (q['box'][0] + q['box'][2]) / 2) + abs(p['z'] - (q['box'][1] + q['box'][3]) / 2))['box']
    # The side she stands on, by how far outside the box she is on each axis.
    out = {(x0 - p['x']): (x0 - 480, None, 0), (p['x'] - x1): (x1 + 480, None, 2048),
           (z0 - p['z']): (None, z0 - 480, 3072), (p['z'] - z1): (None, z1 + 480, 1024)}
    x, z, heading = out[max(out)]
    x = min(max(p['x'], x0 + 500), x1 - 500) if x is None else x
    z = min(max(p['z'], z0 + 500), z1 - 500) if z is None else z
    for reach in (60, 30):
        send([f'walk {x:.0f} {z:.0f} {reach} 0', f'face {heading}', 'press 4000 4', 'wait 50'])
        state = settle_player()             # judged too early, the second press climbs straight back
        q = state['player']
        if math.hypot(q['x'] - x, q['z'] - z) > 900 or abs(q['y'] - p['y']) > 300:
            break
        x += 60 if heading == 0 else -60 if heading == 2048 else 0
        z += 60 if heading == 3072 else -60 if heading == 1024 else 0
    state['result'] = 'done'
    return state


def use(slot, press=None, **options):
    state = use_here(slot, press, **options)
    if state['result'] == 'no-path' and any(q['kind'] == 'door-turn' for q in zones(state)):
        room = state['stage'], state['room']
        state = step()                  # the same press may already have gone through the door above
        if (state['stage'], state['room']) == room:
            state = use_here(slot, press, **options)
    return state


def use_here(slot, press=None, **options):
    state = read_state()
    zone = next((q for q in zones(state) if q['slot'] == slot), None)
    if zone is None:
        raise SystemExit(f'No active zone {slot}')
    x0, z0, x1, z1 = zone['box']
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    # Where zones overlap, the game takes the first slot under the probe.
    earlier = [q['box'] for q in zones(state) if q['slot'] < slot and q['press']]

    def hits(x, z, margin=10):
        return x0 + margin < x < x1 - margin and z0 + margin < z < z1 - margin and \
            not any(a - 110 <= x <= c + 110 and b - 110 <= z <= d + 110 for a, b, c, d in earlier)

    def goals(grid):
        return spots(grid, 160) or spots(grid, 90) or spots(grid, 50) or spots(grid, 10) or spots(grid, -70)

    def spots(grid, margin):
        found = []
        a, b = grid.of(x0 - PROBE, z0 - PROBE), grid.of(x1 + PROBE, z1 + PROBE)
        for i in range(a[0], b[0] + 1):
            for j in range(a[1], b[1] + 1):
                x, z = grid.centre((i, j))
                inside = x0 + 30 < x < x1 - 30 and z0 + 30 < z < z1 - 30
                if zone['on_body']:
                    ok = inside
                else:
                    # Turned to the zone's nearest point or its middle, the probe must land in it.
                    near = min(max(x, x0 + 40), x1 - 40), min(max(z, z0 + 40), z1 - 40)
                    ok = False
                    for tx, tz in (near, (cx, cz)):
                        r = math.hypot(tx - x, tz - z)
                        ok = ok or not inside and r > 1 and hits(x + (tx - x) / r * PROBE, z + (tz - z) / r * PROBE, margin)
                if ok and grid.free((i, j)):
                    found.append((i, j))
        # Square on is safest: from an oblique spot the probe only grazes the zone.
        square = []
        for c in found:
            x, z = grid.centre(c)
            if abs(x - cx) < (x1 - x0) * .3 or abs(z - cz) < (z1 - z0) * .3:
                square.append(c)
        return square or found

    slow = options.pop('slow', False)
    choices = []
    for run in ((0, 0) if slow else (1, 0, 0)):
        state = walk(goals, reach=90 if run else 35, run=run, **options)
        if state['result'] != 'done':
            return state
        state = send(['wait 8'])        # she coasts to a stop, sometimes off the spot
        p = state['player']
        for heading in range(0, 4096, 64):
            t = heading * math.pi / 2048
            px, pz = p['x'] + math.cos(t) * PROBE, p['z'] - math.sin(t) * PROBE
            if x0 < px < x1 and z0 < pz < z1 and (zone['on_body'] or hits(px, pz)):
                choices.append((min(px - x0, x1 - px, pz - z0, z1 - pz), heading))
        if choices or zone['on_body']:
            break
    if not zone['on_body'] and zone['press'] and (not choices or max(choices)[0] < 60):
        # Too far off for a sure press: step up against the thing, as a player does.
        p = state['player']
        tx, tz = min(max(p['x'], x0 + 200), x1 - 200), min(max(p['z'], z0 + 200), z1 - 200)
        heading = round(math.atan2(p['z'] - tz, tx - p['x']) * 2048 / math.pi) % 4096
        state = send([f'face {heading}', 'raw 1000 12', 'wait 8', f'face {heading}'])
    elif choices and not zone['on_body']:
        state = send([f'face {max(choices)[1]}'])
    if press or (press is None and zone['press']):
        state = send(['press 4000 3', 'wait 12'])
    elif zone['kind'] == 'door':
        state = send(['press 1 12', 'wait 4'])
    return state


def stairs(slot):
    """Walk the flight behind a door slot, along the room's .stairs ramps to its portal."""
    state = read_state()
    name = f"room{state['stage']:X}{state['room']:02x}{state['player']['id'] & 1}.stairs"
    ramps, portals = [], []
    for line in (ROOT / f"assets/room3d/Stage{state['stage']:X}" / name).read_text().splitlines():
        words_ = line.split()
        if words_[:1] == ['ramp']:
            v = [float(q) for q in words_[1:7]]
            ramps.append((tuple(v[:3]), tuple(v[3:6])))
        elif words_[:1] == ['portal'] and words_[1] == str(slot):
            portals.append(tuple(float(q) for q in words_[2:5]))
    if slot in ('up', 'down'):                      # -Y is up
        ends = [q for ramp in ramps for q in ramp]
        level = (min if slot == 'up' else max)(q[1] for q in ends)
        portals = [q for q in ends if abs(q[1] - level) < 50]
    if not portals:
        raise SystemExit(f'No stair portal for slot {slot}')
    links = {}
    nodes = {q for ramp in ramps for q in ramp}
    for a, b in ramps:
        links.setdefault(a, set()).add(b)
        links.setdefault(b, set()).add(a)
    for a in nodes:                                 # flights authored with a small gap between their ends
        for b in nodes:
            if a != b and math.dist(a, b) < 400:
                links[a].add(b)
    here = (state['player']['x'], state['player']['y'], state['player']['z'])
    leading = [n for n in nodes if any(math.dist(n, q) < 700 for q in portals)]
    joined = set(leading)
    while leading:                                  # only the flights that lead there
        for n in links[leading.pop()] - joined:
            joined.add(n)
            leading.append(n)
    level = [q for q in joined if abs(q[1] - here[1]) < 700] or list(joined)
    first = min(level, key=lambda q: math.dist(q, here))
    if math.dist(first, here) > 900:                # come in by the foot, not over the newel post
        level = [q for q in level if len(links[q]) == 1] or level
        first = min(level, key=lambda q: math.dist(q, here))
    cost, came, heap = {first: 0.0}, {}, [(0.0, first)]
    while heap:
        d, q = heapq.heappop(heap)
        for n in links[q]:
            if d + math.dist(q, n) < cost.get(n, 1e18):
                cost[n] = d + math.dist(q, n)
                came[n] = q
                heapq.heappush(heap, (cost[n], n))
    reached = [(cost[n] + 3 * math.dist(n, p), n, p) for p in portals for n in cost if math.dist(n, p) < 700]
    if not reached:
        raise SystemExit('The ramps do not lead to that portal')
    if slot not in ("up", "down"):                  # a seam is crossed at the far end of its flight
        far = max(portals, key=lambda p: math.dist(p, here))
        reached = [r for r in reached if r[2] == far] or reached
    _, end, portal = min(reached)
    route = [end]
    while route[-1] != first:
        route.append(came[route[-1]])
    route.reverse()
    beyond = max((n for n in links[end]), key=lambda n: cost.get(n, 0))
    route.append(beyond if cost.get(beyond, 0) > cost[end] else
                 (2 * end[0] - route[-2][0], end[1], 2 * end[2] - route[-2][2]) if len(route) > 1 else portal)
    if math.dist(first, here) > 900:
        state = go(first[0], first[2])
        if state['result'] != 'done':
            return state
    kept, last = [], None
    for k, q in enumerate(route):
        if last is None or math.dist(q, last) > 500 or k >= len(route) - 2:
            kept.append(q)
            last = q
    return send([f'walk {q[0]:.0f} {q[2]:.0f} 260 1' for q in kept])


def move_cursor(slot):
    """In the open inventory: onto a slot (two columns, 8 + 2 per slot)."""
    want = 8 + 2 * slot
    for _ in range(12):
        at = read_state()['cursor']
        if at == want:
            return True
        if (at ^ want) & 2:
            send(['raw 2000 2', 'wait 6'])
        else:
            send(['raw 4000 2' if at < want else 'raw 1000 2', 'wait 6'])
    return False


def item(name, action='use', other=None):
    """Inventory: use or equip (first entry), examine, or combine with another item."""
    names = [n for n, _ in inventory(read_state())]
    if name not in names or (other and other not in names):
        raise SystemExit(f'Not carried: {name} {other or ""} (have {names})')
    for _ in range(3):
        send(['raw 800 3'])
        for _ in range(12):
            if not send(['wait 8'])['inroom']:
                break
        else:
            continue
        break
    else:
        raise SystemExit('The inventory did not open')
    send(['wait 25'])
    if not move_cursor(names.index(name)):
        raise SystemExit('The inventory cursor did not get there')
    down = {'use': 0, 'equip': 0, 'examine': 1, 'combine': 2}[action]
    send(['raw 80 3', 'wait 16'] + ['raw 4000 2', 'wait 6'] * down + ['raw 80 3', 'wait 20'])
    if action == 'combine':
        # the same thing twice: onto its second slot
        if not move_cursor(names.index(other, names.index(name) + 1 if other == name else 0)):
            raise SystemExit('The inventory cursor did not reach the second item')
        send(['raw 80 3', 'wait 30'])
        if read_state()['message']:
            answer(True)                    # herbs are mixed after a question
    if action == 'examine':
        return read_state()              # stays open: the model can be turned
    # A key item closes the menu itself, slowly: a press then would open it again.
    for _ in range(10):
        if read_state()['inroom']:
            return read_state()
        send(['wait 12'])
    send(['raw 800 3', 'wait 45'])
    return read_state()


def box(*wants):
    """At an item box (face it first with `use`): -name stores, +name takes.
    Stores run first, so there is a free slot to take into."""
    state = read_state()
    zone = next((q for q in zones(state) if q['kind'] == 'itembox'), None)
    if state['inroom']:
        if zone is None:
            raise SystemExit('No item box here')
        use(zone['slot'], True)
        for _ in range(20):
            if not send(['wait 10'])['inroom']:
                break
        else:
            raise SystemExit('The item box did not open')
        send(['wait 30'])
    for want in sorted(wants, key=lambda w: w[0] != '-'):
        state = read_state()
        carried = [n for n, _ in inventory(state)]
        stored = [ITEMS.get(i, hex(i)) if i else '' for i in bytes.fromhex(state['stored'])[::2]]
        name = want[1:]
        if want[0] == '-':
            mine, theirs = carried.index(name), stored.index('')
        else:
            mine, theirs = len(carried), stored.index(name)
            if mine > (7 if state['player']['id'] & 3 == 1 else 5):
                raise SystemExit(f'No room for {name}')
        if not move_cursor(mine):
            raise SystemExit('The inventory cursor did not get there')
        send(['raw 80 3', 'wait 8'])
        for _ in range(100):
            at = read_state()['boxcursor']
            if at == theirs:
                break
            send(['raw 4000 2' if (theirs - at) % 48 < 24 else 'raw 1000 2', 'wait 18'])
        send(['raw 80 3', 'wait 12'])
    send(['raw 40 3', 'wait 90'])
    state = read_state()
    print('  stored:', ', '.join(f'{ITEMS.get(i, hex(i))}x{n}' for i, n in zip(*[iter(bytes.fromhex(state['stored']))] * 2) if i))
    return state


def answer(yes=True):
    """Page through a message to its question and answer it."""
    for _ in range(12):
        state = read_state()
        if state['control'] and not state['message']:
            return state
        if state['msgstate'] == 4:                  # the question waits
            if state['choice'] != (0 if yes else 1):
                send(['press 2 3', 'wait 6'])
            return send(['press 4000 3', 'wait 30'])
        send(['press 4000 3', 'wait 25'])
    return read_state()


def read_file():
    """An open file: page to its end, then close it."""
    for _ in range(40):
        send(['raw 2000 3', 'wait 14'])
        state = send(['raw 40 3', 'wait 14'])
        if state['control'] and state['inroom']:
            break
    return send(['wait 10'])


def shot(name):
    (SESSION / 'shots').mkdir(exist_ok=True)
    send([f'shot shot-{name}.ppm'], timeout=15)
    source = SESSION / f'shot-{name}.ppm'
    for _ in range(200):
        if source.exists() and source.stat().st_size > 1000:
            break
        time.sleep(0.1)
    time.sleep(0.05)
    target = SESSION / 'shots' / f'{name}.png'
    from PIL import Image
    Image.open(source).save(target)
    source.unlink()
    print(target)


SEAMS = {frozenset(q) for q in (('106', '203'), ('10B', '207'), ('606', '703'), ('60B', '707'), ('101', '201'), ('601', '701'), ('503', '505'))}


def room_of(state):
    return f"{state['stage']}{state['room']:02X}"


def world_doors(state):
    """Every room's doors from the RDT scripts: room -> [(slot, destination)]."""
    from world_map import room_lines
    who = '1' if state['player']['id'] & 1 else '0'
    returned = flag(state, 'scenario', 0)
    doors = {}
    for rdt in sorted((ROOT / 'assets/USA').glob(f'Stage*/ROOM*{who}.RDT')):
        name = rdt.stem[4:7]
        for line in room_lines(rdt, int(name[0], 16), int(name[1:], 16)):
            found = re.match(r'door +(\d+) -> (\w+)', line)
            if found:
                to = found[2]
                if returned and to[0] in '12':
                    to = str(int(to[0]) + 5) + to[1:]
                doors.setdefault(name, []).append((int(found[1]), to))
    return doors


def route(goal, slot=97, floor=0, tries=4):
    """Walk to a room through whatever doors are open or whose key is carried.
    Every door is tried a few times from a quick save; the healthiest try is kept."""
    state = read_state()
    doors, shut = world_doors(state), set()
    while room_of(state) != goal:
        here = room_of(state)
        carried = {n for n, _ in inventory(state)}
        for q in zones(state):                      # what the room itself says now
            if q['kind'] == 'door' and not q['open'] and q['key'] not in carried and q['key'] != '0xfe':
                shut.add((here, q['to']))
        came, line = {here: None}, [here]
        while line and goal not in came:
            at = line.pop(0)
            for _, to in doors.get(at, []):
                if to not in came and (at, to) not in shut:
                    came[to] = at
                    line.append(to)
        if goal not in came:
            raise SystemExit(f'No open way from {here} to {goal}; shut: {sorted(shut)}')
        nxt = goal
        while came[nxt] != here:
            nxt = came[nxt]
        live = next((q for q in zones(state) if q['kind'] == 'door' and q['to'] == nxt), None)
        seam = frozenset((here, nxt)) in SEAMS
        scripted = live and live['box'][2] - live['box'][0] <= 1    # an exit its room's script takes
        if (live is None and not seam) or (scripted and not live['flags'] & 0x80):
            shut.add((here, nxt))
            continue
        if scripted:                               # a lift ride
            for _ in range(30):
                state = send(['wait 30'])
                if room_of(state) != here and state['control']:
                    break
            print(f"  {here} -> {room_of(state)} health {state['player']['health']}", flush=True)
            if room_of(state) == here:              # not a ride: only a scene ever goes this way
                shut.add((here, nxt))
            continue
        while send([f'save {slot}'])['result'] == 'no-control':     # a scene is on: an old save must not be loaded
            send(['talk 600', 'wait 15'])
        before, best = state['player']['health'], None
        for attempt in range(tries):
            if attempt:
                resume(slot)
            if seam:
                for _ in range(5):                  # the flight goes on in the next room, or back over the seam
                    state = stairs('up' if nxt[0] in '27' or nxt == '503' else 'down')
                    if state['result'] != 'room' and room_of(state) == nxt:
                        break
                    send(['wait 20'])
            else:
                for _ in range(3):                  # she may coast past the spot: press again
                    state = use(live['slot'])
                    if room_of(state) != here or state['message'] or not state['inroom']:
                        break
                if room_of(state) == here and state['player']['health'] > 0:       # a lock that has just been opened
                    answer(True)
                    for _ in range(8):              # a key with no more use: discard it, then close the bag
                        state = send(['wait 40'])
                        if state['message']:
                            answer(True)
                        elif not state['inroom']:
                            send(['raw 800 3', 'wait 30'])
                        else:
                            break
                    if room_of(read_state()) == here:
                        state = use(live['slot'])
            state = send(['wait 25'])
            for _ in range(6):                      # a scene on arrival plays to its end
                if state['control'] and not state['message']:
                    break
                state = send(['talk 600', 'wait 15'])
            got = state['player']['health'] if room_of(state) != here else -1    # a room further is fine: plan again
            print(f"  {here} -> {room_of(state)} health {state['player']['health']}", flush=True)
            if got > (best or 0) and send([f'save {slot + 1}'])['result'] != 'no-control':
                best = got
            if got >= before - floor:
                best = got
                break
        if best is None:
            resume(slot)
            print(f'could not get from {here} to {nxt}')
            return read_state()
        if got != best:
            state = resume(slot + 1)
    return state


def push(index, moves, near=150):
    """Push object `index` along the listed axes in order, e.g. ['z=7236', 'x=5135']."""
    def where():
        state = read_state()
        o = next(o for o in state['objects'] if o[0] == index)
        return state, o, {'x': o[2], 'z': o[4]}
    for move in moves:
        axis, want = move[0], float(move[2:])
        state, o, at = where()
        if abs(want - at[axis]) <= near:
            continue
        way = 1 if want > at[axis] else -1
        spot = dict(at)
        edge, half = at[axis], o[5 if axis == 'x' else 6]
        grid = Grid(state, BODY - 60)
        for room in (340, 200, 100, 40):            # the longest run-up the walls leave
            spot[axis] = edge - way * (half + 440 + room)
            if grid.free(grid.of(spot['x'], spot['z'])):
                break
        go(spot['x'], spot['z'])
        send([f"walk {spot['x']:.0f} {spot['z']:.0f} 60 0"])
        send([f"face {(0 if way > 0 else 2048) if axis == 'x' else (3072 if way > 0 else 1024)}"])
        still = 0
        while still < 4:
            left = way * (want - where()[2][axis])
            if left <= near:
                break
            before = left
            send([f'press 1 {60 if left > 1500 else 30 if left > 400 else 20}'])
            still = still + 1 if way * (want - where()[2][axis]) >= before else 0
            if still == 2:                          # let go and lean on it afresh
                send(['press 4 14', f"walk {spot['x']:.0f} {spot['z']:.0f} 60 0",
                      f"face {(0 if way > 0 else 2048) if axis == 'x' else (3072 if way > 0 else 1024)}"])
        state, o, at = where()
        print(f"object {index} at ({at['x']},{at['z']})")
    return read_state()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command')
    parser.add_argument('values', nargs='*')
    parser.add_argument('--exe', default=str(BUILT))
    parser.add_argument('--press', action='store_true', default=None)
    parser.add_argument('--slow', action='store_true')
    args = parser.parse_args()
    v = args.values
    if args.command == 'start':
        start(args.exe)
    elif args.command == 'stop':
        stop()
    elif args.command == 'load':
        describe(resume(*v))
    elif args.command == 'newgame':
        describe(newgame(*v))
    elif args.command == 'state':
        state = read_state()
        describe(state)
        describe_zones(state)
    elif args.command == 'go':
        describe(go(float(v[0]), float(v[1])))
    elif args.command == 'use':
        describe(use(int(v[0]), args.press, slow=args.slow))
    elif args.command in ('yes', 'no'):
        describe(answer(args.command == 'yes'))
    elif args.command == 'read':
        describe(read_file())
    elif args.command == 'stairs':
        state = stairs(v[0])
        if state['result'] == 'room' and v[0] in ('up', 'down'):
            send(['wait 20'])                       # the flight goes on in the next room
            state = stairs(v[0])
        describe(state)
    elif args.command == 'item':
        describe(item(*v))
    elif args.command == 'route':
        describe(route(v[0].upper(), floor=int(v[1]) if len(v) > 1 else 0))
    elif args.command == 'step':
        describe(step(*(int(x) for x in v)))
    elif args.command == 'push':
        describe(push(int(v[0]), v[1:]))
    elif args.command == 'box':
        describe(box(*(w.replace('store:', '-').replace('take:', '+') for w in v)))
    elif args.command == 'fight':
        describe(send([f'fight -1 {v[0] if v else 600}'], 90))
    elif args.command == 'kill':
        describe(send([f"kill {int('bosses' in v)}", 'wait 60']))
    elif args.command == 'talk':
        describe(send([f'talk {v[0] if v else 1800}'], 120))
    elif args.command == 'do':
        describe(send(v, 120))
    elif args.command == 'shot':
        shot(v[0])
    else:
        parser.error('unknown command')


if __name__ == '__main__':
    main()
