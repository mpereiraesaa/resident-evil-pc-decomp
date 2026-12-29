"""meshkit.py: small closed-mesh authoring kit for library_mesh assets (Y up, front +Z).
Every primitive is a closed, consistently wound component; save() checks the whole
asset the way tools/room3d_mesh_assets.load_asset does and fixes each component's
orientation by its signed volume."""
import math
import numpy as np


class Kit:
    def __init__(self):
        self.v, self.f, self.g, self.names = [], [], [], []

    def group(self, name):
        if name not in self.names:
            self.names.append(name)
        return self.names.index(name)

    def _add(self, verts, faces, gname):
        base = len(self.v)
        gi = self.group(gname)
        self.v.extend([tuple(map(float, p)) for p in verts])
        comp = [(a + base, b + base, c + base) for a, b, c in faces]
        # orient the component outward by its signed volume
        P = np.array(self.v)
        vol = 0.0
        cen = np.array(verts, float).mean(0)
        for a, b, c in comp:
            vol += np.dot(P[a] - cen, np.cross(P[b] - cen, P[c] - cen))
        if vol < 0:
            comp = [(a, c, b) for a, b, c in comp]
        self.f.extend(comp)
        self.g.extend([gi] * len(comp))

    def grid(self, rows, gname, wrap_rows=False, cap0=True, cap1=True):
        """rows: list of rings (each a closed loop of n points). wrap_rows joins the last
        ring back to the first (a torus: no caps)."""
        if wrap_rows:
            rings = [np.asarray(r, float) for r in rows]
            n, m = len(rings[0]), len(rings)
            verts = [p for r in rings for p in r.tolist()]
            faces = []
            for k in range(m):
                k2 = (k + 1) % m
                for i in range(n):
                    j = (i + 1) % n
                    a, b, c, d = k * n + i, k * n + j, k2 * n + j, k2 * n + i
                    faces += [(a, b, c), (a, c, d)]
            self._add(verts, faces, gname)
        else:
            self.loft(rows, gname, cap0, cap1)

    def loft(self, rings, gname, cap0=True, cap1=True, closed=True):
        """rings: list of (n,3) point lists, same n, each ring closed (around). Quads between
        consecutive rings; caps are fans to the ring centroid."""
        rings = [np.asarray(r, float) for r in rings]
        n = len(rings[0])
        verts, faces = [], []
        for r in rings:
            verts.extend(r.tolist())
        for k in range(len(rings) - 1):
            for i in range(n):
                j = (i + 1) % n
                a, b, c, d = k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i
                faces += [(a, b, c), (a, c, d)]
        if cap0:
            ci = len(verts); verts.append(rings[0].mean(0).tolist())
            for i in range(n):
                faces.append((ci, (i + 1) % n, i))
        if cap1:
            ci = len(verts); verts.append(rings[-1].mean(0).tolist())
            off = (len(rings) - 1) * n
            for i in range(n):
                faces.append((ci, off + i, off + (i + 1) % n))
        self._add(verts, faces, gname)

    def lathe(self, profile, gname, centre=(0, 0, 0), segments=24, axis="y", scale_z=1.0):
        """profile [(r, h)...] from bottom to top along `axis`; closed by caps (r>0 ends)."""
        cx, cy, cz = centre
        rings = []
        for r, h in profile:
            ring = []
            for i in range(segments):
                t = 2 * math.pi * i / segments
                a, b = r * math.cos(t), r * math.sin(t) * scale_z
                if axis == "y":
                    ring.append((cx + a, cy + h, cz + b))
                elif axis == "x":
                    ring.append((cx + h, cy + a, cz + b))
                else:
                    ring.append((cx + a, cy + b, cz + h))
            rings.append(ring)
        self.loft(rings, gname)

    def box(self, lo, hi, gname):
        x0, y0, z0 = lo; x1, y1, z1 = hi
        v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (3, 7, 6), (3, 6, 2), (0, 4, 7), (0, 7, 3), (1, 2, 6), (1, 6, 5)]
        self._add(v, f, gname)

    def tube(self, path, radius, gname, segments=12):
        """Swept circle along a polyline path (list of 3D points), capped."""
        P = [np.asarray(p, float) for p in path]
        rings = []
        prev_n = None
        for k, p in enumerate(P):
            if k == 0:
                t = P[1] - P[0]
            elif k == len(P) - 1:
                t = P[-1] - P[-2]
            else:
                t1 = P[k] - P[k - 1]; t2 = P[k + 1] - P[k]
                t = t1 / np.linalg.norm(t1) + t2 / np.linalg.norm(t2)
            t = t / np.linalg.norm(t)
            if prev_n is None:
                ref = np.array([0, 1, 0.0]) if abs(t[1]) < 0.9 else np.array([1, 0, 0.0])
                n = np.cross(t, ref); n /= np.linalg.norm(n)
            else:
                n = prev_n - t * np.dot(prev_n, t); n /= np.linalg.norm(n)
            prev_n = n
            b = np.cross(t, n)
            rr = radius[k] if isinstance(radius, (list, tuple)) else radius
            rings.append([p + rr * (math.cos(2 * math.pi * i / segments) * n + math.sin(2 * math.pi * i / segments) * b) for i in range(segments)])
        self.loft(rings, gname)

    def slab(self, outline, y0, y1, gname):
        """Vertical prism: a convex-or-star-shaped outline [(x,z)...] from y0 to y1 (fan caps at centroid)."""
        r0 = [(x, y0, z) for x, z in outline]; r1 = [(x, y1, z) for x, z in outline]
        self.loft([r0, r1], gname)

    def save(self, path, meta=None):
        V = np.array(self.v, float); F = np.array(self.f, np.int32); G = np.array(self.g, np.int32)
        tri = V[F]
        area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
        keep = area > 1e-9
        if not keep.all():
            raise ValueError(f"{(~keep).sum()} degenerate faces in {path}")
        edges = np.concatenate((F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]))
        _, inv, cnt = np.unique(np.sort(edges, axis=1), axis=0, return_inverse=True, return_counts=True)
        direction = np.where(edges[:, 0] < edges[:, 1], 1, -1)
        if not (cnt == 2).all() or np.any(np.bincount(inv.ravel(), weights=direction)):
            raise ValueError(f"not closed/consistent: {path}")
        np.savez_compressed(path, vertices=V.astype(np.float32), faces=F, groups=G, group_names=np.array(self.names))
        print(path, len(V), "verts", len(F), "tris", "groups", self.names, "bbox", V.min(0).round(1), V.max(0).round(1))
