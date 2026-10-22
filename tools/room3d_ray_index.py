"""Conservative BVH for repeated offline orbit queries.

Leaf intersections retain room3d_orbit.first_hit's two-sided predicates,
strict distance cutoffs and first-input-triangle tie ordering. Geometry is
immutable after construction. This does not change game collision or rendering.
"""
import math
import numpy as np

class RayIndex:
    def __init__(self, triangles, leaf_size=16, labels=None):
        if not isinstance(leaf_size, int) or leaf_size < 1:
            raise ValueError('leaf_size must be a positive integer')
        self.tri = np.asarray(triangles, dtype=np.float64)
        if self.tri.size == 0:
            self.tri = self.tri.reshape(0, 3, 3)
        if self.tri.ndim != 3 or self.tri.shape[1:] != (3, 3):
            raise ValueError('triangles must have shape (N, 3, 3)')
        self.labels = None if labels is None else np.asarray(labels)
        if self.labels is not None and self.labels.shape != (len(self.tri),):
            raise ValueError('one label is required per triangle')
        self.a = self.tri[:, 1] - self.tri[:, 0]
        self.b = self.tri[:, 2] - self.tri[:, 0]
        lo, hi = self.tri.min(axis=1), self.tri.max(axis=1)
        centres = (lo + hi) * .5
        self.nodes = []
        def build(ids):
            index = len(self.nodes)
            lower, upper = lo[ids].min(axis=0), hi[ids].max(axis=0)
            # Only bounds widen; the exact triangle test below is unchanged.
            padding = 1e-9 + np.maximum(np.abs(lower), np.abs(upper)) * 1e-12
            lower = np.nextafter(lower - padding, -np.inf)
            upper = np.nextafter(upper + padding, np.inf)
            self.nodes.append(None)
            if len(ids) <= leaf_size:
                self.nodes[index] = (lower, upper, -1, -1, np.sort(ids))
            else:
                axis = int(np.ptp(centres[ids], axis=0).argmax())
                middle = len(ids) // 2
                order = np.argpartition(centres[ids, axis], middle)
                ids = ids[order]
                left, right = build(ids[:middle]), build(ids[middle:])
                self.nodes[index] = (lower, upper, left, right, None)
            return index
        ids = np.flatnonzero(np.isfinite(self.tri).all(axis=(1, 2))).astype(np.int32)
        self.root = build(ids) if len(ids) else -1

    @staticmethod
    def _entry(origin, direction, lower, upper, limit):
        near, far = 1., limit
        for axis in range(3):
            if direction[axis] == 0:
                if origin[axis] < lower[axis] or origin[axis] > upper[axis]:
                    return math.inf
            else:
                a = (lower[axis] - origin[axis]) / direction[axis]
                b = (upper[axis] - origin[axis]) / direction[axis]
                near = max(near, min(a, b))
                far = min(far, max(a, b))
                if near > far:
                    return math.inf
        return near

    def first_hit(self, origin, direction, limit, exclude=None):
        if self.root < 0:
            return math.inf, -1
        origin, direction = np.asarray(origin, float), np.asarray(direction, float)
        if not np.isfinite(origin).all() or not np.isfinite(direction).all():
            return math.inf, -1
        best, best_index = float(limit), -1
        root = self.nodes[self.root]
        entry = self._entry(origin, direction, root[0], root[1], best)
        if not np.isfinite(entry):
            return math.inf, -1
        stack = [(self.root, entry)]
        while stack:
            index, entry = stack.pop()
            if entry > best:
                continue
            lower, upper, left, right, ids = self.nodes[index]
            if ids is None:
                l, rr = self.nodes[left], self.nodes[right]
                le = self._entry(origin, direction, l[0], l[1], best)
                re = self._entry(origin, direction, rr[0], rr[1], best)
                if le < re:
                    if np.isfinite(re):stack.append((right, re))
                    if np.isfinite(le):stack.append((left, le))
                else:
                    if np.isfinite(le):stack.append((left, le))
                    if np.isfinite(re):stack.append((right, re))
                continue
            a, b = self.a[ids], self.b[ids]
            p = np.cross(direction, b)
            det = np.einsum('ij,ij->i', a, p)
            ok = np.abs(det) > 1e-9
            inv = np.where(ok, 1. / np.where(ok, det, 1.), 0.)
            s = origin - self.tri[ids, 0]
            u = np.einsum('ij,ij->i', s, p) * inv
            q = np.cross(s, a)
            v = (q @ direction) * inv
            t = np.einsum('ij,ij->i', b, q) * inv
            hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1.) & (t < limit)
            if exclude is not None and self.labels is not None:
                hit &= self.labels[ids] != exclude
            if hit.any():
                local = np.flatnonzero(hit)
                j = local[np.argmin(t[local])]
                distance, triangle = float(t[j]), int(ids[j])
                if distance < best or (distance == best and (best_index < 0 or triangle < best_index)):
                    best, best_index = distance, triangle
        return (best, best_index) if best_index >= 0 else (math.inf, -1)
