#!/usr/bin/env python3
"""Share identical installed room files and bound disposable caches.

Only generated room, OBJ/PNG and preview files inside one mods tree are linked. Original
paths and bytes stay intact. Always replace installed files atomically: writing
through an existing hard link would also change its room variants.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

TEXTURE_MIB = 4096
LIGHTING_MIB = 1024
CACHE_NAMES = {
    'texture': re.compile(r'rgba-v3-[0-9a-f]{8}-[0-9a-f]{8}-[0-9a-f]{8}\.bin\Z'),
    'lighting': re.compile(r'room-v1-[0-9a-f]{8}-[0-9a-f]{8}\.bin\Z'),
}


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as source:
        for chunk in iter(lambda: source.read(8 * 1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_copy2(source, destination, *, digest=None):
    """Copy to a fresh inode, then replace the name; shared variants stay intact."""
    source, destination = Path(source), Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.' + destination.name + '.install-', dir=destination.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        shutil.copy2(source, temporary)
        # The new inode is independent and may be edited in its build/QA folder.
        temporary.chmod(stat.S_IMODE(temporary.stat().st_mode) | stat.S_IWUSR)
        if digest is not None and sha(temporary) != digest:
            raise ValueError(f'Source changed while copying: {source}')
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return str(destination)


def atomic_write_bytes(destination, payload):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    mode = (stat.S_IMODE(destination.stat().st_mode) if destination.exists() else 0o644) | stat.S_IWUSR
    fd, name = tempfile.mkstemp(prefix='.' + destination.name + '.install-', dir=destination.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(payload)
        temporary.chmod(mode)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_write_text(destination, text):
    atomic_write_bytes(destination, text.encode('utf-8'))


def signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextmanager
def storage_lock(mods):
    """Serialize storage maintenance with other maintenance processes."""
    mods = Path(mods)
    with (mods / '.room3d-storage.lock').open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            stream.seek(0); stream.write(b'\0'); stream.flush(); stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == 'nt':
                stream.seek(0); msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def compact_mods(mods, *, apply=False):
    """Deduplicate generated files only, without linking to source assets/tools."""
    mods = Path(mods).resolve(strict=True)
    with storage_lock(mods):
        return _compact_mods(mods, apply=apply)


def _compact_mods(mods, *, apply):
    sizes = defaultdict(list)
    for stage in sorted(mods.iterdir()):
        if stage.is_symlink() or not stage.is_dir() or not re.fullmatch(r'Stage[1-7]', stage.name):
            continue
        for directory, folders, files in os.walk(stage, followlinks=False):
            folders[:] = [name for name in folders if not (Path(directory) / name).is_symlink()]
            for name in sorted(files):
                path = Path(directory) / name
                info = path.lstat()
                if path.suffix.lower() in {'.png', '.r1p', '.obj', '.r1m', '.space'} and stat.S_ISREG(info.st_mode):
                    sizes[(info.st_size, stat.S_IMODE(info.st_mode) & ~0o222)].append(path)
    report = dict(files_linked=0, bytes_reclaimed=0, duplicate_bytes=0, already_shared=0)
    for paths in sizes.values():
        if len(paths) < 2:
            continue
        groups = defaultdict(list)
        hashes = {}
        for path in paths:
            before = path.stat()
            inode = (before.st_dev, before.st_ino)
            if inode not in hashes:
                hashes[inode] = sha(path)
            if signature(path.stat()) != signature(before):
                raise ValueError(f'File changed while hashing: {path}')
            groups[hashes[inode]].append((path, signature(before)))
        for digest, identical in groups.items():
            source, expected = identical[0]
            if apply and len(identical) > 1 and os.name != 'nt':
                # Catch accidental write-through from old scripts. Atomic
                # replacement still works; source libraries are never touched.
                source.chmod(stat.S_IMODE(source.stat().st_mode) & ~0o222)
            for destination, original in identical[1:]:
                current = destination.stat()
                # Link counts change ctime; compare content identity/mtime here.
                if signature(current)[:4] != original[:4] or signature(source.stat())[:4] != expected[:4]:
                    raise ValueError(f'File changed during compaction: {destination}')
                if (current.st_dev, current.st_ino) == expected[:2]:
                    report['already_shared'] += 1
                    continue
                report['duplicate_bytes'] += current.st_size
                if not apply:
                    continue
                fd, name = tempfile.mkstemp(prefix='.' + destination.name + '.share-', dir=destination.parent)
                os.close(fd)
                temporary = Path(name)
                try:
                    temporary.unlink()
                    os.link(source, temporary, follow_symlinks=False)
                    if signature(temporary.stat())[:4] != expected[:4] or signature(destination.stat())[:4] != original[:4]:
                        raise ValueError(f'File changed before replacement: {destination}')
                    temporary.replace(destination)
                finally:
                    temporary.unlink(missing_ok=True)
                report['files_linked'] += 1
                if current.st_nlink == 1:
                    report['bytes_reclaimed'] += getattr(current, 'st_blocks', (current.st_size + 511) // 512) * 512
            if apply and len(identical) > 1 and sha(source) != digest:
                raise ValueError(f'Shared file changed during compaction: {source}')
    return report


def trim_cache(directory, kind, mib, *, apply=False):
    """Same oldest-use policy and exact filename scope as RoomCacheBudget.h."""
    directory = Path(directory)
    if mib < 0:
        raise ValueError('Cache size must be nonnegative')
    entries = []
    if directory.exists():
        for path in directory.iterdir():
            info = path.lstat()
            if stat.S_ISREG(info.st_mode) and CACHE_NAMES[kind].fullmatch(path.name):
                entries.append((info.st_mtime_ns, path.name, path, info))
    total = sum(info.st_size for _, _, _, info in entries)
    before = total
    removed = 0
    for _, _, path, info in sorted(entries):
        if total <= mib * 1024 * 1024:
            break
        if signature(path.lstat()) != signature(info):
            continue
        if apply:
            path.unlink()
        total -= info.st_size
        removed += 1
    return dict(before_bytes=before, after_bytes=total, entries_removed=removed, applied=apply)


def cache_limit_mib(kind):
    fallback = TEXTURE_MIB if kind == 'texture' else LIGHTING_MIB
    value = os.environ.get(f'RE1_{kind.upper()}_CACHE_MB', '')
    if not value or not value.isascii() or not value.isdigit() or len(value.lstrip('0')) > 7:
        return fallback
    number = int(value.lstrip('0') or '0')
    return number if number <= 1048576 else fallback


def maintain(target, *, apply=False, texture_mib=None, lighting_mib=None):
    target = Path(target).resolve(strict=True)
    # Import lazily: maintenance also works as a standalone copy helper.
    from install_mansion_lighting import game_processes
    if apply and game_processes(target):
        raise ValueError('Close the game before storage maintenance')
    if texture_mib is None:
        texture_mib = cache_limit_mib('texture')
    if lighting_mib is None:
        lighting_mib = cache_limit_mib('lighting')
    return dict(assets=compact_mods(target / 'mods', apply=apply),
                texture_cache=trim_cache(target / 'texture-cache', 'texture', texture_mib, apply=apply),
                lighting_cache=trim_cache(target / 'lighting-cache', 'lighting', lighting_mib, apply=apply))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path, help='play folder containing mods/Stage1-7')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--texture-mib', type=int)
    parser.add_argument('--lighting-mib', type=int)
    args = parser.parse_args()
    print(json.dumps(maintain(args.target, apply=args.apply, texture_mib=args.texture_mib,
                              lighting_mib=args.lighting_mib), indent=2))
