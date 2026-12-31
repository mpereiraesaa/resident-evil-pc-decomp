"""Soft modelling for statues: round shapes that melt into each other.

A figure is a list of simple volumes (ellipsoids, tapered limbs, rings) added
to, or cut from, one distance field with a chosen softness. The field becomes
one closed skin, thinned where it is flat. Parts pushed through each other
show their seams; one skin has none.
"""
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


class Pose:
    """A local frame: `scale`, then the rotation, then the move."""

    def __init__(self, move=(0, 0, 0), rotation=None, scale=1.0):
        self.move, self.scale = np.asarray(move, float), float(scale)
        self.rotation = np.eye(3) if rotation is None else np.asarray(rotation, float)

    def out(self, p):
        return self.rotation @ (np.asarray(p, float) * self.scale) + self.move

    def turn(self, v):
        return self.rotation @ np.asarray(v, float)


class Blend:
    def __init__(self, lo, hi, step):
        self.lo, self.step = np.asarray(lo, float), float(step)
        self.shape = tuple(int(math.ceil((h - l) / step)) + 1 for l, h in zip(lo, hi))
        self.field = np.full(self.shape, 1e4, np.float32)
        self.pose = Pose()

    # ---- the grid
    def _window(self, lo, hi, pad):
        a = np.maximum(np.floor((np.asarray(lo) - pad - self.lo) / self.step).astype(int), 0)
        b = np.minimum(np.ceil((np.asarray(hi) + pad - self.lo) / self.step).astype(int) + 1, self.shape)
        if (b <= a).any():
            return None, None
        axes = [self.lo[k] + self.step * np.arange(a[k], b[k], dtype=np.float32) for k in range(3)]
        return tuple(slice(p, q) for p, q in zip(a, b)), np.meshgrid(*axes, indexing="ij")

    def _mix(self, window, d, soft, cut):
        f = self.field[window]
        if cut:                                            # take the shape away
            d = -d
            if soft <= 0:
                self.field[window] = np.maximum(f, d)
                return
            h = np.maximum(soft - np.abs(f - d), 0) / soft
            self.field[window] = np.maximum(f, d) + h * h * soft * 0.25
            return
        if soft <= 0:
            self.field[window] = np.minimum(f, d)
            return
        h = np.maximum(soft - np.abs(f - d), 0) / soft
        self.field[window] = np.minimum(f, d) - h * h * soft * 0.25

    # ---- shapes, in the current pose
    def ball(self, centre, radii, soft=20.0, cut=False, rotation=None):
        """An ellipsoid."""
        r = np.asarray(radii if np.ndim(radii) else (radii,) * 3, float) * self.pose.scale
        c, k = self.pose.out(centre), soft * self.pose.scale
        R = self.pose.rotation if rotation is None else self.pose.rotation @ np.asarray(rotation, float)
        reach = np.sqrt((R ** 2) @ (r ** 2))
        window, grid = self._window(c - reach, c + reach, max(3 * k, 90))   # later shapes blend with its surroundings too
        if window is None:
            return self
        q = [sum((grid[i] - c[i]) * R[i, j] for i in range(3)) for j in range(3)]
        k0 = np.sqrt(sum((q[j] / r[j]) ** 2 for j in range(3)))
        k1 = np.sqrt(sum((q[j] / r[j] ** 2) ** 2 for j in range(3)))
        d = np.where(k1 > 1e-9, k0 * (k0 - 1) / np.maximum(k1, 1e-9), -r.min())
        self._mix(window, d.astype(np.float32), k, cut)
        return self

    def limb(self, points, radii, soft=20.0, cut=False):
        """A run of rounded, tapering limbs through `points`."""
        points = [self.pose.out(p) for p in points]
        radii = list(radii) if np.ndim(radii) else [radii] * len(points)
        radii, k = [r * self.pose.scale for r in radii], soft * self.pose.scale
        big = max(radii)
        window, grid = self._window(np.min(points, axis=0), np.max(points, axis=0), big + max(k, 90))
        if window is None:
            return self
        best = None
        for a, b, ra, rb in zip(points, points[1:], radii, radii[1:]):
            v = b - a
            t = sum((grid[i] - a[i]) * v[i] for i in range(3)) / max(float(v @ v), 1e-9)
            t = np.clip(t, 0, 1)
            t = t * t * (3 - 2 * t) if len(points) == 2 and False else t
            d = np.sqrt(sum((grid[i] - a[i] - v[i] * t) ** 2 for i in range(3))) - (ra + (rb - ra) * t)
            best = d if best is None else np.minimum(best, d)
        self._mix(window, best.astype(np.float32), k, cut)
        return self

    def curl(self, centre, normal, radius, thick, soft=4.0):
        """A ring lying on a surface: one lock of curled hair."""
        c, n = self.pose.out(centre), self.pose.turn(normal)
        n = n / np.linalg.norm(n)
        R, r, k = radius * self.pose.scale, thick * self.pose.scale, soft * self.pose.scale
        window, grid = self._window(c - R - r, c + R + r, k + 2 * self.step)
        if window is None:
            return self
        rel = [grid[i] - c[i] for i in range(3)]
        up = sum(rel[i] * n[i] for i in range(3))
        flat = np.sqrt(np.maximum(sum(q * q for q in rel) - up * up, 0))
        self._mix(window, (np.sqrt((flat - R) ** 2 + up * up) - r).astype(np.float32), k, False)
        return self

    def keep_within(self, centre, radii, soft=10.0):
        """Trim everything outside an ellipsoid."""
        c, r = self.pose.out(centre), np.asarray(radii, float) * self.pose.scale
        axes = [self.lo[k] + self.step * np.arange(self.shape[k], dtype=np.float32) for k in range(3)]
        grid = np.meshgrid(*axes, indexing="ij")
        k0 = np.sqrt(sum(((grid[j] - c[j]) / r[j]) ** 2 for j in range(3)))
        k1 = np.sqrt(sum(((grid[j] - c[j]) / r[j] ** 2) ** 2 for j in range(3)))
        d = (k0 * (k0 - 1) / np.maximum(k1, 1e-9)).astype(np.float32)
        h = np.maximum(soft - np.abs(self.field - d), 0) / soft
        self.field = np.maximum(self.field, d) + h * h * soft * 0.25
        return self

    def ripple(self, centre, reach, height):
        """Raise or sink the skin near `centre` (in the pose) by
        `height(x, y, z)`, given in the pose's own units."""
        c = self.pose.out(centre)
        window, grid = self._window(c - reach * self.pose.scale, c + reach * self.pose.scale, 0)
        rel = [grid[i] - self.pose.move[i] for i in range(3)]
        q = [sum(rel[i] * self.pose.rotation[i, j] for i in range(3)) / self.pose.scale for j in range(3)]
        self.field[window] -= (height(*q) * self.pose.scale).astype(np.float32)
        return self

    # ---- the skin
    def skin(self, faces):
        """The closed skin, thinned to about `faces` triangles."""
        from skimage.measure import label, marching_cubes
        body = self.field < 0
        parts = label(body, connectivity=1)
        if parts.max() > 1:                                # crumbs left by the cuts
            keep = np.argmax(np.bincount(parts[body])[1:]) + 1
            self.field = np.where(body & (parts != keep), self.step, self.field)
        from scipy.ndimage import gaussian_filter
        near = np.pad(np.clip(self.field, -4 * self.step, 4 * self.step), 1, constant_values=self.step)
        for blur in (0.55, 0.75, 0.95):
            field = gaussian_filter(near, blur)
            # A sample right on the skin would give triangles of no size.
            field = np.where(np.abs(field) < 1e-2 * self.step, 1e-2 * self.step, field)
            V, F, _, _ = marching_cubes(field, 0.0)
            try:
                return thin((V - 1) * self.step + self.lo, F, faces)
            except ValueError as problem:
                fault = problem
        raise fault


def _weld(V, F):
    key = np.round(V, 3)
    _, first, back = np.unique(key, axis=0, return_index=True, return_inverse=True)
    F = back.reshape(-1)[F]
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])]
    return V[first], F


def thin(V, F, faces):
    """Quadric thinning (fast_simplification lives in the skinning tools'
    environment), checked closed; a target that tears the skin is relaxed."""
    from room3d_sculpt import check_closed, orient_outward
    python = ROOT / "build/skin-proto-venv/bin/python"
    code = ("import sys,numpy as np,fast_simplification as f;d=np.load(sys.argv[1]);"
            "V,F=f.simplify(d['V'].astype(np.float64),d['F'].astype(np.int64),1-float(sys.argv[3])/len(d['F']),agg=float(sys.argv[4]));"
            "np.savez(sys.argv[2],V=V,F=F)")
    for attempt in range(12):
        target = int(faces * (1 + 0.07 * attempt))
        with tempfile.TemporaryDirectory() as d:
            np.savez(f"{d}/a.npz", V=V, F=F)
            subprocess.run([str(python), "-c", code, f"{d}/a.npz", f"{d}/b.npz", str(target), str(7 - attempt % 4)], check=True)
            with np.load(f"{d}/b.npz") as out:
                v, f = _weld(out["V"], out["F"])
        used = np.unique(f)
        remap = np.zeros(len(v), int)
        remap[used] = np.arange(len(used))
        v, f = orient_outward(v[used], remap[f])
        try:
            check_closed(v, f, "skin")
            if len(f) > 1.9 * faces:
                raise ValueError(f"{len(f)} faces left of {faces} asked")
            return v, f
        except ValueError as problem:
            fault = problem
    raise ValueError(f"the skin could not be thinned without tearing it: {fault}")
