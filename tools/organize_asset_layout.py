#!/usr/bin/env python3
"""Move retained mod payloads into assets/ without copying their bytes.

Old locations remain relative directory links for existing launchers and tools.
Conversion experiments, binaries, caches, venvs and QA outputs remain in build/.
"""
import argparse
import json
import os
from pathlib import Path

from install_mansion_lighting import game_processes


def organize(root, *, apply=False):
    root = Path(root).resolve(strict=True)
    if game_processes(root / 'build/room3d-playtest'):
        raise ValueError('Close the game before organizing asset folders')
    moves = [('build/room3d-playtest/mods', 'assets/room3d'),
             ('mods', 'assets/mods')]
    plan = []
    for old, new in moves:
        source, destination = root / old, root / new
        if source.is_symlink():
            if source.resolve() != destination or not destination.is_dir():
                raise ValueError(f'Unexpected existing asset link: {source}')
            continue
        if not source.is_dir() or destination.exists():
            raise ValueError(f'Expected one existing directory and an unused destination: {old} -> {new}')
        if source.stat().st_dev != destination.parent.stat().st_dev:
            raise ValueError('Asset relocation must stay on one filesystem; no implicit copies')
        plan.append((source, destination))
    if apply:
        completed = []
        try:
            for source, destination in plan:
                source.rename(destination)
                completed.append((source, destination))
                source.symlink_to(os.path.relpath(destination, source.parent), target_is_directory=True)
        except BaseException:
            for source, destination in reversed(completed):
                if source.is_symlink():
                    source.unlink()
                destination.rename(source)
            raise
    return dict(applied=apply, moves=[dict(source=str(a.relative_to(root)), destination=str(b.relative_to(root)))
                                     for a, b in plan], bytes_copied=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    print(json.dumps(organize(args.root, apply=args.apply), indent=2))
