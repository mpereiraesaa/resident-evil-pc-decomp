#!/usr/bin/env python3
"""Plan and audit an RE1_QA play-test walk through one Room3D room.

The room's walkable ground is where the built mesh has floor at ground level
and the original RDT collision leaves room for the player. On a grid over it
this tool

- checks every point the original game lets the player stand on against the
  mesh: a wall, door or piece of furniture inside the player's body there is
  something he would visibly walk through (the original collision does not
  know about the mesh);
- checks every original collision box against the mesh: a box with nothing
  of the mesh standing in it is an invisible wall in the 3D view;
- orders the points into a walk from the arrival point (nearest next point,
  preferring straight legs no collision box crosses) and writes the plan the
  game's QA autopilot follows (src/game/QaMode.cpp).

    qa_plan.py room1090.obj --rdt ROOM1090.RDT --start 24400 2700 \\
        --plan plan.txt --report audit.json
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from survey_room3d import survey  # noqa: E402

PLAYER_RADIUS = 250.0     # body radius checked against the mesh
CLEARANCE = 700.0         # waypoints keep this far from collision boxes (player radius ~440)
PATH_CLEARANCE = 600.0    # routes between them keep this far
INSPECTION_CLEARANCE = 500.0  # room collision pushes Chris ~440 units from a wall
BODY = (150.0, 1700.0)    # body height span above the floor (room y is -up)
GROUND = 120.0            # floor triangles within this of y = 0


def load_mesh(path):
    """Triangles (n, 3, 3) and the group and material of each."""
    vertices, triangles, groups, materials = [], [], [], []
    group, material = "", ""
    for line in Path(path).read_text().splitlines():
        if line.startswith("v "):
            vertices.append([float(v) for v in line.split()[1:4]])
        elif line.startswith("g "):
            group = line.split()[1] if len(line.split()) > 1 else ""
        elif line.startswith("usemtl "):
            material = line.split()[1]
        elif line.startswith("f "):
            if group == "void":
                continue   # the dark enclosure around the room (room3d_reading.py)
            refs = [int(r.split("/")[0]) - 1 for r in line.split()[1:]]
            for i in range(1, len(refs) - 1):
                triangles.append([vertices[refs[0]], vertices[refs[i]], vertices[refs[i + 1]]])
                groups.append(group)
                materials.append(material)
    return np.array(triangles, dtype=float), np.array(groups), np.array(materials)


def floor_level(triangles):
    """The room's main floor height: the y with the most horizontal area
    (most rooms stand at 0, some lower or higher)."""
    if not len(triangles):
        return 0.0
    e1 = triangles[:, 1] - triangles[:, 0]
    e2 = triangles[:, 2] - triangles[:, 0]
    normal = np.cross(e1, e2)
    area = np.linalg.norm(normal, axis=1)
    flat = np.abs(normal[:, 1]) / np.maximum(area, 1e-9) > 0.95
    if not flat.any():
        return 0.0
    heights = np.round(triangles[flat, :, 1].mean(axis=1) / 50.0) * 50.0
    levels, inverse = np.unique(heights, return_inverse=True)
    weight = np.bincount(inverse, weights=area[flat])
    # The RDT's own floor is y = 0 in nearly every room; a reading that
    # inherits another storey (the 2F hall over the main hall) carries a
    # bigger floor far below. Among the levels with a real share of the
    # flat area, take the one nearest 0.
    substantial = weight >= 0.15 * weight.max()
    candidates = np.nonzero(substantial)[0]
    return float(levels[candidates[np.argmin(np.abs(levels[candidates]))]])


def classify(triangles, level=None):
    """Ground floor triangles: facing up, at the room's floor level."""
    if not len(triangles):
        return np.zeros(0, dtype=bool)
    if level is None:
        level = floor_level(triangles)
    e1 = triangles[:, 1] - triangles[:, 0]
    e2 = triangles[:, 2] - triangles[:, 0]
    normal = np.cross(e1, e2)
    length = np.maximum(np.linalg.norm(normal, axis=1), 1e-9)
    vertical = np.abs(normal[:, 1]) / length > 0.95
    ground = np.abs(triangles[:, :, 1] - level).max(axis=1) < GROUND
    return vertical & ground


def inside_triangles_xz(points, triangles):
    """(len(points), len(triangles)) mask: point inside the triangle's xz shadow."""
    p = points[:, None, :]
    a, b, c = (triangles[None, :, k, :][..., [0, 2]] for k in range(3))

    def side(u, v, w):
        return (v[..., 0] - u[..., 0]) * (w[..., 1] - u[..., 1]) - \
            (v[..., 1] - u[..., 1]) * (w[..., 0] - u[..., 0])
    d1, d2, d3 = side(a, b, p), side(b, c, p), side(c, a, p)
    neg = (d1 < 0) | (d2 < 0) | (d3 < 0)
    pos = (d1 > 0) | (d2 > 0) | (d3 > 0)
    # A vertical triangle's shadow is a line: nothing is inside it.
    area = np.abs(side(a, b, c))
    return ~(neg & pos) & (area > 1.0)


def distance_xz(points, triangles):
    """Distance from each point to each triangle's xz shadow (0 inside)."""
    inside = inside_triangles_xz(points, triangles)
    best = np.full(inside.shape, np.inf)
    p = points[:, None, :]
    for k in range(3):
        a = triangles[None, :, k, :][..., [0, 2]]
        b = triangles[None, :, (k + 1) % 3, :][..., [0, 2]]
        ab = b - a
        t = np.clip(((p - a) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-9), 0, 1)
        closest = a + ab * t[..., None]
        best = np.minimum(best, np.linalg.norm(p - closest, axis=-1))
    return np.where(inside, 0.0, best)


def boxes(rdt):
    # RoomCollision installs collision_flag_set for shape 4: these volumes
    # change the actor's floor/step flags but do not push it out. Treating
    # their bounds as walls cuts off the mansion stair approaches in QA.
    return [(b["xmin"], b["zmin"], b["xmax"], b["zmax"], b["index"], b["type"])
            for b in survey(Path(rdt))["boundaries"] if b["type"] & 0xff != 4]


def in_box(x, z, box, grow=0.0):
    return box[0] - grow <= x <= box[2] + grow and box[1] - grow <= z <= box[3] + grow


def segment_clear(a, b, collision, grow):
    for t in np.linspace(0, 1, 12):
        x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        if any(in_box(x, z, box, grow) for box in collision):
            return False
    return True


def plan(mesh, rdt, start, spacing=1200.0):
    triangles, groups, materials = load_mesh(mesh)
    level = floor_level(triangles)
    floor = classify(triangles, level)
    if not floor.any():
        return [], [], boxes(rdt), []
    collision = boxes(rdt)
    lo = triangles[floor][:, :, [0, 2]].reshape(-1, 2).min(axis=0)
    hi = triangles[floor][:, :, [0, 2]].reshape(-1, 2).max(axis=0)
    xs = np.arange(lo[0] + spacing / 2, hi[0], spacing)
    zs = np.arange(lo[1] + spacing / 2, hi[1], spacing)
    grid = np.array([(x, z) for x in xs for z in zs]).reshape(-1, 2)
    on_floor = inside_triangles_xz(grid, triangles[floor]).any(axis=1)
    points = [tuple(p) for p in grid[on_floor]
              if not any(in_box(p[0], p[1], box, CLEARANCE) for box in collision)]
    if not points:
        # A small room (a closet, a statue cell): one stop at its most open
        # point, at whatever clearance the room allows.
        fine = np.array([(x, z) for x in np.arange(lo[0] + 100, hi[0], 200)
                         for z in np.arange(lo[1] + 100, hi[1], 200)]).reshape(-1, 2)
        fine = fine[inside_triangles_xz(fine, triangles[floor]).any(axis=1)] if len(fine) else fine
        for clearance in (500.0, 350.0, 200.0, 0.0):
            open_points = [p for p in fine
                           if not any(in_box(p[0], p[1], box, clearance) for box in collision)]
            if open_points:
                centre = np.mean(open_points, axis=0)
                points = [tuple(min(open_points, key=lambda q: np.hypot(*(q - centre))))]
                break

    # Only ground inside the room's own collision: floor the mesh shows beyond
    # the outermost boxes (woods behind a parapet at the room's edge) is
    # scenery, and the autopilot would be warped into it.
    if collision:
        edge = np.array([b[:4] for b in collision], float)
        x0, z0 = edge[:, 0].min(), edge[:, 1].min()
        x1, z1 = edge[:, 2].max(), edge[:, 3].max()
        inside = [p for p in points if x0 <= p[0] <= x1 and z0 <= p[1] <= z1]
        if inside:
            points = inside

    # Mesh inside the player's body at each walkable point.
    findings = []
    solid = ~floor
    bottom = level - triangles[:, :, 1].max(axis=1)     # height above the floor (-y up)
    top = level - triangles[:, :, 1].min(axis=1)
    in_body = solid & (top > BODY[0]) & (bottom < BODY[1])
    body_tris = triangles[in_body]
    body_groups, body_materials = groups[in_body], materials[in_body]
    if len(points) and len(body_tris):
        near = distance_xz(np.array(points), body_tris) < PLAYER_RADIUS
        for i, p in enumerate(points):
            hit = np.nonzero(near[i])[0]
            if len(hit):
                names = sorted({f"{body_groups[h]}/{body_materials[h]}" for h in hit})
                findings.append({"kind": "walk-through", "x": round(p[0]), "z": round(p[1]),
                                 "mesh": names[:6]})

    # Original collision boxes with no mesh standing in them.
    for box in collision:
        x0, z0, x1, z1, index, kind = box
        centre = np.array([[(x0 + x1) / 2, (z0 + z1) / 2]])
        size = max(x1 - x0, z1 - z0)
        if size > 8000:
            continue   # room-edge strips: the shell's walls stand at their edges
        if not inside_triangles_xz(centre, triangles[floor]).any():
            continue   # over a sunken floor (a basin, a pit): the player never meets it at ground level
        inside = distance_xz(centre, body_tris)[0] < max(size / 2, PLAYER_RADIUS)
        if not inside.any():
            findings.append({"kind": "invisible-wall", "box": index,
                             "x": round((x0 + x1) / 2), "z": round((z0 + z1) / 2),
                             "size": [round(x1 - x0), round(z1 - z0)]})

    # Walk order: nearest next point by walking distance over the walkable
    # grid, then routed legs (closed into a loop, so the game may start the
    # walk at whichever point is nearest the player).
    grid = WalkGrid(triangles[floor], collision)
    order, remaining, here = [], list(points), tuple(start)
    while remaining:
        distances = grid.distances(here)
        nxt = min(remaining, key=lambda q: grid.distance_to(distances, q))
        order.append(nxt)
        remaining.remove(nxt)
        here = nxt
    route = grid.route(order)
    return order, findings, collision, route


class WalkGrid:
    """Cells of the mesh's ground floor the player's body fits in, away from
    the original collision boxes; Dijkstra distances and A*-like routes."""

    def __init__(self, floor, collision, cell=300.0, grow=PATH_CLEARANCE):
        xz = floor[:, :, [0, 2]].reshape(-1, 2)
        self.lo = xz.min(axis=0)
        self.cell = cell
        shape = np.ceil((xz.max(axis=0) - self.lo) / cell).astype(int) + 1
        self.shape = (shape[0], shape[1])
        centres = np.array([(self.lo[0] + (i + 0.5) * cell, self.lo[1] + (j + 0.5) * cell)
                            for i in range(shape[0]) for j in range(shape[1])])
        on_floor = inside_triangles_xz(centres, floor).any(axis=1) if len(floor) else \
            np.zeros(len(centres), dtype=bool)
        self.collision, self.grow = collision, grow
        free = np.array([not any(in_box(c[0], c[1], box, grow) for box in collision) for c in centres])
        self.walkable = (on_floor & free).reshape(self.shape)

    def cell_of(self, p):
        i = int((p[0] - self.lo[0]) // self.cell)
        j = int((p[1] - self.lo[1]) // self.cell)
        return min(max(i, 0), self.shape[0] - 1), min(max(j, 0), self.shape[1] - 1)

    def centre(self, c):
        return (self.lo[0] + (c[0] + 0.5) * self.cell, self.lo[1] + (c[1] + 0.5) * self.cell)

    def nearest_walkable(self, p):
        c = self.cell_of(p)
        if self.walkable[c]:
            return c
        cells = np.argwhere(self.walkable)
        if not len(cells):
            return c
        d = ((cells - np.array(c)) ** 2).sum(axis=1)
        return tuple(cells[int(np.argmin(d))])

    def distances(self, start):
        import heapq
        dist = np.full(self.shape, np.inf)
        prev = {}
        s0 = self.nearest_walkable(start)
        dist[s0] = 0.0
        heap = [(0.0, s0)]
        steps = [(-1, 0, 1), (1, 0, 1), (0, -1, 1), (0, 1, 1),
                 (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]
        while heap:
            d, c = heapq.heappop(heap)
            if d > dist[c]:
                continue
            for di, dj, w in steps:
                n = (c[0] + di, c[1] + dj)
                if not (0 <= n[0] < self.shape[0] and 0 <= n[1] < self.shape[1]):
                    continue
                if not self.walkable[n]:
                    continue
                if di and dj and not (self.walkable[c[0] + di, c[1]] and self.walkable[c[0], c[1] + dj]):
                    continue   # no corner cutting
                nd = d + w
                if nd < dist[n]:
                    dist[n] = nd
                    prev[n] = c
                    heapq.heappush(heap, (nd, n))
        return dist, prev, s0

    def distance_to(self, distances, p):
        dist, _, _ = distances
        d = dist[self.nearest_walkable(p)]
        return d if np.isfinite(d) else 1e9

    def path(self, a, b):
        """Cell centres from a to b (empty when unreachable)."""
        dist, prev, s0 = self.distances(a)
        target = self.nearest_walkable(b)
        if not np.isfinite(dist[target]):
            return []
        cells = [target]
        while cells[-1] != s0:
            cells.append(prev[cells[-1]])
        return [self.centre(c) for c in reversed(cells)]

    def clear(self, a, b):
        """A straight leg stays on walkable cells and keeps the clearance
        from every collision box (tested exactly, every 150 units)."""
        steps = max(2, int(np.hypot(b[0] - a[0], b[1] - a[1]) / 150.0))
        for t in np.linspace(0, 1, steps):
            p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            if not self.walkable[self.cell_of(p)]:
                return False
            if any(in_box(p[0], p[1], box, self.grow) for box in self.collision):
                return False
        return True

    def route(self, stops):
        """[(x, z, stop index or -1)]: the stops in order with via points
        where a straight leg would cross something; closed into a loop."""
        if not stops:
            return []
        out = []
        loop = list(stops) + [stops[0]]
        for k in range(len(stops)):
            a, b = loop[k], loop[k + 1]
            out.append((a[0], a[1], k))
            if self.clear(a, b):
                continue
            path = self.path(a, b)
            # String-pull: keep only the corners a straight walk needs.
            here = a
            for i in range(1, len(path) - 1):
                if not self.clear(here, path[i + 1]):
                    out.append((path[i][0], path[i][1], -1))
                    here = path[i]
        return out


def draw_map(path, mesh, collision, order, findings, size=900, route=None):
    """Top-down map: mesh floor (grey), collision boxes (red), the walk
    (blue, numbered) and findings (orange)."""
    from PIL import Image, ImageDraw
    triangles, _, _ = load_mesh(mesh)
    floor = triangles[classify(triangles)]
    xz = floor[:, :, [0, 2]].reshape(-1, 2)
    lo, hi = xz.min(axis=0) - 1000, xz.max(axis=0) + 1000
    scale = size / max(hi - lo)
    image = Image.new("RGB", (int((hi[0] - lo[0]) * scale) + 1, int((hi[1] - lo[1]) * scale) + 1),
                      (20, 20, 24))
    draw = ImageDraw.Draw(image)

    def at(x, z):
        return ((x - lo[0]) * scale, (z - lo[1]) * scale)
    for tri in floor:
        draw.polygon([at(v[0], v[2]) for v in tri], fill=(80, 80, 84))
    for x0, z0, x1, z1, index, _ in collision:
        draw.rectangle([at(x0, z0), at(x1, z1)], outline=(220, 60, 60))
    legs = [(r[0], r[1]) for r in route] + [(route[0][0], route[0][1])] if route else order
    for a, b in zip(legs, legs[1:]):
        draw.line([at(*a), at(*b)], fill=(90, 140, 255), width=1)
    for i, p in enumerate(order):
        x, y = at(*p)
        draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(120, 180, 255))
        draw.text((x + 4, y - 4), str(i), fill=(200, 220, 255))
    for f in findings:
        x, y = at(f["x"], f["z"])
        draw.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(255, 160, 0), width=2)
    image.save(path)


def plan_lines(route):
    """Plan file lines: "wp x z" for the photographed stops, "via x z" for
    route corners between them."""
    return [f"{'wp' if k >= 0 else 'via'} {round(x)} {round(z)}" for x, z, k in route]


def inspection_objects(reading_path, rdt):
    """Use the existing builder to measure each entry, including inherited
    entries and compound shapes. No second, incomplete geometry schema.
    The returned bounds are in the same coordinates as the installed mesh.
    """
    import copy
    from room3d_reading import Builder, load_reading, exposed_edges, SIDES
    reading = load_reading(Path(reading_path))
    builder = Builder(copy.deepcopy(reading), Path(rdt))
    sections = {"object": "objects", "door": "doors", "column": "arcades",
                "arcade": "arcades", "stair": "stairs", "slab": "slabs",
                "painting": "paintings", "window": "windows", "sconce": "sconces",
                "wall_lamp": "sconces", "chandelier": "chandeliers", "beam": "beams"}
    result = []
    for section, method in sections.items():
        for index, entry in enumerate(reading.get(section, [])):
            builder.reading = {**reading, **{key: [] for key in sections}}
            builder.reading[section] = [entry]
            builder.mesh.lines.clear()
            getattr(builder, method)()
            vertices = np.array([[float(v) for v in line.split()[1:4]]
                                 for line in builder.mesh.lines if line.startswith("v ")])
            if not len(vertices):
                raise ValueError(f"no geometry for {section}.{index}")
            obj = {"name": entry.get("name", f"{section}.{index}"), "kind": section,
                   "lo": vertices.min(axis=0), "hi": vertices.max(axis=0)}
            if section in ("door", "painting"):
                side = entry["wall"]
                along = sum(entry["span"]) / 2
                line = entry.get("line")
                if line is None:
                    line = builder._wall_line(side, along)
                obj["face"] = np.array(builder._wall_point(side, ((obj["lo"][1]+obj["hi"][1])/2, along), line))
                obj["normal"] = np.array(SIDES[side])
            result.append(obj)
            # An arcade's long bounds hide its separate pillars. Include
            # their backs as well as the assembly's six approach views.
            if section == "arcade":
                r = entry.get("radius", 520)
                for k, coordinate in enumerate(entry.get("columns", [])):
                    x, z = ((entry["line"], coordinate) if entry["axis"] == "z"
                            else (coordinate, entry["line"]))
                    result.append({"name": f"{obj['name']}.column.{k}", "kind": "column",
                                   "lo": np.array([x-r, entry.get("top", -3500), z-r]),
                                   "hi": np.array([x+r, builder.floor, z+r])})
    for index, (side, line, a, b, zone) in enumerate(exposed_edges(builder.zones)):
        y = zone.get("ceiling", reading.get("shell", {}).get("ceiling", -6000))
        if y is None:
            continue
        points = np.array([builder._wall_point(side, (y, a), line),
                           builder._wall_point(side, (builder.floor, b), line)])
        result.append({"name": f"zone.wall.{index}", "kind": "wall",
                       "lo": points.min(axis=0), "hi": points.max(axis=0)})
    return result


def inspection_plan(mesh, rdt, reading, start):
    """Six ring views, an upward view for raised parts, and a 700-unit
    face view for doors/paintings. Drop only poses without walkable floor;
    visibility from an authored camera is deliberately never a filter.
    """
    triangles, _, _ = load_mesh(mesh)
    floor = triangles[classify(triangles)]
    if not len(floor):
        raise ValueError("inspection requires walkable floor")
    collision = boxes(rdt)
    grid = WalkGrid(floor, collision, grow=INSPECTION_CLEARANCE)
    floor_y = floor_level(triangles)
    looks, objects = [], []

    def walkable(p):
        if not (-32768 <= p[0] <= 32767 and -32768 <= p[1] <= 32767):
            return False
        return bool(inside_triangles_xz(np.array([p]), floor).any()) and not any(
            in_box(*p, box, INSPECTION_CLEARANCE) for box in collision)

    for obj in inspection_objects(reading, rdt):
        lo, hi = obj["lo"], obj["hi"]
        centre = (lo + hi) / 2
        half = (hi - lo) / 2
        candidates = []
        for angle in np.arange(6) * np.pi / 3:
            direction = np.array([np.cos(angle), np.sin(angle)])
            # Intersection of the ray with the XZ bounding box, plus 1.5m.
            extent = min((half[axis] / abs(direction[j]) for j, axis in enumerate((0, 2))
                          if abs(direction[j]) > 1e-6), default=0)
            p = centre[[0, 2]] + direction * (extent + 1500)
            candidates.append((p, centre, "ring"))
        raised = lo[1] < floor_y - 2000
        if raised:
            # Nearest free point under the raised footprint; never snap an
            # outside-ring point through a wall to fabricate a behind view.
            cells = np.argwhere(grid.walkable)
            under = [grid.centre(c) for c in cells if
                     lo[0] <= grid.centre(c)[0] <= hi[0] and lo[2] <= grid.centre(c)[1] <= hi[2]]
            if under:
                p = min(under, key=lambda p: np.linalg.norm(np.array(p)-centre[[0, 2]]))
                aim = centre.copy(); aim[1] = lo[1]
                candidates.append((np.array(p), aim, "below"))
        if "face" in obj:
            candidates.append(((obj["face"] + obj["normal"] * 700)[[0, 2]], obj["face"], "face"))
        indices = []
        for p, aim, kind in candidates:
            p = np.round(p).astype(int)
            if not walkable(p):
                # The model's wall may stand a few hundred units outside the
                # RDT edge. Keep a close view on its original side, but place
                # the actor outside the real collision radius. Never snap an
                # outside-floor candidate through a wall to invent a back view.
                if not inside_triangles_xz(np.array([p]), floor).any():
                    continue
                adjusted = np.round(grid.centre(grid.nearest_walkable(p))).astype(int)
                if (np.linalg.norm(adjusted - p) > 500 or not walkable(adjusted)
                        or np.dot(adjusted - centre[[0, 2]], p - centre[[0, 2]]) <= 0):
                    continue
                p = adjusted
            horizontal = np.linalg.norm(aim[[0, 2]] - p)
            pitch = float(np.clip(np.arctan2(aim[1] - (floor_y-2700), max(horizontal, 1)), -0.25, 0.4))
            indices.append(len(looks))
            looks.append({"player": p.tolist(), "target": np.round(aim).astype(int).tolist(),
                          "distance": 1800 if kind == "face" else 2400, "pitch": pitch,
                          "object": obj["name"], "view": kind})
        objects.append({"name": obj["name"], "looks": indices,
                        "unavailable": not indices})
    positions = [q["player"] for q in looks]
    route = grid.route(positions)
    return looks, route, objects


def look_lines(looks, route):
    lines = []
    for x, z, index in route:
        if index < 0:
            lines.append(f"via {round(x)} {round(z)}")
        else:
            q = looks[index]
            lines.append("look " + " ".join(str(v) for v in [*q["player"], *q["target"],
                          q["distance"], round(q["pitch"], 6)]))
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mesh", type=Path)
    parser.add_argument("--rdt", type=Path, required=True)
    parser.add_argument("--start", type=float, nargs=2, required=True, metavar=("X", "Z"))
    parser.add_argument("--stage", type=int, required=True)
    parser.add_argument("--room", type=lambda v: int(v, 16), required=True)
    parser.add_argument("--spacing", type=float, default=1200.0)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--inspect", action="store_true", help="append close-up object inspection stops")
    parser.add_argument("--reading", type=Path, help="room reading (default: mesh room name in room3d/readings)")
    parser.add_argument("--map", type=Path, help="top-down PNG of the walk and findings")
    args = parser.parse_args()
    order, findings, collision, route = plan(args.mesh, args.rdt, args.start, args.spacing)
    if args.map:
        draw_map(args.map, args.mesh, collision, order, findings, route=route)
    lines = [f"room {args.stage} {args.room:02X}"] + plan_lines(route)
    inspection = {}
    if args.inspect:
        reading = args.reading or Path(__file__).resolve().parents[1] / "room3d/readings" / (args.mesh.stem.upper()+".toml")
        looks, look_route, objects = inspection_plan(args.mesh, args.rdt, reading, order[-1] if order else args.start)
        lines += look_lines(looks, look_route)
        inspection = {"looks": looks, "objects": objects}
    args.plan.write_text("\n".join(lines) + "\n")
    args.report.write_text(json.dumps({"waypoints": [[round(x), round(z)] for x, z in order],
                                       "findings": findings, **inspection}, indent=1))
    kinds = {}
    for f in findings:
        kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
    print(f"{args.mesh.name}: {len(order)} waypoints, findings {kinds}")


if __name__ == "__main__":
    main()
