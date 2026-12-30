#!/usr/bin/env python3
"""The room pictures' one format: WebP at quality 95, longest side 2048.

The game gets materials at 1024 and art at 2048 (tools/room3d_pack.py), so a
larger or lossless master only costs disk. Room tools open a picture by name
with `load`, new ones are written with `save`; a script may still drop a PNG in
the folder: it is used at once, before the WebP of that name, and the next
`room.py install` converts it.

    texture_library.py tidy            convert every other picture in the library
    texture_library.py add FILE ...    copy pictures into the library

The library is assets/room3d-textures; RE1_TEXTURE_LIBRARY names another.
"""
import os
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SIDE = 2048
QUALITY = 95
RAW = (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".bmp")


def texture_library(start=Path(__file__).resolve(), environ=os.environ):
    """`RE1_TEXTURE_LIBRARY` if set, else the nearest assets/room3d-textures
    above the tools (any checkout or worktree), else the old build/texgen/library."""
    if environ.get("RE1_TEXTURE_LIBRARY"):
        return Path(environ["RE1_TEXTURE_LIBRARY"])
    for parent in start.parents:
        if (parent / "assets" / "room3d-textures").is_dir():
            return parent / "assets" / "room3d-textures"
    return start.parents[3] / "texgen" / "library"


def find(name, library):
    """The picture's file, or None. A PNG is newer work than the WebP; a few
    project-owned pictures are in git instead."""
    for path in (library / f"{name}.png", library / f"{name}.webp", ROOT / "room3d/textures" / f"{name}.png"):
        if path.exists():
            return path
    return None


def picture_mode(name):
    """Leaf cards (`foliage-...`, tools/foliage_cards.py) are cut out by their
    alpha; every other picture is opaque."""
    return "RGBA" if name.startswith("foliage-") else "RGB"


def load(name, library):
    path = find(name, library)
    if path is None:
        raise ValueError(f"no picture {name} in {library}")
    with Image.open(path) as image:
        return image.convert(picture_mode(name))


def save(image, name, library):
    """Write a picture in the library's format, replacing whole files only."""
    image = image.convert(picture_mode(name))
    if max(image.size) > SIDE:
        scale = SIDE / max(image.size)
        image = image.resize([max(1, round(side * scale)) for side in image.size], Image.LANCZOS)
    path = Path(library) / f"{name}.webp"
    temporary = path.with_name(f".{name}.{os.getpid()}.tmp")
    try:
        image.save(temporary, "WEBP", quality=QUALITY, method=6, exact=True)
        with Image.open(temporary) as check:         # the source may be deleted next
            check.load()
            if check.size != image.size:
                raise ValueError(f"{name} did not encode")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _convert(job):
    source, library, delete = job
    limit, Image.MAX_IMAGE_PIXELS = Image.MAX_IMAGE_PIXELS, None      # our own masters, up to 8192 a side
    try:
        with Image.open(source) as image:
            save(image, source.stem, library)
    finally:
        Image.MAX_IMAGE_PIXELS = limit
    if delete:
        source.unlink()
    return source.stem


def convert(sources, library, delete=False, workers=4):
    from concurrent.futures import ProcessPoolExecutor
    jobs = [(Path(source), Path(library), delete) for source in sources]
    if len(jobs) < 4:
        return [_convert(job) for job in jobs]
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(_convert, jobs))


def tidy(library=None):
    """Convert what scripts left in the library in another format."""
    library = Path(library or texture_library())
    return convert(sorted(p for p in library.glob("*") if p.suffix.lower() in RAW), library, delete=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["tidy"]:
        print(f"{len(tidy())} pictures converted")
    elif sys.argv[1:2] == ["add"] and len(sys.argv) > 2:
        print("added", *convert(sys.argv[2:], texture_library()))
    else:
        raise SystemExit(__doc__)
