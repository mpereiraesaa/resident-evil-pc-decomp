#!/usr/bin/env python3
"""Remodel the people and creatures from the original designs (docs/REBORN_MODELS.md).

Input: the installed, smoothed originals (assets/hd-models: .r1skin bodies and
.r1mesh parts) and the picture each model is painted with. Output: an .r1skin per model
in <out> (default assets/hd-models/reborn), which the game prefers while
[Display] RebornModels is on. Nothing but our own models goes in.

    build/skin-proto-venv/bin/python tools/reborn_models.py [--out DIR] MODEL...
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl
from scipy.sparse.csgraph import connected_components
from scipy.ndimage import binary_opening, gaussian_filter, grey_closing, map_coordinates
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_skinned_entity as proto  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets/hd-models"
PLAIN, CLOTH, SKIN, LEATHER, METAL, HAIR, FLESH = range(7)      # EntityMaterial (MarniDX.h)


# a vertex; files of version 4 add its material and a tone its picture is multiplied by, and
# version 5 packs all that: normals over 32767, places in the picture and tones over 16384,
# weights over 255
V = np.dtype([("p", "<f4", 3), ("n", "<f4", 3), ("uv", "<f4", 2), ("j", "u1", 4), ("w", "<f4", 4)])
V4 = np.dtype(V.descr + [("m", "<f4"), ("tone", "<f4", 3)])
V5 = np.dtype([("p", "<f4", 3), ("n", "<i2", 3), ("uv", "<i2", 2), ("j", "u1", 4), ("w", "u1", 4),
               ("tone", "<u2", 3), ("m", "u1"), ("zero", "u1")])
PACKED = dict(n=32767, uv=16384, w=255, tone=16384)


def read(path):
    b = Path(path).read_bytes()
    version = b[7] - ord("0")
    layout = {4: V4, 5: V5}.get(version, V)
    unpack = PACKED if version == 5 else {}
    joints, table, count = struct.unpack_from("<3I", b, 8)
    o, virtual = 20, 0
    if version > 1:
        virtual, = struct.unpack_from("<I", b, o)
        o += 4
    bind = np.frombuffer(b, "<f4", (joints + virtual) * 12, o).reshape(-1, 3, 4).copy()
    o += (joints + virtual) * 48
    size = virtual * (32 if version < 3 else 44)
    virt = b[o:o + size]
    o += size
    subs = []
    for _ in range(count):
        part, element, vertices, triangles = struct.unpack_from("<4I", b, o)
        o += 16
        raw = np.frombuffer(b, layout, vertices, o)
        o += vertices * layout.itemsize
        f = np.frombuffer(b, "<u2", triangles * 3, o).reshape(-1, 3).astype(int)
        o += triangles * 6
        v = np.zeros(vertices, V)
        for k in V.names:
            v[k] = raw[k] / unpack[k] if k in unpack else raw[k]
        s = dict(part=part, el=element, v=v, f=f)
        if version >= 4:
            s |= dict(mat=raw["m"].astype(float), tone=raw["tone"] / unpack.get("tone", 1))
        subs.append(s)
    assert o == len(b), path
    return dict(ver=version, J=joints, tab=table, bind=bind, virt=virt, K=virtual, subs=subs)


def write(path, m):
    with open(path, "wb") as f:
        f.write(b"R1SKIN05" + struct.pack("<4I", m["J"], m["tab"], len(m["subs"]), m["K"]))
        f.write(m["bind"].astype("<f4").tobytes() + m["virt"])
        for s in m["subs"]:
            v = np.zeros(len(s["v"]), V5)
            assert len(v) < 65536
            full = {k: s["v"][k] for k in V.names} | dict(tone=np.broadcast_to(s.get("tone", 1.), (len(v), 3)), m=s["mat"])
            for k, a in full.items():
                if k in PACKED:
                    room = np.iinfo(V5[k].base)
                    a = np.round(np.asarray(a, float) * PACKED[k])
                    assert k == "tone" or ((a >= room.min) & (a <= room.max)).all(), (path, k)
                    a = a.clip(room.min, room.max)
                v[k] = a
            f.write(struct.pack("<4I", s["part"], s["el"], len(v), len(s["f"])))
            f.write(v.tobytes() + s["f"].astype("<u2").tobytes())


def weld(subs, eps=.05):
    """(places, triangles, place of each vertex) of the submeshes as one surface."""
    P = np.vstack([s["v"]["p"] for s in subs]).astype(float)
    _, first, inv = np.unique(np.round(P / eps).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel()
    at = np.cumsum([0] + [len(s["v"]) for s in subs])
    F = np.vstack([inv[s["f"] + o] for s, o in zip(subs, at)])
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    return P[first], F, inv


def normals(V, F):
    n = -np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]


def laplacian(V, F, ties=None):
    """The cotangent Laplacian and the area about each place."""
    n = len(V)
    I, J, W = [], [], []
    if ties is not None and len(ties):              # edges that lie together without sharing corners
        a, b = ties.T
        I += [a, b]
        J += [b, a]
        W += [np.full(len(a), 8.)] * 2
    for a, b, c in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
        u, v = V[F[:, a]] - V[F[:, c]], V[F[:, b]] - V[F[:, c]]
        w = .5 * (u * v).sum(1) / np.maximum(np.linalg.norm(np.cross(u, v), axis=1), 1e-6)
        w = np.clip(w, .02, 5)
        I += [F[:, a], F[:, b]]
        J += [F[:, b], F[:, a]]
        W += [w, w]
    A = sp.csr_matrix((np.concatenate(W), (np.concatenate(I), np.concatenate(J))), (n, n))
    size = .5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
    area = np.zeros(n)
    for k in range(3):
        np.add.at(area, F[:, k], size / 3)
    return sp.diags(np.asarray(A.sum(1)).ravel()) - A, np.maximum(area, 1e-3)


def smooth(V, F, sigma, X=None, order=2, ties=None):
    """`X` (the places themselves by default) spread over `sigma` units of the surface. Order 2
    (2S - S^2) rounds edges and keeps the broad shape and size."""
    L, area = laplacian(V, F, ties)
    s = np.broadcast_to(np.asarray(sigma, float), len(V))
    weight = area / np.maximum(s * s / 2, 1e-4)
    solver = sl.splu((sp.diags(weight) + L).tocsc())
    spread = lambda Y: solver.solve(weight[:, None] * Y)
    X = V if X is None else X
    Y = spread(X)
    return Y if order == 1 else Y + spread(X - Y)


def boundary(F):
    edges = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    edges, count = np.unique(edges, axis=0, return_counts=True)
    return np.unique(edges[count == 1])


def finish(subs, V, F, inv, ties=None):
    """Writes places and normals of the welded surface back to its submeshes."""
    N = normals(V, F)
    if ties is not None and len(ties):
        M = N.copy()
        np.add.at(M, ties[:, 0], N[ties[:, 1]])
        np.add.at(M, ties[:, 1], N[ties[:, 0]])
        N = M / np.maximum(np.linalg.norm(M, axis=1), 1e-9)[:, None]
    o = 0
    for s in subs:
        k = inv[o:o + len(s["v"])]
        s["v"]["p"], s["v"]["n"] = V[k], N[k]
        o += len(k)


def page(atlas):
    """Of a page drawn once per palette: palette 0's left half, palette 1's right half."""
    w = atlas.shape[1] // 2
    a = atlas[:, :w].copy()
    a[:, w // 2:] = atlas[:, w + w // 2:]
    return a


def sample(img, uv):
    h, w = img.shape[:2]
    at = [uv[:, 1] * h - .5, uv[:, 0] * w - .5]
    return np.stack([map_coordinates(img[..., c].astype(float), at, order=1, mode="nearest") for c in range(img.shape[2])], 1)


def picture(stem):
    """The model's page as the game lays it out: palette 0 paints the left half, 1 the right."""
    path = next(p for p in (ROOT / "assets/USA/Enemy").iterdir() if p.stem.lower() == stem)
    emd = proto.Emd(path)
    a = np.asarray(proto.atlas(emd, [ROOT / "assets/mods/latino"])[0])
    a = (a * 255 if a.max() <= 1.01 else a).clip(0, 255).astype("u1")[..., :3]
    return emd, page(a) if a.shape[1] == 2 * a.shape[0] else a[:, :a.shape[0]]


bump = lambda x, c, s: np.exp(-((x - c) / s) ** 2)


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def refine(s, longest, curved=0.):
    """Cuts every edge longer than `longest` in half until none is left. The length alone
    decides, so two pieces that meet are cut at the same places. `curved` bends the new
    places off the flat face, towards the curve the normals of its corners describe."""
    for _ in range(6):
        v, f = s["v"], s["f"]
        e = np.sort(np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
        u, at = np.unique(e, axis=0, return_inverse=True)
        at = at.ravel()
        long = np.linalg.norm(v["p"][u[:, 0]] - v["p"][u[:, 1]], axis=1) > longest
        if not long.any():
            return
        a, b = v[u[long, 0]], v[u[long, 1]]
        new = np.zeros(len(a), V)
        for k in ("p", "uv"):
            new[k] = (a[k] + b[k]) / 2
        if curved:
            d = b["p"] - a["p"]
            lean = [(d * q["n"]).sum(1)[:, None] * q["n"] for q in (a, b)]
            lean = (lean[1] - lean[0]) * curved / 8
            most = .09 * np.linalg.norm(d, axis=1)          # a spike's sides stay straight
            lean *= np.minimum(1, most / np.maximum(np.linalg.norm(lean, axis=1), 1e-6))[:, None]
            new["p"] += lean
        n = a["n"] + b["n"]
        new["n"] = n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
        bones = np.zeros((len(a), max(4, int(v["j"].max()) + 1)))
        row = np.arange(len(a))
        for end in (a, b):
            for k in range(4):
                np.add.at(bones, (row, end["j"][:, k]), end["w"][:, k] / 2)
        top = np.argsort(-bones, 1)[:, :4]
        w = np.take_along_axis(bones, top, 1)
        new["j"], new["w"] = top, w / w.sum(1)[:, None]
        number = np.full(len(u), -1)
        number[long] = len(v) + np.arange(len(a))
        m = len(f)
        mid = np.stack([number[at[:m]], number[at[m:2 * m]], number[at[2 * m:]]], 1)
        cuts = (mid >= 0).sum(1)
        out = [f[cuts == 0]]
        for turn in range(3):        # the same cases with each corner first
            g, h = np.roll(f, -turn, 1), np.roll(mid, -turn, 1)
            one = (cuts == 1) & (h[:, 0] >= 0)
            out += [np.stack([g[one, 0], h[one, 0], g[one, 2]], 1), np.stack([h[one, 0], g[one, 1], g[one, 2]], 1)]
            two = (cuts == 2) & (h[:, 2] < 0)
            out += [np.stack([h[two, 0], g[two, 1], h[two, 1]], 1), np.stack([g[two, 0], h[two, 0], h[two, 1]], 1),
                    np.stack([g[two, 0], h[two, 1], g[two, 2]], 1)]
        g, h = f[cuts == 3], mid[cuts == 3]
        out += [np.stack(q, 1) for q in ((g[:, 0], h[:, 0], h[:, 2]), (h[:, 0], g[:, 1], h[:, 1]),
                                         (h[:, 2], h[:, 1], g[:, 2]), (h[:, 0], h[:, 1], h[:, 2]))]
        s["f"] = np.vstack(out)
        s["v"] = np.concatenate([v, new])


class Body:
    """Several submeshes as one surface: shared places, paint and bones."""

    def __init__(self, model, subs, tex):
        self.subs, self.total = subs, max(4, model["J"] + model["K"])
        self.V, self.F, self.inv = weld(subs)
        n = len(self.V)
        count = np.bincount(self.inv)[:, None]
        self.C = np.zeros((n, 3))
        np.add.at(self.C, self.inv, sample(tex, np.vstack([s["v"]["uv"] for s in subs])))
        self.C /= count
        self.W = np.zeros((n, self.total))
        j, w = np.vstack([s["v"]["j"] for s in subs]), np.vstack([s["v"]["w"] for s in subs])
        for k in range(4):
            np.add.at(self.W, (self.inv, j[:, k]), w[:, k])
        self.W /= self.W.sum(1)[:, None]
        self.used = self.W.max(0) > 0
        self.edge = boundary(self.F)
        self.ties = None

    def size(self):
        """For every place the second longest side of the separate piece it belongs to."""
        n = len(self.V)
        e = np.vstack([self.F[:, [0, 1]], self.F[:, [1, 2]]])
        count, piece = connected_components(sp.csr_matrix((np.ones(len(e)), e.T), (n, n)), directed=False)
        lo, hi = np.full((count, 3), 1e9), np.full((count, 3), -1e9)
        np.minimum.at(lo, piece, self.V)
        np.maximum.at(hi, piece, self.V)
        return np.sort(hi - lo, 1)[:, 1][piece]

    def tie(self, reach=14.):
        """Holds together pieces whose edges lie on each other without sharing corners."""
        e = self.edge
        d, k = cKDTree(self.V[e]).query(self.V[e], k=4, distance_upper_bound=reach)
        a = np.repeat(np.arange(len(e)), 3)
        b, ok = k[:, 1:].ravel(), np.isfinite(d[:, 1:].ravel())
        self.ties = np.stack([e[a[ok]], e[b[ok]]], 1)
        self.edge = e[:0]        # a torn hem may round with the rest

    def round(self, sigma, share=.13, hold=50):
        """Rounds the boxes; in and out only, a sideways slide would bend painted straps."""
        V, F = self.V, self.F
        sigma = np.broadcast_to(np.asarray(sigma, float), len(V)).copy()
        if len(self.edge):           # open rims stay where they are
            sigma *= np.clip(cKDTree(V[self.edge]).query(V)[0] / hold, 0, 1)
        sigma = np.minimum(sigma, share * self.size())      # pouches and straps are small
        sigma = np.maximum(sigma, .5)
        N = smooth(V, F, 30, normals(V, F), 1, self.ties)
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
        move = N * ((smooth(V, F, sigma, ties=self.ties) - V) * N).sum(1)[:, None]
        self.V = V + smooth(V, F, 9, move, 1, self.ties)

    def outline(self, own, line, window, around=1.6, along=2.5, close=0., strength=1.):
        """Lays the outermost places of `own` on one smooth outline about `line` (points from
        one end to the other): boxes become round, notches up to `close` long are filled. What
        lies further in (linings, caps) stays. `window(s)` says how much at a length s."""
        P = self.V
        line = np.asarray(line, float)
        seg = np.diff(line, axis=0)
        size = np.linalg.norm(seg, axis=1)
        unit = seg / size[:, None]
        start = np.concatenate([[0], np.cumsum(size)])
        s, k = np.full(len(P), -1e9), np.zeros(len(P), int)
        for i in range(len(seg)):      # the piece a place lies beside
            along_i = (P - line[i]) @ unit[i]
            here = (along_i > 0) | (i == 0)
            s = np.where(here, start[i] + along_i, s)
            k = np.where(here, i, k)
        d = P - (line[k] + unit[k] * (s - start[k])[:, None])
        front = np.array([1., 0, 0])
        side = np.cross(unit[0], front)
        side /= np.linalg.norm(side)
        r, angle = np.linalg.norm(d, axis=1), np.arctan2(d @ side, d @ front)
        ds, na, pad = 12., 40, 20
        ns = int(start[-1] / ds) + 1 + 2 * pad
        row, col = s / ds + pad, (angle / (2 * np.pi) + .5) * na
        # the surface itself, not only its corners
        tri = self.F[own[self.F].all(1)]
        mix = np.random.default_rng(1).dirichlet((1, 1, 1), 24)
        mix = np.vstack([mix, np.eye(3)])
        pts = np.einsum("kc,tcd->tkd", mix, P[tri]).reshape(-1, 3)
        ps, pk = np.full(len(pts), -1e9), np.zeros(len(pts), int)
        for i in range(len(seg)):
            along_i = (pts - line[i]) @ unit[i]
            here = (along_i > 0) | (i == 0)
            ps, pk = np.where(here, start[i] + along_i, ps), np.where(here, i, pk)
        pd = pts - (line[pk] + unit[pk] * (ps - start[pk])[:, None])
        pr, pa = np.linalg.norm(pd, axis=1), np.arctan2(pd @ side, pd @ front)
        pi, pj = (ps / ds + pad).astype(int), ((pa / (2 * np.pi) + .5) * na).astype(int) % na
        ok = (ps / ds + pad >= 0) & (pi < ns)
        grid = np.zeros((ns, na))
        np.maximum.at(grid, (pi[ok], pj[ok]), pr[ok])
        for _ in range(ns):            # places nothing falls on
            hole = grid <= 0
            if not hole.any():
                break
            near = np.maximum(np.roll(grid, 1, 1), np.roll(grid, -1, 1))
            near[1:] = np.maximum(near[1:], grid[:-1])
            near[:-1] = np.maximum(near[:-1], grid[1:])
            grid[hole] = near[hole]
        tile = np.hstack([grid] * 3)
        if close:
            tile = grey_closing(tile, (2 * int(close / 2 / ds) + 1, 1), mode="nearest")
        want = gaussian_filter(tile, (along, around), mode="nearest")
        at = [row - .5, col - .5 + na]
        look = lambda g: map_coordinates(g, at, order=1, mode="nearest")
        have, goal = look(np.hstack([grid] * 3)), look(want)
        outer = step(.55, .82, r / np.maximum(have, 1)) * own * window(s) * strength
        self.V = P + d * ((goal / np.maximum(r, 1) - 1) * outer)[:, None]
        return s

    def join(self, chain, origins, reach=170., soft=80., whole=0., around=1.6):
        """One limb out of the separate pieces of `chain` (three joints): the notch at the
        middle joint is filled and the bones on either side share the bend. `whole` rounds
        the limb over its full length too."""
        a, b, c = chain
        A, B, C = origins[a], origins[b], origins[c]
        ab, bc = np.linalg.norm(B - A), np.linalg.norm(C - B)
        u1, u2 = (B - A) / ab, (C - B) / bc
        own = self.W[:, [a, b]].sum(1) > .5
        upper, lower = self.W[:, a] > .9, self.W[:, b] > .9
        ends = lambda s: step(20, 110, s) * step(ab + bc - 10, ab + bc - 90, s)
        s = self.outline(own, [A, B, C], lambda s: np.maximum(step(reach, reach * .5, np.abs(s - ab)), whole * ends(s)),
                         around, close=reach)
        # where the two pieces overlap each dives under the other on its far side: one clean line
        under = .07 * (upper * step(ab - 12, ab + 30, s) + lower * step(ab + 12, ab - 30, s)) * (np.abs(s - ab) < 260)
        on = (upper | lower) & own
        middle = np.where((s > ab)[:, None], B + u2 * np.maximum((self.V - B) @ u2, 0)[:, None], A + u1 * ((self.V - A) @ u1)[:, None])
        self.V = self.V - (self.V - middle) * (under * on)[:, None]
        # shared bends
        W = self.W
        limb = np.isin(W.argmax(1), chain)
        bend = step(ab - soft, ab + soft, s)
        end = step(ab + bc - 30, ab + bc + 30, s)
        for k, v in ((a, 1 - bend), (b, bend * (1 - end)), (c, bend * end)):
            W[limb, k] = v[limb]
        rest = [k for k in range(W.shape[1]) if k not in chain]
        W[np.ix_(limb, rest)] *= 0

    def fill(self, a, b, origins, end, reach=1.3, whole=0.):
        """Fills the notch between the pieces of two joints and gives them one outline there.
        Lengths are in thicknesses of the thinner piece."""
        own = self.W[:, [a, b]].sum(1) > .5
        A, B = origins[a], origins[b]
        first = self.W[:, a] > .5
        if np.linalg.norm(B - A) < 30:              # the first piece starts where the second does
            A = B - 2 * (B - self.V[first].mean(0)) * -1
        ab, bc = np.linalg.norm(B - A), np.linalg.norm(end - B)
        if min(ab, bc) < 20:
            return
        u1, u2 = (B - A) / ab, (end - B) / bc
        thick = []
        for k, u in ((a, u1), (b, u2)):
            q = self.V[self.W[:, k] > .5] - B
            s = q @ u
            thick.append(np.percentile(np.linalg.norm(q - u * s[:, None], axis=1), 75))
        size = min(thick)
        upper, lower = self.W[:, a] > .9, self.W[:, b] > .9
        room = lambda s: step(0, .5 * size, s) * step(ab + bc, ab + bc - .5 * size, s)
        s = self.outline(own, [A, B, end], lambda s: np.maximum(step(reach * size, .4 * reach * size, np.abs(s - ab)), whole * room(s)),
                         1.6, max(1.5, .15 * size / 12), close=reach * size)
        under = .08 * (upper * step(ab - .1 * size, ab + .25 * size, s) + lower * step(ab + .1 * size, ab - .25 * size, s))
        under *= np.abs(s - ab) < 1.5 * size
        P = self.V
        middle = np.where((s > ab)[:, None], B + u2 * np.maximum((P - B) @ u2, 0)[:, None], A + u1 * ((P - A) @ u1)[:, None])
        self.V = P - (P - middle) * (under * own)[:, None]

    def stem(self, origins, end, strength):
        """A vine: joints one behind the other in a line, round all the way. What a place
        follows depends only on how far along it lies, whichever piece it is on."""
        joints = [0] + [k for k in range(1, len(origins)) if np.linalg.norm(origins[k] - origins[k - 1]) > 30]
        s = self.outline(np.ones(len(self.V), bool), [*origins[joints], end], lambda s: np.ones(len(s)), 9, 2.5,
                         strength=strength)
        start = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(origins[joints], axis=0), axis=1)), [1e9]])
        way = (end - origins[0]) / np.linalg.norm(end - origins[0])
        off = self.V - origins[0] - way * ((self.V - origins[0]) @ way)[:, None]
        thick = np.linalg.norm(off, axis=1)
        piece = self.W.argmax(1)
        self.W[:] = 0
        for n, k in enumerate(joints):
            soft = [.45 * min(start[i + 1] - start[i], start[i] - start[i - 1]) if 0 < i < len(joints) else 1. for i in (n, n + 1)]
            into = step(start[n] - soft[0], start[n] + soft[0], s) if n else 1.
            out = step(start[n + 1] - soft[1], start[n + 1] + soft[1], s)
            self.W[:, k] = into * (1 - out)
            # where two pieces lie over each other, each dives under beyond its own stretch
            own = piece == k
            beyond = np.maximum(start[n] - s, s - start[n + 1]) / np.maximum(np.median(thick[own]), 1)
            self.V[own] -= off[own] * (.05 * step(0, .3, beyond[own]))[:, None]

    def share(self, a, b, origins, soft=.55, reach=1.5):
        """The skin about joint b (child of a) follows both bones, whichever piece it is on."""
        B = origins[b]
        W = self.W
        child = W[:, b] > .5
        if not child.any() or not (W[:, a] > .5).any():
            return
        way = self.V[child].mean(0) - B
        length = np.linalg.norm(way)
        if length < 5:
            return
        way /= length
        q = self.V - B
        s = q @ way
        off = np.linalg.norm(q - way * s[:, None], axis=1)
        size = np.percentile(off[child & (s < .5 * length)], 75) if (child & (s < .5 * length)).any() else length
        near = step(reach * size, .5 * reach * size, np.linalg.norm(q, axis=1))
        both = W[:, a] + W[:, b]
        want = step(-soft * size, soft * size, s)
        part = np.where(both > 0, W[:, b] / np.maximum(both, 1e-9), 0)
        part += (want - part) * near
        W[:, b], W[:, a] = both * part, both * (1 - part)

    def soften(self, sigma):
        """Bends spread over the skin instead of folding at a line."""
        S = np.clip(smooth(self.V, self.F, sigma, self.W, 1, self.ties), 0, None)
        self.W = S / S.sum(1)[:, None]

    def emboss(self, where, height, fine=8, broad=45):
        """What is painted light stands out, what is painted dark lies deeper."""
        light = self.C.mean(1)[:, None]
        rise = smooth(self.V, self.F, fine, light, 1, self.ties) - smooth(self.V, self.F, broad, light, 1, self.ties)
        N = smooth(self.V, self.F, 12, normals(self.V, self.F), 1, self.ties)
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
        self.V = self.V + N * (np.clip(rise[:, 0] / 40, -1, 1) * height * where)[:, None]

    def mask(self, where, sigma=9):
        return np.clip(smooth(self.V, self.F, sigma, where.astype(float)[:, None], 1)[:, 0], 0, 1)

    def lift(self, amount):
        self.V = self.V + normals(self.V, self.F) * np.broadcast_to(amount, len(self.V))[:, None]

    def done(self):
        # A joint the source leaves alone (the hand that holds the gun) is drawn elsewhere, and
        # the game shows no skin that asks for it: the limb before it takes its share.
        for k in range(self.total - 1, 0, -1):
            if not self.used[k]:
                self.W[:, k - 1] += self.W[:, k]
                self.W[:, k] = 0
        finish(self.subs, self.V, self.F, self.inv, self.ties)
        top = np.argsort(-self.W, 1)[:, :4]
        w = np.take_along_axis(self.W, top, 1)
        w /= w.sum(1)[:, None]
        o = 0
        for s in self.subs:
            n = len(s["v"])
            s["v"]["j"], s["v"]["w"] = top[self.inv[o:o + n]], w[self.inv[o:o + n]]
            o += n


def torn_leg(m, emd, tex):
    """The green zombie's right trouser leg: a cloth tube cut into strips at the bottom. The
    smoothed body lost it, which left the foot hanging below a stump."""
    part, B = emd.parts[10], m["bind"][10]
    for s in m["subs"]:                             # scraps of the picture's empty ground
        uv = s["v"]["uv"][s["f"]].mean(1) * 256
        scrap = (uv[:, 0] > 104) & (uv[:, 0] < 128) & (uv[:, 1] > 225) & (uv[:, 1] < 252)
        s["f"] = s["f"][~scrap]
    flip = np.array([1., -1, 1])
    local = part["V"] * flip
    place = (local - B[:, 3] * 1.) @ B[:, :3]
    y = part["V"][:, 1][part["F"]]
    pick = np.where((y.min(1) < 200) & (y.max(1) > 200))[0]
    seen, faces = set(), []
    for k in pick:                                  # each is there twice, once per side
        key = tuple(sorted(part["F"][k]))
        if key not in seen:
            seen.add(key)
            faces.append(k)
    corner = place[part["F"][faces]].reshape(-1, 3)
    v = np.zeros(len(corner), V)
    v["p"], v["uv"] = corner, part["UV"][faces].reshape(-1, 2) / 256
    v["j"][:, 0], v["w"][:, 0] = 10, 1
    f = np.arange(len(corner)).reshape(-1, 3)
    axis = corner.mean(0)
    out = -np.cross(corner[f[:, 1]] - corner[f[:, 0]], corner[f[:, 2]] - corner[f[:, 0]])
    wrong = (out * (corner[f].mean(1) - axis)).sum(1) < 0
    f[wrong] = f[wrong][:, ::-1]
    leg = dict(part=10, el=m["subs"][0]["el"], v=v, f=f)
    refine(leg, 16)
    at = (leg["v"]["uv"][leg["f"]].mean(1) * 256).astype(int).clip(0, 255)
    bright = sample(tex, leg["v"]["uv"])[leg["f"]].mean(2).max(1) > 90
    leg["f"] = leg["f"][(emd.pixels[at[:, 1], at[:, 0]] != 0) & ~bright]       # colour 0 is a hole
    o = origins_of(m)
    down = o[11] - o[10]
    length = np.linalg.norm(down)
    down /= length
    for q in m["subs"]:                             # the shin goes on inside the cloth
        s = (q["v"]["p"] - o[10]) @ down
        rim = (main_joint(q) == 10) & (s > 380) & (s < 540) & (q["v"]["p"][:, 2] * o[10][2] > 0)
        q["v"]["p"] -= (down * (200 * step(540, 470, s) * rim)[:, None]).astype("<f4")
    P = leg["v"]["p"]
    s = (P - o[10]) @ down
    N = P - o[10] - down * s[:, None]
    N /= np.linalg.norm(N, axis=1)[:, None]
    s = s - 190 * step(330, 60, s)                  # up into the knee
    leg["v"]["p"] = P = o[10] + down * s[:, None] + N * (116 + 34 * step(-60, 400, s))[:, None]
    leg["v"]["j"][:, 1] = 9
    leg["v"]["w"][:, 0] = step(-80, 80, s)
    leg["v"]["w"][:, 1] = 1 - leg["v"]["w"][:, 0]
    leg["v"]["n"] = N
    inner = leg["v"].copy()                         # the cloth seen from inside
    inner["p"], inner["n"] = P - 7 * N, -N
    leg["f"] = np.vstack([leg["f"], leg["f"][:, ::-1] + len(P)])
    leg["v"] = np.concatenate([leg["v"], inner])
    return leg


def origins_of(m):
    return -np.einsum("jik,ji->jk", m["bind"][:, :, :3], m["bind"][:, :, 3])


def main_joint(s):
    return s["v"]["j"][np.arange(len(s["v"])), s["v"]["w"].argmax(1)]


def hair_locks(h, P, N, roots, low, high, colour=None, size=1.):
    """Short tufts over the scalp at `roots`; longer towards the forehead, upright on top."""
    rng = np.random.default_rng(3)
    pick = []
    for i in rng.permutation(roots):
        if all(np.linalg.norm(P[i] - P[j]) > (17 if P[i, 1] < high + 40 else 20) for j in pick):
            pick.append(i)
    rows, faces = [], []
    for i in pick:
        p, n = P[i], N[i]
        up, front = step(low, high, p[1]), step(0, 70, p[0])
        way = np.array([-.75 + .55 * front, .35 - .75 * up, np.sign(p[2]) * .1]) + rng.normal(0, .28, 3)
        way -= n * (way @ n)
        way /= np.linalg.norm(way) + 1e-9
        length = rng.uniform(34, 52) * (.62 + .38 * up) * (1 + .35 * front) * size
        wide, side, rise = rng.uniform(12, 17), np.cross(n, way), .30 + .45 * up + .35 * front
        u0 = rng.uniform(.06, .36)
        base = len(rows)
        for a in range(6):
            t = a / 5
            c = p - n * 5 + way * length * t + n * (length * rise * t * (1 - .45 * t))
            ww, thick = wide * (1 - t ** 1.6) * (.75 + .6 * t) + .6, 7 * (1 - t) + .5
            for b in range(6):
                angle = b / 6 * 2 * np.pi
                e = side * np.cos(angle) * ww + n * np.sin(angle) * thick
                nr = side * np.cos(angle) * .5 + n * np.sin(angle) + n * .5
                uv = (u0 + .02 * np.cos(angle), .055 - .045 * t) if colour is None else \
                    colour[i] + (.003 * np.cos(angle), .006 * (.5 - t))
                rows.append((c + e, nr / np.linalg.norm(nr), uv))
        for a in range(5):
            for b in range(6):
                q0, q1 = base + a * 6 + b, base + a * 6 + (b + 1) % 6
                faces += [(q0, q1, q0 + 6), (q1, q1 + 6, q0 + 6)]
    new = np.zeros(len(rows), V)
    for k, name in enumerate(("p", "n", "uv")):
        new[name] = [q[k] for q in rows]
    new["j"][:, 0], new["w"][:, 0] = h["part"], 1
    f = np.array(faces)
    out = -np.cross(new["p"][f[:, 1]] - new["p"][f[:, 0]], new["p"][f[:, 2]] - new["p"][f[:, 0]])
    wrong = (out * new["n"][f].sum(1)).sum(1) < 0
    f[wrong] = f[wrong][:, ::-1]
    h["f"] = np.vstack([h["f"], f + len(h["v"])])
    h["v"] = np.concatenate([h["v"], new])


def chris(m, tex):
    g = bump
    st = step
    body = m["subs"][:2]
    P0, F, inv = weld(body)
    n = len(P0)
    cnt = np.bincount(inv)
    C = np.zeros((n, 3))
    np.add.at(C, inv, sample(tex, np.vstack([s["v"]["uv"] for s in body])))
    C /= cnt[:, None]
    J = np.zeros((n, 19))
    JJ = np.vstack([s["v"]["j"] for s in body])
    WW = np.vstack([s["v"]["w"] for s in body])
    for k in range(4):
        np.add.at(J, (inv, JJ[:, k]), WW[:, k])
    J /= J.sum(1)[:, None]
    arm = J[:, 9:15].sum(1)
    leg = J[:, 3:9].sum(1)
    tor = J[:, 0]
    W = smooth(P0, F, 20 + 38 * arm + 28 * leg + 24 * tor)
    # in and out only: a sideways slide would bend the painted straps
    N0 = smooth(P0, F, 30, normals(P0, F), 1)
    N0 /= np.linalg.norm(N0, axis=1)[:, None]
    W = P0 + N0 * ((W - P0) * N0).sum(1)[:, None]
    W = P0 + smooth(P0, F, 9, W - P0, 1)
    lum = C.mean(1)
    C.max(1) - C.min(1)
    R, G, B = C.T
    M = lambda c, s=9: np.clip(smooth(P0, F, s, c.astype(float)[:, None], 1)[:, 0], 0, 1)
    sleeve = M((arm > 0.5) & (abs(P0[:, 2]) < 660) & (R - B < 45) & (lum > 70))
    M((R - B > 45) & (R > 110))
    vest = M((tor > 0.5) & (P0[:, 1] < -1900) & (lum < 95))
    belt = M((tor + J[:, 2] > 0.5) & (P0[:, 1] > -2060) & (P0[:, 1] < -1650) & (R - B > 18) & (R > 62), 6)
    pad = M((leg > 0.5) & (lum < 48) & (P0[:, 1] > -1250) & (P0[:, 1] < -700))
    # arms: muscle and taper about their middle line
    z = abs(W[:, 2])
    s = np.array([388, 470, 600, 700, 816, 930, 1060, 1190, 1260.0])
    k = np.array([1.0, 1.05, 1.06, 1.0, 0.90, 1.0, 0.93, 0.80, 0.84])
    cx = np.interp(z, [388, 816, 1232], [-75, -85, -85])
    cy = np.interp(z, [388, 816, 1232], [-2503, -2462, -2423])
    r = 1 + (np.interp(z, s, k) - 1) * st(0.3, 0.9, arm)
    W[:, 0] = cx + (W[:, 0] - cx) * r
    W[:, 1] = cy + (W[:, 1] - cy) * r
    # shoulder caps fall with the trapezius instead of standing up as a box corner
    W[:, 1] += 34 * g(z, 455, 95) * st(-2490, -2600, W[:, 1]) * st(0.2, 0.8, arm)
    W[:, 1] -= 26 * g(z, 190, 90) * st(-2380, -2480, W[:, 1]) * tor * st(150, -60, abs(W[:, 0] + 90) - 60)
    # chest: fuller high up, no barrel over the belt
    x = W[:, 0]
    front = st(-40, 120, x) * tor
    W[:, 0] = x * (1 + front * (0.03 * g(W[:, 1], -2230, 120) - 0.24 * g(W[:, 1], -1960, 150)))
    W[:, 2] *= 1 - tor * (0.11 * g(W[:, 1], -1960, 170) + 0.05 * g(W[:, 1], -2300, 170))
    W[:, 0] = np.where(W[:, 0] < -40, -40 + (W[:, 0] + 40) * (1 - 0.12 * tor * g(W[:, 1], -2150, 260)), W[:, 0])
    N = normals(W, F)
    lift = 6 * vest * (1 - 0.8 * g(W[:, 1], -2450, 120)) + 13 * sleeve + 5 * belt + 9 * pad
    W = W + N * lift[:, None]
    # softer bends
    S = smooth(P0, F, 18 + 40 * st(0.02, 0.3, arm) * (z < 900) + 14 * leg, J[:, :15], 1)
    S = np.clip(S, 0, None)
    J2 = np.hstack([S, J[:, 15:]])
    J2 /= J2.sum(1)[:, None]
    top = np.argsort(-J2, 1)[:, :4]
    tw = np.take_along_axis(J2, top, 1)
    tw /= tw.sum(1)[:, None]
    finish(body, W, F, inv)
    o = 0
    for q in body:
        c = len(q["v"])
        q["v"]["j"] = top[inv[o : o + c]]
        q["v"]["w"] = tw[inv[o : o + c]]
        o += c
    # hair: a round crown, then locks
    h = m["subs"][2]
    HV, HF, hi = weld([h])
    hc = np.zeros((len(HV), 3))
    np.add.at(hc, hi, sample(tex, h["v"]["uv"]))
    hc /= np.bincount(hi)[:, None]
    c0 = np.array([-42, -2775, 0.0])
    rad = np.array([134, 152, 113.0])
    d = (HV - c0) / rad
    q = (abs(d) ** 2.25).sum(1) ** (1 / 2.25)
    w = st(-2800, -2862, HV[:, 1])
    HV = HV + (c0 + d / np.maximum(q, 0.3)[:, None] * rad - HV) * w[:, None]
    HV = np.where((HV[:, 1] < -2790)[:, None], smooth(HV, HF, np.where(HV[:, 1] < -2800, 14.0, 0.5)), HV)
    HN = normals(HV, HF)
    dark = hc.mean(1) < 70
    root = np.where(dark & ((HV[:, 1] < -2822) | ((HV[:, 0] < -60) & (HV[:, 1] < -2740))))[0]
    finish([h], HV, HF, hi)
    hair_locks(h, HV, HN, root, -2780, -2890)

    def material(rgb, hand=False):
        r, g_, b_ = rgb.T
        rgb.mean(1)
        k = np.ones(len(rgb))
        k[(r - b_ > 45) & (r > 110)] = 2
        return k

    for i, q in enumerate(m["subs"]):
        c = sample(tex, q["v"]["uv"])
        k = material(c)
        l = c.mean(1)
        p = q["v"]["p"]
        if i < 2:
            low = q["v"]["j"][np.arange(len(k)), q["v"]["w"].argmax(1)]
            r, g_, b_ = c.T
            k[(p[:, 1] > -2080) & (p[:, 1] < -1640) & (r - b_ > 14) & (k == 1)] = 3  # belts
            k[(l < 50) & np.isin(low, (3, 4, 5, 6, 7, 8, 10, 13)) & (b_ >= g_)] = 3  # knee pads, boots, gloves
            k[(l < 62) & (b_ > g_) & np.isin(low, (0, 2))] = 3  # pouches
        if i == 2:
            k[:] = 2
            k[(l < 78) & ((p[:, 1] < -2770) | (p[:, 0] < -70))] = 5
        if i == 3:
            k[l < 60] = 3
        q["mat"] = k


PLAYER, ZOMBIE = dict(legs=((3, 4, 5), (6, 7, 8)), arms=((9, 10, 11), (12, 13, 14)), head=1, torso=(0, 2)), \
    dict(legs=((9, 10, 11), (12, 13, 14)), arms=((3, 4, 5), (6, 7, 8)), head=2, torso=(0, 1))
ZOMBIES = ("em1000", "em1001", "em1011", "em1100", "em1101", "em1111")


def paint_material(rgb, joint, rig, dead=False, place=None, hip=0.):
    """What a place is made of, from its paint and the limb it is on."""
    r, g, b = rgb.T
    light = rgb.mean(1)
    kind = np.full(len(rgb), CLOTH)
    if dead:
        kind[(r - b > 22) & (r > 1.25 * g) & (light < 150)] = FLESH      # raw and bloody
        kind[np.isin(joint, [limb[2] for limb in rig["arms"]]) | (joint == rig["head"])] = FLESH
    else:
        kind[(r - b > 45) & (r > 110)] = SKIN
        hands = [k for limb in rig["arms"] for k in limb[1:]]
        kind[(light < 52) & np.isin(joint, hands)] = LEATHER
        kind[(light < 48) & (joint == rig["torso"][1]) & (place[:, 1] < hip + 20) & (np.ptp(rgb, axis=1) < 16)] = LEATHER    # belts
    feet = [limb[2] for limb in rig["legs"]]
    kind[np.isin(joint, feet)] = LEATHER
    return kind


def head_material(rgb, v):
    """Skin below, hair where it is painted dark or strongly coloured above the brow or behind."""
    r, g, b = rgb.T
    light = rgb.mean(1)
    p = v["p"]
    top, low = p[:, 1].min(), p[:, 1].max()
    at = (p[:, 1] - top) / max(low - top, 1)
    kind = np.full(len(rgb), SKIN)
    kind[(light < 82) & ((at < .45) | (p[:, 0] < np.median(p[:, 0]) - 20))] = HAIR
    kind[(b > r + 6) & (light < 110)] = CLOTH        # Jill's beret
    kind[(light < 50) & (at > .3) & (at < .6) & (p[:, 0] > np.median(p[:, 0]) + 50)] = LEATHER      # dark glasses
    return kind


def soft_face(s, m, tex, emd):
    """Rounds the corners of jaw, cheeks and hair; lids and lips stay as they are."""
    if m["K"] == 0:
        refine(s, 16)
        at = (s["v"]["uv"][s["f"]].mean(1) * 256).astype(int).clip(0, 255)
        s["f"] = s["f"][emd.pixels[at[:, 1], at[:, 0]] != 0]       # colour 0 is a hole
    h = Body(m, [s], tex)
    moving = h.W[:, m["J"] + 1:].sum(1) > .02
    sigma = np.full(len(h.V), 15.)
    if moving.any():
        sigma *= step(6, 40, cKDTree(h.V[moving]).query(h.V)[0])
    shading = np.zeros((len(h.V), 3))
    np.add.at(shading, h.inv, s["v"]["n"])          # the face's own, made to look round
    h.round(sigma)
    h.done()
    soft = smooth(h.V, h.F, np.where(moving, .5, 12.), shading / np.maximum(np.linalg.norm(shading, axis=1), 1e-9)[:, None], 1)
    s["v"]["n"] = (soft / np.maximum(np.linalg.norm(soft, axis=1), 1e-9)[:, None])[h.inv]


def crown(s, tex, tufts):
    """Rounds a flat-topped head of hair and gives it short tufts."""
    P, F, inv = weld([s])
    c = np.zeros((len(P), 3))
    uv = np.zeros((len(P), 2))
    np.add.at(c, inv, sample(tex, s["v"]["uv"]))
    c /= np.bincount(inv)[:, None]
    uv[inv] = s["v"]["uv"]
    top, low = P[:, 1].min(), P[:, 1].max()
    at = (P[:, 1] - top) / (low - top)
    up = at < .3
    middle = np.array([np.median(P[up, 0]), top + .36 * (low - top), 0])
    reach = np.array([np.ptp(P[up, 0]) / 2 + 4, middle[1] - top + 6, np.ptp(P[up, 2]) / 2 + 3])
    d = (P - middle) / reach
    q = (np.abs(d) ** 2.3).sum(1) ** (1 / 2.3)
    w = step(.24, .08, at)
    P = P + (middle + d / np.maximum(q, .3)[:, None] * reach - P) * w[:, None]
    P = np.where((at < .2)[:, None], smooth(P, F, np.where(at < .18, 12., .5)), P)
    N = normals(P, F)
    finish([s], P, F, inv)
    s["mat"] = head_material(sample(tex, s["v"]["uv"]), s["v"])
    hair = np.zeros(len(P), bool)
    hair[inv] = s["mat"] == HAIR
    back = np.median(P[:, 0]) - 30
    if not tufts:
        return
    roots = np.where(hair & ((at < .17) | ((P[:, 0] < back) & (at < .26))))[0]
    n = len(s["v"])
    hair_locks(s, P, N, roots, top + .3 * (low - top), top + .04 * (low - top), uv, tufts)
    s["mat"] = np.concatenate([s["mat"], np.full(len(s["v"]) - n, HAIR)])


def even_tones(m, tex, skip=()):
    """The picture is patchwork: where two of its pieces meet with nearly the same paint, a
    gain per corner brings both to the same colour. Real borders (sleeve to arm) stay."""
    subs = [s for s in m["subs"] if not any(s is k for k in skip)]
    P = np.vstack([s["v"]["p"] for s in subs]).astype(float)
    uv = np.vstack([s["v"]["uv"] for s in subs]).astype(float)
    F, o = [], 0
    for s in subs:
        F.append(s["f"] + o)
        o += len(s["v"])
    F, n = np.vstack(F), len(P)
    # paint just inside the triangles of each corner; right on a seam it is the neighbour's
    tone, count = np.zeros((n, 3)), np.zeros(n)
    middle = uv[F].mean(1)
    for k in range(3):
        for pull in (.25, .5):
            np.add.at(tone, F[:, k], sample(tex, uv[F[:, k]] * (1 - pull) + middle * pull))
            np.add.at(count, F[:, k], 1)
    tone = np.log(np.maximum(tone / np.maximum(count, 1)[:, None], 6))
    # corners in the same place, and corners across an overlap between two pieces
    near = cKDTree(P).query_pairs(2.5, output_type="ndarray")
    kind = np.concatenate([s["mat"] for s in subs])
    part = np.concatenate([np.full(len(s["v"]), i) for i, s in enumerate(subs)])
    d, k = cKDTree(P).query(P, k=24, distance_upper_bound=12)
    a, b = np.repeat(np.arange(n), 23), k[:, 1:].ravel()
    ok = np.isfinite(d[:, 1:].ravel())
    a, b = a[ok], b[ok]
    far = part[a] != part[b]
    pairs = np.vstack([near, np.stack([a[far], b[far]], 1)])
    a, b = pairs.T
    gap = tone[b] - tone[a]
    lids = np.concatenate([(s["v"]["w"] * (s["v"]["j"] > m["J"])).sum(1) for s in subs]) > .02
    same = ~(lids[a] | lids[b]) & (np.abs(gap).max(1) < .55) & (kind[a] == kind[b])
    a, b, gap = a[same], b[same], gap[same]
    e = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    long = np.linalg.norm(P[e[:, 0]] - P[e[:, 1]], axis=1)
    i = np.concatenate([e[:, 0], a])
    j = np.concatenate([e[:, 1], b])
    w = np.concatenate([12 / np.maximum(long, 2), np.full(len(a), 6.)])
    want = np.vstack([np.zeros((len(e), 3)), gap])       # gain[i] - gain[j] = tone[j] - tone[i]
    r = np.arange(len(i))
    D = sp.csr_matrix((np.r_[np.ones(len(i)), -np.ones(len(i))], (np.r_[r, r], np.r_[i, j])), (len(i), n))
    hold = .012                                          # far from a seam the paint stays as it is
    A = (D.T @ sp.diags(w) @ D + hold * sp.eye(n)).tocsc()
    gain = np.exp(np.clip(sl.splu(A).solve(D.T @ (w[:, None] * want)), -.5, .5)).astype("<f4")
    o = 0
    for s in subs:
        s["tone"] = gain[o:o + len(s["v"])]
        o += len(s["v"])


def creature_source(stem, clip=0, frame=0, straight=False):
    """A skinned model out of a creature's rigid parts, standing as in a frame of its own
    animation, or `straight` with no joint turned; each part as the installed replacement draws it, else the original's."""
    emd, tex = picture(stem)
    joints = emd.joint_count
    clips = emd.clip_table("b")
    root, rot = emd.frame(clips[clip][frame][0])
    if straight:
        rot = np.zeros_like(rot)
    R_, T_ = proto.pose(emd, root, rot)
    flip = np.diag([1., -1, 1])
    bind = np.zeros((joints, 3, 4), "<f4")
    subs = []
    for j in range(joints):
        A = flip @ R_[j].T
        bind[j, :, :3], bind[j, :, 3] = A, -A @ T_[j]
        part = emd.parts[j]
        if not len(part["F"]):
            continue
        file = SOURCE / f"{stem}_{emd.tmd + 12 + j * 28:08x}.r1mesh"
        if file.exists():
            pieces = [(v @ R_[j].T + T_[j], n @ R_[j].T, uv, f) for v, n, uv, f in proto.read_r1mesh(file)]
        else:
            pieces = []
            for clut in dict.fromkeys(part["clut"].tolist()):
                k = np.flatnonzero(part["clut"] == clut)
                corner = part["F"][k].reshape(-1)
                n = part["N"][part["FN"][k].reshape(-1)]
                uv = part["UV"][k].reshape(-1, 2) + [128 * (clut - emd.clut_y0), 0]   # the second palette's half
                pieces.append((part["V"][corner] @ R_[j].T + T_[j], n @ R_[j].T, uv / emd.pixels.shape[::-1],
                               np.arange(len(corner)).reshape(-1, 3)))
        for e, (v, n, uv, f) in enumerate(pieces):
            if not len(f):
                continue
            s = np.zeros(len(v), V)
            s["p"], s["n"], s["uv"] = v, n, uv
            s["j"][:, 0], s["w"][:, 0] = j, 1
            out = -np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
            if (out * n[f].sum(1)).sum() < 0:
                f = f[:, ::-1]
            subs.append(dict(part=j, el=e, v=s, f=f))
    return dict(ver=1, J=joints, tab=emd.tmd + 12, bind=bind, virt=b"", K=0, subs=subs), emd, tex


# how each creature is remodelled: the animation frame it is built in, the finest and the
# rounding length, the pairs of joints that are one limb, how far its paint stands out, and
# what it is made of
CREATURES = {
    "em1002": dict(longest=26, round=46, limbs=((5, 6), (7, 8), (9, 10), (10, 11), (12, 13), (13, 14)), height=9, made=FLESH),
    "em1003": dict(longest=60, round=18, limbs=(), height=10, made=HAIR),
    "em1005": dict(longest=18, round=34, curved=.6, limbs=(), height=2, made=HAIR),
    "em1006": dict(longest=32, round=70, limbs=((4, 5), (5, 6), (7, 8), (8, 9), (10, 11), (11, 12), (13, 14), (14, 15)),
                   height=15, made=FLESH),
    "em1007": dict(longest=9, round=12, limbs=(), height=1.2, made=LEATHER),
    "em1009": dict(longest=32, round=50, limbs=((4, 5), (7, 8), (8, 9), (11, 12), (12, 13), (14, 15), (15, 16)), height=10, made=FLESH),
    "em100a": dict(longest=14, round=10, limbs=tuple((k, k + 1) for k in range(0, 9)), height=2, made=LEATHER),
    "em100b": dict(longest=60, round=40, limbs=(), height=12, made=FLESH),
    "em100c": dict(longest=42, round=80, limbs=((3, 4), (6, 7), (9, 10), (10, 11), (12, 13), (13, 14)), height=18, made=FLESH),
    "em100d": dict(longest=110, round=60, limbs=(), height=34, made=LEATHER),
    "em100f": dict(longest=30, round=20, limbs=tuple((k, k + 1) for k in range(0, 14)), height=5, made=LEATHER, stem=.92),
    "em1008": dict(longest=70, round=30, limbs=tuple((k, k + 1) for k in range(0, 15)), height=12, made=LEATHER, stem=.92),
    # Kenneth's body once the zombies have been at it
    "em1029": dict(longest=34, round=34, limbs=((9, 10), (10, 11), (12, 13), (13, 14)), height=10, made=CLOTH, corpse=True),
    "em1014": dict(longest=14, round=9, limbs=(), height=0, made=SKIN),
}
CREATURES |= {"em1004": CREATURES["em1003"], "em1010": CREATURES["em100c"], "em1012": CREATURES["em100d"], "em1015": CREATURES["em1014"]}
CREATURES |= {"em11" + k[4:]: v for k, v in CREATURES.items()}

# pieces a file holds beside its body, drawn in place of some of it: the bulb of Plant 42, the
# bare heart of the Tyrants, the crow's folded wings
SPARES = {
    ("em1008", 17): dict(longest=70, round=150, height=46, made=LEATHER),
    ("em100c", 15): dict(longest=16, round=34, height=6, made=FLESH),
    ("em1003", 20): dict(longest=60, round=18, height=0, made=HAIR, holes=True),
}
SPARES |= {("em1010", 15): SPARES["em100c", 15], ("em1004", 20): SPARES["em1003", 20]}


def cut_holes(s, emd, longest):
    """Colour 0 of the picture is see-through: pieces that show some are cut to shape."""
    hole = binary_opening(emd.pixels == 0, np.ones((2, 2)))      # not for a single dark dot
    size = np.array([hole.shape[1], hole.shape[0]])      # some pictures are only 128 wide
    f = s["f"]
    near = np.zeros(len(f), bool)
    corner = s["v"]["uv"][f] * size
    for a in np.linspace(0, 1, 9):
        for b in np.linspace(0, 1 - a, 7):
            q = corner[:, 0] * (1 - a - b) + corner[:, 1] * a + corner[:, 2] * b
            q = q.astype(int).clip(0, size - 1)
            near |= hole[q[:, 1], q[:, 0]]
    if not near.any():
        return
    whole, torn = dict(s, f=f[~near]), dict(s, f=f[near], v=s["v"].copy())
    refine(torn, longest)
    at = (torn["v"]["uv"][torn["f"]].mean(1) * size).astype(int).clip(0, size - 1)
    torn["f"] = torn["f"][~hole[at[:, 1], at[:, 0]]]
    s["f"] = np.vstack([whole["f"], torn["f"] + len(s["v"])])
    s["v"] = np.concatenate([s["v"], torn["v"]])
    used, back = np.unique(s["f"], return_inverse=True)
    s["v"], s["f"] = s["v"][used], back.reshape(-1, 3)


def sheets(s):
    """Takes the flat two-sided pieces (wings, flaps) out of `s`; None when there are none."""
    V, F, inv = weld([s], 1.)
    F = inv[s["f"]]
    n = -np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    by = {}
    for i, f in enumerate(F):
        for k in range(3):
            by.setdefault((min(f[k], f[k - 1]), max(f[k], f[k - 1])), []).append(i)
    flat = np.zeros(len(F), bool)
    for group in by.values():
        for i in group:
            for j in group:
                flat[i] |= n[i] @ n[j] < -.995
    if not flat.any():
        return None
    corner = s["f"][flat].reshape(-1)
    out = dict(s, v=s["v"][corner].copy(), f=np.arange(len(corner)).reshape(-1, 3))
    out["v"]["n"] = np.repeat(n[flat], 3, axis=0)
    out["v"]["p"] += 1.5 * out["v"]["n"]            # its two sides must not fight for one place
    s["f"] = s["f"][~flat]
    return out


def blend_joints(body, reach):
    """Where the pieces of two joints meet, the light runs on over the seam."""
    N = np.zeros_like(body.V)
    at = 0
    for s in body.subs:
        k = len(s["v"])
        N[body.inv[at:at + k]] = s["v"]["n"]
        at += k
    near = cKDTree(body.V).sparse_distance_matrix(cKDTree(body.V), reach, output_type="coo_matrix").tocsr()
    near.data = 1 - near.data / reach
    near = near.tocoo()
    keep = (N[near.row] * N[near.col]).sum(1) > .2
    near = sp.csr_matrix((near.data[keep], (near.row[keep], near.col[keep])), near.shape)
    own = body.piece
    for _ in range(2):
        mean = near @ N
        mean /= np.maximum(np.linalg.norm(mean, axis=1), 1e-9)[:, None]
        other = np.zeros(len(N))
        for j in np.unique(own):       # how close another joint's piece is
            mine = own == j
            if (~mine).any():
                d = cKDTree(body.V[~mine]).query(body.V[mine])[0]
                other[mine] = step(reach, .2 * reach, d)
        N += (mean - N) * other[:, None]
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
    at = 0
    for s in body.subs:
        k = len(s["v"])
        s["v"]["n"] = N[body.inv[at:at + k]]
        at += k


def creature(stem, c):
    m, emd, tex = creature_source(stem, *c.get("frame", (0, 0)), straight="stem" in c)
    flat = [q for q in map(sheets, m["subs"]) if q]
    m["subs"] = [s for s in m["subs"] if len(s["f"])]
    for s in flat:
        refine(s, c["longest"] * 3)
        cut_holes(s, emd, c["longest"] * .35)
    coarse, F, inv = weld(m["subs"], 1.)
    N = normals(coarse, F)[inv]
    at = np.cumsum([0] + [len(s["v"]) for s in m["subs"]])
    for s, first, last in zip(m["subs"], at, at[1:]):
        s["v"]["n"] = N[first:last]
        refine(s, c["longest"], c.get("curved", 1.))
        cut_holes(s, emd, c["longest"] * .6)
    m["subs"] = [s for s in m["subs"] if len(s["f"])]
    body = Body(m, m["subs"], tex)
    body.piece = body.W.argmax(1)
    body.round(c["round"], .24, .6 * c["longest"])
    o = origins_of(m)
    parent = emd.parent
    child = {p: j for j, p in reversed(list(enumerate(parent))) if p >= 0}
    for a, b in c["limbs"]:
        end = o[child[b]] if b in child else None
        if end is None or np.linalg.norm(end - o[b]) < 30:
            own = body.V[body.W[:, b] > .5]
            end = o[b] + 2 * (own.mean(0) - o[b])
        body.fill(a, b, o, end)
    if c["limbs"]:
        body.round(c["round"] * .5, .2, .6 * c["longest"])
    if "stem" in c:
        body.stem(o, end, c["stem"])
    if c["height"]:
        body.emboss(1, c["height"], c["longest"] * .35, c["longest"] * 1.8)
    if "stem" not in c:
        for b in range(1, m["J"]):
            body.share(parent[b], b, o)
        body.soften(c["longest"] * .5)
    body.done()
    blend_joints(body, c["longest"] * 1.6)
    m["subs"] += flat
    for s in m["subs"]:
        s["mat"] = np.full(len(s["v"]), PLAIN if any(s is q for q in flat) else c["made"])
        if c["made"] == SKIN:
            s["mat"][sample(tex, s["v"]["uv"]).mean(1) < 60] = LEATHER
        if "corpse" in c:
            s["mat"] = paint_material(sample(tex, s["v"]["uv"]), main_joint(s), ZOMBIE, True)
    even_tones(m, tex)
    return m, tex


def spare(stem, piece):
    """One of the SPARES: a model of a single joint, in the piece's own coordinates."""
    c = SPARES[stem, piece]
    emd, tex = picture(stem)
    part = emd.parts[piece]
    flip = np.diag([1., -1, 1])
    bind = np.zeros((1, 3, 4), "<f4")
    bind[0, :, :3] = flip
    corner = part["F"].reshape(-1)
    v = np.zeros(len(corner), V)
    v["p"], v["n"] = part["V"][corner], part["N"][part["FN"].reshape(-1)]
    uv = part["UV"].reshape(-1, 2) + np.repeat(128 * (part["clut"] - emd.clut_y0), 3)[:, None] * [1, 0]
    v["uv"] = uv / emd.pixels.shape[::-1]
    v["w"][:, 0] = 1
    s = dict(part=0, el=0, v=v, f=np.arange(len(v)).reshape(-1, 3))
    m = dict(ver=4, J=1, tab=emd.tmd + 12 + piece * 28, bind=bind, virt=b"", K=0, subs=[s])
    flat = sheets(s)
    if flat:
        refine(flat, c["longest"] * 3)
        cut_holes(flat, emd, c["longest"] * .35)
        m["subs"].append(flat)
    if len(s["f"]):
        coarse, F, inv = weld([s], 1.)
        s["v"]["n"] = normals(coarse, F)[inv]
        refine(s, c["longest"], 1.)
        if "holes" in c:
            cut_holes(s, emd, c["longest"] * .6)
        body = Body(m, [s], tex)
        body.round(c["round"], .24, .6 * c["longest"])
        if c["height"]:
            body.emboss(1, c["height"], c["longest"] * .35, c["longest"] * 1.8)
        body.done()
        s["v"]["j"] = 0
    m["subs"] = [s for s in m["subs"] if len(s["f"])]
    for s in m["subs"]:
        s["mat"] = np.full(len(s["v"]), PLAIN if s is flat else c["made"])
    even_tones(m, tex)
    return m, tex


TWINS = {"em1020": "char10", "em1021": "char11", "em1022": "char12", "em1023": "char13"}     # the same bodies


def person(stem, m, tex, settings, emd):
    dead = stem in ZOMBIES
    rig = ZOMBIE if dead else PLAYER
    o = origins_of(m)
    heads = [s for s in m["subs"] if s["part"] == rig["head"] and s["v"]["w"][main_joint(s) >= 0].size and
             np.isin(main_joint(s), [rig["head"]] + list(range(m["J"], m["J"] + m["K"]))).mean() > .9]
    rest = [s for s in m["subs"] if not any(s is h for h in heads)]
    for s in rest:
        if "longest" in settings:
            refine(s, settings["longest"])
    if stem in ("em1011", "em1111"):
        leg = torn_leg(m, emd, tex)
        leg["mat"] = np.full(len(leg["v"]), CLOTH)
        m["subs"].append(leg)
    body = Body(m, rest, tex)
    if "longest" in settings:
        body.tie()
    W = body.W
    limbs = np.zeros(len(W))
    for chain in rig["legs"] + rig["arms"]:
        limbs += W[:, list(chain[:2])].sum(1)
    ends = W[:, [c[2] for c in rig["legs"] + rig["arms"]]].sum(1)
    body.round(settings.get("torso", 44) * (1 - limbs - ends).clip(0, 1) + settings.get("limb", 20) * limbs + 5 * ends)
    for chain in rig["legs"]:
        body.join(chain, o, whole=settings.get("whole", 0), around=settings.get("around", 1.6))
    for chain in rig["arms"]:
        body.join(chain, o, 140, 60, settings.get("whole", 0), settings.get("around", 1.6))
    if "trunk" in settings:
        low, high, share = settings["trunk"]
        own = body.W[:, list(rig["torso"])].sum(1) > .5
        mid = body.V[own].mean(0)
        body.outline(own, [(mid[0], low, 0), (mid[0], high, 0)],
                     lambda s: step(0, 120, s) * step(low - high, low - high - 160, s), 2.2, 3, strength=share)
    body.round(13 * limbs.clip(0, 1))
    if dead:
        body.emboss(1 - .5 * ends, 13)
    body.soften(16)
    body.done()
    for s in rest:
        s["mat"] = paint_material(sample(tex, s["v"]["uv"]), main_joint(s), rig, dead, s["v"]["p"], o[rig["legs"][0][0]][1] - 130)
    for s in heads:
        if not dead and stem not in ("em1025",):
            soft_face(s, m, tex, emd)
        rgb = sample(tex, s["v"]["uv"])
        s["mat"] = np.full(len(rgb), FLESH) if dead else head_material(rgb, s["v"])
        if dead:
            refine(s, 22)
            s["mat"] = np.full(len(s["v"]), FLESH)
            h = Body(m, [s], tex)
            h.tie()
            h.round(12)
            h.emboss(1, 6, 5, 22)
            h.done()
        elif "crown" in settings:
            crown(s, tex, settings["crown"])


SETTINGS = {k: dict(longest=44, torso=130, limb=34, whole=1, around=2.6) for k in ZOMBIES}
SETTINGS |= {k: dict(longest=44, torso=90, limb=34, whole=1, around=2.4) for k in ("em1025", "em1026")}
SETTINGS |= {"em1027": dict(crown=.5)}


def build(stem):
    if stem in CREATURES:
        return creature(stem, CREATURES[stem])
    if stem in TWINS:
        m, tex = build(TWINS[stem])
        m["tab"] = read(SOURCE / f"{stem}.r1skin")["tab"]
        return m, tex
    m = read(SOURCE / f"{stem}.r1skin")
    emd, tex = picture(stem)
    if stem == "char10":
        chris(m, tex)
    else:
        person(stem, m, tex, SETTINGS.get(stem, {}), emd)
    even_tones(m, tex)
    source = {int(j) for s in read(SOURCE / f"{stem}.r1skin")["subs"] for j in s["v"]["j"][s["v"]["w"] > 0]}
    extra = {int(j) for s in m["subs"] for j in s["v"]["j"][s["v"]["w"] > 0]} - source
    if extra:
        raise SystemExit(f"{stem}: joints {sorted(extra)} are not skinned in the source")
    return m, tex


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("models", nargs="+")
    ap.add_argument("--out", type=Path, default=SOURCE / "reborn")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = [(stem, lambda stem=stem: build(stem)[0]) for stem in args.models]
    for (stem, piece) in SPARES:
        if stem in args.models:
            jobs.append((f"{stem}_{picture(stem)[0].tmd + 12 + piece * 28:08x}", lambda a=(stem, piece): spare(*a)[0]))
    for stem, make in jobs:
        m = make()
        target = args.out / f"{stem}.r1skin"
        part = target.with_suffix(".tmp")
        write(part, m)
        os.replace(part, target)
        print(stem, "triangles", sum(len(s["f"]) for s in m["subs"]))


if __name__ == "__main__":
    main()
