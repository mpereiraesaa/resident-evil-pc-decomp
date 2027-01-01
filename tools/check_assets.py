#!/usr/bin/env python3
"""Keep the game's data small: one format per kind of file, and a size limit per folder.

    python3 tools/check_assets.py

Run by the test suite and after every room install. It fails on a file in an
old or bulky format, on the two players' identical rooms stored twice, and on a
folder over its limit, and names the command that puts it right. A feature that
really needs more room raises its limit in LIMITS, where the change is seen.
See docs/ASSET_FORMATS.md.
"""
import os
import struct
import sys
from pathlib import Path

from room3d_modern_lighting import MAX_LIGHTS
from texture_library import picture_mode

ROOT = Path(__file__).resolve().parents[1]
LIMITS = {                       # MB on the disk
    "assets/room3d": 900,        # rooms and textures the game reads
    "assets/room3d-original": 300,
    "assets/room3d-textures": 350,
    "assets/hd-models": 320,      # the smoothed originals and the remodelled set
    "assets/hd-backgrounds": 260,
    "build/rooms": 300,          # room.py's work: left over when this is passed
    "build/room-space": 100,
    "build/room-backups": 350,
}
SHRINK = "build/room3d-pack repack IN OUT (rooms) or squeeze IN OUT (textures)"


def disk_mb(folder):
    """What the folder takes, with a file under two names counted once."""
    seen, total = set(), 0
    for base, _, names in os.walk(folder):
        for name in names:
            info = os.lstat(os.path.join(base, name))
            if (info.st_dev, info.st_ino) not in seen:
                seen.add((info.st_dev, info.st_ino))
                total += getattr(info, "st_blocks", (info.st_size + 511) // 512) * 512
    return total / 1e6


def head(path, size=12):
    with open(path, "rb") as file:
        return file.read(size)


def webp_side(path):
    """Longest side of a lossy WebP, or None for anything else. Leaf cards
    (texture_library.picture_mode) also carry an alpha plane."""
    data = head(path, 30)
    if data[:4] == b"RIFF" and data[8:16] == b"WEBPVP8X" and picture_mode(path.stem) == "RGBA":
        return 1 + max(int.from_bytes(data[at:at + 3], "little") for at in (24, 27))
    if data[:4] != b"RIFF" or data[8:16] != b"WEBPVP8 " or data[23:26] != b"\x9d\x01\x2a":
        return None
    return max(side & 0x3fff for side in struct.unpack_from("<HH", data, 26))


def room_problems(root):
    old = [p for p in root.glob("Stage*/*.r1m") if head(p) != b"R1ROOM01\2\0\0\0"]
    plain = [p for p in root.glob("lib/*") if head(p, 4) != b"R1LZ"]
    loose = [p for p in root.glob("Stage*/*") if p.suffix in (".obj", ".png", ".r1p", ".ppm")]
    twice = [p for p in root.glob("Stage*/room???0.r1m")
             if (twin := p.with_name(p.name[:7] + "1.r1m")).exists() and not p.samefile(twin)
             and p.stat().st_size == twin.stat().st_size and p.read_bytes() == twin.read_bytes()]
    for files, what in ((old, f"rooms in the old format: {SHRINK}"), (plain, f"uncompressed textures: {SHRINK}"),
                        (loose, "authoring files among the installed rooms: delete them, tools/room.py makes them again"),
                        (twice, f"rooms stored once per player: tools/room3d_storage.py's compact_mods('{root}', apply=True)")):
        if files:
            yield f"{len(files)} {what} (first: {files[0]})"


def light_problems(root):
    """The game refuses a rig of more lamps than it holds and lights nothing."""
    for path in sorted(Path(root).glob("Stage*/*.lights")):
        count = sum(line.startswith("light ") for line in path.read_text().splitlines())
        if count > MAX_LIGHTS:
            yield f"{path.name}: {count} lamps, the game holds {MAX_LIGHTS}"


def picture_problems(library):
    from texture_library import SIDE
    wrong = [p for p in library.glob("*") if p.suffix != ".json" and not 0 < (webp_side(p) or 0) <= SIDE]
    if wrong:
        yield f"{len(wrong)} room pictures not in WebP up to {SIDE}: python3 tools/texture_library.py tidy (first: {wrong[0]})"


def problems(root=ROOT, limits=LIMITS):
    found = []
    for name in ("assets/room3d", "assets/room3d-original"):
        found += room_problems(root / name)
        found += light_problems(root / name)
    found += picture_problems(root / "assets/room3d-textures")
    for name, limit in limits.items():
        if (size := disk_mb(root / name)) > limit:
            found.append(f"{name} takes {size:.0f} MB, over its {limit} MB: see what grew before raising the limit")
    return found


def main():
    sys.path.insert(0, str(ROOT / "tools"))
    for name, limit in LIMITS.items():
        print(f"{disk_mb(ROOT / name):6.0f} of {limit:4d} MB  {name}")
    found = problems()
    print("\n".join(f"PROBLEM: {line}" for line in found) or "Asset formats and sizes OK")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
