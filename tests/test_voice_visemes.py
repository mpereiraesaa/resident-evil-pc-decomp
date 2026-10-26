"""tools/voice_visemes.py: words with timings become mouth shapes over
time (a small stand-in dictionary; no game data)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import voice_visemes as vv  # noqa: E402

CMU = {"boo": [["B", "UW1"]], "see": [["S", "IY1"]], "what": [["W", "AH1", "T"]]}


class Phones(unittest.TestCase):
    def test_dictionary_words_lose_their_stress_marks(self):
        self.assertEqual(vv.phones_of("Boo!", CMU), ["B", "UW"])

    def test_unknown_words_are_spelled_out(self):
        self.assertEqual(vv.phones_of("mama", CMU), ["M", "AE", "M", "AE"])
        self.assertEqual(vv.phones_of("...", CMU), [])


class Shapes(unittest.TestCase):
    def test_vowels_take_twice_a_consonants_time(self):
        out = vv.word_shapes(1.0, 1.3, ["B", "UW"])
        self.assertEqual([s for _, s in out], ["MBP", "U"])
        self.assertAlmostEqual(out[1][0], 1.1)                 # the "b" takes a third

    def test_a_clip_rests_between_words_and_merges_repeats(self):
        clip = {"segments": [{"words": [[0.2, 0.5, "boo", 120], [0.55, 0.8, "boo", 120],
                                        [1.5, 1.8, "see", 120]]}]}
        track = vv.clip_track(clip, CMU)
        shapes = [s for _, s in track]
        self.assertEqual(shapes[0], "X")
        self.assertEqual(shapes[-1], "X")
        self.assertIn("X", shapes[1:-1])                          # the 0.7 s pause rests
        self.assertTrue(all(a != b for a, b in zip(shapes, shapes[1:])))   # no repeats
        times = [t for t, _ in track]
        self.assertEqual(times, sorted(times))
        self.assertEqual(shapes[shapes.index("S")], "S")          # "see": teeth, then spread
        self.assertEqual(shapes[shapes.index("S") + 1], "E")


if __name__ == "__main__":
    unittest.main()
