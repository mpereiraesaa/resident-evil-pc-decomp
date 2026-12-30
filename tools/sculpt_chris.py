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

# Every player-rig character (head = part 1) the face sculpt knows: its
# reference model in the private HD extraction (arc/pl/<reference>), the
# reference's head and eye materials, the landmarks painted on the
# character's own page (as OG_FACE_TEXELS) and whether its hands and gear
# have been mapped (HAND_PAINT / GEAR_REGIONS are Chris's; the others keep the
# welded hands and plain body until theirs are measured). "eyeR" is the
# character's right eye (left in the image). "overlay": original gear
# triangles of a part kept crisp over the welded body (gear_overlay);
# blink=False: no eyelids (Wesker's painted sunglasses).
CHARACTERS = {
    # face: "sculpt" grafts the reference head's relief (sculpt_face); the
    # others keep the original head, smoothed and rigged (rig_original_face)
    "char10": dict(reference="pl00", head_mat="head", inner=("teeth00", "teeth01", "tang", "throat"),
                   texels=OG_FACE_TEXELS, hands=True, gear=True, face="sculpt"),
    # Jill (player and story model share the page layout)
    "char11": dict(reference="pl01", head_mat="face", inner=("face_teeth",), hands=False, gear=False,
                   overlay=dict(part=0, max_lum=0.35, blue=0.02), texels={
        "eyeR": (90, 105), "eyeL": (225, 105), "nose": (160, 200), "mouthR": (120, 262),
        "mouthL": (196, 262), "mouth": (157, 262), "chin": (157, 330), "ear": (270, 615)},
        eyes=(dict(corners=((57, 104), (126, 113)), lash=85, top=96, bottom=118, skin=79),
              dict(corners=((188, 111), (253, 104)), lash=86, top=96, bottom=118, skin=80))),
    "em1022": dict(reference="pl02", head_mat="skin_face", inner=(), hands=False, gear=False, texels={   # Barry
        "eyeR": (104, 288), "eyeL": (232, 288), "nose": (169, 363), "mouthR": (129, 418),
        "mouthL": (209, 418), "mouth": (169, 418), "chin": (169, 490), "ear": (412, 306)},
        eyes=(dict(corners=((80, 288), (129, 290)), lash=278, top=282, bottom=296, skin=275),
              dict(corners=((210, 290), (262, 290)), lash=278, top=281, bottom=297, skin=275))),
    "em1023": dict(reference="pl03", head_mat="face", inner=(), hands=False, gear=False, texels={       # Rebecca
        "eyeR": (85, 311), "eyeL": (224, 311), "nose": (155, 390), "mouthR": (112, 452),
        "mouthL": (200, 452), "mouth": (155, 452), "chin": (155, 510), "ear": (400, 360)},
        eyes=(dict(corners=((50, 315), (119, 320)), lash=292, top=301, bottom=324, skin=287),
              dict(corners=((190, 316), (262, 315)), lash=292, top=301, bottom=324, skin=287))),
    "em1024": dict(reference="pl04", head_mat="face", inner=("teeth", "tang", "throat"), hands=False, gear=False,
                   blink=False, texels={       # Wesker (sunglasses painted over his eyes: no blinking)
        "eyeR": (70, 176), "eyeL": (175, 176), "nose": (122, 246), "mouthR": (82, 283),
        "mouthL": (165, 283), "mouth": (122, 283), "chin": (122, 351), "ear": (305, 201)}),
    "em1027": dict(reference=None, head_mat=None, inner=(), mouth_paint=(636, 813), hands=False, gear=False, texels={          # Richard
        "eyeR": (67, 177), "eyeL": (177, 177), "nose": (122, 226), "mouthR": (82, 277),
        "mouthL": (167, 281), "mouth": (125, 273), "chin": (125, 332), "ear": (318, 196)},
        eyes=(dict(corners=((48, 177), (91, 178)), lash=169, top=171, bottom=183, skin=164),
              dict(corners=((153, 177), (199, 178)), lash=169, top=171, bottom=183, skin=163))),
    "em1028": dict(reference=None, head_mat=None, inner=(), mouth_paint=(860, 135), hands=False, gear=False, texels={          # Enrico
        "eyeR": (103, 220), "eyeL": (196, 220), "nose": (149, 280), "mouthR": (114, 331),
        "mouthL": (183, 331), "mouth": (149, 330), "chin": (149, 396), "ear": (386, 254)},
        eyes=(dict(corners=((78, 222), (125, 222)), lash=211, top=214, bottom=228, skin=207),
              dict(corners=((173, 222), (218, 222)), lash=210, top=213, bottom=228, skin=206))),
    "em102a": dict(reference=None, head_mat=None, inner=(), mouth_paint=(685, 966), hands=False, gear=False, texels={          # Barry dying
        "eyeR": (107, 287), "eyeL": (234, 287), "nose": (166, 360), "mouthR": (124, 415),
        "mouthL": (208, 418), "mouth": (166, 415), "chin": (166, 488), "ear": (424, 292)},
        eyes=(dict(corners=((79, 289), (135, 292)), lash=279, top=281, bottom=297, skin=275),
              dict(corners=((200, 292), (261, 289)), lash=279, top=281, bottom=297, skin=275))),
}
# eyes: each painted eye's opening in page px - its corners, the apex
# heights (at the corners' middle) of the lash line's top, of the opening's
# top and bottom, and the top of the clean lid skin above the lashes (the
# closed lid's paint); the curves run through both corners (eyelid_curtains)
# models that share a page layout with one above (same triangle counts and art)
CHARACTERS["em1020"] = dict(CHARACTERS["char10"], hands=False, gear=False)   # Chris's story model
CHARACTERS["em1021"] = CHARACTERS["char11"]   # Jill's story model
CHARACTERS["char12"] = CHARACTERS["em1022"]   # Barry as a player model
CHARACTERS["char13"] = CHARACTERS["em1023"]   # Rebecca as a player model
CHARACTER = CHARACTERS["char10"]


def use_character(stem):
    """Select the character the module-level tables describe."""
    global CHARACTER
    if stem not in CHARACTERS:
        raise SystemExit(f"{stem}: no face landmarks recorded (CHARACTERS)")
    CHARACTER = CHARACTERS[stem]
    return CHARACTER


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
    mouth = head_V[bv][(head_V[bv][:, 1] > lm["nose"][1] - 0.08) & (head_V[bv][:, 1] < lm["nose"][1])
                       & (np.abs(head_V[bv][:, 0]) < 0.04) & (head_V[bv][:, 2] > lm["nose"][2] - 0.05)]
    opening = len(mouth) >= 6
    if opening:
        lm["mouthR"] = mouth[mouth[:, 0].argmin()]
        lm["mouthL"] = mouth[mouth[:, 0].argmax()]
        lm["mouth"] = mouth.mean(0)
        # an opening that is really another edge (nostrils, a lip seam) has
        # its "corners" off the mouth line
        opening = all(abs(lm[k][1] - lm["mouth"][1]) < 0.009 and abs(lm[k][0]) > 0.012 for k in ("mouthR", "mouthL"))
    if not opening:
        # a closed mouth (no opening in the head mesh): the lip crease is the
        # deepest point of the midline profile below the nose, the corners
        # sit on the surface at 0.37 of the eye spacing to each side
        prof = mid[(mid[:, 1] < lm["nose"][1] - 0.012) & (mid[:, 1] > lm["nose"][1] - 0.05)]
        top = prof[prof[:, 2] > np.quantile(prof[:, 2], 0.5)]
        lips = top[np.argsort(top[:, 1])]
        dz = np.diff(lips[:, 2])
        crease = lips[np.argmin(lips[1:-1, 2]) + 1] if len(lips) > 2 else lips[0]
        lm["mouth"] = crease
        half = 0.37 * abs(lm["eyeL"][0] - lm["eyeR"][0])
        for side, s in (("mouthR", -1), ("mouthL", 1)):
            band = head_V[(np.abs(head_V[:, 1] - crease[1]) < 0.006) & (np.abs(head_V[:, 0] - s * half) < 0.006)]
            lm[side] = band[band[:, 2].argmax()] if len(band) else crease + np.array([s * half, 0.0, -0.01])
        del dz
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


def nearest_texel_surface(tris, uv, texel):
    """The surface point whose engine UV is closest to texel (page px)."""
    p = np.array(texel, float) / PAGE
    best, point = np.inf, None
    for t in range(len(uv)):
        a, b, c = uv[t]
        M = np.array([b - a, c - a]).T
        if abs(np.linalg.det(M)) < 1e-12:
            continue
        l1, l2 = np.linalg.solve(M, p - a)
        l1, l2 = max(l1, 0.0), max(l2, 0.0)
        k = l1 + l2
        if k > 1:
            l1, l2 = l1 / k, l2 / k
        q = a + l1 * (b - a) + l2 * (c - a)
        d = np.linalg.norm(q - p)
        if d < best:
            best, point = d, (1 - l1 - l2) * tris[t, 0] + l1 * tris[t, 1] + l2 * tris[t, 2]
    if best * PAGE > 24:
        raise SystemExit(f"face landmark {texel} is {best * PAGE:.0f} px from the head part's texture")
    return point


def original_face_landmarks(tris_hd, uv):
    lm = {}
    for name, texel in CHARACTER["texels"].items():
        hits = texel_to_surface(tris_hd, uv, texel)
        if not hits:
            # painted in a seam between islands: the nearest textured point
            hits = [nearest_texel_surface(tris_hd, uv, texel)]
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


def paint_mesh(V, F, dirs, source, levels=2, attrs=(), lift=None):
    """Engine UVs for a new surface from the original part it replaces.

    Each vertex is cast along its smoothed normal onto the original
    triangles. Faces whose corners land in different UV islands are refined
    (levels times) so the island borders get crisp; a face still spanning
    islands takes the island hit by its centre and extends that triangle's
    planar mapping to its other corners (the original pages are painted past
    their island borders), limited so it cannot run away. A vertex with a
    `lift` casts from that far out along its direction instead (the
    frontmost original surface: what the original shows from there).
    Returns the refined V, F, per-corner UVs, source triangle per face,
    refined attrs."""
    lift = np.zeros(len(V)) if lift is None else lift
    attrs = (lift[:, None],) + tuple(attrs)
    origin = lambda: V + dirs * attrs[0]
    for _ in range(levels):
        vt, _ = source.cast(origin(), dirs)
        isl = source.islands[vt][F]
        mark = ~((isl[:, 0] == isl[:, 1]) & (isl[:, 1] == isl[:, 2]))
        if not mark.any():
            break
        V, F, extra, _ = refine(V, F, mark, (dirs,) + tuple(attrs))
        dirs = extra[0] / np.maximum(np.linalg.norm(extra[0], axis=1, keepdims=True), 1e-12)
        attrs = extra[1:]
    vt, vb = source.cast(origin(), dirs)
    fc = origin()[F].mean(1)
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
            b = source.plane_bary(t, origin()[tri[c]], dirs[tri[c]])
            b = np.maximum(b, -0.6)
            uv[f, c] = (b / b.sum()) @ source.uv[t]
    return V, F, uv, src, list(attrs[1:])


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


def neck_front_mask(V, lm, top=None):
    """Fitted-frame weight of the throat below the chin (in front of the
    ears): painted by the same straight front projection as the face, so it
    takes the original neck's paint. Along its own normals it reached up
    into the shaded underside of the original's chin, a darker band with a
    ragged edge that the original, whose chin underside faces the floor,
    never shows. `top`: the height it starts below (default just under the
    chin; the jaw's sides from the mouth down take the smooth shape too)."""
    smooth = lambda m: m * m * (3 - 2 * m)
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    face_h = eye_y - lm["chin"][1]
    ear_z = 0.5 * (lm["earR"][2] + lm["earL"][2])
    top = lm["chin"][1] + 0.05 * face_h if top is None else top
    below = smooth(np.clip((top - V[:, 1]) / (0.1 * face_h), 0, 1))
    front = smooth(np.clip((V[:, 2] - ear_z) / (0.25 * face_h), 0, 1))
    return below * front


def inset_uvs(uv, og_uv, size=1024, margin=2):
    """Move each corner UV that lands within `margin` texels (of a size-wide
    page) of a painted area's edge onto the nearest texel safely inside it:
    the pages are dark past the islands' edges, and a lookup there painted
    dots along the jaw, lips and nose. A corner's new place depends on its
    UV alone, so faces sharing a corner keep sharing it (no seams)."""
    from PIL import Image, ImageDraw
    from scipy.ndimage import binary_erosion, distance_transform_edt
    img = Image.new("L", (size, size), 0)
    dr = ImageDraw.Draw(img)
    for t in og_uv:
        dr.polygon([(float(u) * size, float(v) * size) for u, v in t], fill=255)
    inside = binary_erosion(np.asarray(img) > 0, iterations=margin)
    _, (ny, nx) = distance_transform_edt(~inside, return_indices=True)
    x = np.clip((uv[..., 0] * size).astype(int), 0, size - 1)
    y = np.clip((uv[..., 1] * size).astype(int), 0, size - 1)
    out = ~inside[y, x]
    uv = uv.copy()
    uv[out, 0] = (nx[y[out], x[out]] + 0.5) / size
    uv[out, 1] = (ny[y[out], x[out]] + 0.5) / size
    return uv


def head_main_triangles(uvs):
    """Mask of the head triangles on its most used (element, texture row)."""
    keys = [(x[0], x[2]) for x in uvs[HEAD]]
    main = max(set(keys), key=keys.count)
    return np.array([k == main for k in keys])


def headgear_mesh(emd, gr, uvs, face=None, hang=28.0):
    """The head's triangles off the face page, and (with the sculpted face)
    the ones that hang off it - hair locks, bandana tails - kept exactly as
    the original (one Loop subdivision, on the head joint), or None."""
    main = head_main_triangles(uvs)
    keep = ~main
    part = emd.parts[HEAD]
    tris = (part["V"] @ gr["bindR"][HEAD].T + gr["bindT"][HEAD])[part["F"]]
    if face is not None:
        P = np.vstack([tris.mean(1), tris[:, 0], tris[:, 1], tris[:, 2]])
        q = closest_on_triangles(P, face["V"][face["F"]])[0]
        d = np.linalg.norm(P - q, axis=1).reshape(4, -1)
        # only hair and accessories hang: the original neck is replaced by
        # the sculpted one, so nothing below the chin is kept
        uv_main = np.array([x[1] for x in uvs[HEAD]])[main]
        chin = original_face_landmarks(psx_to_hd(tris[main]), uv_main)["chin"]
        above = psx_to_hd(tris.mean(1))[:, 1] > chin[1] + 10.0
        keep |= (d.max(0) > hang) & above
    if not keep.any():
        return None
    other = np.flatnonzero(keep)
    m = proto.keep_part_mesh(emd, HEAD, [tris[t] for t in other], [uvs[HEAD][t] for t in other])
    m["name"] = "headgear"
    if face is not None:
        # glasses and caps were made for the flat 1996 face: anything the
        # sculpted face now covers sits just on its surface instead
        FV, FF = face["V"], face["F"]
        q, tri_i, _ = closest_on_triangles(m["V"], FV[FF])
        n = np.cross(FV[FF[tri_i, 1]] - FV[FF[tri_i, 0]], FV[FF[tri_i, 2]] - FV[FF[tri_i, 0]])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        out = face["V"].mean(0)
        n *= np.sign(np.einsum("ij,ij->i", n, q - out))[:, None]     # outward from the head's centre
        depth = np.einsum("ij,ij->i", m["V"] - q, n)
        inside = depth < 4.0
        m["V"] = m["V"].copy()
        m["V"][inside] = q[inside] + n[inside] * 4.0
        m["N"] = proto.vertex_normals(m["V"], m["F"])
    return m


def jaw_rig(V, lm, head_F=None, n_head=0):
    """Jaw weight per vertex and the hinge (fitted frame: y up, z forward).

    The hinge sits in front of the ears, a little below them. A vertex
    follows the jaw below a border that runs from the lip line back and up
    towards the hinge (wide, the cheek stretches), fading out towards the
    ears and down the neck. Around the mouth the lips are told apart along
    the surface (head_F, the first n_head vertices): the two lips' contact
    faces touch at the same height and only join through the mouth lining,
    so a height rule would stretch a skin of lip across the opened mouth."""
    ear = 0.5 * (lm["earR"] + lm["earL"])
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    ym, yc, zm = lm["mouth"][1], lm["chin"][1], lm["mouth"][2]
    face_h = eye_y - yc
    pivot = np.array([0.0, ear[1] - 0.15 * (ear[1] - yc), ear[2] + 0.12 * (zm - ear[2])])
    t = np.clip((zm - V[:, 2]) / (zm - ear[2]), 0.0, 1.0)          # 0 at the lips, 1 at the ear
    border = ym + 0.7 * t * (pivot[1] - ym)
    band = face_h * (0.012 + 0.08 * t)
    smooth = lambda m: m * m * (3 - 2 * m)
    below = smooth(np.clip((border + band - V[:, 1]) / (2 * band), 0.0, 1.0))
    back = smooth(np.clip((0.95 - t) / 0.45, 0.0, 1.0))
    neck = smooth(np.clip(1.0 - (yc - V[:, 1]) / (0.3 * face_h), 0.0, 1.0))
    w = below * back * neck
    if head_F is not None and n_head:
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import dijkstra
        H = V[:n_head]
        e = np.vstack([head_F[:, [0, 1]], head_F[:, [1, 2]], head_F[:, [2, 0]]])
        L = np.linalg.norm(H[e[:, 0]] - H[e[:, 1]], axis=1)
        G = coo_matrix((L, (e[:, 0], e[:, 1])), shape=(n_head, n_head)).tocsr()
        half = 0.5 * abs(lm["mouthL"][0] - lm["mouthR"][0])
        nose_base = np.array([0.0, 0.5 * (lm["nose"][1] + ym), lm["mouth"][2]])
        up = np.argsort(np.linalg.norm(H - nose_base, axis=1))[:8]
        down = np.argsort(np.linalg.norm(H - lm["chin"], axis=1))[:8]
        d_up = dijkstra(G, indices=up, min_only=True)
        d_down = dijkstra(G, indices=down, min_only=True)
        lip = ((np.abs(H[:, 0]) < 1.3 * half) & (np.abs(H[:, 1] - ym) < 0.1 * face_h))
        # each relative to its seed's own distance from the mouth (the nose
        # base is nearer the lips than the chin is)
        # (soft where the two are close - on the cheeks past the corners a
        # hard split would tear a sheet across the cheek; across the parted
        # lips the distances differ a lot and the split stays sharp)
        gap = d_up / np.linalg.norm(nose_base - lm["mouth"]) - d_down / np.linalg.norm(lm["chin"] - lm["mouth"])
        gap = np.nan_to_num(gap, nan=0.0, posinf=1e3, neginf=-1e3)
        side = 1.0 / (1.0 + np.exp(-np.clip(gap / 0.05, -50, 50)))
        # a separate piece of the head mesh neither seed reaches keeps the
        # height rule (forcing it to a side tore its faces apart)
        reach = np.isfinite(d_up) | np.isfinite(d_down)
        # inside the lip region the surface decides; its edge blends back
        ring = smooth(np.clip((1.3 * half - np.abs(H[:, 0])) / (0.3 * half), 0.0, 1.0)) * \
            smooth(np.clip((0.1 * face_h - np.abs(H[:, 1] - ym)) / (0.04 * face_h), 0.0, 1.0))
        k = np.where(lip & reach, ring, 0.0)
        w[:n_head] = (1 - k) * w[:n_head] + k * side * back[:n_head]
    return w, pivot


def mouth_interior(V, N, lm):
    """Head-surface vertices inside the mouth (fitted frame, N the vertex
    normals): between the corners near the lip line, behind it and facing
    backwards - the reference heads' outer lips face forwards and their
    mouth lining, which shows between the lips when the jaw opens, faces
    back into the head."""
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    face_h = eye_y - lm["chin"][1]
    half = 0.5 * abs(lm["mouthL"][0] - lm["mouthR"][0])
    near = (np.abs(V[:, 0]) < 0.85 * half) & (np.abs(V[:, 1] - lm["mouth"][1]) < 0.08 * face_h)   # not the corners
    behind = V[:, 2] < lm["mouth"][2] + 0.01 * face_h      # not the underside of a full lower lip
    return near & behind & (N[:, 2] < 0.0)


def cut_mouth(V, F, lm, line=None):
    """A sealed mouth slit along the painted lip line between the corners:
    faces below the line take copies of the vertices they share with the
    faces above it; vertices also used outside the lips stay shared, so the
    corners stay joined. The face paint is cast straight from the front, so
    the original's lip line lies at the landmarks' x and y on any surface.
    `line` (y = polyval(line, x)) overrides the landmarks' line.
    Returns V, F and the copied vertex indices."""
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    face_h = eye_y - lm["chin"][1]
    half = 0.5 * abs(lm["mouthL"][0] - lm["mouthR"][0])
    if line is None:
        pts = np.array([lm["mouthR"], lm["mouth"], lm["mouthL"]])
        line = np.polyfit(pts[:, 0], pts[:, 1], 2)
    fc = V[F].mean(1)
    cy = np.polyval(line, fc[:, 0])
    # both whole lips, outer and inner (the reference lips are only a few
    # faces tall; their inner surfaces meet deep behind the lip line)
    region = ((np.abs(fc[:, 0]) < 0.92 * half) & (np.abs(fc[:, 1] - cy) < 0.15 * face_h)
              & (fc[:, 2] > lm["mouth"][2] - 0.25 * face_h))      # the inner lips too
    lower = region & (fc[:, 1] < cy)
    upper = region & ~lower
    outside = np.zeros(len(V), bool)
    outside[F[~region].ravel()] = True
    shared = np.intersect1d(np.unique(F[upper]), np.unique(F[lower]))
    shared = shared[~outside[shared]]
    remap = np.arange(len(V))
    remap[shared] = len(V) + np.arange(len(shared))
    F = F.copy()
    F[lower] = remap[F[lower]]
    return np.vstack([V, V[shared]]), F, shared


def mouth_bag(lm, rings=8, segments=16):
    """A small closed cavity behind a slit mouth (fitted frame), faces
    outwards: what shows through the parted lips."""
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    face_h = eye_y - lm["chin"][1]
    half = 0.5 * abs(lm["mouthL"][0] - lm["mouthR"][0])
    c = np.array([0.0, lm["mouth"][1], lm["mouth"][2] - 0.07 * face_h])
    r = np.array([0.85 * half, 0.06 * face_h, 0.055 * face_h])
    V = [c + r * np.array([0.0, 1.0, 0.0])]
    for i in range(1, rings):
        th = np.pi * i / rings
        for k in range(segments):
            ph = 2 * np.pi * k / segments
            V.append(c + r * np.array([np.sin(th) * np.cos(ph), np.cos(th), np.sin(th) * np.sin(ph)]))
    V.append(c - r * np.array([0.0, 1.0, 0.0]))

    def ring(i, k):
        return 1 + (i - 1) * segments + k % segments
    F = []
    for k in range(segments):
        F.append((0, ring(1, k + 1), ring(1, k)))
        F.append((len(V) - 1, ring(rings - 1, k), ring(rings - 1, k + 1)))
    for i in range(1, rings - 1):
        for k in range(segments):
            a, b, cc, d = ring(i, k), ring(i, k + 1), ring(i + 1, k), ring(i + 1, k + 1)
            F += [(a, b, d), (a, d, cc)]
    V, F = np.array(V), np.array(F, np.int64)
    cen = V.mean(0)
    vol = np.einsum("ij,ij->i", V[F[:, 0]] - cen, np.cross(V[F[:, 1]] - cen, V[F[:, 2]] - cen)).sum()
    return V, (F if vol > 0 else F[:, [0, 2, 1]])


def lip_corner_weights(V, lm, n_head):
    """How much each vertex follows the lips' joints (fitted frame): all of
    the lips between the corners, fading out across the cheeks and above
    and below them; the mouth interior's attachments (teeth, tongue) stay.
    The joints stretch along x about the mouth's middle - so the middle
    keeps its place and the corners move most - and slide forward for a
    pucker, the whole mouth together."""
    smooth = lambda m: m * m * (3 - 2 * m)
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    face_h = eye_y - lm["chin"][1]
    half = 0.5 * abs(lm["mouthL"][0] - lm["mouthR"][0])
    H = V[:n_head]
    u = np.abs(H[:, 0]) / half
    fu = smooth(np.clip(1.0 - (u - 1.0) / 0.9, 0, 1))
    fy = smooth(np.clip((0.22 * face_h - np.abs(H[:, 1] - lm["mouth"][1])) / (0.12 * face_h), 0, 1))
    front = H[:, 2] > lm["mouth"][2] - 0.12 * face_h
    w = np.zeros(len(V))
    w[:n_head] = fu * fy * front
    return w


def ray_hits(origins, d, tris):
    """Distance along the unit direction d from each origin to the nearest
    triangle in front of it (inf when none)."""
    if not len(tris):
        return np.full(len(origins), np.inf)
    e1, e2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    p = np.cross(d, e2)
    det = (e1 * p).sum(1)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    sv = origins[:, None, :] - tris[None, :, 0]
    u = (sv * p[None]).sum(2) * inv[None]
    q = np.cross(sv, e1[None])
    v = (q * d).sum(2) * inv[None]
    t = (q * e2[None]).sum(2) * inv[None]
    hit = ok[None] & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)
    return np.where(hit, t, np.inf).min(1)


def eyelid(V, F, eyeV, eyeF, side, rings=7, segments=12):
    """One eye's closing lid (fitted frame: y up, z forward): a thin shell
    on a sphere just outside the eyeball, shaped to the eye's opening (where
    rays from the front meet the eyeball before the head surface), built
    shut over it and then turned up about the eyeball's left-right axis to
    rest behind the upper lid. A blink turns it back down: it slides over
    the eyeball, never through it, and covers the opening corner to corner.
    At rest it is turned well past the upper margin, out of sight behind the
    brow. Returns a dict: open-state V, F (outward), the shut-state V, the
    turn that shuts it, the eyeball centre, a point on its lower edge, the
    opening's upper margin height and height, and the grid's rings; None
    without an opening."""
    sel = eyeV[:, 0] * side > 0
    if not sel.any():
        return None
    ev = eyeV[sel]
    c = ev.mean(0)
    front = ev[(ev - c)[:, 2] > 0]
    rc = np.linalg.norm(front - c, axis=1).max() if len(front) else np.linalg.norm(ev - c, axis=1).max()
    rho = 1.04 * rc
    etris = eyeV[eyeF[sel[eyeF].all(1)]]
    htris = V[F[np.linalg.norm(V[F].mean(1) - c, axis=1) < 3.0 * rc]]
    d = np.array([0.0, 0.0, -1.0])

    def shows(xs, ys):
        o = np.stack([xs, ys, np.full(len(xs), c[2] + 4 * rc)], 1)
        th, te = ray_hits(o, d, htris), ray_hits(o, d, etris)
        return np.isfinite(te) & (te < th - 1e-9)
    ys = c[1] + np.linspace(-1.5 * rc, 1.5 * rc, 121)
    col = shows(np.full(len(ys), c[0]), ys)
    if not col.any():
        return None
    mid = np.flatnonzero(col)[np.argmin(np.abs(ys[col] - c[1]))]
    a = b = mid
    while a > 0 and col[a - 1]:
        a -= 1
    while b < len(ys) - 1 and col[b + 1]:
        b += 1
    xs = c[0] + np.linspace(-1.6 * rc, 1.6 * rc, 129)
    row = shows(xs, np.full(len(xs), 0.5 * (ys[a] + ys[b])))
    x0, x1 = (xs[row].min(), xs[row].max()) if row.sum() > 1 else (c[0] - rc, c[0] + rc)
    el = lambda y: np.arcsin(np.clip((y - c[1]) / rho, -0.99, 0.99))
    top, bot = el(ys[b]) + 0.08, el(ys[a]) - 0.14
    lam0 = np.arcsin(np.clip((0.5 * (x0 + x1) - c[0]) / rho, -0.9, 0.9))
    lamh = np.arcsin(np.clip(0.65 * (x1 - x0) / rho, 0.05, 0.99))
    phis = np.linspace(bot, top, rings)
    lams = np.linspace(lam0 - lamh, lam0 + lamh, segments)
    shut = np.array([c + rho * np.array([np.sin(l) * np.cos(f), np.sin(f), np.cos(l) * np.cos(f)])
                     for f in phis for l in lams])
    Fc = []
    for i in range(rings - 1):
        for j in range(segments - 1):
            k = i * segments + j
            Fc += [(k, k + 1, k + segments + 1), (k, k + segments + 1, k + segments)]
    Fc = np.array(Fc, np.int64)
    n = np.cross(shut[Fc[:, 1]] - shut[Fc[:, 0]], shut[Fc[:, 2]] - shut[Fc[:, 0]])
    if ((shut[Fc].mean(1) - c) * n).sum() < 0:
        Fc = Fc[:, [0, 2, 1]]
    turn = top - bot + 0.35                     # open: tucked well above the upper margin
    cs, sn = np.cos(-turn), np.sin(-turn)       # lifting raises elevation: about +x, negative angle
    r = shut - c
    opened = c + np.stack([r[:, 0], cs * r[:, 1] - sn * r[:, 2], sn * r[:, 1] + cs * r[:, 2]], 1)
    edge = opened[: segments].mean(0)
    return dict(V=opened, F=Fc, shut=shut, turn=float(turn), c=c, edge=edge, top=float(ys[b]),
                height=float(ys[b] - ys[a]), rings=rings, segments=segments)


def paint_lid(lid, source, og_uv):
    """An eyelid shell's corner UVs: its rows mapped, bottom to top, onto the
    original's paint straight in front of a strip of lid skin from 0.8 to
    1.4 opening heights above the eye's upper margin - the 1996 pages draw
    the eye larger than the modelled opening, and nearer the margin the lid
    took the painted eye; across, each column keeps its own x. Returns V
    (open state), F and per-corner UVs."""
    rings, segments = lid["rings"], lid["segments"]
    shut = lid["shut"]
    i = np.repeat(np.arange(rings), segments)
    y = lid["top"] + (0.8 + 0.6 * i / (rings - 1)) * lid["height"]
    P = np.stack([shut[:, 0], y, np.full(len(shut), lid["c"][2] + 10 * lid["height"])], 1)
    tri, bary = source.cast(P, np.tile([0.0, 0.0, -1.0], (len(P), 1)))
    vuv = np.einsum("ni,nic->nc", bary, og_uv[tri])
    return lid["V"], lid["F"], vuv[lid["F"]]


def slit_walls(V, F, upper, lower, lm, depth=0.09):
    """Inner walls for a slit mouth (fitted frame): each lip's cut edge
    (`upper` vertices and their `lower` copies, as cut_mouth made them)
    extruded straight back into the head by `depth` face heights, each
    facing the other lip (one sided: two coincident faces fought for the
    depth), so the parted lips show a dark lining instead of the inside of
    the head. Returns the walls' V, F and, per wall vertex, the head vertex
    it was extruded from (its weights follow that one)."""
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    back = np.array([0.0, 0.0, -depth * (eye_y - lm["chin"][1])])
    out_V, out_F, src = [], [], []
    for side, facing in ((set(upper.tolist()), -1.0), (set(lower.tolist()), 1.0)):
        edges = set()
        for f in F:
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                if a in side and b in side:
                    edges.add((min(a, b), max(a, b)))
        for a, b in sorted(edges):
            k = len(src)
            out_V += [V[a], V[b], V[b] + back, V[a] + back]
            src += [a, b, b, a]
            n = np.cross(V[b] - V[a], back)
            if n[1] * facing >= 0:
                out_F += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
            else:
                out_F += [(k, k + 2, k + 1), (k, k + 3, k + 2)]
    return np.array(out_V).reshape(-1, 3), np.array(out_F, np.int64).reshape(-1, 3), np.array(src, np.int64)


def darkest_face_uv(tex, rows, row, uv, samples=20000, seed=5):
    """Engine UV of a dark, warm texel the face triangles really use (the
    3rd percentile of luminance among their reddish texels - lip shadow,
    not hair or pupil black; the darkest texel of all when no warm one is
    dark): the mouth interior's paint."""
    rng = np.random.default_rng(seed)
    H, W = tex.shape[:2]
    t = rng.integers(0, len(uv), samples)
    a, b = rng.random(samples), rng.random(samples)
    flip = a + b > 1
    a[flip], b[flip] = 1 - a[flip], 1 - b[flip]
    q = uv[t, 0] + a[:, None] * (uv[t, 1] - uv[t, 0]) + b[:, None] * (uv[t, 2] - uv[t, 0])
    x = np.clip(((q[:, 0] + row) / rows * W).astype(int), 0, W - 1)
    y = np.clip((q[:, 1] * H).astype(int), 0, H - 1)
    rgb = tex[y, x, :3]
    lum = rgb.mean(1)
    warm = np.flatnonzero((rgb[:, 0] > 1.2 * rgb[:, 1]) & (rgb[:, 0] > 1.1 * rgb[:, 2]))
    if len(warm) > 100:
        k = warm[np.argsort(lum[warm])[int(0.03 * len(warm))]]
        if lum[k] < (0.18 if tex.max() <= 1.0 else 0.18 * 255):      # dark enough to read as a mouth
            return q[k]
    # a pale face whose darkest warm paint is its lips: the darkest of all
    return q[np.argsort(lum)[int(0.01 * samples)]]


def sculpt_face(emd, gr, uvs, reference, log, pages=None):
    """The head (part 1) rebuilt: original silhouette and hair, reference
    anatomy fitted to the painted landmarks, original paint."""
    R, T = gr["bindR"], gr["bindT"]
    part = emd.parts[HEAD]
    og_tris_psx = (part["V"] @ R[HEAD].T + T[HEAD])[part["F"]]
    og_tris = psx_to_hd(og_tris_psx)
    # the face is the head's main texture page; anything else on the head
    # (Jill's beret, Wesker's second page) stays original (headgear_mesh)
    main = head_main_triangles(uvs)
    og_tris, og_tris_psx = og_tris[main], og_tris_psx[main]
    og_uv = np.array([x[1] for x in uvs[HEAD]])[main]
    og_rows = np.array([x[2] for x in uvs[HEAD]])[main]
    og_elems = np.array([x[0] for x in uvs[HEAD]])[main]
    og_V, og_F = weld(og_tris.reshape(-1, 3), np.arange(len(og_tris) * 3).reshape(-1, 3), 3)
    islands = uv_islands(og_uv, og_F)
    lm_og = original_face_landmarks(og_tris, og_uv)

    parts = reference_bind(reference, "Group[0]", {CHARACTER["head_mat"], "eye", *CHARACTER["inner"]})
    hV, hF = parts[CHARACTER["head_mat"]]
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
    # the throat takes the face's smooth regime too: snapped onto the
    # original's neck box it kept that box's flat facets where they meet the
    # rounded jaw
    shape_w = np.maximum(mask, neck_front_mask(hV, lm_hd))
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
    mask, face_w, ear_w, shape_w = mask[used], face_w[used], ear_w[used], shape_w[used]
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
    m = shape_w[:, None]
    newV = (1 - m) * (base_exact + 0.15 * detail) + m * (base_smooth + detail)
    # relax the scalp and neck (the projection onto the subdivided original
    # leaves faint facet rings there) and where the two regimes meet
    relaxed = proto.taubin(newV, F, 6)
    k = np.clip(1.0 - shape_w / 0.6, 0.0, 1.0)[:, None]
    newV = newV + k * (relaxed - newV)
    # under the jaw the original turns a sharp concave corner from the chin
    # into its neck box, which the projection keeps as flat wedges: relax
    # the throat until they are gone (Taubin keeps its volume)
    throat = neck_front_mask(newV, lm_og)
    # the open edge at the bottom of the neck (and the ring next to it)
    # stays put: relaxed, it flared out sideways
    pinned = np.zeros(len(newV), bool)
    pinned[boundary_vertices(F)] = True
    pinned[np.unique(F[pinned[F].any(1)])] = True
    throat[pinned] = 0.0
    newV = newV + throat[:, None] * (proto.taubin(newV, F, 40) - newV)
    disp = newV - V
    # attachments (eyes, mouth interior) ride with the nearest skin
    tree = cKDTree(V)
    att = []
    for name in ("eye",) + tuple(n for n in CHARACTER["inner"] if n in parts):
        aV, aF = parts[name]
        aW = warp(sim(aV))
        d, i = tree.query(aW, k=8)
        w = 1.0 / np.maximum(d, 1e-3) ** 2
        aW = aW + (w[..., None] * disp[i]).sum(1) / w.sum(1, keepdims=True)
        att.append((name, aW, aF))
    # a reference head without a modelled mouth interior (teeth, tongue)
    # has its lips sealed: slit them along the painted lip line, with a
    # cavity behind, so the jaw can part them
    sealed = not any(n in parts for n in CHARACTER["inner"])
    wall_src = None
    if sealed:
        n_before = len(newV)
        newV, F, dup = cut_mouth(newV, F, lm_og)
        face_w, ear_w = np.concatenate([face_w, face_w[dup]]), np.concatenate([ear_w, ear_w[dup]])
        att.append(("mouth_bag",) + mouth_bag(lm_og))
        wV, wF, wall_src = slit_walls(newV, F, dup, n_before + np.arange(len(dup)), lm_og)
        att.append(("mouth_walls", wV, wF))
        log["mouth_slit_vertices"] = int(len(dup))
        log["mouth_wall_tris"] = int(len(wF))
    # the eyelids (blinks): one shell per eye, behind the upper lid at rest;
    # added after the paint with their own mapping (paint_lids)
    eye = next((a for a in att if a[0] == "eye"), None)
    lids = [eyelid(newV, F, eye[1], eye[2], s) for s in (-1, 1)] if eye is not None else []
    lids = [l for l in lids if l is not None]
    if len(lids) != 2 or not CHARACTER.get("blink", True):
        lids = []
    if lids:
        log["eyelid_turn"] = float(np.mean([l["turn"] for l in lids]))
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
    throat = np.concatenate([neck_front_mask(newV, lm_og), np.zeros(n_att)])
    fw = np.maximum(np.concatenate([face_w, np.ones(n_att)]), throat)
    ew = np.concatenate([ear_w, np.zeros(n_att)])
    fwd = np.array([0.0, 0.0, 1.0])
    side = np.zeros_like(Vt)
    side[:, 0] = np.sign(Vt[:, 0])
    Ns = Ns * (1 - fw - ew).clip(0, 1)[:, None] + fw[:, None] * fwd + ew[:, None] * side
    Ns /= np.maximum(np.linalg.norm(Ns, axis=1, keepdims=True), 1e-12)
    N0 = proto.vertex_normals(Vt, Ft)
    # the jaw (lip sync): its weights ride through the paint refinement; the
    # mouth interior (inner lips, teeth, tongue, throat) takes a dark texel
    jaw_w, pivot = jaw_rig(Vt, lm_og, F, len(newV))
    # the lip corners (the mouth's width)
    lip_w = lip_corner_weights(Vt, lm_og, len(newV))
    lid_w = np.zeros(len(Vt))
    if wall_src is not None:                      # the walls move with their lip
        at = len(newV) + sum(len(aV) for name, aV, _ in att[:-1])
        jaw_w[at:at + len(wall_src)] = jaw_w[wall_src]
        lip_w[at:at + len(wall_src)] = lip_w[wall_src]
    inner = np.concatenate([mouth_interior(newV, N0[:len(newV)], lm_og).astype(float)] +
                           [np.full(len(aV), float(name != "eye")) for name, aV, _ in att])
    face_h = 0.5 * (lm_og["eyeR"][1] + lm_og["eyeL"][1]) - lm_og["chin"][1]
    Vt, Ft, uv, src, (Nt, jaw_w, inner, lip_w, lid_w) = paint_mesh(
        Vt, Ft, Ns, PaintSource(og_tris, og_uv, islands), levels=3,
        attrs=(N0, jaw_w[:, None], inner[:, None], lip_w[:, None], lid_w[:, None]),
        # out past the chin, within the cast's reach - only just under the
        # chin: lower down the frontmost original surface can be a collar
        lift=0.6 * face_h * ((throat > 0.5) & (Vt[:, 1] > lm_og["chin"][1] - 0.35 * face_h)))
    jaw_w, inner, lip_w, lid_w = jaw_w[:, 0], inner[:, 0], lip_w[:, 0], lid_w[:, 0]
    uv = inset_uvs(uv, og_uv)
    if lids:
        # the lids join after the paint, mapped onto the upper lid's own paint
        source = PaintSource(og_tris, og_uv, islands)
        for l in lids:
            lv, lf, luv = paint_lid(l, source, og_uv)
            Ft = np.vstack([Ft, lf + len(Vt)])
            uv = np.vstack([uv, luv])
            src = np.concatenate([src, np.zeros(len(lf), src.dtype)])
            Nt = np.vstack([Nt, proto.vertex_normals(lv, lf)])
            Vt = np.vstack([Vt, lv])
            jaw_w = np.concatenate([jaw_w, np.zeros(len(lv))])
            inner = np.concatenate([inner, np.zeros(len(lv))])
            lip_w = np.concatenate([lip_w, np.zeros(len(lv))])
            lid_w = np.concatenate([lid_w, np.ones(len(lv))])
        lid_turn = float(np.mean([l["turn"] for l in lids]))
        lid_pivot = np.mean([l["c"] for l in lids], 0)
        lid_probe = np.mean([l["edge"] for l in lids], 0)
    mouth_faces = (inner[Ft] > 0.5).all(1)
    if sealed:
        # a slit mouth's faces that span the jaw's border stretch across the
        # opening as the jaw drops: they are its inside (closed, a thin dark
        # line between the lips)
        eye_y = 0.5 * (lm_og["eyeR"][1] + lm_og["eyeL"][1])
        face_h = eye_y - lm_og["chin"][1]
        half = 0.5 * abs(lm_og["mouthL"][0] - lm_og["mouthR"][0])
        fc = Vt[Ft].mean(1)
        near = (np.abs(fc[:, 0]) < 0.7 * half) & (np.abs(fc[:, 1] - lm_og["mouth"][1]) < 0.12 * face_h)   # not the corners
        spans = jaw_w[Ft].max(1) - jaw_w[Ft].min(1) > 0.35
        # toward a corner only the thin ones: a tall face there is the skin
        # beside the corner (dark, it showed with the mouth closed)
        tall = np.ptp(Vt[Ft][..., 1], axis=1) > 0.05 * face_h
        near &= (np.abs(fc[:, 0]) < 0.6 * half) | ~tall
        mouth_faces |= near & spans
        log["mouth_span_tris"] = int((near & spans).sum())
    log["sealed_mouth"] = bool(sealed)
    if pages is not None and mouth_faces.any():
        tex, rows = page_atlas(emd, pages)
        uv[mouth_faces] = darkest_face_uv(tex, rows, int(og_rows[0]), og_uv)
    log["face"] = dict(scale=float(s), landmarks_og={k: np.round(v, 1).tolist() for k, v in lm_og.items()},
                       reference_head_tris=int(len(F)), total_tris=int(len(Ft)),
                       jaw_vertices=int((jaw_w > 0.5).sum()), mouth_interior_tris=int(mouth_faces.sum()),
                       lip_corner_vertices=int((lip_w > 0.5).sum()))
    Vpsx = hd_to_psx(Vt)
    Fpsx = Ft                                     # psx<->hd is a proper rotation: winding kept
    c = Vpsx.mean(0)
    vol = np.einsum("ij,ij->i", Vpsx[Fpsx[:, 0]] - c, np.cross(Vpsx[Fpsx[:, 1]] - c, Vpsx[Fpsx[:, 2]] - c)).sum()
    if vol < 0:                                   # the writer expects outward (positive volume) order
        Fpsx = Fpsx[:, [0, 2, 1]]
        uv = uv[:, [0, 2, 1]]
    N = smooth_normals(Vpsx, Fpsx, hd_to_psx(Nt))
    # the virtual joints (R1SKIN03), palette J + k: the jaw, the upper and
    # the lower lips (the lower ride on the jaw), the eyelids
    Jn = emd.joint_count
    JAW, LIPS_UP, LIPS_LO, LIDS = Jn, Jn + 1, Jn + 2, Jn + 3
    face_h = 0.5 * (lm_og["eyeR"][1] + lm_og["eyeL"][1]) - lm_og["chin"][1]
    pucker = hd_to_psx(np.array([[0.0, 0.0, 0.08 * face_h]]))[0]     # the lips' full forward slide
    x_axis = hd_to_psx(np.array([[1.0, 0.0, 0.0]]))[0]
    mouth_c = hd_to_psx(np.array([[0.0, lm_og["mouth"][1], lm_og["mouth"][2]]]))[0]
    virtual = [dict(parent=HEAD, kind=1, pivot=hd_to_psx(pivot[None])[0], axis=x_axis,
                    probe=hd_to_psx(lm_og["chin"][None])[0]),
               dict(parent=HEAD, kind=2, pivot=mouth_c, axis=x_axis, probe=mouth_c, aux=pucker),
               dict(parent=JAW, kind=2, pivot=mouth_c, axis=x_axis, probe=mouth_c, aux=pucker)]
    if lids:
        virtual.append(dict(parent=HEAD, kind=3, pivot=hd_to_psx(lid_pivot[None])[0], axis=x_axis,
                            probe=hd_to_psx(lid_probe[None])[0], aux=np.array([lid_turn, 0.0, 0.0])))
    J, Wt = face_weights(jaw_w, lip_w, lid_w, (HEAD, LIPS_UP, JAW, LIPS_LO, LIDS))
    return dict(name="face", V=Vpsx, F=Fpsx, N=N, corner_uv=uv, face_row=np.full(len(Fpsx), og_rows[0]),
                face_elem=np.full(len(Fpsx), og_elems[0]), face_part=np.full(len(Fpsx), HEAD), J=J, W=Wt,
                virtual=virtual)


def lip_crease(tex, rows, row, texels, above=16, below=10):
    """The painted parting line between the lips, in page px: per column
    between the mouth corners (texels: the CHARACTERS landmarks) the darkest
    row near the landmarks' mouth line. Returns (u, v) points."""
    H, W = tex.shape[:2]
    page = W // rows
    lum = tex[..., :3].mean(2)
    (x0, _), (x1, _), (_, ym) = texels["mouthR"], texels["mouthL"], texels["mouth"]
    us = np.arange(int(x0 + 0.1 * (x1 - x0)), int(x1 - 0.1 * (x1 - x0)) + 1, 2)
    vs = np.arange(int(ym - above), int(ym + below) + 1)
    pts = []
    for u in us:
        x = np.clip(int((u / PAGE + row) * page), 0, W - 1)
        col = lum[np.clip((vs / PAGE * H).astype(int), 0, H - 1), x]
        col = np.convolve(col, np.array([1.0, 2.0, 1.0]) / 4, mode="same")
        pts.append((u, vs[1:-1][np.argmin(col[1:-1])]))
    return np.array(pts, float)


def bary_uv(P, tri, uv):
    """Corner UVs of points P lying on triangles `tri` (3 corners each) that
    carry the per-corner `uv`."""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    e1, e2, d = b - a, c - a, P - a
    d11, d12, d22 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
    d1, d2 = (d * e1).sum(1), (d * e2).sum(1)
    den = np.where(np.abs(d11 * d22 - d12 * d12) > 1e-18, d11 * d22 - d12 * d12, 1.0)
    l1 = (d22 * d1 - d12 * d2) / den
    l2 = (d11 * d2 - d12 * d1) / den
    return (1 - l1 - l2)[:, None] * uv[:, 0] + l1[:, None] * uv[:, 1] + l2[:, None] * uv[:, 2]


def near_faces(V, F, lm, reach):
    """Faces in front of the head within `reach` mouth half-widths of the
    mouth (fitted frame)."""
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    half = 0.5 * abs(lm["mouthL"][0] - lm["mouthR"][0])
    fc = V[F].mean(1)
    return ((np.abs(fc[:, 0]) < reach * half) & (np.abs(fc[:, 1] - lm["mouth"][1]) < reach * half)
            & (fc[:, 2] > lm["mouth"][2] - 0.3 * (eye_y - lm["chin"][1])))


def lens_opening(V, jaw_w, lm, line):
    """Jaw weights reshaped so the mouth opens as a lens (fitted frame): the
    lower lip follows the jaw fully in the middle and a quarter at the
    corners, the upper lip's corners a little, both meeting past the corners;
    the chin below and the face above keep their weights."""
    smooth = lambda m: m * m * (3 - 2 * m)
    face_h = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1]) - lm["chin"][1]
    half = 0.5 * abs(lm["mouthL"][0] - lm["mouthR"][0])
    u = np.abs(V[:, 0]) / half
    dy = V[:, 1] - np.polyval(line, V[:, 0])
    corner = smooth(np.clip((u - 0.25) / 0.85, 0.0, 1.0))
    lower = jaw_w > 0.5
    fy = smooth(np.clip(1.0 - np.abs(dy) / (0.14 * face_h), 0.0, 1.0))
    target = np.where(lower, 1.0 - 0.75 * corner * fy, 0.2 * corner * fy)
    ring = smooth(np.clip((1.9 - u) / 0.5, 0.0, 1.0)) * (V[:, 2] > lm["mouth"][2] - 0.3 * face_h)
    return (1 - ring) * jaw_w + ring * np.where(lower, np.minimum(jaw_w, target), np.maximum(jaw_w, target))


def texels_to_surface(tris, uv, texels):
    """The front-most surface point (fitted frame: z forward) whose UV is
    each texel (page px), NaN where no triangle maps it."""
    p = np.asarray(texels, float) / PAGE
    a, b, c = uv[:, 0], uv[:, 1], uv[:, 2]
    e1, e2 = b - a, c - a
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    d = p[:, None, :] - a[None]
    l1 = (d[..., 0] * e2[None, :, 1] - d[..., 1] * e2[None, :, 0]) * inv[None]
    l2 = (e1[None, :, 0] * d[..., 1] - e1[None, :, 1] * d[..., 0]) * inv[None]
    hit = ok[None] & (l1 >= -1e-6) & (l2 >= -1e-6) & (l1 + l2 <= 1 + 1e-6)
    P = (1 - l1 - l2)[..., None] * tris[None, :, 0] + l1[..., None] * tris[None, :, 1] + l2[..., None] * tris[None, :, 2]
    z = np.where(hit, P[..., 2], -np.inf)
    k = z.argmax(1)
    out = P[np.arange(len(p)), k]
    out[~hit.any(1)] = np.nan
    return out


def eyelid_curtains(tris, uv, eyes, face_h, rows=8, cols=18):
    """Closed upper lids for the painted eyes (fitted frame), one curtain per
    eye: built shut on the face from the lash line's top down past the
    opening's bottom, a hair in front of the surface. Its paint is the lid
    above the eye pulled down: a straight band of clean lid skin over most
    of it (following the lash curve, the band dipped into the eyeliner at
    the corners), then the lashes down to the opening's top in its last row
    of faces - the lash line at a closed eye's edge. `eyes`: the CHARACTERS annotations; tris / uv: the face's
    triangles and per-corner UVs. Returns V, F (facing forward), per-corner
    UVs and the lash lines' mean height (the curtains fold up onto it)."""
    allV, allF, allUV, lash_y = [], [], [], []
    for e in eyes:
        (x0, y0), (x1, y1) = sorted(e["corners"])
        xm, hw = 0.5 * (x0 + x1), 0.5 * (x1 - x0)
        line = lambda u: y0 + (y1 - y0) * (u - x0) / (x1 - x0)
        curve = lambda u, apex: line(u) + (apex - line(xm)) * np.clip(1 - ((u - xm) / hw) ** 2, 0, 1)
        us = np.linspace(x0 - 4.0, x1 + 4.0, cols)                  # past the corners' liner
        fs = np.linspace(0.0, 1.0, rows)
        U, Fr = np.meshgrid(us, fs)
        lash, top, bottom = curve(U, e["lash"]), curve(U, e["top"]), curve(U, e["bottom"])
        # a margin all round: pinched to nothing at the corners, the liner there showed
        where = np.stack([U, lash - 2.0 + Fr * (bottom - lash + 4.5)], -1).reshape(-1, 2)
        P = texels_to_surface(tris, uv, where)
        if np.isnan(P).any():
            raise SystemExit(f"eye at {e['corners']}: the face does not map texels around it")
        P[:, 2] += 0.008 * face_h
        last = np.arange(rows)[:, None] == rows - 1
        band = min(3.0, e["lash"] - 1 - e["skin"])                     # clean skin, clear of the lash tips
        skin = e["skin"] + band * Fr / fs[-2]
        v = np.where(last, top, skin)
        tuv = np.stack([U, v], -1).reshape(-1, 2) / PAGE
        F = []
        for i in range(rows - 1):
            for j in range(cols - 1):
                k = i * cols + j
                F += [(k, k + cols, k + 1), (k + 1, k + cols, k + cols + 1)]
        F = np.array(F, np.int64)
        n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        if n[:, 2].sum() < 0:
            F = F[:, [0, 2, 1]]
        allF.append(F + sum(len(x) for x in allV))
        allV.append(P)
        allUV.append(tuv[F])
        lash_y.append(P[:cols, 1].max())
    return np.vstack(allV), np.vstack(allF), np.vstack(allUV), float(np.mean(lash_y))


def weld_part(m):
    """A part mesh with its corners welded by position (an installed part
    repeats a vertex across texture seams): the same faces and per-corner
    UVs, shared vertices, their normals averaged."""
    key = np.round(m["V"], 3)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel()
    N = np.zeros((len(first), 3))
    np.add.at(N, inv, m["N"])
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    return dict(m, V=m["V"][first], F=inv[m["F"]], N=N, J=m["J"][first], W=m["W"][first])


def split_faces(m):
    """Every face split in four at its edge midpoints (shape, normals and
    paint unchanged): finer faces for the rig."""
    V, F = m["V"], m["F"]
    e = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    edges, inv = np.unique(e, axis=0, return_inverse=True)
    inv = inv.ravel()
    mid = len(V) + inv.reshape(3, -1).T                       # midpoints of (01, 12, 20)
    V2 = np.vstack([V, 0.5 * (V[edges[:, 0]] + V[edges[:, 1]])])
    N2 = np.vstack([m["N"], m["N"][edges[:, 0]] + m["N"][edges[:, 1]]])
    N2 /= np.maximum(np.linalg.norm(N2, axis=1, keepdims=True), 1e-12)
    a, b, c = F[:, 0], F[:, 1], F[:, 2]
    ab, bc, ca = mid[:, 0], mid[:, 1], mid[:, 2]
    F2 = np.concatenate([np.stack(t, 1) for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
    u = m["corner_uv"]
    uab, ubc, uca = (u[:, 0] + u[:, 1]) / 2, (u[:, 1] + u[:, 2]) / 2, (u[:, 2] + u[:, 0]) / 2
    uv2 = np.concatenate([np.stack(t, 1) for t in ((u[:, 0], uab, uca), (uab, u[:, 1], ubc), (uca, ubc, u[:, 2]),
                                                    (uab, ubc, uca))])
    rep = lambda x: np.tile(x, 4)
    J2 = np.vstack([m["J"], m["J"][edges[:, 0]]])
    W2 = np.vstack([m["W"], m["W"][edges[:, 0]]])
    return dict(m, V=V2, F=F2, N=N2, corner_uv=uv2, face_row=rep(m["face_row"]), face_elem=rep(m["face_elem"]),
                face_part=rep(m["face_part"]), J=J2, W=W2)


def rig_original_face(emd, gr, uvs, log, pages):
    """The head as the body build has it - the original part, refined, all
    its triangles, its paint exactly the original's - a step finer so the
    lips bend smoothly, slit along the painted parting line between the
    lips and rigged: the jaw, the lips (stretch and pucker), curtain lids. The 1996 face
    is painted as a straight front projection, so the parting line found on
    the page lies on the surface at that line's x and y."""
    R, T = gr["bindR"], gr["bindT"]
    part = emd.parts[HEAD]
    tris = (part["V"] @ R[HEAD].T + T[HEAD])[part["F"]]
    main = head_main_triangles(uvs)
    og_uv = np.array([x[1] for x in uvs[HEAD]])[main]
    og_row = int(np.array([x[2] for x in uvs[HEAD]])[main][0])
    lm = original_face_landmarks(psx_to_hd(tris[main]), og_uv)
    # the head as the body build has it (the installed refined part, or the
    # original subdivided), one step finer for the lips to bend smoothly
    m = next(x for x in gr["meshes"] if x["name"] == f"part{HEAD}")
    m = split_faces(weld_part(m))
    V, F, cuv = psx_to_hd(m["V"]), m["F"], m["corner_uv"]
    eye_y = 0.5 * (lm["eyeR"][1] + lm["eyeL"][1])
    face_h = eye_y - lm["chin"][1]
    half = 0.5 * abs(lm["mouthL"][0] - lm["mouthR"][0])
    # the parting line on this surface: each crease texel's point on the
    # front faces near the mouth (same page as the face)
    tex, rows = page_atlas(emd, pages)
    crease = lip_crease(tex, rows, og_row, CHARACTER["texels"])
    fc = V[F].mean(1)
    near = np.flatnonzero((np.abs(fc[:, 0]) < 1.5 * half) & (np.abs(fc[:, 1] - lm["mouth"][1]) < 0.25 * face_h)
                          & (m["face_row"] == og_row) & (fc[:, 2] > lm["mouth"][2] - 0.2 * face_h))
    pts = []
    for texel in crease:
        hits = texel_to_surface(V[F[near]], cuv[near], texel)
        if hits:
            pts.append(max(hits, key=lambda h: h[2]))
    pts = np.array(pts)
    line = np.polyfit(pts[:, 0], pts[:, 1], 2)
    log["lip_crease_points"] = int(len(pts))
    # an exact edge loop along it, then the lips parted between the corners
    # (shading: the part's own normals - an installed part is refined flat,
    # its roundness is in its normals; recomputed, its facets showed)
    N0 = psx_to_hd(m["N"])
    Vc, Fc, (Nc,), _, parent = cut_at_level(V, F, V[:, 1] - np.polyval(line, V[:, 0]), 0.0, attrs=(N0,))
    cuv = np.stack([bary_uv(Vc[Fc[:, c]], V[F[parent]], cuv[parent]) for c in range(3)], 1)
    rows_f, elems_f = m["face_row"][parent], m["face_elem"][parent]
    n_cut = len(Vc)
    Vc, Fc, dup = cut_mouth(Vc, Fc, lm, line)
    Nc = np.vstack([Nc, Nc[dup]])
    n_head = len(Vc)
    # behind the parted lips: their walls and a dark cavity
    wV, wF, wall_src = slit_walls(Vc, Fc, dup, n_cut + np.arange(len(dup)), lm)
    bV, bF = mouth_bag(lm)
    # the cavity stays behind the skin (the 1996 face curves back toward
    # the corners faster than the cavity's front)
    o = bV + np.array([0.0, 0.0, face_h])
    t = ray_hits(o, np.array([0.0, 0.0, -1.0]), Vc[Fc[near_faces(Vc, Fc, lm, 2.0)]])
    bV[:, 2] = np.where(np.isfinite(t), np.minimum(bV[:, 2], o[:, 2] - t - 0.02 * face_h), bV[:, 2])
    # (a dark red of the page where the face's own darkest paint is hair)
    dark = np.array(CHARACTER["mouth_paint"]) / PAGE if "mouth_paint" in CHARACTER else darkest_face_uv(tex, rows, og_row, og_uv)
    # the upper lids (blinks), a curtain over each painted eye
    eyes = CHARACTER.get("eyes", ())
    if eyes:
        on_face = np.flatnonzero(rows_f == og_row)
        lV, lF, luv, lash_y = eyelid_curtains(Vc[Fc[on_face]], cuv[on_face], eyes, face_h)
    else:
        lV, lF, luv = np.zeros((0, 3)), np.zeros((0, 3), np.int64), np.zeros((0, 3, 2))
    Vt = np.vstack([Vc, wV, bV, lV])
    Ft = np.vstack([Fc, wF + n_head, bF + n_head + len(wV), lF + n_head + len(wV) + len(bV)])
    n_inner = len(wF) + len(bF)
    cuv = np.concatenate([cuv, np.broadcast_to(dark, (n_inner, 3, 2)), luv])
    rows_f = np.concatenate([rows_f, np.full(n_inner + len(lF), og_row)])
    elems_f = np.concatenate([elems_f, np.full(n_inner + len(lF), elems_f[near[0]])])
    Nt = np.vstack([Nc, proto.vertex_normals(wV, wF), proto.vertex_normals(bV, bF),
                    np.tile([0.0, 0.0, 1.0], (len(lV), 1))])
    jaw_w, pivot = jaw_rig(Vt, lm, Fc, n_head)
    jaw_w[:n_head] = lens_opening(Vt[:n_head], jaw_w[:n_head], lm, line)
    lip_w = lip_corner_weights(Vt, lm, n_head)
    jaw_w[n_head:n_head + len(wV)] = jaw_w[wall_src]            # the walls move with their lip
    lip_w[n_head:n_head + len(wV)] = lip_w[wall_src]
    lid_w = np.zeros(len(Vt))
    lid_w[len(Vt) - len(lV):] = 1.0
    jaw_w[len(Vt) - len(lV):] = lip_w[len(Vt) - len(lV):] = 0.0
    log["face"] = dict(tris=int(len(Ft)), slit_vertices=int(len(dup)), inner_tris=int(n_inner),
                       jaw_vertices=int((jaw_w > 0.5).sum()), lip_vertices=int((lip_w > 0.5).sum()))
    Vpsx = hd_to_psx(Vt)
    N = smooth_normals(Vpsx, Ft, hd_to_psx(Nt))
    Jn = emd.joint_count
    JAW = Jn
    pucker = hd_to_psx(np.array([[0.0, 0.0, 0.08 * face_h]]))[0]
    x_axis = hd_to_psx(np.array([[1.0, 0.0, 0.0]]))[0]
    mouth_c = hd_to_psx(np.array([[0.0, lm["mouth"][1], lm["mouth"][2]]]))[0]
    virtual = [dict(parent=HEAD, kind=1, pivot=hd_to_psx(pivot[None])[0], axis=x_axis,
                    probe=hd_to_psx(lm["chin"][None])[0]),
               dict(parent=HEAD, kind=2, pivot=mouth_c, axis=x_axis, probe=mouth_c, aux=pucker),
               dict(parent=JAW, kind=2, pivot=mouth_c, axis=x_axis, probe=mouth_c, aux=pucker)]
    if eyes:
        # the lids fold up onto the lash lines' height (open: out of sight)
        lid_pivot = hd_to_psx(np.array([[0.0, lash_y, lV[:, 2].max()]]))[0]
        virtual.append(dict(parent=HEAD, kind=4, pivot=lid_pivot, axis=hd_to_psx(np.array([[0.0, 1.0, 0.0]]))[0],
                            probe=lid_pivot))
    log["face"]["lid_tris"] = int(len(lF))
    J, Wt = face_weights(jaw_w, lip_w, lid_w, (HEAD, Jn + 1, JAW, Jn + 2, Jn + 3))
    return dict(name="face", V=Vpsx, F=Ft, N=N, corner_uv=cuv, face_row=rows_f, face_elem=elems_f,
                face_part=np.full(len(Ft), HEAD), J=J, W=Wt, virtual=virtual)


def face_weights(jaw_w, lip_w, lid_w, joints):
    """Per-vertex joints and weights (4 each) from the jaw, lip and eyelid
    weights; `joints` = (head, upper lips, jaw, lower lips, lids). A lip
    vertex follows the jaw as much as its lip does; the lids and the mouth
    never share a vertex, so four influences always suffice."""
    j, c, l = (np.clip(x, 0.0, 1.0) for x in (jaw_w, lip_w, lid_w))
    full = np.stack([(1 - j) * (1 - c) * (1 - l), (1 - j) * c * (1 - l), j * (1 - c) * (1 - l), j * c * (1 - l), l], 1)
    order = np.argsort(-full, axis=1, kind="stable")[:, :4]
    W = np.take_along_axis(full, order, 1)
    W /= np.maximum(W.sum(1, keepdims=True), 1e-12)
    return np.asarray(joints, np.int64)[order], W


def smooth_normals(V, F, carried):
    """Shading normals: the ones carried through refinement (so midpoints of
    flat splits shade like the curved surface they approximate), oriented
    like the outward geometric normals of the final (writer-ordered) mesh."""
    G = proto.vertex_normals(V, F)
    N = carried / np.maximum(np.linalg.norm(carried, axis=1, keepdims=True), 1e-12)
    flip = (N * G).sum(1) < 0
    N[flip] = -N[flip]
    return N


# --------------------------------------------------------------- the hands --
LEFT_HAND, RIGHT_HAND = 11, 14
# original part -> (reference hand mesh group, reference wrist joint), same side
# (the original arm 9-11 is on the character's left: PSX +z = reference +x)
HAND_REFERENCE = {LEFT_HAND: ("Group[30]", 14), RIGHT_HAND: ("Group[10]", 9)}


def reference_joint(glb, k):
    import render_hd_reference as hdref
    g = hdref.Gltf(glb)
    return g.world({})[g.j["skins"][0]["joints"][k]][:3, 3]


def hand_frame(P, wrist):
    """Rows (finger axis, palm normal, f x p) of a hand: the finger axis is
    the principal direction away from the wrist; the palm normal is the
    hand's thinnest direction, signed toward the side the fingertips curl to
    (the farthest 15% along the axis), measured from the axis line through
    the wrist (the thumb pulls the centroid sideways, not the axis)."""
    X = P - wrist
    _, _, Vt = np.linalg.svd(X - X.mean(0))
    f = Vt[0] if (X @ Vt[0]).max() > -(X @ Vt[0]).min() else -Vt[0]
    n3 = Vt[2] - (Vt[2] @ f) * f
    n3 /= np.linalg.norm(n3)
    along = X @ f
    tip = X[along >= np.quantile(along, 0.85)].mean(0)
    p = n3 if tip @ n3 > 0 else -n3
    return np.stack([f, p, np.cross(f, p)])


# Chris's hand paint on page row 0 (page pixels): the original design is a
# fingerless glove. Four finger columns (dark gaps between them) from the
# knuckles (v0) to the tips (v1), the thumb patch, and the skin opening on
# the back of the glove; everything else on the block is glove.
HAND_PAINT = dict(columns=[(400, 418), (418, 437), (437, 457), (457, 475)], finger_v=(692, 774),
                  thumb=(481, 499, 662, 688), back=(415, 472, 588, 642))


def cut_at_level(V, F, val, level, attrs=()):
    """Split every triangle crossed by the level set val == level so the
    mesh has an exact edge loop there (new vertices interpolate V and the
    per-vertex attrs). Keeps each triangle's winding."""
    d = val - level
    newV, new_attr, new_val = [V], [[a] for a in attrs], [val]
    n = len(V)
    cache = {}

    def point(a, b):
        nonlocal n
        key = (min(a, b), max(a, b))
        if key not in cache:
            t = d[a] / (d[a] - d[b])
            newV.append((V[a] + t * (V[b] - V[a]))[None])
            for lst, arr in zip(new_attr, attrs):
                lst.append((arr[a] + t * (arr[b] - arr[a]))[None])
            new_val.append(np.array([level]))
            cache[key] = n
            n += 1
        return cache[key]
    out, parent = [], []
    for fi, tri in enumerate(F):
        s = np.sign(d[tri])
        if not ((s > 0).any() and (s < 0).any()):
            out.append(tuple(tri))
            parent.append(fi)
            continue
        # rotate so the lone vertex (the one whose side differs) comes first
        for r in range(3):
            a, b, c = tri[r], tri[(r + 1) % 3], tri[(r + 2) % 3]
            if s[r] != 0 and np.sign(d[b]) != s[r] and np.sign(d[c]) != s[r]:
                break
        else:
            out.append(tuple(tri))
            parent.append(fi)
            continue
        if d[b] == 0 or d[c] == 0:                  # passes through a vertex: one split
            o = c if d[b] == 0 else b
            pa = point(a, o)
            if d[b] == 0:                           # keep the winding: a, b, c order
                tris = [(a, b, pa), (pa, b, c)]
            else:
                tris = [(a, pa, c), (pa, b, c)]
        else:
            pab, pac = point(a, b), point(a, c)
            tris = [(a, pab, pac), (pab, b, c), (pab, c, pac)]
        out += tris
        parent += [fi] * len(tris)
    return (np.vstack(newV), np.array(out, np.int64), [np.vstack(l) if l[0].ndim > 1 else np.concatenate(l) for l in new_attr],
            np.concatenate(new_val), np.array(parent))


def face_components(F, sel):
    """Connected components (by shared vertices) of the selected faces."""
    idx = np.flatnonzero(sel)
    parent = {int(f): int(f) for f in idx}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    by_v = defaultdict(list)
    for f in idx:
        for v in F[f]:
            by_v[int(v)].append(int(f))
    for fs in by_v.values():
        r0 = find(fs[0])
        for f in fs[1:]:
            r = find(f)
            if r != r0:
                parent[r] = r0
    comps = defaultdict(list)
    for f in idx:
        comps[find(int(f))].append(int(f))
    return sorted(comps.values(), key=len, reverse=True)


RIGHT_GRIPS = [f"Group[{k}]" for k in (10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 21, 22, 23, 24)]
WRIST_OF_SIDE = {"L": 14, "R": 9}


def reference_hand(reference, group):
    """A reference hand mesh (bind pose, welded) and which faces are bare skin."""
    parts = reference_bind(reference, group, {"hand_leather", "hand_skin"})
    Vs, Fs, skin = [], [], []
    off = 0
    for name, (V_, F_) in parts.items():
        Vs.append(V_)
        Fs.append(F_ + off)
        skin.append(np.full(len(F_), name == "hand_skin"))
        off += len(V_)
    V, F = weld(np.vstack(Vs), np.vstack(Fs))
    return V, F, np.concatenate(skin)


def surface_samples(tris, n=3000, seed=0):
    rng = np.random.default_rng(seed)
    a = 0.5 * np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
    t = rng.choice(len(tris), n, p=a / a.sum())
    r1, r2 = rng.random(n), rng.random(n)
    s = np.sqrt(r1)
    return (1 - s)[:, None] * tris[t, 0] + (s * (1 - r2))[:, None] * tris[t, 1] + (s * r2)[:, None] * tris[t, 2]


def place_reference_hand(hV, wrist, A_hd, A_og, O):
    """Reference hand vertices in the block's frame coordinates (along, palm,
    side): length exact, width/thickness following the block within 15%,
    centred across it."""
    Q = (hV - wrist) @ A_hd.T
    sf = O[:, 0].max() / Q[:, 0].max()
    scale = np.array([sf, sf, sf])
    for k in (1, 2):
        ratio = np.ptp(O[:, k]) / (np.ptp(Q[:, k]) * sf)
        scale[k] = sf * float(np.clip(ratio, 0.85, 1.15))
    Q = Q * scale
    for k in (1, 2):
        Q[:, k] += 0.5 * (O[:, k].min() + O[:, k].max()) - 0.5 * (Q[:, k].min() + Q[:, k].max())
    return Q, scale


def fit_and_paint_hand(otris, ouv, orow, oel, side, reference, page, log, key, groups, finger_layout=None):
    """A hand with fingers replacing an original hand block (otris: its
    triangles in joint-local PSX coordinates, ouv: engine UVs on page row 0).

    The block's frame: finger axis by PCA; palm side from the paint (the
    fingerless glove's opening is on the back of the hand). The reference
    hand of the same side (one of `groups`; several = pick the best surface
    fit, e.g. the grip that matches a weapon fist) is oriented so its thumb
    sits on the block's thumb side (the thumb patch when painted, else the
    better fit), scaled to the block and painted as the original design:
    glove from the block's glove faces (box mapped), each finger from its own
    painted finger column, the thumb from the thumb patch. Returns the mesh
    (joint-local PSX) and the finger layout used (for fists without finger
    texels, pass the open hand's layout)."""
    hp = HAND_PAINT
    oV, oF = weld(otris.reshape(-1, 3), np.arange(len(otris) * 3).reshape(-1, 3), 3)
    cpx = ouv.mean(1) * PAGE
    in_box = lambda x0, x1, y0, y1: (cpx[:, 0] >= x0) & (cpx[:, 0] <= x1) & (cpx[:, 1] >= y0) & (cpx[:, 1] <= y1)
    og_finger = in_box(hp["columns"][0][0], hp["columns"][-1][1], hp["finger_v"][0] - 4, hp["finger_v"][1] + 4)
    og_thumb = in_box(*hp["thumb"])
    og_back = in_box(*hp["back"])
    # glove faces: dark paint or the back opening (fists paint their curled
    # fingers elsewhere on the page, in skin tones)
    lum = np.array([page[int(np.clip(c[1], 0, page.shape[0] - 1)), int(np.clip(c[0], 0, page.shape[1] - 1))].mean()
                    for c in cpx]) / 255.0
    og_glove = ((lum < 0.3) | og_back) & ~og_finger & ~og_thumb
    A_og = hand_frame(oV, np.zeros(3))
    if og_back.any():
        tn = np.cross(otris[:, 1] - otris[:, 0], otris[:, 2] - otris[:, 0])
        tn *= 1.0 if (tn * (otris.mean(1) - oV.mean(0))).sum() > 0 else -1.0
        pb = -tn[og_back].sum(0)
        pb -= (pb @ A_og[0]) * A_og[0]
        pb /= np.linalg.norm(pb)
        A_og = np.stack([A_og[0], pb, np.cross(A_og[0], pb)])
    O = oV @ A_og.T
    samples = surface_samples(otris) @ A_og.T
    tree_o = cKDTree(samples)
    wrist = reference_joint(reference, WRIST_OF_SIDE[side])
    best = None
    for group in groups:
        hV, hF, skin = reference_hand(reference, group)
        A0 = hand_frame(hV, wrist)
        comps0 = face_components(hF, skin)[:5]
        if len(comps0) < 5:                            # (one pose has no bare fingertips to paint by)
            continue
        for flip in (False, True):
            A_hd = np.stack([A0[0], -A0[1], -A0[2]]) if flip else A0
            Qr = (hV - wrist) @ A_hd.T
            r_thumb = min([Qr[np.unique(hF[c])] for c in comps0], key=lambda m: m[:, 0].mean()).mean(0)
            if og_thumb.any():
                og_side = (oV[np.unique(oF[og_thumb])].mean(0) - oV.mean(0)) @ A_og[2]
                if np.sign(r_thumb[2] - Qr[:, 2].mean()) != np.sign(og_side):
                    continue
            Q, scale = place_reference_hand(hV, wrist, A_hd, A_og, O)
            d1 = tree_o.query(Q)[0].mean()
            d2 = cKDTree(Q).query(samples)[0].mean()
            score = d1 + d2
            if best is None or score < best[0]:
                best = (score, group, hV, hF, skin, Q, scale)
    score, group, hV, hF, skin, Q, scale = best
    V = Q @ A_og
    F = hF
    c = V.mean(0)
    if np.einsum("ij,ij->i", V[F[:, 0]] - c, np.cross(V[F[:, 1]] - c, V[F[:, 2]] - c)).sum() < 0:
        F = F[:, [0, 2, 1]]
    # --- the knuckle line and the finger columns
    if og_finger.any():
        knuckle_frac = O[np.unique(oF[og_finger])][:, 0].min() / O[:, 0].max()
    else:
        knuckle_frac = finger_layout["knuckle_frac"]
    comps = face_components(F, skin)[:5]
    means = [Q[np.unique(F[cf])].mean(0) for cf in comps]
    thumb_c = int(np.argmin([m[0] for m in means]))
    fingers = [k for k in range(len(comps)) if k != thumb_c]
    thumb_side = np.sign(means[thumb_c][2] - Q[:, 2].mean())
    fingers.sort(key=lambda k: -thumb_side * means[k][2])          # index finger first
    if og_finger.any():
        side_of_col = []
        for x0, x1 in hp["columns"]:
            pts = texel_to_surface(otris, ouv, (0.5 * (x0 + x1), 0.5 * sum(hp["finger_v"])))
            side_of_col.append(float(np.mean([p @ A_og[2] for p in pts])) if pts else 0.0)
        col_order = sorted(range(len(hp["columns"])), key=lambda k: -thumb_side * side_of_col[k])
    else:
        col_order = finger_layout["col_order"]
    knuckle = knuckle_frac * Q[:, 0].max()
    comp_of = np.full(len(F), -1)
    for k in fingers + [thumb_c]:
        comp_of[comps[k]] = 4 if k == thumb_c else fingers.index(k)
    V, F, (Q,), _, parent = cut_at_level(V, F, Q[:, 0].copy(), knuckle, (Q,))
    comp_of = comp_of[parent]
    fmeans = np.array([means[k][2] for k in fingers])
    fc = Q[F].mean(1)
    flab = np.where(fc[:, 0] >= knuckle, np.abs(fc[:, 2][:, None] - fmeans[None]).argmin(1), -1)
    flab = np.where(comp_of == 4, 4, np.where(comp_of >= 0, comp_of, flab))
    # --- glove: box mapped onto the block's glove faces
    N0 = proto.vertex_normals(V, F)
    Nsm = proto.vertex_normals(proto.taubin(V.copy(), F, 10), F)
    axes = np.vstack([A_og, -A_og])
    Ns = axes[(Nsm @ axes.T).argmax(1)]
    gsrc = np.flatnonzero(og_glove)
    gV, gF = weld(otris[gsrc].reshape(-1, 3), np.arange(len(gsrc) * 3).reshape(-1, 3), 3)
    ps = PaintSource(otris[gsrc], ouv[gsrc], uv_islands(ouv[gsrc], gF), reach=150.0)
    for _ in range(2):
        vt, _ = ps.cast(V, Ns)
        isl = ps.islands[vt][F]
        mark = (flab < 0) & ~((isl[:, 0] == isl[:, 1]) & (isl[:, 1] == isl[:, 2]))
        if not mark.any():
            break
        V, F, (Q, Nsm, N0), parent = refine(V, F, mark, (Q, Nsm, N0))
        Ns = axes[(Nsm @ axes.T).argmax(1)]
        flab = flab[parent]
    uv = np.zeros((len(F), 3, 2))
    src = np.zeros(len(F), np.int64)
    vt, vb = ps.cast(V, Ns)
    for f in np.flatnonzero(flab < 0):
        t0 = vt[F[f, 0]]
        same = all(ps.islands[vt[v]] == ps.islands[t0] for v in F[f])
        for cc in range(3):
            v = F[f, cc]
            if same:
                uv[f, cc] = vb[v] @ ps.uv[vt[v]]
            else:
                b = np.maximum(ps.plane_bary(t0, V[v], Ns[v]), -0.6)
                uv[f, cc] = (b / b.sum()) @ ps.uv[t0]
        src[f] = gsrc[t0]
    # --- fingers and thumb: their painted columns, light middle, shaded sides
    for lab in range(5):
        fl = np.flatnonzero(flab == lab)
        if not len(fl):
            continue
        vs = np.unique(F[fl])
        P = Q[vs]
        if lab < 4:
            x0, x1 = hp["columns"][col_order[lab]]
            y0, y1 = hp["finger_v"]
        else:
            x0, x1, y0, y1 = hp["thumb"]
        base = P[P[:, 0] <= np.quantile(P[:, 0], 0.1)].mean(0)
        dist = np.linalg.norm(P - base, axis=1)
        t = dist / max(dist.max(), 1e-9)
        bins = np.minimum((t * 6).astype(int), 5)
        cen = np.array([P[bins == b].mean(0) if (bins == b).any() else base for b in range(6)])
        lat = P[:, 2] - cen[bins, 2]
        r = max(np.abs(lat).max(), 1e-6)
        u_px = 0.5 * (x0 + x1) + 0.5 * (x1 - x0 - 3) * np.clip(lat / r, -1, 1)
        v_px = y0 + 2 + (y1 - y0 - 4) * t
        vuv = dict(zip(vs.tolist(), np.stack([u_px, v_px], 1) / PAGE))
        for f in fl:
            for cc in range(3):
                uv[f, cc] = vuv[int(F[f, cc])]
            src[f] = gsrc[0]
    N = smooth_normals(V, F, N0)
    log[key] = dict(reference=group, fit=round(float(score), 1), scale=np.round(scale, 1).tolist(), tris=int(len(F)),
                    knuckle_frac=round(float(knuckle_frac), 3), labels={str(k): int((flab == k).sum()) for k in range(-1, 5)})
    return (dict(V_local=V, F=F, N_local=N, corner_uv=uv, face_row=orow[src], face_elem=oel[src]),
            dict(knuckle_frac=knuckle_frac, col_order=col_order))


def sculpt_hand(emd, part_j, uvs, reference, page, log):
    part = emd.parts[part_j]
    otris = part["V"].astype(float)[part["F"]]
    ouv = np.array([x[1] for x in uvs[part_j]])
    orow = np.array([x[2] for x in uvs[part_j]])
    oel = np.array([x[0] for x in uvs[part_j]])
    side = "L" if part_j == LEFT_HAND else "R"
    return fit_and_paint_hand(otris, ouv, orow, oel, side, reference, page, log, f"hand{part_j}",
                              [HAND_REFERENCE[part_j][0]])


def load_engine_obj(path):
    """An engine OBJ export (RE1_ENTITY_OBJ_EXPORT_DIR): per element, the
    triangles in joint-local PSX coordinates (y flipped back), their engine
    UVs and normals, in TMD order."""
    V, T, N, F, el, cur = [], [], [], [], [], -1
    for ln in Path(path).read_text().splitlines():
        if ln.startswith("g element_"):
            cur = int(ln.split("_")[1])
        elif ln.startswith("v "):
            V.append([float(x) for x in ln.split()[1:4]])
        elif ln.startswith("vt "):
            a, b = map(float, ln.split()[1:3])
            T.append([a, 1.0 - b])
        elif ln.startswith("vn "):
            N.append([float(x) for x in ln.split()[1:4]])
        elif ln.startswith("f "):
            F.append([int(x.split("/")[0]) - 1 for x in ln.split()[1:4]])
            el.append(cur)
    flip = np.array([1.0, -1.0, 1.0])
    V, T, N, F = np.array(V) * flip, np.array(T), np.array(N) * flip, np.array(F)
    elements = sum(1 for ln in Path(path).read_text().splitlines() if ln.startswith("# re1_element "))
    return dict(tris=V[F], uv=T[F], nrm=N[F], elem=np.array(el), elements=elements)


def weapon_hand_faces(o):
    """The fist of a weapon part: the connected piece (welded positions)
    whose triangles are mostly painted from the hand texels (the weapon is
    separate pieces; a few of its faces reuse hand texels, and the fist
    reuses a few weapon texels, so whole pieces decide)."""
    t = o["tris"]
    V, F = weld(t.reshape(-1, 3), np.arange(len(t) * 3).reshape(-1, 3), 2)
    cpx = o["uv"].mean(1) * PAGE
    tex = (cpx[:, 0] >= 395) & (cpx[:, 1] >= 120) & (cpx[:, 1] <= 780)
    hand = np.zeros(len(t), bool)
    for c in face_components(F, np.ones(len(F), bool)):
        if tex[c].mean() >= 0.6:
            hand[c] = True
    return hand


def sculpt_weapon_hand(obj_path, reference, page, finger_layout, log):
    """A weapon file's hand part (a fist on the weapon): the weapon's own
    triangles stay exactly as they are; the fist becomes the best-fitting
    gripping reference hand, painted like the free hands."""
    o = load_engine_obj(obj_path)
    hand = weapon_hand_faces(o)
    key = Path(obj_path).name.split("_source")[0]
    h, _ = fit_and_paint_hand(o["tris"][hand], o["uv"][hand], np.zeros(hand.sum(), np.int64), o["elem"][hand], "R",
                              reference, page, log, key, RIGHT_GRIPS, finger_layout)
    wt = o["tris"][~hand][:, ::-1]                       # to the writer's order (it reverses back to TMD order)
    wn = o["nrm"][~hand][:, ::-1]
    wu = o["uv"][~hand][:, ::-1]
    n0 = len(h["V_local"])
    V = np.vstack([h["V_local"], wt.reshape(-1, 3)])
    N = np.vstack([h["N_local"], wn.reshape(-1, 3)])
    F = np.vstack([h["F"], n0 + np.arange(len(wt) * 3).reshape(-1, 3)])
    uv = np.concatenate([h["corner_uv"], wu])
    elems = np.concatenate([h["face_elem"], o["elem"][~hand]])
    log[key]["weapon_tris"] = int((~hand).sum())
    return dict(V_local=V, F=F, N_local=N, corner_uv=uv, face_row=np.zeros(len(F), np.int64), face_elem=elems), o["elements"]


def hand_skin_mesh(h, gr, part_j):
    R, T = gr["bindR"][part_j], gr["bindT"][part_j]
    V = h["V_local"] @ R.T + T
    N = h["N_local"] @ R.T
    n = len(V)
    J = np.zeros((n, 4), np.int64)
    J[:, 0] = part_j
    W = np.zeros((n, 4))
    W[:, 0] = 1.0
    return dict(name=f"hand{part_j}", V=V, F=h["F"], N=N, corner_uv=h["corner_uv"], face_row=h["face_row"],
                face_elem=h["face_elem"], face_part=np.full(len(h["F"]), part_j), J=J, W=W)


def write_r1mesh(h, path, elements=1):
    """Rigid replacement for one original TMD object (TmdAnimation.cpp
    ApplyEntityTmdReplacement): per element u32 vertices, u32 triangles,
    vertices of 11 floats (engine-local position (PSX y flipped), normal,
    colour 1,1,1, engine uv), u16 indices in TMD order."""
    import struct as st
    flip = np.array([1.0, -1.0, 1.0])
    with open(path, "wb") as f:
        f.write(st.pack("<8sII", b"R1MESH01", 0, elements))
        for e in range(elements):
            sel = np.flatnonzero(h["face_elem"] == e)
            verts, index, remap = [], [], {}
            for fi in sel:
                tri = []
                for c in range(3):
                    vi = int(h["F"][fi, c])
                    uvk = tuple(np.round(h["corner_uv"][fi, c], 5))
                    key = (vi, uvk)
                    if key not in remap:
                        remap[key] = len(verts)
                        verts.append((vi, uvk))
                    tri.append(remap[key])
                index.append(tri[::-1])          # TMD order (positive volume once y is flipped)
            if len(verts) > 65535:
                raise ValueError("element too large")
            f.write(st.pack("<II", len(verts), len(index)))
            buf = bytearray()
            for vi, uvk in verts:
                buf += np.asarray(list(h["V_local"][vi] * flip) + list(h["N_local"][vi] * flip) + [1.0, 1.0, 1.0] + list(uvk),
                                  "<f4").tobytes()
            f.write(bytes(buf))
            f.write(np.asarray(index, "<u2").tobytes())


# ---------------------------------------------------------------- the gear --
# Where the original paints Chris's equipment: (name, texture row, convex
# polygon in page pixels, height in model units, bevel in page pixels, the
# layer it sits on). The vest is a layer over the shirt and skin (the shirt
# shows through its neck opening); straps, chest band and shoulder strap sit
# on the vest; the belt and knee pads on the trousers; sleeves and boots get
# a hem. (~0.45 page px per model unit on the body; 2947 units = 1.83 m.)
GEAR_REGIONS = [
    ("vest", 1, [(512, 0), (1024, 0), (1024, 362), (512, 362)], 10.0, 8.0, None),
    ("strap", 1, [(700, 120), (720, 120), (692, 290), (670, 290)], 9.0, 6.0, "vest"),
    ("strap", 1, [(799, 0), (819, 0), (847, 290), (825, 290)], 9.0, 6.0, "vest"),
    ("band", 1, [(512, 286), (1024, 286), (1024, 310), (512, 310)], 11.0, 6.0, "vest"),
    ("belt", 1, [(512, 361), (1024, 361), (1024, 394), (512, 394)], 18.0, 7.0, None),
    ("kneepad", 1, [(512, 737), (712, 737), (712, 801), (512, 801)], 30.0, 14.0, None),
    ("shoulder strap", 1, [(930, 748), (1024, 748), (1024, 1002), (930, 1002)], 10.0, 6.0, "vest"),
    ("sleeve", 0, [(0, 545), (217, 545), (217, 703), (0, 703)], 6.0, 4.0, None),
    ("boot", 0, [(218, 745), (332, 745), (332, 966), (218, 966)], 8.0, 6.0, None),
]
GEAR_HOLES = {"vest": (1, [(614, 40), (678, 40), (676, 100), (664, 119), (626, 119), (614, 100)])}
# Regions that are caps on the front of the body (the original paints the
# knee pads as a band around the knee; a pad is a cap): full height where
# the surface faces forward (+x in the PSX bind pose), none at the back.
GEAR_FRONT = {"kneepad": (0.0, 0.7)}


def polygon_distance(P, poly):
    """Signed distance (page px) to a convex polygon, negative inside (exact
    inside, a lower bound outside - enough to cut on)."""
    A = np.asarray(poly, float)
    B = np.roll(A, -1, 0)
    e = B - A
    n = np.stack([e[:, 1], -e[:, 0]], 1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    if ((A.mean(0) - A) * n).sum(1).mean() > 0:      # make the normals point out
        n = -n
    return (((P[:, None, :] - A[None]) * n[None]).sum(-1)).max(1)


def paint_faces(V, F, dirs, source):
    """Per-corner engine UVs and the source triangle per face (the final step
    of paint_mesh, without refinement)."""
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
            b = np.maximum(source.plane_bary(t, V[tri[c]], dirs[tri[c]]), -0.6)
            uv[f, c] = (b / b.sum()) @ source.uv[t]
    return uv, src


def region_fields(V, dirs, source, rows):
    """Per vertex: signed distance (page px) to every gear region, holes
    removed (far outside on another texture row)."""
    vt, vb = source.cast(V, dirs)
    uvpx = np.einsum("nk,nkc->nc", vb, source.uv[vt]) * PAGE
    row = rows[vt]
    D = np.full((len(V), len(GEAR_REGIONS)), 1e3)
    for i, (name, r, poly, _, _, _) in enumerate(GEAR_REGIONS):
        on = row == r
        if on.any():
            D[on, i] = polygon_distance(uvpx[on], poly)
            if name in GEAR_HOLES and GEAR_HOLES[name][0] == r:
                D[on, i] = np.maximum(D[on, i], -polygon_distance(uvpx[on], GEAR_HOLES[name][1]))
    return D


def gear_height(D, dirs):
    """Height above the body per vertex: each region rises from 0 at its
    painted border to its full height over its bevel (smoothstep), on top of
    the layer it sits on."""
    names = [g[0] for g in GEAR_REGIONS]
    prof = np.zeros(D.shape)
    for i, (name, _, _, h, b, _) in enumerate(GEAR_REGIONS):
        x = np.clip(-D[:, i] / b, 0.0, 1.0)
        prof[:, i] = h * x * x * (3 - 2 * x)
        if name in GEAR_FRONT:
            f0, f1 = GEAR_FRONT[name]
            y = np.clip((dirs[:, 0] - f0) / (f1 - f0), 0.0, 1.0)
            prof[:, i] *= y * y * (3 - 2 * y)
    total = np.zeros(len(D))
    for i, (_, _, _, _, _, on) in enumerate(GEAR_REGIONS):
        base = 0.0
        if on is not None:
            base = np.max(prof[:, [k for k, n in enumerate(names) if n == on]], 1)
        total = np.maximum(total, np.where(prof[:, i] > 0, base + prof[:, i], 0.0))
    return total


def sculpt_gear(emd, gr, uvs, log):
    """The body with its equipment as real layers: each painted region of
    the original is cut out of the welded body along its exact border (and
    along two loops inside it for the bevel) and raised by its thickness.
    A straight painted border is linear in UV and the UVs are linear across a
    face, so cutting the per-vertex border distance at a level is exact. No
    vertex is split, so UV seams cannot tear the surface."""
    body = next(m for m in gr["meshes"] if m["name"] == "body")
    R, T = gr["bindR"], gr["bindT"]
    J = emd.joint_count
    skinned = sorted(set(np.unique(body["face_part"]).tolist()))
    tris, uv, rows, elems, parts = [], [], [], [], []
    for j in skinned:
        if uvs[j] is None:
            continue
        p = emd.parts[j]
        tris.append((p["V"] @ R[j].T + T[j])[p["F"]])
        uv.append(np.array([x[1] for x in uvs[j]]))
        rows.append(np.array([x[2] for x in uvs[j]]))
        elems.append(np.array([x[0] for x in uvs[j]]))
        parts.append(np.full(len(p["F"]), j))
    tris, uv, rows, elems, parts = (np.concatenate(x) for x in (tris, uv, rows, elems, parts))
    tw, tf = weld(tris.reshape(-1, 3), np.arange(len(tris) * 3).reshape(-1, 3), 3)
    source = PaintSource(tris, uv, uv_islands(uv, tf), reach=200.0)
    V, F = body["V"].copy(), body["F"].copy()
    Wd = np.zeros((len(V), J))
    for k in range(4):
        np.add.at(Wd, (np.arange(len(V)), body["J"][:, k]), body["W"][:, k])
    dirs = proto.vertex_normals(proto.taubin(V.copy(), F, 10), F)
    D = region_fields(V, dirs, source, rows)
    n0 = len(F)
    for i, (_, _, _, _, b, _) in enumerate(GEAR_REGIONS):
        for level in (0.0, -0.5 * b, -b):
            d = D[:, i] - level
            if not ((d < 0).any() and (d > 0).any()):
                continue
            V, F, (dirs, Wd, D), _, _ = cut_at_level(V, F, d, 0.0, (dirs, Wd, D))
    dirs /= np.maximum(np.linalg.norm(dirs, axis=1, keepdims=True), 1e-12)
    h = gear_height(D, dirs)
    # Where a painted border meets a UV seam the distances of neighbouring
    # vertices come from different islands, so the height steps without a
    # bevel; a light diffusion over the surface turns those into slopes.
    from scipy.sparse import coo_matrix, diags
    i0 = np.concatenate([F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]])
    i1 = np.concatenate([F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]])
    A = coo_matrix((np.ones(len(i0)), (i0, i1)), shape=(len(V), len(V))).tocsr()
    A.data[:] = 1.0
    Lm = diags(1.0 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    for _ in range(4):
        h = 0.4 * h + 0.6 * (Lm @ h)
    fuv, src = paint_faces(V, F, dirs, source)          # paint from the unraised surface
    V = V + h[:, None] * dirs
    N = proto.vertex_normals(V, F)
    order = np.argsort(-Wd, 1)[:, :4]
    Wn = np.take_along_axis(Wd, order, 1)
    Wn = np.where(Wn > 1e-3, Wn, 0.0)
    Wn /= np.maximum(Wn.sum(1, keepdims=True), 1e-9)
    inside = D[F].mean(1) < 0
    log["gear"] = dict(faces=int(len(F)), added=int(len(F) - n0), max_height=round(float(h.max()), 1),
                       regions={g[0]: int(inside[:, i].sum()) for i, g in enumerate(GEAR_REGIONS)})
    return dict(name="body", V=V, F=F, N=N, corner_uv=fuv, face_row=rows[src], face_elem=elems[src],
                face_part=parts[src], J=order.astype(np.int64), W=Wn)


# ---------------------------------------------------------------- preview --
def face_colours(m, tex, rows):
    """The texel at each face's UV centroid, 0..1 RGB."""
    uv = mesh_uv_on_atlas(m, rows).mean(1)
    H, W = tex.shape[:2]
    x = np.clip((uv[:, 0] * W).astype(int), 0, W - 1)
    y = np.clip((uv[:, 1] * H).astype(int), 0, H - 1)
    return tex[y, x, :3].astype(float) / (255.0 if tex.max() > 1.0 else 1.0)


def is_gear(rgb, rule):
    """Paint that matches an overlay rule (CHARACTERS "overlay"): dark and
    tinted blue, the navy of Jill's shoulder pads."""
    return (rgb.mean(1) < rule["max_lum"]) & (rgb[:, 2] > rgb[:, 0] + rule["blue"])


def gear_overlay(emd, gr, uvs, tex, rows, rule, lift=2.5):
    """The original's gear triangles of one part (Jill's shoulder pads on the
    torso), kept exactly as the 1996 model has them - flat, crisp edged,
    their own paint - and laid just over the welded body, rigid on that
    part's joint as in the original. Welded into the smooth body their paint
    feathered into the shirt in ragged, smeared borders."""
    j = rule["part"]
    part = emd.parts[j]
    tris = (part["V"] @ gr["bindR"][j].T + gr["bindT"][j])[part["F"]]
    uv = np.array([x[1] for x in uvs[j]])
    row = np.array([x[2] for x in uvs[j]])
    elem = np.array([x[0] for x in uvs[j]])
    m = dict(corner_uv=uv, face_row=row)
    sel = np.flatnonzero(is_gear(face_colours(m, tex, rows), rule))
    if not len(sel):
        return None
    corners = part["F"][sel]
    tris, uv, row, elem = tris[sel], uv[sel], row[sel], elem[sel]
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    # outward: away from the part's middle (the writer wants outward order)
    out = ((tris.mean(1) - (part["V"] @ gr["bindR"][j].T + gr["bindT"][j]).mean(0)) * n).sum(1) < 0
    n[out] = -n[out]
    tris[out] = tris[out][:, [0, 2, 1]]
    uv[out] = uv[out][:, [0, 2, 1]]
    corners[out] = corners[out][:, [0, 2, 1]]
    # lifted along each original corner's mean normal, so faces that share a
    # corner stay joined (per face they opened hairline cracks); shading
    # stays flat as in the original
    vn = np.zeros((len(part["V"]), 3))
    np.add.at(vn, corners.ravel(), np.repeat(n, 3, 0))
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    V = (tris + lift * vn[corners]).reshape(-1, 3)
    F = np.arange(len(V)).reshape(-1, 3)
    k = len(V)
    return dict(name="gear_overlay", V=V, F=F, N=np.repeat(n, 3, 0), corner_uv=uv, face_row=row, face_elem=elem,
                face_part=np.full(len(F), j), J=np.tile(np.array([j, 0, 0, 0]), (k, 1)),
                W=np.tile(np.array([1.0, 0.0, 0.0, 0.0]), (k, 1)))


def tuck_under_gear(body, overlay, face, lift=2.5, depth=1.0, reach=15.0):
    """Body vertices that poke up through the overlaid gear (inside a gear
    triangle's outline, less than half the lift below it up to `reach`
    above) move onto the original surface there, `depth` under it: the smooth weld bulges past the
    original's crisp slab in places (the top of a pad where the T-posed arm
    comes out) and showed through it."""
    V = body["V"].copy()
    tris = overlay["V"][overlay["F"]]
    n = overlay["N"][overlay["F"][:, 0]]
    # not beside the neck: the skin there would stretch over the gap the
    # tuck opens (PSX: y down, the neck runs along y)
    neck = face["V"][face["V"][:, 1] > face["virtual"][0]["probe"][1]][:, [0, 2]]
    axis = neck.mean(0)
    radius = np.median(np.linalg.norm(neck - axis, axis=1))
    moved = np.linalg.norm(V[:, [0, 2]] - axis, axis=1) < 1.8 * radius
    count = 0
    for t, nt in zip(tris, n):
        e1, e2 = t[1] - t[0], t[2] - t[0]
        d = (V - t[0]) @ nt
        near = np.flatnonzero((d > -0.5 * lift) & (d < reach) & ~moved)   # poking up through it
        if not len(near):
            continue
        q = V[near] - np.outer(d[near], nt) - t[0]
        G = np.array([[e1 @ e1, e1 @ e2], [e1 @ e2, e2 @ e2]])
        b = np.linalg.solve(G, np.stack([q @ e1, q @ e2]))
        inside = (b[0] >= 0) & (b[1] >= 0) & (b[0] + b[1] <= 1)
        k = near[inside]
        V[k] = V[k] - np.outer(d[k] + lift + depth, nt)
        moved[k] = True
        count += len(k)
    return dict(body, V=V), count


def repaint_under_gear(body, tex, rows, rule):
    """Welded body faces painted as the overlaid gear take the nearest other
    paint of the same part (the shirt under the pads): where the smooth body
    shows past the gear's crisp edge it is the garment beneath."""
    from scipy.spatial import cKDTree
    rgb = face_colours(body, tex, rows)
    same = body["face_part"] == rule["part"]
    gear = same & is_gear(rgb, rule)
    other = np.flatnonzero(same & ~gear & (rgb.mean(1) > 0.08))
    if not gear.any() or not len(other):
        return body, 0
    fc = body["V"][body["F"]].mean(1)
    _, near = cKDTree(fc[other]).query(fc[gear])
    src = other[near]
    body = dict(body, corner_uv=body["corner_uv"].copy(), face_row=body["face_row"].copy(),
                face_elem=body["face_elem"].copy())
    idx = np.flatnonzero(gear)
    body["face_row"][idx], body["face_elem"][idx] = body["face_row"][src], body["face_elem"][src]
    body["corner_uv"][idx] = body["corner_uv"][src].mean(1, keepdims=True)
    return body, int(len(idx))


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


def preview_hands(emd, uvs, hands, pages, path):
    from PIL import Image, ImageDraw
    tex, rows = page_atlas(emd, pages)
    r = proto.Renderer(360, 360, tex)
    out = []
    for j, h in hands.items():
        part = emd.parts[j]
        tris = proto.to_view(part["V"].astype(float)[part["F"]])
        e = np.array([x[1] for x in uvs[j]])
        rw = np.array([x[2] for x in uvs[j]])
        uv = np.stack([(e[..., 0] + rw[:, None]) / rows, e[..., 1]], -1)
        m = dict(V=h["V_local"], F=h["F"], N=h["N_local"], corner_uv=h["corner_uv"], face_row=h["face_row"])
        ctr = proto.to_view(h["V_local"]).mean(0)
        for clay in (None, (0.66, 0.64, 0.61)):
            og = (tris, proto.flat_normals(tris), uv, np.broadcast_to(np.array(clay or (0, 0, 0), float), tris.shape).copy(),
                  clay is None)
            tiles = []
            for vname, offv in (("x+", (520, 0, 0)), ("x-", (-520, 0, 0)), ("z+", (0, 0, 520)), ("z-", (0, 0, -520)),
                                ("3/4", (370, 120, 370))):
                for name, items in (("original", [og]), ("sculpted", mesh_items([m], rows, clay))):
                    im = Image.fromarray(r.frame(items, ctr + np.array(offv), ctr))
                    ImageDraw.Draw(im).text((5, 5), f"part {j} {name} {vname}", fill=(240, 240, 120))
                    tiles.append(np.asarray(im))
            out.append(np.hstack(tiles))
    Image.fromarray(np.vstack(out)).save(path)


def preview_weapons(export_dir, weapons, emd, pages, path):
    from PIL import Image, ImageDraw
    tex, rows = page_atlas(emd, pages)
    r = proto.Renderer(300, 300, tex)
    out = []
    for name, m in weapons.items():
        o = load_engine_obj(Path(export_dir) / f"{name}_source.obj")
        tris = proto.to_view(o["tris"])
        uv = np.stack([o["uv"][..., 0] / rows, o["uv"][..., 1]], -1)
        og = (tris, proto.flat_normals(tris), uv, np.zeros_like(tris), True)
        mm = dict(V=m["V_local"], F=m["F"], N=m["N_local"], corner_uv=m["corner_uv"], face_row=m["face_row"])
        ctr = proto.to_view(o["tris"][weapon_hand_faces(o)]).reshape(-1, 3).mean(0)
        tiles = []
        for vname, offv in (("front", (0, 0, 520)), ("back", (0, 0, -520)), ("side", (520, 0, 0)), ("3/4", (370, 120, 370))):
            for label, items in (("original", [og]), ("sculpted", mesh_items([mm], rows))):
                im = Image.fromarray(r.frame(items, ctr + np.array(offv), ctr))
                ImageDraw.Draw(im).text((4, 4), f"{name} {label} {vname}", fill=(240, 240, 120))
                tiles.append(np.asarray(im))
        out.append(np.hstack(tiles))
    Image.fromarray(np.vstack(out)).save(path)


def preview_body(emd, meshes, pages, path, before=None):
    """The whole sculpted skin in the bind pose: textured and clay, front,
    back, side and 3/4 (optionally beside the meshes it replaces)."""
    from PIL import Image, ImageDraw
    tex, rows = page_atlas(emd, pages)
    r = proto.Renderer(560, 800, tex)
    P = np.vstack([proto.to_view(m["V"]) for m in meshes])
    ctr = 0.5 * (P.min(0) + P.max(0))
    lo, hi = P.min(0), P.max(0)
    at = lambda f: np.array([ctr[0], lo[1] + f * (hi[1] - lo[1]), ctr[2]])
    views = [("front", (6800, 0, 0), ctr), ("back", (-6800, 0, 0), ctr), ("torso 3/4", (1500, 250, 1100), at(0.66)),
             ("back 3/4", (-1500, 250, 1100), at(0.66)), ("knee", (1300, 150, 900), at(0.3)), ("boot", (1100, 250, 900), at(0.1))]
    sets = [("sculpted", meshes)] + ([("before", before)] if before else [])
    out = []
    for clay in (None, (0.66, 0.64, 0.61)):
        tiles = []
        for vname, off, tgt in views:
            for name, ms in sets:
                im = Image.fromarray(r.frame(mesh_items(ms, rows, clay), tgt + np.array(off), tgt))
                ImageDraw.Draw(im).text((5, 5), f"{name} {vname}", fill=(240, 240, 120))
                tiles.append(np.asarray(im))
        out.append(np.hstack(tiles))
    Image.fromarray(np.vstack(out)).save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emd", required=True)
    ap.add_argument("--gameready", required=True)
    ap.add_argument("--reference", help="HD head for a face=\"sculpt\" character")
    ap.add_argument("--export-dir", required=True)
    ap.add_argument("--pages", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stage", default="all", choices=["face", "all"])
    ap.add_argument("--no-gear", dest="gear", action="store_false", help="keep the plain welded body")
    ap.add_argument("--weapon-export", help="engine OBJ exports of the weapon files' hand parts (w*_source.obj)")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    emd = proto.Emd(args.emd)
    stem = emd.path.stem.lower()
    character = use_character(stem)
    gr = pickle.loads(Path(args.gameready).read_bytes())
    uvs = proto.engine_uvs(emd, args.export_dir)
    log = {}
    sculpted_face = character.get("face", "original") == "sculpt"
    face = sculpt_face(emd, gr, uvs, args.reference, log, args.pages) if sculpted_face else \
        rig_original_face(emd, gr, uvs, log, args.pages)
    if not character["hands"]:
        # face only: the hands, the body and the original rigid weapon hand
        # stay as the game-ready build made them
        gear = headgear_mesh(emd, gr, uvs, face) if sculpted_face else None
        tex, rows = page_atlas(emd, args.pages)
        meshes = [m for m in gr["meshes"] if m["name"] != f"part{HEAD}"] + [face] + ([gear] if gear else [])
        # a welded body repaints the gear it smeared; the original parts keep theirs
        welded = any(m["name"] == "body" for m in meshes)
        for i, m in enumerate(meshes):
            if m["name"] == "body":
                if character.get("overlay"):
                    meshes[i], log["faces_under_gear"] = repaint_under_gear(meshes[i], tex, rows, character["overlay"])
        overlay = gear_overlay(emd, gr, uvs, tex, rows, character["overlay"]) if welded and character.get("overlay") else None
        if overlay is not None:
            for i, m in enumerate(meshes):
                if m["name"] == "body":
                    meshes[i], log["vertices_under_gear"] = tuck_under_gear(m, overlay, face)
            meshes.append(overlay)
            log["gear_overlay_tris"] = int(len(overlay["F"]))
        sculpt = dict(gr, meshes=meshes, virtual=face["virtual"])
        (out / f"{stem}-sculpt.pkl").write_bytes(pickle.dumps(sculpt))
        log["skin"] = proto.write_r1skin(sculpt, emd, out / f"{stem}.r1skin")
        log["total_tris"] = int(sum(len(m["F"]) for m in meshes))
        (out / f"{stem}-sculpt.json").write_text(json.dumps(log, indent=2))
        preview_head(emd, gr, face, uvs, args.pages, out / f"{stem}-face.png")
        print(json.dumps({k: v for k, v in log.items() if k != "skin"}, indent=2)[:2000])
        return
    from PIL import Image
    tex, rows = page_atlas(emd, args.pages)
    page0 = (np.clip(tex[:, : tex.shape[1] // rows, :3], 0, 1) * 255).astype(np.uint8)
    page0 = np.asarray(Image.fromarray(page0).resize((int(PAGE), int(PAGE))))
    hands, layout = {}, {}
    for j in (LEFT_HAND, RIGHT_HAND):
        hands[j], layout[j] = sculpt_hand(emd, j, uvs, args.reference, page0, log)
    # the weapon files' hand parts (exported by the game with
    # RE1_ENTITY_OBJ_EXPORT_DIR while each weapon was equipped)
    weapons = {}
    if args.weapon_export:
        for f in sorted(Path(args.weapon_export).glob("w*_source.obj")):
            mesh, elements = sculpt_weapon_hand(f, args.reference, page0, layout[RIGHT_HAND], log)
            name = f.name.split("_source")[0]
            write_r1mesh(mesh, out / f"{name}.r1mesh", elements)
            weapons[name] = mesh
    # the free hand joins the skin; the weapon hand stays a rigid TMD part
    # (the weapon file swaps it), so it ships as that object's replacement
    write_r1mesh(hands[RIGHT_HAND], out / f"{stem}_{emd.tmd + 12 + RIGHT_HAND * 28:08x}.r1mesh")
    body = sculpt_gear(emd, gr, uvs, log) if args.gear and character["gear"] else next(m for m in gr["meshes"] if m["name"] == "body")
    meshes = [m for m in gr["meshes"] if m["name"] not in (f"part{HEAD}", f"part{LEFT_HAND}", "body")] + \
        [body, face, hand_skin_mesh(hands[LEFT_HAND], gr, LEFT_HAND)]
    sculpt = dict(gr, meshes=meshes, rigid={RIGHT_HAND: hands[RIGHT_HAND]}, virtual=face["virtual"])
    (out / f"{stem}-sculpt.pkl").write_bytes(pickle.dumps(sculpt))
    log["skin"] = proto.write_r1skin(sculpt, emd, out / f"{stem}.r1skin")
    log["total_tris"] = int(sum(len(m["F"]) for m in meshes))
    (out / f"{stem}-sculpt.json").write_text(json.dumps(log, indent=2))
    preview_head(emd, gr, face, uvs, args.pages, out / f"{stem}-face.png")
    preview_body(emd, meshes, args.pages, out / f"{stem}-body.png", before=gr["meshes"])
    preview_hands(emd, uvs, hands, args.pages, out / f"{stem}-hands.png")
    if weapons:
        preview_weapons(args.weapon_export, weapons, emd, args.pages, out / f"{stem}-weapon-hands.png")
    print(json.dumps({k: v for k, v in log.items() if k != "skin"}, indent=2)[:2000])


if __name__ == "__main__":
    main()
