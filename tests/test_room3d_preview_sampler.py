"""The offline preview must use the room material's texture address mode."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from room3d_preview import render  # noqa: E402


class PreviewSamplerTest(unittest.TestCase):
    def test_repeating_uv_uses_wrapped_texel(self):
        camera = {"index": 0, "origin": [0, 0, 0],
                  "target": [0, 0, 1000], "fov": 160, "roll": 0}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            texels = np.array([[[255, 0, 0], [0, 255, 0]],
                               [[0, 0, 255], [255, 255, 0]]], dtype=np.uint8)
            Image.fromarray(texels).save(root / "tile.png")
            mesh = root / "test.obj"
            mesh.write_text("mtllib test.mtl\n"
                            "v -1000 -1000 1000\nv 1000 -1000 1000\n"
                            "v 0 1000 1000\nvt 1.25 0.25\n"
                            "usemtl tile\nf 1/1 2/1 3/1\n")
            for mode, expected in (("linear_wrap", (0, 0, 255)),
                                   ("linear", (255, 255, 0))):
                (root / "test.mtl").write_text(
                    f"newmtl tile\nKd 1 1 1\nre1_sampler {mode}\nmap_Kd tile.png\n"
                )
                image, visible = render(mesh, camera, width=32, height=32)
                self.assertTrue(visible[16, 16])
                self.assertEqual(tuple(np.asarray(image)[16, 16]), expected)


if __name__ == "__main__":
    unittest.main()
