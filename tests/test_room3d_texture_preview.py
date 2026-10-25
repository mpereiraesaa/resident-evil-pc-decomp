"""Cold Room3D preview companions survive source changes and room install."""

import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from room3d_readings_batch import install  # noqa: E402
from room3d_texture_preview import write_preview_companion, xxh32  # noqa: E402


class TexturePreviewTests(unittest.TestCase):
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
