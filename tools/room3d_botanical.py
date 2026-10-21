"""Closed foliage for authored room plants; material detail comes from the library.

Sword plants stand directly in soil. Ivy follows measured wall/ceiling paths;
its leaves have a lobed outline, thickness and a central ridge on both sides.
Coordinates use the room's negative-up Y axis.
"""
import math

import numpy as np

from room3d_furniture import _blade
from room3d_pipe import emit_swept_pipe


def _positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be finite and positive')
    return float(value)


def sword_plant(mesh, o, floor, use):
    """A soil-rooted rosette of curved, closed lance leaves, without a pot.

    `at` is X/Z, `base` the soil height; `height`, `spread`, `width`, `leaves`
    and `turn` describe the individual clump. No flat crown or billboard.
    """
    at = np.asarray(o['at'], float)
    if at.shape != (2,) or not np.isfinite(at).all():
        raise ValueError('sword plant at needs two finite coordinates')
    base = float(o.get('base', floor))
    if not math.isfinite(base):
        raise ValueError('sword plant base must be finite')
    height = _positive(o.get('height', 1900), 'height')
    spread = _positive(o.get('spread', 500), 'spread')
    width = _positive(o.get('width', 100), 'width')
    thick = _positive(o.get('thickness', 12), 'thickness')
    count = o.get('leaves', 7)
    if isinstance(count, bool) or not isinstance(count, int) or not 3 <= count <= 24:
        raise ValueError('sword plant leaves must be an integer in 3..24')
    turn = math.radians(float(o.get('turn', 0)))
    if not math.isfinite(turn):
        raise ValueError('sword plant turn must be finite')
    materials = [use(o.get('material', 'leaves'))]
    if o.get('alternate_material'):
        materials.append(use(o['alternate_material']))
    for i in range(count):
        a = turn + i * math.pi * (3 - math.sqrt(5))
        radial = np.array([math.cos(a), 0., math.sin(a)])
        side = np.array([-math.sin(a), 0., math.cos(a)])
        origin = np.array([at[0], base, at[1]]) + radial * 28
        h = height * (0.72 + 0.28 * ((i * (count - 1)) % count) / max(1, count - 1))
        reach = spread * (0.45 + 0.55 * ((i * 3 + 1) % count) / max(1, count - 1))
        rib = [origin + radial * reach * t * t + np.array([0., -h * t, 0.])
               for t in (0., .2, .45, .7, .9, 1.)]
        widths = np.array([.22, .75, 1., .72, .3, 0.]) * width
        _blade(mesh, rib, widths, side, materials[i % len(materials)], thick=thick, normal=radial)


def _ivy_leaf(mesh, root, along, side, normal, length, width, material, thickness):
    # Keep the vein pattern attached to the leaf as it turns from a wall onto
    # a ceiling. Mesh.emit honours this continuous frame across every face.
    # Geometry-only audit surfaces have no palette or UV stream.
    spec = getattr(mesh, 'materials', {}).get(material)
    if spec is None:
        return _ivy_leaf_geometry(mesh, root, along, side, normal, length, width, material, thickness)
    had_frame, previous = 'leaf' in spec, spec.get('leaf')
    spec['leaf'] = (root - side * width, side, along, width * 2, length)
    try:
        _ivy_leaf_geometry(mesh, root, along, side, normal, length, width, material, thickness)
    finally:
        if had_frame:
            spec['leaf'] = previous
        else:
            spec.pop('leaf', None)


def _ivy_leaf_geometry(mesh, root, along, side, normal, length, width, material, thickness):
    # Star-shaped ivy outline: a fan from the interior ridge triangulates the
    # concave sinuses without overlapping triangles across the leaf boundary.
    outline = [(0., 0.), (-.65, .08), (-1., .36), (-.45, .37),
               (-.6, .72), (-.22, .60), (0., 1.), (.22, .60),
               (.6, .72), (.45, .37), (1., .36), (.65, .08)]
    edge = [root + side * u * width + along * v * length for u, v in outline]
    centre = root + along * length * .35
    high = centre + normal * thickness * 1.5
    low = centre - normal * thickness * .5
    for a, b in zip(edge, edge[1:] + edge[:1]):
        aa, bb = a + normal * thickness * .5, b + normal * thickness * .5
        ab, bc = a - normal * thickness * .5, b - normal * thickness * .5
        inside = (a + b + centre) / 3
        mesh.poly_away([high, aa, bb], material, inside)
        mesh.poly_away([low, bc, ab], material, inside)
        mesh.poly_away([aa, ab, bc, bb], material, inside)


def ivy_trail(mesh, o, floor, use):
    """A closed vine and alternating ivy leaves along an authored XYZ path.

    `normal` points away from the supporting wall or ceiling. `spacing` and
    `leaf_length` control density independently, so the vine remains visible.
    Each leaf uses a complete local texture frame; the vine keeps its existing
    material mapping. Leaf frames follow storey translation and orientation.
    """
    points = np.asarray(o['points'], float)
    if points.ndim != 2 or points.shape[1:] != (3,) or len(points) < 2 or not np.isfinite(points).all():
        raise ValueError('ivy needs at least two finite XYZ points')
    normal = np.asarray(o.get('normal', [1., 0., 0.]), float)
    if normal.shape != (3,) or not np.isfinite(normal).all() or np.linalg.norm(normal) < 1e-6:
        raise ValueError('ivy normal needs a finite nonzero vector')
    normal /= np.linalg.norm(normal)
    spacing = _positive(o.get('spacing', 180), 'spacing')
    length = _positive(o.get('leaf_length', 180), 'leaf_length')
    width = _positive(o.get('leaf_width', length * .55), 'leaf_width')
    radius = _positive(o.get('radius', 12), 'radius')
    thickness = _positive(o.get('thickness', 8), 'thickness')
    distances = np.linalg.norm(np.diff(points, axis=0), axis=1)
    if (distances < 2).any():
        raise ValueError('ivy consecutive points must be at least two units apart')
    mat = use(o.get('material', 'leaves'))
    stem = use(o.get('stem_material', o.get('material', 'leaves')))
    emit_swept_pipe(mesh, dict(**{'from': points[0].tolist(), 'via': points[1:-1].tolist(), 'to': points[-1].tolist()}, radius=radius, segments=16), stem)
    cumulative = np.r_[0., np.cumsum(distances)]
    for i, distance in enumerate(np.arange(spacing * .4, cumulative[-1], spacing)):
        segment = min(int(np.searchsorted(cumulative, distance, side='right')) - 1, len(distances) - 1)
        tangent = (points[segment + 1] - points[segment]) / distances[segment]
        tangent -= normal * np.dot(tangent, normal)
        if np.linalg.norm(tangent) < 1e-6:
            raise ValueError('ivy path must run along its support, not through it')
        tangent /= np.linalg.norm(tangent)
        side = np.cross(tangent, normal)
        direction = tangent * .45 + side * (.89 if i % 2 else -.89)
        direction /= np.linalg.norm(direction)
        root = points[segment] + (points[segment + 1] - points[segment]) * ((distance - cumulative[segment]) / distances[segment])
        scale = (.82, 1., .91)[i % 3]
        _ivy_leaf(mesh, root, direction, np.cross(direction, normal), normal,
                  length * scale, width * scale, mat, thickness)
