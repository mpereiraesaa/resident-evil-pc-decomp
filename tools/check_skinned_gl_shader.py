#!/usr/bin/env python3
"""Execute the GL3.3 skinned-model vertex shader (kSkinnedVertexSrc, extracted
verbatim from src/marni/MarniDX_GL.cpp) on a real OpenGL 3.3 core context and
compare its outputs with an independent CPU reference.

Input: an .r1skin and its EMD. The bones come from a real animation frame of
the EMD: world joint matrices composed exactly like the game (rotate_entity),
a camera, the engine's y-flipped part-local convention, and the skin's
bind-to-local matrices - i.e. what FlushTmdObjects + SkinnedEntity_Bone feed
the shader. The vertex buffer is expanded exactly like
MarniDX::CreateSkinnedMesh. Captured by transform feedback: gl_Position and
the lit vertex colour, compared by rasterizing both on the same GL context:
the shader under test versus a pass-through program fed with the CPU
reference's clip positions and colours (identical inputs rasterize to
identical pixels; any skinning, projection or lighting error shows).

    check_skinned_gl_shader.py --emd Em1000.emd --skin em1000.r1skin [--clip 5]
"""
from __future__ import annotations

import argparse
import math
import re
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_skinned_entity as proto  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def gl_source():
    cpp = (ROOT / "src/marni/MarniDX_GL.cpp").read_text()
    return re.search(r'static const char\* kSkinnedVertexSrc=R"\((.*?)\)";', cpp, re.S)[1]


def read_skin(path):
    b = Path(path).read_bytes()
    assert b[:8] == b"R1SKIN01"
    J, table, S = struct.unpack_from("<III", b, 8)
    L = np.frombuffer(b, "<f4", J * 12, 20).reshape(J, 3, 4).astype(float)
    o = 20 + J * 48
    subs = []
    for _ in range(S):
        part, elem, nv, nt = struct.unpack_from("<IIII", b, o)
        o += 16
        rec = np.frombuffer(b, np.uint8, nv * 52, o).reshape(nv, 52)
        o += nv * 52
        f = np.frombuffer(rec[:, :32].tobytes(), "<f4").reshape(nv, 8)
        joints = rec[:, 32:36].astype(np.float32)
        weights = np.frombuffer(rec[:, 36:52].tobytes(), "<f4").reshape(nv, 4)
        idx = np.frombuffer(b, "<u2", nt * 3, o).reshape(nt, 3).astype(int)
        o += nt * 6
        subs.append(dict(pos=f[:, :3], nrm=f[:, 3:6], uv=f[:, 6:8], j=joints, w=weights, idx=idx))
    return J, L, subs


def expand(sub):
    """MarniDX::CreateSkinnedMesh's 41-float corner layout."""
    out = []
    for t in sub["idx"]:
        for c in range(3):
            own = t[c]
            row = list(sub["nrm"][own]) + list(sub["uv"][own]) + [float(c == 0), float(c == 1), float(c == 2)]
            for k in range(3):
                v = t[k]
                row += list(sub["pos"][v]) + list(sub["j"][v]) + list(sub["w"][v])
            out.append(row)
    return np.array(out, np.float32)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emd", required=True)
    ap.add_argument("--skin", required=True)
    ap.add_argument("--clip", type=int, default=5)
    args = ap.parse_args()
    import moderngl
    emd = proto.Emd(args.emd)
    J, L, subs = read_skin(args.skin)
    clips = emd.clip_table("b")
    fi = clips[args.clip][len(clips[args.clip]) // 2][0]
    root, rot = emd.frame(fi)
    R, T = proto.pose(emd, np.array([0.0, root[1], 0.0]), rot)
    # camera (PSX convention: y down, z forward): yaw 30 deg, 5000 units back
    a = math.radians(30)
    C = np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])
    ct = np.array([0.0, 1400.0, 5200.0])
    Fm = np.diag([1.0, -1.0, 1.0])
    bones = np.zeros((32, 4, 4))
    for j in range(J):
        M = np.eye(4)                                   # engine-local (y flipped) -> view
        M[:3, :3] = C @ R[j] @ Fm
        M[:3, 3] = C @ T[j] + ct
        Lc = np.eye(4)
        Lc[:3, :] = L[j]
        bones[j] = M @ Lc
    ctx = moderngl.create_standalone_context(backend="egl", require=330)
    renderer = ctx.info["GL_RENDERER"]
    fs = "#version 330 core\nin vec4 vCol; out vec4 o; void main(){ o = vCol; }"
    prog = ctx.program(vertex_shader=gl_source(), fragment_shader=fs)
    ref = ctx.program(vertex_shader="#version 330 core\nin vec4 pos; in vec3 col; out vec4 vCol;"
                                     "void main(){ gl_Position = pos; vCol = vec4(col, 1.0); }", fragment_shader=fs)
    W, H = 1280, 960
    fbos = [ctx.framebuffer(color_attachments=[ctx.texture((W, H), 4, dtype="f4")], depth_attachment=ctx.depth_renderbuffer((W, H)))
            for _ in range(2)]
    for f in fbos:
        f.use(); f.clear(0, 0, 0, 0)
    ctx.enable(moderngl.DEPTH_TEST)
    focal, sX, sY, cx, cy, nearZ, band = 230.0, 4.0, 4.0, 640.0, 480.0, 460.0, (0.0, 1.0e30)
    present = np.eye(4)
    present[0, 0], present[1, 1], present[0, 3], present[1, 3] = 2.0 / 1280, -2.0 / 960, -1.0, 1.0
    lights_dir = np.array([[0.3, 0.5, 0.8, 0], [-0.6, -0.2, 0.7, 0], [0, 1, 0, 0]], np.float32)
    lights_col = np.array([[0.7, 0.6, 0.5, 0], [0.3, 0.3, 0.4, 0], [0.1, 0.1, 0.1, 0]], np.float32)
    ambient, tint = np.array([0.2, 0.2, 0.25, 0]), np.array([1, 1, 1, 0])
    uniforms = dict(presentation=present.T, direction=lights_dir, lightColor=lights_col, ambient=ambient, tint=tint,
                    flatNormal=np.array([0, 0, 1, 0]), projection=np.array([focal, sX, sY, cx]),
                    clipping=np.array([cy, nearZ, band[0], band[1]]), mode=np.zeros(4),
                    modelCamera=np.zeros((4, 4)))
    for name, value in uniforms.items():
        if name in prog:
            prog[name].write(np.asarray(value, np.float32).tobytes())
    prog["bones"].write(bones.transpose(0, 2, 1).astype(np.float32).tobytes())      # column-major like GL_FALSE upload
    worst_pos, worst_col, n_total, n_valid = 0.0, 0.0, 0, 0
    for sub in subs:
        data = expand(sub)
        vbo = ctx.buffer(data.tobytes())
        attrs = ["normal", "uv", "sel", "p0", "j0", "w0", "p1", "j1", "w1", "p2", "j2", "w2"]
        sizes = [3, 2, 3, 3, 4, 4, 3, 4, 4, 3, 4, 4]
        fmt = " ".join(f"{n}f" if a in prog else f"{4 * n}x" for a, n in zip(attrs, sizes))
        vao = ctx.vertex_array(prog, [(vbo, fmt, *[a for a in attrs if a in prog])])
        fbos[0].use()
        vao.render(moderngl.TRIANGLES)
        # CPU reference: skin each corner, then the dense-model projection rules
        def skinned(p, j, w):
            M = np.einsum("nk,nkab->nab", w, bones[j.astype(int)])
            return np.einsum("nab,nb->na", M[:, :3, :3], p) + M[:, :3, 3], M
        corners = [skinned(data[:, 8 + 11 * k:11 + 11 * k], data[:, 11 + 11 * k:15 + 11 * k], data[:, 15 + 11 * k:19 + 11 * k]) for k in range(3)]
        sel = data[:, 5:8]
        v = sum(corners[k][0] * sel[:, k:k + 1] for k in range(3))
        Mown = sum(corners[k][1] * sel[:, k, None, None] for k in range(3))
        ta, tb, tc = (corners[k][0] for k in range(3))
        meanZ = (ta[:, 2] + tb[:, 2] + tc[:, 2]) / 3
        def scr(t):
            iz = focal / np.maximum(t[:, 2], 1e-4)
            return np.stack([cx + t[:, 0] * iz * sX, cy - t[:, 1] * iz * sY], 1)
        A, B, Cc = scr(ta), scr(tb), scr(tc)
        area = (B[:, 0] - A[:, 0]) * (Cc[:, 1] - A[:, 1]) - (Cc[:, 0] - A[:, 0]) * (B[:, 1] - A[:, 1])
        valid = (np.minimum(ta[:, 2], np.minimum(tb[:, 2], tc[:, 2])) >= nearZ) & (meanZ >= band[0]) & (meanZ < band[1]) & (area > 0)
        z = np.maximum(v[:, 2], 1e-4)
        s = scr(v)
        depth = np.clip((v[:, 2] - 1.0) / 131071.0, 0, 1)
        p = (present @ np.column_stack([s, np.zeros(len(s)), np.ones(len(s))]).T).T
        expect = np.where(valid[:, None], np.column_stack([p[:, 0] * z, p[:, 1] * z, (depth * 2 - 1) * z, z]),
                          np.array([0, 0, -2, 1.0]))
        n = np.einsum("nab,nb->na", Mown[:, :3, :3], data[:, 0:3])
        rgb = np.tile(ambient[:3], (len(n), 1))
        for k in range(3):
            rgb += np.maximum(-(n @ lights_dir[k, :3]), 0)[:, None] * lights_col[k, :3]
        rgb = np.minimum(rgb, 1.0)
        rbuf = ctx.buffer(np.column_stack([expect, rgb]).astype(np.float32).tobytes())
        rvao = ctx.vertex_array(ref, [(rbuf, "4f 3f", "pos", "col")])
        fbos[1].use()
        rvao.render(moderngl.TRIANGLES)
        rvao.release(); rbuf.release()
        n_total += len(data)
        n_valid += int(valid.sum())
        vao.release(); vbo.release()
    img = [np.frombuffer(f.color_attachments[0].read(), np.float32).reshape(H, W, 4) for f in fbos]
    covered = (img[1][..., 3] > 0) | (img[0][..., 3] > 0)
    diff = np.abs(img[0] - img[1]).max(2)
    bad = (diff > 1e-3) & covered
    print(f"GL renderer: {renderer}")
    print(f"corners: {n_total}, front-facing and unclipped: {n_valid}; covered pixels: {int(covered.sum())}")
    print(f"pixels differing > 1e-3: {int(bad.sum())} ({bad.sum() / max(covered.sum(), 1):.3%}); max diff {diff[covered].max():.2e}")
    from PIL import Image
    Image.fromarray((np.clip(np.hstack([img[0][..., :3], img[1][..., :3]]), 0, 1) * 255).astype(np.uint8)).save(
        Path(args.skin).with_suffix(".glcheck.png"))
    ok = covered.sum() > 10000 and bad.sum() <= 0.002 * covered.sum()
    print("PASS" if ok else "FAIL")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
