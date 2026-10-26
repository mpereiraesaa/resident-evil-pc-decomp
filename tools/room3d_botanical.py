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


def _ivy_leaf(mesh, root, along, side, normal, length, width, material, thickness, shape='lobed'):
    # Keep the vein pattern attached to the leaf as it turns from a wall onto
    # a ceiling. Mesh.emit honours this continuous frame across every face.
    # Geometry-only audit surfaces have no palette or UV stream.
    spec = getattr(mesh, 'materials', {}).get(material)
    if spec is None:
        return _ivy_leaf_geometry(mesh, root, along, side, normal, length, width, material, thickness, shape)
    had_frame, previous = 'leaf' in spec, spec.get('leaf')
    spec['leaf'] = (root - side * width, side, along, width * 2, length)
    try:
        _ivy_leaf_geometry(mesh, root, along, side, normal, length, width, material, thickness, shape)
    finally:
        if had_frame:
            spec['leaf'] = previous
        else:
            spec.pop('leaf', None)


def _ivy_leaf_geometry(mesh, root, along, side, normal, length, width, material, thickness, shape='lobed'):
    # Star-shaped ivy outline: a fan from the interior ridge triangulates the
    # concave sinuses without overlapping triangles across the leaf boundary.
    outline = [(0., 0.), (-.65, .08), (-1., .36), (-.45, .37),
               (-.6, .72), (-.22, .60), (0., 1.), (.22, .60),
               (.6, .72), (.45, .37), (1., .36), (.65, .08)]
    if shape == 'ovate':
        # Pointed oval leaves seen in the greenhouse art. Closed geometry,
        # rather than a cutout, keeps the edge and reverse side visible.
        outline = [(0., 0.), (-.4, .10), (-.85, .34), (-1., .50),
                   (-.65, .78), (0., 1.), (.65, .78), (1., .50),
                   (.85, .34), (.4, .10)]
    elif shape != 'lobed':
        raise ValueError('ivy leaf_shape must be lobed or ovate')
    edge = [root + side * u * width + along * v * length for u, v in outline]
    centre = root + along * length * (.48 if shape == 'ovate' else .35)
    high = centre + normal * thickness * 1.5
    low = centre - normal * thickness * .5
    for a, b in zip(edge, edge[1:] + edge[:1]):
        if shape == 'ovate':
            # A thin living leaf tapers to its perimeter. The two ridged
            # surfaces share that closed edge; a separate rectangular rim
            # costs twice the faces without changing the outline or UVs.
            inside = (a + b + centre) / 3
            mesh.poly_away([high, a, b], material, inside)
            mesh.poly_away([low, b, a], material, inside)
            continue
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
    if 'offsets' in o:
        offsets = np.asarray(o['offsets'], float)
        if offsets.ndim != 2 or offsets.shape[1] != 3 or not np.isfinite(offsets).all():
            raise ValueError('ivy offsets need finite XYZ triples')
        for offset in offsets:
            strand = dict(o)
            strand.pop('offsets')
            strand['points'] = (points + offset).tolist()
            ivy_trail(mesh, strand, floor, use)
        return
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
    shape = o.get('leaf_shape', 'lobed')
    if shape not in ('lobed', 'ovate'):
        raise ValueError('ivy leaf_shape must be lobed or ovate')
    irregularity = float(o.get('leaf_irregularity', 0))
    if not np.isfinite(irregularity) or not 0 <= irregularity <= 1:
        raise ValueError('ivy leaf_irregularity must be finite and between 0 and 1')
    distances = np.linalg.norm(np.diff(points, axis=0), axis=1)
    if (distances < 2).any():
        raise ValueError('ivy consecutive points must be at least two units apart')
    mat = use(o.get('material', 'leaves'))
    stem = use(o.get('stem_material', o.get('material', 'leaves')))
    emit_swept_pipe(mesh, dict(**{'from': points[0].tolist(), 'via': points[1:-1].tolist(), 'to': points[-1].tolist()}, radius=radius, segments=16), stem)
    cumulative = np.r_[0., np.cumsum(distances)]
    for i, distance in enumerate(np.arange(spacing * .4, cumulative[-1], spacing)):
        # Do not seed from Y: the same vine translated to another storey
        # must retain exactly the same leaves and whole-leaf UV frames.
        phase = i * 2.3999632297 + points[0, 0] * .0017 + points[0, 2] * .0023
        if irregularity:
            distance = np.clip(distance + spacing * irregularity * .25 * np.sin(phase * 1.7),
                               .0001, cumulative[-1] - .0001)
        segment = min(int(np.searchsorted(cumulative, distance, side='right')) - 1, len(distances) - 1)
        tangent = (points[segment + 1] - points[segment]) / distances[segment]
        tangent -= normal * np.dot(tangent, normal)
        if np.linalg.norm(tangent) < 1e-6:
            raise ValueError('ivy path must run along its support, not through it')
        tangent /= np.linalg.norm(tangent)
        side = np.cross(tangent, normal)
        direction = tangent * .45 + side * (.89 if i % 2 else -.89)
        direction /= np.linalg.norm(direction)
        leaf_normal = normal
        if irregularity:
            angle = np.deg2rad(63 + 23 * irregularity * np.sin(phase))
            planar = tangent * np.cos(angle) + side * np.sin(angle) * (1 if i % 2 else -1)
            # Tilt away from the support; never bend a leaf into its wall.
            bend = irregularity * (.1 + .08 * np.cos(phase))
            direction = planar * np.cos(bend) + normal * np.sin(bend)
            leaf_normal = normal * np.cos(bend) - planar * np.sin(bend)
        root = points[segment] + (points[segment + 1] - points[segment]) * ((distance - cumulative[segment]) / distances[segment])
        scale = (.82, 1., .91)[i % 3]
        if irregularity:
            scale = .82 + .36 * (.5 + .5 * np.sin(phase * 1.31))
        _ivy_leaf(mesh, root, direction, np.cross(direction, leaf_normal), leaf_normal,
                  length * scale, width * scale, mat, thickness, shape)


def planting(mesh, o, floor, use):
    """A bed or planter densely planted with sword-plant clumps (ROOM3000's
    garden beds): clumps on a jittered grid `spacing` apart inside `box`
    [x0, z0, x1, z1] (kept `margin` in from its rim), rooted at `base`, each
    `height` tall and `spread` across within `vary` of those, turned at
    random. Seeded by the box, so it builds the same every time."""
    box = np.asarray(o['box'], float)
    if box.shape != (4,) or not np.isfinite(box).all() or box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError('planting box needs [x0, z0, x1, z1] with x1 > x0 and z1 > z0')
    spacing = _positive(o.get('spacing', 520), 'spacing')
    margin = float(o.get('margin', 120))
    vary = float(o.get('vary', 0.25))
    if not 0 <= vary < 1:
        raise ValueError('planting vary must be in [0, 1)')
    height = _positive(o.get('height', 700), 'height')
    spread = _positive(o.get('spread', 380), 'spread')
    x0, z0, x1, z1 = box[0] + margin, box[1] + margin, box[2] - margin, box[3] - margin
    if x1 <= x0 or z1 <= z0:
        raise ValueError('planting margin leaves no room in its box')
    rng = np.random.default_rng(int(abs(box[0] * 7 + box[1] * 13 + box[2] * 17 + box[3] * 19)) % 2**32)
    nx, nz = max(1, round((x1 - x0) / spacing)), max(1, round((z1 - z0) / spacing))
    clump = {k: o[k] for k in ('material', 'alternate_material', 'width', 'thickness', 'leaves', 'base') if k in o}
    for i in range(nx):
        for j in range(nz):
            x = x0 + (i + 0.5 + rng.uniform(-0.35, 0.35)) * (x1 - x0) / nx
            z = z0 + (j + 0.5 + rng.uniform(-0.35, 0.35)) * (z1 - z0) / nz
            k = 1 + rng.uniform(-vary, vary)
            sword_plant(mesh, dict(clump, at=[x, z], height=height * k, spread=spread * k,
                                   turn=float(rng.uniform(0, 360))), floor, use)


def potted_sapling(mesh, o, floor, use):
    """A sparse potted sapling with visible stems and separate oval leaves."""
    x, z = map(float, o['at'])
    base = float(o.get('base', floor))
    pot_radius = _positive(o.get('pot_radius', 300), 'pot_radius')
    pot_height = _positive(o.get('pot_height', 550), 'pot_height')
    height = _positive(o.get('height', 2400), 'height')
    spread = _positive(o.get('spread', 650), 'spread')
    spread_z = _positive(o.get('spread_z', spread), 'spread_z')
    leaf_scale = _positive(o.get('leaf_scale', 1), 'leaf_scale')
    leaf_upright = float(o.get('leaf_upright', 0))
    if not math.isfinite(leaf_upright) or not 0 <= leaf_upright <= 1:
        raise ValueError('sapling leaf_upright must be finite and between 0 and 1')
    leaf_count = o.get('leaf_count', 15)
    if isinstance(leaf_count, bool) or not isinstance(leaf_count, int) or not 1 <= leaf_count <= 80:
        raise ValueError('sapling leaf_count must be an integer from 1 to 80')
    pot = use(o.get('pot', 'rust'))
    bark = use(o.get('bark', 'wood'))
    leaf = use(o.get('material', 'leaves'))
    mesh.cylinder(x, z, pot_radius, base - pot_height, base, pot, segments=12)
    root = np.array([x, base - pot_height, z], float)
    rng = np.random.default_rng(int(abs(x * 7 + z * 13)) % 2**32)
    # Three thin stems begin in the pot and diverge like the source silhouette.
    for i, (dx, dz, tall) in enumerate(((-.70, -.34, .94), (.56, -.14, 1.),
                                        (.16, .66, .75))):
        a = root + np.array([(i - 1) * 35., 0., (i % 2) * 28.])
        mid = root + np.array([dx * spread * .35, -height * tall * .48,
                               dz * spread_z * .35])
        tip = root + np.array([dx * spread, -height * tall, dz * spread_z])
        _tapered(mesh, a, mid, 25, 14, bark, segments=7)
        _tapered(mesh, mid, tip, 14, 5, bark, segments=7)
        for j in range(leaf_count):
            t = .37 + .59 * (j + .35) / leaf_count
            stem = (a * (1 - t / .5) + mid * (t / .5)) if t <= .5 else (
                mid * (1 - (t - .5) / .5) + tip * ((t - .5) / .5))
            angle = (j * 2.39996 + i * 1.4) + rng.uniform(-.16, .16)
            direction = np.array([math.cos(angle), -.45 + rng.uniform(-.25, .2),
                                  math.sin(angle)])
            direction /= np.linalg.norm(direction)
            twig_tip = stem + direction * rng.uniform(110, 190)
            _tapered(mesh, stem, twig_tip, 5, 2, bark, segments=5)
            direction[1] *= .45
            direction /= np.linalg.norm(direction)
            side = np.cross(direction, [0., 1., 0.])
            side /= np.linalg.norm(side)
            if leaf_upright:
                side = side * (1 - leaf_upright) + np.array([0., 1., 0.]) * leaf_upright
                side -= np.dot(side, direction) * direction
                side /= np.linalg.norm(side)
            length = rng.uniform(140, 210) * leaf_scale
            rib = [twig_tip + direction * length * u for u in (0., .18, .48, .75, 1.)]
            width = rng.uniform(38, 58) * leaf_scale
            _blade(mesh, rib, (0., width * .65, width, width * .65, 0.), side,
                   leaf, thick=5., normal=np.cross(side, direction))


def tree(mesh, o, floor, use):
    """A garden tree (ROOM3000's planters): a smooth trunk from `at` [x, z]
    on `base`, leaning toward `lean` [dx, dz] by `tilt` degrees and tapering
    from `radius` to a third of it over `height`, three branches forking
    from its upper third, and a crown of lobed leaves (`leaves` of them,
    `leaf_length` long) in clusters of eight, each on a twig from the
    nearest limb end out to the ellipsoid `crown` [across, tall] round the
    trunk's top. Closed parts; seeded by its position."""
    at = np.asarray(o['at'], float)
    if at.shape != (2,) or not np.isfinite(at).all():
        raise ValueError('tree at needs two finite coordinates')
    base = float(o.get('base', floor))
    height = _positive(o.get('height', 4000), 'height')
    radius = _positive(o.get('radius', 120), 'radius')
    lean = np.asarray(o.get('lean', [1., 0.]), float)
    if lean.shape != (2,) or np.linalg.norm(lean) < 1e-6:
        raise ValueError('tree lean needs a nonzero [dx, dz]')
    lean /= np.linalg.norm(lean)
    tilt = math.radians(float(o.get('tilt', 20)))
    across, tall = (_positive(v, 'crown') for v in o.get('crown', [2400, 1800]))
    count = o.get('leaves', 260)
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError('tree leaves must be a positive integer')
    length = _positive(o.get('leaf_length', 150), 'leaf_length')
    bark, leaf = use(o.get('bark', 'bark')), use(o.get('material', 'leaves'))
    rng = np.random.default_rng(int(abs(at[0] * 7 + at[1] * 13)) % 2**32)
    axis = np.array([lean[0] * math.sin(tilt), -math.cos(tilt), lean[1] * math.sin(tilt)])
    root = np.array([at[0], base, at[1]])
    steps = 6
    pts = [root + axis * height * k / steps + np.array([1., 0., 0.]) * 30 * math.sin(k) for k in range(steps + 1)]
    for k in range(steps):
        r0 = radius * (1 - 0.66 * k / steps)
        r1 = radius * (1 - 0.66 * (k + 1) / steps)
        _tapered(mesh, pts[k], pts[k + 1], r0, r1, bark)
    top = pts[-1]
    tips = []
    for b in range(3):
        a = rng.uniform(0, 2 * math.pi)
        out = np.array([math.cos(a), 0., math.sin(a)])
        start = root + axis * height * rng.uniform(0.62, 0.85)
        tip = start + out * across * 0.32 + np.array([0., -tall * 0.45, 0.]) + axis * 200
        _tapered(mesh, start, tip, radius * 0.38, radius * 0.14, bark)
        tips.append(tip)
    centre = top + np.array([0., -tall * 0.15, 0.])
    holders = [top] + tips
    clusters = max(1, count // 8)
    for c in range(clusters):
        # a twig from the nearest limb end out to a point on the crown's shell,
        # its leaves fanned round the twig's end (so none hangs in the air)
        d = rng.normal(size=3)
        d /= np.linalg.norm(d)
        end = centre + np.array([d[0] * across / 2, d[1] * tall / 2, d[2] * across / 2]) * rng.uniform(0.75, 1.0)
        start = min(holders, key=lambda h: np.linalg.norm(h - end))
        if np.linalg.norm(end - start) > 1:
            _tapered(mesh, start, end, radius * 0.12, radius * 0.06, bark, segments=6)
        for i in range(count // clusters):
            out = d + rng.normal(size=3) * 0.6
            out /= np.linalg.norm(out)
            normal = out * np.array([1., 1.6, 1.]) + np.array([0., -0.6, 0.])
            normal /= np.linalg.norm(normal)
            along = out - normal * (out @ normal)
            if np.linalg.norm(along) < 1e-6:
                continue
            along /= np.linalg.norm(along)
            side = np.cross(along, normal)
            k = rng.uniform(0.8, 1.2)
            _ivy_leaf(mesh, end + out * 15, along, side, normal, length * k, length * 0.8 * k, leaf, 6.0)


def _tapered(mesh, a, b, r0, r1, material, segments=10):
    """A closed tapered round limb from a (radius r0) to b (radius r1)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    axis = b - a
    axis /= np.linalg.norm(axis)
    u = np.cross(axis, [0., 0., 1.] if abs(axis[2]) < 0.9 else [1., 0., 0.])
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    ring = lambda c, r: [c + (u * math.cos(t) + v * math.sin(t)) * r   # noqa: E731
                         for t in np.linspace(0, 2 * math.pi, segments, endpoint=False)]
    lo, hi = ring(a, r0), ring(b, r1)
    mid = (a + b) / 2
    for i in range(segments):
        j = (i + 1) % segments
        mesh.poly_away([lo[i], lo[j], hi[j], hi[i]], material, mid)
    mesh.poly_away(lo[::-1], material, mid)
    mesh.poly_away(hi, material, mid)
