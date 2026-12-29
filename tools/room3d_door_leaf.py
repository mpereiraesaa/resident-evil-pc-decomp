"""Closed door leaves with measured, bevelled panel recesses and picture UVs."""
import math
import numpy as np


def _number(value, name, minimum=2):
    if (isinstance(value, bool) or not isinstance(value, (float, int))
            or not math.isfinite(value) or value < minimum):
        raise ValueError(f'{name} must be finite and at least {minimum} world units')
    return float(value)


def _rect(value):
    if (not isinstance(value, (list, tuple)) or len(value) != 4
            or any(isinstance(v, bool) or not isinstance(v, (float, int))
                   or not math.isfinite(v) for v in value)):
        raise ValueError('leaf_panels rectangles need four finite coordinates')
    a, b, c, d = map(float, value)
    if not (0 <= a < c <= 1 and 0 <= b < d <= 1):
        raise ValueError('leaf_panels rectangles must be ordered within 0..1')
    return np.array([a, b, c, d])


def _panels(raw, lu, lv, thickness):
    if not isinstance(raw, list):
        raise ValueError('leaf_panels must be an array of outer/inner rectangles')
    panels = []
    for p in raw:
        if (not isinstance(p, dict) or not {'outer', 'inner'} <= set(p)
                or set(p) - {'outer', 'inner', 'depth'}):
            raise ValueError('leaf_panels entries need outer, inner and optional depth')
        outer, inner = _rect(p['outer']), _rect(p['inner'])
        depth = _number(p.get('depth', 25), 'leaf_panels depth')
        margins = np.array([inner[0]-outer[0], inner[1]-outer[1],
                            outer[2]-inner[2], outer[3]-inner[3]]) * [lu, lv, lu, lv]
        widths = [(inner[2]-inner[0])*lu, (inner[3]-inner[1])*lv]
        border = outer * [lu, lv, -lu, -lv] + [0, 0, lu, lv]
        # Mesh.emit rounds positions to integer world units. Keep a real
        # stile, field and bevel after that rounding, rather than tiny holes.
        if min(*margins, *widths, *border) < 2:
            raise ValueError('leaf_panels need inner fields, bevels and outer stiles at least 2 units wide')
        if thickness - 2*depth < 2:
            raise ValueError('leaf_thickness must leave at least 2 units between front/back panel fields')
        for previous in panels:
            o = previous['outer']
            if (max(o[0], outer[0]) <= min(o[2], outer[2])
                    and max(o[1], outer[1]) <= min(o[3], outer[3])):
                raise ValueError('leaf_panels must not overlap or touch')
        panels.append(dict(outer=outer, inner=inner, depth=depth, margin=float(min(margins))))
    return panels


def emit_closed_leaf(mesh, origin, eu, ev, lu, lv, material, panels, thickness=80):
    """One solid leaf. Rectangles use normalized top-left picture coordinates.

    Each panel has its outer moulding edge, inner field edge and recess depth.
    Both sides have the relief; closed perimeter faces sample the matching
    stile/rail across their thickness, with non-degenerate UVs.
    """
    lu, lv = _number(lu, 'leaf width'), _number(lv, 'leaf height')
    thickness = _number(thickness, 'leaf_thickness')
    if thickness >= min(lu, lv):
        raise ValueError('leaf_thickness must be smaller than the leaf width and height')
    axes = [np.asarray(p, float) for p in (origin, eu, ev)]
    if any(p.shape != (3,) or not np.isfinite(p).all() for p in axes):
        raise ValueError('closed leaf frame needs three finite 3D vectors')
    origin, eu, ev = axes
    if (abs(np.linalg.norm(eu)-1) > 1e-6 or abs(np.linalg.norm(ev)-1) > 1e-6
            or abs(np.dot(eu, ev)) > 1e-6):
        raise ValueError('closed leaf frame axes must be orthonormal')
    normal = np.cross(eu, ev)
    panels = _panels(panels, lu, lv, thickness)
    cuts_u = sorted({0., 1., *(p['outer'][k] for p in panels for k in (0, 2))})
    cuts_v = sorted({0., 1., *(p['outer'][k] for p in panels for k in (1, 3))})
    for cuts, scale in ((cuts_u, lu), (cuts_v, lv)):
        if any((b-a)*scale < 2 for a, b in zip(cuts, cuts[1:])):
            raise ValueError('leaf_panels boundaries must be at least 2 world units apart')

    # Compute and round in the base room's frame. Adding a storey first can
    # put a half-unit bevel vertex on the opposite side of a rounding tie.
    phase = np.asarray(mesh.phase, float)
    reference = origin + phase

    def point(u, v, depth):
        p = reference + eu*(lu*u) + ev*(lv*(1-v)) + normal*depth
        return tuple(float(f'{x:.0f}')-shift for x, shift in zip(p, phase))

    def uv_of(p):
        relative = np.asarray(p)-origin
        return np.clip([np.dot(relative, eu)/lu, np.dot(relative, ev)/lv], 0, 1)

    def emit(points, want, cap=None):
        cleaned = []
        for p in points:
            if not cleaned or p != cleaned[-1]:
                cleaned.append(p)
        if len(cleaned) > 1 and cleaned[0] == cleaned[-1]:
            cleaned.pop()
        if len(cleaned) < 3:
            return
        p0 = np.array(cleaned[0])
        area = sum((np.cross(np.array(cleaned[i])-p0, np.array(cleaned[i+1])-p0)
                    for i in range(1, len(cleaned)-1)), np.zeros(3))
        length = np.linalg.norm(area)
        if length < 1e-8:
            return
        if np.dot(area, want) < 0:
            cleaned.reverse()
            area = -area
        uvs = []
        for p in cleaned:
            u, v = uv_of(p)
            if cap:
                axis, side = cap
                depth = np.clip(np.dot(origin-np.asarray(p), normal), 0, thickness)
                if axis == 'u':
                    u = side + (1 if side == 0 else -1)*depth/lu
                else:
                    v = (1-side) + (-1 if side == 0 else 1)*depth/lv
            uvs.append((float(u), float(v)))
        mesh.emit(cleaned, uvs, material, area/length)

    def perimeter(rect, outer):
        x0, y0, x1, y1 = outer
        a, b, c, d = rect
        us = sorted({x0, x1, *(u for u in cuts_u if x0 < u < x1)})
        vs = sorted({y0, y1, *(v for v in cuts_v if y0 < v < y1)})
        ring = ([(u, y0) for u in us[:-1]] + [(x1, v) for v in vs[:-1]]
                + [(u, y1) for u in us[::-1][:-1]] + [(x0, v) for v in vs[::-1][:-1]])
        return [(a+(u-x0)/(x1-x0)*(c-a), b+(v-y0)/(y1-y0)*(d-b)) for u, v in ring]

    # Explicit picture UVs must survive Mesh.emit's optional box/leaf mapping.
    # Keep static_light: it still controls the material's vertex lighting.
    spec = mesh.materials[material]
    saved = {k: (k in spec, spec.pop(k, None)) for k in ('leaf', 'tile')}
    try:
        for front, plane in ((1, 0), (-1, -thickness)):
            for u0, u1 in zip(cuts_u, cuts_u[1:]):
                for v0, v1 in zip(cuts_v, cuts_v[1:]):
                    u, v = (u0+u1)/2, (v0+v1)/2
                    if any(p['outer'][0] < u < p['outer'][2]
                           and p['outer'][1] < v < p['outer'][3] for p in panels):
                        continue
                    emit([point(u0,v0,plane), point(u1,v0,plane),
                          point(u1,v1,plane), point(u0,v1,plane)], normal*front)
            for p in panels:
                rings, last_t, last_d = [], 0., 0.
                profile = [(0., 0.)]
                for t, fraction in ((.2, .16), (.55, .72)):
                    if (min(p['margin']*(t-last_t), p['margin']*(1-t),
                            p['depth']*(fraction-last_d), p['depth']*(1-fraction)) >= 2):
                        profile.append((t, fraction))
                        last_t, last_d = t, fraction
                for t, fraction in profile + [(1., 1.)]:
                    rect = p['outer']*(1-t) + p['inner']*t
                    depth = plane - front*p['depth']*fraction
                    rings.append([point(u,v,depth) for u,v in perimeter(rect,p['outer'])])
                for a, b in zip(rings, rings[1:]):
                    for j in range(len(a)):
                        k = (j+1) % len(a)
                        emit([a[j], a[k], b[k], b[j]], normal*front)
                inner = p['inner']
                centre = point((inner[0]+inner[2])/2, (inner[1]+inner[3])/2,
                               plane-front*p['depth'])
                for j, a in enumerate(rings[-1]):
                    emit([centre, a, rings[-1][(j+1)%len(rings[-1])]], normal*front)
        for u, want in ((0, -eu), (1, eu)):
            for a, b in zip(cuts_v, cuts_v[1:]):
                emit([point(u,a,0), point(u,b,0), point(u,b,-thickness),
                      point(u,a,-thickness)], want, ('u',u))
        for v, want in ((0, ev), (1, -ev)):
            for a, b in zip(cuts_u, cuts_u[1:]):
                emit([point(a,v,0), point(b,v,0), point(b,v,-thickness),
                      point(a,v,-thickness)], want, ('v',v))
    finally:
        for key, (present, value) in saved.items():
            if present:
                spec[key] = value
