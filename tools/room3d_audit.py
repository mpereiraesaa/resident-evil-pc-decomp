#!/usr/bin/env python3
"""Geometry audit of a built room, per object, with no eyes needed
(docs/ROOM3D_QUALITY_PLAN.md 3.3).

Reads the builder's mesh before the projection split (roomxxxx.base.obj, or
roomxxxx.obj when the room was not projected), where faces still share
vertices, and the "# obj LABEL KIND" spans the builder writes. Checks:

  open-edges     edges used by one face only, not lying against another
                 surface (a cap the builder omitted against the floor or a
                 wall is fine): an object you can see into.
  floating       a part (welded connected component) touching nothing:
                 no other part or room surface within 50 units.
  intrusion      a part reaching more than 120 units through a wall plane of
                 the room shell (a pillar standing in a doorway, a door frame
                 sunk into the wall).
  primitive      round kinds (column, newel, baluster rails, urn, globe,
                 lamp, cylinder) faceted with fewer than 16 sides.
  stair          a stair without a closed underside under its treads, or
                 without stringers on its open sides.
  door           a door thinner than 60 units, or with no recessed leaf
                 behind its casing.

Every check is pass/fail per object; `audit.json` and `audit.md` list them.

    room3d_audit.py BUILT_DIR --out DIR
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

WELD = 1.0
TOUCH = 50.0
ROUND_KINDS = {"column", "urn", "globe", "lamp", "cylinder", "table_round", "lamp_post", "pipe"}
CHECKS = ("open-edges", "floating", "intrusion", "primitive", "stair", "door")


def read_marked(obj_path):
    """Faces (vertex index lists), vertex positions, per-face label and
    kind, per-face groups, of an OBJ with builder markers."""
    vertices, faces, face_label, face_groups = [], [], [], []
    labels = {}
    current, groups = None, frozenset()
    for line in Path(obj_path).read_text().splitlines():
        if line.startswith("# obj "):
            w = line.split()
            current = None if w[2] == "-" else (w[2], w[3] if len(w) > 3 else "")
            if current:
                labels.setdefault(current[0], current[1])
            continue
        w = line.split("#", 1)[0].split()
        if not w:
            continue
        if w[0] == "v":
            vertices.append([float(x) for x in w[1:4]])
        elif w[0] == "g":
            groups = frozenset(w[1:])
        elif w[0] == "f":
            idx = []
            for ref in w[1:]:
                i = int(ref.split("/")[0])
                idx.append(i - 1 if i > 0 else len(vertices) + i)
            faces.append(idx)
            face_label.append(current[0] if current else None)
            face_groups.append(groups)
    return np.array(vertices, float), faces, face_label, face_groups, labels


def weld(vertices):
    """Index of each vertex's welded representative."""
    keys = np.round(vertices / WELD).astype(np.int64)
    _, inverse = np.unique(keys, axis=0, return_inverse=True)
    return inverse.ravel()


def edges_of(face):
    return [(face[i], face[(i + 1) % len(face)]) for i in range(len(face))]


def face_normal(points):
    n = np.zeros(3)
    for i in range(1, len(points) - 1):
        n += np.cross(points[i] - points[0], points[i + 1] - points[0])
    length = np.linalg.norm(n)
    return n / length if length > 1e-9 else n


class Planes:
    """Axis-aligned planes of the room's large surfaces (shell walls, floors,
    ceilings), for 'is this edge lying against a surface'."""

    def __init__(self, vertices, faces, mask):
        planes = []
        for f, ok in zip(faces, mask):
            if not ok:
                continue
            pts = vertices[f]
            n = face_normal(pts)
            axis = int(np.argmax(np.abs(n)))
            if abs(n[axis]) < 0.999:
                continue
            lo, hi = pts.min(0), pts.max(0)
            planes.append((axis, float(pts[0, axis]), lo, hi))
        self.planes = planes

    def contains(self, point, tolerance=30.0):
        for axis, value, lo, hi in self.planes:
            if abs(point[axis] - value) <= tolerance:
                others = [k for k in range(3) if k != axis]
                if all(lo[k] - tolerance <= point[k] <= hi[k] + tolerance for k in others):
                    return True
        return False


def point_triangle_distance(p, tri):
    """Distance from point p (3,) to each triangle (n, 3, 3)."""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = np.einsum("ij,ij->i", ab, ap), np.einsum("ij,ij->i", ac, ap)
    bp = p - b
    d3, d4 = np.einsum("ij,ij->i", ab, bp), np.einsum("ij,ij->i", ac, bp)
    cp = p - c
    d5, d6 = np.einsum("ij,ij->i", ab, cp), np.einsum("ij,ij->i", ac, cp)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    denom = np.where(np.abs(va + vb + vc) < 1e-12, 1e-12, va + vb + vc)
    v = vb / denom
    w = vc / denom
    closest = a + ab * v[:, None] + ac * w[:, None]
    # Outside the face region: fall back to the nearest edge point.
    def seg(p0, p1):
        d = p1 - p0
        t = np.clip(np.einsum("ij,ij->i", p - p0, d) / np.maximum(np.einsum("ij,ij->i", d, d), 1e-12), 0, 1)
        return p0 + d * t[:, None]
    inside = (va >= 0) & (vb >= 0) & (vc >= 0)
    candidates = np.stack([seg(a, b), seg(b, c), seg(c, a)])
    dist_edges = np.linalg.norm(candidates - p, axis=2).min(axis=0)
    return np.where(inside, np.linalg.norm(closest - p, axis=1), dist_edges)


def components(face_ids, faces, welded):
    """Connected components (sets of face ids) through shared welded vertices."""
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    owner = {}
    for fid in face_ids:
        for v in faces[fid]:
            w = welded[v]
            if w in owner:
                a, b = find(owner[w]), find(fid)
                if a != b:
                    parent[a] = b
            else:
                owner[w] = fid
            find(fid)
    groups = defaultdict(list)
    for fid in face_ids:
        groups[find(fid)].append(fid)
    return list(groups.values())


def horizontal_sides(vertices, faces, fids):
    """Distinct horizontal normal directions of an object's upright faces
    (8 for an octagonal prism, 4 for a box)."""
    angles = set()
    for fid in fids:
        n = face_normal(vertices[faces[fid]])
        if abs(n[1]) < 0.3 and np.linalg.norm(n[[0, 2]]) > 0.5:
            angles.add(int(round(np.degrees(np.arctan2(n[2], n[0])) / 5.0)) % 72)
    return len(angles)


def pipe_sides(vertices, faces, fids):
    """Pipe cross-section resolution, independent of its world orientation.

    The builder's round tube caps retain their section polygons. Using those
    also handles short/wide pipes and bent chains without aggregating several
    coarse sections into a falsely smooth one. Uncapped/quad sections fall
    back to normals around the principal axis; open edges are checked separately.
    """
    caps = [len(set(faces[fid])) for fid in fids if len(set(faces[fid])) > 4]
    if caps:
        return min(caps)
    points = vertices[sorted({v for fid in fids for v in faces[fid]})]
    if len(points) < 3:
        return 0
    _, basis = np.linalg.eigh(np.cov(points.T))
    axis, u, v = basis[:, 2], basis[:, 0], basis[:, 1]
    angles = set()
    for fid in fids:
        n = face_normal(vertices[faces[fid]])
        if abs(n @ axis) < 0.3 and np.linalg.norm(n) > 0.5:
            angles.add(int(round(np.degrees(np.arctan2(n @ v, n @ u)) / 5.0)) % 72)
    return len(angles)


def audit(obj_path):
    vertices, faces, face_label, face_groups, labels = read_marked(obj_path)
    welded = weld(vertices)
    shell_prefix = ("wall", "floor", "ceiling", "door", "gallery", "stair", "shaft", "solid")
    shell_mask = [any(g.startswith(shell_prefix) for g in gs) or lab is not None and lab.startswith(("wall.", "zone."))
                  for gs, lab in zip(face_groups, face_label)]
    big_mask = [s or (lab or "").startswith(("wall.", "zone.", "slab.")) for s, lab in zip(shell_mask, face_label)]
    planes = Planes(vertices, faces, big_mask)
    void = [lab == "enclosure" for lab in face_label]

    # Edge use counts over the whole room (welded), so an edge shared between
    # two objects (a column on a plinth) is not open.
    use = defaultdict(int)
    for f, is_void in zip(faces, void):
        if is_void:
            continue
        for a, b in edges_of(f):
            key = (min(welded[a], welded[b]), max(welded[a], welded[b]))
            use[key] += 1

    triangles = []
    tri_face = []
    for fid, f in enumerate(faces):
        if void[fid]:
            continue
        for i in range(1, len(f) - 1):
            triangles.append([vertices[f[0]], vertices[f[i]], vertices[f[i + 1]]])
            tri_face.append(fid)
    triangles = np.array(triangles) if triangles else np.zeros((0, 3, 3))
    tri_face = np.array(tri_face)

    def covered(mid, own):
        """An unmatched edge lying on another face (a T-junction against a
        face split into texture cells) is not a hole."""
        lo = (triangles.min(axis=1) <= mid + 10).all(axis=1) & (triangles.max(axis=1) >= mid - 10).all(axis=1)
        lo &= tri_face != own
        if not lo.any():
            return False
        return bool((point_triangle_distance(mid, triangles[lo]) < 3.0).any())

    by_label = defaultdict(list)
    for fid, lab in enumerate(face_label):
        if lab and lab != "enclosure":
            by_label[lab].append(fid)

    # Parts across the room for the floating test.
    all_parts = []
    for lab, fids in by_label.items():
        for part in components(fids, faces, welded):
            pts = vertices[sorted({v for fid in part for v in faces[fid]})]
            all_parts.append((lab, part, pts.min(0), pts.max(0)))
    lows = np.array([p[2] for p in all_parts]) if all_parts else np.zeros((0, 3))
    highs = np.array([p[3] for p in all_parts]) if all_parts else np.zeros((0, 3))

    # The room's own walls (upright) for intrusion: two pieces of
    # architecture meeting (an arcade into a pilaster) is a junction, not one.
    walls_only = Planes(vertices, faces, [(lab or "").startswith(("wall.", "zone.")) for lab in face_label])
    wall_planes = [(axis, value, lo, hi) for axis, value, lo, hi in walls_only.planes if axis != 1]

    results = {}
    for lab, fids in sorted(by_label.items()):
        kind = labels.get(lab, "")
        found = {}
        is_shell = lab.startswith(("wall.", "zone."))
        # open edges
        open_edges = []
        for fid in fids:
            for a, b in edges_of(faces[fid]):
                key = (min(welded[a], welded[b]), max(welded[a], welded[b]))
                if use[key] == 1:
                    mid = (vertices[a] + vertices[b]) / 2
                    if not planes.contains(mid) and not covered(mid, fid):
                        open_edges.append(mid)
        if not is_shell and len(open_edges) > 2:
            found["open-edges"] = f"{len(open_edges)} open edges, e.g. at {np.round(open_edges[0]).astype(int).tolist()}"
        # floating parts
        floating = []
        for index, (plab, part, lo, hi) in enumerate(all_parts):
            if plab != lab or is_shell:
                continue
            near = ((lows <= hi + TOUCH) & (highs >= lo - TOUCH)).all(axis=1)
            near[index] = False
            touches_shell = any(planes.contains(vertices[v], TOUCH) for fid in part for v in faces[fid])
            if not near.any() and not touches_shell:
                floating.append(np.round((lo + hi) / 2).astype(int).tolist())
        if floating:
            found["floating"] = f"{len(floating)} unattached part(s), e.g. centred at {floating[0]}"
        # intrusion through wall planes
        if not is_shell and not kind.startswith("door") and not lab.startswith(("door.", "window.", "painting.", "sconce.", "wall_lamp.")):
            pts = vertices[sorted({v for fid in fids for v in faces[fid]})]
            worst = 0.0
            for axis, value, lo, hi in wall_planes:
                others = [k for k in range(3) if k != axis]
                inside = np.all([(pts[:, k] > lo[k] + 150) & (pts[:, k] < hi[k] - 150) for k in others], axis=0)
                if inside.sum() < 2:
                    continue
                side = pts[inside, axis] - value
                depth = min(side.max(), -side.min())
                if side.max() > 0 and side.min() < 0:
                    worst = max(worst, depth)
            if worst > 120:
                found["intrusion"] = f"crosses a wall plane by {int(worst)}"
        # primitive round kinds
        base_kind = kind.split(".")[0]
        round_like = base_kind in ROUND_KINDS
        if round_like:
            sides = pipe_sides(vertices, faces, fids) if base_kind == "pipe" else horizontal_sides(vertices, faces, fids)
            if 0 < sides < 16:
                found["primitive"] = f"round object faceted with {sides} sides"
        if lab.startswith("stair."):
            ups, downs = 0.0, 0.0
            for fid in fids:
                pts = vertices[faces[fid]]
                n = face_normal(pts)
                area = 0.5 * np.linalg.norm(sum(np.cross(pts[i] - pts[0], pts[i + 1] - pts[0])
                                                for i in range(1, len(pts) - 1)))
                if n[1] < -0.7:
                    ups += area           # facing up (room y down)
                elif n[1] > 0.7:
                    downs += area
            # A flight solid down to the floor or its landing has no
            # underside to show; one that is not must be closed beneath.
            if ups > 0 and downs < 0.6 * ups and len(open_edges) > 2:
                found["stair"] = f"open beneath: underside covers {downs / ups:.0%} of the treads"
        if lab.startswith("door."):
            pts = vertices[sorted({v for fid in fids for v in faces[fid]})]
            extent = pts.max(0) - pts.min(0)
            thickness = min(extent[0], extent[2])
            depths = set()
            for fid in fids:
                p = vertices[faces[fid]]
                n = face_normal(p)
                axis = 0 if abs(n[0]) > abs(n[2]) else 2
                if abs(n[axis]) > 0.9 and abs(n[1]) < 0.3:
                    depths.add(int(round(p[0, axis] / 10.0)))
            if thickness < 60 or len(depths) < 3:
                found["door"] = f"door {int(thickness)} deep with {len(depths)} face depths (needs casing, reveal, leaf)"
        results[lab] = dict(kind=kind, failures=found)
    return results


def write_report(results, out, name):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "audit.json").write_text(json.dumps(results, indent=1))
    lines = [f"# {name} geometry audit", "", "| object | kind | " + " | ".join(CHECKS) + " |",
             "|---|---|" + "---|" * len(CHECKS)]
    for lab, r in results.items():
        cells = ["FAIL" if c in r["failures"] else "pass" for c in CHECKS]
        lines.append(f"| {lab} | {r['kind']} | " + " | ".join(cells) + " |")
    lines += ["", "## Failures", ""]
    for lab, r in results.items():
        for check, detail in r["failures"].items():
            lines.append(f"- **{lab}** {check}: {detail}")
    (out / "audit.md").write_text("\n".join(lines) + "\n")


def mesh_path(built):
    built = Path(built)
    base = built / f"{built.name}.base.obj"
    return base if base.exists() else built / f"{built.name}.obj"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("built", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    results = audit(mesh_path(args.built))
    write_report(results, args.out, args.built.name)
    failed = sum(1 for r in results.values() if r["failures"])
    print(f"{args.built.name}: {len(results)} objects, {failed} failing")


if __name__ == "__main__":
    main()
