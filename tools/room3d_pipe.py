"""A joined, capped elliptical pipe along a measured three-dimensional path."""
import math

import numpy as np


def emit_swept_pipe(mesh, spec, material):
    """Use existing from/via/to points; optional radii are [u,v] per point.

    sweep_up chooses the first ring's U direction. Parallel transport keeps
    later rings from twisting as the centreline bends. Both ends are closed;
    there are no internal caps at the path's intermediate points.
    """
    def number(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError('pipe sweep needs finite numeric coordinates/radii')
        return float(v)

    def vector(v):
        if not isinstance(v, (list, tuple)) or len(v) != 3:
            raise ValueError('pipe sweep needs XYZ points and reference')
        return np.array([number(x) for x in v])

    via = spec.get('via', [])
    if not isinstance(via, (list, tuple)):
        raise ValueError('pipe sweep via must be a list of XYZ points')
    points = np.array([vector(v) for v in [spec.get('from'), *via, spec.get('to')]])
    if not 2 <= len(points) <= 128:
        raise ValueError('pipe sweep needs 2..128 path points')
    n = spec.get('segments', 24)
    if isinstance(n, bool) or not isinstance(n, int) or not 16 <= n <= 128:
        raise ValueError('pipe sweep segments must be an integer from16 to128')
    if spec.get('caps', True) is not True:
        raise ValueError('pipe sweep requires closed end caps')
    radii = spec.get('radii')
    if radii is None:
        r = number(spec.get('radius', 120))
        radii = [[r, r] for _ in points]
    if not isinstance(radii, (list, tuple)) or len(radii) != len(points):
        raise ValueError('pipe sweep radii must match every path point')
    pairs = []
    for pair in radii:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError('pipe sweep radii need positive U/V pairs')
        pair = [number(v) for v in pair]
        if min(pair) <= 0:
            raise ValueError('pipe sweep radii must be positive')
        pairs.append(pair)
    reference = vector(spec.get('sweep_up', [0, 1, 0]))
    if np.linalg.norm(reference) < 1e-9:
        raise ValueError('pipe sweep reference must be nonzero')
    reference /= np.linalg.norm(reference)
    delta = np.diff(points, axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    if not np.isfinite(lengths).all() or (lengths < .001).any():
        raise ValueError('pipe sweep path needs distinct finite points')
    directions = delta / lengths[:, None]
    tangents = [directions[0]]
    for a, b in zip(directions, directions[1:]):
        t = a + b
        if np.linalg.norm(t) < 1e-5:
            raise ValueError('pipe sweep path cannot reverse at a joint')
        tangents.append(t / np.linalg.norm(t))
    tangents.append(directions[-1])
    u = reference - tangents[0]*np.dot(reference, tangents[0])
    if np.linalg.norm(u) < 1e-8:
        axis = np.eye(3)[np.argmin(np.abs(tangents[0]))]
        u = axis - tangents[0]*np.dot(axis, tangents[0])
    u /= np.linalg.norm(u)
    phase = np.asarray(mesh.phase, float)

    def rounded(p):
        return tuple(float(f'{v:.3f}') - ph for v, ph in zip(p+phase, phase))

    rings = []
    for i, (point, t, (ru, rv)) in enumerate(zip(points, tangents, pairs)):
        if i:
            previous = tangents[i-1]
            axis = np.cross(previous, t)
            sine, cosine = np.linalg.norm(axis), float(np.dot(previous, t))
            if cosine < -.999999:
                raise ValueError('pipe sweep tangents cannot reverse')
            if sine > 1e-10:
                axis /= sine
                u = u*cosine + np.cross(axis, u)*sine + axis*np.dot(axis, u)*(1-cosine)
            u -= t*np.dot(u, t)
            u /= np.linalg.norm(u)
        v = np.cross(t, u)
        rings.append([rounded(point + u*ru*math.cos(math.tau*j/n)
                              + v*rv*math.sin(math.tau*j/n)) for j in range(n)])
    faces = []
    for k, (a, b) in enumerate(zip(rings, rings[1:])):
        centre = (points[k] + points[k+1]) / 2
        for j in range(n):
            jj = (j+1) % n
            face = [a[j], a[jj], b[jj], b[j]]
            p = np.array(face)
            normal = np.cross(p[1]-p[0], p[-1]-p[0])
            if np.dot(normal, p.mean(0)-centre) <= 1e-8:
                raise ValueError('pipe sweep folds inside its bend; reduce radii or ease the path')
            faces.append(face)
    faces.extend([rings[0][::-1], rings[-1]])
    for face in faces:
        p = np.asarray(face, np.float32).astype(float)
        if (not np.isfinite(p).all() or len(set(map(tuple, p))) != len(p)
                or any(np.linalg.norm(np.cross(p[j]-p[0], p[j+1]-p[0])) < 1e-8
                       for j in range(1, len(p)-1))):
            raise ValueError('pipe sweep collapses after decimal/float32 export')
    previous_precision = mesh._vertex_precision
    mesh._vertex_precision = 3
    try:
        for face in faces:
            mesh.poly(face, material)
    finally:
        mesh._vertex_precision = previous_precision
