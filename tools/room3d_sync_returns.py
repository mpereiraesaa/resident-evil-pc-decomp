#!/usr/bin/env python3
"""Regenerate the return-visit readings (stages 6 and 7) from their sources.

A return-visit reading starts with the line
``# Return-visit copy of ROOMxxxx.toml: ...`` and is otherwise the source
reading with its own ``room`` and ``title``. Polish lands on the source, so
the copies drift unless they are regenerated after every change:

    python3 tools/room3d_sync_returns.py            # rewrite stale copies
    python3 tools/room3d_sync_returns.py --check    # list them, exit 1 if any
"""

import argparse
import re
import sys
from pathlib import Path

READINGS = Path(__file__).resolve().parents[1] / 'room3d' / 'readings'
HEADER = re.compile(r'^# Return-visit copy of (ROOM[0-9A-F]{4})\.toml:')
OWN_KEYS = re.compile(r'^(room|title)\s*=')


def return_copies(readings=READINGS):
    """(copy path, source path) for every return-visit reading."""
    pairs = []
    for path in sorted(readings.glob('ROOM*.toml')):
        first = path.read_text().split('\n', 1)[0]
        match = HEADER.match(first)
        if match:
            pairs.append((path, readings / f'{match.group(1)}.toml'))
    return pairs


def regenerate(copy_text, source_text):
    """Keep the copy's root identity; preserve nested camera-source fields."""
    lines = copy_text.split('\n')
    own = {}
    for line in lines:
        if line.lstrip().startswith('['):
            break
        match = OWN_KEYS.match(line)
        if match:
            own[match.group(1)] = line
    body = []
    root = True
    for line in source_text.split('\n'):
        if line.lstrip().startswith('['):
            root = False
        match = OWN_KEYS.match(line)
        body.append(own.get(match.group(1), line) if root and match else line)
    return lines[0] + '\n' + '\n'.join(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--check', action='store_true', help='only report stale copies')
    args = parser.parse_args()
    stale = []
    for copy, source in return_copies():
        text = copy.read_text()
        fresh = regenerate(text, source.read_text())
        if fresh != text:
            stale.append(copy.name)
            if not args.check:
                copy.write_text(fresh)
    verb = 'stale' if args.check else 'regenerated'
    print(f'{verb}: {", ".join(stale) if stale else "none"}')
    return 1 if args.check and stale else 0


if __name__ == '__main__':
    sys.exit(main())
