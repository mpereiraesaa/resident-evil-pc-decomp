#!/usr/bin/env python3
"""Check that the enemy tables in src/game/entities/*.cpp exist in the original binary.

Every `const` table of plain numbers (6 bytes or more, not all equal) is packed
and searched for in assets/ResidentEvil.exe. A table that is not there was
mistyped, or rebuilt on purpose: compare it with the original by hand. A table
that is too SHORT still passes; the bytes that follow it in the original are
printed with -v, to compare with the largest index the code uses.

    python3 tools/verify_entity_tables.py [-v] [file.cpp ...]
"""
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODES = {'char': 'b', 'short': 'h', 'int': 'i'}
TABLE = re.compile(r'^(?:static |extern )*const (unsigned )?(char|short|int) (\w+)(?:\[\w*\])+ *= *\{(.*?)\};', re.S | re.M)
NOISE = re.compile(r'/\*.*?\*/|//[^\n]*|[{}]|\((?:unsigned )?(?:short|char|int)\)', re.S)


def main():
    args = [a for a in sys.argv[1:] if a != '-v']
    original = (ROOT / 'assets/ResidentEvil.exe').read_bytes()
    files = [Path(f) for f in args] or sorted((ROOT / 'src/game/entities').glob('*.cpp'))
    checked = missing = 0
    for path in files:
        text = path.read_text(encoding='latin-1').replace('\r\n', '\n')
        for m in TABLE.finditer(text):
            code = CODES[m[2]]
            size = struct.calcsize(code)
            try:
                values = [int(v.strip().rstrip('uU'), 0) for v in NOISE.sub(' ', m[4]).split(',') if v.strip()]
            except ValueError:
                continue
            if len(values) * size < 6 or len(set(values)) < 2:
                continue
            packed = b''.join((v & (1 << 8 * size) - 1).to_bytes(size, 'little') for v in values)
            checked += 1
            at = original.find(packed)
            where = f'{path.name}:{text[:m.start()].count(chr(10)) + 1} {m[3]} ({len(values)})'
            if at < 0:
                missing += 1
                best = max(range(len(values)), key=lambda n: (original.find(packed[:n * size]) >= 0) * n)
                print(f'{where}: not in the original; its first {best} values are')
            elif '-v' in sys.argv:
                follow = struct.unpack(f'<6{code}', original[at + len(packed):][:6 * size])
                print(f'{where}: found, followed by {follow}')
    print(f'{checked} tables checked, {missing} not found')
    return missing != 0


if __name__ == '__main__':
    sys.exit(main())
