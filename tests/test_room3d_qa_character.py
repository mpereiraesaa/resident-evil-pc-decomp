"""qa_playtest --character: Jill walks her own variant mesh."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import qa_playtest  # noqa: E402


class WalkMeshTests(unittest.TestCase):
    def test_jill_takes_her_variant_and_chris_the_plan_mesh(self):
        with tempfile.TemporaryDirectory() as tmp:
            mods = Path(tmp)
            (mods / "Stage1").mkdir()
            plan = {"stage": 1, "name": "room1080", "mesh": Path(tmp) / "built/room1080/room1080.obj"}
            self.assertEqual(qa_playtest.walk_mesh(plan, "chris", mods), plan["mesh"])
            self.assertEqual(qa_playtest.walk_mesh(plan, "jill", mods), plan["mesh"])   # no variant: the plan's
            (mods / "Stage1/room1081.obj").write_text("o x\n")
            self.assertEqual(qa_playtest.walk_mesh(plan, "jill", mods), mods / "Stage1/room1081.obj")
            self.assertEqual(qa_playtest.walk_mesh(plan, "chris", mods), plan["mesh"])


if __name__ == "__main__":
    unittest.main()
