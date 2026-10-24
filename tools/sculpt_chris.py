#!/usr/bin/env python3
"""Sculpted detail for the skinned Chris (char10): a modelled face, hands with
fingers and raised gear, on top of the game-ready skin built by
tools/proto_skinned_entity.py (--stage gameready).

The ORIGINAL design stays the source of truth:
  - shapes follow the original parts (head and hair silhouette, hand blocks,
    where the gear is painted), and everything is painted with the original
    texture pages through the engine's own UVs;
  - the skeleton, weights and animation are the original ones.
Anatomy the 1996 model never had (eye sockets, lids, nose, lips, ears,
finger joints) is transferred from a private reference mesh (the user's own
HD Remaster extraction, read-only; nothing from it is copied into the repo)
after fitting it to the landmarks PAINTED on the original texture, so the
painted eyes, mouth and ears land on the sculpted ones.

Frames: "hd" = metres-like frame of the reference (x = character's left,
y up, z forward); the original bind pose is PSX (x forward, y down, z
lateral). psx_to_hd / hd_to_psx convert (a proper rotation, no mirror).

    sculpt_chris.py --emd assets/USA/Enemy/Char10.emd --gameready build/skin-proto/char10-gameready.pkl \\
        --reference <private>/pl00.glb --export-dir build/skin-proto/engine-export \\
        --pages mods/latino --out build/skin-proto/sculpt [--stage face|all]
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_skinned_entity as proto  # noqa: E402

HEAD = 1
PAGE = 1024.0          # the classic HD pages are 1024 px for the 256-byte row (engine u = byte / 256)

# Landmarks painted on Chris's original texture page (row 0), in page pixels
# (1024 px = engine u 1.0). The face is a frontal projection; the ear is on
# the shared side projection (it maps to both sides of the head).
OG_FACE_TEXELS = {
    "eyeR": (67.5, 176), "eyeL": (174, 176), "nose": (120, 240), "mouthR": (77, 286),
    "mouthL": (165, 286), "mouth": (120, 285), "chin": (120, 345), "ear": (305, 200),
}


# ------------------------------------------------------------------ frames --
def psx_to_hd(P):
    P = np.asarray(P, float)
    return np.stack([P[..., 2], -P[..., 1], P[..., 0]], -1)


def hd_to_psx(Q):
    Q = np.asarray(Q, float)
    return np.stack([Q[..., 2], -Q[..., 1], Q[..., 0]], -1)


# ----------------------------------------------------------- mesh helpers --
def weld(V, F, decimals=6):
    key, inv = np.unique(np.round(V, decimals), axis=0, return_inverse=True)
    return key, inv.ravel()[F]


def boundary_vertices(F):
    edges = defaultdict(int)
    for t in F:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            edges[(min(a, b), max(a, b))] += 1
    return np.unique(np.array([e for e, c in edges.items() if c == 1], np.int64).ravel())


def face_areas(V, F):
    return 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)


def closest_on_triangles(P, tris, k_candidates=24):
    """Closest point on a triangle soup for each P: (points, triangle index,
    barycentrics). Candidates from triangle centroids/corners, exact test."""
    cent = np.vstack([tris.mean(1), tris[:, 0], tris[:, 1], tris[:, 2]])
    owner = np.tile(np.arange(len(tris)), 4)
    tree = cKDTree(cent)
    _, cand = tree.query(P, k=min(k_candidates, len(cent)))
    cand = owner[cand]                                            # (m,k)
    a, b, c = tris[cand, 0], tris[cand, 1], tris[cand, 2]         # (m,k,3)
    q = P[:, None, :]
    ab, ac, ap = b - a, c - a, q - a
    d1, d2 = (ab * ap).sum(-1), (ac * ap).sum(-1)
    bp = q - b
    d3, d4 = (ab * bp).sum(-1), (ac * bp).sum(-1)
    cp = q - c
    d5, d6 = (ab * cp).sum(-1), (ac * cp).sum(-1)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    den = np.where(np.abs(va + vb + vc) < 1e-20, 1e-20, va + vb + vc)
    v = vb / den
    w = vc / den
    # region tests (Ericson, Real-Time Collision Detection 5.1.5)
    bary = np.stack([1 - v - w, v, w], -1)
    def setb(mask, b0, b1, b2):
        bary[mask] = np.stack([b0[mask], b1[mask], b2[mask]], -1)
    one, zero = np.ones_like(d1), np.zeros_like(d1)
    m_a = (d1 <= 0) & (d2 <= 0)
    m_b = (d3 >= 0) & (d4 <= d3)
    m_c = (d6 >= 0) & (d5 <= d6)
    tab = d1 / np.where(np.abs(d1 - d3) < 1e-20, 1e-20, d1 - d3)
    m_ab = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
    tac = d2 / np.where(np.abs(d2 - d6) < 1e-20, 1e-20, d2 - d6)
    m_ac = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
    tbc = (d4 - d3) / np.where(np.abs((d4 - d3) + (d5 - d6)) < 1e-20, 1e-20, (d4 - d3) + (d5 - d6))
    m_bc = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)
    setb(m_bc & ~m_ab & ~m_ac, zero, 1 - tbc, tbc)
    setb(m_ac & ~m_ab, 1 - tac, zero, tac)
    setb(m_ab, 1 - tab, tab, zero)
    setb(m_c, zero, zero, one)
    setb(m_b, zero, one, zero)
    setb(m_a, one, zero, zero)
    pts = bary[..., 0:1] * a + bary[..., 1:2] * b + bary[..., 2:3] * c
    d = np.linalg.norm(pts - q, axis=-1)
    best = d.argmin(1)
    r = np.arange(len(P))
    return pts[r, best], cand[r, best], bary[r, best]


def smooth_positions(V, F, radius, samples_per_face=1):
    """Tessellation-independent low-pass of a surface: each vertex moves to the
    area-weighted Gaussian mean of the surface around it."""
    A = face_areas(V, F)
    C = V[F].mean(1)
    tree = cKDTree(C)
    out = np.empty_like(V)
    for i, p in enumerate(V):
        idx = tree.query_ball_point(p, 2.5 * radius)
        if not idx:
            out[i] = p
            continue
        d2 = ((C[idx] - p) ** 2).sum(1)
        w = A[idx] * np.exp(-d2 / (2 * radius * radius))
        out[i] = (w[:, None] * C[idx]).sum(0) / max(w.sum(), 1e-12)
    return out


def similarity(src, dst):
    """Umeyama: s, R, t with dst ~ s R src + t."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    X, Y = src - mu_s, dst - mu_d
    U, S, Vt = np.linalg.svd(Y.T @ X / len(src))
    D = np.eye(3)
    if np.linalg.det(U @ Vt) < 0:
        D[2, 2] = -1
    R = U @ D @ Vt
    s = np.trace(np.diag(S) @ D) / ((X ** 2).sum() / len(src))
    return s, R, mu_d - s * R @ mu_s


class Rbf3:
    """Exact 3D interpolating warp (biharmonic kernel |r| plus affine)."""

    def __init__(self, src, dst):
        n = len(src)
        K = np.linalg.norm(src[:, None] - src[None], axis=-1)
        P = np.hstack([np.ones((n, 1)), src])
        A = np.zeros((n + 4, n + 4))
        A[:n, :n], A[:n, n:], A[n:, :n] = K, P, P.T
        b = np.zeros((n + 4, 3))
        b[:n] = dst - src
        self.src, self.coef = src, np.linalg.solve(A, b)

    def __call__(self, X):
        K = np.linalg.norm(X[:, None] - self.src[None], axis=-1)
        n = len(self.src)
        return X + K @ self.coef[:n] + np.hstack([np.ones((len(X), 1)), X]) @ self.coef[n:]


# ----------------------------------------------------------- the reference --
def reference_bind(glb, node, mats):
    """Skinned bind-pose (rest) meshes of the reference, by material."""
    import render_hd_reference as hdref
    g = hdref.Gltf(glb)
    W = g.world({})
    sk = g.j["skins"][0]
    ibm = g.acc(sk["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    J = np.array([W[n] @ ibm[k] for k, n in enumerate(sk["joints"])])
    out = {}
    for nd in g.nodes:
        if "mesh" not in nd or nd.get("name") != node:
            continue
        for pr in g.j["meshes"][nd["mesh"]]["primitives"]:
            m = g.j["materials"][pr["material"]]["name"].split("__")[1]
            if m not in mats:
                continue
            at = pr["attributes"]
            P = g.acc(at["POSITION"])
            JI = g.acc(at["JOINTS_0"]).astype(int)
            WT = g.acc(at["WEIGHTS_0"])
            WT /= np.maximum(WT.sum(1, keepdims=True), 1e-9)
            M = np.einsum("nk,nkij->nij", WT, J[JI])
            P = np.einsum("nij,nj->ni", M[:, :3, :3], P) + M[:, :3, 3]
            idx = g.acc(pr["indices"]).astype(int).ravel()
            tri = np.stack([idx[:-2], idx[1:-1], idx[2:]], 1)
            odd = np.arange(len(tri)) % 2 == 1
            tri[odd] = tri[odd][:, [1, 0, 2]]
            F = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])]
            o = out.setdefault(m, [[], [], 0])
            o[0].append(P)
            o[1].append(F + o[2])
            o[2] += len(P)
    return {k: weld(np.vstack(v[0]), np.vstack(v[1])) for k, v in out.items()}


def reference_face_landmarks(head_V, head_F, eye_V):
    lm = {}
    for side, s in (("eyeR", -1), ("eyeL", 1)):
        sel = eye_V[eye_V[:, 0] * s > 0]
        lm[side] = sel[sel[:, 2].argmax()]
    mid = head_V[np.abs(head_V[:, 0]) < 0.006]
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    nose = mid[(mid[:, 1] < eye_y - 0.005) & (mid[:, 1] > eye_y - 0.07)]
    lm["nose"] = nose[nose[:, 2].argmax()]
    bv = boundary_vertices(head_F)
    mouth = head_V[bv][(head_V[bv][:, 1] > lm["nose"][1] - 0.08) & (head_V[bv][:, 1] < lm["nose"][1])]
    lm["mouthR"] = mouth[mouth[:, 0].argmin()]
    lm["mouthL"] = mouth[mouth[:, 0].argmax()]
    lm["mouth"] = mouth.mean(0)
    front = mid[(mid[:, 2] > lm["mouth"][2] - 0.035) & (mid[:, 1] < lm["mouth"][1])]
    lm["chin"] = front[front[:, 1].argmin()]
    for side, s in (("earR", -1), ("earL", 1)):
        band = head_V[(head_V[:, 1] > eye_y - 0.06) & (head_V[:, 1] < eye_y + 0.02) & (head_V[:, 0] * s > 0)]
        ext = np.abs(band[:, 0]).max()
        lm[side] = band[np.abs(band[:, 0]) > ext - 0.008].mean(0)
    return lm


# ---------------------------------------------------- the original texture --
def texel_to_surface(tris, uv, texel):
    """All surface points whose engine UV is texel (page px)."""
    p = np.array(texel, float) / PAGE
    hits = []
    for t in range(len(uv)):
        a, b, c = uv[t]
        M = np.array([b - a, c - a]).T
        if abs(np.linalg.det(M)) < 1e-12:
            continue
        l1, l2 = np.linalg.solve(M, p - a)
        if min(l1, l2, 1 - l1 - l2) >= -1e-6:
            hits.append((1 - l1 - l2) * tris[t, 0] + l1 * tris[t, 1] + l2 * tris[t, 2])
    return hits


def original_face_landmarks(tris_hd, uv):
    lm = {}
    for name, texel in OG_FACE_TEXELS.items():
        hits = texel_to_surface(tris_hd, uv, texel)
        if name == "ear":
            for side, s in (("earR", -1), ("earL", 1)):
                lm[side] = next(h for h in hits if h[0] * s > 0)
        else:
            lm[name] = hits[0]
    return lm


def uv_islands(uv, F, tol=2.0 / PAGE):
    """Triangle -> island id; triangles sharing an edge whose UVs agree on
    both sides (within tol: the engine UVs carry sub-texel offsets) belong to
    the same island."""
    parent = list(range(len(F)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    edge = defaultdict(list)
    for t, tri in enumerate(F):
        for k in range(3):
            a, b = int(tri[k]), int(tri[(k + 1) % 3])
            ua, ub = uv[t, k], uv[t, (k + 1) % 3]
            edge[(min(a, b), max(a, b))].append((t, ua, ub) if a < b else (t, ub, ua))
    for sides in edge.values():
        for i in range(len(sides)):
            for j in range(i + 1, len(sides)):
                (t1, a1, b1), (t2, a2, b2) = sides[i], sides[j]
                if np.abs(a1 - a2).max() <= tol and np.abs(b1 - b2).max() <= tol:
                    r1, r2 = find(t1), find(t2)
                    if r1 != r2:
                        parent[r1] = r2
    return np.array([find(t) for t in range(len(F))])


class PaintSource:
    """The original triangles a new surface takes its paint from: their
    bind-pose positions (any frame), engine UVs and UV islands."""

    def __init__(self, tris, uv, islands, reach=200.0):
        self.tris, self.uv, self.islands, self.reach = tris, uv, islands, reach
        a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
        ctr = tris.reshape(-1, 3).mean(0)
        # the original parts are wound inward (TMD order): find which way is out
        self.out_sign = 1.0 if (np.cross(b - a, c - a) * (tris.mean(1) - ctr)).sum() > 0 else -1.0

    def cast(self, P, D):
        """Per point: the source triangle hit along +-D (nearest, facing the
        same way; nearest surface point when nothing is hit) and the
        barycentrics there."""
        a, b, c = self.tris[:, 0], self.tris[:, 1], self.tris[:, 2]
        e1, e2 = b - a, c - a
        sn = self.out_sign * np.cross(e1, e2)
        tri_t = np.full(len(P), -1)
        bary = np.zeros((len(P), 3))
        for s0 in range(0, len(P), 2048):
            p, d = P[s0:s0 + 2048, None], D[s0:s0 + 2048, None]
            h = np.cross(d, e2)
            det = (e1 * h).sum(-1)
            ok = np.abs(det) > 1e-9
            inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
            s = p - a
            u = (s * h).sum(-1) * inv
            q = np.cross(s, e1)
            v = (d * q).sum(-1) * inv
            t = (e2 * q).sum(-1) * inv
            hit = ok & (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1 + 1e-4) & (np.abs(t) <= self.reach)
            facing = (sn * d).sum(-1) > 0
            score = np.where(hit, np.abs(t) + np.where(facing, 0.0, 1e4), np.inf)
            best = score.argmin(1)
            r = np.arange(len(p))
            good = np.isfinite(score[r, best])
            tri_t[s0:s0 + 2048] = np.where(good, best, -1)
            bu, bv = u[r, best], v[r, best]
            bary[s0:s0 + 2048] = np.stack([1 - bu - bv, bu, bv], 1)
        miss = tri_t < 0
        if miss.any():
            _, ti, bb = closest_on_triangles(P[miss], self.tris)
            tri_t[miss], bary[miss] = ti, bb
        bary = np.clip(bary, 0, None)
        return tri_t, bary / np.maximum(bary.sum(1, keepdims=True), 1e-12)

    def plane_bary(self, t, P, D):
        """Barycentrics (unclamped) of P cast along D onto triangle t's plane."""
        q = self.tris[t]
        e1, e2 = q[1] - q[0], q[2] - q[0]
        n = np.cross(e1, e2)
        den = float(n @ D)
        if abs(den) > 1e-9 * np.linalg.norm(n):
            P = P + float((q[0] - P) @ n) / den * D
        G = np.array([[e1 @ e1, e1 @ e2], [e1 @ e2, e2 @ e2]])
        w = P - q[0]
        b1, b2 = np.linalg.solve(G, [w @ e1, w @ e2])
        return np.array([1 - b1 - b2, b1, b2])


def refine(V, F, mark, attrs=()):
    """Conforming red-green refinement of the marked faces: every edge of a
    marked face is split at its midpoint; faces with 1/2/3 split edges become
    2/3/4 triangles (no T-junctions). attrs: per-vertex arrays averaged onto
    the new midpoints."""
    split = {}
    newV = [V]
    new_attr = [[a] for a in attrs]
    n = len(V)
    for f in np.flatnonzero(mark):
        for k in range(3):
            a, b = int(F[f, k]), int(F[f, (k + 1) % 3])
            key = (min(a, b), max(a, b))
            if key not in split:
                split[key] = n
                n += 1
                newV.append(0.5 * (V[a] + V[b])[None])
                for lst, arr in zip(new_attr, attrs):
                    lst.append(0.5 * (arr[a] + arr[b])[None])
    out = []
    parent = []
    for f, (a, b, c) in enumerate(F):
        m = [split.get((min(x, y), max(x, y))) for x, y in ((a, b), (b, c), (c, a))]
        cnt = sum(x is not None for x in m)
        ab, bc, ca = m
        if cnt == 0:
            tris = [(a, b, c)]
        elif cnt == 3:
            tris = [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
        elif cnt == 1:
            if ab is not None:
                tris = [(a, ab, c), (ab, b, c)]
            elif bc is not None:
                tris = [(a, b, bc), (a, bc, c)]
            else:
                tris = [(a, b, ca), (ca, b, c)]
        else:
            if ab is None:                         # bc, ca split
                tris = [(a, b, bc), (a, bc, ca), (ca, bc, c)]
            elif bc is None:                       # ab, ca split
                tris = [(a, ab, ca), (ab, b, c), (ca, ab, c)]
            else:                                  # ab, bc split
                tris = [(a, ab, c), (ab, b, bc), (ab, bc, c)]
        out += tris
        parent += [f] * len(tris)
    return (np.vstack(newV), np.array(out, np.int64), [np.vstack(l) for l in new_attr], np.array(parent))


def paint_mesh(V, F, dirs, source, levels=2, attrs=()):
    """Engine UVs for a new surface from the original part it replaces.

    Each vertex is cast along its smoothed normal onto the original
    triangles. Faces whose corners land in different UV islands are refined
    (levels times) so the island borders get crisp; a face still spanning
    islands takes the island hit by its centre and extends that triangle's
    planar mapping to its other corners (the original pages are painted past
    their island borders), limited so it cannot run away. Returns the refined
    V, F, per-corner UVs, source triangle per face, refined attrs."""
    for _ in range(levels):
        vt, _ = source.cast(V, dirs)
        isl = source.islands[vt][F]
        mark = ~((isl[:, 0] == isl[:, 1]) & (isl[:, 1] == isl[:, 2]))
        if not mark.any():
            break
        V, F, extra, _ = refine(V, F, mark, (dirs,) + tuple(attrs))
        dirs = extra[0] / np.maximum(np.linalg.norm(extra[0], axis=1, keepdims=True), 1e-12)
        attrs = extra[1:]
    vt, vb = source.cast(V, dirs)
    fc = V[F].mean(1)
    fd = dirs[F].mean(1)
    fd /= np.maximum(np.linalg.norm(fd, axis=1, keepdims=True), 1e-12)
    ft, _ = source.cast(fc, fd)
    uv = np.zeros((len(F), 3, 2))
    src = np.zeros(len(F), np.int64)
    for f, tri in enumerate(F):
        isl = source.islands[vt[tri]]
        if isl[0] == isl[1] == isl[2]:
            for c in range(3):
                uv[f, c] = vb[tri[c]] @ source.uv[vt[tri[c]]]
            src[f] = vt[tri[0]]
            continue
        t = ft[f]
        src[f] = t
        for c in range(3):
            if source.islands[vt[tri[c]]] == source.islands[t]:
                uv[f, c] = vb[tri[c]] @ source.uv[vt[tri[c]]]
                continue
            b = source.plane_bary(t, V[tri[c]], dirs[tri[c]])
            b = np.maximum(b, -0.6)
            uv[f, c] = (b / b.sum()) @ source.uv[t]
    return V, F, uv, src, list(attrs)


def cast_out(origins, dirs, tris):
    """Farthest hit of each ray (origin + t dir, t > 0) on a triangle soup;
    NaN where nothing is hit. Farthest, so a ray leaving through a fold
    still ends on the outer silhouette."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    e1, e2 = b - a, c - a
    out = np.full((len(origins), 3), np.nan)
    d_all = dirs / np.maximum(np.linalg.norm(dirs, axis=1, keepdims=True), 1e-12)
    for s0 in range(0, len(origins), 1024):
        p, d = origins[s0:s0 + 1024, None], d_all[s0:s0 + 1024, None]
        h = np.cross(d, e2)
        det = (e1 * h).sum(-1)
        ok = np.abs(det) > 1e-9
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        sv = p - a
        u = (sv * h).sum(-1) * inv
        q = np.cross(sv, e1)
        v = (d * q).sum(-1) * inv
        t = (e2 * q).sum(-1) * inv
        hit = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 0)
        tt = np.where(hit, t, -np.inf).max(1)
        good = np.isfinite(tt)
        out[s0:s0 + 1024][good] = (p[:, 0] + tt[:, None] * d[:, 0])[good]
    return out


# --------------------------------------------------------------- the face --
def face_masks(V, lm):
    """Per reference vertex (pre-fit, reference frame): (face, ears) weights,
    1 on the face (brow to chin, cheek to cheek) / on each ear, 0 on the
    scalp, the back of the head and the lower neck."""
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    c = np.array([0.0, 0.5 * (eye_y + lm["chin"][1]) + 0.004, lm["mouth"][2] - 0.03])
    r = np.array([0.075, 0.5 * (eye_y - lm["chin"][1]) + 0.035, 0.07])
    e = np.sqrt((((V - c) / r) ** 2).sum(1))
    face = np.clip((1.25 - e) / 0.35, 0, 1)
    ears = np.zeros(len(V))
    for side in ("earR", "earL"):
        d = np.linalg.norm(V - lm[side], axis=1)
        ears = np.maximum(ears, np.clip((0.042 - d) / 0.015, 0, 1))
    smooth = lambda m: m * m * (3 - 2 * m)
    return smooth(face), smooth(ears)


def sculpt_face(emd, gr, uvs, reference, log):
    """The head (part 1) rebuilt: original silhouette and hair, reference
    anatomy fitted to the painted landmarks, original paint."""
    R, T = gr["bindR"], gr["bindT"]
    part = emd.parts[HEAD]
    og_tris_psx = (part["V"] @ R[HEAD].T + T[HEAD])[part["F"]]
    og_tris = psx_to_hd(og_tris_psx)
    og_uv = np.array([x[1] for x in uvs[HEAD]])
    og_rows = np.array([x[2] for x in uvs[HEAD]])
    og_elems = np.array([x[0] for x in uvs[HEAD]])
    if len(set(og_rows.tolist())) != 1 or len(set(og_elems.tolist())) != 1:
        raise SystemExit("the head is expected to use one texture page")
    og_V, og_F = weld(og_tris.reshape(-1, 3), np.arange(len(og_tris) * 3).reshape(-1, 3), 3)
    islands = uv_islands(og_uv, og_F)
    lm_og = original_face_landmarks(og_tris, og_uv)

    parts = reference_bind(reference, "Group[0]", {"head", "eye", "teeth00", "teeth01", "tang", "throat"})
    hV, hF = parts["head"]
    lm_hd = reference_face_landmarks(hV, hF, parts["eye"][0])
    names = ["eyeR", "eyeL", "nose", "mouthR", "mouthL", "mouth", "chin", "earR", "earL"]
    A = np.array([lm_hd[k] for k in names])
    B = np.array([lm_og[k] for k in names])
    s, Rm, t = similarity(A, B)
    sim = lambda X: s * X @ Rm.T + t
    As = sim(A)
    # exact landmark warp; the face landmarks keep the reference depth (the
    # original face is painted on near-flat planes), the ears keep their width
    target = B.copy()
    for i, k in enumerate(names):
        if k.startswith("ear"):
            target[i, 0] = As[i, 0]
        else:
            target[i, 2] = As[i, 2]
    # far anchors keep the warp local to the face
    top = sim(hV[[hV[:, 1].argmax()]])
    back = sim(hV[[hV[:, 2].argmin()]])
    warp = Rbf3(np.vstack([As, top, back]), np.vstack([target, top, back]))
    face_w, ear_w = face_masks(hV, lm_hd)
    mask = np.maximum(face_w, ear_w)
    W0 = warp(sim(hV))
    # keep the reference neck only down to the original part's lower edge
    neck = og_tris[..., 1].min()
    keepv = W0[:, 1] > neck - 20.0
    keepf = keepv[hF].all(1)
    used = np.unique(hF[keepf])
    remap = -np.ones(len(W0), np.int64)
    remap[used] = np.arange(len(used))
    V = W0[used]
    F = remap[hF[keepf]]
    mask, face_w, ear_w = mask[used], face_w[used], ear_w[used]
    # base / detail: the reference's fine relief on the original's broad shape
    radius = 30.0
    S = smooth_positions(V, F, radius)
    og_dense_V, og_dense_F = og_V, og_F
    for _ in range(2):
        og_dense_V, og_dense_F = proto.loop_subdivide(og_dense_V, og_dense_F, crease_deg=60.0)
    og_smooth = smooth_positions(og_dense_V, og_dense_F, radius)
    base_smooth, _, _ = closest_on_triangles(S, og_smooth[og_dense_F])
    # The scalp and neck take the original's exact silhouette by casting
    # outward from inside the head (radially above the jaw, horizontally
    # below it): a nearest-point snap would slide the scalp onto the forehead
    # plane and lose the pompadour's quiff.
    eye_y = 0.5 * (lm_og["eyeR"][1] + lm_og["eyeL"][1])
    ring = og_V[np.abs(og_V[:, 1] - eye_y) < 60.0]
    centre = np.array([0.5 * (ring[:, 0].min() + ring[:, 0].max()), eye_y, 0.5 * (ring[:, 2].min() + ring[:, 2].max())])
    origins = np.repeat(centre[None], len(S), 0)
    low = S[:, 1] < lm_og["chin"][1]
    origins[low, 1] = S[low, 1]
    base_exact = cast_out(origins, S - origins, og_dense_V[og_dense_F])
    miss = ~np.isfinite(base_exact[:, 0])
    if miss.any():
        base_exact[miss] = closest_on_triangles(S[miss], og_dense_V[og_dense_F])[0]
    detail = V - S
    m = mask[:, None]
    newV = (1 - m) * (base_exact + 0.15 * detail) + m * (base_smooth + detail)
    # relax the scalp and neck (the projection onto the subdivided original
    # leaves faint facet rings there) and where the two regimes meet
    relaxed = proto.taubin(newV, F, 6)
    k = np.clip(1.0 - mask / 0.6, 0.0, 1.0)[:, None]
    newV = newV + k * (relaxed - newV)
    disp = newV - V
    # attachments (eyes, mouth interior) ride with the nearest skin
    tree = cKDTree(V)
    att = []
    for name in ("eye", "teeth00", "teeth01", "tang", "throat"):
        aV, aF = parts[name]
        aW = warp(sim(aV))
        d, i = tree.query(aW, k=8)
        w = 1.0 / np.maximum(d, 1e-3) ** 2
        aW = aW + (w[..., None] * disp[i]).sum(1) / w.sum(1, keepdims=True)
        att.append((name, aW, aF))
    # paint: cast along the smoothed normal onto the ORIGINAL head
    allV = [newV] + [a[1] for a in att]
    allF, off = [F], len(newV)
    for _, aV, aF in att:
        allF.append(aF + off)
        off += len(aV)
    Vt = np.vstack(allV)
    Ft = np.vstack(allF)
    Ns = proto.vertex_normals(proto.taubin(Vt.copy(), Ft, 20), Ft)
    # The original face is painted as a straight front projection and the
    # ears as a side projection: cast those regions along the same axes so
    # the paint lands as drawn (tilted normals on the nose wings and ear rims
    # fetched texels from the neighbouring island).
    n_att = len(Vt) - len(newV)
    fw = np.concatenate([face_w, np.ones(n_att)])
    ew = np.concatenate([ear_w, np.zeros(n_att)])
    fwd = np.array([0.0, 0.0, 1.0])
    side = np.zeros_like(Vt)
    side[:, 0] = np.sign(Vt[:, 0])
    Ns = Ns * (1 - fw - ew).clip(0, 1)[:, None] + fw[:, None] * fwd + ew[:, None] * side
    Ns /= np.maximum(np.linalg.norm(Ns, axis=1, keepdims=True), 1e-12)
    N0 = proto.vertex_normals(Vt, Ft)
    Vt, Ft, uv, src, (Nt,) = paint_mesh(Vt, Ft, Ns, PaintSource(og_tris, og_uv, islands), levels=2, attrs=(N0,))
    log["face"] = dict(scale=float(s), landmarks_og={k: np.round(v, 1).tolist() for k, v in lm_og.items()},
                       reference_head_tris=int(len(F)), total_tris=int(len(Ft)))
    Vpsx = hd_to_psx(Vt)
    Fpsx = Ft                                     # psx<->hd is a proper rotation: winding kept
    c = Vpsx.mean(0)
    vol = np.einsum("ij,ij->i", Vpsx[Fpsx[:, 0]] - c, np.cross(Vpsx[Fpsx[:, 1]] - c, Vpsx[Fpsx[:, 2]] - c)).sum()
    if vol < 0:                                   # the writer expects outward (positive volume) order
        Fpsx = Fpsx[:, [0, 2, 1]]
        uv = uv[:, [0, 2, 1]]
    N = smooth_normals(Vpsx, Fpsx, hd_to_psx(Nt))
    n = len(Vpsx)
    J = np.zeros((n, 4), np.int64)
    J[:, 0] = HEAD
    Wt = np.zeros((n, 4))
    Wt[:, 0] = 1.0
    return dict(name="face", V=Vpsx, F=Fpsx, N=N, corner_uv=uv, face_row=np.full(len(Fpsx), og_rows[0]),
                face_elem=np.full(len(Fpsx), og_elems[0]), face_part=np.full(len(Fpsx), HEAD), J=J, W=Wt)


def smooth_normals(V, F, carried):
    """Shading normals: the ones carried through refinement (so midpoints of
    flat splits shade like the curved surface they approximate), oriented
    like the outward geometric normals of the final (writer-ordered) mesh."""
    G = proto.vertex_normals(V, F)
    N = carried / np.maximum(np.linalg.norm(carried, axis=1, keepdims=True), 1e-12)
    flip = (N * G).sum(1) < 0
    N[flip] = -N[flip]
    return N


# ---------------------------------------------------------------- preview --
def page_atlas(emd, pages_dir):
    tex, rows, _ = proto.atlas(emd, [Path(pages_dir)])
    return tex, rows


def mesh_uv_on_atlas(m, rows):
    """Engine UV (row's page; u already carries the +0.5 of the second
    palette's half) -> the preview atlas (pages side by side)."""
    return np.stack([(m["corner_uv"][..., 0] + m["face_row"][:, None]) / rows, m["corner_uv"][..., 1]], -1)


def og_part_items(emd, gr, uvs, rows, parts, clay=None):
    """The original rigid parts in the bind pose, with their engine UVs."""
    R, T = gr["bindR"], gr["bindT"]
    tris, uv = [], []
    for j in parts:
        part = emd.parts[j]
        tris.append(proto.to_view((part["V"] @ R[j].T + T[j])[part["F"]]))
        e = np.array([x[1] for x in uvs[j]])
        r = np.array([x[2] for x in uvs[j]])
        uv.append(np.stack([(e[..., 0] + r[:, None]) / rows, e[..., 1]], -1))
    tris, uv = np.concatenate(tris), np.concatenate(uv)
    col = np.broadcast_to(np.array(clay or (0, 0, 0), float), tris.shape).copy()
    return (tris, proto.flat_normals(tris), uv, col, clay is None)


def mesh_items(meshes, rows, clay=None):
    out = []
    for m in meshes:
        P = proto.to_view(m["V"])
        N = proto.to_view(m["N"])
        tris = P[m["F"]]
        col = np.broadcast_to(np.array(clay or (0, 0, 0), float), tris.shape).copy()
        out.append((tris, N[m["F"]], mesh_uv_on_atlas(m, rows), col, clay is None))
    return out


def preview_head(emd, gr, sculpt_face_mesh, uvs, pages, path):
    from PIL import Image, ImageDraw
    tex, rows = page_atlas(emd, pages)
    r = proto.Renderer(420, 420, tex)
    clay = (0.66, 0.64, 0.61)
    old = [m for m in gr["meshes"] if m["name"] == f"part{HEAD}"]
    cols = [("original part", lambda c: [og_part_items(emd, gr, uvs, rows, [HEAD], c)]),
            ("before: kept + Loop", lambda c: mesh_items(old, rows, c)),
            ("sculpted", lambda c: mesh_items([sculpt_face_mesh], rows, c))]
    P = proto.to_view(sculpt_face_mesh["V"])
    ctr = P.mean(0)
    views = [("front", (900, 0, 0)), ("3/4", (640, 80, 640)), ("side", (0, 0, 900)), ("3/4 back", (-600, 120, 640))]
    rows_img = []
    for clay_mode in (None, clay):
        for vname, off in views:
            tiles = []
            for cname, make in cols:
                im = Image.fromarray(r.frame(make(clay_mode), ctr + np.array(off), ctr))
                ImageDraw.Draw(im).text((6, 6), f"{cname} [{vname}]", fill=(240, 240, 120))
                tiles.append(np.asarray(im))
            rows_img.append(np.hstack(tiles))
    Image.fromarray(np.vstack(rows_img)).save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emd", required=True)
    ap.add_argument("--gameready", required=True)
    ap.add_argument("--reference", required=True)
    ap.add_argument("--export-dir", required=True)
    ap.add_argument("--pages", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stage", default="all", choices=["face", "all"])
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    emd = proto.Emd(args.emd)
    gr = pickle.loads(Path(args.gameready).read_bytes())
    uvs = proto.engine_uvs(emd, args.export_dir)
    log = {}
    face = sculpt_face(emd, gr, uvs, args.reference, log)
    meshes = [m for m in gr["meshes"] if m["name"] != f"part{HEAD}"] + [face]
    sculpt = dict(gr, meshes=meshes)
    stem = emd.path.stem.lower()
    (out / f"{stem}-sculpt.pkl").write_bytes(pickle.dumps(sculpt))
    log["skin"] = proto.write_r1skin(sculpt, emd, out / f"{stem}.r1skin")
    log["total_tris"] = int(sum(len(m["F"]) for m in meshes))
    (out / f"{stem}-sculpt.json").write_text(json.dumps(log, indent=2))
    preview_head(emd, gr, face, uvs, args.pages, out / f"{stem}-face.png")
    print(json.dumps({k: v for k, v in log.items() if k != "skin"}, indent=2)[:2000])


if __name__ == "__main__":
    main()
