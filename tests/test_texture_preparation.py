"""Runtime-sized texture preparation preserves pixels when cache I/O fails."""
import pathlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def png(width, height):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            rows.extend(((x * 17 + y * 29) % 256, (x ^ y) % 256, (x * y) % 256, (x + y * 13) % 256))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


@unittest.skipUnless(sys.platform == 'linux' and shutil.which('g++'), '32-bit Linux C++ harness')
class TexturePreparationTests(unittest.TestCase):
    def test_pixels_and_cache_publication_survive_all_cache_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            binary = root / 'prepare-test'
            sources = ['tests/texture_prepare_test.cpp', 'src/system/PngImage.cpp',
                       'src/system/TextureCache.cpp', 'src/system/TextureLz4.cpp']
            subprocess.run(['g++', '-m32', '-std=c++17', '-O2', *[str(ROOT / p) for p in sources],
                            '-o', str(binary)], check=True)
            for width, height in [(1, 1), (1, 137), (137, 1), (3, 1), (67, 39), (1031, 769)]:
                with self.subTest(size=(width, height)):
                    source = root / f'{width}x{height}.png'
                    source.write_bytes(png(width, height))
                    subprocess.run([str(binary), str(source), str(root)], check=True, timeout=30)
                    subprocess.run([str(binary), str(source), str(root), 'disabled'], check=True,
                                   timeout=30, env=dict(os.environ, RE1_TEXTURE_CACHE_MB='0'))

    def test_cache_budget_eviction_on_preparation_workers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory); binary = root / 'budget-test'
            subprocess.run(['g++', '-m32', '-std=c++17', '-O2', '-pthread',
                            str(ROOT / 'tests/cache_budget_test.cpp'), '-o', str(binary)], check=True)
            subprocess.run([str(binary), str(root)], check=True, timeout=30,
                           env=dict(os.environ, RE1_TEXTURE_CACHE_MB='1', RE1_LIGHTING_CACHE_MB='1024'))
            publisher = root / 'publisher-test'
            sources = ['tests/texture_cache_test.cpp', 'src/system/PngImage.cpp',
                       'src/system/TextureCache.cpp', 'src/system/TextureLz4.cpp']
            subprocess.run(['g++', '-m32', '-std=c++17', '-O2', '-pthread',
                            *[str(ROOT / p) for p in sources], '-o', str(publisher)], check=True)
            subprocess.run([str(publisher), str(root), 'budget'], check=True, timeout=30,
                           env=dict(os.environ, RE1_TEXTURE_CACHE_MB='1'))


if __name__ == '__main__':
    unittest.main()
