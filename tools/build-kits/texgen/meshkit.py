"""meshkit: closed, outward-wound triangle meshes for library_mesh assets.

Author in ROOM coordinates with Y UP (up = -room y). Each part is a closed shell;
an asset is a list of (group, part). save() writes the npz and returns the
reading placement (at, base, height) that puts it back exactly where authored
(facing north, origin centre).
"""
import math
import numpy as np


class Part:
    def __init__(self, v, f):
        self.v = np.asarray(v, float)
        self.f = np.asarray(f, int)

    def volume(self):
        t = self.v[self.f]
        c = t - self.v.mean(0)
        return np.einsum('ij,ij->i', c[:, 0], np.cross(c[:, 1], c[:, 2])).sum() / 6

    def oriented(self):
        if self.volume() < 0:
            return Part(self.v, self.f[:, ::-1])
        return self

    def transformed(self, fn):
        return Part(fn(self.v.copy()), self.f)


def _area2(poly):
    a = 0.0
    for i in range(len(poly)):
        x0, z0 = poly[i]; x1, z1 = poly[(i + 1) % len(poly)]
        a += x0 * z1 - x1 * z0
    return a


def triangulate(poly):
    """Ear clipping of a simple polygon (list of (x, z)); returns index triples, CCW."""
    pts = [tuple(p) for p in poly]
    idx = list(range(len(pts)))
    if _area2(pts) < 0:
        idx.reverse()
    tris = []

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def inside(p, a, b, c):
        return cross(a, b, p) >= -1e-9 and cross(b, c, p) >= -1e-9 and cross(c, a, p) >= -1e-9

    guard = 0
    while len(idx) > 3 and guard < 100000:
        guard += 1
        n = len(idx)
        for k in range(n):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % n]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if cross(a, b, c) <= 1e-9:
                continue
            if any(inside(pts[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append((i0, i1, i2)); idx.pop(k); break
        else:
            raise ValueError("triangulation failed (self-intersecting outline?)")
    tris.append(tuple(idx))
    return tris


def prism(poly, y0, y1):
    """Vertical extrusion of an (x, z) outline between heights y0 < y1 (Y up)."""
    poly = [tuple(p) for p in poly]
    if _area2(poly) < 0:
        poly = poly[::-1]
    n = len(poly)
    v = [(x, y0, z) for x, z in poly] + [(x, y1, z) for x, z in poly]
    f = []
    for a, b, c in triangulate(poly):
        f.append((a, c, b)); f.append((a + n, b + n, c + n))
    for i in range(n):
        j = (i + 1) % n
        f.append((i, j, j + n)); f.append((i, j + n, i + n))
    return Part(v, f).oriented()


def box(x0, y0, z0, x1, y1, z1):
    return prism([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], y0, y1)


def lathe(cx, cz, profile, seg=24, a0=0.0):
    """Closed solid of revolution: profile [(r, y), ...] bottom to top (Y up); r = 0 ends close to a point."""
    v, f = [], []
    rings = []
    for r, y in profile:
        if r <= 1e-9:
            rings.append([len(v)]); v.append((cx, y, cz))
        else:
            ring = []
            for k in range(seg):
                a = a0 + 2 * math.pi * k / seg
                ring.append(len(v)); v.append((cx + r * math.cos(a), y, cz + r * math.sin(a)))
            rings.append(ring)
    for ra, rb in zip(rings, rings[1:]):
        if len(ra) == 1 and len(rb) == 1:
            continue
        if len(ra) == 1:
            for k in range(seg):
                f.append((ra[0], rb[(k + 1) % seg], rb[k]))
        elif len(rb) == 1:
            for k in range(seg):
                f.append((ra[k], ra[(k + 1) % seg], rb[0]))
        else:
            for k in range(seg):
                a, b = ra[k], ra[(k + 1) % seg]; c, d = rb[k], rb[(k + 1) % seg]
                f.append((a, b, d)); f.append((a, d, c))
    if len(rings[0]) > 1:      # bottom cap
        c = len(v); v.append((cx, profile[0][1], cz))
        for k in range(seg):
            f.append((c, rings[0][(k + 1) % seg], rings[0][k]))
    if len(rings[-1]) > 1:     # top cap
        c = len(v); v.append((cx, profile[-1][1], cz))
        for k in range(seg):
            f.append((c, rings[-1][k], rings[-1][(k + 1) % seg]))
    return Part(v, f).oriented()


def tube(points, radius, seg=12):
    """Closed tube along a polyline of 3D points (Y up), capped ends."""
    P = np.asarray(points, float)
    v, f, rings = [], [], []
    for i, p in enumerate(P):
        t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]); t /= np.linalg.norm(t)
        up = np.array([0, 1.0, 0]) if abs(t[1]) < 0.9 else np.array([1.0, 0, 0])
        u = np.cross(t, up); u /= np.linalg.norm(u); w = np.cross(t, u)
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            ring.append(len(v)); v.append(p + radius * (math.cos(a) * u + math.sin(a) * w))
        rings.append(ring)
    for ra, rb in zip(rings, rings[1:]):
        for k in range(seg):
            a, b = ra[k], ra[(k + 1) % seg]; c, d = rb[k], rb[(k + 1) % seg]
            f.append((a, b, d)); f.append((a, d, c))
    for ring, p, s in ((rings[0], P[0], -1), (rings[-1], P[-1], 1)):
        c = len(v); v.append(p)
        for k in range(seg):
            f.append((c, ring[k], ring[(k + 1) % seg]) if s > 0 else (c, ring[(k + 1) % seg], ring[k]))
    return Part(v, f).oriented()


def rotate(part, axis_point, axis, degrees):
    """Rotate about an axis through axis_point (Rodrigues)."""
    k = np.asarray(axis, float); k /= np.linalg.norm(k)
    th = math.radians(degrees); c, s = math.cos(th), math.sin(th)
    o = np.asarray(axis_point, float)

    def fn(v):
        p = v - o
        return o + p * c + np.cross(k, p) * s + np.outer(p @ k, k) * (1 - c)
    return part.transformed(fn)


def translate(part, d):
    d = np.asarray(d, float)
    return part.transformed(lambda v: v + d)


def save(path, parts):
    """parts: [(group, Part), ...]. Writes npz; returns (at_x, at_z, base_room_y, height)."""
    names = []
    V, F, G = [], [], []
    off = 0
    for g, p in parts:
        if g not in names:
            names.append(g)
        V.append(p.v); F.append(p.f + off); G.append(np.full(len(p.f), names.index(g)))
        off += len(p.v)
    V = np.concatenate(V); F = np.concatenate(F); G = np.concatenate(G)
    lo, hi = V.min(0), V.max(0)
    np.savez(path, vertices=V.astype(np.float64), faces=F.astype(np.int32), groups=G.astype(np.int32),
             group_names=np.array(names))
    return (round((lo[0] + hi[0]) / 2, 3), round((lo[2] + hi[2]) / 2, 3), round(-lo[1], 3), round(hi[1] - lo[1], 3))


def check(path):
    """Run the project's own loader on the asset (closedness, winding)."""
    import sys, os
    from pathlib import Path
    sys.path.insert(0, os.environ["RF_W"] + "/tools")
    from room3d_mesh_assets import load_asset
    p = Path(path)
    out = load_asset(p.parent, p.stem)
    return len(out[0]), len(out[1])


def torus(cx, y, cz, R, r, seg=32, side=10):
    """Closed ring (horizontal), centre (cx, y, cz), Y up."""
    v, f = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for j in range(side):
            b = 2 * math.pi * j / side
            rr = R + r * math.cos(b)
            v.append((cx + rr * math.cos(a), y + r * math.sin(b), cz + rr * math.sin(a)))
    for i in range(seg):
        for j in range(side):
            a = i * side + j; b = ((i + 1) % seg) * side + j
            c = i * side + (j + 1) % side; d = ((i + 1) % seg) * side + (j + 1) % side
            f.append((a, b, d)); f.append((a, d, c))
    return Part(v, f).oriented()


def horn(profile, lobes=0, lobe_amp=None, seg=32):
    """Closed solid along +Y: profile [(r, y)...]; lobe_amp(t) -> amplitude of cos(lobes*theta) per ring (t 0..1)."""
    v, f, rings = [], [], []
    n = len(profile)
    for k, (r, y) in enumerate(profile):
        t = k / (n - 1)
        amp = lobe_amp(t) if lobe_amp else 0.0
        ring = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            rr = r * (1 + amp * math.cos(lobes * a))
            ring.append(len(v)); v.append((rr * math.cos(a), y, rr * math.sin(a)))
        rings.append(ring)
    for ra, rb in zip(rings, rings[1:]):
        for i in range(seg):
            a, b = ra[i], ra[(i + 1) % seg]; c, d = rb[i], rb[(i + 1) % seg]
            f.append((a, b, d)); f.append((a, d, c))
    for ring, (r, y), s in ((rings[0], profile[0], -1), (rings[-1], profile[-1], 1)):
        c = len(v); v.append((0.0, y, 0.0))
        for i in range(seg):
            f.append((c, ring[i], ring[(i + 1) % seg]) if s > 0 else (c, ring[(i + 1) % seg], ring[i]))
    return Part(v, f).oriented()


def scale(part, sx, sy, sz, about=(0, 0, 0)):
    o = np.asarray(about, float)
    return part.transformed(lambda v: o + (v - o) * np.array([sx, sy, sz]))
