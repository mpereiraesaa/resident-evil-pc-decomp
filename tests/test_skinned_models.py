"""Skinned character models: the shader cache matches its source, and the
.r1skin writer produces the exact layout SkinnedEntity.cpp validates."""
from pathlib import Path
from types import SimpleNamespace
import struct
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import proto_skinned_entity as p  # noqa: E402

EMD = next((q / "assets/USA/Enemy/Em1000.emd" for q in (ROOT, *ROOT.parents)
            if (q / "assets/USA/Enemy/Em1000.emd").exists()), ROOT / "assets/USA/Enemy/Em1000.emd")


class ShaderCache(unittest.TestCase):
    def test_skinned_vertex_shader_cache_matches_its_source(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools/build_skinned_model_shader.py"), "--verify"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class SkinFile(unittest.TestCase):
    def tetra(self):
        V = np.array([[0, 0, 0], [100, 0, 0], [0, 100, 0], [0, 0, 100]], float)
        F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        n = len(F)
        J = np.array([[0, 1, 0, 0]] * 4)
        W = np.array([[0.75, 0.25, 0, 0], [1, 0, 0, 0], [0.5, 0.5, 0, 0], [0, 1, 0, 0]], float)
        mesh = dict(name="body", V=V, F=F, N=p.vertex_normals(V, F), corner_uv=np.full((n, 3, 2), 0.25),
                    face_row=np.array([0, 0, 1, 1]), face_elem=np.zeros(n, int), face_part=np.array([0, 0, 1, 1]),
                    J=J, W=W)
        R = np.stack([np.eye(3), np.eye(3)])
        T = np.array([[0, -100, 0], [10, -200, 5]], float)
        return dict(meshes=[mesh], bindR=R, bindT=T), SimpleNamespace(joint_count=2, tmd=1000)

    def test_layout_counts_weights_and_winding(self):
        gr, emd = self.tetra()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.r1skin"
            info = p.write_r1skin(gr, emd, path)
            b = path.read_bytes()
        self.assertEqual(b[:8], b"R1SKIN01")
        joints, table, subs = struct.unpack_from("<III", b, 8)
        self.assertEqual((joints, table, subs), (2, 1012, 2))           # one submesh per clut row
        L0 = np.frombuffer(b, "<f4", 12, 20).reshape(3, 4)
        # bind -> joint-local engine coordinates: y flipped, joint origin to 0
        self.assertTrue(np.allclose(L0[:, :3], np.diag([1, -1, 1])))
        self.assertTrue(np.allclose(L0 @ [0, -100, 0, 1], 0))
        o = 20 + joints * 48
        tris = 0
        for _ in range(subs):
            part, elem, nv, nt = struct.unpack_from("<IIII", b, o)
            o += 16
            rec = np.frombuffer(b, np.uint8, nv * 52, o).reshape(nv, 52)
            o += nv * 52
            w = np.frombuffer(rec[:, 36:52].tobytes(), "<f4").reshape(nv, 4)
            self.assertTrue(np.allclose(w.sum(1), 1))
            self.assertTrue((rec[:, 32:36] < joints).all())
            idx = np.frombuffer(b, "<u2", nt * 3, o).reshape(nt, 3)
            o += nt * 6
            self.assertTrue((idx < nv).all())
            tris += nt
        self.assertEqual(o, len(b))
        self.assertEqual(tris, 4)
        self.assertEqual(sum(s["triangles"] for s in info["submeshes"]), 4)

    def test_virtual_jaw_writes_version_2_with_an_opening_axis(self):
        gr, emd = self.tetra()
        gr["meshes"][0]["J"][:, 1] = 2                          # second influence: the jaw
        # a jaw on joint 1 (origin at PSX (10, -200, 5)); the chin is 50 in front
        # of the hinge (PSX +z) and must move down (PSX +y) for a positive angle
        pivot, chin = np.array([10.0, -210.0, 5.0]), np.array([10.0, -210.0, 55.0])
        for axis in ([1.0, 0, 0], [-1.0, 0, 0]):
            gr["virtual"] = [dict(parent=1, kind=1, pivot=pivot, axis=np.array(axis), probe=chin)]
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "x.r1skin"
                p.write_r1skin(gr, emd, path)
                b = path.read_bytes()
            self.assertEqual(b[:8], b"R1SKIN02")
            joints, table, subs, virtual = struct.unpack_from("<IIII", b, 8)
            self.assertEqual((joints, subs, virtual), (2, 2, 1))
            L = np.frombuffer(b, "<f4", 36, 24).reshape(3, 3, 4)
            np.testing.assert_allclose(L[2], L[1])                 # the jaw binds like its parent
            o = 24 + 3 * 48
            parent, kind = struct.unpack_from("<II", b, o)
            hinge = np.frombuffer(b, "<f4", 6, o + 8)
            self.assertEqual((parent, kind), (1, 1))
            A, t = L[1][:, :3], L[1][:, 3]
            np.testing.assert_allclose(hinge[:3], A @ pivot + t, atol=1e-4)
            local_chin, down = A @ chin + t, A @ np.array([0.0, 1.0, 0.0])
            moved = p.rotate_about(local_chin, hinge[:3], hinge[3:], 0.2)
            self.assertGreater((moved - local_chin) @ down, 5.0)   # either input axis: opens downwards
            o += 32
            for _ in range(subs):
                _, _, nv, nt = struct.unpack_from("<IIII", b, o)
                rec = np.frombuffer(b, np.uint8, nv * 52, o + 16).reshape(nv, 52)
                self.assertTrue((rec[:, 32:36] < joints + virtual).all())
                o += 16 + nv * 52 + nt * 6
            self.assertEqual(o, len(b))

    def test_lip_corners_ride_on_the_jaw_and_bind_like_the_head(self):
        gr, emd = self.tetra()
        gr["meshes"][0]["J"][:, 1] = 3                          # the lower lip corners
        pivot, chin = np.array([10.0, -210.0, 5.0]), np.array([10.0, -210.0, 55.0])
        x = np.array([1.0, 0, 0])
        gr["virtual"] = [dict(parent=1, kind=1, pivot=pivot, axis=x, probe=chin),
                         dict(parent=2, kind=2, pivot=chin, axis=-x, probe=chin)]   # on the jaw (index 2)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.r1skin"
            p.write_r1skin(gr, emd, path)
            b = path.read_bytes()
        joints, _, subs, virtual = struct.unpack_from("<IIII", b, 8)
        self.assertEqual((joints, virtual), (2, 2))
        L = np.frombuffer(b, "<f4", 48, 24).reshape(4, 3, 4)
        np.testing.assert_allclose(L[3], L[1])                     # the chain's real joint
        o = 24 + 4 * 48 + 32
        parent, kind = struct.unpack_from("<II", b, o)
        lips = np.frombuffer(b, "<f4", 6, o + 8)
        self.assertEqual((parent, kind), (2, 2))
        A, t = L[1][:, :3], L[1][:, 3]
        np.testing.assert_allclose(lips[:3], A @ chin + t, atol=1e-4)    # in the head's frame
        np.testing.assert_allclose(lips[3:], A @ -x, atol=1e-6)          # a stretch keeps its axis

    def test_aux_writes_version_3_with_the_slide_in_the_joint_frame(self):
        gr, emd = self.tetra()
        pivot = np.array([10.0, -210.0, 5.0])
        x = np.array([1.0, 0, 0])
        gr["virtual"] = [dict(parent=1, kind=2, pivot=pivot, axis=x, probe=pivot, aux=np.array([0.0, 0.0, 6.0])),
                         dict(parent=1, kind=3, pivot=pivot, axis=x, probe=pivot + (0, 0, 20.0),
                              aux=np.array([0.7, 0.0, 0.0]))]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.r1skin"
            p.write_r1skin(gr, emd, path)
            b = path.read_bytes()
        self.assertEqual(b[:8], b"R1SKIN03")
        joints, _, subs, virtual = struct.unpack_from("<IIII", b, 8)
        L = np.frombuffer(b, "<f4", 48, 24).reshape(4, 3, 4)
        o = 24 + 4 * 48
        lips = np.frombuffer(b, "<f4", 9, o + 8)
        np.testing.assert_allclose(lips[6:], L[1][:, :3] @ [0, 0, 6.0], atol=1e-5)   # a vector, turned
        lids = np.frombuffer(b, "<f4", 9, o + 44 + 8)
        np.testing.assert_allclose(lids[6:], [0.7, 0, 0], atol=1e-6)                 # an angle, as is

    def test_curtain_keeps_its_axis_and_has_no_aux(self):
        gr, emd = self.tetra()
        pivot = np.array([10.0, -210.0, 5.0])
        up = np.array([0.0, -1.0, 0.0])
        gr["virtual"] = [dict(parent=1, kind=2, pivot=pivot, axis=np.array([1.0, 0, 0]), probe=pivot,
                              aux=np.array([0.0, 0.0, 6.0])),
                         dict(parent=1, kind=4, pivot=pivot, axis=up, probe=pivot)]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.r1skin"
            p.write_r1skin(gr, emd, path)
            b = path.read_bytes()
        L = np.frombuffer(b, "<f4", 48, 24).reshape(4, 3, 4)
        o = 24 + 4 * 48 + 44                                   # past the lips' record
        parent, kind = struct.unpack_from("<II", b, o)
        rec = np.frombuffer(b, "<f4", 9, o + 8)
        self.assertEqual((parent, kind), (1, 4))
        np.testing.assert_allclose(rec[3:6], L[1][:, :3] @ up, atol=1e-6)   # never flipped
        np.testing.assert_allclose(rec[6:], 0, atol=1e-6)

    def test_more_submeshes_than_the_engine_loads_is_refused(self):
        gr, emd = self.tetra()
        m = gr["meshes"][0]
        m["face_row"] = np.arange(4)
        gr["meshes"] = [m] * 16                               # 64 submeshes: the limit, loads
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.r1skin"
            p.write_r1skin(gr, emd, path)
            self.assertEqual(struct.unpack_from("<I", path.read_bytes(), 16)[0], p.MAX_SUBMESHES)
            gr["meshes"].append(m)
            with self.assertRaisesRegex(ValueError, "at most 64"):
                p.write_r1skin(gr, emd, path)

    def test_rotate_about_turns_right_handed_about_the_line(self):
        q = p.rotate_about(np.array([0.0, 0, 1]), np.zeros(3), np.array([1.0, 0, 0]), np.pi / 2)
        np.testing.assert_allclose(q, [0, -1, 0], atol=1e-12)
        q = p.rotate_about(np.array([5.0, 2, 1]), np.array([5.0, 2, 0]), np.array([1.0, 0, 0]), np.pi)
        np.testing.assert_allclose(q, [5, 2, -1], atol=1e-12)


class InstalledParts(unittest.TestCase):
    """The smooth body takes a part from its installed rigid replacement."""

    def test_read_back_what_the_rigid_writer_wrote_in_the_bind_pose(self):
        import sculpt_chris as sc
        V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], float)
        F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        uv = np.random.default_rng(0).random((4, 3, 2))
        h = dict(V_local=V, N_local=p.vertex_normals(V, F), F=F, corner_uv=uv, face_elem=np.array([0, 0, 1, 1]))
        R = np.stack([np.eye(3), np.array([[0, -1.0, 0], [1, 0, 0], [0, 0, 1]])])
        T = np.array([[0, 0, 0], [5.0, 6, 7]])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x_00000000.r1mesh"
            sc.write_r1mesh(h, path, elements=2)
            m = p.installed_part_mesh(None, 1, R, T, path, [(0, None, 1), (0, None, 1), (1, None, 0), (1, None, 0)])
        self.assertEqual(len(m["F"]), 4)
        np.testing.assert_array_equal(m["face_elem"], [0, 0, 1, 1])
        np.testing.assert_array_equal(m["face_row"], [1, 1, 0, 0])
        self.assertTrue((m["J"][:, 0] == 1).all() and np.allclose(m["W"][:, 0], 1))
        # each face keeps its corners' positions (bind pose) and UVs, outward
        bind = V @ R[1].T + T[1]
        for k in range(4):
            got = sorted(map(tuple, np.round(m["V"][m["F"][k]], 4)))
            self.assertIn(got, [sorted(map(tuple, np.round(bind[f], 4))) for f in F])
        vol = np.einsum("ij,ij->i", m["V"][m["F"][:, 0]] - bind.mean(0),
                        np.cross(m["V"][m["F"][:, 1]] - bind.mean(0), m["V"][m["F"][:, 2]] - bind.mean(0))).sum()
        self.assertGreater(vol, 0)
        self.assertEqual(sorted(np.round(m["corner_uv"].reshape(-1, 2), 4).tolist()),
                         sorted(np.round(uv.reshape(-1, 2), 4).tolist()))

    def test_a_bad_file_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.r1mesh"
            path.write_bytes(b"R1MESH02" + bytes(8))
            with self.assertRaises(ValueError):
                p.read_r1mesh(path)


class TextureSeams(unittest.TestCase):
    """Texture borders on the welded body: split along contrasting islands,
    stray patches absorbed. A 10x10 plate of 20-unit cells, part 0 with two
    source triangles: 0 (dark island 0) and 1 (pale island 1)."""
    def plate(self, pale):
        n = 10
        V = np.array([(x * 20.0, y * 20.0, 0.0) for y in range(n + 1) for x in range(n + 1)])
        F = []
        for y in range(n):
            for x in range(n):
                a, b, c, d = y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x, (y + 1) * (n + 1) + x + 1
                F += [(a, b, d), (a, d, c)]
        F = np.array(F)
        fc = V[F].mean(1)
        face_tri = np.array([1 if pale(c) else 0 for c in fc])
        return V, F, np.zeros(len(F), np.int64), face_tri

    islands = {0: [0, 1]}
    uvs = [[(0, np.zeros((3, 2)), 0), (0, np.zeros((3, 2)), 0)]]
    part_tris = [np.array([[[0, 0, 0], [200, 0, 0], [0, 200, 0]], [[0, 0, 0], [200, 0, 0], [0, 200, 0]]], float)]

    @staticmethod
    def open_edges(F):
        count = {}
        for tri in F:
            for a, b in ((0, 1), (1, 2), (2, 0)):
                k = (min(tri[a], tri[b]), max(tri[a], tri[b]))
                count[k] = count.get(k, 0) + 1
        return [k for k, c in count.items() if c == 1]

    def test_contrasting_border_is_split_watertight(self):
        V, F, fp, ft = self.plate(lambda c: c[0] > 100)
        colour = {(0, 0): np.array([0.1, 0.1, 0.2]), (0, 1): np.array([0.6, 0.65, 0.8])}
        V2, F2 = p.split_texture_seams(V, F, fp, ft, self.islands, colour, min_len=6.0, min_contrast=0.15)
        self.assertGreater(len(F2), len(F))
        cross = np.cross(V2[F2[:, 1]] - V2[F2[:, 0]], V2[F2[:, 2]] - V2[F2[:, 0]])
        self.assertAlmostEqual(0.5 * np.linalg.norm(cross, axis=1).sum(), 200.0 * 200.0, places=6)
        # no T-junctions: every open edge is on the plate's rim
        for a, b in self.open_edges(F2):
            on_rim = [np.any(np.isclose(V2[v, :2], 0.0) | np.isclose(V2[v, :2], 200.0)) for v in (a, b)]
            self.assertTrue(all(on_rim), (V2[a], V2[b]))
        # only the faces along the border (x 80..120) were split
        far = V2[F2].mean(1)[:, 0]
        self.assertEqual(int((far < 60).sum()), int((V[F].mean(1)[:, 0] < 60).sum()))
        self.assertTrue(np.all(cross[:, 2] > 0))            # winding kept, no slivers

    def test_same_coloured_islands_are_left_alone(self):
        V, F, fp, ft = self.plate(lambda c: c[0] > 100)
        colour = {(0, 0): np.array([0.6, 0.65, 0.8]), (0, 1): np.array([0.62, 0.64, 0.8])}
        V2, F2 = p.split_texture_seams(V, F, fp, ft, self.islands, colour, min_len=6.0, min_contrast=0.15)
        self.assertEqual(len(F2), len(F))
        np.testing.assert_array_equal(V2, V)

    def test_a_stray_patch_takes_the_surrounding_island(self):
        # a one-cell pale patch in the dark left half; the pale right half stays
        V, F, fp, ft = self.plate(lambda c: c[0] > 100 or (40 < c[0] < 60 and 80 < c[1] < 100))
        fc = V[F].mean(1)
        patch = (fc[:, 0] > 40) & (fc[:, 0] < 60) & (fc[:, 1] > 80) & (fc[:, 1] < 100)
        self.assertEqual(int(patch.sum()), 2)
        fn = np.tile([0.0, 0.0, 1.0], (len(F), 1))
        p.clean_texture_sources(fc, fn, np.full(len(F), 200.0), fp, ft, self.part_tris, self.uvs, self.islands)
        self.assertTrue(np.all(ft[patch] == 0))
        self.assertTrue(np.all(ft[fc[:, 0] > 130] == 1))
        self.assertTrue(np.all(ft[fc[:, 0] < 70] == 0))


@unittest.skipUnless(EMD.exists(), "original assets not present")
class OriginalModel(unittest.TestCase):
    def test_zombie_parts_skeleton_and_bind_spread(self):
        e = p.Emd(EMD)
        self.assertEqual((e.joint_count, len(e.parts)), (15, 15))
        self.assertEqual(sum(len(q["F"]) for q in e.parts), 672)
        self.assertEqual(e.parent, [-1, 0, 1, 1, 3, 4, 1, 6, 7, 0, 9, 10, 0, 12, 13])
        rot = p.bind_rotations(e, {9: 160, 12: 160})
        R, T = p.pose(e, p.bind_root(e), rot)
        R0, T0 = p.pose(e, p.bind_root(e), np.zeros_like(rot))
        # each spread leg's foot ends farther from the midline than at rest
        for leg, foot in ((9, 11), (12, 14)):
            self.assertGreater(abs(T[foot][2]), abs(T0[foot][2]))


SKIN = next((q / "assets/hd-models/reborn/em1000.r1skin" for q in (ROOT, *ROOT.parents)
             if (q / "assets/hd-models/reborn/em1000.r1skin").exists()), None)


@unittest.skipUnless(EMD.exists() and SKIN is not None, "original assets or built skin not present")
class GlSkinnedShader(unittest.TestCase):
    def test_gl_backend_skinned_shader_matches_the_cpu_reference(self):
        try:
            import moderngl
            moderngl.create_standalone_context(backend="egl", require=330).release()
        except Exception as error:  # no GL 3.3 context here (run it under the software runner)
            self.skipTest(f"no OpenGL 3.3 context: {error}")
        r = subprocess.run([sys.executable, str(ROOT / "tools/check_skinned_gl_shader.py"), "--emd", str(EMD),
                            "--skin", str(SKIN)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PASS", r.stdout)


if __name__ == "__main__":
    unittest.main()
