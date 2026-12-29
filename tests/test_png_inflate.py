"""Exercise Huffman lookahead across dynamic/fixed/stored deflate boundaries."""
import pathlib, random, shutil, subprocess, sys, tempfile, unittest, zlib
ROOT = pathlib.Path(__file__).resolve().parents[1]

@unittest.skipUnless(sys.platform == 'linux' and shutil.which('g++'), '32-bit Linux C++ regression harness')
class InflateTests(unittest.TestCase):
    def test_streams_and_output_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory); binary = root / 'inflate-test'
            subprocess.run(['g++', '-m32', '-std=c++17', '-O2', str(ROOT / 'tests/png_inflate_test.cpp'), '-o', str(binary)], check=True)
            rng = random.Random(1357911)
            payloads = [b'', b'A', b'\0' * 4097, b'abcd' * 20000,
                        bytes(range(256)) * 300, rng.randbytes(70000)]
            paths = []
            def case(data, encoded):
                path = root / f'{len(paths)}.zlib'; path.write_bytes(encoded)
                path.with_name(path.name + '.raw').write_bytes(data); paths.append(path)
            for data in payloads:
                for strategy in [zlib.Z_DEFAULT_STRATEGY, zlib.Z_FIXED, zlib.Z_HUFFMAN_ONLY, zlib.Z_RLE]:
                    for level in [0, 1, 6, 9]:
                        c = zlib.compressobj(level, zlib.DEFLATED, 15, 8, strategy)
                        case(data, c.compress(data) + c.flush())
                for strategy in [zlib.Z_DEFAULT_STRATEGY, zlib.Z_FIXED, zlib.Z_HUFFMAN_ONLY, zlib.Z_RLE]:
                    for boundary in [1, 257, len(data) // 2]:
                        c = zlib.compressobj(6, zlib.DEFLATED, 15, 8, strategy)
                        encoded = c.compress(data[:boundary]) + c.flush(zlib.Z_SYNC_FLUSH)
                        encoded += c.compress(data[boundary:]) + c.flush()
                        case(data, encoded)
            subprocess.run([str(binary), *map(str, paths)], check=True, timeout=30)

if __name__ == '__main__':
    unittest.main()
