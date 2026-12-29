#!/usr/bin/env python3
"""Paint Room3D meshes with the room's original camera backgrounds.

The fixed-camera backgrounds are the room's real art (and an HD or 4K pack
replaces exactly those images). This tool splits each face of a built room
mesh along the camera frames and occluders and gives every piece the camera
that sees it best - all of it inside the frame, in front of the camera, not
hidden in that camera's depth map, not edge-on, at the highest texel density.
The split mesh replaces roomSRRV.obj (the builder's output is kept as
roomSRRV.base.obj) and a sidecar records the choice:

    roomSRRV.proj    "proj1 <faces>" then one character per OBJ face, in face
                     order: '0'-'9', 'a'-'v' = camera index, '-' = keep the
                     procedural material; then "tint <material> r g b" lines
                     that pull the unprojected faces toward the art's colour.

The game (Room3D.cpp) loads each camera's background through the normal
asset/mod resolution, so an installed texture pack is used automatically,
and maps every projected piece onto it by projecting its corners with that
camera.

    room3d_projection.py assign room1060.obj --rdt ROOM1060.RDT --originals EVIDENCE
    room3d_projection.py preview room1060.obj --rdt ... --originals EVIDENCE --out DIR
"""
import argparse
import sys
from functools import cached_property
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_preview import camera_basis, render  # noqa: E402
from survey_room3d import survey  # noqa: E402

DIGITS = "0123456789abcdefghijklmnopqrstuv"
SPLIT_MARKER = "# room3d_projection: faces split for background projection"


def read_vertices(obj_path):
    """The OBJ's vertex positions (n, 3)."""
    return np.array([[float(v) for v in line.split()[1:4]]
                     for line in Path(obj_path).read_text().splitlines()
                     if line.startswith("v ")], dtype=float)


def read_untiled(obj_path):
    """Materials the reading keeps procedural where unseen ("notile" lines)."""
    sidecar = Path(obj_path).with_suffix(".cameras")
    if not sidecar.exists():
        return set()
    return {words[1] for words in (line.split("#", 1)[0].split() for line in sidecar.read_text().splitlines())
            if len(words) == 2 and words[0] == "notile"}


def read_projection_settings(obj_path):
    """Per-room projection settings from "projset key value" lines."""
    sidecar = Path(obj_path).with_suffix(".cameras")
    settings = {}
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.split("#", 1)[0].split()
            if len(words) == 3 and words[0] == "projset":
                settings[words[1]] = float(words[2])
    return settings


def read_paint_rules(obj_path):
    """Materials no camera paints ("nopaint m") and the named squares of art
    they tile from ("exemplar m camera side ox oy oz ax ay az bx by bz"), or
    the material whose tile they share ("tilelike m other")."""
    unpainted, exemplars = set(), {}
    sidecar = Path(obj_path).with_suffix(".cameras")
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.split("#", 1)[0].split()
            if len(words) == 2 and words[0] == "nopaint":
                unpainted.add(words[1])
            elif len(words) == 3 and words[0] == "tilelike":
                exemplars[words[1]] = dict(like=words[2])
            elif len(words) == 13 and words[0] == "exemplar":
                values = np.array(words[4:], dtype=float)
                exemplars[words[1]] = dict(camera=int(words[2]), side=float(words[3]),
                                           origin=values[0:3], a=values[3:6], b=values[6:9])
    return unpainted, exemplars


def read_shiny(obj_path):
    """Materials the reading marks as polished metal ("projset shine.m 1"
    lines: a projection-tool rule the runtime already skips)."""
    return {key[len("shine."):] for key, value in read_projection_settings(obj_path).items()
            if key.startswith("shine.") and value}


def metal_shade(normal, towards, ambient=0.55, highlight=1.0, power=6):
    """Brightness of a polished facet: a key light from the room's middle
    and a little above, diffuse plus a tight highlight, so a tiled suit of
    armour reads as curved steel rather than a flat cut-out."""
    light = np.array([towards[0] * 0.8, -0.6, towards[2] * 0.8])
    light /= np.linalg.norm(light)
    lit = max(0.0, float(normal @ light))
    return ambient + (1.0 - ambient) * lit + highlight * lit ** power


def read_art_offsets(obj_path):
    """Per camera, the offset of the camera its art was rendered from
    ("artcam C dx dy dz" lines; the RDT camera when absent)."""
    sidecar = Path(obj_path).with_suffix(".cameras")
    offsets = {}
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.split("#", 1)[0].split()
            if len(words) == 5 and words[0] == "artcam":
                offsets[int(words[1])] = np.array(words[2:], dtype=float)
    return offsets


def art_cameras(rdt_path, obj_path):
    """The room's cameras as its art was rendered: each RDT camera moved by
    its "artcam" offset (origin and target together, so the view direction
    and focal length stay the RDT's)."""
    offsets = read_art_offsets(obj_path)
    cameras = survey(Path(rdt_path))["cameras"]
    for camera in cameras:
        offset = offsets.get(camera["index"])
        if offset is not None:
            camera["origin"] = list(np.array(camera["origin"], dtype=float) + offset)
            camera["target"] = list(np.array(camera["target"], dtype=float) + offset)
    return cameras


def read_camera_rules(obj_path):
    """Cameras to leave out (backdrop and shade views do not show the lit
    room) and the groups each camera hides because they stand in front of it."""
    excluded, hidden = set(), {}
    sidecar = Path(obj_path).with_suffix(".cameras")
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.split("#", 1)[0].split()
            if len(words) >= 2 and words[0] in ("backdrop", "shade"):
                excluded.add(int(words[1]))
            elif len(words) == 3 and words[0] == "hide":
                hidden.setdefault(int(words[1]), set()).add(words[2])
    return excluded, hidden


def read_material_cameras(obj_path):
    """Optional camera allowlists for surfaces whose artwork disagrees between views.

    These restrict painting only; the fixed view and its visibility are unchanged.
    """
    sidecar = Path(obj_path).with_suffix(".cameras")
    rules = {}
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            # Build-only metadata stays a comment for older game runtimes.
            line = line.strip().removeprefix("# ")
            words = line.split("#", 1)[0].split()
            if len(words) >= 2 and words[0] == "paintfrom":
                rules[words[1]] = {int(value) for value in words[2:]}
    return rules


def read_material_sharpness(obj_path):
    """Explicit sharpness gates for materials such as distant flat doors."""
    sidecar = Path(obj_path).with_suffix(".cameras")
    rules = {}
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.strip().removeprefix("# ").split("#", 1)[0].split()
            if len(words) == 3 and words[0] == "minsharp":
                value = float(words[2])
                if not np.isfinite(value) or value < 0:
                    raise ValueError("material minsharp must be finite and nonnegative")
                rules[words[1]] = value
    return rules


def read_material_edge_exemptions(obj_path):
    """Explicit surfaces allowed to carry art up to their measured outline."""
    sidecar = Path(obj_path).with_suffix(".cameras")
    if not sidecar.exists():
        return set()
    exempt = set()
    for line in sidecar.read_text().splitlines():
        words = line.strip().removeprefix("# ").split("#", 1)[0].split()
        if len(words) == 2 and words[0] == "noedge":
            exempt.add(words[1])
    return exempt
def read_material_facing(obj_path):
    """Optional angular gates for readable but oblique door or sign art."""
    sidecar = Path(obj_path).with_suffix(".cameras")
    rules = {}
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.strip().removeprefix("# ").split("#", 1)[0].split()
            if len(words) == 3 and words[0] == "minface":
                value = float(words[2])
                if not np.isfinite(value) or not 0 <= value <= 1:
                    raise ValueError("material minface must be finite and in 0..1")
                rules[words[1]] = value
    return rules


def read_tile_brightness(obj_path):
    """Optional brightness of a named tile where no art lights it."""
    sidecar = Path(obj_path).with_suffix(".cameras")
    rules = {}
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.strip().removeprefix("# ").split("#", 1)[0].split()
            if len(words) == 3 and words[0] == "tilebright":
                value = float(words[2])
                if not np.isfinite(value) or not 0 < value <= 4:
                    raise ValueError("tile brightness must be in (0, 4]")
                rules[words[1]] = value
    return rules


def read_material_fades(obj_path):
    """Optional tile fade distances; zero preserves all assigned artwork."""
    sidecar = Path(obj_path).with_suffix(".cameras")
    rules = {}
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.strip().removeprefix("# ").split("#", 1)[0].split()
            if len(words) == 3 and words[0] == "tilefade":
                value = float(words[2])
                if not np.isfinite(value) or value < 0:
                    raise ValueError("material tilefade must be finite and nonnegative")
                rules[words[1]] = value
    return rules


def project(vertices, camera):
    """Camera-space xyz and screen xy (320x240 game space) of every vertex."""
    view = (vertices - np.array(camera["origin"], dtype=float)) @ camera_basis(camera).T
    z = view[:, 2]
    safe = np.where(np.abs(z) > 1e-6, z, 1e-6)
    screen = view[:, :2] / safe[:, None] * camera["fov"] + [160.0, 120.0]
    return view, screen


def polygon_area(points):
    """Area of a planar polygon (n, 2 or 3)."""
    if points.shape[1] == 2:
        x, y = points[:, 0], points[:, 1]
        return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    total = np.zeros(3)
    for i in range(1, len(points) - 1):
        total += cross3(points[i] - points[0], points[i + 1] - points[0])
    return 0.5 * float(np.linalg.norm(total))


def cross3(a, b):
    """np.cross of two 3-vectors, without its per-call axis handling."""
    ax, ay, az = a.tolist()
    bx, by, bz = b.tolist()
    return np.array([ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx])


def face_normal(points):
    total = np.zeros(3)
    for i in range(1, len(points) - 1):
        total += cross3(points[i] - points[0], points[i + 1] - points[0])
    length = np.linalg.norm(total)
    return total / length if length > 0 else total


def clip_polygon(poly, normal, offset):
    """Part of `poly` (n, k; xyz first) where xyz . normal + offset >= 0,
    every attribute interpolated linearly."""
    if len(poly) == 0:
        return poly
    side = poly[:, :3] @ normal + offset
    inside = side >= 0
    if inside.all():
        return poly
    if not inside.any():
        return poly[:0]
    out = []
    for i in range(len(poly)):
        j = (i + 1) % len(poly)
        if inside[i]:
            out.append(poly[i])
        if inside[i] != inside[j]:
            t = side[i] / (side[i] - side[j])
            out.append(poly[i] + (poly[j] - poly[i]) * t)
    return np.array(out) if len(out) >= 3 else poly[:0]


class View:
    """One original camera prepared for the assignment: basis, frame planes
    in room space, depth map of the mesh as that camera saw it."""

    def __init__(self, camera, depth, hides, margin, image=None, edge_band=2):
        if camera["fov"] <= 0:
            raise ValueError("Nonpositive focal length")
        self.image = image
        self._render, self._edge_band = depth, edge_band
        self.index = camera["index"]
        self.camera = camera
        self.origin = np.array(camera["origin"], dtype=float)
        self.basis = camera_basis(camera)
        self.fov = float(camera["fov"])
        self.hides = hides
        self.near = max(1.0, 2.0 * self.fov)
        planes = []
        for n_view in ((self.fov, 0, 160 - margin), (-self.fov, 0, 160 - margin),
                       (0, self.fov, 120 - margin), (0, -self.fov, 120 - margin)):
            n = self.basis.T @ np.array(n_view, dtype=float)
            n /= np.linalg.norm(n)
            planes.append((n, -n @ self.origin))
        forward = self.basis[2]
        planes.append((forward, -forward @ self.origin - self.near))
        self.planes = planes

    # Rendered when a piece first asks: a static-paint room, where no
    # material takes projected art, never does.
    @cached_property
    def depth(self):
        return self._render() if callable(self._render) else self._render

    @cached_property
    def edges(self):
        return silhouette_band(self.depth, self._edge_band)

    def view(self, xyz):
        return (xyz - self.origin) @ self.basis.T

    def screen(self, view):
        return view[:, :2] / view[:, 2:3] * self.fov + [160.0, 120.0]

    def inside(self, xyz, eps=0.5):
        return all((xyz @ n + d >= -eps).all() for n, d in self.planes)

    def clip(self, poly):
        for n, d in self.planes:
            poly = clip_polygon(poly, n, d)
        return poly

    def visible(self, xyz, slack, edge_guard=True):
        """Centroid, corners and edge midpoints (pulled 10% inward) all lie
        on the surface this camera's depth map recorded."""
        centre = xyz.mean(axis=0)
        mids = (xyz + np.roll(xyz, -1, axis=0)) * 0.5
        samples = np.vstack([centre[None], centre + (xyz - centre) * 0.9,
                             centre + (mids - centre) * 0.9])
        v = self.view(samples)
        if (v[:, 2] <= 0).any():
            return False
        s = self.screen(v)
        sx, sy = s[:, 0].astype(int), s[:, 1].astype(int)
        if (sx < 0).any() or (sx >= 320).any() or (sy < 0).any() or (sy >= 240).any():
            return False
        d = self.depth[sy, sx]
        if (np.isfinite(d) & (v[:, 2] > d * (1.0 + slack) + 20.0)).any():
            return False
        return not edge_guard or not self.near_silhouette(xyz)

    def near_silhouette(self, xyz):
        """The piece's screen footprint touches a silhouette band: where the
        reading's geometry and the art disagree by a few pixels, a piece there
        would carry what stands beside or behind it in the art (wall on a
        column, a column on the floor)."""
        if self.edges is None:
            return False
        s = self.screen(self.view(xyz))
        lo = np.floor(s.min(axis=0)).astype(int)
        hi = np.ceil(s.max(axis=0)).astype(int)
        lo, hi = np.maximum(lo, 0), np.minimum(hi, [319, 239])
        if (lo > hi).any():
            return False
        mask = Image.new("1", (int(hi[0] - lo[0] + 1), int(hi[1] - lo[1] + 1)))
        ImageDraw.Draw(mask).polygon([tuple(p) for p in (s - lo)], fill=1)
        footprint = np.asarray(mask, dtype=bool)
        return bool((footprint & self.edges[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]).any())

    def colour(self, xyz):
        """Mean colour of the art at the piece (centre and corners 30% in)."""
        centre = xyz.mean(axis=0)
        samples = np.vstack([centre[None], centre + (xyz - centre) * 0.7])
        screen = self.screen(self.view(samples))
        sx = np.clip((screen[:, 0] * self.image.shape[1] / 320).astype(int), 0, self.image.shape[1] - 1)
        sy = np.clip((screen[:, 1] * self.image.shape[0] / 240).astype(int), 0, self.image.shape[0] - 1)
        return self.image[sy, sx].mean(axis=0)

    def sharpness(self, xyz):
        """Art pixels (320-wide frame) per room unit along the piece's worst
        axis: the smaller singular value of the projection's Jacobian on the
        piece's plane at its centre. A piece the camera sees at a grazing
        angle or from far away has art smeared along one axis - streaks."""
        normal = face_normal(xyz)
        if not np.any(normal):
            return 0.0
        u = np.cross(normal, [0.0, 1.0, 0.0] if abs(normal[1]) < 0.9 else [1.0, 0.0, 0.0])
        u /= np.linalg.norm(u)
        v = np.cross(normal, u)
        centre = xyz.mean(axis=0)
        step = 50.0
        pts = self.view(np.array([centre, centre + u * step, centre + v * step]))
        if (pts[:, 2] <= 1.0).any():
            return 0.0
        screen = self.screen(pts)
        jacobian = np.stack([(screen[1] - screen[0]) / step, (screen[2] - screen[0]) / step], axis=1)
        return float(np.linalg.svd(jacobian, compute_uv=False).min())

    def density(self, xyz, area):
        return polygon_area(self.screen(self.view(xyz))) / max(area, 1.0)


def silhouette_band(depth, radius, threshold=0.02):
    """Pixels within `radius` of a depth discontinuity in a camera's depth
    map. Inverse depth is linear across a plane in screen space, so its
    second difference is ~0 on every flat surface however grazing, small at
    creases, and large only where one surface passes in front of another."""
    if radius <= 0:
        return None
    inverse = np.where(np.isfinite(depth), 1.0 / np.maximum(depth, 1.0), 0.0)
    scale = np.maximum(inverse, 1e-9)
    edges = np.zeros(depth.shape, dtype=bool)
    for axis in (0, 1):
        second = np.abs(np.roll(inverse, 1, axis) - 2.0 * inverse + np.roll(inverse, -1, axis))
        edges |= second > threshold * scale
    edges[0, :] = edges[-1, :] = False
    edges[:, 0] = edges[:, -1] = False
    band = edges.copy()
    for _ in range(radius):
        grown = band.copy()
        grown[1:] |= band[:-1]
        grown[:-1] |= band[1:]
        grown[:, 1:] |= band[:, :-1]
        grown[:, :-1] |= band[:, 1:]
        band = grown
    return band


def split_longest_edge(poly):
    xyz = poly[:, :3]
    edges = np.roll(xyz, -1, axis=0) - xyz
    i = int(np.argmax(np.linalg.norm(edges, axis=1)))
    normal = edges[i] / max(np.linalg.norm(edges[i]), 1e-9)
    mid = xyz[i] + edges[i] * 0.5
    return [clip_polygon(poly, normal, -normal @ mid),
            clip_polygon(poly, -normal, normal @ mid)]


def colour_difference(a, b):
    """Brightness ratio (log) plus 4x the chromaticity distance."""
    la, lb = a.mean() + 0.02, b.mean() + 0.02
    return abs(np.log(la / lb)) + 4.0 * np.abs(a / max(a.sum(), 1e-6) - b / max(b.sum(), 1e-6)).sum()


def consistent_camera(xyz, candidates, best, threshold=0.45):
    """Among the cameras that see a piece whole, the one whose art agrees
    with the most others (ties: the sharpest). Where the reading's geometry
    misses something the art shows - a railing, a pillar's shadow, a rug -
    the camera that paints it onto this piece disagrees with the cameras
    that see the bare surface, and loses to them."""
    if len(candidates) < 2 or any(view.image is None for view, _ in candidates):
        return best
    colours = [view.colour(xyz) for view, _ in candidates]
    agree = [sum(1 for j in range(len(colours))
                 if j != i and colour_difference(colours[i], colours[j]) < threshold)
             for i in range(len(colours))]
    if max(agree) == 0:
        return best
    i = max(range(len(candidates)), key=lambda k: (agree[k], candidates[k][1]))
    return candidates[i][0].index


def assign_polygon(poly, groups, views, settings, depth=0):
    """[(piece, camera)] covering `poly`: whole when one camera sees all of
    it, else clipped at the best partial camera's frame edges or halved where
    something occludes it, down to `max_depth` levels."""
    xyz = poly[:, :3]
    area = polygon_area(xyz)
    normal = face_normal(xyz)
    centre = xyz.mean(axis=0)
    best, best_density = -1, settings["min_density"]
    partial, partial_score, occluded = None, 0.0, False
    candidates = []
    for view in views:
        if groups & view.hides:
            continue
        ray = centre - view.origin
        ray /= max(np.linalg.norm(ray), 1e-9)
        if abs(ray @ normal) < settings["min_facing"]:
            continue
        if view.inside(xyz):
            density = view.density(xyz, area)
            if density < settings["min_density"] or view.sharpness(xyz) < settings["min_sharpness"]:
                continue
            if view.visible(xyz, settings["depth_slack"], settings.get("edge_guard", True)):
                candidates.append((view, density))
                if density > best_density:
                    best, best_density = view.index, density
            else:
                occluded = True
        elif depth < settings["max_depth"]:
            clipped = view.clip(poly)
            if len(clipped):
                piece_area = polygon_area(clipped[:, :3])
                if piece_area < settings["min_piece"]:
                    continue
                density = view.density(clipped[:, :3], piece_area)
                if density < settings["min_density"]:
                    continue
                score = polygon_area(view.screen(view.view(clipped[:, :3])))
                if score > partial_score:
                    partial, partial_score = view, score
    if best >= 0:
        return [(poly, consistent_camera(xyz, candidates, best))]
    if depth >= settings["max_depth"] or area < settings["min_piece"]:
        return [(poly, -1)]
    if occluded and area >= 4 * settings["min_piece"]:
        pieces = split_longest_edge(poly)
    elif partial is not None:
        pieces, rest = [], poly
        for n, d in partial.planes:
            outside = clip_polygon(rest, -n, -d)
            rest = clip_polygon(rest, n, d)
            if len(outside):
                pieces.append(outside)
        pieces.insert(0, rest)
    else:
        return [(poly, -1)]
    result = []
    for piece in pieces:
        if len(piece) >= 3 and polygon_area(piece[:, :3]) > 1.0:
            result += assign_polygon(piece, groups, views, settings, depth + 1)
    return result or [(poly, -1)]


def obj_groups(line):
    """The groups an OBJ "g" line puts the following faces in (a bare "g",
    as the builder writes after a grouped part, is no group at all), or
    None for any other line."""
    words = line.split()
    return frozenset(words[1:]) if words[:1] == ["g"] else None


def assign(obj_path, rdt_path, skip=(), min_density=0.000015, depth_slack=0.03, margin=1.0,
           min_facing=0.3, max_depth=6, min_piece=150.0 ** 2, originals=None, min_sharpness=0.004):
    """Split the mesh's faces along camera frames and occluders and pick the
    camera that paints each piece. Returns (records, assignment) where
    records are the OBJ lines with every face replaced by its pieces."""
    obj_path = Path(obj_path)
    excluded, hidden = read_camera_rules(obj_path)
    excluded |= set(skip)
    unpainted = read_paint_rules(obj_path)[0]
    cameras = art_cameras(rdt_path, obj_path)
    material_cameras = read_material_cameras(obj_path)
    material_sharpness = read_material_sharpness(obj_path)
    edge_exemptions = read_material_edge_exemptions(obj_path)
    material_facing = read_material_facing(obj_path)
    views = []
    for camera in cameras:
        if camera["index"] in excluded or camera["roll"] != 0:
            continue
        image = None
        if originals is not None:
            path = Path(originals) / f"camera{camera['index']}-original.png"
            if path.exists():
                image = np.asarray(Image.open(path).convert("RGB"), dtype=float) / 255.0
        try:
            views.append(View(camera, lambda camera=camera: render(obj_path, camera, return_depth=True, depth_only=True)[2],
                              hidden.get(camera["index"], set()), margin, image))
        except ValueError:
            continue
    settings = dict(min_density=min_density, depth_slack=depth_slack, min_facing=min_facing,
                    min_sharpness=min_sharpness,
                    max_depth=max_depth, min_piece=min_piece)

    lines = obj_path.read_text().splitlines()
    positions, position_text, texcoords = [], [], []
    for line in lines:
        if line.startswith("v "):
            position_text.append(tuple(line.split()[1:4]))
            values = [float(x) for x in line.split()[1:]]
            positions.append(values[:6] if len(values) >= 6 else values[:3] + [1.0, 1.0, 1.0])
        elif line.startswith("vt "):
            texcoords.append([float(x) for x in line.split()[1:3]])
    records, assignment, areas, groups = [], [], [], frozenset()
    material, piece_materials, pieces, vertex_records = None, [], [], []
    piece_groups, piece_labels, label = [], [], None
    vertex_count = texcoord_count = 0
    for line in lines:
        if line.startswith(("v ", "vt ")):
            continue
        if obj_groups(line) is not None:
            groups = obj_groups(line)
        elif line.startswith("usemtl "):
            material = line.split(None, 1)[1].strip()
        elif line.startswith("# obj "):
            words = line.split()
            label = None if words[2] == "-" else (words[2], words[3] if len(words) > 3 else "")
        if not line.startswith("f "):
            records.append(line)
            continue
        poly, source_corners = [], {}
        for ref in line.split()[1:]:
            fields = ref.split("/")
            vi = int(fields[0]) - 1
            ti = int(fields[1]) - 1 if len(fields) > 1 and fields[1] else None
            poly.append(positions[vi] + (texcoords[ti] if ti is not None else [0.0, 0.0]))
            source_corners[tuple(positions[vi][:3])] = position_text[vi]
        allowed = material_cameras.get(material)
        paint_views = ([] if material in unpainted else
                       [v for v in views if allowed is None or v.index in allowed])
        local_settings = dict(settings,
                              min_sharpness=material_sharpness.get(material, settings["min_sharpness"]),
                              min_facing=material_facing.get(material, settings["min_facing"]))
        if material in edge_exemptions:
            local_settings["edge_guard"] = False
        for piece, camera in assign_polygon(np.array(poly, dtype=float), groups, paint_views, local_settings):
            refs = []
            vertex_records.append([])
            for row in piece:
                vertex_count += 1
                texcoord_count += 1
                vertex_records[-1].append(len(records))
                # A split that keeps a source corner must keep its coordinate
                # precision too: six significant digits can collapse hardware
                # and round the same shape differently in another storey.
                xyz = source_corners.get(tuple(row[:3]))
                if xyz is None:
                    xyz = tuple("%.6g" % x for x in row[:3])
                records.append("v %s %s %s %.4f %.4f %.4f" % (*xyz, *row[3:6]))
                records.append("vt %.5f %.5f" % tuple(row[6:8]))
                refs.append(f"{vertex_count}/{texcoord_count}")
            records.append("f " + " ".join(refs))
            assignment.append(camera)
            areas.append(polygon_area(piece[:, :3]))
            piece_materials.append(material)
            piece_groups.append(groups)
            piece_labels.append(label)
            pieces.append(piece)
    assignment = np.array(assignment, dtype=int)
    areas = np.array(areas)
    coverage = areas[assignment >= 0].sum() / max(areas.sum(), 1.0)
    split = dict(pieces=pieces, materials=piece_materials, areas=areas, groups=piece_groups, labels=piece_labels,
                 settings=settings,
                 cameras={camera["index"]: camera for camera in cameras},
                 views={view.index: view for view in views}, vertex_records=vertex_records,
                 obj=obj_path)
    return records, assignment, coverage, split


def material_tints(obj_path, split, assignment, originals, min_share=0.05, limits=(0.3, 2.0)):
    """Per material, the colour the original art shows on its projected
    pieces over the colour the procedural material gives the same pieces.
    Applied to the pieces no camera saw, it keeps them from standing out as
    a different wallpaper or floor."""
    obj_path = Path(obj_path)
    kd, texture_mean, current = {}, {}, None
    mtl = obj_path.with_suffix(".mtl")
    for line in (mtl.read_text().splitlines() if mtl.exists() else []):
        words = line.split("#", 1)[0].split()
        if not words:
            continue
        if words[0] == "newmtl":
            current = words[1]
        elif words[0] == "Kd" and current:
            kd[current] = np.array(words[1:4], dtype=float)
        elif words[0] == "map_Kd" and current:
            image = obj_path.parent / " ".join(words[1:])
            if image.exists():
                texture_mean[current] = np.asarray(Image.open(image).convert("RGB"),
                                                   dtype=float).reshape(-1, 3).mean(axis=0) / 255.0
    images = {}
    for k in split["views"]:
        path = Path(originals) / f"camera{k}-original.png"
        if path.exists():
            images[k] = np.asarray(Image.open(path).convert("RGB"), dtype=float) / 255.0
    art, procedural, projected_area, total_area = {}, {}, {}, {}
    for piece, name, area, camera in zip(split["pieces"], split["materials"], split["areas"],
                                         assignment):
        total_area[name] = total_area.get(name, 0.0) + area
        if camera < 0 or camera not in images or name is None:
            continue
        view = split["views"][camera]
        xyz = piece[:, :3]
        centre = xyz.mean(axis=0)
        samples = np.vstack([centre[None], centre + (xyz - centre) * 0.7])
        screen = view.screen(view.view(samples))
        sx = np.clip(screen[:, 0].astype(int), 0, 319)
        sy = np.clip(screen[:, 1].astype(int), 0, 239)
        image = images[camera]
        sx = sx * image.shape[1] // 320
        sy = sy * image.shape[0] // 240
        colour = image[sy, sx].mean(axis=0)
        base = kd.get(name, np.ones(3)) * texture_mean.get(name, np.ones(3)) * \
            piece[:, 3:6].mean(axis=0)
        art[name] = art.get(name, 0.0) + colour * area
        procedural[name] = procedural.get(name, 0.0) + base * area
        projected_area[name] = projected_area.get(name, 0.0) + area
    tints = {}
    for name, area in projected_area.items():
        if area < min_share * total_area[name]:
            continue
        # A brightness factor with a bounded hue shift: per-channel ratios of
        # dark colours are noise, and a wood that turns cyan is worse than a
        # wood that is merely too light.
        ratio = art[name] / np.maximum(procedural[name], 1e-6)
        brightness = float(np.clip(ratio.mean(), *limits))
        tints[name] = brightness * np.clip(ratio / max(ratio.mean(), 1e-6), 0.75, 1.25)
    return tints


def box_axes(normal):
    """The two world axes a surface's tiled texture runs along (the runtime
    maps unprojected faces the same way): x/z on floors and ceilings, the
    wall's horizontal axis and up on walls."""
    if abs(normal[1]) >= 0.7071:
        return np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
    if abs(normal[0]) > abs(normal[2]):
        return np.array([0, 0, 1.0]), np.array([0, -1.0, 0])
    return np.array([1.0, 0, 0]), np.array([0, -1.0, 0])


def inside_polygon(points, polygon):
    """Even-odd test of (k, 2) points against a (n, 2) polygon."""
    x, y = points[:, 0][:, None], points[:, 1][:, None]
    x0, y0 = polygon[:, 0][None], polygon[:, 1][None]
    x1, y1 = np.roll(polygon[:, 0], -1)[None], np.roll(polygon[:, 1], -1)[None]
    crosses = ((y0 > y) != (y1 > y)) & \
        (x < x0 + (y - y0) * (x1 - x0) / np.where(y1 != y0, y1 - y0, 1e-9))
    return crosses.sum(axis=1) % 2 == 1


def fit_square(xyz, normal, view=None, sizes=(1600, 1200, 900, 700, 500, 350), slack=0.03,
               material_depth=None):
    """The largest box-axis-aligned square (side, origin, corner a, corner b
    in room space) on the plane of polygon `xyz`. Without a view it must lie
    inside the polygon; with one it may span neighbouring faces, as long as
    every sample of it is in that camera's frame and on the surface its depth
    map recorded (the builder cuts walls into ~600-unit faces, too small for
    a sharp exemplar on their own)."""
    a, b = box_axes(normal)
    c = np.cross(a, b)
    c /= np.linalg.norm(c)
    if abs(normal @ c) < 0.3:
        return None
    flat = np.stack([xyz @ a, xyz @ b], axis=1)
    offset = normal @ xyz[0]
    area = polygon_area(flat)
    lo, hi = flat.min(axis=0), flat.max(axis=0)
    grid = (np.arange(8) + 0.5) / 8
    if view is not None and material_depth is None:
        material_depth = view.depth

    def lift(u, v):
        point = u * a + v * b
        return point + c * (offset - normal @ point) / (normal @ c)

    def on_surface(u, v, side):
        uu, vv = np.meshgrid(u + grid * side, v + grid * side)
        points = np.array([lift(x, y) for x, y in zip(uu.ravel(), vv.ravel())])
        if not view.inside(points):
            return False
        local = view.view(points)
        screen = view.screen(local)
        sx = np.clip(screen[:, 0].astype(int), 0, 319)
        sy = np.clip(screen[:, 1].astype(int), 0, 239)
        # On the surface the camera saw, and that surface is this material
        # (`material_depth`: the camera's depth map of this material alone).
        depth = view.depth[sy, sx]
        own = material_depth[sy, sx]
        if not (np.isfinite(depth).all() and np.isfinite(own).all()):
            return False
        # Clear of silhouettes, where the reading and the art can disagree
        # by a few pixels: a square there takes in what stands beside the
        # surface, and the mirrored tile repeats it as an X across the room.
        if view.edges is not None and view.edges[sy, sx].any():
            return False
        return bool(((np.abs(local[:, 2] - depth) <= depth * slack + 20.0) &
                     (np.abs(own - depth) <= depth * slack + 20.0)).all())

    centre = flat.mean(axis=0)
    for side in sizes:
        if view is not None:
            for du, dv in ((0, 0), (-0.25, -0.25), (0.25, -0.25), (-0.25, 0.25), (0.25, 0.25)):
                u = centre[0] - side * (0.5 + du)
                v = centre[1] - side * (0.5 + dv)
                if on_surface(u, v, side):
                    return side, lift(u, v), lift(u + side, v), lift(u, v + side)
            continue
        if side * side > area:
            continue
        inset = side * 0.02
        for u in np.arange(lo[0] + inset, hi[0] - side - inset + 1e-6, side / 4):
            for v in np.arange(lo[1] + inset, hi[1] - side - inset + 1e-6, side / 4):
                square = np.array([[u, v], [u + side, v], [u + side, v + side], [u, v + side],
                                   [u + side / 2, v + side / 2]])
                if inside_polygon(square, flat).all():
                    return side, lift(u, v), lift(u + side, v), lift(u, v + side)
    return None


def _weighted_median(values, weights):
    order = np.argsort(values)
    cumulative = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(cumulative, cumulative[-1] / 2)])


def material_patches(split, assignment, originals, min_unseen=0.05, candidates=40,
                     max_hue=0.08, max_brightness=2.0, spread=600.0, reach=4000.0,
                     min_wall=1.0e6, max_patches=62, fade=450.0, max_variation=0.25,
                     max_edges=0.2, max_spot=0.06, min_texels=8.0, floor_limits=(0.35, 0.45, 20.0),
                     floor_hue=0.12, min_side=700.0, max_slope=0.12, shape_variation=0.2,
                     named_shade=0.8, light_hue=0.08, small_plane=1.5e6, facet_shade=0.6,
                     tile_hue=0.06):
    """Tiles of the room's own art for the pieces no camera saw.

    Every unseen piece of a material that the cameras also show gets a
    square of the original art (an exemplar) to tile: from its own wall where
    a camera sees that wall squarely and sharply - so the pattern's scale,
    colour and lighting carry on across the edge with the projected part -
    or, for small surfaces and walls no camera shows well, the material's
    best square anywhere. The runtime cuts each square out of the camera's
    background as loaded (HD when a pack provides it).

    Projected pieces that meet the tiled ones on the same wall get the tile
    as well and cross-fade into it, so the edge between art and tile is a
    gradient rather than a stepped line.

    Returns (patches, tiles, vertex_colours, fades): the exemplars, the patch
    index of every piece (-1 none; projected pieces with one are drawn over
    their tile), new colours for the tiled vertices (their lighting taken
    from the nearby projected art), and per-corner alpha of the fading
    projected pieces."""
    images = {}
    for k in split["views"]:
        path = Path(originals) / f"camera{k}-original.png"
        if path.exists():
            images[k] = np.asarray(Image.open(path).convert("RGB"), dtype=float) / 255.0
    pieces, areas, materials = split["pieces"], split["areas"], split["materials"]
    by_material, unseen, total = {}, {}, {}
    for index, (name, area, camera) in enumerate(zip(materials, areas, assignment)):
        if name is None:
            continue
        total[name] = total.get(name, 0.0) + area
        if camera < 0:
            unseen[name] = unseen.get(name, 0.0) + area
        elif camera in images:
            by_material.setdefault(name, []).append(index)
    patches, keys, material_depths, fades = [], {}, {}, {}
    tiles = np.full(len(pieces), -1, dtype=int)
    vertex_colours = {}
    grid = (np.arange(16) + 0.5) / 16
    planes = [_plane(pieces[i][:, :3]) for i in range(len(pieces))]
    room_centre = np.vstack([p[:, :3] for p in pieces]).mean(axis=0)

    def evaluate(i, name, art, min_facing):
        """(score, exemplar) for the best square around projected piece i."""
        view = split["views"][assignment[i]]
        xyz = pieces[i][:, :3]
        normal = planes[i][0]
        ray = xyz.mean(axis=0) - view.origin
        if abs(ray @ normal) / max(np.linalg.norm(ray), 1e-9) < min_facing:
            return None
        key = (view.index, name)
        if key not in material_depths:
            _, _, material_depths[key] = render(split["obj"], view.camera, return_depth=True,
                                                only_materials={name}, depth_only=True)
        fit = fit_square(xyz, normal, view, material_depth=material_depths[key])
        if fit is None:
            return None
        side, origin, corner_a, corner_b = fit
        if side < min_side:
            return None   # too little texture: mirrored, it repeats as a diamond pattern
        screen = view.screen(view.view(np.array([origin, corner_a, corner_b])))
        texels = min(np.linalg.norm(screen[1] - screen[0]), np.linalg.norm(screen[2] - screen[0]))
        # Floors and ceilings: seams and veins are their texture, so allow
        # them, but only from a square the camera shows large and sharp.
        level = abs(normal[1]) > 0.9
        variation_limit, edge_limit, texel_limit = floor_limits if level else (
            max_variation, max_edges, min_texels)
        if texels < texel_limit:
            return None   # a few blurred pixels of art: nothing to judge, nothing to tile
        # Sample the square: its mean colour, and how much its 4x4 block means
        # vary (a lamp, a painting or a hard shadow inside it would repeat
        # across every tile). Reject a square whose art is not the material:
        # its hue or brightness far from the material's typical look.
        uu, vv = np.meshgrid(grid, grid)
        points = origin + uu.reshape(-1, 1) * (corner_a - origin) + \
            vv.reshape(-1, 1) * (corner_b - origin)
        image = images[assignment[i]]
        sx, sy = _pixels(view, points, image)
        colours = image[sy, sx].reshape(16, 16, 3)
        blocks = colours.reshape(4, 4, 4, 4, 3).mean(axis=(1, 3)).mean(axis=2)
        variation = blocks.std() / max(blocks.mean(), 1e-3)
        mean = colours.reshape(-1, 3).mean(axis=0)
        hue = np.abs(mean / max(mean.sum(), 1e-6) - art / max(art.sum(), 1e-6)).sum()
        brightness = mean.sum() / max(art.sum(), 1e-6)
        if hue > (floor_hue if abs(normal[1]) > 0.9 else max_hue) or \
                not (1 / max_brightness < brightness < max_brightness):
            return None
        # A tile repeats mirrored across a whole surface: it must be texture,
        # not a scene. Reject squares holding a shape (a panel, a stripe of
        # carpet, a column's edge) - uneven blocks or strong luminance edges.
        luminance = colours.mean(axis=2)
        edges = (np.abs(np.diff(luminance, axis=0)).mean() +
                 np.abs(np.diff(luminance, axis=1)).mean()) / max(luminance.mean(), 1e-3)
        # A light-to-dark slope across the square (lamplight, a shadow's
        # edge) mirrors into diamonds and hourglasses on every column.
        uu, vv = np.meshgrid(grid - 0.5, grid - 0.5)
        design = np.stack([np.ones(256), uu.ravel(), vv.ravel()], axis=1)
        slope = np.linalg.lstsq(design, luminance.ravel(), rcond=None)[0][1:]
        if np.hypot(*slope) / max(luminance.mean(), 1e-3) > (0.2 if level else max_slope):
            return None
        # Strong edges with an even coarse level are texture (brick mortar,
        # floor joints); strong edges over uneven blocks are a shape.
        if variation > variation_limit or (edges > edge_limit and variation > shape_variation):
            return None
        # Nor a spot of another colour (a carpet's edge, a lamp's glow): any
        # lit 4x4 block whose chromaticity strays from the square's. Mirrored,
        # one spot becomes a row of diamonds across every column.
        cells = colours.reshape(4, 4, 4, 4, 3).mean(axis=(1, 3)).reshape(-1, 3)
        lit = cells[cells.mean(axis=1) > 0.2]
        if len(lit):
            chroma = lit / lit.sum(axis=1, keepdims=True)
            if np.abs(chroma - chroma.mean(axis=0)).sum(axis=1).max() > max_spot:
                return None
        score = texels * np.sqrt(side / 1000.0) / (1.0 + 4.0 * variation) / (1.0 + 10.0 * hue)
        return score, dict(material=name, camera=int(assignment[i]), side=float(side),
                           origin=origin, a=corner_a, b=corner_b, exemplar=mean)

    def ranked(indices, name, art, min_facing):
        found = [r for r in (evaluate(i, name, art, min_facing) for i in indices) if r is not None]
        return sorted(found, key=lambda r: -r[0])

    def best_of(indices, name, art, min_facing):
        found = ranked(indices, name, art, min_facing)
        return found[0][1] if found else None

    def chroma(colour):
        colour = np.asarray(colour, dtype=float)
        return colour / max(colour.sum(), 1e-6)

    def add(exemplar):
        key = (exemplar["camera"], tuple(np.round(exemplar["origin"], 1)), exemplar["side"])
        if key not in keys:
            if len(patches) >= max_patches:
                return -1
            keys[key] = len(patches)
            patches.append(exemplar)
        return keys[key]

    untiled = read_untiled(split["obj"])
    # Squares of art the reading names for a material (cut where the art
    # shows it best, the stair carpet from the rug it matches): they replace
    # the automatic choice, lit and faded like it.
    named = {}
    likes = {}
    for name, spec in read_paint_rules(split["obj"])[1].items():
        if "like" in spec:
            likes[name] = spec["like"]
            continue
        view, image = split["views"].get(spec["camera"]), images.get(spec["camera"])
        if view is None and spec["camera"] in split.get("cameras", {}):
            # A backdrop close-up is excluded from mesh projection but can
            # still provide original art for a named surface, such as a sign.
            view = View(split["cameras"][spec["camera"]],
                        np.full((240, 320), np.inf), set(), 1.0)
            path = Path(originals) / f"camera{spec['camera']}-original.png"
            if path.exists():
                image = np.asarray(Image.open(path).convert("RGB"), dtype=float) / 255.0
        if view is None or image is None:
            continue
        uu, vv = np.meshgrid(grid, grid)
        points = spec["origin"] + uu.reshape(-1, 1) * (spec["a"] - spec["origin"]) + \
            vv.reshape(-1, 1) * (spec["b"] - spec["origin"])
        sx, sy = _pixels(view, points, image)
        named[name] = dict(material=name, camera=spec["camera"], side=spec["side"], origin=spec["origin"],
                           a=spec["a"], b=spec["b"], exemplar=image[sy, sx].mean(axis=0))
    # Sharing a named square: settled before the automatic choice, which the
    # sharing material must not make for itself.
    for name, other in list(likes.items()):
        if other in named:
            named[name] = named[other]
            del likes[name]
    material_fades = read_material_fades(split["obj"])
    for name, indices in by_material.items():
        if name not in named and (name in untiled or unseen.get(name, 0.0) < min_unseen * total[name]):
            continue
        piece_colours = np.array([_mean_colour(pieces[i], split["views"][assignment[i]],
                                               images[assignment[i]]) for i in indices])
        centres = np.array([pieces[i][:, :3].mean(axis=0) for i in indices])
        weights = np.array([areas[i] for i in indices])
        # The material's typical look: the area-weighted median of its
        # projected pieces, so the few pieces where the reading and the art
        # disagree (a door painted where the mesh has wallpaper) do not count.
        art = np.array([_weighted_median(piece_colours[:, ch], weights) for ch in range(3)])
        # Pieces whose art is another colour (the floor under a rug, which the
        # rug a few units above paints red) do not light the tile.
        typical = np.abs(piece_colours / np.maximum(piece_colours.sum(axis=1, keepdims=True), 1e-6) -
                         art / max(art.sum(), 1e-6)).sum(axis=1) < light_hue
        # Candidates by how sharply their camera shows them (art pixels per
        # unit, capped by size): the largest pieces are often the farthest,
        # a few blurred pixels of art.
        sharp = {i: split["views"][assignment[i]].density(pieces[i][:, :3], areas[i]) *
                 min(areas[i], 2.5e6) for i in indices}
        # A few good squares from different parts of the room: each wall
        # without one of its own takes the one whose colour is closest to
        # the art around it, so a cool-lit aisle's tile stays in the aisle.
        pool = [named[name]] if name in named else \
            [r[1] for r in ranked(sorted(indices, key=lambda i: -sharp[i])[:candidates * 2], name, art, 0.5)[:6]]
        fallback = pool[0] if pool else None
        tiled = [i for i, (m, c) in enumerate(zip(materials, assignment)) if m == name and c < 0]
        walls = {}
        for i in tiled:
            walls.setdefault(_plane_key(planes[i]), []).append(i)
        for wall in sorted(walls.values(), key=lambda w: -sum(areas[i] for i in w)):
            # The projected pieces of this material on the same wall: the
            # exemplar's source when the wall is large, the lighting
            # reference, and the pieces that fade into the tile at the edge.
            same = [i for i in indices if _same_plane(planes[i], planes[wall[0]])]
            exemplar = None
            if name not in named and sum(areas[i] for i in wall) >= min_wall:
                # From the wall itself, even seen at a slant (as the projection
                # beside it is): matching that part matters more than a
                # square-on view.
                exemplar = best_of(sorted(same, key=lambda i: -sharp[i])[:12], name, art, 0.2)
            if exemplar is None and pool:
                centre = np.vstack([pieces[i][:, :3] for i in wall]).mean(axis=0)
                nearest = np.argsort(((centres - centre) ** 2).sum(axis=1))[:8]
                local = chroma(piece_colours[nearest].mean(axis=0))
                exemplar = min(pool, key=lambda e: np.abs(chroma(e["exemplar"]) - local).sum())
            if exemplar is None:
                continue
            index = add(exemplar)
            if index < 0 and fallback is not None:
                index = add(fallback)
            if index < 0:
                continue
            # Projected pieces near the tiled ones cross-fade into the tile:
            # alpha 0 where they meet it, 1 a `fade` further in, with the
            # tile drawn underneath.
            tiled_points = np.vstack([pieces[i][:, :3] for i in wall])
            blend = []
            for i in same:
                corners = pieces[i][:, :3]
                d2 = ((corners[:, None, :] - tiled_points[None, :, :]) ** 2).sum(axis=2).min(axis=1)
                distance = material_fades.get(name, fade)
                alpha = np.clip(np.sqrt(d2) / distance, 0.0, 1.0) if distance > 0 else np.ones(len(corners))
                if alpha.min() < 0.999:
                    blend.append(i)
                    fades[i] = alpha
            # Light the tile from the art itself: each vertex takes the
            # colour of the nearby projected pieces of this material on the
            # same wall (inverse square distance), fading to the material's
            # typical colour further away, over the exemplar's own colour.
            near = [k for k in (indices.index(i) for i in same) if typical[k]] or \
                [k for k in range(len(indices)) if typical[k]] or list(range(len(indices)))
            ref_centres, ref_colours = centres[near], piece_colours[near]
            lit = wall + blend
            records = [r for i in lit for r in split["vertex_records"][i]]
            points = np.vstack([pieces[i][:, :3] for i in lit])
            light = np.zeros((len(points), 3))
            for start in range(0, len(points), 2048):
                chunk = points[start:start + 2048]
                d2 = ((chunk[:, None, :] - ref_centres[None, :, :]) ** 2).sum(axis=2)
                w = 1.0 / (d2 + spread ** 2)
                w0 = 1.0 / reach ** 2
                light[start:start + 2048] = (w @ ref_colours + w0 * art) / (w.sum(axis=1) + w0)[:, None]
            # A named square's colour is the reading's choice: only its
            # brightness follows the art around it.
            factors = _light_factors(light, patches[index]["exemplar"], hue=0.0 if name in named else tile_hue)
            # A small upright face (a column's facet, a post's side) takes no
            # light of its own from the art beside it: shade it by how it
            # faces the middle of the room, so a tiled column reads round.
            normal = planes[wall[0]][0]
            if abs(normal[1]) < 0.5 and sum(areas[i] for i in wall) < small_plane:
                towards = room_centre - tiled_points.mean(axis=0)
                towards[1] = 0.0
                towards /= max(np.linalg.norm(towards), 1e-6)
                factors = factors * (facet_shade + (1.0 - facet_shade) * max(0.0, float(normal @ towards)))
            factors = factors * read_tile_brightness(split["obj"]).get(name, 1.0)
            for i in lit:
                tiles[i] = index
            for record, factor in zip(records, factors):
                vertex_colours[record] = (index, factor)
    # A material sharing another's tile (a stair's sides in the panelling of
    # the walls) takes the first square that material got.
    for name, other in likes.items():
        found = next((p for p in patches if p["material"] == other), named.get(other))
        if found is not None:
            named[name] = found
    # A named material with no projected art to light it from (no camera
    # paints it): every unseen piece takes the square as it is, the vertical
    # faces in the shade of the level ones.
    brightness = read_tile_brightness(split["obj"])
    for name, exemplar in named.items():
        rest = [i for i, (m, c) in enumerate(zip(materials, assignment)) if m == name and c < 0 and tiles[i] < 0]
        index = add(exemplar) if rest else -1
        if index < 0:
            continue
        for i in rest:
            tiles[i] = index
            shade = (1.0 if abs(planes[i][0][1]) > 0.9 else named_shade) * brightness.get(name, 1.0)
            for record in split["vertex_records"][i]:
                vertex_colours[record] = (index, np.full(3, shade))
    # Polished materials: every tiled facet shaded as metal by which way it
    # faces (the tile alone is one flat colour on every facet).
    for name in read_shiny(split["obj"]):
        for i in (i for i, m in enumerate(materials) if m == name and tiles[i] >= 0):
            normal = face_normal(pieces[i][:, :3])
            towards = room_centre - pieces[i][:, :3].mean(axis=0)
            towards[1] = 0.0
            towards /= max(np.linalg.norm(towards), 1e-6)
            shade = metal_shade(normal, towards)
            for record in split["vertex_records"][i]:
                if record in vertex_colours:
                    k, f = vertex_colours[record]
                    vertex_colours[record] = (k, np.asarray(f) * shade)
    # Vertex colours must stay in 0..1: each patch carries the scale.
    for index, patch in enumerate(patches):
        mine = [f for (k, f) in vertex_colours.values() if k == index]
        patch["tint"] = np.maximum(np.max(mine, axis=0), 1e-3) if mine else np.ones(3)
    colours = {r: f / patches[k]["tint"] for r, (k, f) in vertex_colours.items()}
    return patches, tiles, colours, fades


def _light_factors(light, exemplar, limits=(0.25, 8.0), hue=0.15):
    """Per vertex, the colour to multiply the exemplar's tile by to get the
    art's local colour: a brightness ratio and a hue correction bounded to
    +-15% (per-channel ratios of differently lit art swing the hue wildly,
    turning a beige wallpaper green and orange)."""
    exemplar = np.maximum(np.asarray(exemplar, dtype=float), 1e-3)
    light = np.maximum(light, 1e-4)
    brightness = np.clip(light.mean(axis=1) / exemplar.mean(), *limits)
    shift = (light / light.mean(axis=1, keepdims=True)) / (exemplar / exemplar.mean())
    return brightness[:, None] * np.clip(shift, 1.0 - hue, 1.0 + hue)


def _plane(xyz):
    normal = face_normal(xyz)
    return normal, float(normal @ xyz.mean(axis=0))


def _plane_key(plane):
    normal, offset = plane
    return tuple(np.round(normal * 8).astype(int)) + (int(round(offset / 150.0)),)


def _same_plane(p, q, angle=0.98, distance=150.0):
    return float(p[0] @ q[0]) >= angle and abs(p[1] - q[1]) <= distance


def _pixels(view, points, image):
    screen = view.screen(view.view(points))
    sx = np.clip((screen[:, 0] * image.shape[1] / 320).astype(int), 0, image.shape[1] - 1)
    sy = np.clip((screen[:, 1] * image.shape[0] / 240).astype(int), 0, image.shape[0] - 1)
    return sx, sy


def _mean_colour(piece, view, image):
    xyz = piece[:, :3]
    centre = xyz.mean(axis=0)
    sx, sy = _pixels(view, np.vstack([centre[None], centre + (xyz - centre) * 0.7]), image)
    return image[sy, sx].mean(axis=0)


def _material_bases(obj_path):
    """Per material, Kd times its texture's mean colour (what the runtime
    multiplies a procedural face's vertex colour and tint by)."""
    obj_path = Path(obj_path)
    kd, mean, current = {}, {}, None
    mtl = obj_path.with_suffix(".mtl")
    with open(obj_path) as handle:
        for line in handle:
            if line.startswith("mtllib "):
                mtl = obj_path.parent / line.split(None, 1)[1].strip()
                break
            if line.startswith("f "):
                break
    for line in (mtl.read_text().splitlines() if mtl.exists() else []):
        words = line.split("#", 1)[0].split()
        if not words:
            continue
        if words[0] == "newmtl":
            current = words[1]
        elif words[0] == "Kd" and current:
            kd[current] = np.array(words[1:4], dtype=float)
        elif words[0] == "map_Kd" and current:
            image = obj_path.parent / " ".join(words[1:])
            if image.exists():
                mean[current] = np.asarray(Image.open(image).convert("RGB"),
                                           dtype=float).reshape(-1, 3).mean(axis=0) / 255.0
    return {name: kd.get(name, np.ones(3)) * mean.get(name, np.ones(3)) for name in set(kd) | set(mean)}


def procedural_lighting(split, assignment, tiles, originals, gains=None, spread=700.0,
                        reach=5000.0, max_tint=4.0):
    """Light the faces no camera paints (and no tile covers) from the art.

    The procedural material stands in for a surface the cameras never
    showed; its brightness should follow the art's lighting around it - the
    lamp-lit end of a corridor, the shadow under a gallery - not one flat
    level. Each vertex takes the colour of the nearby projected pieces of its
    material (inverse square distance, fading to the material's typical art
    colour further away). Returns (vertex colours by OBJ record, tints)."""
    bases = _material_bases(split["obj"])
    images = {}
    for k in split["views"]:
        path = Path(originals) / f"camera{k}-original.png"
        if path.exists():
            images[k] = np.asarray(Image.open(path).convert("RGB"), dtype=float) / 255.0
    pieces, materials, areas = split["pieces"], split["materials"], split["areas"]
    gains = gains or {}
    seen, unseen = {}, {}
    for i, (name, camera) in enumerate(zip(materials, assignment)):
        if name is None or name not in bases:
            continue
        if camera >= 0 and int(camera) in images:
            seen.setdefault(name, []).append(i)
        elif camera < 0 and (tiles is None or tiles[i] < 0):
            unseen.setdefault(name, []).append(i)
    colours, tints = {}, {}
    for name, members in unseen.items():
        refs = seen.get(name)
        if not refs:
            continue
        ref_colours = np.array([_mean_colour(pieces[i], split["views"][int(assignment[i])],
                                             images[int(assignment[i])]) *
                                np.asarray(gains.get(int(assignment[i]), (1.0, 1.0, 1.0)))
                                for i in refs])
        ref_centres = np.array([pieces[i][:, :3].mean(axis=0) for i in refs])
        weights = np.array([areas[i] for i in refs])
        typical = np.array([_weighted_median(ref_colours[:, ch], weights) for ch in range(3)])
        records = [r for i in members for r in split["vertex_records"][i]]
        points = np.vstack([pieces[i][:, :3] for i in members])
        light = np.zeros((len(points), 3))
        for start in range(0, len(points), 2048):
            chunk = points[start:start + 2048]
            d2 = ((chunk[:, None, :] - ref_centres[None, :, :]) ** 2).sum(axis=2)
            w = 1.0 / (d2 + spread ** 2)
            w0 = 1.0 / reach ** 2
            light[start:start + 2048] = (w @ ref_colours + w0 * typical) / (w.sum(axis=1) + w0)[:, None]
        factors = _light_factors(light, bases[name])
        tint = np.clip(np.max(factors, axis=0), 1e-3, max_tint)
        tints[name] = tint
        for record, factor in zip(records, factors):
            colours[record] = np.clip(factor / tint, 0.0, 1.0)
    return colours, tints


TILE_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def write_proj(path, assignment, tints=None, patches=None, tiles=None, fades=None, corners=None,
               gains=None):
    text = "".join(DIGITS[c] if 0 <= c < len(DIGITS) else "-" for c in assignment)
    lines = [f"proj1 {len(assignment)}", text]
    for name, tint in sorted((tints or {}).items()):
        lines.append("tint %s %.3f %.3f %.3f" % (name, *tint))
    for camera, gain in sorted((gains or {}).items()):
        lines.append("gain %d %.3f %.3f %.3f" % (camera, *gain))
    for index, patch in enumerate(patches or []):
        lines.append("patch %d %s %d %.0f %s %s %s %.3f %.3f %.3f" % (
            index, patch["material"], patch["camera"], patch["side"],
            *(" ".join("%.1f" % x for x in patch[key]) for key in ("origin", "a", "b")),
            *patch["tint"]))
    if patches:
        lines.append("tiles " + "".join(TILE_DIGITS[t] if t >= 0 else "-" for t in tiles))
    if fades:
        # One digit per face corner, in face order: alpha 0-9 (9 = opaque).
        lines.append("fade " + "".join(
            "".join(str(int(a * 9 + 0.5)) for a in fades[i]) if i in fades else "9" * n
            for i, n in enumerate(corners)))
    Path(path).write_text("\n".join(lines) + "\n")


def preview_obj(obj_path, rdt_path, assignment, originals, out_dir):
    """A copy of the mesh whose assigned faces carry projected UVs into the
    original backgrounds, for checking with room3d_preview from any camera."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    vertices = read_vertices(obj_path)
    cameras = {c["index"]: c for c in art_cameras(rdt_path, obj_path)}
    screens = {k: project(vertices, cam)[1] for k, cam in cameras.items()}
    lines = Path(obj_path).read_text().splitlines()
    name = Path(obj_path).stem
    mtl_src = Path(obj_path).with_suffix(".mtl")
    out_lines, face_index, vt_count, material, switched = [], 0, 0, None, False
    for line in lines:
        if line.startswith("usemtl "):
            material, switched = line, False
        if line.startswith("mtllib "):
            out_lines.append(f"mtllib {name}_proj.mtl")
            continue
        if line.startswith("vt "):
            vt_count += 1
        elif line.startswith("f "):
            if switched and material:
                out_lines.append(material)
                switched = False
            cam = assignment[face_index]
            face_index += 1
            if cam >= 0:
                refs = []
                for ref in line.split()[1:]:
                    vi = int(ref.split("/")[0]) - 1
                    sx, sy = screens[cam][vi]
                    vt_count += 1
                    out_lines.append(f"vt {sx / 320.0:.5f} {1.0 - sy / 240.0:.5f}")
                    refs.append(f"{vi + 1}/{vt_count}")
                out_lines.append(f"usemtl proj{cam}")
                out_lines.append("f " + " ".join(refs))
                switched = True
                continue
        out_lines.append(line)
    (out_dir / f"{name}_proj.obj").write_text("\n".join(out_lines) + "\n")
    mtl = mtl_src.read_text() if mtl_src.exists() else ""
    for k in sorted(set(int(c) for c in assignment if c >= 0)):
        src = Path(originals) / f"camera{k}-original.png"
        Image.open(src).convert("RGB").save(out_dir / f"proj{k}.png")
        mtl += f"\nnewmtl proj{k}\nKd 1 1 1\nmap_Kd proj{k}.png\n"
    (out_dir / f"{name}_proj.mtl").write_text(mtl)
    for texture in Path(obj_path).parent.glob("*.png"):
        target = out_dir / texture.name
        if not target.exists() and not texture.name.startswith("preview"):
            target.write_bytes(texture.read_bytes())
    sidecar = Path(obj_path).with_suffix(".cameras")
    if sidecar.exists():
        (out_dir / f"{name}_proj.cameras").write_text(sidecar.read_text())
    return out_dir / f"{name}_proj.obj"


def tint_mtl(path, tints):
    """Multiply the tinted materials' Kd in an MTL (preview only; the game
    reads the tints from the .proj)."""
    if not path.exists():
        return
    out, current, seen_kd = [], None, set()
    def close():
        if current in tints and current not in seen_kd:
            out.append("Kd %.3f %.3f %.3f" % tuple(tints[current]))
    for line in path.read_text().splitlines():
        words = line.split()
        if words and words[0] == "newmtl":
            close()
            current = words[1]
        elif words and words[0] == "Kd" and current in tints:
            kd = np.array(words[1:4], dtype=float) * tints[current]
            line = "Kd %.3f %.3f %.3f" % tuple(kd)
            seen_kd.add(current)
        out.append(line)
    close()
    path.write_text("\n".join(out) + "\n")


def drop_foreign_art(split, assignment, floor=1.2, spread=3.0):
    """Unassign projected pieces whose art is far brighter or darker than
    their material usually looks: something the reading lacks or misplaces
    stands in front of that surface in the camera's view (a pale column over
    dark panelling) and would be painted onto it. "Far" is beyond `spread`
    robust deviations of the material's own log-brightness (so lamplit
    plaster or a patterned carpet keep their range) and never less than
    `floor` (a factor of e^1.2 = 3.3). The pieces fall back to the
    material's tile. Returns how many were dropped."""
    pieces, materials, areas = split["pieces"], split["materials"], split["areas"]
    by_material = {}
    for i, (name, camera) in enumerate(zip(materials, assignment)):
        view = split["views"].get(int(camera))
        if name is not None and view is not None and view.image is not None:
            by_material.setdefault(name, []).append(i)
    dropped = 0
    for name, indices in by_material.items():
        if len(indices) < 8:
            continue
        light = np.log(np.array([split["views"][int(assignment[i])].colour(pieces[i][:, :3]).mean()
                                 for i in indices]) + 0.02)
        weights = np.array([areas[i] for i in indices])
        centre = _weighted_median(light, weights)
        deviation = 1.4826 * _weighted_median(np.abs(light - centre), weights)
        limit = max(floor, spread * deviation)
        for i, value in zip(indices, light):
            if abs(value - centre) > limit:
                assignment[i] = -1
                dropped += 1
    return dropped


# Objects that read as one thing take their art from one camera
# (docs/ROOM3D_QUALITY_PLAN.md 4.1): every original was lit and drawn for its
# own shot, so a door or a column painted half from one camera and half from
# another is torn along the seam. Surfaces that no single camera covers (the
# shell, galleries, rugs, wainscot bands) keep per-piece cameras.
ONE_CAMERA_EXEMPT_PREFIXES = ("wall.", "zone.", "slab.", "enclosure")
ONE_CAMERA_EXEMPT_KINDS = {"rug", "wall_band", "floor", "void"}
# Round or wrapping architecture (columns, arches, friezes, piers): no camera
# paints more than its front, and the art's half meets the tile's half in a
# seam down the shaft or across the arch. They are tiled whole from their
# material's square of art and shaded by the builder's lighting instead.
WHOLE_TILE_KINDS = {"column", "arch", "frieze", "pilaster", "pier"}


def object_cameras(split, assignment):
    """Repaint each object from the one camera that can paint most of it;
    its pieces that camera cannot paint are left to the tiles. Returns how
    many pieces changed."""
    settings = split["settings"]
    views = split["views"]
    material_sharpness = read_material_sharpness(split["obj"])
    material_facing = read_material_facing(split["obj"])
    material_cameras = read_material_cameras(split["obj"])
    edge_exemptions = read_material_edge_exemptions(split["obj"])
    pieces, areas, labels = split["pieces"], split["areas"], split.get("labels") or []
    members, kinds = {}, {}
    for i, label in enumerate(labels):
        if label:
            kinds[label[0]] = label[1]
        if not label or label[0].startswith(ONE_CAMERA_EXEMPT_PREFIXES) or label[1] in ONE_CAMERA_EXEMPT_KINDS \
                or label[1].startswith("wall-"):
            continue
        members.setdefault(label[0], []).append(i)

    def able(i):
        xyz = pieces[i][:, :3]
        material = split["materials"][i]
        sharp = material_sharpness.get(material, settings["min_sharpness"])
        facing = material_facing.get(material, settings["min_facing"])
        normal, centre = face_normal(xyz), xyz.mean(axis=0)
        allowed = material_cameras.get(material)
        out = []
        for view in views.values():
            if allowed is not None and view.index not in allowed:
                continue
            if split["groups"][i] & view.hides:
                continue
            ray = centre - view.origin
            ray /= max(np.linalg.norm(ray), 1e-9)
            if abs(ray @ normal) < facing or not view.inside(xyz):
                continue
            if view.density(xyz, areas[i]) < settings["min_density"] or view.sharpness(xyz) < sharp:
                continue
            if view.index == assignment[i] or view.visible(xyz, settings["depth_slack"], material not in edge_exemptions):
                out.append(view.index)
        return out

    changed = 0
    for label, idx in members.items():
        painted = [i for i in idx if assignment[i] >= 0]
        if not painted:
            if kinds.get(label) in WHOLE_TILE_KINDS:
                split.setdefault("art_light", {})[label] = (None, list(idx))
            continue
        options = {i: able(i) for i in painted}
        cover = {}
        for i in painted:
            for camera in options[i]:
                cover[camera] = cover.get(camera, 0.0) + areas[i]
        if not cover:
            continue
        best = max(cover, key=lambda c: (cover[c], -c))
        # A flat thing (door, painting, window) half art and half tile reads
        # as torn too: unless its camera covers most of it, it is all tile.
        if kinds.get(label) in WHOLE_TILE_KINDS:
            # Remember how bright its art was where cameras saw it, so the
            # tiled object can be lit to match (art_lighting).
            lum, weight = 0.0, 0.0
            for i in painted:
                view = views[int(assignment[i])]
                if view.image is None:
                    continue
                xyz = pieces[i][:, :3]
                v = view.view(np.vstack([xyz.mean(axis=0)[None], xyz.mean(axis=0) + (xyz - xyz.mean(axis=0)) * 0.8]))
                if (v[:, 2] <= 0).any():
                    continue
                sxy = view.screen(v)
                sx = np.clip(sxy[:, 0], 0, view.image.shape[1] - 1).astype(int)
                sy = np.clip(sxy[:, 1], 0, view.image.shape[0] - 1).astype(int)
                rgb = view.image[sy, sx]
                lum += float((rgb @ np.array([0.299, 0.587, 0.114])).mean()) * areas[i]
                weight += areas[i]
            split.setdefault("art_light", {})[label] = (lum / weight if weight > 0 else None, list(idx))
            best = None
        flat = label.startswith(("door.", "painting.", "window."))
        if flat and best is not None:
            # Judged on the object's face: its main material (the leaf, the
            # glass, the canvas, not the frame), which its camera must cover
            # almost whole.
            by_material = {}
            for i in idx:
                by_material.setdefault(split["materials"][i], []).append(i)
            face = max(by_material.values(), key=lambda members: sum(areas[i] for i in members))
            total = sum(areas[i] for i in face)
            covered = sum(areas[i] for i in face if assignment[i] >= 0 and best in options.get(i, ()))
            if covered < 0.75 * total:
                best = None
        for i in painted:
            target = best if best is not None and best in options[i] else -1
            if assignment[i] != target:
                assignment[i] = target
                changed += 1
    return changed


def normalise_tile_colours(split, records, patches, tiles):
    """The runtime rejects a mesh whose vertex colours leave 0..1 (the room
    then loads no mesh at all): move any excess of a tile's vertex colours
    into that tile's tint (allowed up to 16)."""
    by_patch = {}
    for i, t in enumerate(tiles if tiles is not None else []):
        if t >= 0:
            by_patch.setdefault(int(t), []).extend(split["vertex_records"][i])
    for index, recs in by_patch.items():
        peak = 0.0
        for r in recs:
            peak = max(peak, *(float(c) for c in records[r].split()[4:7]))
        if peak <= 1.0:
            continue
        for r in recs:
            words = records[r].split()
            records[r] = "v %s %s %s %.4f %.4f %.4f" % (*words[1:4], *(float(c) / peak for c in words[4:7]))
        patches[index]["tint"] = np.minimum(np.asarray(patches[index]["tint"], float) * peak, 16.0)
    # Any other vertex (procedural) is clamped: nothing may leave 0..1.
    for k, line in enumerate(records):
        if line.startswith("v "):
            words = line.split()
            if len(words) >= 7 and any(float(c) > 1.0 or float(c) < 0.0 for c in words[4:7]):
                records[k] = "v %s %s %s %.4f %.4f %.4f" % (*words[1:4], *(min(1.0, max(0.0, float(c))) for c in words[4:7]))


def art_lighting(split, records, patches, tiles, limits=(0.4, 6.0)):
    """Scale the vertex colours of objects tiled whole (WHOLE_TILE_KINDS) so
    their tile shows as bright as the art showed them: the runtime draws a
    tile times the vertex colour times the patch tint, and the builder's
    vertex lighting alone (dim under a gallery) left white marble columns
    dark grey. The builder's shading across the object is kept."""
    lit = 0
    views = split["views"]
    factors, unseen = [], []
    for label, (art_lum, idx) in split.get("art_light", {}).items():
        tiled = [i for i in idx if tiles is not None and i < len(tiles) and tiles[i] >= 0]
        if not tiled:
            continue
        if art_lum is None:           # no camera saw it: lit like the others, below
            unseen.append(tiled)
            continue
        rendered, weight = 0.0, 0.0
        for i in tiled:
            patch = patches[tiles[i]]
            view = views.get(patch["camera"])
            if view is None or view.image is None:
                continue
            corners = np.array([patch["origin"], patch["a"], patch["b"]], dtype=float)
            grid = [corners[0] + s * (corners[1] - corners[0]) + t * (corners[2] - corners[0])
                    for s in (0.2, 0.5, 0.8) for t in (0.2, 0.5, 0.8)]
            v = view.view(np.array(grid))
            if (v[:, 2] <= 0).any():
                continue
            sxy = view.screen(v)
            sx = np.clip(sxy[:, 0], 0, view.image.shape[1] - 1).astype(int)
            sy = np.clip(sxy[:, 1], 0, view.image.shape[0] - 1).astype(int)
            tile_lum = float((view.image[sy, sx] @ np.array([0.299, 0.587, 0.114])).mean())
            vc = np.array([[float(x) for x in records[r].split()[4:7]] for r in split["vertex_records"][i]])
            tint = float(np.mean(patch["tint"]))
            area = split["areas"][i]
            rendered += tile_lum * tint * float(vc.mean()) * area
            weight += area
        if weight <= 0 or rendered <= 0:
            continue
        factor = float(np.clip(art_lum / (rendered / weight), *limits))
        factors.append(factor)
        unseen.append(tiled)
    # One factor for the whole room's architecture (the median of what each
    # seen object needs): measured one by one, objects the art shows in
    # shadow came out charcoal next to white neighbours of the same marble.
    if factors:
        factor = float(np.median(factors))
        for tiled in unseen:
            for i in tiled:
                for r in split["vertex_records"][i]:
                    words = records[r].split()
                    colour = [min(4.0, float(c) * factor) for c in words[4:7]]
                    records[r] = "v %s %s %s %.4f %.4f %.4f" % (*words[1:4], *colour)
            lit += 1
    return lit


def coherent_cameras(split, assignment, agree=0.45):
    """Paint each wall, floor or ceiling plane from as few cameras as
    possible: every original was lit for its own shot, so where a plane
    switches camera piece by piece the art steps from light to dark in a
    staircase. Per plane, cameras are ranked by the area they can paint
    (whole pieces they see, unhidden, facing, sharp enough); each piece then
    takes the best-ranked camera that can paint it. Returns how many
    pieces changed camera."""
    settings = split["settings"]
    views = list(split["views"].values())
    material_cameras = read_material_cameras(split["obj"])
    material_sharpness = read_material_sharpness(split["obj"])
    edge_exemptions = read_material_edge_exemptions(split["obj"])
    material_facing = read_material_facing(split["obj"])
    pieces, areas = split["pieces"], split["areas"]
    able = {}
    for i, camera in enumerate(assignment):
        if camera < 0:
            continue
        xyz = pieces[i][:, :3]
        sharpness = material_sharpness.get(split["materials"][i], settings["min_sharpness"])
        facing = material_facing.get(split["materials"][i], settings["min_facing"])
        normal, centre = face_normal(xyz), xyz.mean(axis=0)
        options = []
        for view in views:
            allowed = material_cameras.get(split["materials"][i])
            if allowed is not None and view.index not in allowed:
                continue
            if split["groups"][i] & view.hides:
                continue
            ray = centre - view.origin
            ray /= max(np.linalg.norm(ray), 1e-9)
            if abs(ray @ normal) < facing or not view.inside(xyz):
                continue
            if view.density(xyz, areas[i]) < settings["min_density"] or \
                    view.sharpness(xyz) < sharpness:
                continue
            if view.index == camera or view.visible(xyz, settings["depth_slack"],
                                                    split["materials"][i] not in edge_exemptions):
                options.append(view.index)
        able[i] = options
    by_plane = {}
    for i in able:
        by_plane.setdefault(_plane_key(_plane(pieces[i][:, :3])), []).append(i)
    changed = 0
    for members in by_plane.values():
        cover = {}
        for i in members:
            for camera in able[i]:
                cover[camera] = cover.get(camera, 0.0) + areas[i]
        for i in members:
            xyz = pieces[i][:, :3]
            current = split["views"][int(assignment[i])]
            ranked = sorted(able[i], key=lambda c: (-cover[c], c != assignment[i]))
            for camera in ranked:
                if camera == assignment[i]:
                    break
                # Only where the two cameras show the same thing here: a camera
                # whose art has something else in front (a pillar the reading
                # misplaces) keeps its hands off this piece.
                view = split["views"][camera]
                if current.image is None or view.image is None or \
                        colour_difference(view.colour(xyz), current.colour(xyz)) < agree:
                    assignment[i] = camera
                    changed += 1
                    break
    return changed


def camera_gains(split, assignment, depth_slack=0.03, limits=(0.75, 1.35), prior=0.05,
                 max_chroma=0.06):
    """Per-camera brightness gains that even out the originals' exposures.

    Each pre-rendered background was exposed on its own, so a wall painted
    by two cameras steps from lighter to darker art at the seam. Where two
    cameras both see a projected piece whole and agree on its colour (the
    same surface, nothing in front), the ratio of their brightness there is
    their exposure ratio; least squares over all such pairs (log space, a
    weak pull toward 1) gives each camera's gain. Brightness only - per
    channel ratios of differently lit art swing the hue (a green wallpaper
    turned pink). The runtime multiplies a camera's projected faces by it
    ("gain" lines, the same factor on r, g and b)."""
    views = [v for v in split["views"].values() if v.image is not None]
    if len(views) < 2:
        return {}
    index = {v.index: k for k, v in enumerate(views)}
    rows, values = [], []
    for i, camera in enumerate(assignment):
        if camera < 0 or int(camera) not in index:
            continue
        xyz = split["pieces"][i][:, :3]
        seen = [v for v in views if v.inside(xyz) and v.visible(xyz, depth_slack)]
        if len(seen) < 2:
            continue
        colours = {v.index: v.colour(xyz) for v in seen}
        weight = np.sqrt(max(split["areas"][i], 1.0))
        first = seen[0].index
        a = colours[first]
        for other in seen[1:]:
            b = colours[other.index]
            chroma = np.abs(a / max(a.sum(), 1e-6) - b / max(b.sum(), 1e-6)).sum()
            if chroma > max_chroma:
                continue
            rows.append((index[first], index[other.index], weight))
            values.append(np.log(b.mean() + 0.02) - np.log(a.mean() + 0.02))
    if not rows:
        return {}
    n = len(views)
    a = np.zeros((len(rows) + n, n))
    b = np.zeros(len(rows) + n)
    for k, ((p, q, w), value) in enumerate(zip(rows, values)):
        # gain_p * art_p = gain_q * art_q  ->  g_p - g_q = log art_q - log art_p
        a[k, p], a[k, q], b[k] = w, -w, w * value
    total = sum(w for _, _, w in rows)
    a[len(rows):, :] = np.eye(n) * prior * total / n
    solution = np.linalg.lstsq(a, b, rcond=None)[0]
    solution -= np.median(solution)
    gains = {}
    for view, g in zip(views, solution):
        gain = float(np.clip(np.exp(g), *limits))
        if abs(gain - 1.0) > 0.02:
            gains[view.index] = (gain, gain, gain)
    return gains


def unpainted_records(obj_path, rules_path):
    """What `assign` returns for a mesh whose every material refuses projected
    art (static paint): each face whole, on its own vertices, no camera.
    None when some material takes art. `rules_path`: the mesh whose .cameras
    sidecar holds the paint rules."""
    unpainted, material = read_paint_rules(rules_path)[0], None
    records, corners, positions, texcoords = [], [], [], []
    for line in obj_path.read_text().splitlines():
        if line.startswith("v "):
            words = line.split()
            shade = [float(x) for x in words[4:7]] if len(words) >= 7 else (1.0, 1.0, 1.0)
            positions.append("v %s %s %s %.4f %.4f %.4f" % (*words[1:4], *shade))
        elif line.startswith("vt "):
            texcoords.append("vt %.5f %.5f" % tuple(float(x) for x in line.split()[1:3]))
        elif line.startswith("f "):
            if material not in unpainted:
                return None
            first, refs = sum(corners[-1:]), []
            for number, ref in enumerate(line.split()[1:], first + 1):
                fields = ref.split("/")
                records.append(positions[int(fields[0]) - 1])
                records.append(texcoords[int(fields[1]) - 1] if len(fields) > 1 and fields[1] else "vt 0.00000 0.00000")
                refs.append(f"{number}/{number}")
            records.append("f " + " ".join(refs))
            corners.append(first + len(refs))          # running total, made counts below
        else:
            if line.startswith("usemtl "):
                material = line.split(None, 1)[1].strip()
            records.append(line)
    return records, [b - a for a, b in zip([0] + corners, corners)]


def split_and_assign(obj, rdt, originals=None, skip=(), min_density=0.000015):
    """Split the builder's mesh (kept as roomSRRV.base.obj, so a rerun starts
    from it again) and assign cameras. Returns (OBJ lines, assignment, tints, (patches, tiles, fades, corners))."""
    obj = Path(obj)
    base = obj.with_suffix(".base.obj")
    if not obj.read_text().startswith(SPLIT_MARKER):
        base.write_bytes(obj.read_bytes())
    whole = unpainted_records(base, obj)
    if whole is not None:
        records, corners = whole
        print(f"{obj.name}: 0/{len(corners)} pieces projected, every material keeps its own texture", flush=True)
        return records, np.full(len(corners), -1), {}, ([], None, {}, corners, {})
    work = obj.with_name(obj.stem + ".work.obj")
    work.write_bytes(base.read_bytes())
    if obj.with_suffix(".cameras").exists():
        work.with_suffix(".cameras").write_bytes(obj.with_suffix(".cameras").read_bytes())
    try:
        overrides = {k: v for k, v in read_projection_settings(work).items()
                     if k in ("min_sharpness", "min_facing", "min_density")}
        if overrides:
            print(f"{obj.name}: projection settings {overrides}", flush=True)
        records, assignment, coverage, split = assign(work, rdt, skip, **{"min_density": min_density,
                                                      "originals": originals, **overrides})
        changed = coherent_cameras(split, assignment)
        if changed:
            print(f"{obj.name}: {changed} pieces moved to their plane's main camera", flush=True)
        before_objects = assignment.copy()   # the art each material showed, for its tint
        moved = object_cameras(split, assignment)
        if moved:
            print(f"{obj.name}: {moved} pieces moved to their object's one camera", flush=True)
        if originals:
            dropped = drop_foreign_art(split, assignment)
            if dropped:
                print(f"{obj.name}: {dropped} pieces kept off foreign art", flush=True)
        gains = camera_gains(split, assignment) if originals else {}
        tints = material_tints(work, split, before_objects, originals) if originals else {}
        tile_settings = {k[5:]: v for k, v in read_projection_settings(work).items()
                         if k in ("tile_max_variation", "tile_shape_variation", "tile_max_slope",
                                  "tile_max_edges", "tile_fade")}
        patches, tiles, colours, fades = (material_patches(split, assignment, originals, **tile_settings)
                                          if originals else ([], None, {}, {}))
        if originals:
            lit, lit_tints = procedural_lighting(split, assignment, tiles, originals, gains)
            colours = {**lit, **colours}
            tints = {**tints, **lit_tints}
        for index, colour in colours.items():
            words = records[index].split()
            records[index] = "v %s %s %s %.4f %.4f %.4f" % (*words[1:4], *colour)
        if originals and patches:
            lit_objects = art_lighting(split, records, patches, tiles)
            if lit_objects:
                print(f"{obj.name}: {lit_objects} tiled objects lit to match their art", flush=True)
            normalise_tile_colours(split, records, patches, tiles)
    finally:
        for suffix in (".obj", ".cameras"):
            work.with_suffix(suffix).unlink(missing_ok=True)
    covered = int((assignment >= 0).sum())
    print(f"{obj.name}: {covered}/{len(assignment)} pieces projected, "
          f"{coverage:.0%} of the surface", flush=True)
    corners = [len(piece) for piece in split["pieces"]]
    if gains:
        print(f"{obj.name}: camera gains " + ", ".join(
            f"{k}: {g[0]:.2f}/{g[1]:.2f}/{g[2]:.2f}" for k, g in sorted(gains.items())), flush=True)
    return records, assignment, tints, (patches, tiles, fades, corners, gains)


def project_room(obj, rdt, originals=None, skip=(), min_density=0.000015):
    """Replace the built mesh with its split version and write the .proj."""
    obj = Path(obj)
    records, assignment, tints, patches = split_and_assign(obj, rdt, originals, skip, min_density)
    obj.write_text("\n".join([SPLIT_MARKER] + records) + "\n")
    write_proj(obj.with_suffix(".proj"), assignment, tints, *patches)
    return obj.with_suffix(".proj")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("assign", "preview"):
        p = sub.add_parser(name)
        p.add_argument("obj", type=Path)
        p.add_argument("--rdt", type=Path, required=True)
        p.add_argument("--skip", type=int, nargs="*", default=[])
        p.add_argument("--min-density", type=float, default=0.000015)
        p.add_argument("--originals", type=Path, required=(name == "preview"),
                       help="camera*-original.png of the room: material tints for unseen faces")
        if name == "preview":
            p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "assign":
        project_room(args.obj, args.rdt, args.originals, args.skip, args.min_density)
        return
    records, assignment, tints, _ = split_and_assign(args.obj, args.rdt, args.originals,
                                                  args.skip, args.min_density)
    out = args.out / args.obj.name
    args.out.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(records) + "\n")
    for suffix in (".mtl", ".cameras"):
        if args.obj.with_suffix(suffix).exists():
            out.with_suffix(suffix).write_bytes(args.obj.with_suffix(suffix).read_bytes())
    tint_mtl(out.with_suffix(".mtl"), tints)
    for texture in args.obj.parent.glob("*.png"):
        if not texture.name.startswith("preview"):
            (args.out / texture.name).write_bytes(texture.read_bytes())
    print(preview_obj(out, args.rdt, assignment, args.originals, args.out / "proj"))


if __name__ == "__main__":
    main()
