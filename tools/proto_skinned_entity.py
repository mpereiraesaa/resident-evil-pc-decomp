#!/usr/bin/env python3
"""Prototype: one welded, skinned mesh for an original RE1 character, driven by
the ORIGINAL animation data, rendered beside the original rigid parts.

Offline only (no engine change). Reads the USA EMD directly:
  - the 5-entry section table at the end of the file: [clip table A,
    animation header, clip table B, TMD, TIM];
  - the TMD: one object per joint, textured gouraud triangles (mode 0x34);
  - the animation header: joint count, frame record size, child lists and
    rest offsets; frame records = root translation + one Euler rotation per
    joint (4096 units per turn), composed exactly like the game
    (GteMatrix.cpp RotMatrix / rotate_entity: world = parent * local).

The welded mesh is built in the rest pose: the union of all part volumes
(smooth-min blended so joints read as one surface, no "lego" seams),
re-surfaced by marching cubes, smoothed, coloured from the original texture
at the closest original surface point, and skinned to the original joints
(full weight from the nearest part, blended to the neighbouring part inside
a band around each joint, like the HD Remaster's own weights). Each frame it
is deformed by linear blend skinning with the same joint matrices that move
the rigid parts.

Run through the software GL wrapper (llvmpipe, off the GPU lock):
  build/local-qa-tools/run_software_room_tool.py --root <worktree> \\
      tools/proto_skinned_entity.py --emd assets/USA/Enemy/Em1000.emd --out build/skin-proto
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import zlib
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]


# ----------------------------------------------------------------- parsing --
class Emd:
    def __init__(self, path: Path):
        self.path = Path(path)
        b = self.path.read_bytes()
        self.b = b
        n = len(b) & ~3
        d = [x & ~3 for x in struct.unpack_from("<5I", b, n - 0x14)]
        self.sections = d
        self.clips_a, self.anim_header, self.clips_b, self.tmd, self.tim = d
        ah = self.anim_header
        self.arm_off, self.frames_off, self.joint_count, self.frame_bytes = struct.unpack_from("<4H", b, ah)
        J = self.joint_count
        self.offsets = np.array([struct.unpack_from("<3h", b, ah + 8 + i * 6) for i in range(J)], float)
        self.children = []
        self.parent = [-1] * J
        for i in range(J):
            c, o = struct.unpack_from("<HH", b, ah + self.arm_off + i * 4)
            kids = [b[ah + self.arm_off + o + k] for k in range(c)]
            self.children.append(kids)
            for k in kids:
                self.parent[k] = i
        self.frames_base = ah + (self.frames_off & ~3)
        self._parse_tmd()
        self._parse_tim()

    def _parse_tmd(self):
        b, t = self.b, self.tmd
        nobj = struct.unpack_from("<I", b, t + 8)[0]
        base = t + 12
        self.parts = []
        for i in range(nobj):
            vt, nv, nt, nn, pt, npr, _ = struct.unpack_from("<7I", b, base + i * 28)
            V = np.array([struct.unpack_from("<3h", b, base + vt + k * 8) for k in range(nv)], float)
            N = np.array([struct.unpack_from("<3h", b, base + nt + k * 8) for k in range(nn)], float) / 4096.0
            tris, ntri, uvs, cluts = [], [], [], []
            p = base + pt
            for _k in range(npr):
                olen, ilen, flag, mode = struct.unpack_from("<4B", b, p)
                if mode != 0x34:
                    raise ValueError(f"unhandled primitive mode {mode:#x}")
                u0, v0, cba, u1, v1, tsb, u2, v2, _pad = struct.unpack_from("<BBHBBHBBH", b, p + 4)
                n0, i0, n1, i1, n2, i2 = struct.unpack_from("<6H", b, p + 16)
                tris.append((i0, i1, i2))
                ntri.append((n0, n1, n2))
                uvs.append(((u0, v0), (u1, v1), (u2, v2)))
                cluts.append(cba >> 6)
                p += 4 + ilen * 4
            self.parts.append(dict(V=V, N=N, F=np.array(tris), FN=np.array(ntri), UV=np.array(uvs, float),
                                   clut=np.array(cluts)))

    def _parse_tim(self):
        b, t = self.b, self.tim
        _magic, flags = struct.unpack_from("<II", b, t)
        o = t + 8
        self.clut_rows = {}
        if flags & 8:
            blen, cx, cy, cw, ch = struct.unpack_from("<IHHHH", b, o)
            pal = np.frombuffer(b, "<u2", count=cw * ch, offset=o + 12).reshape(ch, cw)
            self.clut_y0 = cy
            self.palettes = pal
            o += blen
        blen, ix, iy, iw, ih = struct.unpack_from("<IHHHH", b, o)
        if flags & 7 != 1:
            raise ValueError("prototype handles 8bpp TIMs only")
        self.pixels = np.frombuffer(b, np.uint8, count=iw * 2 * ih, offset=o + 12).reshape(ih, iw * 2)

    # ------------------------------------------------------------- frames --
    def clip_table(self, which="b"):
        base = self.clips_b if which == "b" else self.clips_a
        b = self.b
        first = struct.unpack_from("<H", b, base + 2)[0] & ~3
        clips = []
        for c in range(first // 4):
            cnt, off = struct.unpack_from("<HH", b, base + c * 4)
            clips.append([struct.unpack_from("<HH", b, base + (off & ~3) + k * 4) for k in range(cnt)])
        return clips

    def frame(self, index):
        s = np.frombuffer(self.b, "<i2", count=self.frame_bytes // 2, offset=self.frames_base + index * self.frame_bytes)
        root = s[0:3].astype(float)
        rot = s[6:6 + 3 * self.joint_count].reshape(self.joint_count, 3).astype(float)
        return root, rot


# ---------------------------------------------------------------- textures --
def rgb555(c):
    c = np.asarray(c, np.uint32)
    r, g, bl = (c & 31) << 3, ((c >> 5) & 31) << 3, ((c >> 10) & 31) << 3
    a = np.where((c & 0x7FFF) == 0, 0, 255)
    return np.stack([r, g, bl, a], -1).astype(np.uint8)


def classic_hd_crc(pixels, palette):
    """CRC32 the HD pack names a page by (MarniSystem.cpp MarniLoadClassicHdPixels)."""
    rgba = rgb555(palette[pixels])                     # R,G,B,A
    bgra = rgba[..., [2, 1, 0, 3]]
    return zlib.crc32(bgra.tobytes()) & 0xFFFFFFFF


def atlas(emd: Emd, hd_dirs):
    """RGBA atlas: one 256x256 page per CLUT row, side by side; an HD page
    from the pack (same CRC naming as the game) when one exists. Returns
    (image float32 HxWx4, page count, scale, report)."""
    from PIL import Image
    rows = emd.palettes.shape[0]
    pages, report = [], []
    for r in range(rows):
        crc = classic_hd_crc(emd.pixels, emd.palettes[r])
        hd = None
        for d in hd_dirs:
            for cat in ("misc", "skin2", "skin"):
                p = Path(d) / "hires" / cat / f"{crc:08X}.webp"
                if p.exists():
                    hd = p
                    break
            if hd:
                break
        if hd:
            img = np.asarray(Image.open(hd).convert("RGBA"))
        else:
            img = rgb555(emd.palettes[r][emd.pixels])
        report.append(dict(clut_row=r, crc=f"{crc:08X}", hd=str(hd) if hd else None, size=list(img.shape[:2])))
        pages.append(img)
    size = max(p.shape[0] for p in pages)
    from PIL import Image as I
    pages = [np.asarray(I.fromarray(p).resize((size, size), I.LANCZOS)) if p.shape[0] != size else p for p in pages]
    return np.concatenate(pages, 1).astype(np.float32) / 255.0, rows, report


def part_uv(emd: Emd, part, rows):
    """Per-corner atlas UV (k,3,2) for a part's triangles."""
    row = np.clip(part["clut"] - emd.clut_y0, 0, rows - 1)
    u = (part["UV"][..., 0] + 0.5) / 256.0
    v = (part["UV"][..., 1] + 0.5) / 256.0
    return np.stack([(u + row[:, None]) / rows, v], -1)


# ------------------------------------------------------------------- poses --
def rot_matrix(rx, ry, rz):
    """GteMatrix.cpp RotMatrix: GteRotationMatrixCalc(-x, y, -z)."""
    sx, sy, sz = (-rx * 2 * math.pi / 4096, ry * 2 * math.pi / 4096, -rz * 2 * math.pi / 4096)
    s1, c1 = math.sin(sx), math.cos(sx)
    s2, c2 = math.sin(sy), math.cos(sy)
    s3, c3 = math.sin(sz), math.cos(sz)
    return np.array([[c3 * c2, -c2 * s3, s2],
                     [s1 * s2 * c3 + c1 * s3, c1 * c3 - s1 * s3 * s2, -s1 * c2],
                     [s1 * s3 - c1 * s2 * c3, s3 * s2 * c1 + s1 * c3, c1 * c2]])


def pose(emd: Emd, root_t, rot):
    """World (R, t) per joint, exactly as rotate_entity composes them."""
    J = emd.joint_count
    R = [None] * J
    T = [None] * J

    def visit(j, PR, PT):
        lr = rot_matrix(*rot[j])
        lt = root_t if j == 0 else emd.offsets[j]
        R[j] = PR @ lr
        T[j] = PR @ lt + PT
        for c in emd.children[j]:
            visit(c, R[j], T[j])
    visit(0, np.eye(3), np.zeros(3))
    return np.array(R), np.array(T)


def rigid_triangles(emd: Emd, R, T):
    out = []
    for j, part in enumerate(emd.parts):
        W = part["V"] @ R[j].T + T[j]
        out.append(W[part["F"]])
    return out


# ---------------------------------------------------------------- renderer --
VS = """
#version 330
uniform mat4 mvp;
in vec3 pos; in vec3 nrm; in vec2 uv; in vec3 col;
out vec3 vn; out vec2 vuv; out vec3 vcol;
void main(){ gl_Position = mvp*vec4(pos,1.0); vn = nrm; vuv = uv; vcol = col; }
"""
FS = """
#version 330
uniform sampler2D tex; uniform int textured; uniform vec3 light;
in vec3 vn; in vec2 vuv; in vec3 vcol; out vec4 f;
void main(){
  vec4 base = textured==1 ? texture(tex, vuv) : vec4(vcol,1.0);
  if (textured==1 && base.a < 0.5) discard;
  vec3 n = normalize(vn);
  float d = abs(dot(n, normalize(light)));
  float rim = pow(1.0-abs(n.z),2.0)*0.15;
  f = vec4(base.rgb*(0.38+0.75*d)+rim, 1.0);
}
"""


class Renderer:
    def __init__(self, width, height, tex_rgba):
        import moderngl
        self.ctx = moderngl.create_standalone_context(backend="egl")
        self.info = self.ctx.info["GL_RENDERER"]
        self.prog = self.ctx.program(vertex_shader=VS, fragment_shader=FS)
        img = (np.clip(tex_rgba, 0, 1) * 255).astype(np.uint8)
        self.tex = self.ctx.texture((img.shape[1], img.shape[0]), 4, img.tobytes())
        self.tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.fbo = self.ctx.simple_framebuffer((width, height), samples=0)
        self.size = (width, height)

    @staticmethod
    def look(eye, target, fov=30.0, aspect=1.0, near=50.0, far=20000.0):
        eye, target = np.asarray(eye, float), np.asarray(target, float)
        f = target - eye
        f /= np.linalg.norm(f)
        r = np.cross(f, [0, 1, 0])
        r /= np.linalg.norm(r)
        u = np.cross(r, f)
        V = np.eye(4)
        V[0, :3], V[1, :3], V[2, :3] = r, u, -f
        V[:3, 3] = -V[:3, :3] @ eye
        t = 1 / math.tan(math.radians(fov) / 2)
        P = np.zeros((4, 4))
        P[0, 0], P[1, 1] = t / aspect, t
        P[2, 2], P[2, 3] = (far + near) / (near - far), 2 * far * near / (near - far)
        P[3, 2] = -1
        return P @ V

    def draw(self, tris, normals, uvs, cols, textured, mvp):
        import moderngl
        n = len(tris) * 3
        data = np.hstack([tris.reshape(n, 3), normals.reshape(n, 3), uvs.reshape(n, 2), cols.reshape(n, 3)]).astype("f4")
        vbo = self.ctx.buffer(data.tobytes())
        vao = self.ctx.vertex_array(self.prog, [(vbo, "3f 3f 2f 3f", "pos", "nrm", "uv", "col")])
        self.prog["mvp"].write(mvp.T.astype("f4").tobytes())
        self.prog["textured"].value = 1 if textured else 0
        self.prog["light"].value = (0.4, 0.8, 0.5)
        self.tex.use(0)
        vao.render(moderngl.TRIANGLES)
        vbo.release()
        vao.release()

    def frame(self, items, eye, target):
        import moderngl
        self.fbo.use()
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.disable(moderngl.CULL_FACE)
        self.fbo.clear(0.12, 0.13, 0.15, 1.0)
        mvp = self.look(eye, target, aspect=self.size[0] / self.size[1])
        for it in items:
            self.draw(*it, mvp)
        raw = self.fbo.read(components=3)
        return np.frombuffer(raw, np.uint8).reshape(self.size[1], self.size[0], 3)[::-1]


def flat_normals(tris):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    return np.repeat(n[:, None], 3, 1)


def to_view(P):
    """PSX world (y down) -> render (y up)."""
    P = np.asarray(P, float).copy()
    P[..., 1] *= -1
    return P


def rigid_item(emd, R, T, rows, only=None):
    tris, uvs = [], []
    for j, part in enumerate(emd.parts):
        if j >= len(R) or (only is not None and j not in only):
            continue
        W = part["V"] @ R[j].T + T[j]
        tris.append(W[part["F"]])
        uvs.append(part_uv(emd, part, rows))
    tris = to_view(np.concatenate(tris))
    return (tris, flat_normals(tris), np.concatenate(uvs), np.zeros_like(tris), True)


# ------------------------------------------------------------- weld + skin --
def bind_root(emd):
    return np.array([0.0, emd.offsets[0][1], 0.0])


def bind_rotations(emd: Emd, spread=None):
    """Bind pose: the rest pose (all angles 0) with each joint in `spread`
    ({joint: angle in 4096ths}) turned about its x axis in whichever
    direction moves its limb's end farther from the body midline, so limbs
    that touch the body or each other in the rest pose do not fuse."""
    rot = np.zeros((emd.joint_count, 3))
    if not spread:
        return rot
    if not isinstance(spread, dict):          # the zombie prototype's legs-only form
        spread = {j: spread for j in emd.children[0] if emd.offsets[j][1] > 100}

    def tip(j):
        while emd.children[j]:
            j = emd.children[j][0]
        return j
    for j, ang in spread.items():
        best = None
        for sgn in (1, -1):
            trial = rot.copy()
            trial[j, 0] = sgn * ang
            R, T = pose(emd, bind_root(emd), trial)
            score = abs(T[tip(j)][2])
            if best is None or score > best[0]:
                best = (score, sgn)
        rot[j, 0] = best[1] * ang
    return rot


def voxelize(tris, origin, h, dims):
    """Inside/outside occupancy of a closed (or nearly closed) triangle soup:
    parity ray casting along each axis, majority of the three axes (a small
    hole only spoils the columns through it on one axis)."""
    votes = np.zeros(dims, np.uint8)
    eps = np.array([0.0137, 0.0219, 0.0311]) * h
    for a in range(3):
        b, c = [k for k in range(3) if k != a]
        P = tris - origin - eps
        diff = np.zeros(dims, np.int16)
        hits_col, hits_coord = [], []
        for t in P:
            pb, pc, pa = t[:, b] / h - 0.5, t[:, c] / h - 0.5, t[:, a]
            ib0, ib1 = int(np.ceil(pb.min())), int(np.floor(pb.max()))
            ic0, ic1 = int(np.ceil(pc.min())), int(np.floor(pc.max()))
            if ib1 < ib0 or ic1 < ic0:
                continue
            gb, gc = np.meshgrid(np.arange(max(ib0, 0), min(ib1, dims[b] - 1) + 1),
                                 np.arange(max(ic0, 0), min(ic1, dims[c] - 1) + 1), indexing="ij")
            gb, gc = gb.ravel().astype(float), gc.ravel().astype(float)
            if not len(gb):
                continue
            x0, y0 = pb[0], pc[0]
            d1 = np.array([pb[1] - x0, pc[1] - y0])
            d2 = np.array([pb[2] - x0, pc[2] - y0])
            det = d1[0] * d2[1] - d1[1] * d2[0]
            if abs(det) < 1e-12:
                continue
            qx, qy = gb - x0, gc - y0
            u = (qx * d2[1] - qy * d2[0]) / det
            v = (d1[0] * qy - d1[1] * qx) / det
            ok = (u >= 0) & (v >= 0) & (u + v <= 1)
            if not ok.any():
                continue
            za = pa[0] + u[ok] * (pa[1] - pa[0]) + v[ok] * (pa[2] - pa[0])
            hits_col.append(np.stack([gb[ok], gc[ok]], 1).astype(int))
            hits_coord.append(za)
        if not hits_col:
            continue
        cols = np.vstack(hits_col)
        coords = np.concatenate(hits_coord)
        key = cols[:, 0] * dims[c] + cols[:, 1]
        order = np.lexsort((coords, key))
        key, coords, cols = key[order], coords[order], cols[order]
        starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
        ends = np.r_[starts[1:], len(key)]
        inside = np.zeros(dims, bool)
        for s0, e0 in zip(starts, ends):
            n = e0 - s0
            if n % 2:
                continue
            ib, ic = cols[s0]
            for k in range(s0, e0, 2):
                i0 = int(np.ceil(coords[k] / h - 0.5))
                i1 = int(np.floor(coords[k + 1] / h - 0.5))
                if i1 < i0:
                    continue
                sl = [slice(None)] * 3
                sl[a] = slice(max(i0, 0), min(i1, dims[a] - 1) + 1)
                sl[b] = ib
                sl[c] = ic
                inside[tuple(sl)] = True
        votes += inside
    return votes >= 2


def point_triangle_distance(P, tri):
    """Exact distance from points P (m,3) to the nearest of triangles (k,3,3)."""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    ab, ac = b - a, c - a
    n = np.cross(ab, ac)
    nn = np.maximum((n * n).sum(1), 1e-12)
    best = np.full(len(P), np.inf)
    for s0 in range(0, len(P), 4096):
        q = P[s0:s0 + 4096, None, :]                       # (m,1,3)
        ap = q - a                                          # (m,k,3)
        # projection onto the plane and barycentric test
        t = (ap * n).sum(2) / nn
        proj = q - t[..., None] * n
        def side(u, v):
            return (np.cross(v - u, proj - u) * n).sum(2)
        inside = (side(a, b) >= 0) & (side(b, c) >= 0) & (side(c, a) >= 0)
        d = np.where(inside, np.abs(t) * np.sqrt(nn), np.inf)
        for u, v in ((a, b), (b, c), (c, a)):
            e = v - u
            w = np.clip(((q - u) * e).sum(2) / np.maximum((e * e).sum(1), 1e-12), 0, 1)
            d = np.minimum(d, np.linalg.norm(q - u - w[..., None] * e, axis=2))
        best[s0:s0 + 4096] = d.min(1)
    return best


def signed_distance(occ, h, tris=None, origin=None, band=5.0):
    """Signed distance (positive outside) of one part: the voxel EDT far away,
    the EXACT distance to the part's triangles within `band` voxels of its
    surface, so flat original facets stay flat in the marching-cubes surface."""
    from scipy.ndimage import distance_transform_edt
    if not occ.any():
        return np.full(occ.shape, 1e6, np.float32)
    idx = np.argwhere(occ)
    lo = np.maximum(idx.min(0) - 10, 0)
    hi = np.minimum(idx.max(0) + 11, occ.shape)
    sl = tuple(slice(l, u) for l, u in zip(lo, hi))
    sub = occ[sl]
    d = np.where(sub, -(distance_transform_edt(sub) - 0.5), distance_transform_edt(~sub) - 0.5) * h
    if tris is not None:
        near = np.argwhere(np.abs(d) <= band * h)
        P = origin + (near + lo + 0.5) * h
        exact = point_triangle_distance(P, tris)
        d[tuple(near.T)] = np.where(sub[tuple(near.T)], -exact, exact)
    out = np.full(occ.shape, 10 * h, np.float32)
    out[sl] = d
    return out


def smin(a, b, k):
    hh = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - hh) + a * hh - k * hh * (1 - hh)


def taubin(V, F, iterations=12, lam=0.5, mu=-0.53):
    from scipy.sparse import coo_matrix, diags
    n = len(V)
    i = np.concatenate([F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]])
    j = np.concatenate([F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]])
    A = coo_matrix((np.ones(len(i)), (i, j)), shape=(n, n)).tocsr()
    A.data[:] = 1.0
    deg = np.asarray(A.sum(1)).ravel()
    L = diags(1.0 / np.maximum(deg, 1)) @ A
    for _ in range(iterations):
        V = V + lam * (L @ V - V)
        V = V + mu * (L @ V - V)
    return V


def vertex_normals(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)


def sample_surface(emd, R, T, tex, rows, spacing=6.0):
    """Dense colour samples of every part's surface in the bind pose:
    (points, colours, part ids)."""
    H, W = tex.shape[:2]
    pts, cols, ids = [], [], []
    for j, part in enumerate(emd.parts):
        Wv = part["V"] @ R[j].T + T[j]
        tri = Wv[part["F"]]
        uv = part_uv(emd, part, rows)
        for t, q in zip(tri, uv):
            area = 0.5 * np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0]))
            n = int(np.clip(np.sqrt(area) / spacing, 1, 60))
            a, b = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
            m = a + b <= n
            u, v = a[m] / n, b[m] / n
            w = 1 - u - v
            P = w[:, None] * t[0] + u[:, None] * t[1] + v[:, None] * t[2]
            Q = w[:, None] * q[0] + u[:, None] * q[1] + v[:, None] * q[2]
            x = np.clip((Q[:, 0] * W - 0.5).astype(int), 0, W - 1)
            y = np.clip((Q[:, 1] * H - 0.5).astype(int), 0, H - 1)
            pts.append(P)
            cols.append(tex[y, x, :3])
            ids.append(np.full(len(P), j))
    return np.vstack(pts), np.vstack(cols), np.concatenate(ids)


def build_welded(emd, tex, rows, h=10.0, blend=40.0, spread=160.0, band=60.0, smooth=3, round_sigma=0.0):
    """The welded, skinned mesh in the bind pose. Returns dict with V, F,
    colours, joints (n,4), weights (n,4), bind R/T, stats."""
    from scipy.spatial import cKDTree
    from skimage.measure import marching_cubes
    brot = bind_rotations(emd, spread)
    R, T = pose(emd, np.array([0.0, -1856.0, 0.0]), brot)
    part_tris = [(p["V"] @ R[j].T + T[j])[p["F"]] for j, p in enumerate(emd.parts)]
    allp = np.vstack([t.reshape(-1, 3) for t in part_tris])
    origin = allp.min(0) - 6 * h
    dims = tuple(int(x) for x in np.ceil((allp.max(0) + 6 * h - origin) / h))
    print("grid", dims, "voxels", int(np.prod(dims)))
    sdf = []
    for j, t in enumerate(part_tris):
        occ = voxelize(t, origin, h, dims)
        sdf.append(signed_distance(occ, h, t, origin))
    d = np.min(np.stack(sdf), 0)
    for j in range(1, emd.joint_count):                 # smooth only across real joints
        d = np.minimum(d, smin(sdf[emd.parent[j]], sdf[j], blend))
    if round_sigma:
        # "HD" variant: round the low-poly facets into organic forms by
        # blurring the distance field (sigma in voxels) - the silhouette and
        # proportions stay the original's, edges and corners soften.
        from scipy.ndimage import gaussian_filter
        d = gaussian_filter(d, round_sigma)
    V, F, _n, _v = marching_cubes(d, level=0.0, spacing=(h, h, h))
    V = V + origin
    F = F.astype(np.int64)
    V = taubin(V, F, smooth)
    # outward winding (marching cubes on "positive outside" gives inward faces)
    c = V.mean(0)
    vol = np.einsum("ij,ij->i", V[F[:, 0]] - c, np.cross(V[F[:, 1]] - c, V[F[:, 2]] - c)).sum()
    if vol < 0:
        F = F[:, [0, 2, 1]]
    # colours and skin weights from the original surface
    P, C, ID = sample_surface(emd, R, T, tex, rows)
    trees = [cKDTree(P[ID == j]) for j in range(emd.joint_count)]
    D = np.stack([trees[j].query(V)[0] for j in range(emd.joint_count)], 1)
    near = D.argmin(1)
    allt = cKDTree(P)
    dd, ii = allt.query(V, k=6)
    w = 1.0 / np.maximum(dd, 1.0) ** 2
    same = ID[ii] == near[:, None]                         # colour from the nearest part only
    w = w * np.where(same, 1.0, 1e-3)
    colours = (C[ii] * w[..., None]).sum(1) / w.sum(1, keepdims=True)
    J = np.zeros((len(V), 4), np.int64)
    Wt = np.zeros((len(V), 4))
    for vi in range(len(V)):
        p = near[vi]
        cand = [p] + ([emd.parent[p]] if emd.parent[p] >= 0 else []) + list(emd.children[p])
        dmin = D[vi, p]
        ws = [(max(0.0, 1.0 - (D[vi, q] - dmin) / band) ** 2, q) for q in cand]
        ws = sorted([x for x in ws if x[0] > 1e-3], reverse=True)[:4]
        tot = sum(x[0] for x in ws)
        for k, (wv, q) in enumerate(ws):
            J[vi, k], Wt[vi, k] = q, wv / tot
    infl = np.bincount((Wt > 0.01).sum(1), minlength=5)
    return dict(V=V, F=F, colours=colours, joints=J, weights=Wt, bindR=R, bindT=T, bind_rot=brot,
                stats=dict(vertices=len(V), triangles=len(F), grid=list(dims), voxel=h, blend=blend, band=band,
                           round_sigma=round_sigma, influences={str(k): int(infl[k]) for k in range(1, 5)}))


def skin(weld, R, T):
    """Linear blend skinning with the same joint matrices that move the rigid parts."""
    V = weld["V"]
    out = np.zeros_like(V)
    for k in range(4):
        j = weld["joints"][:, k]
        w = weld["weights"][:, k]
        m = w > 0
        if not m.any():
            continue
        # M_j = World_j(pose) * World_j(bind)^-1
        Rb, Tb = weld["bindR"][j[m]], weld["bindT"][j[m]]
        local = np.einsum("nji,nj->ni", Rb, V[m] - Tb)          # Rb^T (v - Tb)
        posed = np.einsum("nij,nj->ni", R[j[m]], local) + T[j[m]]
        out[m] += w[m, None] * posed
    return out


def welded_item(weld, R, T, colours=None):
    P = skin(weld, R, T)
    Pv = to_view(P)
    F = weld["F"]
    N = vertex_normals(Pv, F[:, [0, 2, 1]])
    cols = weld["colours"] if colours is None else colours
    tris = Pv[F]
    return (tris, N[F], np.zeros((len(F), 3, 2)), cols[F], False)


# ------------------------------------------------------------- game-ready --
# Per-model configuration: the hem layer (a part whose lower region hangs over
# other parts and must stay a separate layer, as in the original, instead of
# fusing with them), its cut height in the bind pose (PSX y, down positive),
# the joints the hem may follow, the head part (rounded more gently).
MODEL_CONFIG = {
    "em1000": dict(hem_part=1, hem_cut=-1770.0, hem_follow=(9, 12), head=2, round_sigma=2.2, head_round=0.35,
                   body_tris=9000, hem_tris=1600, spread={9: 160, 12: 160}, rigid=(), keep=(2,), no_blend=((0, 1),)),
    "em1011": dict(hem_part=1, hem_cut=-1770.0, hem_follow=(9, 12), head=2, round_sigma=2.2, head_round=0.35,
                   body_tris=9000, hem_tris=1600, spread={9: 160, 12: 160}, rigid=(), keep=(2,), no_blend=((0, 1),)),
    # Chris: torso is the root; legs hang from the pelvis (2); arms hang at the
    # sides in the rest pose, so the bind pose lifts them ~80 degrees. Joint 14
    # (the weapon hand, swapped by the weapon file) stays a rigid part. The
    # head and the free hand (11) stay out of the weld: tools/sculpt_chris.py
    # replaces them with a modelled face and a hand with fingers.
    "char10": dict(hem_part=None, head=1, round_sigma=2.0, head_round=0.0, body_tris=11000, hem_tris=0,
                   spread={3: 160, 6: 160, 9: 900, 12: 900}, rigid=(14,), keep=(1, 11),
                   limb_round={9: 0.1, 10: 0.1, 12: 0.1, 13: 0.1}, limb_inflate={9: 5.0, 10: 5.0, 12: 5.0, 13: 5.0}),
}


# Every human model in the game is one of two 15-joint rigs. A model without
# its own entry above takes its rig's defaults: the player rig (Chris, Jill,
# Rebecca, Barry, Wesker and the other S.T.A.R.S., CHAR1x / EM102x) keeps the
# original head exactly and the weapon hand rigid; the zombie rig welds all
# but the head and has no hem unless configured (the coated EM1000/EM1011).
# Jill's scenario files (EM11xx) are the same models as Chris's (EM10xx).
PLAYER_RIG = (-1, 0, 0, 2, 3, 4, 2, 6, 7, 0, 9, 10, 0, 12, 13)
ZOMBIE_RIG = (-1, 0, 1, 1, 3, 4, 1, 6, 7, 0, 9, 10, 0, 12, 13)
PLAYER_DEFAULT = dict(hem_part=None, head=1, round_sigma=2.0, head_round=0.0, body_tris=11000, hem_tris=0,
                      spread={3: 160, 6: 160, 9: 900, 12: 900}, rigid=(14,), keep=(1,),
                      limb_round={9: 0.1, 10: 0.1, 12: 0.1, 13: 0.1}, limb_inflate={9: 5.0, 10: 5.0, 12: 5.0, 13: 5.0})
ZOMBIE_DEFAULT = dict(hem_part=None, head=2, round_sigma=2.2, head_round=0.35, body_tris=9000, hem_tris=0,
                      spread={9: 160, 12: 160}, rigid=(), keep=(2,), no_blend=((0, 1),))


# Jill: her shirt's front and sides are one grey with a drawn seam between
# them, too alike for the default contrast: split those borders as well, or
# the welded faces flip between the two in a sawtooth along each seam
MODEL_CONFIG["char11"] = dict(PLAYER_DEFAULT, seam_contrast=0.04)
MODEL_CONFIG["em1021"] = MODEL_CONFIG["char11"]


def model_config(emd):
    stem = emd.path.stem.lower()
    if stem in MODEL_CONFIG:
        return MODEL_CONFIG[stem]
    if stem.startswith("em11") and "em10" + stem[4:] in MODEL_CONFIG:
        return MODEL_CONFIG["em10" + stem[4:]]
    rig = tuple(int(x) for x in emd.parent[:emd.joint_count])
    if rig == PLAYER_RIG:
        return PLAYER_DEFAULT
    if rig == ZOMBIE_RIG:
        return ZOMBIE_DEFAULT
    raise ValueError(f"{stem}: no game-ready configuration for rig {rig}")


def engine_uvs(emd, export_dir):
    """The exact engine-side UVs and element of every original triangle, from
    the game's own per-joint export (RE1_ENTITY_OBJ_EXPORT_DIR, stage
    "source"): returns per part a list (element, uv corners (3,2), clut row)."""
    stem = emd.path.stem.lower()
    out = []
    for j, part in enumerate(emd.parts):
        off = emd.tmd + 12 + j * 28
        f = Path(export_dir) / f"{stem}_{off:08x}_source.obj"
        if not f.exists():
            out.append(None)
            continue
        lines = f.read_text().splitlines()
        V, T, elem_of = [], [], []
        cur = -1
        for ln in lines:
            if ln.startswith("g element_"):
                cur = int(ln.split("_")[1])
            elif ln.startswith("v "):
                V.append(tuple(round(float(x)) for x in ln.split()[1:4]))
                elem_of.append(cur)
            elif ln.startswith("vt "):
                a, b = map(float, ln.split()[1:3])
                T.append((a, 1.0 - b))
        table = {}
        for k in range(0, len(V), 3):
            key = frozenset(V[k:k + 3])
            table.setdefault(key, []).append((elem_of[k], {V[k + c]: T[k + c] for c in range(3)}))
        rows = []
        for t, tri in enumerate(part["F"]):
            P = [tuple(int(x) for x in (part["V"][i] * [1, -1, 1])) for i in tri]
            hit = table.get(frozenset(P))
            if not hit:
                rows.append(None)
                continue
            e, uvmap = hit[0]
            rows.append((e, np.array([uvmap[q] for q in P]), int(part["clut"][t] - emd.clut_y0)))
        out.append(rows)
    return out


def decimate(V, F, target):
    import fast_simplification
    if len(F) <= target:
        return V, F
    V2, F2 = fast_simplification.simplify(V.astype(np.float64), F.astype(np.int64), 1.0 - target / len(F))
    return np.asarray(V2, float), np.asarray(F2, np.int64)


def orient_outward(V, F):
    c = V.mean(0)
    vol = np.einsum("ij,ij->i", V[F[:, 0]] - c, np.cross(V[F[:, 1]] - c, V[F[:, 2]] - c)).sum()
    return F[:, [0, 2, 1]] if vol < 0 else F


def uv_islands_of(uvs, j):
    """Texture island id per original triangle of part j: triangles that share
    an edge in UV space (same page row) belong together."""
    rows = uvs[j]
    parent = list(range(len(rows)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    edges = {}
    for t, r in enumerate(rows):
        if r is None:
            continue
        e, uv3, row = r
        key = [tuple(np.round(uv3[c] * 4096).astype(int)) for c in range(3)]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            k = (e, row, min(key[a], key[b]), max(key[a], key[b]))
            if k in edges:
                parent[find(t)] = find(edges[k])
            else:
                edges[k] = t
    return [find(t) for t in range(len(rows))]


def island_colours(uvs, islands, tex, rows):
    """Mean atlas colour of every texture island, {(part, island): rgb}."""
    H, W = tex.shape[:2]
    acc = {}
    for j, isl in islands.items():
        for t, r in enumerate(uvs[j]):
            if r is None:
                continue
            _, uv3, row = r
            u, v = uv3.mean(0)
            x = int(np.clip((row + u) / rows * W, 0, W - 1))
            y = int(np.clip(v * H, 0, H - 1))
            acc.setdefault((j, isl[t]), []).append(tex[y, x, :3])
    return {k: np.mean(c, 0) for k, c in acc.items()}


def split_texture_seams(V, F, face_part, face_tri, islands, colour, min_len, min_contrast):
    """Split the faces on both sides of every border between texture islands
    of different colour (a shoulder pad on a shirt, a sleeve on an arm; two
    islands of the same cloth are left alone), edges longer than min_len only:
    a face with three split edges becomes four, two three, one two, so the
    mesh stays watertight."""
    label = [(int(face_part[f]), islands[int(face_part[f])][int(face_tri[f])]) for f in range(len(F))]
    owner, mark = {}, set()
    for f, tri in enumerate(F):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            k = (min(tri[a], tri[b]), max(tri[a], tri[b]))
            if (k in owner and label[owner[k]] != label[f]
                    and np.linalg.norm(colour[label[owner[k]]] - colour[label[f]]) > min_contrast):
                for g in (owner[k], f):
                    for c, d in ((0, 1), (1, 2), (2, 0)):
                        e = (min(F[g][c], F[g][d]), max(F[g][c], F[g][d]))
                        if np.linalg.norm(V[e[0]] - V[e[1]]) > min_len:
                            mark.add(e)
            owner.setdefault(k, f)
    V = list(V)
    mid = {}

    def m(a, b):
        k = (min(a, b), max(a, b))
        if k not in mid:
            mid[k] = len(V)
            V.append(0.5 * (V[a] + V[b]))
        return mid[k]
    out = []
    for tri in F:
        cut = [(min(tri[a], tri[b]), max(tri[a], tri[b])) in mark for a, b in ((0, 1), (1, 2), (2, 0))]
        n = sum(cut)
        if n == 0:
            out.append(tuple(tri))
            continue
        if n == 3:
            a, b, c = tri
            ab, bc, ca = m(a, b), m(b, c), m(c, a)
            out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
            continue
        # rotate: one split edge to (a, b), or the one kept edge to (c, a)
        r = cut.index(True) if n == 1 else (cut.index(False) + 1) % 3
        a, b, c = tri[r], tri[(r + 1) % 3], tri[(r + 2) % 3]
        if n == 1:
            ab = m(a, b)
            out += [(a, ab, c), (ab, b, c)]
        else:
            ab, bc = m(a, b), m(b, c)
            out += [(ab, b, bc), (a, ab, bc), (a, bc, c)]
    return np.array(V, float), np.array(out, np.int64)


def closest_points_bary(P, tris):
    """For each point, the closest of `tris` (index) and the barycentrics of
    the closest point on it."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    best_d = np.full(len(P), np.inf)
    best_t = np.zeros(len(P), np.int64)
    best_b = np.zeros((len(P), 3))
    ab, ac = b - a, c - a
    for t in range(len(tris)):
        ap = P - a[t]
        d00, d01, d11 = ab[t] @ ab[t], ab[t] @ ac[t], ac[t] @ ac[t]
        den = d00 * d11 - d01 * d01
        if den <= 1e-12:
            continue
        d20, d21 = ap @ ab[t], ap @ ac[t]
        v = (d11 * d20 - d01 * d21) / den
        w = (d00 * d21 - d01 * d20) / den
        bary = np.stack([1 - v - w, v, w], 1)
        # outside the triangle: clamp to it (approximately: clip and renormalise,
        # then measure the distance of that point)
        bary = np.clip(bary, 0.0, None)
        bary /= np.maximum(bary.sum(1, keepdims=True), 1e-12)
        q = bary @ tris[t]
        d = np.linalg.norm(P - q, axis=1)
        better = d < best_d
        best_d[better], best_t[better], best_b[better] = d[better], t, bary[better]
    return best_t, best_b


def island_vertex_uvs(V, F, face_part, face_tri, part_tris, uvs, islands):
    """Per face, its three corners' UVs from one UV per (vertex, texture
    island): the vertex's closest point on the island's original triangles
    that share the source's texture row and element. None for faces whose
    island holds no such triangles."""
    groups = {}
    for f in range(len(F)):
        j, t = int(face_part[f]), int(face_tri[f])
        if uvs[j] is None or uvs[j][t] is None:
            continue
        e, _, row = uvs[j][t]
        groups.setdefault((j, islands[j][t], e, row), []).append(f)
    out = [None] * len(F)
    for (j, isl, e, row), faces in groups.items():
        members = [t for t in range(len(part_tris[j]))
                   if islands[j][t] == isl and uvs[j][t] is not None and uvs[j][t][0] == e and uvs[j][t][2] == row]
        if not members:
            continue
        faces = np.array(faces)
        verts = np.unique(F[faces].ravel())
        t_idx, bary = closest_points_bary(V[verts], part_tris[j][members])
        uv3 = np.array([uvs[j][members[k]][1] for k in range(len(members))])
        vuv = np.einsum("ni,nic->nc", bary, uv3[t_idx])
        lookup = dict(zip(verts.tolist(), range(len(verts))))
        for f in faces:
            out[f] = np.array([vuv[lookup[int(v)]] for v in F[f]])
    return out


def clean_texture_sources(fc, fn, area, face_part, face_tri, part_tris, uvs, islands, radius=28.0, passes=3):
    """A face whose source sits on another texture island than most of the
    surface around it (a stray shirt texel on a shoulder pad, the ragged
    stair-step where the collar meets the neck) takes the nearest triangle of
    the surrounding island instead. The vote is over the faces within radius
    that face the same way, weighted by area, so a patch a few faces wide is
    absorbed and island borders come out smooth; a face only moves when its
    own island holds less than a third of the vote."""
    from scipy.spatial import cKDTree
    keys = [(int(face_part[f]), islands[int(face_part[f])][int(face_tri[f])]) for f in range(len(fc))]
    near = cKDTree(fc).query_ball_point(fc, radius)
    for _ in range(passes):
        changed = 0
        for f in range(len(fc)):
            votes, total = {}, 0.0
            for g in near[f]:
                if float(fn[g] @ fn[f]) < 0.3:
                    continue
                votes[keys[g]] = votes.get(keys[g], 0.0) + area[g]
                total += area[g]
            best = max(votes, key=votes.get)
            if best == keys[f] or votes.get(keys[f], 0.0) >= total / 3:
                continue
            j, isl = best
            tris = [t for t in range(len(part_tris[j])) if islands[j][t] == isl and uvs[j][t] is not None]
            if not tris:
                continue
            cent = part_tris[j][tris].mean(1)
            face_part[f] = j
            face_tri[f] = tris[int(np.argmin(np.linalg.norm(cent - fc[f], axis=1)))]
            keys[f] = best
            changed += 1
        if not changed:
            break


def build_game_ready(emd, tex, rows, export_dir, h=10.0, blend=40.0, spread=160.0, band=60.0):
    from scipy.ndimage import gaussian_filter
    from scipy.spatial import cKDTree
    from skimage.measure import marching_cubes
    cfg = model_config(emd)
    uvs = engine_uvs(emd, export_dir)
    brot = bind_rotations(emd, cfg.get("spread", spread))
    R, T = pose(emd, bind_root(emd), brot)
    rigid = set(cfg.get("rigid", ())) | {j for j in range(emd.joint_count) if uvs[j] is None}
    skinned = [j for j in range(emd.joint_count) if j not in rigid]
    part_tris = [(emd.parts[j]["V"] @ R[j].T + T[j])[emd.parts[j]["F"]] for j in range(emd.joint_count)]
    allp = np.vstack([part_tris[j].reshape(-1, 3) for j in skinned])
    origin = allp.min(0) - 6 * h
    dims = tuple(int(x) for x in np.ceil((allp.max(0) + 6 * h - origin) / h))
    far = np.full(dims, 10 * h, np.float32)
    sdf = [signed_distance(voxelize(t, origin, h, dims), h, t, origin) if j in skinned else far
           for j, t in enumerate(part_tris)]
    ys = origin[1] + (np.arange(dims[1]) + 0.5) * h
    Y = ys[None, :, None]
    hem = cfg.get("hem_part")
    keep = set(cfg.get("keep", ()))
    body_parts = [far if j in keep else x for j, x in enumerate(sdf)]
    hem_d = None
    if hem is not None:
        cut = cfg["hem_cut"]
        ov = 40.0
        # The body keeps the hem part down to cut+60, so its rounded lower edge
        # (cut+40..cut+60) sits under the full-size hem; the hem starts at
        # cut-40, inset 6 units (hidden inside the body) until cut+20 and
        # full size from cut+40. No groove, no coplanar surfaces.
        body_parts[hem] = np.maximum(sdf[hem], Y - (cut + 60.0))
        inset = 6.0 * np.clip(1.0 - (Y - (cut + 50.0)) / 10.0, 0.0, 1.0)   # flush from cut+60, where the body ends
        hem_d = np.maximum(sdf[hem] + inset, (cut - ov) - Y)
    for j, grow in cfg.get("limb_inflate", {}).items():
        body_parts[j] = body_parts[j] - grow
    d = np.min(np.stack(body_parts), 0)
    for j in range(1, emd.joint_count):
        # (a joint whose join hides under a cloth layer gets no fillet: the
        # zombie's torso/pelvis fillet flared out at the hem seam)
        if (j in skinned and emd.parent[j] in skinned and j not in keep and emd.parent[j] not in keep
                and (emd.parent[j], j) not in cfg.get("no_blend", ())):
            d = np.minimum(d, smin(body_parts[emd.parent[j]], body_parts[j], blend))
    # rounding: strong on the body, gentle on the head (keeps the face planes)
    sm = gaussian_filter(d, cfg["round_sigma"])
    head_w = np.clip((sdf[cfg["head"]] + 20.0) / 60.0, 0.0, 1.0) if cfg["head"] not in keep else 1.0
    k = cfg["head_round"] + (1 - cfg["head_round"]) * head_w
    # Limbs built from thin boxes lose much more of their section to the
    # rounding than the torso does (Chris's arms kept 85-95% of their area,
    # the chest 99-101%, so the arms read skinny next to the back): they get
    # their own, lighter rounding.
    for j, r in cfg.get("limb_round", {}).items():
        k = np.minimum(k, r + (1 - r) * np.clip((sdf[j] + 20.0) / 60.0, 0.0, 1.0))
    if hem is not None:
        # The hem layer cannot be rounded (blurring erases its thin flap), so the
        # body is not rounded around it either: exact below cut-60 (where the two
        # layers meet on the same exact surface), the rounding fading back in
        # over the 150 units above. A rounded body over an exact hem left a step.
        k = k * np.clip(((cfg["hem_cut"] - 60.0) - Y) / 150.0, 0.0, 1.0)
    d = d + (sm - d) * k
    meshes = []
    Vb, Fb, _, _ = marching_cubes(d, level=0.0, spacing=(h, h, h))
    Vb = Vb + origin
    Fb = orient_outward(Vb, Fb.astype(np.int64))
    Vb, Fb = decimate(taubin(Vb, Fb, 4), Fb, cfg["body_tris"])
    Fb = orient_outward(Vb, Fb)
    meshes.append(("body", Vb, Fb))
    if hem_d is not None:
        # No blur on the hem: it is a thin cloth plate (the back flap is ~2 voxels
        # thick) and blurring its distance field erased it; the exact narrow-band
        # distances already give a smooth surface.
        Vh, Fh, _, _ = marching_cubes(hem_d, level=0.0, spacing=(h, h, h))
        Vh = Vh + origin
        Fh = orient_outward(Vh, Fh.astype(np.int64))
        Vh, Fh = decimate(taubin(Vh, Fh, 3), Fh, cfg["hem_tris"])
        Fh = orient_outward(Vh, Fh)
        meshes.append(("hem", Vh, Fh))
    # nearest original triangle per face (bind pose), from dense samples
    samp_P, samp_part, samp_tri = [], [], []
    tri_n = []
    for j, tri in enumerate(part_tris):
        if j not in skinned:
            continue
        for t, q in enumerate(tri):
            area = 0.5 * np.linalg.norm(np.cross(q[1] - q[0], q[2] - q[0]))
            n = int(np.clip(np.sqrt(area) / 8.0, 1, 40))
            a, b = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
            m = a + b <= n
            u, v = a[m] / n, b[m] / n
            samp_P.append((1 - u - v)[:, None] * q[0] + u[:, None] * q[1] + v[:, None] * q[2])
            samp_part.append(np.full(len(u), j))
            samp_tri.append(np.full(len(u), t))
    samp_P = np.vstack(samp_P)
    samp_part = np.concatenate(samp_part)
    samp_tri = np.concatenate(samp_tri)
    tree_all = cKDTree(samp_P)
    part_trees = [cKDTree(samp_P[samp_part == j]) if j in skinned else None for j in range(emd.joint_count)]
    islands = {j: uv_islands_of(uvs, j) for j in skinned if uvs[j] is not None}
    colour = island_colours(uvs, islands, tex, rows)
    contrast = cfg.get("seam_contrast", 0.15) * float(tex[..., :3].max())
    out_meshes = []
    for name, V, F in meshes:
        # Texture sources, then the faces along a texture border are split and
        # their sources picked again: one source per face draws a border as
        # a zigzag of whole faces (the shoulder pads' edges came out as pale
        # shirt notches), each round halves its steps.
        for rnd in range(cfg.get("seam_refine", 2) + 1):
            fc = V[F].mean(1)
            fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
            face_area = 0.5 * np.linalg.norm(fn, axis=1)
            fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-9)
            dd, ii = tree_all.query(fc, k=64)
            face_part = np.zeros(len(F), np.int64)
            face_tri = np.zeros(len(F), np.int64)
            for f in range(len(F)):
                # Texture source: the original triangle hit by the line through the
                # face centre along its normal (cage-style projection, as a baker
                # does); nearest-point picks the adjacent side near box corners.
                cands = []
                seen = set()
                for s_i in ii[f]:
                    j, t = int(samp_part[s_i]), int(samp_tri[s_i])
                    if (j, t) in seen or (name == "hem" and j != hem) or uvs[j] is None or uvs[j][t] is None:
                        continue
                    seen.add((j, t))
                    cands.append((j, t))
                best, bp, bt = None, None, None
                for j, t in cands:
                    q = part_tris[j][t]
                    tn = np.cross(q[1] - q[0], q[2] - q[0])
                    denom = float(tn @ fn[f])
                    if abs(denom) < 1e-9 * max(np.linalg.norm(tn), 1e-9):
                        continue
                    sdist = float((q[0] - fc[f]) @ tn) / denom
                    if abs(sdist) > 150.0:
                        continue
                    hit = fc[f] + sdist * fn[f]
                    e1, e2, w = q[1] - q[0], q[2] - q[0], hit - q[0]
                    G = np.array([[e1 @ e1, e1 @ e2], [e1 @ e2, e2 @ e2]])
                    if abs(np.linalg.det(G)) < 1e-9:
                        continue
                    b1, b2 = np.linalg.solve(G, [w @ e1, w @ e2])
                    if min(b1, b2, 1 - b1 - b2) < -0.02:
                        continue
                    facing = float(tn @ fn[f]) / max(np.linalg.norm(tn), 1e-9)
                    # a layer under the surface (the shirt under a shoulder pad's
                    # thin edge, which the rounding pulls the surface below) loses
                    # to the layer over it unless clearly closer: the outer one is
                    # what the original shows
                    score = abs(sdist) + (0.0 if facing > 0 else 400.0) + (cfg.get("under_layer", 20.0) if sdist < 0 else 0.0)
                    if best is None or score < best:
                        best, bp, bt = score, j, t
                if bp is None:                                   # no hit: nearest triangle facing the same way
                    for dist, s_i in zip(dd[f], ii[f]):
                        j, t = int(samp_part[s_i]), int(samp_tri[s_i])
                        if (name == "hem" and j != hem) or uvs[j] is None or uvs[j][t] is None:
                            continue
                        q = part_tris[j][t]
                        tn = np.cross(q[1] - q[0], q[2] - q[0])
                        tn /= max(np.linalg.norm(tn), 1e-9)
                        score = dist + 200.0 * max(0.0, 0.3 - float(tn @ fn[f]))
                        if best is None or score < best:
                            best, bp, bt = score, j, t
                if bp is None:
                    for s_i in tree_all.query(fc[f], k=200)[1]:
                        j, t = int(samp_part[s_i]), int(samp_tri[s_i])
                        if uvs[j] is not None and uvs[j][t] is not None and (name != "hem" or j == hem):
                            bp, bt = j, t
                            break
                face_part[f], face_tri[f] = bp, bt
            if rnd == cfg.get("seam_refine", 2):
                break
            V, F = split_texture_seams(V, F, face_part, face_tri, islands, colour, 0.6 * h, contrast)
        N = vertex_normals(V, F)
        clean_texture_sources(fc, fn, face_area, face_part, face_tri, part_tris, uvs, islands)
        # per-corner engine UV. A vertex takes one UV per texture island: its
        # closest point on that island's original triangles, so the faces
        # around it share it and the paint runs on unbroken where the
        # original's box turns a corner (projected per face onto each source
        # triangle's own plane, neighbours on the two sides of a crease
        # jumped apart in a sawtooth). A source without a usable island
        # falls back to that per-face projection.
        corner_uv = np.zeros((len(F), 3, 2))
        face_row = np.zeros(len(F), np.int64)
        face_elem = np.zeros(len(F), np.int64)
        island_uv = island_vertex_uvs(V, F, face_part, face_tri, part_tris, uvs, islands)
        for f in range(len(F)):
            if island_uv[f] is not None:
                e, _, row = uvs[face_part[f]][face_tri[f]]
                corner_uv[f] = island_uv[f]
                face_row[f], face_elem[f] = row, e
                continue
            j, t = face_part[f], face_tri[f]
            e, uv3, row = uvs[j][t]
            q = part_tris[j][t]
            e1, e2 = q[1] - q[0], q[2] - q[0]
            tn = np.cross(e1, e2)
            G = np.array([[e1 @ e1, e1 @ e2], [e1 @ e2, e2 @ e2]])
            for c in range(3):
                pc = V[F[f, c]]
                denom = float(tn @ fn[f])
                if abs(denom) > 1e-9:
                    pc = pc + float((q[0] - pc) @ tn) / denom * fn[f]
                w = pc - q[0]
                b1, b2 = np.linalg.solve(G, [w @ e1, w @ e2]) if abs(np.linalg.det(G)) > 1e-9 else (0.0, 0.0)
                bary = np.clip(np.array([1.0 - b1 - b2, b1, b2]), 0.0, None)
                bary /= max(bary.sum(), 1e-9)
                corner_uv[f, c] = bary @ uv3
            face_row[f], face_elem[f] = row, e
        # skin weights per vertex
        D = np.stack([part_trees[j].query(V)[0] if part_trees[j] is not None else np.full(len(V), np.inf)
                      for j in range(emd.joint_count)], 1)
        J = np.zeros((len(V), 4), np.int64)
        W = np.zeros((len(V), 4))
        for vi in range(len(V)):
            if name == "hem":
                cut = cfg["hem_cut"]
                bottom = max(part_tris[hem][..., 1].max(), cut + 1)
                # Follow the thigh only at the FRONT of the hem (where a swinging
                # leg pushes the cloth) and gently; the back stays with the torso
                # as in the original, so a stride does not hike it up.
                front = float(np.clip((V[vi, 0] - T[hem][0]) / 150.0 + 0.5, 0.0, 1.0))
                a = 0.25 * front * float(np.clip((V[vi, 1] - cut) / (bottom - cut), 0, 1)) ** 1.5
                follow = min(cfg["hem_follow"], key=lambda q: D[vi, q])
                pairs = [(1.0 - a, hem), (a, follow)]
            else:
                p_ = int(D[vi].argmin())
                cand = [q for q in [p_] + ([emd.parent[p_]] if emd.parent[p_] >= 0 else []) + list(emd.children[p_])
                        if q in skinned]
                dmin = D[vi, p_]
                pairs = sorted([(max(0.0, 1.0 - (D[vi, q] - dmin) / band) ** 2, q) for q in cand], reverse=True)
            pairs = [x for x in pairs if x[0] > 1e-3][:4]
            tot = sum(x[0] for x in pairs)
            for k2, (wv, q) in enumerate(pairs):
                J[vi, k2], W[vi, k2] = q, wv / tot
        out_meshes.append(dict(name=name, V=V, F=F, N=N, corner_uv=corner_uv, face_row=face_row,
                               face_elem=face_elem, face_part=face_part, J=J, W=W))
    for j in sorted(keep):
        out_meshes.append(keep_part_mesh(emd, j, part_tris[j], uvs[j]))
    return dict(meshes=out_meshes, bindR=R, bindT=T, bind_rot=brot, config=cfg)


def loop_subdivide(V, F, crease_deg=38.0):
    """One Loop subdivision step; edges sharper than crease_deg and open
    boundary edges stay creases (the original parts are not always closed)."""
    V = np.asarray(V, float)
    F = np.asarray(F, np.int64)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    edges = {}
    for fi, t in enumerate(F):
        for k in range(3):
            a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
            edges.setdefault((min(a, b), max(a, b)), []).append((fi, c))
    crease = {}
    for e, v in edges.items():
        crease[e] = len(v) != 2 or math.degrees(math.acos(np.clip(fn[v[0][0]] @ fn[v[1][0]], -1, 1))) > crease_deg
    nbrs = [set() for _ in V]
    cre = [[] for _ in V]
    for (a, b), c in crease.items():
        nbrs[a].add(b)
        nbrs[b].add(a)
        if c:
            cre[a].append(b)
            cre[b].append(a)
    newV = np.empty_like(V)
    for i in range(len(V)):
        if len(cre[i]) > 2:
            newV[i] = V[i]
        elif len(cre[i]) == 2:
            newV[i] = 0.75 * V[i] + 0.125 * (V[cre[i][0]] + V[cre[i][1]])
        else:
            n = max(len(nbrs[i]), 1)
            beta = (5 / 8 - (3 / 8 + math.cos(2 * math.pi / n) / 4) ** 2) / n
            newV[i] = (1 - n * beta) * V[i] + beta * V[list(nbrs[i])].sum(0)
    mid, pts = {}, list(newV)
    for (a, b), adj in edges.items():
        p = 0.5 * (V[a] + V[b]) if crease[(a, b)] else 0.375 * (V[a] + V[b]) + 0.125 * (V[adj[0][1]] + V[adj[1][1]])
        mid[(a, b)] = len(pts)
        pts.append(p)
    out = []
    for a, b, c in F:
        ab, bc, ca = mid[(min(a, b), max(a, b))], mid[(min(b, c), max(b, c))], mid[(min(c, a), max(c, a))]
        out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
    return np.array(pts), np.array(out, np.int64)


def keep_part_mesh(emd, j, tris, uv_rows, levels=1, crease_deg=38.0):
    """An original part kept as it is (exact per-triangle UVs), smoothed by
    crease-preserving Loop subdivision (`levels` steps; edges sharper than
    crease_deg stay crisp); fully weighted to its own joint. Every new
    triangle keeps its parent's texture mapping, so the paint is exactly the
    original's."""
    part = emd.parts[j]
    V0 = np.vstack([tris[t] for t in range(len(tris))]).reshape(-1, 3)
    # weld the corner positions back into shared vertices (bind pose)
    key = {}
    Fw = np.zeros((len(tris), 3), np.int64)
    Vw = []
    for t in range(len(tris)):
        for c in range(3):
            k = tuple(np.round(tris[t][c], 3))
            if k not in key:
                key[k] = len(Vw)
                Vw.append(tris[t][c])
            Fw[t, c] = key[k]
    Vw = np.array(Vw)
    uv = np.array([uv_rows[t][1] for t in range(len(tris))])         # (n,3,2) per corner
    rows = np.array([uv_rows[t][2] for t in range(len(tris))])
    elems = np.array([uv_rows[t][0] for t in range(len(tris))])
    c = Vw.mean(0)
    vol = np.einsum("ij,ij->i", Vw[Fw[:, 0]] - c, np.cross(Vw[Fw[:, 1]] - c, Vw[Fw[:, 2]] - c)).sum()
    if vol < 0:                                   # to the outward order the writer expects
        Fw = Fw[:, [0, 2, 1]]
        uv = uv[:, [0, 2, 1]]
    V2, F2, uv2 = Vw, Fw, uv
    for _ in range(levels):
        V2, F2 = loop_subdivide(V2, F2, crease_deg)
        nxt = []
        for (a, b, cc) in uv2:
            ab, bc, ca = (a + b) / 2, (b + cc) / 2, (cc + a) / 2
            nxt += [(a, ab, ca), (ab, b, bc), (ca, bc, cc), (ab, bc, ca)]
        uv2 = np.array(nxt)
    rows = np.repeat(rows, 4 ** levels)
    elems = np.repeat(elems, 4 ** levels)
    N = vertex_normals(V2, F2)
    J = np.zeros((len(V2), 4), np.int64)
    J[:, 0] = j
    W = np.zeros((len(V2), 4))
    W[:, 0] = 1.0
    return dict(name=f"part{j}", V=V2, F=F2, N=N, corner_uv=uv2, face_row=rows,
                face_elem=elems, face_part=np.full(len(F2), j), J=J, W=W)


def read_r1mesh(path):
    """An installed rigid part replacement (R1MESH01, as sculpt_chris's
    write_r1mesh writes it): per element its vertices in the part's local
    PSX frame, their normals and engine UVs, and its faces in outward order
    (the file keeps TMD order: reversed)."""
    b = Path(path).read_bytes()
    magic, _, elements = struct.unpack_from("<8sII", b, 0)
    if magic != b"R1MESH01":
        raise ValueError(f"{path}: not an R1MESH01 file")
    o, out = 16, []
    flip = np.array([1.0, -1.0, 1.0])
    for _ in range(elements):
        nv, nt = struct.unpack_from("<II", b, o)
        o += 8
        v = np.frombuffer(b, "<f4", nv * 11, o).reshape(nv, 11).astype(float)
        o += nv * 44
        F = np.frombuffer(b, "<u2", nt * 3, o).reshape(nt, 3).astype(np.int64)[:, ::-1]
        o += nt * 6
        out.append((v[:, :3] * flip, v[:, 3:6] * flip, v[:, 9:11], F))
    if o != len(b):
        raise ValueError(f"{path}: {len(b) - o} trailing bytes")
    return out


def installed_part_mesh(emd, j, R, T, path, uv_rows):
    """Part j as the installed rigid replacement draws it (read_r1mesh):
    the same vertices, normals and UVs in the bind pose, fully on joint j.
    Each element takes the texture row the original part's faces on that
    element use."""
    elements = read_r1mesh(path)
    by_elem = {}
    for elem, _, row in uv_rows:
        by_elem.setdefault(elem, []).append(row)
    common = max((r for rows in by_elem.values() for r in rows), key=[r for rows in by_elem.values() for r in rows].count)
    Vs, Ns, Fs, uvs, fe, fr, n = [], [], [], [], [], [], 0
    for e, (V, N, uv, F) in enumerate(elements):
        Vs.append(V @ R[j].T + T[j])
        Ns.append(N @ R[j].T)
        Fs.append(F + n)
        uvs.append(uv[F])
        rows = by_elem.get(e)
        fe.append(np.full(len(F), e))
        fr.append(np.full(len(F), max(set(rows), key=rows.count) if rows else common))
        n += len(V)
    V, N, F = np.vstack(Vs), np.vstack(Ns), np.vstack(Fs)
    J = np.zeros((len(V), 4), np.int64)
    J[:, 0] = j
    W = np.zeros((len(V), 4))
    W[:, 0] = 1.0
    return dict(name=f"part{j}", V=V, F=F, N=N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12),
                corner_uv=np.vstack(uvs), face_row=np.concatenate(fr), face_elem=np.concatenate(fe),
                face_part=np.full(len(F), j), J=J, W=W)


def build_smooth_parts(emd, export_dir, levels=2, crease_deg=50.0, spread=160.0, parts_dir=None):
    """The game-ready body as the original's own parts: each as the
    installed rigid replacement in parts_dir draws it (installed_part_mesh:
    the refined, sculpted parts the game shows without skinning), else
    subdivided here (keep_part_mesh): its silhouette rounded, hard edges
    (pads, cuffs, boot rims) crisp, its paint exactly the original's -
    nothing welded or re-projected, so no texture border can turn ragged.
    Parts move rigidly on their joints as in 1996. Same layout as
    build_game_ready."""
    cfg = model_config(emd)
    uvs = engine_uvs(emd, export_dir)
    brot = bind_rotations(emd, cfg.get("spread", spread))
    R, T = pose(emd, bind_root(emd), brot)
    rigid = set(cfg.get("rigid", ())) | {j for j in range(emd.joint_count) if uvs[j] is None}
    meshes = []
    for j in range(emd.joint_count):
        if j in rigid or not len(emd.parts[j]["F"]):
            continue
        installed = Path(parts_dir) / f"{emd.path.stem.lower()}_{emd.tmd + 12 + j * 28:08x}.r1mesh" if parts_dir else None
        if installed is not None and installed.exists():
            meshes.append(installed_part_mesh(emd, j, R, T, installed, uvs[j]))
            continue
        tris = (emd.parts[j]["V"] @ R[j].T + T[j])[emd.parts[j]["F"]]
        meshes.append(keep_part_mesh(emd, j, tris, uvs[j], levels, crease_deg))
    return dict(meshes=meshes, bindR=R, bindT=T, bind_rot=brot, config=dict(cfg, body="smooth_parts"))


def game_ready_item(gr, R, T, rows, clay_colour=None):
    """Draw item: skinned (LBS with the same joint matrices), textured with the
    engine UVs mapped onto the prototype atlas (page = clut row)."""
    tris, nrm, uvs = [], [], []
    for m in gr["meshes"]:
        weld = dict(V=m["V"], joints=m["J"], weights=m["W"], bindR=gr["bindR"], bindT=gr["bindT"])
        P = to_view(skin(weld, R, T))
        N = vertex_normals(P, m["F"][:, [0, 2, 1]])
        tris.append(P[m["F"]])
        nrm.append(N[m["F"]])
        u = m["corner_uv"][..., 0] - np.where(m["face_row"] == 1, 0.5, 0.0)[:, None]
        atlas_u = (u + m["face_row"][:, None]) / rows
        uvs.append(np.stack([atlas_u, m["corner_uv"][..., 1]], -1))
    tris, nrm, uvs = np.concatenate(tris), np.concatenate(nrm), np.concatenate(uvs)
    if clay_colour is not None:
        return (tris, nrm, uvs, np.broadcast_to(np.array(clay_colour), tris.shape).copy(), False)
    return (tris, nrm, uvs, np.zeros_like(tris), True)


def rotate_about(p, pivot, axis, angle):
    """p turned by angle (radians, right-handed) about the line through
    pivot along the unit axis (Rodrigues)."""
    v = p - pivot
    c, s_ = np.cos(angle), np.sin(angle)
    return pivot + v * c + np.cross(axis, v) * s_ + axis * (axis @ v) * (1 - c)


# the engine's loader limit (SkinnedEntity.cpp)
MAX_SUBMESHES = 64


def write_r1skin(gr, emd, path):
    """Binary skinned replacement for the engine (little endian):
      'R1SKIN01', u32 joints, u32 tmd_table_offset (file offset of the TMD
      object table: joint j's object entry is at +28*j), u32 submeshes;
      per joint 12 floats: L_j as a 3x4 row-major matrix mapping bind-pose
      PSX coordinates to that joint's engine-local coordinates (y flipped);
      per submesh: u32 part, u32 element (texture source), u32 vertices,
      u32 triangles; vertices: pos[3] normal[3] (bind PSX), uv[2] (engine
      convention), joints[4] (u8), weights[4] (float); u16 indices.
    With virtual joints (gr["virtual"]: the sculpted jaw, lips and eyelids)
    the file is 'R1SKIN02' ('R1SKIN03' when any joint has "aux": each joint
    then also carries aux[3] - the lips' forward slide in the joint's frame,
    a lid's closing angle in aux[0]): a u32 virtual count follows the submesh
    count, the virtual joints' L (their chain's real joint's) follow the
    joints', then per virtual joint u32 parent (a joint or an earlier
    virtual joint's index J + k), u32 kind (1 jaw, 2 lip corners, 3 eyelids,
    4 eyelid curtains: built shut, stretched along the axis by the closure),
    pivot[3], axis[3] in that real joint's engine-local frame; a hinge's axis
    is turned so a positive angle moves its probe (the chin, the upper lid's
    margin) down.
    Virtual joint k is joint index J + k in the vertex weights."""
    import struct as st
    J = emd.joint_count
    L = []
    Fm = np.diag([1.0, -1.0, 1.0])
    for j in range(J):
        Rj, Tj = gr["bindR"][j], gr["bindT"][j]
        A = Fm @ Rj.T
        L.append(np.hstack([A, (-A @ Tj)[:, None]]))
    virtual, roots = [], []
    for v in gr.get("virtual", ()):
        # a virtual joint may ride on an earlier one (the lower lip corners
        # on the jaw); its frame is that chain's real joint's
        root = v["parent"] if v["parent"] < J else roots[v["parent"] - J]
        roots.append(root)
        A, b = L[root][:, :3], L[root][:, 3]
        pivot, axis, probe = A @ v["pivot"] + b, A @ v["axis"], A @ v["probe"] + b
        axis = axis / np.linalg.norm(axis)
        if v["kind"] in (1, 3):                     # hinges; lips and curtains stretch either way
            down = A @ np.array([0.0, 1.0, 0.0])    # PSX y points down
            moved = rotate_about(probe, pivot, axis, 0.1)
            if (moved - probe) @ down < 0:
                axis = -axis
        aux = np.zeros(3)
        if "aux" in v:
            # the lips' slide is a vector (into the joint's frame); a lid's is its angle
            aux = A @ np.asarray(v["aux"], float) if v["kind"] == 2 else np.asarray(v["aux"], float)
        virtual.append((v["parent"], v["kind"], pivot, axis, root, aux))
    subs = []
    for m in gr["meshes"]:
        for row in sorted(set(m["face_row"].tolist())):
            sel = np.flatnonzero(m["face_row"] == row)
            # texture source: the most common (part, element) among these faces
            pe = list(zip(m["face_part"][sel].tolist(), m["face_elem"][sel].tolist()))
            src = max(set(pe), key=pe.count)
            verts, index, remap = [], [], {}
            for f in sel:
                tri = []
                for c in range(3):
                    vi = int(m["F"][f, c])
                    uv = tuple(np.round(m["corner_uv"][f, c], 5))
                    key = (vi, uv)
                    if key not in remap:
                        remap[key] = len(verts)
                        verts.append((vi, uv))
                    tri.append(remap[key])
                index.append(tri[::-1])           # TMD winding (negative volume in PSX coords; verified in game)
            subs.append((src, verts, np.array(index, np.uint16), m))
    if len(subs) > MAX_SUBMESHES:
        raise ValueError(f"{len(subs)} submeshes: the engine loads at most {MAX_SUBMESHES}")
    v3 = any("aux" in v for v in gr.get("virtual", ()))
    with open(path, "wb") as f:
        f.write(b"R1SKIN03" if v3 else b"R1SKIN02" if virtual else b"R1SKIN01")
        f.write(st.pack("<III", J, emd.tmd + 12, len(subs)))
        if virtual:
            f.write(st.pack("<I", len(virtual)))
        for j in range(J):
            f.write(np.asarray(L[j], "<f4").tobytes())
        for _, _, _, _, root, _ in virtual:
            f.write(np.asarray(L[root], "<f4").tobytes())
        for parent, kind, pivot, axis, _, aux in virtual:
            f.write(st.pack("<II", parent, kind))
            f.write(np.asarray(list(pivot) + list(axis) + (list(aux) if v3 else []), "<f4").tobytes())
        for (part, elem), verts, index, m in subs:
            if len(verts) > 65535:
                raise ValueError("submesh too large")
            f.write(st.pack("<IIII", part, elem, len(verts), len(index)))
            buf = bytearray()
            for vi, uv in verts:
                buf += np.asarray(list(m["V"][vi]) + list(m["N"][vi]) + list(uv), "<f4").tobytes()
                buf += bytes(int(x) for x in m["J"][vi])
                buf += np.asarray(m["W"][vi], "<f4").tobytes()
            f.write(bytes(buf))
            f.write(index.astype("<u2").tobytes())
    return dict(submeshes=[dict(part=s[0][0], element=s[0][1], vertices=len(s[1]), triangles=len(s[2])) for s in subs])


# -------------------------------------------------------------------- main --
def clay(item, grey=(0.62, 0.6, 0.57)):
    grey = grey if grey is not None else (0.62, 0.6, 0.57)
    tris, N, uv, cols, textured = item
    return (tris, N, uv, np.broadcast_to(np.array(grey), cols.shape if not textured else tris.shape).copy(), False)


def label(img, text):
    from PIL import Image, ImageDraw
    im = Image.fromarray(img)
    ImageDraw.Draw(im).text((10, 8), text, fill=(235, 235, 235))
    return np.asarray(im)


def run_all(emd, out, tex, rows, report, args):
    from PIL import Image
    import subprocess
    def load_or_build(name, **kw):
        cache = out / name
        if cache.exists() and not args.rebuild:
            z = np.load(cache, allow_pickle=True)
            w = {k: z[k] for k in z.files}
            w["stats"] = json.loads(str(w["stats"]))
            return w
        w = build_welded(emd, tex, rows, h=args.voxel, **kw)
        np.savez_compressed(cache, **{k: (json.dumps(v) if k == "stats" else v) for k, v in w.items()})
        return w
    weld = load_or_build("welded.npz")
    soft = load_or_build("welded-rounded.npz", round_sigma=2.5, smooth=8)
    st = weld["stats"]
    src_tris = sum(len(p["F"]) for p in emd.parts)
    summary = dict(source=str(emd.path), rigid=dict(parts=len(emd.parts), triangles=src_tris,
                   vertices=int(sum(len(p["V"]) for p in emd.parts))), welded=st, rounded=soft["stats"], texture_pages=report)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary["rigid"]), json.dumps(st))
    r = Renderer(480, 660, tex)
    eye34, tgt = (4600, 2100, 5600), (0, 1450, 0)
    clips = emd.clip_table("b")

    def poses_of(c):
        seq = []
        if c >= len(clips):          # story models with only a few clips
            c = 0
        for fi, hold in clips[c]:
            root, rot = emd.frame(fi)
            seq += [(np.array([0.0, root[1], 0.0]), rot)] * max(1, hold & 0xFF)
        return seq

    # 1. bind pose: rigid vs welded, textured and clay, 3/4 view
    R, T = pose(emd, np.array([0.0, -1856.0, 0.0]), weld["bind_rot"])
    rig, wel, sof = rigid_item(emd, R, T, rows), welded_item(weld, R, T), welded_item(soft, R, T)
    row1 = [label(r.frame([rig], eye34, tgt), "original: 15 rigid parts"), label(r.frame([wel], eye34, tgt), "welded + skinned"),
            label(r.frame([sof], eye34, tgt), "welded + rounded")]
    row2 = [label(r.frame([clay(x)], eye34, tgt), n + " (clay)") for x, n in ((rig, "original"), (wel, "welded"), (sof, "rounded"))]
    Image.fromarray(np.vstack([np.hstack(row1), np.hstack(row2)])).save(out / "compare-bind.png")
    # 2. poses from the original clips: rigid vs welded, same joint matrices
    picks = [(5, 0.0), (5, 0.5), (3, 0.5), (1, 0.4)]
    sheet = []
    for c, frac in picks:
        seq = poses_of(c)
        root, rot = seq[int(frac * (len(seq) - 1))]
        R, T = pose(emd, root, rot)
        sheet.append(np.hstack([label(r.frame([rigid_item(emd, R, T, rows)], eye34, tgt), f"original  clip {c}"),
                                label(r.frame([welded_item(weld, R, T)], eye34, tgt), f"welded  clip {c}"),
                                label(r.frame([welded_item(soft, R, T)], eye34, tgt), f"rounded  clip {c}")]))
    Image.fromarray(np.vstack(sheet)).save(out / "compare-poses.png")
    # 3. joint close-ups (shoulder/elbow, hip/knee) in a bent pose, clay and textured
    seq = poses_of(3)
    root, rot = seq[len(seq) // 2]
    R, T = pose(emd, root, rot)
    rig, wel, sof = rigid_item(emd, R, T, rows), welded_item(weld, R, T), welded_item(soft, R, T)
    sh = to_view(T[3][None])[0]
    kn = to_view(T[10][None])[0]
    cu = []
    for focus, eye in ((sh, sh + np.array([1500, 300, -1400])), (kn, kn + np.array([1500, 200, -1500]))):
        cu += [label(r.frame([rig], eye, focus), "original"), label(r.frame([wel], eye, focus), "welded"),
               label(r.frame([sof], eye, focus), "rounded"), label(r.frame([clay(rig)], eye, focus), "original clay"),
               label(r.frame([clay(wel)], eye, focus), "welded clay"), label(r.frame([clay(sof)], eye, focus), "rounded clay")]
    Image.fromarray(np.vstack([np.hstack(cu[0:6]), np.hstack(cu[6:12])])).save(out / "compare-joints.png")
    # 4. animation: the walk clip twice, orbiting camera, rigid | welded
    frames_dir = out / "frames"
    frames_dir.mkdir(exist_ok=True)
    seq = [x for x in poses_of(5) for _ in (0, 1)] * 3 + [x for x in poses_of(3) for _ in (0, 1)] + \
          [x for x in poses_of(1) for _ in (0, 1)] + [x for x in poses_of(10) for _ in (0, 1)]
    for k, (root, rot) in enumerate(seq):
        ang = math.radians(25 + 300 * k / len(seq))
        eye = (7000 * math.sin(ang), 2000, 7000 * math.cos(ang))
        R, T = pose(emd, root, rot)
        img = np.hstack([label(r.frame([rigid_item(emd, R, T, rows)], eye, tgt), "original (15 rigid parts)"),
                         label(r.frame([welded_item(weld, R, T)], eye, tgt), "welded + skinned"),
                         label(r.frame([welded_item(soft, R, T)], eye, tgt), "welded + rounded")])
        Image.fromarray(img).save(frames_dir / f"f{k:04d}.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", str(frames_dir / "f%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(out / "compare-walk.mp4")], check=True)
    for f in frames_dir.glob("f*.png"):
        f.unlink()
    frames_dir.rmdir()
    print("wrote", [str(out / n) for n in ("compare-bind.png", "compare-poses.png", "compare-joints.png", "compare-walk.mp4")])


def skin_items(emd, gr, R, T, rows, clay_colour=None):
    """The game-ready skin plus the parts that stay rigid (as the engine draws it)."""
    covered = set()
    for m in gr["meshes"]:
        covered |= set(np.unique(m["J"][m["W"] > 0]).tolist())
    rest = {j for j in range(emd.joint_count) if j not in covered}
    items = [game_ready_item(gr, R, T, rows, clay_colour)]
    if rest:
        r = rigid_item(emd, R, T, rows, only=rest)
        items.append(clay(r, clay_colour) if clay_colour is not None else r)
    return items


def run_gameready(emd, out, tex, rows, args):
    from PIL import Image
    import pickle
    import subprocess
    stem = emd.path.stem.lower()
    cache = out / f"{stem}-gameready.pkl"
    if cache.exists() and not args.rebuild:
        gr = pickle.loads(cache.read_bytes())
    else:
        gr = (build_smooth_parts(emd, args.engine_export, levels=args.levels, parts_dir=args.parts_dir)
              if args.body == "smooth"
              else build_game_ready(emd, tex, rows, args.engine_export, h=args.voxel))
        cache.write_bytes(pickle.dumps(gr))
    info = write_r1skin(gr, emd, out / f"{stem}.r1skin")
    tris = sum(len(m["F"]) for m in gr["meshes"])
    verts = sum(len(m["V"]) for m in gr["meshes"])
    infl = np.bincount(np.concatenate([(m["W"] > 0.01).sum(1) for m in gr["meshes"]]), minlength=5)
    stats = dict(meshes={m["name"]: dict(triangles=int(len(m["F"])), vertices=int(len(m["V"]))) for m in gr["meshes"]},
                 triangles=int(tris), vertices=int(verts), r1skin=info,
                 influences={str(k): int(infl[k]) for k in range(1, 5)})
    (out / f"{stem}-gameready.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats))
    r = Renderer(480, 660, tex)
    eye34, tgt = (4600, 2100, 5600), (0, 1450, 0)
    clips = emd.clip_table("b")

    def poses_of(c):
        seq = []
        if c >= len(clips):          # story models with only a few clips
            c = 0
        for fi, hold in clips[c]:
            root, rot = emd.frame(fi)
            seq += [(np.array([0.0, root[1], 0.0]), rot)] * max(1, hold & 0xFF)
        return seq

    R, T = pose(emd, bind_root(emd), gr["bind_rot"])
    rig = rigid_item(emd, R, T, rows)
    gam = skin_items(emd, gr, R, T, rows)
    gcl = skin_items(emd, gr, R, T, rows, clay_colour=(0.62, 0.6, 0.57))
    row1 = [label(r.frame([rig], eye34, tgt), f"original: {emd.joint_count} rigid parts, {sum(len(q['F']) for q in emd.parts[:emd.joint_count])} tris"),
            label(r.frame(gam, eye34, tgt), f"game-ready skinned: {tris} tris"),
            label(r.frame([clay(rig)], eye34, tgt), "original (clay)"), label(r.frame(gcl, eye34, tgt), "game-ready (clay)")]
    Image.fromarray(np.hstack(row1)).save(out / f"{stem}-gameready-bind.png")
    if not clips:                    # corpses and scripted story models carry no clips
        return
    # walk poses, front and rear (the hem), textured
    sheet = []
    seq = poses_of(args.walk_clip)
    for frac in (0.0, 0.25, 0.5, 0.75):
        root, rot = seq[int(frac * (len(seq) - 1))]
        R, T = pose(emd, root, rot)
        for eye in (eye34, (-4600, 2100, -5600)):
            sheet.append(np.hstack([label(r.frame([rigid_item(emd, R, T, rows)], eye, tgt), "original"),
                                    label(r.frame(skin_items(emd, gr, R, T, rows), eye, tgt), "game-ready")]))
    Image.fromarray(np.vstack([np.hstack(sheet[i:i + 2]) for i in range(0, len(sheet), 2)])).save(out / f"{stem}-gameready-poses.png")
    # video: original | game-ready textured | game-ready clay
    frames_dir = out / "frames"
    frames_dir.mkdir(exist_ok=True)
    seq = [x for x in poses_of(args.walk_clip) for _ in (0, 1)] * 3
    for c in args.extra_clips:
        seq += [x for x in poses_of(c) for _ in (0, 1)]
    for k, (root, rot) in enumerate(seq):
        ang = math.radians(25 + 300 * k / len(seq))
        eye = (7000 * math.sin(ang), 2000, 7000 * math.cos(ang))
        R, T = pose(emd, root, rot)
        img = np.hstack([label(r.frame([rigid_item(emd, R, T, rows)], eye, tgt), "original (rigid parts)"),
                         label(r.frame(skin_items(emd, gr, R, T, rows), eye, tgt), "game-ready skinned"),
                         label(r.frame(skin_items(emd, gr, R, T, rows, clay_colour=(0.62, 0.6, 0.57)), eye, tgt), "game-ready (clay)")])
        Image.fromarray(img).save(frames_dir / f"f{k:04d}.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", str(frames_dir / "f%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(out / f"{stem}-gameready.mp4")], check=True)
    for f in frames_dir.glob("f*.png"):
        f.unlink()
    frames_dir.rmdir()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emd", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stage", default="all", choices=("rigid", "all", "gameready"))
    ap.add_argument("--voxel", type=float, default=10.0)
    ap.add_argument("--body", default="weld", choices=("weld", "smooth"),
                    help="weld: one remeshed skin (build_game_ready); smooth: the original parts subdivided")
    ap.add_argument("--levels", type=int, default=2, help="subdivision steps for --body smooth")
    ap.add_argument("--parts-dir", help="installed rigid replacements (.r1mesh) the smooth body takes its parts from")
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--engine-export", help="RE1_ENTITY_OBJ_EXPORT_DIR output (stage source) for this model")
    ap.add_argument("--walk-clip", type=int, default=5)
    ap.add_argument("--extra-clips", type=int, nargs="*", default=[3, 1, 10])
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    emd = Emd(args.emd)
    tex, rows, report = atlas(emd, [REPO.parents[2] / "mods/latino"])
    print("joints", emd.joint_count, "parts", len(emd.parts), "texture pages", json.dumps(report))
    if args.stage == "gameready":
        run_gameready(emd, out, tex, rows, args)
        return
    if args.stage == "all":
        run_all(emd, out, tex, rows, report, args)
        return
    from PIL import Image
    r = Renderer(480, 640, tex)
    clips = emd.clip_table("b")
    sheet = []
    for c, frames in enumerate(clips[:12]):
        root, rot = emd.frame(frames[0][0])
        R, T = pose(emd, np.array([0.0, root[1], 0.0]), rot)
        sheet.append(r.frame([rigid_item(emd, R, T, rows)], (4600, 2000, 6000), (0, 1500, 0)))
    Image.fromarray(np.vstack([np.hstack(sheet[i:i + 4]) for i in range(0, 12, 4)])).save(out / "rigid-clips.png")


if __name__ == "__main__":
    main()
