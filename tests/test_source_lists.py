"""Every shared translation unit is built by both Game.vcxproj and CMakeLists.txt."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Each platform has its own backends; Windows alone uses these from src/system.
WINDOWS_ONLY = {f'src/system/{name}.cpp' for name in
                ('Cleanup', 'CrashLog', 'DisplayConfig', 'Installation', 'SystemChecks')}


def shared(paths):
    return {p for p in paths if p.startswith('src/') and not p.startswith(('src/platform/', 'src/marni/'))}


class SourceLists(unittest.TestCase):
    def test_windows_and_linux_build_the_same_shared_files(self):
        windows = shared(p.replace('\\', '/') for p in
                         re.findall(r'<ClCompile Include="([^"]+)"', (ROOT / 'Game.vcxproj').read_text()))
        linux = shared(re.findall(r'src/[\w/]+\.cpp', (ROOT / 'CMakeLists.txt').read_text()))
        self.assertGreater(len(linux), 80)
        self.assertEqual(windows - WINDOWS_ONLY, linux)


if __name__ == '__main__':
    unittest.main()
