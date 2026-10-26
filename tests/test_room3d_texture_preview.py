"""Cold Room3D preview companions survive source changes and room install."""

import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import room3d_texture_preview as preview  # noqa: E402
from room3d_readings_batch import install  # noqa: E402
from room3d_texture_preview import _halve, write_preview_companion, xxh32  # noqa: E402


class TexturePreviewTests(unittest.TestCase):
    def test_native_hash_matches_portable_reference(self):
        for length in (0, 1, 15, 16, 31, 64, 257):
            data = bytes((i * 37) % 256 for i in range(length))
            for seed in (0, 0x9E3779B9):
                native = preview.xxh32(data, seed)
                with patch.object(preview, "_XXH32_NATIVE", None):
                    portable = preview.xxh32(data, seed)
                self.assertEqual(native, portable)

    def test_rgb_fast_path_matches_runtime_mips(self):
        with tempfile.TemporaryDirectory() as directory:
            picture = Path(directory) / "odd.png"
            pixels = np.random.default_rng(19).integers(0, 256, (1023, 1025, 3), dtype=np.uint8)
            Image.fromarray(pixels).save(picture)
            companion = write_preview_companion(picture)
            reference = np.asarray(Image.open(picture).convert("RGBA"))
            while reference.shape[0] > 512 or reference.shape[1] > 512:
                reference = _halve(reference)
            data = companion.read_bytes()
            self.assertEqual(data[36:], reference.tobytes())

    def test_fast_reduction_matches_pixel_box_rule(self):
        for height, width in ((1, 9), (9, 1), (5, 7), (8, 10), (16, 16)):
            source = np.arange(height * width * 4, dtype=np.uint8).reshape(height, width, 4)
            h, w = max(1, height // 2), max(1, width // 2)
            expected = np.empty((h, w, 4), dtype=np.uint8)
            for y in range(h):
                for x in range(w):
                    y0, x0 = min(2 * y, height - 1), min(2 * x, width - 1)
                    y1, x1 = min(y0 + 1, height - 1), min(x0 + 1, width - 1)
                    expected[y, x] = ((source[y0, x0].astype(np.uint16)
                                       + source[y0, x1] + source[y1, x0] + source[y1, x1] + 2) // 4)
            np.testing.assert_array_equal(_halve(source), expected)

    def test_keyed_preview_and_install(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            built = root / "built"
            built.mkdir()
            picture = built / "wall.png"
            pixels = np.zeros((1024, 1024, 3), dtype=np.uint8)
            pixels[:, :, 0] = 80
            pixels[:, :, 1] = np.arange(1024, dtype=np.uint8)[None, :]
            Image.fromarray(pixels).save(picture)
            companion = write_preview_companion(picture)
            self.assertIsNotNone(companion)
            encoded = picture.read_bytes()
            data = companion.read_bytes()
            header = struct.unpack_from("<9I", data)
            self.assertEqual(header[:5], (0x50523152, 1, xxh32(encoded),
                                          xxh32(encoded, 0x9E3779B9), len(encoded)))
            self.assertEqual(header[5:8], (512, 512, 512 * 512 * 4))
            self.assertEqual(xxh32(data[36:]), header[8])
            self.assertEqual(data, write_preview_companion(picture).read_bytes())

            pixels[:, :, 0] = 160
            Image.fromarray(pixels).save(picture)
            write_preview_companion(picture)
            self.assertNotEqual(companion.read_bytes(), data)

            (built / "room1040.obj").write_text("mtllib room1040.mtl\n")
            (built / "room1040.mtl").write_text("newmtl wall\nmap_Kd wall.png\n")
            (built / "room1040.cameras").write_text("")
            install(built, "room1040", root / "mods", 1)
            mod = root / "mods" / "Stage1"
            self.assertEqual((mod / "room1040-wall.png.r1p").read_bytes(), companion.read_bytes())
            self.assertEqual((mod / "room1040-wall.png").read_bytes(), picture.read_bytes())


if __name__ == "__main__":
    unittest.main()
