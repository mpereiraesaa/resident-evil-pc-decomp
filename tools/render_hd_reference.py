#!/usr/bin/env python3
"""Render a skinned glTF reference (e.g. the user's private HD Remaster
extraction) with the same software renderer as tools/proto_skinned_entity.py,
for side-by-side comparisons. Read-only on the glTF; nothing is converted or
redistributed.

    render_hd_reference.py GLB --sheet OUT.png            # mid-frame of every clip
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_skinned_entity as proto  # noqa: E402

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Gltf:
    def __init__(self, path):
        self.path = Path(path)
        b = self.path.read_bytes()
        n = struct.unpack_from("<I", b, 12)[0]
        self.j = json.loads(b[20:20 + n])
        o = 20 + n
        m = struct.unpack_from("<I", b, o)[0]
        self.bin = b[o + 8:o + 8 + m]
        self.nodes = self.j["nodes"]
        self.parent = {}
        for i, nd in enumerate(self.nodes):
            for c in nd.get("children", []):
                self.parent[c] = i

    def acc(self, i):
        a = self.j["accessors"][i]
        v = self.j["bufferViews"][a["bufferView"]]
        dt = np.dtype(CT[a["componentType"]])
        k = NC[a["type"]]
        n = a["count"]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = v.get("byteStride", 0) or dt.itemsize * k
        raw = np.frombuffer(self.bin, np.uint8, count=stride * (n - 1) + dt.itemsize * k, offset=off)
        idx = (np.arange(n)[:, None] * stride + np.arange(dt.itemsize * k)[None, :])
        out = raw[idx].copy().view(dt).reshape(n, k).astype(np.float64)
        if a.get("normalized"):
            out = np.maximum(out / np.iinfo(dt).max, -1.0) if np.issubdtype(dt, np.signedinteger) else out / np.iinfo(dt).max
        return out

    def local(self, i, overrides):
        nd = self.nodes[i]
        if "matrix" in nd and i not in overrides:
            return np.array(nd["matrix"]).reshape(4, 4).T
        t = overrides.get(i, {}).get("translation", nd.get("translation", [0, 0, 0]))
        r = overrides.get(i, {}).get("rotation", nd.get("rotation", [0, 0, 0, 1]))
        s = overrides.get(i, {}).get("scale", nd.get("scale", [1, 1, 1]))
        x, y, z, w = r
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M = np.eye(4)
        M[:3, :3] = R * np.array(s)[None, :]
        M[:3, 3] = t
        return M

    def world(self, overrides):
        cache = {}

        def w(i):
            if i not in cache:
                p = self.parent.get(i)
                cache[i] = (w(p) if p is not None else np.eye(4)) @ self.local(i, overrides)
            return cache[i]
        return [w(i) for i in range(len(self.nodes))]

    def clip(self, k):
        return self.j["animations"][k]

    def clip_duration(self, k):
        a = self.clip(k)
        return max(self.j["accessors"][s["input"]]["max"][0] for s in a["samplers"])

    def sample(self, k, t):
        a = self.clip(k)
        out = {}
        for ch in a["channels"]:
            s = a["samplers"][ch["sampler"]]
            times = self.acc(s["input"])[:, 0]
            vals = self.acc(s["output"])
            path = ch["target"]["path"]
            i = int(np.clip(np.searchsorted(times, t) - 1, 0, len(times) - 1))
            i2 = min(i + 1, len(times) - 1)
            u = 0.0 if i2 == i else float(np.clip((t - times[i]) / (times[i2] - times[i]), 0, 1))
            v = vals[i] * (1 - u) + vals[i2] * u
            if path == "rotation":
                if vals[i] @ vals[i2] < 0:
                    v = vals[i] * (1 - u) - vals[i2] * u
                v = v / max(np.linalg.norm(v), 1e-12)
            out.setdefault(ch["target"]["node"], {})[path] = v.tolist()
        return out

    def posed(self, clip=None, t=0.0, skin=0):
        """Skinned triangles per primitive: list of (tris (n,3,3), normals, uvs, material)."""
        W = self.world(self.sample(clip, t) if clip is not None else {})
        sk = self.j["skins"][skin]
        ibm = self.acc(sk["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
        J = np.array([W[n] @ ibm[k] for k, n in enumerate(sk["joints"])])
        prims = []
        for ni, nd in enumerate(self.nodes):
            if "mesh" not in nd or nd.get("skin", -1) != skin:
                continue
            for pr in self.j["meshes"][nd["mesh"]]["primitives"]:
                at = pr["attributes"]
                P = self.acc(at["POSITION"])
                N = self.acc(at["NORMAL"]) if "NORMAL" in at else np.zeros_like(P)
                UV = self.acc(at["TEXCOORD_0"]) if "TEXCOORD_0" in at else np.zeros((len(P), 2))
                JI = self.acc(at["JOINTS_0"]).astype(int)
                WT = self.acc(at["WEIGHTS_0"])
                WT /= np.maximum(WT.sum(1, keepdims=True), 1e-9)
                M = np.einsum("nk,nkij->nij", WT, J[JI])
                Ph = np.einsum("nij,nj->ni", M[:, :3, :3], P) + M[:, :3, 3]
                Nh = np.einsum("nij,nj->ni", M[:, :3, :3], N)
                idx = self.acc(pr["indices"]).astype(int).ravel() if "indices" in pr else np.arange(len(P))
                if pr.get("mode", 4) == 5:            # triangle strip
                    tri = np.stack([idx[:-2], idx[1:-1], idx[2:]], 1)
                    odd = np.arange(len(tri)) % 2 == 1
                    tri[odd] = tri[odd][:, [1, 0, 2]]
                    F = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])]
                else:
                    F = idx[:len(idx) // 3 * 3].reshape(-1, 3)
                prims.append((Ph[F], Nh[F], UV[F], pr.get("material")))
        return prims

    def texture_of(self, material):
        if material is None:
            return None
        m = self.j["materials"][material]
        bc = m.get("pbrMetallicRoughness", {}).get("baseColorTexture")
        if not bc:
            return None
        img = self.j["images"][self.j["textures"][bc["index"]]["source"]]
        return self.path.parent / img["uri"] if "uri" in img else None


class MultiRenderer(proto.Renderer):
    """The prototype renderer with one texture per draw item."""

    def __init__(self, w, h):
        super().__init__(w, h, np.ones((4, 4, 4), np.float32))
        self.cache = {}

    def texture(self, path):
        import moderngl
        from PIL import Image
        if path not in self.cache:
            img = np.asarray(Image.open(path).convert("RGBA"))
            t = self.ctx.texture((img.shape[1], img.shape[0]), 4, img.tobytes())
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = True
            self.cache[path] = t
        return self.cache[path]

    def frame_multi(self, items, eye, target):
        """items: (tris, normals, uvs, cols, textured, texture_or_None)."""
        import moderngl
        self.fbo.use()
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.disable(moderngl.CULL_FACE)
        self.fbo.clear(0.12, 0.13, 0.15, 1.0)
        mvp = self.look(eye, target, aspect=self.size[0] / self.size[1])
        for tris, nrm, uvs, cols, textured, tex in items:
            (tex or self.tex).use(0)
            n = len(tris) * 3
            data = np.hstack([tris.reshape(n, 3), nrm.reshape(n, 3), uvs.reshape(n, 2), cols.reshape(n, 3)]).astype("f4")
            vbo = self.ctx.buffer(data.tobytes())
            vao = self.ctx.vertex_array(self.prog, [(vbo, "3f 3f 2f 3f", "pos", "nrm", "uv", "col")])
            self.prog["mvp"].write(mvp.T.astype("f4").tobytes())
            self.prog["textured"].value = 1 if textured else 0
            self.prog["light"].value = (0.4, 0.8, 0.5)
            vao.render(moderngl.TRIANGLES)
            vbo.release()
            vao.release()
        raw = self.fbo.read(components=3)
        return np.frombuffer(raw, np.uint8).reshape(self.size[1], self.size[0], 3)[::-1]


def hd_items(g, r, clip=None, t=0.0, scale=1.0, yaw=0.0, clay_colour=None):
    """Draw items for the glTF in OG units (scale) facing +X (yaw radians)."""
    c, s = math.cos(yaw), math.sin(yaw)
    Ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    items = []
    for tris, nrm, uvs, mat in g.posed(clip, t):
        T = (tris @ Ry.T) * scale
        Nn = nrm @ Ry.T
        path = g.texture_of(mat)
        if clay_colour is not None or path is None or not path.exists():
            col = np.broadcast_to(np.array(clay_colour or (0.6, 0.6, 0.6)), T.shape).copy()
            items.append((T, Nn, uvs, col, False, None))
        else:
            items.append((T, Nn, uvs, np.zeros_like(T), True, r.texture(str(path))))
    return items


def bounds_of(items):
    P = np.vstack([it[0].reshape(-1, 3) for it in items])
    return P.min(0), P.max(0)


def compare(args):
    """Original rigid | our game-ready skin | HD reference, same height and camera."""
    import pickle
    from PIL import Image, ImageDraw
    emd = proto.Emd(args.emd)
    tex, rows, _ = proto.atlas(emd, [proto.REPO.parents[2] / "mods/latino"])
    gr = pickle.loads(Path(args.gameready).read_bytes())
    g = Gltf(args.glb)
    r = MultiRenderer(560, 760)
    atlas_tex = r.ctx.texture((tex.shape[1], tex.shape[0]), 4, (np.clip(tex, 0, 1) * 255).astype(np.uint8).tobytes())
    import moderngl
    atlas_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    hd_tris = sum(len(p[0]) for p in g.posed())
    gr_tris = sum(len(m["F"]) for m in gr["meshes"])
    og_tris = sum(len(q["F"]) for q in emd.parts[:emd.joint_count])

    def og_items(R, T, clay_colour=None):
        it = proto.rigid_item(emd, R, T, rows)
        it = proto.clay(it, clay_colour) if clay_colour else it
        return [it + (None if clay_colour else atlas_tex,)]

    def ours(R, T, clay_colour=None):
        return [it + (None if clay_colour else atlas_tex,) for it in proto.skin_items(emd, gr, R, T, rows, clay_colour)]

    def place(items, height, ground=0.0):
        lo, hi = bounds_of(items)
        k = height / (hi[1] - lo[1])
        c = (lo + hi) / 2
        out = []
        for it in items:
            t = (it[0] - [c[0], lo[1], c[2]]) * k
            out.append((t,) + it[1:])
        return out

    clay_c = (0.62, 0.6, 0.57)
    Rb, Tb = proto.pose(emd, proto.bind_root(emd), gr["bind_rot"])
    H = 2900.0
    eye34, tgt = (3600, 1700, 4300), (0, 1450, 0)
    eyefront, eyeface = (5200, 1500, 0), ((1500, 2500, 450), (0, 2500, 0))
    rows_img = []
    for title, a, b, c in (
            ("T-pose", og_items(Rb, Tb), ours(Rb, Tb), hd_items(g, r, None, 0.0, 1.0, args.yaw)),
            ("T-pose clay", og_items(Rb, Tb, clay_c), ours(Rb, Tb, clay_c), hd_items(g, r, None, 0.0, 1.0, args.yaw, clay_c))):
        a, b, c = place(a, H), place(b, H), place(c, H)
        rows_img.append([r.frame_multi(a, eye34, tgt), r.frame_multi(b, eye34, tgt), r.frame_multi(c, eye34, tgt)])
    # standing pose: the original's idle clip vs the reference's chosen clip
    clips = emd.clip_table("b")
    root, rot = emd.frame(clips[args.og_clip][0][0])
    R, T = proto.pose(emd, np.array([0.0, root[1], 0.0]), rot)
    t_hd = g.clip_duration(args.hd_clip) * args.hd_time
    a = place(og_items(R, T), H)
    b = place(ours(R, T), H)
    c = place(hd_items(g, r, args.hd_clip, t_hd, 1.0, args.yaw), H)
    rows_img.append([r.frame_multi(a, eyefront, tgt), r.frame_multi(b, eyefront, tgt), r.frame_multi(c, eyefront, tgt)])
    # head and shoulders close-up, front 3/4
    rows_img.append([r.frame_multi(place(og_items(Rb, Tb), H), *eyeface), r.frame_multi(place(ours(Rb, Tb), H), *eyeface),
                     r.frame_multi(place(hd_items(g, r, None, 0.0, 1.0, args.yaw), H), *eyeface)])
    labels = [f"original PS1/PC: {emd.joint_count} rigid parts, {og_tris} tris",
              f"ours, game-ready skinned: {gr_tris} tris",
              f"HD Remaster (reference): {hd_tris} tris"]
    sheet = []
    for row in rows_img:
        tiles = []
        for k, im in enumerate(row):
            im = Image.fromarray(im)
            ImageDraw.Draw(im).text((10, 8), labels[k], fill=(235, 235, 235))
            tiles.append(np.asarray(im))
        sheet.append(np.hstack(tiles))
    Image.fromarray(np.vstack(sheet)).save(args.out)
    print("wrote", args.out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb")
    ap.add_argument("--sheet")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--emd")
    ap.add_argument("--gameready")
    ap.add_argument("--out")
    ap.add_argument("--yaw", type=float, default=math.pi / 2)
    ap.add_argument("--og-clip", type=int, default=0)
    ap.add_argument("--hd-clip", type=int, default=58)
    ap.add_argument("--hd-time", type=float, default=0.5)
    args = ap.parse_args()
    if args.compare:
        compare(args)
        return
    from PIL import Image, ImageDraw
    g = Gltf(args.glb)
    r = MultiRenderer(200, 280)
    rest = np.vstack([p[0].reshape(-1, 3) for p in g.posed()])
    h = rest[:, 1].max() - rest[:, 1].min()
    print("rest height", round(float(h), 3), "bounds", rest.min(0).round(3), rest.max(0).round(3))
    tiles = []
    for k in range(len(g.j["animations"])):
        d = g.clip_duration(k)
        items = hd_items(g, r, k, d / 2, 2900.0 / h)           # game units: the renderer's near plane is 50
        im = Image.fromarray(r.frame_multi(items, (4600, 2000, 5600), (0, 1450, 0)))
        ImageDraw.Draw(im).text((4, 4), f"{k} {g.clip(k).get('name', '')[:14]} {d:.2f}s", fill=(255, 255, 255))
        tiles.append(np.asarray(im))
    while len(tiles) % 10:
        tiles.append(np.zeros_like(tiles[0]))
    Image.fromarray(np.vstack([np.hstack(tiles[i:i + 10]) for i in range(0, len(tiles), 10)])).save(args.sheet)
    print("wrote", args.sheet)


if __name__ == "__main__":
    main()
