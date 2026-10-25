#!/usr/bin/env python3
"""Add keyed previews for materials already installed in a Room3D mod tree."""

import argparse
import filecmp
import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from PIL import Image

from room3d_texture_preview import write_preview_companion


def material_maps(mods: Path) -> list[Path]:
    maps = set()
    for material in sorted(mods.glob("Stage*/*.mtl")):
        for line in material.read_text(errors="replace").splitlines():
            if not line.startswith("map_Kd "):
                continue
            name = line.split(maxsplit=1)[1]
            if Path(name).name != name or "\\" in name:
                raise ValueError(f"unsafe map in {material}: {name}")
            picture = material.parent / name
            if not picture.is_file():
                raise FileNotFoundError(picture)
            maps.add(picture)
    return sorted(maps)


def install(mods: Path) -> tuple[int, int, int]:
    source_companions: dict[bytes, Path] = {}
    installed = reused = bytes_written = 0
    for picture in material_maps(mods):
        with Image.open(picture) as image:
            if image.width <= 512 and image.height <= 512:
                continue
        digest = hashlib.sha256(picture.read_bytes()).digest()
        first = source_companions.get(digest)
        if first is None:
            companion = write_preview_companion(picture)
            assert companion is not None
            source_companions[digest] = companion
        else:
            companion = Path(str(picture) + ".r1p")
            if companion != first and not (companion.is_file() and filecmp.cmp(first, companion, shallow=False)):
                with tempfile.NamedTemporaryFile(dir=companion.parent, prefix=companion.name + ".tmp-", delete=False) as file:
                    temporary = Path(file.name)
                try:
                    shutil.copyfile(first, temporary)
                    os.replace(temporary, companion)
                finally:
                    temporary.unlink(missing_ok=True)
                reused += 1
        installed += 1
        bytes_written += companion.stat().st_size
    return installed, reused, bytes_written


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mods", type=Path, help="path containing Stage1, Stage2, ...")
    args = parser.parse_args()
    count, reused, size = install(args.mods)
    print(f"{count} material previews, {reused} copied from matching source images, {size / 1024**3:.2f} GiB")
