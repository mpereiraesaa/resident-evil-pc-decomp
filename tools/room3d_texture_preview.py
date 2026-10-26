"""Write small source-keyed RGBA previews beside Room3D PNG materials.

The game checks the encoded PNG's XXH32 key before using a companion. Full
resolution PNGs remain authoritative and stream normally after room entry.
"""

from __future__ import annotations

import os
import struct
import tempfile
import ctypes
import ctypes.util
from pathlib import Path

import numpy as np
from PIL import Image


_MASK = 0xFFFFFFFF
_P1, _P2, _P3, _P4, _P5 = 0x9E3779B1, 0x85EBCA77, 0xC2B2AE3D, 0x27D4EB2F, 0x165667B1
_HEADER = struct.Struct("<9I")
_MAGIC = 0x50523152

try:
    _xxhash_library = ctypes.util.find_library("xxhash")
    _XXH32_NATIVE = ctypes.CDLL(_xxhash_library).XXH32 if _xxhash_library else None
    if _XXH32_NATIVE is not None:
        _XXH32_NATIVE.argtypes = (ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32)
        _XXH32_NATIVE.restype = ctypes.c_uint32
except (OSError, AttributeError):
    _XXH32_NATIVE = None


def _rol(value: int, bits: int) -> int:
    return ((value << bits) | (value >> (32 - bits))) & _MASK


def _round(acc: int, value: int) -> int:
    return (_rol((acc + value * _P2) & _MASK, 13) * _P1) & _MASK


def xxh32(data: bytes, seed: int = 0) -> int:
    """The two source keys used by src/system/TextureCache.cpp."""
    if _XXH32_NATIVE is not None:
        return int(_XXH32_NATIVE(data, len(data), seed))
    size = len(data)
    view = memoryview(data)
    pos = 0
    if size >= 16:
        v1, v2, v3, v4 = (seed + _P1 + _P2) & _MASK, (seed + _P2) & _MASK, seed & _MASK, (seed - _P1) & _MASK
        while pos <= size - 16:
            v1 = _round(v1, struct.unpack_from("<I", view, pos)[0])
            v2 = _round(v2, struct.unpack_from("<I", view, pos + 4)[0])
            v3 = _round(v3, struct.unpack_from("<I", view, pos + 8)[0])
            v4 = _round(v4, struct.unpack_from("<I", view, pos + 12)[0])
            pos += 16
        result = (_rol(v1, 1) + _rol(v2, 7) + _rol(v3, 12) + _rol(v4, 18)) & _MASK
    else:
        result = (seed + _P5) & _MASK
    result = (result + size) & _MASK
    while pos <= size - 4:
        result = (_rol((result + struct.unpack_from("<I", view, pos)[0] * _P3) & _MASK, 17) * _P4) & _MASK
        pos += 4
    while pos < size:
        result = (_rol((result + view[pos] * _P5) & _MASK, 11) * _P1) & _MASK
        pos += 1
    result ^= result >> 15
    result = (result * _P2) & _MASK
    result ^= result >> 13
    result = (result * _P3) & _MASK
    return (result ^ (result >> 16)) & _MASK


def _halve(pixels: np.ndarray) -> np.ndarray:
    height, width, _ = pixels.shape
    w, h = max(1, width // 2), max(1, height // 2)
    if width > 1 and height > 1:
        # Strided views keep a 4K source bounded to one 16-bit accumulator.
        # The +2/4 rule is byte-identical to the runtime's mip reducer.
        total = pixels[: 2 * h : 2, : 2 * w : 2].astype(np.uint16)
        total += pixels[: 2 * h : 2, 1 : 2 * w : 2]
        total += pixels[1 : 2 * h : 2, : 2 * w : 2]
        total += pixels[1 : 2 * h : 2, 1 : 2 * w : 2]
        return ((total + 2) // 4).astype(np.uint8)
    x0 = np.arange(w) * (2 if width > 1 else 0)
    y0 = np.arange(h) * (2 if height > 1 else 0)
    x1, y1 = np.minimum(x0 + 1, width - 1), np.minimum(y0 + 1, height - 1)
    return ((pixels[np.ix_(y0, x0)].astype(np.uint16)
             + pixels[np.ix_(y0, x1)].astype(np.uint16)
             + pixels[np.ix_(y1, x0)].astype(np.uint16)
             + pixels[np.ix_(y1, x1)].astype(np.uint16) + 2) // 4).astype(np.uint8)


def write_preview_companion(png: Path) -> Path | None:
    """Return a valid .r1p path, or None for a 512px-or-smaller material."""
    png = Path(png)
    with Image.open(png) as source:
        if source.width <= 512 and source.height <= 512:
            return None
    encoded = png.read_bytes()
    key = (xxh32(encoded), xxh32(encoded, 0x9E3779B9), len(encoded))
    target = Path(str(png) + ".r1p")
    if target.exists():
        existing = target.read_bytes()
        if len(existing) >= _HEADER.size:
            h = _HEADER.unpack_from(existing)
            if (h[:5] == (_MAGIC, 1, *key) and 0 < h[5] <= 512 and 0 < h[6] <= 512
                    and h[7] == h[5] * h[6] * 4 == len(existing) - _HEADER.size
                    and xxh32(existing[_HEADER.size:]) == h[8]):
                return target
    with Image.open(png) as source:
        image = source.copy()
    if image.mode == "RGB":
        # Pillow's native RGB box reducer uses the same rounded average as
        # the runtime. Crop odd tail pixels first to match its floor-sized mip.
        while image.width > 512 or image.height > 512:
            if image.width > 1 and image.height > 1:
                width, height = image.width // 2, image.height // 2
                image = image.crop((0, 0, 2 * width, 2 * height)).reduce(2)
            else:
                image = Image.fromarray(_halve(np.asarray(image.convert("RGBA"))), "RGBA")
        width, height = image.size
        rgba = image.convert("RGBA").tobytes()
    else:
        pixels = np.asarray(image.convert("RGBA"))
        while pixels.shape[0] > 512 or pixels.shape[1] > 512:
            pixels = _halve(pixels)
        height, width, _ = pixels.shape
        rgba = pixels.tobytes()
    header = _HEADER.pack(_MAGIC, 1, *key, width, height, len(rgba), xxh32(rgba))
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=target.name + ".tmp-", delete=False) as file:
        temporary = Path(file.name)
        file.write(header)
        file.write(rgba)
    os.replace(temporary, target)
    return target


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("png", type=Path, nargs="+")
    args = parser.parse_args()
    for path in args.png:
        print(write_preview_companion(path) or f"{path}: small; no companion needed")
