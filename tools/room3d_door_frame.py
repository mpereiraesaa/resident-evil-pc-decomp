"""Closed, mitered three-sided door trim, optionally following a measured profile."""
import math

import numpy as np


def emit_profiled_frame(mesh, side, line, a, b, bottom, top, width, head, depth,
                        profile, jamb_material, head_material):
    """Profile pairs are [distance outward / width, projection / depth].

    The same section runs up both jambs and across the head, with mitered
    corners. The back lies on the wall; both foot ends and all reveals are
    closed. Strictly increasing offsets allow bevels and grooves without
    overlapping bands or zero-width steps.
    """
    def number(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError('door frame_profile needs finite numeric dimensions')
        return float(v)

    if side not in ('south', 'north', 'west', 'east'):
        raise ValueError('door frame_profile needs a cardinal wall')
    line, a, b, bottom, top, width, head, depth = map(number,
        (line, a, b, bottom, top, width, head, depth))
    if b <= a or bottom <= top or min(width, head, depth) <= 0:
        raise ValueError('door frame_profile needs positive trim and opening dimensions')
    if not isinstance(profile, (list, tuple)) or not 2 <= len(profile) <= 64:
        raise ValueError('door frame_profile needs 2..64 offset/depth pairs')
    section = []
    for pair in profile:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError('door frame_profile needs offset/depth pairs')
        u, d = map(number, pair)
        if not 0 <= u <= 1 or not 0 < d <= 1 or (section and u <= section[-1][0]):
            raise ValueError('door frame_profile offsets must increase; depths must be in (0,1]')
        section.append((u, d))
    if section[0][0] != 0 or section[-1][0] != 1:
        raise ValueError('door frame_profile must span offsets 0..1')
    if any(not isinstance(m, str) or not m for m in (jamb_material, head_material)):
        raise ValueError('door frame_profile needs nonempty jamb/head materials')

    along_x = side in ('south', 'north')
    sign = 1 if side in ('south', 'west') else -1
    reverse = side in ('north', 'west')
    phase = np.asarray(mesh.phase, float)

    def point(u, y, d):
        p = np.array((u, y, line + sign*d) if along_x else (line + sign*d, y, u))
        # Match small profile bands in both storeys before decimal rounding.
        return tuple(float(f'{v:.3f}') - ph for v, ph in zip(p + phase, phase))

    def ring(t, d):
        return [point(a-t*width, bottom, d), point(a-t*width, top-t*head, d),
                point(b+t*width, top-t*head, d), point(b+t*width, bottom, d)]

    fronts = [ring(t, d*depth) for t, d in section]
    backs = [ring(t, 0) for t, d in section]
    faces = []
    for f0, f1, b0, b1 in zip(fronts, fronts[1:], backs, backs[1:]):
        # Left jamb, head, right jamb. Shared corner edges are miters, not
        # overlapping boxes. Back bands preserve the exact same edge splits.
        for i, j, material in ((0, 1, jamb_material), (1, 2, head_material), (2, 3, jamb_material)):
            faces.append((material, [f0[i], f1[i], f1[j], f0[j]]))
            faces.append((material, [b0[j], b1[j], b1[i], b0[i]]))
        faces.append((jamb_material, [f0[0], b0[0], b1[0], f1[0]]))
        faces.append((jamb_material, [f0[3], f1[3], b1[3], b0[3]]))
    for front, back, outer in ((fronts[0], backs[0], False), (fronts[-1], backs[-1], True)):
        for i, j, material in ((0, 1, jamb_material), (1, 2, head_material), (2, 3, jamb_material)):
            face = [front[i], front[j], back[j], back[i]]
            faces.append((material, face[::-1] if outer else face))

    # Check the actual precision received by the runtime before any writes.
    for _, face in faces:
        p = np.asarray(face, np.float32).astype(float)
        if (not np.isfinite(p).all() or len(set(map(tuple, p))) != 4
                or any(np.linalg.norm(np.cross(p[i]-p[0], p[i+1]-p[0])) < 1e-8 for i in (1, 2))):
            raise ValueError('door frame_profile collapses after decimal/float32 export')
    previous = mesh._vertex_precision
    mesh._vertex_precision = 3
    try:
        for material, face in faces:
            mesh.poly(face[::-1] if reverse else face, material)
    finally:
        mesh._vertex_precision = previous
