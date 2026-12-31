"""Closed-mesh sculpting toolkit for private library assets (assets/room3d-models).

Everything here builds watertight triangle shells with consistent outward
winding, the contract `room3d_mesh_assets.load_asset` enforces: lofts
between cross-sections (with apex or fan caps), revolved profiles, tubes
swept along a path, thick plates from a surface grid, and prisms from a 2D
outline. Parts are kept as separate shells (they may interpenetrate; they
are never welded together, which would make edges non-manifold), each
oriented outward by its own signed volume, and tagged with a material group
so one asset can carry several library materials.

Axes are the asset's: Y up, the object's front towards +Z, its right hand
towards -X. `library_mesh` rescales an asset to its reading `height`, so
model at any convenient size; the armour is modelled 1:1 in room units.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np


# ------------------------------------------------------------------ curves --
def catmull_rom(points, n, closed=False, tension=0.5):
    """`n` points along a Catmull-Rom spline through `points` (k x d)."""
    p = np.asarray(points, float)
    if closed:
        p = np.vstack([p[-1], p, p[0], p[1]])
    else:
        p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    k = len(p) - 3
    t = np.linspace(0, k, n, endpoint=not closed)
    out = np.empty((n, p.shape[1]))
    for i, ti in enumerate(t):
        j = min(int(ti), k - 1)
        u = ti - j
        p0, p1, p2, p3 = p[j], p[j + 1], p[j + 2], p[j + 3]
        a = tension
        out[i] = (p1 + u * (a * (p2 - p0)) + u * u * (2 * a * p0 + (a - 3) * p1 + (3 - 2 * a) * p2 - a * p3)
                  + u ** 3 * (-a * p0 + (2 - a) * p1 + (a - 2) * p2 + a * p3))
    return out


def smoothstep(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


# --------------------------------------------------------------- sections --
def ring(centre, rx, rz=None, n=24, phase=0.0, tilt=None, squash=None):
    """A closed ellipse of `n` points about `centre` in the XZ plane (CCW seen
    from +Y). `tilt` = (ax, az) radians rotates the ring about X then Z;
    `squash` (fx, fz) flattens one side: x scaled by fx where x>0, fz where z>0
    (a breastplate is deeper in front than behind)."""
    c = np.asarray(centre, float)
    rz = rx if rz is None else rz
    a = np.linspace(0, 2 * math.pi, n, endpoint=False) + phase
    pts = np.column_stack([rx * np.cos(a), np.zeros(n), rz * np.sin(a)])
    if squash is not None:
        fx, fz = squash
        pts[:, 0] *= np.where(pts[:, 0] > 0, fx, 1.0)
        pts[:, 2] *= np.where(pts[:, 2] > 0, fz, 1.0)
    if tilt is not None:
        pts = pts @ rot_x(tilt[0]).T @ rot_z(tilt[1]).T
    return pts + c


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], float)


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], float)


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], float)


# --------------------------------------------------------------- builders --
def loft(sections, cap_start=True, cap_end=True):
    """Closed shell through `sections`, each (n,3) with the same n, or a
    single point (1,3) at either end (an apex). Returns (V, F)."""
    secs = [np.asarray(s, float).reshape(-1, 3) for s in sections]
    if len(secs) < 2:
        raise ValueError("loft needs two sections")
    verts, faces = [], []
    offsets = []
    for s in secs:
        offsets.append(sum(len(v) for v in verts))
        verts.append(s)
    n = max(len(s) for s in secs)
    for i in range(len(secs) - 1):
        a, b = secs[i], secs[i + 1]
        oa, ob = offsets[i], offsets[i + 1]
        if len(a) == 1 and len(b) == 1:
            raise ValueError("two consecutive apexes")
        if len(a) == 1:
            for j in range(n):
                faces.append([oa, ob + (j + 1) % n, ob + j])
        elif len(b) == 1:
            for j in range(n):
                faces.append([oa + j, oa + (j + 1) % n, ob])
        else:
            for j in range(n):
                k = (j + 1) % n
                faces.append([oa + j, oa + k, ob + k])
                faces.append([oa + j, ob + k, ob + j])
    if cap_start and len(secs[0]) > 1:
        verts.append(secs[0].mean(0, keepdims=True))
        c = sum(len(v) for v in verts) - 1
        for j in range(n):
            faces.append([offsets[0] + (j + 1) % n, offsets[0] + j, c])
    if cap_end and len(secs[-1]) > 1:
        verts.append(secs[-1].mean(0, keepdims=True))
        c = sum(len(v) for v in verts) - 1
        o = offsets[-1]
        for j in range(n):
            faces.append([o + j, o + (j + 1) % n, c])
    return orient_outward(np.vstack(verts), np.array(faces, np.int32))


def revolve(profile, segments=24, centre=(0, 0, 0), axis_scale=(1.0, 1.0), phase=0.0, squash=None):
    """Lathe about a vertical axis through `centre`: profile = [(r, y), ...]
    from bottom to top; r = 0 at an end makes an apex. `axis_scale` (sx, sz)
    makes elliptical sections."""
    sx, sz = axis_scale
    secs = []
    for r, y in profile:
        if r <= 0:
            secs.append(np.array([[centre[0], centre[1] + y, centre[2]]]))
        else:
            secs.append(ring((centre[0], centre[1] + y, centre[2]), r * sx, r * sz, segments, phase, squash=squash))
    return loft(secs)


def revolve_loop(profile, segments=24, centre=(0, 0, 0), axis_scale=(1.0, 1.0), phase=0.0, squash=None):
    """A thin band revolved about the vertical axis: `profile` is a CLOSED
    loop of (r, y) points (outer edge down one side, inner edge back up the
    other, all r > 0), so the result has the topology of a torus and shows
    its thickness at both rims (a fauld lame, a vamplate, a visor)."""
    sx, sz = axis_scale
    rings_ = [ring((centre[0], centre[1] + y, centre[2]), r * sx, r * sz, segments, phase, squash=squash)
              for r, y in profile]
    if any(r <= 0 for r, _ in profile):
        raise ValueError("revolve_loop needs r > 0 everywhere")
    verts = np.vstack(rings_)
    n, k = segments, len(rings_)
    faces = []
    for i in range(k):
        oa, ob = i * n, ((i + 1) % k) * n
        for j in range(n):
            jj = (j + 1) % n
            faces.append([oa + j, oa + jj, ob + jj])
            faces.append([oa + j, ob + jj, ob + j])
    return orient_outward(verts, np.array(faces, np.int32))


def ellipsoid(centre, radii, rings=10, segments=20):
    rx, ry, rz = radii
    prof = [(0.0, -ry)]
    for i in range(1, rings):
        a = -math.pi / 2 + math.pi * i / rings
        prof.append((math.cos(a), ry * math.sin(a)))
    prof.append((0.0, ry))
    return revolve(prof, segments, centre, (rx, rz))


def frames_along(path):
    """Rotation-minimising frames (tangent, normal, binormal) along a polyline."""
    p = np.asarray(path, float)
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    normals = np.zeros_like(p)
    ref = np.array([0.0, 1.0, 0.0]) if abs(t[0] @ [0, 1, 0]) < 0.9 else np.array([1.0, 0.0, 0.0])
    n = np.cross(t[0], ref)
    n /= np.linalg.norm(n)
    normals[0] = n
    for i in range(1, len(p)):
        n = n - t[i] * (n @ t[i])
        if np.linalg.norm(n) < 1e-9:
            n = np.cross(t[i], ref)
        n /= np.linalg.norm(n)
        normals[i] = n
    binormals = np.cross(t, normals)
    return t, normals, binormals


def tube(path, radii, segments=12, cap_start=True, cap_end=True, ellipse=None):
    """A closed tube along `path` (k x 3) with radius `radii` (scalar or k);
    a 0 radius at an end makes a point. `ellipse` = (fx, fy) stretches the
    section along its normal/binormal."""
    p = np.asarray(path, float)
    r = np.broadcast_to(np.asarray(radii, float), (len(p),))
    _, nrm, bin_ = frames_along(p)
    fx, fy = ellipse or (1.0, 1.0)
    a = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    secs = []
    for i in range(len(p)):
        if r[i] <= 0:
            secs.append(p[i][None])
        else:
            secs.append(p[i] + r[i] * (fx * np.cos(a)[:, None] * nrm[i] + fy * np.sin(a)[:, None] * bin_[i]))
    return loft(secs, cap_start, cap_end)


def plate(grid, thickness, back_thickness=None):
    """A closed thick plate from a surface grid (a x b x 3): the front face is
    the grid (outward along du x dv), the back is offset `thickness` behind
    it along the vertex normals, and a rim joins the two round the boundary."""
    g = np.asarray(grid, float)
    a, b, _ = g.shape
    du = np.gradient(g, axis=0)
    dv = np.gradient(g, axis=1)
    n = np.cross(du, dv)
    n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-12)
    back = g - n * (thickness if back_thickness is None else back_thickness)
    front = g.reshape(-1, 3)
    backv = back.reshape(-1, 3)
    idx = np.arange(a * b).reshape(a, b)
    faces = []
    for i in range(a - 1):
        for j in range(b - 1):
            q = (idx[i, j], idx[i + 1, j], idx[i + 1, j + 1], idx[i, j + 1])
            faces.append([q[0], q[1], q[2]])
            faces.append([q[0], q[2], q[3]])
            qb = tuple(x + a * b for x in q)
            faces.append([qb[0], qb[2], qb[1]])
            faces.append([qb[0], qb[3], qb[2]])
    boundary = ([idx[0, j] for j in range(b)] + [idx[i, b - 1] for i in range(1, a)] +
                [idx[a - 1, j] for j in range(b - 2, -1, -1)] + [idx[i, 0] for i in range(a - 2, 0, -1)])
    m = len(boundary)
    for k in range(m):
        p0, p1 = boundary[k], boundary[(k + 1) % m]
        faces.append([p0, p1, p1 + a * b])
        faces.append([p0, p1 + a * b, p0 + a * b])
    return orient_outward(np.vstack([front, backv]), np.array(faces, np.int32))


def _ear_clip(outline):
    """Triangulate a simple 2D polygon (k x 2, any winding)."""
    pts = np.asarray(outline, float)
    k = len(pts)
    area2 = sum(pts[i, 0] * pts[(i + 1) % k, 1] - pts[(i + 1) % k, 0] * pts[i, 1] for i in range(k))
    order = list(range(k)) if area2 > 0 else list(range(k))[::-1]
    tris = []

    def convex(a, b, c):
        return (pts[b, 0] - pts[a, 0]) * (pts[c, 1] - pts[a, 1]) - (pts[b, 1] - pts[a, 1]) * (pts[c, 0] - pts[a, 0]) > 1e-12

    def inside(p, a, b, c):
        def s(u, v, w):
            return (pts[v, 0] - pts[u, 0]) * (pts[w, 1] - pts[u, 1]) - (pts[v, 1] - pts[u, 1]) * (pts[w, 0] - pts[u, 0])
        d1 = (pts[b, 0] - pts[a, 0]) * (pts[p, 1] - pts[a, 1]) - (pts[b, 1] - pts[a, 1]) * (pts[p, 0] - pts[a, 0])
        d2 = (pts[c, 0] - pts[b, 0]) * (pts[p, 1] - pts[b, 1]) - (pts[c, 1] - pts[b, 1]) * (pts[p, 0] - pts[b, 0])
        d3 = (pts[a, 0] - pts[c, 0]) * (pts[p, 1] - pts[c, 1]) - (pts[a, 1] - pts[c, 1]) * (pts[p, 0] - pts[c, 0])
        return d1 >= 0 and d2 >= 0 and d3 >= 0

    guard = 0
    while len(order) > 3 and guard < 10 * k:
        guard += 1
        found = False
        for i in range(len(order)):
            a, b, c = order[i - 1], order[i], order[(i + 1) % len(order)]
            if not convex(a, b, c):
                continue
            if any(inside(p, a, b, c) for p in order if p not in (a, b, c)):
                continue
            tris.append([a, b, c])
            del order[i]
            found = True
            break
        if not found:
            raise ValueError("ear clipping failed: outline not simple")
    tris.append(order)
    return np.array(tris, np.int32)


def prism(outline, origin, eu, ev, thickness, centred=True):
    """A closed slab: `outline` (k x 2) in the plane origin + u*eu + v*ev,
    extruded `thickness` along eu x ev (centred on the plane if `centred`)."""
    eu, ev = np.asarray(eu, float), np.asarray(ev, float)
    nrm = np.cross(eu, ev)
    nrm /= np.linalg.norm(nrm)
    o = np.asarray(origin, float) - (nrm * thickness / 2 if centred else 0)
    pts = np.asarray(outline, float)
    k = len(pts)
    if sum(pts[i, 0] * pts[(i + 1) % k, 1] - pts[(i + 1) % k, 0] * pts[i, 1] for i in range(k)) < 0:
        pts = pts[::-1].copy()      # sides and caps assume a counter-clockwise outline
    base = o + pts[:, :1] * eu + pts[:, 1:] * ev
    top = base + nrm * thickness
    tris = _ear_clip(pts)
    faces = [[t[0], t[2], t[1]] for t in tris] + [[t[0] + k, t[1] + k, t[2] + k] for t in tris]
    for i in range(k):
        j = (i + 1) % k
        faces += [[i, j, j + k], [i, j + k, i + k]]
    return orient_outward(np.vstack([base, top]), np.array(faces, np.int32))


# --------------------------------------------------------------- geometry --
def signed_volume(V, F):
    t = V[F]
    return float(np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6)


def orient_outward(V, F):
    F = np.asarray(F, np.int32)
    if signed_volume(V - V.mean(0), F) < 0:
        F = F[:, [0, 2, 1]]
    return np.asarray(V, float), F


def transform(V, R=None, t=(0, 0, 0), s=1.0):
    V = np.asarray(V, float) * s
    if R is not None:
        V = V @ np.asarray(R, float).T
    return V + np.asarray(t, float)


def mirror_x(V, F):
    V = np.asarray(V, float).copy()
    V[:, 0] *= -1
    return V, np.asarray(F, np.int32)[:, [0, 2, 1]]


def check_closed(V, F, name="part"):
    """The loader's checks (room3d_mesh_assets.load_asset), raised with the part's name."""
    V = np.asarray(V, float)
    F = np.asarray(F)
    if F.min() < 0 or F.max() >= len(V):
        raise ValueError(f"{name}: face index out of range")
    tri = V[F]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    if not (area > 1e-12).all():
        bad = int((area <= 1e-12).sum())
        raise ValueError(f"{name}: {bad} degenerate triangles")
    edges = np.concatenate((F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]))
    _, inverse, counts = np.unique(np.sort(edges, axis=1), axis=0, return_inverse=True, return_counts=True)
    direction = np.where(edges[:, 0] < edges[:, 1], 1, -1)
    if not (counts == 2).all():
        raise ValueError(f"{name}: {int((counts != 2).sum())} edges not shared by exactly two faces")
    if np.any(np.bincount(inverse, weights=direction)):
        raise ValueError(f"{name}: inconsistent winding")
    if signed_volume(V - V.mean(0), F) <= 1e-12:
        raise ValueError(f"{name}: winding faces inward")


def wrapped_uvs(V, F, parts, repeat):
    """A texture wrapped round each part along its own axis, per face corner.

    Mapping by the way a face looks changes direction in the middle of a round
    limb and leaves a seam there. Here `v` runs along the part and `u` round
    it, out from the front and back again on the other side, so it closes on
    itself at any size. Faces across the axis (the ends) are mapped flat."""
    uv = np.zeros((len(F), 3, 2))
    for index, (_, _, first, count) in enumerate(parts):
        faces = F[first:first + count]
        p = V[np.unique(faces)]
        c = p.mean(0)
        size, axes = np.linalg.eigh(np.cov((p - c).T))
        axis = axes[:, 2] if size[2] > 1.7 * size[1] else np.array((0.0, 1.0, 0.0))
        axis = axis * (1 if axis[1] >= 0 else -1)
        front = np.array((0.0, 0.0, 1.0)) if abs(axis[2]) < 0.8 else np.array((0.0, 1.0, 0.0))
        front = front - axis * (front @ axis)
        front /= np.linalg.norm(front)
        side = np.cross(axis, front)
        q = V[faces] - c
        a, x, y = q @ axis, q @ side, q @ front
        radius = float(np.median(np.hypot((p - c) @ side, (p - c) @ front)))
        # A corner on the axis has no angle: it takes the other corners'.
        angle = np.abs(np.arctan2(x, y))
        away = np.hypot(x, y) > radius * 0.05
        mean = (angle * away).sum(1) / np.maximum(away.sum(1), 1)
        angle = np.where(away, angle, mean[:, None])
        u, v = angle * radius, a
        n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        end = np.abs(n @ axis) > 0.92
        u, v = np.where(end[:, None], x, u), np.where(end[:, None], y, v)
        shift = (index * 0.381966) % 1.0                     # no two parts show the same scratches
        uv[first:first + count] = np.stack([u / repeat, v / repeat + shift], -1)
    return uv


# ----------------------------------------------------------------- sculpt --
class Sculpt:
    """Accumulates parts (closed shells) with a material group per face."""

    def __init__(self):
        self.vertices = []
        self.faces = []
        self.groups = []
        self.names = []
        self.parts = []     # (name, group, first face, count)
        self.count = 0
        self.wrap = None    # room units per texture repeat: saves a picture wrapped round every part

    def group_id(self, name):
        if name not in self.names:
            self.names.append(name)
        return self.names.index(name)

    def add(self, V, F, group="main", name=None, R=None, t=(0, 0, 0), s=1.0, mirror=False):
        V = transform(V, R, t, s)
        F = np.asarray(F, np.int32)
        if mirror:
            V, F = mirror_x(V, F)
        if (np.asarray(s) < 0).any() if np.ndim(s) else s < 0:
            F = F[:, [0, 2, 1]]
        V, F = orient_outward(V, F)
        check_closed(V, F, name or group)
        self.vertices.append(V)
        self.faces.append(F + self.count)
        g = self.group_id(group)
        self.groups.append(np.full(len(F), g, np.int32))
        self.parts.append((name or group, group, sum(len(f) for f in self.faces[:-1]), len(F)))
        self.count += len(V)
        return self

    def arrays(self):
        V = np.vstack(self.vertices)
        F = np.vstack(self.faces).astype(np.int32)
        G = np.concatenate(self.groups).astype(np.int32)
        return V, F, G

    def stats(self):
        V, F, G = self.arrays()
        lo, hi = V.min(0), V.max(0)
        per = {n: int((G == i).sum()) for i, n in enumerate(self.names)}
        return dict(vertices=len(V), faces=len(F), bounds=[lo.tolist(), hi.tolist()], groups=per)

    def validate(self):
        V, F, G = self.arrays()
        check_closed(V, F, "asset")
        if len(V) > 100000 or len(F) > 100000:
            raise ValueError(f"asset too large: {len(V)} vertices, {len(F)} faces")
        return self

    def save_npz(self, path):
        V, F, G = self.arrays()
        extra = {"face_uv": wrapped_uvs(V, F, self.parts, self.wrap).astype(np.float32)} if self.wrap else {}
        np.savez_compressed(path, vertices=V.astype(np.float32), faces=F.astype(np.int32),
                            groups=G, group_names=np.array(self.names), **extra)
        return Path(path)

    def save_obj(self, path, flip_y=False):
        """A preview OBJ (asset axes unless `flip_y`: game axes, Y negative up)."""
        V, F, G = self.arrays()
        lines = [f"# sculpt preview {len(V)} vertices {len(F)} faces"]
        for p in V:
            y = -p[1] if flip_y else p[1]
            lines.append(f"v {p[0]:.3f} {y:.3f} {p[2]:.3f}")
        current = None
        for face, g in zip(F, G):
            if g != current:
                lines.append(f"usemtl {self.names[g]}")
                current = g
            a, b, c = face + 1
            lines.append(f"f {c} {b} {a}" if flip_y else f"f {a} {b} {c}")
        Path(path).write_text("\n".join(lines) + "\n")
        return Path(path)

    def preview(self, path, views=None, size=(900, 1200), colours=None):
        """Quick flat-shaded software render (painter's order) of the asset
        from several eye positions, side by side; for proportion checks only
        (the room render is the real check). `views` = [(eye, target), ...]."""
        from PIL import Image, ImageDraw
        V, F, G = self.arrays()
        lo, hi = V.min(0), V.max(0)
        c = (lo + hi) / 2
        span = float(np.max(hi - lo))
        if views is None:
            d = span * 1.6
            views = [((c[0], c[1], c[2] + d), c), ((c[0] - d, c[1], c[2]), c),
                     ((c[0], c[1], c[2] - d), c), ((c[0] - d * 0.7, c[1] + d * 0.6, c[2] + d * 0.7), c)]
        palette = {"steel": (178, 182, 186), "dark": (70, 72, 76), "leather": (34, 28, 26),
                   "wood": (120, 78, 42), "bone": (222, 210, 180), "fur": (150, 110, 70), "stone": (170, 165, 150)}
        if colours:
            palette.update(colours)
        W, H = size
        sheet = Image.new("RGB", (W * len(views), H), (24, 26, 30))
        tri = V[F]
        normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
        light = np.array([0.4, 0.8, 0.45])
        light /= np.linalg.norm(light)
        for k, (eye, target) in enumerate(views):
            eye, target = np.asarray(eye, float), np.asarray(target, float)
            fwd = target - eye
            fwd /= np.linalg.norm(fwd)
            right = np.cross(fwd, [0, 1, 0])
            right /= np.linalg.norm(right)
            up = np.cross(right, fwd)
            rel = V - eye
            cam = np.column_stack([rel @ right, rel @ up, rel @ fwd])
            f = 1.1 * min(W, H)
            depth = cam[F].mean(1)[:, 2]
            visible = np.einsum('ij,ij->i', normals, eye - tri.mean(1)) > 0
            z = np.maximum(cam[:, 2], 1e-3)
            px = W / 2 + f * cam[:, 0] / z
            py = H / 2 - f * cam[:, 1] / z
            buf = np.full((H, W), np.inf)
            img = np.full((H, W, 3), (24, 26, 30), np.uint8)
            for i in np.argsort(depth):
                if not visible[i] or (cam[F[i], 2] <= 1e-3).any():
                    continue
                xs, ys, zs = px[F[i]], py[F[i]], z[F[i]]
                x0, x1 = int(max(0, np.floor(xs.min()))), int(min(W - 1, np.ceil(xs.max())))
                y0, y1 = int(max(0, np.floor(ys.min()))), int(min(H - 1, np.ceil(ys.max())))
                if x1 < x0 or y1 < y0:
                    continue
                gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
                d = (xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0])
                if abs(d) < 1e-9:
                    continue
                w1 = ((gx - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (gy - ys[0])) / d
                w2 = ((xs[1] - xs[0]) * (gy - ys[0]) - (gx - xs[0]) * (ys[1] - ys[0])) / d
                w0 = 1 - w1 - w2
                inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
                zz = w0 * zs[0] + w1 * zs[1] + w2 * zs[2]
                sub = buf[y0:y1 + 1, x0:x1 + 1]
                win = inside & (zz < sub)
                if not win.any():
                    continue
                shade = 0.35 + 0.65 * max(0.0, float(normals[i] @ light))
                base = palette.get(self.names[G[i]], (160, 160, 160))
                col = np.array([min(255, b * shade) for b in base], np.uint8)
                sub[win] = zz[win]
                img[y0:y1 + 1, x0:x1 + 1][win] = col
            sheet.paste(Image.fromarray(img), (k * W, 0))
        sheet.save(path)
        return Path(path)

    def write_provenance(self, path, **fields):
        data = dict(fields)
        data.update(self.stats())
        Path(path).write_text(json.dumps(data, indent=2) + "\n")
        return Path(path)

    def save_bundle(self, out_dir, name, references, tool, notes, review="draft, not reviewed in a room",
                    scope="Private sculpt from Capcom HD art as reference only; no third-party model or texture; never public"):
        """NPZ + OBJ preview + provenance JSON in `out_dir` (the format of
        assets/room3d-models/codex-greenhouse-bust-v2.json): the HD reference
        images with hashes, the authoring tool and its git revision, counts,
        bounds, groups and the review state."""
        import hashlib
        import subprocess
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        npz = self.save_npz(out / f"{name}.npz")
        self.save_obj(out / f"{name}.obj")
        refs = []
        for r in references:
            p = Path(r)
            refs.append({"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None})
        try:
            rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                 cwd=Path(__file__).resolve().parent).stdout.strip()
        except Exception:
            rev = None
        self.write_provenance(out / f"{name}.json", asset=f"{name}.npz",
                              asset_sha256=hashlib.sha256(npz.read_bytes()).hexdigest(),
                              references=refs, tool={"script": tool, "library": "tools/room3d_sculpt.py", "git": rev,
                                                     "method": "parametric closed shells (lofts, revolves, swept tubes, plates, prisms)"},
                              axes="Y up, front +Z, right hand -X; closed outward shells per part, material groups per face",
                              notes=notes, review=review, scope=scope)
        return npz
