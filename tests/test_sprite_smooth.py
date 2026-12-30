"""The enlarged effect sheets: filter weights, clean edges, symmetry."""
import pathlib, shutil, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]

@unittest.skipUnless(sys.platform == 'linux' and shutil.which('g++'), '32-bit Linux C++ regression harness')
class SpriteSmoothTests(unittest.TestCase):
    def test_enlarge(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = pathlib.Path(directory) / 'sprite-smooth'
            subprocess.run(['g++', '-m32', '-std=c++17', '-O2', str(ROOT / 'tests/test_sprite_smooth.cpp'),
                            '-o', str(binary)], check=True)
            subprocess.run([str(binary)], check=True, timeout=30)

if __name__ == '__main__':
    unittest.main()
