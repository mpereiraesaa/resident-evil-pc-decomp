"""Native 32-bit CPU checks for opt-in room-object visual identity and fallback."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import hashlib

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform == 'linux' and shutil.which('g++'), '32-bit Linux C++ harness')
class RoomObjectMeshRuntimeTests(unittest.TestCase):
    def test_exact_source_and_live_record_ticket_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / 'source-test'
            subprocess.run(['g++', '-m32', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror',
                            str(ROOT / 'tests/room_object_mesh_source_test.cpp'),
                            str(ROOT / 'src/game/RoomObjectMeshSource.cpp'), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True, timeout=30)
            for stage in (0, 5):
                for variant in (0, 1):
                    source = ROOT / f'assets/USA/Stage{stage+1}/ROOM{stage+1}0D{variant}.RDT'
                    if not source.is_file():
                        continue
                    result = subprocess.run([str(exe), str(source), str(stage), str(variant)],
                                            check=True, timeout=30, capture_output=True, text=True)
                    digest = hashlib.sha256(source.read_bytes()).hexdigest()
                    expected = f's{stage:02x}_f{stage:02x}_r0d_v{variant}_o00_p00_t00004444_i000291f4_{digest}'
                    self.assertIn('source-key ' + expected, result.stdout)

    def test_actual_transactional_loader_failure_and_default_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / 'replacement-test'
            subprocess.run(['g++', '-m32', '-std=c++17', '-O2', '-ffunction-sections', '-fdata-sections',
                            '-Wl,--gc-sections', '-Wno-attributes',
                            str(ROOT / 'tests/room_object_mesh_replacement_test.cpp'),
                            str(ROOT / 'src/game/RoomObjectMeshSource.cpp'), '-o', str(exe)], check=True)
            subprocess.run([str(exe), directory], check=True, timeout=30)

    def test_original_tiger_store_and_replacement_preserve_viewport_material_bytes(self):
        sources = [ROOT / f'assets/USA/Stage{stage}/ROOM{stage}0D{variant}.RDT'
                   for stage in (1, 6) for variant in (0, 1)]
        if not all(path.is_file() for path in sources):
            self.skipTest('private original tiger/return RDTs required')
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / 'store-test'
            subprocess.run(['g++', '-m32', '-std=c++17', '-O2', '-ffunction-sections', '-fdata-sections',
                            '-Wl,--gc-sections', '-Wno-attributes', '-I'+str(ROOT / 'src'),
                            str(ROOT / 'tests/room_object_mesh_store_test.cpp'),
                            str(ROOT / 'src/marni/Marni3DObject.cpp'),
                            str(ROOT / 'src/game/RoomObjectMeshSource.cpp'), '-o', str(exe)], check=True)
            for source in sources:
                with self.subTest(rdt=source.name):
                    stage, variant = int(source.name[4])-1, int(source.stem[-1])
                    subprocess.run([str(exe), str(source), directory, str(stage), str(variant)], check=True, timeout=30)


if __name__ == '__main__':
    unittest.main()
