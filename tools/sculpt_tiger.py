#!/usr/bin/env python3
"""Sculpted tiger statue for ROOM10D0 (60D0), the rotating puzzle object.

Not a reading object: a local-coordinate proposal for Codex's room-object
adapter, in the source TMD frame Codex posted (to-sculptor.md, tiger #15):
Y up, root origin fixed at the base centre, bounds [-876, 0, -876] ..
[876, 2912, 876], no centring or scaling; the eyes are separate source
models anchored at (510, 2300, 130) and (510, 2310, -110), so the head
faces +X with its eye sockets there (radius ~65). The statue: a round
stepped pedestal, a seated tiger (haunches, straight forelegs, deep chest,
the head raised, ears, muzzle with an open snarl, the tail curled round the
base). One material group (stone); the eyes are left as hollow sockets.

    sculpt_tiger.py --out DIR [--preview]
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, ellipsoid, loft, prism, revolve, ring, rot_y, rot_z, tube  # noqa: E402

STONE = "tiger_stone"
CABINET = "cabinet"
TRIM = "trim"
EYES = [np.array([510.0, 2300.0, 130.0]), np.array([510.0, 2310.0, -110.0])]


def frame_x(forward=(1, 0, 0)):
    """Rotation taking +Z-forward sculpting to +X-forward."""
    return rot_y(math.radians(90))


EYES = [np.array([510.0, 2300.0, 130.0]), np.array([510.0, 2310.0, -110.0])]
EYE_R = 65.0          # each eye model's half extent
EYE_CLEAR = 20.0      # required gap between the eye model and the socket


def arc(a0, a1, r, n):
    return [(r * math.cos(math.radians(t)), r * math.sin(math.radians(t))) for t in np.linspace(a0, a1, n)]


def pedestal(s):
    """The source cabinet (Codex, ROOM10D0_TIGER_V3_CONSTRAINTS_20261023.md):
    foot radius 876 to the moulding at y 375, drum radius 826 to the pocket
    floor at y 1456; above it two rear reward pockets, OPEN on their outer
    arcs (100..170 deg either side), bounded by the central spine (|z| <= 146,
    x -146..-826), the inner back wall (x -146..56, the block the tiger sits
    against), the floor (the drum top) and the half-disc moulding from 2765
    to 2912 over the rear half (x <= 56). Thin moulded strips line the open
    arcs' floor and ceiling edges. Nothing closes the pockets."""
    s.add(*revolve([(0, 0), (876, 0), (876, 370), (836, 376), (826, 380), (826, 1420), (875, 1430), (875, 1456), (0, 1456)], 16),
          CABINET, "drum")
    s.add(*revolve([(0, 362), (870, 364), (876, 386), (0, 388)], 16), TRIM, "moulding-ring")
    up = (1, 0, 0), (0, 0, -1)                                   # eu x ev = +y
    h = 2765 - 1456
    s.add(*prism([(-146, -146), (-795, -146), (-826, 0), (-796, 146), (-146, 146)], (0, 1456, 0), *up, h, centred=False), CABINET, "spine")
    s.add(*prism([(-146, -797), (56, -765), (56, 765), (-146, 797)], (0, 1456, 0), *up, h, centred=False), CABINET, "back-wall")
    s.add(*prism(arc(86, 274, 826, 24) + [(56, -765), (56, 765)][::-1], (0, 2765, 0), *up, 2912 - 2765, centred=False), CABINET, "top-moulding")
    s.add(*prism(arc(86, 274, 840, 24) + [(56, -780)] + [(56, 780)] if False else
                 arc(86, 274, 840, 24) + [(56, -780), (56, 780)][::-1], (0, 2880, 0), *up, 32, centred=False), TRIM, "top-lip")
    for a0, a1 in ((100, 170), (190, 260)):                      # moulded strips on the open arcs' edges
        ring_ = arc(a0, a1, 826, 10) + arc(a1, a0, 796, 10)
        s.add(*prism(ring_, (0, 1456, 0), *up, 34, centred=False), TRIM, f"floor-strip{a0}")
        s.add(*prism(ring_, (0, 2731, 0), *up, 34, centred=False), TRIM, f"ceiling-strip{a0}")


def body(s):
    """The tiger's forequarters on the block's front (x >= 56), facing +X,
    within the source envelope (x 84..738, y 1456..2549, |z| <= 464): angular
    chest and shoulders, short forelegs with the paws forward, thick neck,
    the head with its brow, cheeks, nose bridge, muzzle and a deep open
    snarl (lower jaw dropped, four fangs). The eye models (radius ~65 about
    EYES) sit in OPEN sockets between brow, cheek and nose bridge: no shell
    comes within EYE_R + EYE_CLEAR of an eye centre (checked in main)."""
    parts = Sculpt()
    secs = [ring((300, 1460, 0), 250, 440, 12), ring((320, 1600, 0), 260, 430, 12), ring((340, 1800, 0), 250, 370, 12),
            ring((360, 1960, 0), 220, 290, 12), ring((380, 2060, 0), 170, 200, 12)]
    V, F = loft([np.array([[300, 1456, 0]])] + secs)
    parts.add(V, F, STONE, "chest")
    for side in (-1, 1):
        parts.add(*tube(np.array([[380, 1900, side * 300], [500, 1700, side * 320], [580, 1500, side * 330]]), [115, 105, 95], 10), STONE, f"leg{side}")
        parts.add(*ellipsoid((640, 1500, side * 330), (110, 44, 100), 5, 10), STONE, f"paw{side}")
        parts.add(*ellipsoid((310, 1800, side * 410), (140, 250, 110), 6, 10), STONE, f"shoulder{side}")
    parts.add(*tube(np.array([[370, 2040, 0], [380, 2150, 0], [388, 2225, 0]]), [180, 178, 158], 12), STONE, "neck")
    parts.add(*ellipsoid((274, 2345, 10), (150, 185, 232), 10, 16), STONE, "skull")
    parts.add(*ellipsoid((705, 2335, 0), (150, 88, 115), 8, 14), STONE, "muzzle")
    parts.add(*tube(np.array([[430, 2372, 0], [500, 2378, 0], [570, 2366, 0]]), [32, 36, 42], 8), STONE, "nose-bridge")
    parts.add(*ellipsoid((815, 2335, 0), (44, 32, 46), 5, 10), STONE, "nose")
    parts.add(*ellipsoid((650, 2125, 0), (140, 44, 130), 6, 12), STONE, "lower-jaw")
    parts.add(*ellipsoid((530, 2185, 0), (95, 66, 88), 6, 12), STONE, "throat")
    for side in (-1, 1):
        parts.add(*tube(np.array([[760, 2280, side * 95], [770, 2200, side * 85]]), [24, 0], 6), STONE, f"fang-up{side}")
        parts.add(*tube(np.array([[735, 2160, side * 75], [745, 2225, side * 70]]), [20, 0], 6), STONE, f"fang-low{side}")
        parts.add(*ellipsoid((360, 2520, side * 200), (60, 55, 45), 5, 8), STONE, f"ear{side}")
        parts.add(*ellipsoid((575, 2110, side * 190), (100, 60, 95), 5, 10), STONE, f"cheek{side}")
        parts.add(*tube(np.array([[400, 2450, side * 30], [470, 2455, side * 130], [540, 2425, side * 225]]), [44, 48, 36], 8), STONE, f"brow{side}")
    V, F, G = parts.arrays()
    s.add(V, F, STONE, "tiger")


def eye_clearance(V, F):
    """Minimum distance from each eye centre to any triangle of the asset."""
    out = []
    for e in EYES:
        best = 1e9
        for tri in V[F]:
            a, b, c = tri
            ab, ac, ap = b - a, c - a, e - a
            d1, d2 = ab @ ap, ac @ ap
            if d1 <= 0 and d2 <= 0:
                q = a
            else:
                bp = e - b; d3, d4 = ab @ bp, ac @ bp
                if d3 >= 0 and d4 <= d3:
                    q = b
                else:
                    vc = d1 * d4 - d3 * d2
                    if vc <= 0 and d1 >= 0 and d3 <= 0:
                        q = a + ab * (d1 / (d1 - d3))
                    else:
                        cp = e - c; d5, d6 = ab @ cp, ac @ cp
                        if d6 >= 0 and d5 <= d6:
                            q = c
                        else:
                            vb = d5 * d2 - d1 * d6
                            if vb <= 0 and d2 >= 0 and d6 <= 0:
                                q = a + ac * (d2 / (d2 - d6))
                            else:
                                va = d3 * d6 - d5 * d4
                                if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
                                    q = b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))
                                else:
                                    n = np.cross(ab, ac); n /= np.linalg.norm(n)
                                    q = e - n * (n @ ap)
            best = min(best, float(np.linalg.norm(e - q)))
        out.append(best)
    return out


def build():
    s = Sculpt()
    pedestal(s)
    body(s)
    return s


# ------------------------------------------------------------------ V4 --
# Codex (to-sculptor 2026-10-23T21:41Z): V3 passed the puzzle gates but its
# tiger read as separate rounded proxies. V4 keeps V3's cabinet (pedestal(),
# unchanged: open reward pockets, spine, back wall, mouldings) and takes the
# tiger's forequarters DIRECTLY from the recovered original surface (Codex's
# private export reference-room10d0-object0.npz, sha256 SOURCE_SHA): the
# triangles in front of the back wall and above the shelf that are not the
# cabinet's own flat/cylindrical faces. That surface is open where it meets
# the shelf and the wall, so it is closed with flat caps there (each paw's
# footprint on the shelf plane, the back silhouette on the wall plane: both
# hidden against the cabinet), its shelf contacts seated 16 units into the
# shelf; the separate tooth strips are given a thin back face; the fangs'
# open bases are capped. Then one crease-preserving Loop subdivision softens
# the low-poly facets while keeping the angular brow, ears, snarl and paw
# edges (edges sharper than CREASE_DEG stay creases).

SOURCE_SHA = "0664be9d802c17f5ad700e5364654f4bdfbd10ebeef392e794af8e5345388c59"
# Codex's private export lives in its tiger worktree under the main checkout.
SOURCE_REL = "build/room3d-publication/43-tiger-integration/build/tiger-study/source-reference/reference-room10d0-object0.npz"
SOURCE_DEFAULT = next((q / SOURCE_REL for q in Path(__file__).resolve().parents if (q / SOURCE_REL).exists()),
                      Path(SOURCE_REL))
SEAT = 16.0
CREASE_DEG = 38.0


def _weld(V, F):
    keys = {}
    remap = np.empty(len(V), np.int64)
    out = []
    for i, v in enumerate(map(tuple, V.tolist())):
        if v not in keys:
            keys[v] = len(out)
            out.append(v)
        remap[i] = keys[v]
    return np.array(out, float), remap[F]


def _components(F):
    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for t in F:
        for a in t[1:]:
            parent[find(a)] = find(t[0])
    groups = {}
    for i, t in enumerate(F):
        groups.setdefault(find(t[0]), []).append(i)
    return [np.array(v) for v in groups.values()]


def _boundary_loops(F):
    """Directed boundary loops (each boundary edge a->b belongs to a face);
    a pinched vertex is resolved by taking the sharpest left turn first."""
    count = {}
    for t in F:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            count[(min(a, b), max(a, b))] = count.get((min(a, b), max(a, b)), 0) + 1
    out = {}
    for t in F:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            if count[(min(a, b), max(a, b))] == 1:
                out.setdefault(int(a), []).append(int(b))
    loops = []
    while any(out.values()):
        a = next(k for k, v in out.items() if v)
        loop = [a]
        b = out[a].pop()
        while b != a:
            loop.append(b)
            if len(loop) > 10000:
                raise ValueError("boundary walk did not close")
            b = out[b].pop()
        loops.append(loop)
    return loops


def _split_pinches(loop):
    """Split a loop that revisits a vertex into simple loops."""
    stack, done = [], []
    pos = {}
    for v in loop:
        if v in pos:
            k = pos[v]
            done.append(stack[k:])
            for u in stack[k + 1:]:
                pos.pop(u, None)
            stack = stack[:k + 1]
        else:
            pos[v] = len(stack)
            stack.append(v)
    done.append(stack)
    return [l for l in done if len(l) >= 3]


def _cap(v, loop, extra):
    """Close `loop` (directed as the mesh's boundary edges) with a fan from
    its centroid, appended to `extra` (new vertices numbered after v and the
    earlier extras). A fan adds no chord between loop vertices, so it can
    never duplicate an existing surface edge; the caps sit hidden against the
    cabinet (shelf plane, wall block), where a fold in a non-convex fan is
    never seen."""
    centre = len(v) + len(extra)
    extra.append(v[loop].mean(0))
    return [(loop[(i + 1) % len(loop)], loop[i], centre) for i in range(len(loop))]


def source_tiger(path=SOURCE_DEFAULT):
    """The closed, source-derived tiger: list of (V, F, name) closed shells."""
    import hashlib
    path = Path(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != SOURCE_SHA:
        raise ValueError(f"unexpected source export {path}: {digest}")
    d = np.load(path)
    V, F = _weld(d["vertices"].astype(float), d["faces"].astype(np.int64))
    T = V[F]
    r = np.linalg.norm(T[:, :, [0, 2]], axis=2)
    cabinet = ((np.abs(T[:, :, 0] - 56) < 1).all(1) | (np.abs(T[:, :, 1] - 1456) < 1).all(1) | (r > 815).all(1))
    tiger = (T.max(1)[:, 0] > 56) & (T.max(1)[:, 1] > 1456) & ~cabinet
    F = F[tiger]
    shells = []
    for comp in _components(F):
        f = F[comp]
        used = np.unique(f)
        remap = {int(v): i for i, v in enumerate(used)}
        v = V[used].copy()
        f = np.vectorize(remap.get)(f)
        loops = _boundary_loops(f)
        caps = []
        thin = len(f) == 44                       # the six open tooth strips
        if thin:
            # Solidify: an inset back copy of the strip, stitched at its rim.
            n = np.zeros_like(v)
            tri = v[f]
            fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            for k in range(3):
                np.add.at(n, f[:, k], fn)
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
            back = v - n * 6.0
            m = len(v)
            v = np.vstack([v, back])
            new = [tuple(t) for t in f] + [(c + m, b + m, a + m) for a, b, c in f]
            for loop in loops:
                for i in range(len(loop)):
                    a, b = loop[i], loop[(i + 1) % len(loop)]
                    new += [(b, a, a + m), (b, a + m, b + m)]
            shells.append((v, np.array(new, np.int64), "tooth"))
            continue
        extra = []
        for loop in loops:
            for simple in _split_pinches(loop):
                if len(simple) == 3:
                    caps.append((simple[2], simple[1], simple[0]))
                    continue
                P = v[simple]
                on_shelf = np.abs(P[:, 1] - 1456) < 1
                if on_shelf.all():
                    caps += _cap(v, simple, extra)
                    continue
                # Mixed loop (the big one): cut each run of shelf vertices off as
                # its own footprint polygon (closed by a chord), cap the rest on
                # the wall plane.
                k = len(simple)
                start = next(i for i in range(k) if not on_shelf[i])
                order = simple[start:] + simple[:start]
                flags = list(on_shelf[start:]) + list(on_shelf[:start])
                rest, i = [], 0
                while i < k:
                    if flags[i]:
                        j = i
                        while j < k and flags[j]:
                            j += 1
                        run = order[i:j]
                        if len(run) >= 3:
                            caps += _cap(v, run, extra)       # footprint closed by its chord run[-1] -> run[0]
                            rest += [run[0], run[-1]]
                        else:
                            rest += run
                        i = j
                    else:
                        rest.append(order[i])
                        i += 1
                caps += _cap(v, rest, extra)
        if extra:
            v = np.vstack([v, np.array(extra)])
        f = np.vstack([f, np.array(caps, np.int64).reshape(-1, 3)]) if caps else f
        shells.append((v, f, "fang" if len(f) < 20 else "tiger"))
    # Seat the shelf contacts into the shelf.
    out = []
    for v, f, name in shells:
        v = v.copy()
        v[np.abs(v[:, 1] - 1456) < 1, 1] -= SEAT
        out.append((v, f, name))
    return out


def loop_subdivide(V, F, crease_deg=CREASE_DEG):
    """One Loop subdivision step of a closed manifold with sharp creases
    (edges whose dihedral angle exceeds crease_deg)."""
    V = np.asarray(V, float)
    F = np.asarray(F, np.int64)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    edges = {}
    for fi, t in enumerate(F):
        for k in range(3):
            a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
            edges.setdefault((min(a, b), max(a, b)), []).append((fi, c))
    crease = {e: math.degrees(math.acos(np.clip(fn[v[0][0]] @ fn[v[1][0]], -1, 1))) > crease_deg for e, v in edges.items()}
    nbrs = [set() for _ in V]
    for a, b in edges:
        nbrs[a].add(b)
        nbrs[b].add(a)
    cre_nbrs = [[] for _ in V]
    for (a, b), c in crease.items():
        if c:
            cre_nbrs[a].append(b)
            cre_nbrs[b].append(a)
    newV = np.empty_like(V)
    for i in range(len(V)):
        if len(cre_nbrs[i]) > 2:
            newV[i] = V[i]
        elif len(cre_nbrs[i]) == 2:
            newV[i] = 0.75 * V[i] + 0.125 * (V[cre_nbrs[i][0]] + V[cre_nbrs[i][1]])
        else:
            n = len(nbrs[i])
            beta = (5 / 8 - (3 / 8 + math.cos(2 * math.pi / n) / 4) ** 2) / n
            newV[i] = (1 - n * beta) * V[i] + beta * V[list(nbrs[i])].sum(0)
    mid = {}
    pts = list(newV)
    for (a, b), adj in edges.items():
        if crease[(a, b)]:
            p = 0.5 * (V[a] + V[b])
        else:
            p = 0.375 * (V[a] + V[b]) + 0.125 * (V[adj[0][1]] + V[adj[1][1]])
        mid[(a, b)] = len(pts)
        pts.append(p)
    out = []
    for a, b, c in F:
        ab, bc, ca = mid[(min(a, b), max(a, b))], mid[(min(b, c), max(b, c))], mid[(min(c, a), max(c, a))]
        out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
    return np.array(pts), np.array(out, np.int64)


def build_v4(source=SOURCE_DEFAULT, levels=1):
    s = Sculpt()
    pedestal(s)
    for k, (v, f, name) in enumerate(source_tiger(source)):
        for _ in range(levels if name == "tiger" else 0):
            v, f = loop_subdivide(v, f)
        s.add(v, f, STONE, f"{name}{k}")
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--version", type=int, choices=(3, 4), default=4)
    ap.add_argument("--name")
    ap.add_argument("--source", default=str(SOURCE_DEFAULT), help="V4: Codex's source export NPZ")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    out = Path(args.out)
    name = args.name or f"sculpt-tiger-statue-v{args.version}"
    s = (build_v4(args.source) if args.version == 4 else build()).validate()
    V, F, _ = s.arrays()
    if args.version == 3:
        clear = eye_clearance(V, F)
        print("eye clearance (triangle distance from each eye centre):", [round(c, 1) for c in clear], "need >=", EYE_R + EYE_CLEAR)
    lo, hi = V.min(0), V.max(0)
    print("bounds", lo.round(), hi.round(), "(source frame bounds [-876,0,-876]..[876,2912,876])")
    refs = [Path(args.source)] if args.version == 4 else []
    s.save_bundle(out, name, refs, "tools/sculpt_tiger.py",
                  args.notes + " Source frame per Codex tiger #15 handoff: Y up, root origin at the base centre, no "
                  "centring/scaling; eyes are separate source models at (510,2300,130)/(510,2310,-110).")
    print(name, s.stats())
    if args.preview:
        c = (0, 1400, 0)
        s.preview(out / f"{name}-preview.png", views=[((4200, 1400, 0), c), ((0, 1400, 4200), c),
                                                       ((3000, 2600, 3000), c), ((2400, 3400, -600), (300, 2200, 0))], size=(800, 1000))


if __name__ == "__main__":
    main()
