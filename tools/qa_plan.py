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
CLEARANCE = 450.0         # waypoints keep this far from collision boxes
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
            refs = [int(r.split("/")[0]) - 1 for r in line.split()[1:]]
            for i in range(1, len(refs) - 1):
                triangles.append([vertices[refs[0]], vertices[refs[i]], vertices[refs[i + 1]]])
                groups.append(group)
                materials.append(material)
    return np.array(triangles, dtype=float), np.array(groups), np.array(materials)


def classify(triangles):
    """Ground floor triangles (facing up, at y ~ 0)."""
    e1 = triangles[:, 1] - triangles[:, 0]
    e2 = triangles[:, 2] - triangles[:, 0]
    normal = np.cross(e1, e2)
    length = np.maximum(np.linalg.norm(normal, axis=1), 1e-9)
    vertical = np.abs(normal[:, 1]) / length > 0.95
    ground = np.abs(triangles[:, :, 1]).max(axis=1) < GROUND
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
    return [(b["xmin"], b["zmin"], b["xmax"], b["zmax"], b["index"], b["type"])
            for b in survey(Path(rdt))["boundaries"]]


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
    floor = classify(triangles)
    collision = boxes(rdt)
    lo = triangles[floor][:, :, [0, 2]].reshape(-1, 2).min(axis=0)
    hi = triangles[floor][:, :, [0, 2]].reshape(-1, 2).max(axis=0)
    xs = np.arange(lo[0] + spacing / 2, hi[0], spacing)
    zs = np.arange(lo[1] + spacing / 2, hi[1], spacing)
    grid = np.array([(x, z) for x in xs for z in zs])
    on_floor = inside_triangles_xz(grid, triangles[floor]).any(axis=1)
    points = [tuple(p) for p in grid[on_floor]
              if not any(in_box(p[0], p[1], box, CLEARANCE) for box in collision)]

    # Mesh inside the player's body at each walkable point.
    findings = []
    solid = ~floor
    bottom = -triangles[:, :, 1].max(axis=1)     # height above floor (-y up)
    top = -triangles[:, :, 1].min(axis=1)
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
        inside = distance_xz(centre, body_tris)[0] < max(size / 2, PLAYER_RADIUS)
        if not inside.any():
            findings.append({"kind": "invisible-wall", "box": index,
                             "x": round((x0 + x1) / 2), "z": round((z0 + z1) / 2),
                             "size": [round(x1 - x0), round(z1 - z0)]})

    # Walk order: nearest next point, straight legs first.
    order, remaining, here = [], list(points), tuple(start)
    while remaining:
        def cost(q):
            d = np.hypot(q[0] - here[0], q[1] - here[1])
            return d if segment_clear(here, q, collision, CLEARANCE * 0.5) else d * 3 + 5000
        nxt = min(remaining, key=cost)
        order.append(nxt)
        remaining.remove(nxt)
        here = nxt
    return order, findings, collision


def draw_map(path, mesh, collision, order, findings, size=900):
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
    for a, b in zip(order, order[1:]):
        draw.line([at(*a), at(*b)], fill=(90, 140, 255), width=1)
    for i, p in enumerate(order):
        x, y = at(*p)
        draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(120, 180, 255))
        draw.text((x + 4, y - 4), str(i), fill=(200, 220, 255))
    for f in findings:
        x, y = at(f["x"], f["z"])
        draw.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(255, 160, 0), width=2)
    image.save(path)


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
    parser.add_argument("--map", type=Path, help="top-down PNG of the walk and findings")
    args = parser.parse_args()
    order, findings, collision = plan(args.mesh, args.rdt, args.start, args.spacing)
    if args.map:
        draw_map(args.map, args.mesh, collision, order, findings)
    lines = [f"room {args.stage} {args.room:02X}"] + [f"wp {round(x)} {round(z)}" for x, z in order]
    args.plan.write_text("\n".join(lines) + "\n")
    args.report.write_text(json.dumps({"waypoints": [[round(x), round(z)] for x, z in order],
                                       "findings": findings}, indent=1))
    kinds = {}
    for f in findings:
        kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
    print(f"{args.mesh.name}: {len(order)} waypoints, findings {kinds}")


if __name__ == "__main__":
    main()
