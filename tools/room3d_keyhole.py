"""A closed escutcheon around a real keyhole opening, in a wall plane."""
import math

import numpy as np


def _number(value, name):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value)):
        raise ValueError(f'keyhole_plate {name} must be finite')
    return float(value)


def emit_keyhole_plate(mesh, spec, material, well_material=None):
    """`at` is XZ and `y` the centre of the front face. Dimensions are local
    wall units: positive Y down, with the stem below its circular head.
    The optional well is a separately closed, recessed box behind the opening.
    """
    normals = {'south': (0, 0, 1), 'north': (0, 0, -1),
               'west': (1, 0, 0), 'east': (-1, 0, 0)}
    wall = spec.get('wall', 'south')
    if not isinstance(wall, str) or wall not in normals:
        raise ValueError('keyhole_plate wall must be south, north, west or east')
    outline = spec.get('outline', 'ellipse')
    if not isinstance(outline, str) or outline not in ('ellipse', 'rectangle'):
        raise ValueError('keyhole_plate outline must be ellipse or rectangle')
    at, radii = spec.get('at'), spec.get('radii')
    if any(not isinstance(v, (list, tuple)) or len(v) != 2 for v in (at, radii)):
        raise ValueError('keyhole_plate needs two at coordinates and two radii')
    x, z = [_number(v, 'at') for v in at]
    y = _number(spec.get('y'), 'y')
    rx, ry = [_number(v, 'radii') for v in radii]
    thick = _number(spec.get('thickness'), 'thickness')
    radius = _number(spec.get('hole_radius'), 'hole_radius')
    hy = _number(spec.get('hole_y'), 'hole_y')
    half = _number(spec.get('stem_half_width'), 'stem_half_width')
    bottom = _number(spec.get('stem_bottom'), 'stem_bottom')
    n = spec.get('segments', 64)
    if isinstance(n, bool) or not isinstance(n, int) or not 32 <= n <= 256:
        raise ValueError('keyhole_plate segments must be an integer from32 to256')
    if min(rx, ry, thick, radius, half) <= 0 or half >= radius or bottom <= hy + radius:
        raise ValueError('keyhole_plate needs positive dimensions and a narrow stem below the round head')
    # Keep the head and stem's bounding rectangle inside the solid rim.
    bound_y = max(abs(hy - radius), abs(bottom))
    fits = ((radius / rx)**2 + (bound_y / ry)**2 < 1 if outline == 'ellipse'
            else radius < rx and bound_y < ry)
    if not fits:
        raise ValueError('keyhole_plate opening must leave metal around its bounding rectangle')
    well_keys = ('well_depth', 'well_thickness')
    if well_material is None and (any(k in spec for k in well_keys) or 'well_material' in spec):
        raise ValueError('keyhole_plate well controls need a nonempty well_material')
    if well_material is not None:
        if not isinstance(well_material, str) or not well_material:
            raise ValueError('keyhole_plate well_material must be nonempty')
        depth = _number(spec.get('well_depth', thick / 2), 'well_depth')
        well_thick = _number(spec.get('well_thickness', 1), 'well_thickness')
        if min(depth, well_thick) <= 0:
            raise ValueError('keyhole_plate well depth and thickness must be positive')

    normal = np.asarray(normals[wall], float)
    eu, ev = np.array([normal[2], 0, -normal[0]]), np.array([0, 1, 0])
    phase = np.asarray(mesh.phase, float)
    reference = np.array([x, y, z]) + phase

    def point(u, v, d):
        p = reference + eu*u + ev*v + normal*d
        # Round in the base room, so storey shifts preserve every small edge.
        return tuple(float(f'{a:.3f}') - b for a, b in zip(p, phase))

    angles = [math.tau*i/n for i in range(n)]
    if outline == 'rectangle':
        # A uniform ring rarely hits the exact corners. Include those rays
        # explicitly so the outer edge is rectangular, without chamfers.
        corners = [math.atan2(v - hy, u) % math.tau
                   for u in (-rx, rx) for v in (-ry, ry)]
        angles = sorted(corners + [a for a in angles if all(
            abs((a - c + math.pi) % math.tau - math.pi) > 1e-10 for c in corners)])
    outer, inner = [], []
    for angle in angles:
        dx, dy = math.cos(angle), math.sin(angle)
        if outline == 'ellipse':
            a = (dx/rx)**2 + (dy/ry)**2
            b, c = 2*hy*dy/(ry*ry), (hy/ry)**2 - 1
            distance = (-b + math.sqrt(b*b - 4*a*c))/(2*a)
        else:
            tx = rx/abs(dx) if abs(dx) > 1e-12 else math.inf
            ty = ((ry - hy)/dy if dy > 1e-12 else
                  (-ry - hy)/dy if dy < -1e-12 else math.inf)
            distance = min(tx, ty)
        outer.append((distance*dx, hy + distance*dy))
        distance = radius
        if dy > 0:
            stem = min(half/abs(dx) if abs(dx) > 1e-12 else math.inf, (bottom-hy)/dy)
            distance = max(distance, stem)
        inner.append((distance*dx, hy + distance*dy))

    faces = []
    for i in range(len(outer)):
        j = (i+1) % len(outer)
        a, b, c, d = [point(*uv, 0) for uv in (outer[i], outer[j], inner[j], inner[i])]
        aa, bb, cc, dd = [point(*uv, -thick) for uv in (outer[i], outer[j], inner[j], inner[i])]
        faces.extend([(material, p) for p in ([a, b, c, d], [aa, dd, cc, bb],
                                             [aa, bb, b, a], [dd, d, c, cc])])
    if well_material is not None:
        u0, u1, v0, v1 = -radius-1, radius+1, hy-radius-1, bottom+1
        front = [point(u, v, -depth) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        back = [point(u, v, -depth-well_thick) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        faces.extend([(well_material, front), (well_material, back[::-1])])
        faces.extend((well_material, [back[i], back[(i+1)%4], front[(i+1)%4], front[i]]) for i in range(4))

    # Validate what the runtime receives before appending any geometry.
    for _, face in faces:
        p = np.asarray(face, np.float32).astype(float)
        if (not np.isfinite(p).all() or len(set(map(tuple, p))) != 4
                or any(np.linalg.norm(np.cross(p[i]-p[0], p[i+1]-p[0])) < 1e-8 for i in (1, 2))):
            raise ValueError('keyhole_plate dimensions collapse after decimal/float32 export')
    previous = mesh._vertex_precision
    mesh._vertex_precision = 3
    try:
        for mat, face in faces:
            mesh.poly(face, mat)
    finally:
        mesh._vertex_precision = previous
