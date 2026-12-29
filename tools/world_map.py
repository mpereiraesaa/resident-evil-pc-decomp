#!/usr/bin/env python3
"""Doors, locks, items and enemies of every room, read from the RDT init scripts.

    world_map.py [jill|chris] [STAGE...]     one line per room object
    world_map.py jill --find shield_key      where an item lies, or a key's doors
"""
import argparse
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from play_session import ENEMIES, ITEMS  # noqa: E402


def commands(rdt):
    text = subprocess.run([sys.executable, str(ROOT / 'tools/dump_init_scd.py'), str(rdt)],
                          capture_output=True, text=True).stdout
    for line in text.splitlines():
        found = re.match(r'\s*0x\w+: (\w\w) (\S+)\s+((?:[0-9a-f]{2}(?: |$))*)', line)
        if found:
            yield int(found[1], 16), bytes.fromhex(found[3].strip())


def room_lines(rdt, stage, room):
    for op, a in commands(rdt):
        if op == 0x0C:                                  # slot, then the 24-byte door record
            r = a[1:]
            x, z, w, d = struct.unpack_from('<4H', r)
            to = r[0x0D]
            dest = f'{to >> 5}{to & 31:02X}' if to >= 0x20 else f'{stage}{room_id(to)}'
            lock = r[0x0C]
            key = ITEMS.get(r[0x16], hex(r[0x16])) if lock & 0x80 else 'open'
            yield f'door {a[0]:2} -> {dest} {key}' + (f' (lock {lock & 0x3f:#x})' if lock & 0x80 else '') + \
                f'  at ({x + w // 2},{z + d // 2})'
        elif op == 0x18:
            x, z, w, d = struct.unpack_from('<4H', a, 1)
            name = ITEMS.get(a[9], hex(a[9]))
            yield f'item {a[0] & 0x7f:2} {name} x{a[10]}  at ({x + w // 2},{z + d // 2})'
        elif op == 0x1B:
            x, y, z = struct.unpack_from('<HhH', a, 11)
            yield f'enemy {ENEMIES.get(a[0], hex(a[0]))} at ({x},{y},{z})'


def room_id(value):
    return f'{value & 31:02X}'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('who', nargs='?', default='jill', choices=('jill', 'chris'))
    parser.add_argument('stages', nargs='*', default=[])
    parser.add_argument('--find')
    args = parser.parse_args()
    for rdt in sorted((ROOT / 'assets/USA').glob('Stage*/ROOM*.RDT')):
        name = rdt.stem[4:]
        if name[3] != ('1' if args.who == 'jill' else '0') or (args.stages and name[0] not in args.stages):
            continue
        lines = list(room_lines(rdt, int(name[0], 16), int(name[1:3], 16)))
        if args.find:
            lines = [line for line in lines if args.find in line]
        if lines:
            print(f'{name[:3]}:')
            for line in lines:
                print('   ', line)


if __name__ == '__main__':
    main()
