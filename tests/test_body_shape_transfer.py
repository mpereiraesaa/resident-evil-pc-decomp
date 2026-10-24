"""tools/body_shape_transfer.py on synthetic bodies (no game assets), and the
per-character face table of tools/sculpt_chris.py."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import body_shape_transfer as bt  # noqa: E402
import sculpt_chris as sc  # noqa: E402


def cylinder(radius, height, rings=140, segments=48):
    """A closed-ish tube (hd frame, y up) as vertices and triangles."""
    V, F = [], []
    for i in range(rings + 1):
        y = height * i / rings
        for k in range(segments):
            a = 2 * np.pi * k / segments
            V.append((radius * np.cos(a), y, radius * np.sin(a)))
    for i in range(rings):
        for k in range(segments):
            a, b = i * segments + k, i * segments + (k + 1) % segments
            c, d = a + segments, b + segments
            F += [(a, b, c), (b, d, c)]
    return np.array(V, float), np.array(F)


class ShapeTransfer(unittest.TestCase):
    def setUp(self):
        # the original: a 2800-unit figure, radius 200, hips at 1600
        V, F = cylinder(200.0, 2800.0)
        J = np.zeros((len(V), 4), np.int64)
        W = np.zeros((len(V), 4))
        W[:, 0] = 1
        # a few vertices belong to an arm
        self.arm = np.flatnonzero((np.abs(V[:, 1] - 2100) < 25) & (V[:, 0] > 150))
        J[self.arm, 0] = 9
        N = V * np.array([1.0, 0.0, 1.0])
        N /= np.linalg.norm(N, axis=1, keepdims=True)
        body = dict(name="body", V=sc.hd_to_psx(V), F=F, N=sc.hd_to_psx(N), J=J, W=W)
        bindT = np.zeros((15, 3))
        bindT[bt.HIP_JOINT] = sc.hd_to_psx(np.array([120.0, 1600.0, 0.0]))
        self.gr = dict(meshes=[body], bindT=bindT)
        self.V = V
        # the reference: a 1.75 m figure, radius 0.12 m, a bust 3 cm forward
        # at 1.21-1.33 m, hips at 1.0 m, shoulders at 1.42 m
        rV, rF = cylinder(0.12, 1.75, rings=350, segments=96)
        bust = (rV[:, 1] > 1.21) & (rV[:, 1] < 1.33) & (rV[:, 2] > 0.06)
        rV[bust, 2] += 0.03
        self.ref = sc.surface_samples(rV[rF], n=200000, seed=3)

    def shaped(self):
        out = bt.transfer(self.gr, self.ref, 1.75, 1.0, 1.42, strength=1.0, log={})
        return sc.psx_to_hd(out["meshes"][0]["V"])

    def test_bust_comes_forward_and_heights_stay(self):
        S = self.shaped()
        np.testing.assert_allclose(S[:, 1], self.V[:, 1], atol=1e-6)
        # the original's bust height: 1.27 m on the reference -> 1600 + 0.27 * 1600
        front = (np.abs(self.V[:, 1] - 2032) < 15) & (self.V[:, 2] > 190)
        self.assertGreater((S[front, 2] - self.V[front, 2]).mean(), 28.0)   # most of the 48-unit bust
        side = (np.abs(self.V[:, 1] - 2032) < 15) & (np.abs(self.V[:, 2]) < 20) & (self.V[:, 0] < -190)
        self.assertLess(np.abs(S[side] - self.V[side]).max(), 25.0)

    def test_extra_fullness_adds_to_the_bust_only_at_the_front(self):
        base = self.shaped()
        out = bt.transfer(self.gr, self.ref, 1.75, 1.0, 1.42, strength=1.0, log={}, bust=0.12)
        S = sc.psx_to_hd(out["meshes"][0]["V"])
        front = (np.abs(self.V[:, 1] - 2032) < 15) & (self.V[:, 2] > 190)
        back = (np.abs(self.V[:, 1] - 2032) < 15) & (self.V[:, 2] < -190)
        self.assertGreater((S[front, 2] - base[front, 2]).mean(), 10.0)
        self.assertLess(np.abs(S[back] - base[back]).max(), 3.0)
        # two lobes: the mid-line stays behind the lobe centres
        mid = front & (np.abs(self.V[:, 0]) < 8)
        lobe = front & (np.abs(np.abs(self.V[:, 0]) - 60) < 15)
        self.assertGreater((S[lobe, 2] - base[lobe, 2]).mean(), (S[mid, 2] - base[mid, 2]).mean() + 5)

    def test_buttocks_lobes_go_back_with_a_fold_under_them(self):
        base = self.shaped()
        out = bt.transfer(self.gr, self.ref, 1.75, 1.0, 1.42, strength=1.0, log={}, buttocks=0.15)
        S = sc.psx_to_hd(out["meshes"][0]["V"])
        back = self.V[:, 2] < -150
        at = lambda y: back & (np.abs(self.V[:, 1] - y) < 15) & (np.abs(np.abs(self.V[:, 0]) - 100) < 30)
        push = lambda y: (base[at(y), 2] - S[at(y), 2]).mean()
        peak, fold, waist = push(1600 - 0.10 * 1600), push(1600 - 0.20 * 1600), push(1600 + 0.12 * 1600)
        self.assertGreater(peak, 25.0)          # backwards, up to ~5 cm at 0.15
        self.assertLess(fold, 0.25 * peak)      # turned under by the fold
        self.assertLess(waist, 0.25 * peak)

    def test_outside_the_region_and_the_arms_stay(self):
        S = self.shaped()
        knee = self.V[:, 1] < 1000        # below the lower buttocks
        np.testing.assert_allclose(S[knee], self.V[knee], atol=1e-6)
        neck = self.V[:, 1] > 2400        # above the underarm
        np.testing.assert_allclose(S[neck], self.V[neck], atol=1e-6)
        np.testing.assert_allclose(S[self.arm], self.V[self.arm], atol=8.0)

    def test_reference_skeleton_needs_hips_and_shoulders(self):
        # skeleton heights come from the glb; the region uses them directly
        out = {}
        bt.transfer(self.gr, self.ref, 1.75, 1.0, 1.42, log=out)
        self.assertAlmostEqual(out["region"][0], 0.8)
        self.assertAlmostEqual(out["region"][1], 1.345)
        self.assertAlmostEqual(out["scale"], 1600.0, delta=2.0)


class FaceTable(unittest.TestCase):
    def test_every_character_has_all_landmarks_on_its_page(self):
        names = {"eyeR", "eyeL", "nose", "mouthR", "mouthL", "mouth", "chin", "ear"}
        for stem, ch in sc.CHARACTERS.items():
            self.assertEqual(set(ch["texels"]), names, stem)
            for x, y in ch["texels"].values():
                self.assertTrue(0 <= x < 512 and 0 <= y < 1024, stem)   # the head's half of row 0
            e = ch["texels"]
            self.assertLess(e["eyeR"][0], e["eyeL"][0], stem)          # character's right is image left
            self.assertLess(e["eyeR"][1], e["nose"][1], stem)
            self.assertLess(e["nose"][1], e["mouth"][1], stem)
            self.assertLess(e["mouth"][1], e["chin"][1], stem)
            self.assertIn("reference", ch)

    def test_story_and_player_copies_share_the_main_entries(self):
        self.assertIs(sc.CHARACTERS["em1021"], sc.CHARACTERS["char11"])
        self.assertIs(sc.CHARACTERS["char13"], sc.CHARACTERS["em1023"])
        self.assertFalse(sc.CHARACTERS["em1020"]["hands"])
        with self.assertRaises(SystemExit):
            sc.use_character("em1000")

    def test_nearest_texel_snaps_across_a_seam(self):
        tris = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], float)
        uv = np.array([[[0, 0], [10 / sc.PAGE, 0], [0, 10 / sc.PAGE]]])
        self.assertEqual(sc.texel_to_surface(tris, uv, (8, 8)), [])
        p = sc.nearest_texel_surface(tris, uv, (8, 8))
        np.testing.assert_allclose(p, [0.5, 0.5, 0], atol=1e-6)
        with self.assertRaises(SystemExit):
            sc.nearest_texel_surface(tris, uv, (200, 200))



class Cast(unittest.TestCase):
    def test_every_face_model_has_its_landmarks_and_reference(self):
        import remaster_characters as rc
        stems = [rc.stem_of(n) for n in rc.CAST]
        self.assertEqual(len(stems), len(set(stems)))
        for name, (emd, view, ref, materials, shape) in rc.CAST.items():
            if ref:
                self.assertIn(rc.stem_of(name), sc.CHARACTERS, name)
                self.assertEqual(sc.CHARACTERS[rc.stem_of(name)]["reference"], ref, name)
            self.assertEqual(materials is None, shape is None, name)


if __name__ == "__main__":
    unittest.main()
