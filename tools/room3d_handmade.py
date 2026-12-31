"""Shared machinery for hand-authored Room3D meshes.

The game's Room3D loader renders OBJ triangles with point sampling, clamped
texture addressing and no lighting, so these helpers cut large surfaces into
tile-aligned cells whose UVs stay inside 0..1 and bake an authored light rig
into vertex colours. Coordinates are RE1 room units with negative Y up.
"""
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

def unit(v):
    length = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / length for c in v)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def splits(start, length, tile, cell):
    """Cell boundaries along one axis: tile multiples plus lighting cells."""
    end = start + length
    marks = {start, end}
    if tile:
        first = math.floor(start / tile) + 1
        marks.update(k * tile for k in range(first, math.ceil(end / tile)))
    ordered = sorted(marks)
    result = [ordered[0]]
    for a, b in zip(ordered, ordered[1:]):
        pieces = max(1, math.ceil((b - a) / cell))
        result.extend(a + (b - a) * i / pieces for i in range(1, pieces + 1))
    return result


class Mesh:
    """OBJ writer for the Room3D loader: quads with UVs and baked vertex colours.

    `materials` maps material name to a spec dict ({"map", "tile", "kd",
    "emissive"}); `illumination(point, normal)` returns the baked colour.
    """

    def __init__(self, name, materials, illumination, header=(), cell=600.0):
        self.materials = materials
        self.illumination = illumination
        self.cell = cell
        self.lines = [*header, f"mtllib {name}.mtl"]
        # Opt-in (reading `vertex_headroom`): static-paint brightness kept
        # unclamped per vertex line, for headroom_gains() to rescale.
        self.headroom = False
        self.raw_light = []    # (line index, material, unclamped brightness)
        self.vertex_count = 0
        self.uv_count = 0
        self.triangles = 0
        self.group = None
        self._vertex_precision = 0
        # Added to positions wherever tiles are phased (cell splits, world
        # UVs): a storey built one floor down (a base reading moved by dy)
        # gets phase (0, -dy, 0), so it is cut and textured exactly as the
        # storey it repeats.
        self.phase = (0.0, 0.0, 0.0)
        # Set by a reading's [relief]: takes the rock faces (room3d_relief.py).
        self.relief = None
        self.floor_material = None
        self.turned = None     # (x, z, angle): what is emitted stands turned about that point

    def set_group(self, group):
        if group != self.group:
            self.lines.append("g " + group if group else "g")
            self.group = group

    rewound = 0

    def emit(self, points, uvs, material, normal, authored_uv=False):
        spec = self.materials[material]
        # The runtime culls shell faces by their winding (the side their
        # cross(e1, e2) points to faces the viewer): keep the winding on the
        # side of the face's intended outward normal, or the modern camera
        # sees through a column, arch or stair from outside.
        gx = gy = gz = 0.0
        for i in range(1, len(points) - 1):
            a = [points[i][k] - points[0][k] for k in range(3)]
            b = [points[i + 1][k] - points[0][k] for k in range(3)]
            gx += a[1] * b[2] - a[2] * b[1]
            gy += a[2] * b[0] - a[0] * b[2]
            gz += a[0] * b[1] - a[1] * b[0]
        if gx * normal[0] + gy * normal[1] + gz * normal[2] < 0:
            points, uvs = list(reversed(points)), list(reversed(uvs))
            Mesh.rewound += 1
        if not authored_uv and spec.get("leaf"):
            # One picture over several faces (an arched window's rectangle and
            # its half disc): UVs from the leaf's frame, not per face.
            o, eu, ev, lu, lv = spec["leaf"]
            uvs = [(sum((p[k] - o[k]) * eu[k] for k in range(3)) / lu,
                    sum((p[k] - o[k]) * ev[k] for k in range(3)) / lv) for p in points]
        elif not authored_uv and spec.get("static_light") is not None and spec.get("tile") and spec.get("sampler") == "linear_wrap":
            # A square of art tiled the way the runtime tiles its squares
            # (room3d_render.tile_uvs): box-mapped on world axes by the face's
            # facing, a mirrored repeat of the tile (the material's 2 * side),
            # sampled with wrapping ("re1_sampler linear_wrap").
            frame = spec.get("box_frame")
            if frame:
                # The same box choice in a rotated frame (a sloped rail): its
                # origin moves with the storey, so no phase. Local positions
                # snap to 1e-6 units: a storey's float noise must not flip a
                # UV's last printed digit.
                o, fx, fy, fz = frame
                facing = [sum(normal[k] * f[k] for k in range(3)) for f in (fx, fy, fz)]
                local = [[round(sum((p[k] - o[k]) * f[k] for k in range(3)), 6) for f in (fx, fy, fz)] for p in points]
                ph = (0.0, 0.0, 0.0)
            else:
                facing, local, ph = normal, points, self.phase
            ax, ay, az = (abs(v) for v in facing)
            if ay >= 0.7071 * math.sqrt(ax * ax + ay * ay + az * az):
                axes = (0, 2, 1.0)
            elif ax > az:
                axes = (2, 1, -1.0)
            else:
                axes = (0, 1, -1.0)
            su, sv = spec["tile"][0], spec["tile"][-1]   # across, up (equal for a square tile)
            uvs = [((p[axes[0]] + ph[axes[0]]) / su, 1.0 - axes[2] * (p[axes[1]] + ph[axes[1]]) / sv) for p in local]
        if self.turned:
            cx, cz, angle = self.turned
            c, s = math.cos(angle), math.sin(angle)
            points = [(cx + (p[0] - cx) * c - (p[2] - cz) * s, p[1], cz + (p[0] - cx) * s + (p[2] - cz) * c) for p in points]
            normal = (normal[0] * c - normal[2] * s, normal[1], normal[0] * s + normal[2] * c)
        if self.relief and self.relief.take(points, uvs, material, normal, self.group, self.floor_material):
            return
        refs = []
        for point, uv in zip(points, uvs):
            if spec.get("emissive"):
                color = (1.0, 1.0, 1.0)
            elif spec.get("static_light") is not None:
                # A tile cut from the art carries the art's colour: the room's
                # light shades it in grey (facing, the lamps' pools), times its
                # brightness.
                lit = self.illumination(point, normal)
                f = spec["static_light"] * (lit[0] + lit[1] + lit[2]) / 3.0
                color = (min(f, 1.0),) * 3
                if self.headroom:
                    self.raw_light.append((len(self.lines), spec.get("tone_of", material), f))
            else:
                color = self.illumination(point, normal)
            self.vertex_count += 1
            self.uv_count += 1
            digits = self._vertex_precision
            self.lines.append((f"v %.{digits}f %.{digits}f %.{digits}f %.3f %.3f %.3f") % (*point, *color))
            self.lines.append("vt %.4f %.4f" % uv)
            refs.append(f"{self.vertex_count}/{self.uv_count}")
        self.lines.append(f"usemtl {material}")
        self.lines.append("f " + " ".join(refs))
        self.triangles += len(points) - 2

    def headroom_gains(self, percentile=95.0, caps=None):
        """Give static-paint shading its range back (opt-in `headroom`).

        The runtime takes vertex colours in 0..1, and a material whose
        brightness lifts its light past 1 clamps flat: every bevel, panel and
        moulding the same shade. Per material, divide its vertices by G (the
        `percentile` of its unclamped brightness, at least 1) and return G, so
        the caller multiplies the material's texture by it: texture x colour
        is unchanged where nothing clamped, and the relief's shading returns.
        `caps` bounds a material's gain (what its texture can take)."""
        by_material = {}
        for _, material, f in self.raw_light:
            by_material.setdefault(material, []).append(f)
        caps = caps or {}
        gains = {m: max(1.0, min(float(np.percentile(v, percentile)), caps.get(m, math.inf)))
                 for m, v in by_material.items()}
        for index, material, f in self.raw_light:
            g = gains[material]
            if g <= 1.0:
                continue
            w = self.lines[index].split()   # its position text kept as written
            c = min(f / g, 1.0)
            self.lines[index] = " ".join(w[:4]) + " %.3f %.3f %.3f" % (c, c, c)
        return {m: g for m, g in gains.items() if g > 1.0}

    def rect(self, origin, eu, ev, lu, lv, material, flip=False):
        """Planar rectangle: origin plus lu along unit eu and lv along unit ev.

        Texture tiles are phased on world coordinates so neighbouring rectangles
        line up; each emitted cell stays inside one tile (clamped sampler).
        """
        eu, ev = unit(eu), unit(ev)
        normal = cross(ev, eu) if flip else cross(eu, ev)
        tile = self.materials[material].get("tile")
        phased = tuple(origin[k] + self.phase[k] for k in range(3))
        su0, sv0 = dot(phased, eu), dot(phased, ev)
        tu, tv = tile if tile else (None, None)
        us = splits(su0, lu, tu, self.cell)
        vs = splits(sv0, lv, tv, self.cell)

        def uv_of(s, s0, length, size):
            if size:
                base = math.floor(s0 / size + 1e-9) * size
                return (s - base) / size
            return (s - s0) / length

        for a, b in zip(us, us[1:]):
            for c, d in zip(vs, vs[1:]):
                corners = []
                uvs = []
                for s, t in ((a, c), (b, c), (b, d), (a, d)):
                    corners.append(tuple(origin[k] + eu[k] * (s - su0) + ev[k] * (t - sv0) for k in range(3)))
                    uvs.append((min(1.0, uv_of(s, a, lu, tu) if tu else uv_of(s, su0, lu, None)),
                                min(1.0, uv_of(t, c, lv, tv) if tv else uv_of(t, sv0, lv, None))))
                if flip:
                    corners.reverse()
                    uvs.reverse()
                self.emit(corners, uvs, material, normal)

    def poly(self, points, material, flip=False, authored_uvs=None):
        """Arbitrary planar polygon; the whole texture is stretched across it."""
        p0, p1, p2 = points[0], points[1], points[-1]
        normal = unit(cross(tuple(p1[k] - p0[k] for k in range(3)),
                            tuple(p2[k] - p0[k] for k in range(3))))
        if flip:
            normal = tuple(-c for c in normal)
        axis = unit(tuple(p1[k] - p0[k] for k in range(3)))
        other = unit(cross(normal, axis))
        us = [dot(p, axis) for p in points]
        vs = [dot(p, other) for p in points]
        du = (max(us) - min(us)) or 1.0
        dv = (max(vs) - min(vs)) or 1.0
        uvs = [((u - min(us)) / du, (v - min(vs)) / dv) for u, v in zip(us, vs)]
        if authored_uvs is not None:
            if (len(authored_uvs) != len(points) or
                any(len(uv) != 2 or any(not math.isfinite(v) or abs(v) > 65536 for v in uv)
                    for uv in authored_uvs)):
                raise ValueError('invalid authored polygon UVs')
            # Keep authored seam/corner coordinates paired with winding in emit.
            self.emit(points, [tuple(float(v) for v in uv) for uv in authored_uvs],
                      material, normal, authored_uv=True)
        else:
            self.emit(points, uvs, material, normal)

    def poly_away(self, points, material, inside):
        """A planar polygon facing away from `inside`, a point within the
        solid the face bounds (any winding given)."""
        p0, p1, p2 = points[0], points[1], points[-1]
        n = cross(tuple(p1[k] - p0[k] for k in range(3)), tuple(p2[k] - p0[k] for k in range(3)))
        centre = [sum(p[k] for p in points) / len(points) for k in range(3)]
        towards = sum(n[k] * (centre[k] - inside[k]) for k in range(3))
        self.poly(points, material, flip=towards < 0)

    def box(self, lo, hi, material, omit=()):
        """Axis-aligned box; `lo` holds the smaller coordinates (so the top is y0)."""
        x0, y0, z0 = lo
        x1, y1, z1 = hi
        faces = {
            "top": ((x0, y0, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0, False),
            "bottom": ((x0, y1, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0, True),
            "south": ((x0, y1, z0), (1, 0, 0), (0, -1, 0), x1 - x0, y1 - y0, False),
            "north": ((x0, y1, z1), (1, 0, 0), (0, -1, 0), x1 - x0, y1 - y0, True),
            "west": ((x0, y1, z0), (0, 0, 1), (0, -1, 0), z1 - z0, y1 - y0, True),
            "east": ((x1, y1, z0), (0, 0, 1), (0, -1, 0), z1 - z0, y1 - y0, False),
        }
        for name, (origin, eu, ev, lu, lv, flip) in faces.items():
            if name in omit or lu <= 0 or lv <= 0:
                continue
            self.rect(origin, eu, ev, lu, lv, material, flip)

    def sphere(self, centre, radius, material, rings=6, segments=10, stretch=1.0, precision=0, uv=None):
        """Sphere; scalar stretch is vertical, XYZ stretch makes an ellipsoid."""
        if isinstance(precision, bool) or not isinstance(precision, int) or not 0 <= precision <= 3:
            raise ValueError("globe precision must be an integer from 0 to 3")
        if uv not in (None, "angular"):
            raise ValueError("sphere uv must be angular or absent")
        cx, cy, cz = centre
        if isinstance(stretch, (list, tuple)):
            if (len(stretch) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float))
                                       or not math.isfinite(v) or v <= 0 for v in stretch)):
                raise ValueError("sphere stretch needs three finite positive axis scales")
            sx, sy, sz = stretch
        else:
            sx, sy, sz = 1.0, stretch, 1.0
        # Fine hardware must not collapse when integer world coordinates are
        # exported. Round in the shared base frame before applying its storey.
        if precision:
            cx, cy, cz = (c + p for c, p in zip(centre, self.phase))
        previous = self._vertex_precision
        self._vertex_precision = precision
        try:
            for i in range(rings):
                t0, t1 = math.pi * i / rings, math.pi * (i + 1) / rings
                for j in range(segments):
                    p0, p1 = math.tau * j / segments, math.tau * (j + 1) / segments
                    ring = []
                    for t, p in ((t0, p0), (t1, p0), (t1, p1), (t0, p1)):
                        ring.append((cx + radius * sx * math.sin(t) * math.cos(p),
                                     cy - radius * sy * math.cos(t),
                                     cz + radius * sz * math.sin(t) * math.sin(p)))
                    if i == 0:
                        ring = [ring[0], ring[1], ring[2]]
                    elif i == rings - 1:
                        ring = [ring[0], ring[1], ring[3]]
                    if precision:
                        ring = [tuple(round(p[k], precision) - self.phase[k] for k in range(3)) for p in ring]
                    if uv is None:
                        self.poly_away(ring, material, centre)
                    else:
                        # Explicit angular coordinates; do not replace these
                        # with the exemplar's per-face world or leaf frame.
                        u0, u1 = j / segments, (j + 1) / segments
                        v0, v1 = 1 - i / rings, 1 - (i + 1) / rings
                        tex = [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]
                        if i == 0:
                            tex = [((u0 + u1) / 2, 1.0), tex[1], tex[2]]
                        elif i == rings - 1:
                            tex = [tex[0], ((u0 + u1) / 2, 0.0), tex[3]]
                        p0, p1, p2 = ring[0], ring[1], ring[-1]
                        normal = unit(cross(tuple(p1[k] - p0[k] for k in range(3)),
                                            tuple(p2[k] - p0[k] for k in range(3))))
                        mid = [sum(p[k] for p in ring) / len(ring) for k in range(3)]
                        if sum(normal[k] * (mid[k] - centre[k]) for k in range(3)) < 0:
                            normal = tuple(-v for v in normal)
                        self.emit(ring, tex, material, normal, authored_uv=True)
        finally:
            self._vertex_precision = previous

    def cylinder(self, x, z, radius, top, bottom, material, segments=10, caps=True,
                 side_materials=None, cap_material=None):
        ring = [(x + radius * math.cos(i * math.tau / segments),
                 z + radius * math.sin(i * math.tau / segments)) for i in range(segments)]
        for i, (a, b) in enumerate(ring):
            c, d = ring[(i + 1) % segments]
            # side faces: normal flipped to point outward (the winding stays)
            side = side_materials[i] if side_materials is not None else material
            self.poly_away([(a, bottom, b), (a, top, b), (c, top, d), (c, bottom, d)], side, (x, (top + bottom) / 2, z))
        if caps:
            middle = (x, (top + bottom) / 2, z)
            self.poly_away([(a, top, b) for a, b in ring], cap_material or material, middle)
            self.poly_away([(a, bottom, b) for a, b in reversed(ring)], cap_material or material, middle)


    def lathe(self, x, z, profile, material, segments=24, caps=True):
        """Closed surface of revolution about the vertical axis at (x, z):
        `profile` is [(radius, y), ...] from the bottom up (room y down), the
        sides joining consecutive rings and caps closing a non-zero first and
        last ring. Columns, balusters, urns: round from every side."""
        rings = []
        for radius, y in profile:
            rings.append([(x + radius * math.cos(i * math.tau / segments), y,
                           z + radius * math.sin(i * math.tau / segments)) for i in range(segments)])
        for (r0, _), (r1, _), lower, upper in zip(profile, profile[1:], rings, rings[1:]):
            if r0 <= 0 and r1 <= 0:
                continue
            for i in range(segments):
                j = (i + 1) % segments
                if r0 <= 0:
                    pts = [lower[i], upper[i], upper[j]]
                elif r1 <= 0:
                    pts = [lower[i], upper[i], lower[j]]
                else:
                    pts = [lower[i], upper[i], upper[j], lower[j]]
                self.poly_away(pts, material, (x, (lower[0][1] + upper[0][1]) / 2, z))
        if caps:
            middle = (x, (profile[0][1] + profile[-1][1]) / 2, z)
            if profile[0][0] > 0:
                self.poly_away(list(reversed(rings[0])), material, middle)
            if profile[-1][0] > 0:
                self.poly_away(rings[-1], material, middle)

    def tube(self, start, end, radius, material, segments=10, caps=True):
        """Cylinder between two arbitrary points (pipes, lying tanks, rolls)."""
        axis = tuple(end[k] - start[k] for k in range(3))
        length = math.sqrt(sum(c * c for c in axis))
        if length < 1:
            return
        w = tuple(c / length for c in axis)
        helper = (0.0, 1.0, 0.0) if abs(w[1]) < 0.9 else (1.0, 0.0, 0.0)
        u = unit(cross(w, helper))
        v = cross(w, u)

        def at(base, angle):
            c, s_ = math.cos(angle) * radius, math.sin(angle) * radius
            return tuple(base[k] + u[k] * c + v[k] * s_ for k in range(3))
        angles = [i * math.tau / segments for i in range(segments)]
        middle = tuple((start[k] + end[k]) / 2 for k in range(3))
        for i, a in enumerate(angles):
            b = angles[(i + 1) % segments]
            self.poly_away([at(start, a), at(end, a), at(end, b), at(start, b)], material, middle)
        if caps:
            self.poly_away([at(start, a) for a in reversed(angles)], material, middle)
            self.poly_away([at(end, a) for a in angles], material, middle)


# ------------------------------------------------------------- furniture --


def sloped_bar(mesh, start, end, half, top_y_offset, depth, material):
    """A closed bar of `half` width and `depth` along start->end (may slope),
    its top `top_y_offset` above the line (room y down)."""
    sx, sy, sz = start
    ex, ey, ez = end
    length = math.hypot(ex - sx, ez - sz)
    if length < 1:
        return
    px, pz = -(ez - sz) / length * half, (ex - sx) / length * half
    top = [(sx + px, sy - top_y_offset, sz + pz), (ex + px, ey - top_y_offset, ez + pz),
           (ex - px, ey - top_y_offset, ez - pz), (sx - px, sy - top_y_offset, sz - pz)]
    bottom = [(p[0], p[1] + depth, p[2]) for p in top]
    centre = ((sx + ex) / 2, (sy + ey) / 2 - top_y_offset + depth / 2, (sz + ez) / 2)
    mesh.poly_away(top, material, centre)
    mesh.poly_away(bottom, material, centre)
    mesh.poly_away([top[0], top[1], bottom[1], bottom[0]], material, centre)
    mesh.poly_away([top[2], top[3], bottom[3], bottom[2]], material, centre)
    mesh.poly_away([top[0], bottom[0], bottom[3], top[3]], material, centre)
    mesh.poly_away([top[1], top[2], bottom[2], bottom[1]], material, centre)


def baluster(mesh, x, y, z, height, material, scale=1.0):
    """A turned baluster standing at (x, y, z) (y = its foot): square foot
    and top blocks, a vase between them (one closed lathe)."""
    s = scale
    foot, head = 110 * s, 120 * s
    mesh.box((x - 40 * s, y - foot, z - 40 * s), (x + 40 * s, y, z + 40 * s), material)
    mesh.box((x - 40 * s, y - height, z - 40 * s), (x + 40 * s, y - height + head, z + 40 * s), material)
    lo, hi = y - foot, y - height + head
    span = lo - hi
    profile = [(30 * s, lo), (38 * s, lo - span * 0.06), (24 * s, lo - span * 0.14), (42 * s, lo - span * 0.36),
               (36 * s, lo - span * 0.55), (17 * s, lo - span * 0.78), (24 * s, lo - span * 0.9), (30 * s, hi)]
    mesh.lathe(x, z, profile, material, segments=8)


def newel_post(mesh, x, y, z, height, material, size=110):
    """A square newel from the floor line `y` up past the rail, capped."""
    mesh.box((x - size - 20, y - 160, z - size - 20), (x + size + 20, y, z + size + 20), material)
    mesh.box((x - size, y - height - 250, z - size), (x + size, y - 160, z + size), material)
    mesh.box((x - size - 30, y - height - 340, z - size - 30), (x + size + 30, y - height - 250, z + size + 30), material)
    mesh.sphere((x, y - height - 440, z), size, material, rings=6, segments=10)


def balustrade(mesh, start, end, side=None, newels=(True, True), height=950, material="wood", spacing=320,
               style=None):
    """A balustrade from `start` to `end` (3D, may slope): turned balusters
    on a bottom rail under a moulded handrail, a newel at each end flagged in
    `newels`. Everything is closed, so it reads from both sides."""
    sx, sy, sz = start
    ex, ey, ez = end
    length = math.hypot(ex - sx, ez - sz)
    if length < 1:
        return
    if style == "wrought":
        # Opt-in iron screen (room3d_furniture): bars, spears, chevrons, scrolls; no newels.
        import room3d_furniture
        room3d_furniture.wrought_grille(mesh, start, end, height, material, spacing=min(spacing, 260))
        return
    count = max(2, int(length // spacing))
    scale = max(0.7, min(1.4, height / 950.0))
    rail_h = 80 * scale
    # Bottom rail, then balusters standing on it.
    sloped_bar(mesh, start, end, 55 * scale, rail_h, rail_h, material)
    for i in range(count + 1):
        f = i / count
        x, y, z = sx + (ex - sx) * f, sy + (ey - sy) * f, sz + (ez - sz) * f
        if (i == 0 and newels[0]) or (i == count and newels[1]):
            continue
        if i == 0 or i == count:
            continue
        if style == "turned":
            # Opt-in hall pattern (room3d_furniture): fuller vase, rings, 14 sides.
            import room3d_furniture
            room3d_furniture.vase_baluster(mesh, x, y - rail_h, z, height - rail_h - 90 * scale, material, scale)
        else:
            baluster(mesh, x, y - rail_h, z, height - rail_h - 90 * scale, material, scale)
    # Handrail: a wider moulded bar on top, with a narrower fillet under it.
    sloped_bar(mesh, start, end, 75 * scale, height, 70 * scale, material)
    sloped_bar(mesh, start, end, 50 * scale, height - 70 * scale, 30 * scale, material)
    for pos, flag in ((start, newels[0]), (end, newels[1])):
        if flag and style == "turned":
            import room3d_furniture
            room3d_furniture.panelled_newel(mesh, pos[0], pos[1], pos[2], height + 120, material, size=130)
        elif flag:
            newel_post(mesh, pos[0], pos[1], pos[2], height, material)


def stair_rail(mesh, line, height, material, newels=(True, True), feet=None, spacing=320, style=None,
               string=None, clear=60, string_material=None):
    """The rail of a whole flight, one piece however many flights it is built
    of: `line` is [(x, y, z), ...], the line of the tread noses from the foot
    newel to the head newel, so nothing on it cuts into a tread. On a closed
    `string` board that many units deep (None: a board of its own is there),
    whose top stands `clear` over the noses. `feet` are the floors the two
    newels stand on: a newel is as tall as the rail that meets it there."""
    scale = max(0.7, min(1.4, height / 950.0))
    shoe = 60 * scale
    pieces = [(a, b) for a, b in zip(line, line[1:]) if math.hypot(b[0] - a[0], b[2] - a[2]) >= 1]
    if not pieces:
        return
    for a, b in pieces:
        if string:
            sloped_bar(mesh, a, b, 75, clear, clear + string, string_material or material)
        sloped_bar(mesh, a, b, 60 * scale, clear + shoe, shoe, material)
        sloped_bar(mesh, a, b, 75 * scale, height, 70 * scale, material)
        sloped_bar(mesh, a, b, 50 * scale, height - 70 * scale, 30 * scale, material)
    runs = [math.hypot(b[0] - a[0], b[2] - a[2]) for a, b in pieces]
    total = sum(runs)
    count = max(2, round(total / spacing))
    for i in range(1, count):
        s, k = total * i / count, 0
        while k < len(runs) - 1 and s > runs[k]:
            s -= runs[k]
            k += 1
        (a, b), f = pieces[k], s / runs[k]
        x, y, z = (a[j] + (b[j] - a[j]) * f for j in range(3))
        post = height - clear - shoe - 90 * scale
        if style == "turned":
            import room3d_furniture
            room3d_furniture.vase_baluster(mesh, x, y - clear - shoe, z, post, material, scale)
        else:
            baluster(mesh, x, y - clear - shoe, z, post, material, scale)
    for (x, y, z), flag, foot in ((line[0], newels[0], feet and feet[0]), (line[-1], newels[1], feet and feet[1])):
        if not flag:
            continue
        foot = y if foot is None else foot
        tall = foot - y + height
        if style == "turned":
            import room3d_furniture
            room3d_furniture.panelled_newel(mesh, x, foot, z, tall + 120, material, size=130)
        else:
            newel_post(mesh, x, foot, z, tall, material)


def door(mesh, x0, x1, z, top, material, face, frame_depth=110, floor=0, frame="wood"):
    """Door panel recessed into a wall running along X; `face` is the room side."""
    inner = z + face * 70
    if face > 0:
        mesh.rect((x1, floor, inner), (-1, 0, 0), (0, -1, 0), x1 - x0, floor - top, material)
    else:
        mesh.rect((x0, floor, inner), (1, 0, 0), (0, -1, 0), x1 - x0, floor - top, material)
    za, zb = (z, z + frame_depth) if face > 0 else (z - frame_depth, z)
    for xa in (x0 - 90, x1):
        mesh.box((xa, top - 110, za), (xa + 90, floor, zb), frame, omit=("bottom",))
    mesh.box((x0 - 90, top - 110, za), (x1 + 90, top, zb), frame)
    # Reveal between the frame and the recessed panel.
    for xa in (x0, x1 - 1):
        pts = [(xa, floor, z), (xa, top, z), (xa, top, inner), (xa, floor, inner)]
        mesh.poly(pts if (xa == x0) == (face > 0) else list(reversed(pts)), frame)
    mesh.poly([(x0, top, z), (x1, top, z), (x1, top, inner), (x0, top, inner)] if face > 0 else
              [(x1, top, z), (x0, top, z), (x0, top, inner), (x1, top, inner)], frame)


def value_noise(shape, rng, octaves=4, base_freq=4, persistence=0.55):
    height, width = shape
    total = np.zeros((height, width))
    amplitude, freq, norm = 1.0, base_freq, 0.0
    for _ in range(octaves):
        grid = rng.random((freq + 1, freq + 1))
        grid[-1, :] = grid[0, :]
        grid[:, -1] = grid[:, 0]
        ys = np.linspace(0, freq, height, endpoint=False)
        xs = np.linspace(0, freq, width, endpoint=False)
        y0 = np.floor(ys).astype(int)
        x0 = np.floor(xs).astype(int)
        fy = ys - y0
        fx = xs - x0
        fy = fy * fy * (3 - 2 * fy)
        fx = fx * fx * (3 - 2 * fx)
        a = grid[y0][:, x0]
        b = grid[y0][:, x0 + 1]
        c = grid[y0 + 1][:, x0]
        d = grid[y0 + 1][:, x0 + 1]
        layer = (a * (1 - fx) + b * fx) * (1 - fy)[:, None] + (c * (1 - fx) + d * fx) * fy[:, None]
        total += amplitude * layer
        norm += amplitude
        amplitude *= persistence
        freq *= 2
    return total / norm


def to_image(rgb):
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype("uint8"), "RGB")


def tint(mask, base, color):
    return base * (1 - mask[..., None]) + np.array(color) * mask[..., None]


def material_opacity(value):
    """Explicit material dissolve; reject malformed authoring before exporting."""
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("material opacity must be a finite number in [0, 1]")
    return float(value)


def validate_surface(value):
    """Optional runtime PBR tuple; absent values preserve existing exports."""
    bounds = ((0.08, 1.0), (0.0, 1.0), (0.0, 1.0), (0.0, 20.0))
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError("surface must contain roughness, metallic, height, emission")
    if any(type(v) not in (int, float) or not math.isfinite(v) or not lo <= v <= hi
           for v, (lo, hi) in zip(value, bounds)):
        raise ValueError("surface values exceed runtime bounds")
    return tuple(float(v) for v in value)


def write_mtl(out, name, materials):
    lines = [f"# Materials for the hand-authored {name} mesh."]
    for material, spec in materials.items():
        kd = spec.get("kd", (1, 1, 1))
        lines.append(f"newmtl {material}")
        lines.append("Kd %.3f %.3f %.3f" % kd)
        if "surface" in spec:
            lines.append("re1_surface " + " ".join("%.9g" % v for v in validate_surface(spec["surface"])))
        if "opacity" in spec:
            lines.append("d %.9g" % material_opacity(spec["opacity"]))
        if "map" in spec:
            lines.append(f"map_Kd {spec['map']}")
        if spec.get("sampler"):
            lines.append(f"re1_sampler {spec['sampler']}")   # Room3D: filtered (and wrapped) art
    (out / f"{name}.mtl").write_text("\n".join(lines) + "\n")


def preview(out, name, rdt):
    from room3d_preview import render
    from room3d_projection import art_cameras

    # The cameras the art was rendered from (the RDT's unless the reading
    # moves them), so the preview and the edge scores compare like with like.
    cameras = art_cameras(rdt, out / f"{name}.obj")
    with ThreadPoolExecutor(max_workers=8) as pool:   # the native rasteriser runs outside the GIL
        shots = list(pool.map(lambda camera: render(out / f"{name}.obj", camera, width=640, height=480)[0], cameras))
    for camera, image in zip(cameras, shots):
        image.save(out / f"preview-camera{camera['index']}.png")
        print(out / f"preview-camera{camera['index']}.png")


def compare_sheet(out, name, originals, count, columns=2):
    """Side-by-side sheet: original view (left) and preview render (right)."""
    rows = math.ceil(count / columns)
    sheet = Image.new("RGB", (columns * 640, rows * 240))
    for index in range(count):
        original = Image.open(Path(originals) / f"camera{index}-original.png").convert("RGB")
        render = Image.open(out / f"preview-camera{index}.png").convert("RGB")
        x = (index % columns) * 640
        y = (index // columns) * 240
        sheet.paste(original.resize((320, 240), Image.NEAREST), (x, y))
        sheet.paste(render.resize((320, 240)), (x + 320, y))
    sheet.save(out / "compare.png")
    return out / "compare.png"


def edge_agreement(out, name, originals, count, tolerance=3):
    """Per-camera edge overlap between the preview render and the original view.

    Returns a list of (camera, precision, recall): the fraction of render edges
    within `tolerance` pixels of an original edge, and vice versa. A coarse,
    hue-independent sanity check for layout, not a fidelity score.
    """
    def edges(image):
        grey = np.asarray(image.convert("L").resize((320, 240)), dtype=float)
        gx = np.abs(np.diff(grey, axis=1, prepend=grey[:, :1]))
        gy = np.abs(np.diff(grey, axis=0, prepend=grey[:1, :]))
        magnitude = gx + gy
        threshold = max(12.0, np.percentile(magnitude, 88))
        return magnitude > threshold

    def dilate(mask, radius):
        result = mask.copy()
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                result |= np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
        return result

    rows = []
    for index in range(count):
        original = edges(Image.open(Path(originals) / f"camera{index}-original.png"))
        render = edges(Image.open(out / f"preview-camera{index}.png"))
        precision = (render & dilate(original, tolerance)).sum() / max(1, render.sum())
        recall = (original & dilate(render, tolerance)).sum() / max(1, original.sum())
        rows.append((index, float(precision), float(recall)))
    return rows
