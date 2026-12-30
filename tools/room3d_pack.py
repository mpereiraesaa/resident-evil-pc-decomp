#!/usr/bin/env python3
"""Pack the modern rooms for shipping: one roomXXXX.r1m per room (the parsed
mesh, materials, door leaves, art settings and the baked static lighting,
written by build/room3d-pack through the engine's own parser) and one shared,
content-addressed texture library lib/<hash>.dds of block-compressed images
with their mip chains (DXT1, or DXT5 where the PNG has transparency), stored
LZ4-compressed: the game reads them, other DDS viewers need the plain file.

The game prefers roomXXXX.r1m over roomXXXX.obj when the packed file is not
older than the OBJ, reads lib/*.dds without decoding, and uses the shipped
bake instead of baking and caching at runtime. The OBJ/PNG sets stay the
authoring output; re-run this after re-exporting a room.

    python3 tools/room3d_pack.py [--root assets/room3d] [--max 2048] [--rooms room1060 ...]
                                 [--no-bake] [--jobs N] [--python build/skin-proto-venv/bin/python]

Textures are resampled so their longer side is at most --max (default 2048;
the generated 4096 tiles halve) with a Lanczos filter, then every mip level
is encoded with Pillow's DDS writer. Chris/Jill rooms that share one OBJ
(hard links) share one packed file.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import struct
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKER = ROOT / 'build/room3d-pack'


def build_packer() -> None:
    source = ROOT / 'tools/room3d_pack.cpp'
    deps = [source, ROOT / 'src/game/Room3D.cpp', ROOT / 'src/marni/ModernLightingBake.h', ROOT / 'src/marni/ModernLighting.h']
    if PACKER.exists() and PACKER.stat().st_mtime >= max(p.stat().st_mtime for p in deps):
        return
    PACKER.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['g++', '-m32', '-std=c++17', '-O2', '-ffunction-sections', '-fdata-sections', '-Isrc',
                    str(source), '-Wl,--gc-sections', '-o', str(PACKER), '-lpthread'], cwd=ROOT, check=True)


def mtl_textures(obj: Path) -> list[str]:
    names: list[str] = []
    with obj.open(errors='replace') as f:
        for line in f:
            if line.startswith('mtllib '):
                mtl = obj.parent / line.split(maxsplit=1)[1].strip()
                if not mtl.is_file():
                    continue
                for entry in mtl.read_text(errors='replace').splitlines():
                    if entry.startswith('map_Kd '):
                        names.append(entry.split(maxsplit=1)[1].strip())
    return names


ART_WORDS = ('doorart', 'flatart', 'rug', 'carpet', 'picture', 'painting', 'portrait', 'poster', 'sign', 'map',
             'tapestry', 'mural', 'banner', 'art')


def is_art(name: str) -> bool:
    """Pictures keep the higher limit; repeating material tiles take the lower one."""
    stem = name.lower().split('.png')[0]
    stem = stem.split('-', 1)[1] if stem.startswith('room') and '-' in stem else stem
    return any(word in stem for word in ART_WORDS)


def dds_encoder_available() -> bool:
    """Older Pillow ignores pixel_format and writes raw RGB: 48 bytes for 4x4, not 8."""
    try:
        from PIL import Image
        buffer = io.BytesIO()
        Image.new('RGB', (4, 4)).save(buffer, 'DDS', pixel_format='DXT1')
        return len(buffer.getvalue()) == 128 + 8
    except Exception:
        return False


def half(level, leaves: bool):
    """The next mip. A leaf card's colour and alpha are averaged apart: Pillow
    weighs the colour by the alpha, which leaves the nearly clear texels round a
    leaf with chance colours, and one of those can turn its whole block yellow."""
    from PIL import Image
    size = (max(1, level.width // 2), max(1, level.height // 2))
    if not leaves:
        return level.resize(size, Image.LANCZOS)
    small = level.convert('RGB').resize(size, Image.LANCZOS).convert('RGBA')
    small.putalpha(level.getchannel('A').resize(size, Image.LANCZOS))
    return small


def keep_coverage(level, wanted: float):
    """Scale a mip's alpha until as much of it passes the half-way cut as of
    the full picture: averaged leaves would otherwise thin out with distance."""
    alpha = level.getchannel('A')
    pixels = level.width * level.height
    if pixels < 16:
        return level
    low, high = 0.25, 4.0
    for _ in range(9):
        gain = (low * high) ** 0.5
        passed = sum(alpha.point([min(255, int(v * gain)) for v in range(256)]).histogram()[128:]) / pixels
        low, high = (gain, high) if passed < wanted else (low, gain)
    level = level.copy()
    level.putalpha(alpha.point([min(255, int(v * high)) for v in range(256)]))
    return level


def encode_texture(args: tuple[str, str, int]) -> tuple[str, str, int, int]:
    """(png path, dds path, max side) -> (png, dds, bytes, side). Runs in a worker."""
    png, dds, limit = args
    from PIL import Image
    image = Image.open(png)
    image.load()
    alpha = image.mode in ('RGBA', 'LA', 'P') and (image.mode != 'P' or 'transparency' in image.info)
    image = image.convert('RGBA' if alpha else 'RGB')
    if alpha:
        extrema = image.getchannel('A').getextrema()
        alpha = extrema[0] < 255
        if not alpha:
            image = image.convert('RGB')
    w, h = image.size
    scale = min(1.0, limit / max(w, h))
    if scale < 1.0:
        w, h = max(4, int(round(w * scale))), max(4, int(round(h * scale)))
        image = image.resize((w, h), Image.LANCZOS)
    fmt = 'DXT5' if alpha else 'DXT1'
    levels = []
    level = image
    leaves = alpha and 'foliage' in os.path.basename(png)     # leaf cards (tools/foliage_cards.py)
    coverage = sum(image.getchannel('A').histogram()[128:]) / (w * h) if leaves else 0
    while True:
        buffer = io.BytesIO()
        (keep_coverage(level, coverage) if leaves else level).save(buffer, 'DDS', pixel_format=fmt)
        levels.append(buffer.getvalue()[128:])
        if level.width == 1 and level.height == 1:
            break
        level = half(level, leaves)
    # DDS header: 124-byte DDS_HEADER with a mip count and the FourCC.
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | 0x80000   # caps, height, width, pixelformat, mipmapcount, linearsize
    header = struct.pack('<4sIIIIIII', b'DDS ', 124, flags, h, w, len(levels[0]), 0, len(levels))
    header += b'\0' * 44
    header += struct.pack('<II4sIIIII', 32, 0x4, fmt.encode(), 0, 0, 0, 0, 0)
    header += struct.pack('<IIIII', 0x1000 | 0x400000 | 0x8, 0, 0, 0, 0)   # texture, mipmap, complex
    assert len(header) == 128
    Path(dds).parent.mkdir(parents=True, exist_ok=True)
    tmp = dds + '.tmp'
    with open(tmp, 'wb') as out:
        out.write(header)
        for data in levels:
            out.write(data)
    build_packer()                       # main() has built it; a direct caller may not have
    subprocess.run([str(PACKER), 'squeeze', tmp, dds], check=True)
    os.unlink(tmp)
    return png, dds, os.path.getsize(dds), max(w, h)


def reuse_names(library: Path, installed: Path, hashes: dict[str, str],
                jobs: dict[str, tuple[str, str, int]] | None = None, limits: tuple[int, ...] = ()) -> None:
    """A name comes from the source PNG's bytes, so a different PNG writer
    renames an unchanged picture. Give images whose packed bytes are already
    installed the installed name: no second copy, and rooms stay identical.

    The size limit goes by file name, so rooms that share a picture can ask
    for it at different sizes. The library holds one: with `jobs` (digest ->
    encode arguments) the picture is also looked up at the other `limits`."""
    sizes: dict[int, list[Path]] = {}
    for path in installed.glob('*.dds'):
        sizes.setdefault(path.stat().st_size, []).append(path)
    wanted = {digest for digest in hashes.values() if not (installed / f'{digest}.dds').is_file()}
    known: dict[Path, bytes] = {}

    def content(path: Path) -> bytes:
        if path not in known:
            known[path] = hashlib.sha1(path.read_bytes()).digest()
        return known[path]

    def twin_of(path: Path) -> Path | None:
        return next((p for p in sorted(sizes.get(path.stat().st_size, [])) if content(p) == content(path)), None)
    renamed = {}
    for digest in wanted:
        path = library / f'{digest}.dds'
        twin = twin_of(path)
        for limit in limits:
            if twin or not jobs or digest not in jobs or limit == jobs[digest][2]:
                continue
            other = library / f'{digest}-{limit}.dds'
            encode_texture((jobs[digest][0], str(other), limit))
            twin = twin_of(other)
            if twin:
                os.replace(other, path)
                known.pop(path, None)
            else:
                other.unlink()
        # New to the library: named by its packed bytes, whatever wrote the PNG.
        renamed[digest] = twin.stem if twin else content(path).hex()[:24]
        os.replace(path, library / f'{renamed[digest]}.dds')
    for key, digest in hashes.items():
        hashes[key] = renamed.get(digest, digest)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root', default=str(ROOT / 'assets/room3d'))
    ap.add_argument('--max', type=int, default=2048, help='longest side of art textures (door art, pictures, rugs) after resampling')
    ap.add_argument('--tile-max', type=int, default=1024, help='longest side of tiling material textures (plaster, wood, stone...)')
    ap.add_argument('--rooms', nargs='*', help='room stems (room1060 ...); default every room')
    ap.add_argument('--no-bake', action='store_true')
    ap.add_argument('--installed-library', type=Path,
                    help='a lib/ whose file names are reused for images with identical packed bytes')
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument('--python', default=str(ROOT / 'build/skin-proto-venv/bin/python'),
                    help='an interpreter with Pillow >= 10.4 (DDS DXT writer) for the texture workers')
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not dds_encoder_available():
        if os.environ.get('ROOM3D_PACK_REEXEC') or not Path(args.python).is_file():
            raise SystemExit('Pillow with a DDS DXT encoder (>= 10.4) is required; pass --python')
        # Re-exec once under the interpreter that has Pillow's DDS encoder.
        os.environ['ROOM3D_PACK_REEXEC'] = '1'
        os.execv(args.python, [args.python, __file__] + sys.argv[1:])
    build_packer()
    library = root / 'lib'
    objs = sorted(p for p in root.glob('Stage*/room*.obj') if not args.rooms or p.stem in args.rooms or p.stem[:-1] + '0' in args.rooms)
    # Hard-linked Chris/Jill rooms are one source.
    by_inode: dict[int, list[Path]] = {}
    for obj in objs:
        by_inode.setdefault(obj.stat().st_ino, []).append(obj)
    # Texture library: content hash of the PNG -> lib/<hash>.dds.
    sources: dict[str, Path] = {}       # png path -> png
    name_map: dict[tuple[Path, str], str] = {}
    jobs: dict[str, tuple[str, str, int]] = {}
    for obj in objs:
        for name in mtl_textures(obj):
            png = obj.parent / name
            if not png.is_file():
                continue
            key = str(png.resolve())
            if key not in sources:
                sources[key] = png
            name_map[(obj, name)] = key
    hashes: dict[str, str] = {}
    for key, png in sources.items():
        with png.open('rb') as f:
            digest = hashlib.sha1(f.read()).hexdigest()[:24]
        hashes[key] = digest
        dds = library / f'{digest}.dds'
        if not dds.is_file():
            jobs[digest] = (str(png), str(dds), args.max if is_art(png.name) else args.tile_max)
    print(f'{len(objs)} room files, {len(by_inode)} unique meshes, {len(sources)} texture files, '
          f'{len(set(hashes.values()))} unique images, {len(jobs)} to encode', flush=True)
    started = time.time()
    encoded = 0
    if jobs:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            for png, dds, size, side in pool.map(encode_texture, list(jobs.values()), chunksize=1):
                encoded += 1
                if encoded % 50 == 0 or encoded == len(jobs):
                    print(f'  encoded {encoded}/{len(jobs)} ({time.time() - started:.0f} s)', flush=True)
    if args.installed_library:
        reuse_names(library, args.installed_library, hashes, jobs, (args.max, args.tile_max))
    # Pack every unique mesh with its texture map, then hard-link the variants.
    report = []

    def pack_group(group: list[Path]) -> tuple[str, bool, str]:
        obj = group[0]
        stage = int(obj.stem[4], 16)
        room = obj.stem[5:7]
        variant = int(obj.stem[7])
        texmap = obj.with_suffix('.texmap.tmp')
        with texmap.open('w') as f:
            for name in mtl_textures(obj):
                key = name_map.get((obj, name))
                if key and key in hashes:
                    f.write(f'{name} lib/{hashes[key]}.dds\n')
        out = obj.with_suffix('.r1m')
        command = [str(PACKER), str(root), str(stage), room, str(variant), str(out), str(texmap)]
        command += ['--workers', str(max(1, args.jobs // len(by_inode)))]
        if args.no_bake:
            command.append('--no-bake')
        t0 = time.time()
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        texmap.unlink(missing_ok=True)
        if result.returncode != 0:
            return obj.name, False, result.stderr.strip() or result.stdout.strip()
        for other in group[1:]:
            link = other.with_suffix('.r1m')
            link.unlink(missing_ok=True)
            os.link(out, link)
        return obj.name, True, f'{result.stdout.strip()} [{time.time() - t0:.0f} s, {out.stat().st_size / 1e6:.1f} MB]'

    from concurrent.futures import ThreadPoolExecutor
    groups = [group for _, group in sorted(by_inode.items(), key=lambda kv: kv[1][0].name)]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:   # the bake is single-threaded per room
        for name, ok, text in pool.map(pack_group, groups):
            print(('' if ok else 'FAILED ') + f'{name}: {text}', flush=True)
            report.append((name, ok))
    packed = sum(p.stat().st_size for p in {Path(os.path.realpath(p)) for p in root.glob("Stage*/room*.r1m")})
    lib_size = sum(p.stat().st_size for p in library.glob('*.dds'))
    print(f'done: {sum(1 for _, ok in report if ok)}/{len(report)} meshes packed, packed rooms {packed / 1e9:.2f} GB, '
          f'library {lib_size / 1e9:.2f} GB, {time.time() - started:.0f} s')
    return 0 if all(ok for _, ok in report) else 1


if __name__ == '__main__':
    raise SystemExit(main())
