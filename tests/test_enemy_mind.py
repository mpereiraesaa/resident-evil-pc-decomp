"""Compiles and runs the C++ checks of the enemy AI and of the hit reactions."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class EnemyMindTests(unittest.TestCase):
    parallel_tests = True

    def run_cpp(self, name, *sources):
        if not shutil.which("g++"):
            self.skipTest("g++ unavailable")
        with tempfile.TemporaryDirectory(prefix="re1-enemy-") as folder:
            program = Path(folder) / name
            built = subprocess.run(
                ["g++", "-m32", "-std=c++17", "-O2", "-ffunction-sections", "-fdata-sections", "-Isrc",
                 f"tests/{name}.cpp", *sources, "-Wl,--gc-sections", "-o", str(program)],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr[-3000:])
            ran = subprocess.run([str(program)], cwd=ROOT, capture_output=True, text=True, timeout=60)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_senses_ways_turns_and_fairness(self):
        self.run_cpp("enemy_mind_test")

    def test_zombies_dogs_and_hunters(self):
        self.run_cpp("enemy_kinds_test", "src/game/EnemyNav.cpp", "src/game/EnemyMind.cpp",
                     *(f"src/game/entities/{kind}Mind.cpp" for kind in ("Zombie", "Dog", "Hunter")))

    def test_hit_reactions(self):
        self.run_cpp("hit_reaction_test")


if __name__ == "__main__":
    unittest.main()
