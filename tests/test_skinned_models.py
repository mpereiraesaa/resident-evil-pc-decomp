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


SKIN = next((q / "build/skin-proto/hd/em1000.r1skin" for q in (ROOT, *ROOT.parents)
             if (q / "build/skin-proto/hd/em1000.r1skin").exists()), None)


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
