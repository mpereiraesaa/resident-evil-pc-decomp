"""Opt-in picture mouldings and twin opal wall lamps for room reconstruction.

These helpers emit geometry only: callers supply measured placement, materials,
canvas art and lighting. Nothing changes in existing readings until opted in.
Room Y increases downwards. Dimensions use the same room units as Mesh.
"""
import math

import numpy as np


GILT_PROFILE = ((0, .70), (.10, .76), (.22, .48), (.38, .50),
                (.56, .95), (.68, 1), (.82, .82), (1, .28))


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('detail dimensions must be finite numbers')
    return float(value)


def _vector(value, size):
    if not isinstance(value, (list, tuple, np.ndarray)) or len(value) != size:
        raise ValueError(f'detail needs a {size}-component vector')
    return np.array([_number(v) for v in value])


def _emit(mesh, faces):
    """Validate the actual export precision before mutating the destination."""
    phase = np.asarray(mesh.phase, float)
    prepared = []
    for material, points in faces:
        if not isinstance(material, str) or material not in mesh.materials:
            raise ValueError('detail material must be registered on the mesh')
        p = np.array([[round(float(v), 3) for v in row] for row in np.asarray(points) + phase]) - phase
        q = p.astype(np.float32).astype(float)
        if not np.isfinite(q).all() or len(set(map(tuple, q))) != len(q):
            raise ValueError('detail collapses at exported precision')
        if any(np.linalg.norm(np.cross(q[i]-q[0], q[i+1]-q[0])) < 1e-8
               for i in range(1, len(q)-1)):
            raise ValueError('detail has a degenerate exported face')
        prepared.append((material, p))
    previous = mesh._vertex_precision
    mesh._vertex_precision = 3
    try:
        for material, points in prepared:
            mesh.poly(points.tolist(), material)
    finally:
        mesh._vertex_precision = previous


def emit_picture_frame(mesh, side, line, a, b, top, bottom, frame_material, *,
                       width=110, depth=110, canvas_depth=70, profile=None):
    """Closed four-sided mitered moulding around an empty rectangular canvas.

    span/y are the canvas aperture, not the frame's outside dimensions. Each
    profile pair is (fraction outward across width, fraction of depth). The
    back sits on the wall; canvas_depth verifies the canvas fits in the inner
    rebate. This helper does not paint, move, cover or emit the canvas itself.
    A caller using a different canvas plane must pass its actual depth.
    """
    if side not in ('south', 'north', 'west', 'east'):
        raise ValueError('picture frame needs a cardinal wall')
    line, a, b, top, bottom, width, depth, canvas_depth = map(_number,
        (line, a, b, top, bottom, width, depth, canvas_depth))
    cell = _number(mesh.cell)
    if b <= a or bottom <= top or min(width, depth, cell) <= 0 or canvas_depth < 0:
        raise ValueError('picture frame needs positive dimensions')
    profile = GILT_PROFILE if profile is None else profile
    if not isinstance(profile, (list, tuple)) or not 2 <= len(profile) <= 64:
        raise ValueError('picture profile needs 2..64 pairs')
    section = []
    for pair in profile:
        t, d = _vector(pair, 2)
        if not 0 <= t <= 1 or not 0 < d <= 1 or (section and t <= section[-1][0]):
            raise ValueError('picture offsets must increase and depths must be in (0,1]')
        section.append((t, d))
    if section[0][0] != 0 or section[-1][0] != 1:
        raise ValueError('picture profile must span offsets 0..1')
    if canvas_depth > section[0][1] * depth:
        raise ValueError('canvas stands ahead of the picture frame rebate')
    sign = 1 if side in ('south', 'west') else -1

    def point(u, y, d):
        return (u, y, line + sign*d) if side in ('south', 'north') else (line + sign*d, y, u)

    def ring(t, d):
        return np.array([point(a-t*width, bottom+t*width, d),
                         point(a-t*width, top-t*width, d),
                         point(b+t*width, top-t*width, d),
                         point(b+t*width, bottom+t*width, d)])

    fronts = [ring(t, d*depth) for t, d in section]
    backs = [ring(t, 0) for t, d in section]
    subdivisions = [math.ceil((bottom-top+2*width)/cell), math.ceil((b-a+2*width)/cell)] * 2
    faces = []

    def strip(p, count):
        p = np.asarray(p)
        for k in range(count):
            t, s = k/count, (k+1)/count
            faces.append((frame_material, [p[0]+(p[3]-p[0])*t, p[1]+(p[2]-p[1])*t,
                                           p[1]+(p[2]-p[1])*s, p[0]+(p[3]-p[0])*s]))

    for f0, f1, b0, b1 in zip(fronts, fronts[1:], backs, backs[1:]):
        for i in range(4):
            j = (i+1) % 4
            strip([f0[i], f1[i], f1[j], f0[j]], subdivisions[i])
            strip([b0[j], b1[j], b1[i], b0[i]], subdivisions[i])
    for f, back, outer in ((fronts[0], backs[0], False), (fronts[-1], backs[-1], True)):
        for i in range(4):
            j = (i+1) % 4
            face = [f[i], f[j], back[j], back[i]]
            if outer:
                face = face[::-1]
            strip(face[1:]+face[:1], subdivisions[i])
    if side in ('north', 'west'):
        faces = [(m, p[::-1]) for m, p in faces]
    _emit(mesh, faces)


def _away(faces, material, points, inside):
    p = np.asarray(points)
    n = np.cross(p[1]-p[0], p[-1]-p[0])
    faces.append((material, p[::-1] if np.dot(n, p.mean(0)-inside) < 0 else p))


def _lathe(faces, start, axis, profile, material, segments=20):
    """Closed axial shell, allowing single vertices at either pole."""
    start, axis = np.asarray(start, float), np.asarray(axis, float)
    helper = (0, 1, 0) if abs(axis[1]) < .9 else (1, 0, 0)
    u = np.cross(axis, helper); u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    rings = [np.array([start + axis*d + r*(u*math.cos(i*math.tau/segments) +
                                          v*math.sin(i*math.tau/segments))
                       for i in range(segments)]) for r, d in profile]
    for (r0, d0), (r1, d1), p, q in zip(profile, profile[1:], rings, rings[1:]):
        for i in range(segments):
            j = (i+1) % segments
            face = [p[i], q[i], q[j], p[j]]
            if r0 == 0:
                face = [p[i], q[i], q[j]]
            elif r1 == 0:
                face = [p[i], q[i], p[j]]
            _away(faces, material, face, start + axis*(d0+d1)/2)
    middle = start + axis*(profile[0][1]+profile[-1][1])/2
    for ring, (radius, _) in ((rings[0], profile[0]), (rings[-1], profile[-1])):
        if radius:
            _away(faces, material, ring, middle)


def _arm(faces, path, radius, binormal, material):
    """One swept closed curved tube; no overlapping capped elbows or balls."""
    path = np.array(path); rings = []
    for i, centre in enumerate(path):
        tangent = path[min(i+1, len(path)-1)] - path[max(i-1, 0)]
        tangent /= np.linalg.norm(tangent)
        u = np.cross(tangent, binormal); u /= np.linalg.norm(u)
        rings.append(np.array([centre + radius*(u*math.cos(j*math.tau/12) +
                                               binormal*math.sin(j*math.tau/12)) for j in range(12)]))
    for i, (a, b) in enumerate(zip(rings, rings[1:])):
        for j in range(12):
            k = (j+1) % 12
            _away(faces, material, [a[j], b[j], b[k], a[k]], (path[i]+path[i+1])/2)
    _away(faces, material, rings[0], path[1])
    _away(faces, material, rings[-1], path[-2])


def emit_twin_globe_lamp(mesh, wall_point, out_dir, use, *, glass='glow', metal='brass', scale=1.0):
    """Two opal globes on symmetrical curved arms and a turned wall rosette.

    wall_point is the rosette centre on the wall; out_dir is the unit XZ normal
    into the room. scale is uniform. Materials are supplied through the same
    palette hook as furniture builders. Lighting stays the caller's concern.
    """
    origin = _vector(wall_point, 3); outward = _vector(out_dir, 2); scale = _number(scale)
    if scale <= 0 or not math.isclose(np.linalg.norm(outward), 1, abs_tol=1e-8):
        raise ValueError('twin lamp needs positive scale and a unit outward direction')
    if any(not isinstance(m, str) or not m for m in (glass, metal)):
        raise ValueError('twin lamp needs named glass and metal materials')
    n = np.array((outward[0], 0, outward[1])); along = np.array((-outward[1], 0, outward[0]))
    up = np.array((0, -1, 0)); faces = []

    def P(out, height, side=0):
        return origin + scale*(n*out + up*height + along*side)

    brass, opal = use(metal), use(glass)
    _lathe(faces, P(0, 0), n, [(r*scale, d*scale) for r, d in
           [(95, 0), (105, 10), (105, 22), (85, 35), (50, 43), (42, 55)]], brass)
    for sign in (-1, 1):
        # A smooth quadratic in the vertical plane of the wall. Both arms
        # leave the rosette, bow down then rise to the globe's brass collar.
        controls = np.array([P(40, -10, 0), P(235, -160, sign*220), P(270, 85, sign*270)])
        path = [(1-t)**2*controls[0] + 2*(1-t)*t*controls[1] + t*t*controls[2]
                for t in np.linspace(0, 1, 17)]
        plane_normal = np.cross(controls[1]-controls[0], controls[2]-controls[0])
        plane_normal /= np.linalg.norm(plane_normal)
        _arm(faces, path, 14*scale, plane_normal, brass)
        foot = P(270, 80, sign*270)
        _lathe(faces, foot, up, [(r*scale, d*scale) for r, d in
               [(24, 0), (44, 12), (58, 28), (58, 38), (43, 46)]], brass)
        # The lower neck sits inside the cup; the shell closes at both poles.
        centre = P(270, 80+38+110, sign*270)
        _lathe(faces, centre, up, [(110*scale*math.sin(t), -110*scale*math.cos(t))
               if i not in (0, 12) else (0, (-110 if i == 0 else 110)*scale)
               for i, t in enumerate(np.linspace(0, math.pi, 13))], opal, segments=24)
    _emit(mesh, faces)
