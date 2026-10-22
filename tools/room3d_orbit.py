#!/usr/bin/env python3
"""Orbit renders: every object of a built room from all sides
(docs/ROOM3D_QUALITY_PLAN.md 3.1).

Objects are the builder's "# obj LABEL KIND" spans of the final mesh. For
each object, ten 854x480 views through room3d_render (the runtime's
texturing, the modern camera's lens):

  view-00 .. view-07  a ring far enough to frame the whole object (the
                      modern lens), looking at its centre
  close-00 .. 03      the player's eye (1500 above the base) at RING units
                      from the bounding box, looking at the object's lower part
  view-08             from below: eye 600 above the base, 1200 off the
                      centre, looking up at the object's top (stairs,
                      galleries, arches, capitals)
  view-09             the approach view from 4000

A pose whose line of sight to the object crosses the room's shell (a wall,
floor or ceiling) is pulled in to just before that surface, as the camera
boom does; a pose left closer than 300 to the object, or with no floor
beneath it, is dropped. Views from behind the object are never skipped for
being "unimportant": they are the views the earlier reviews missed.

    room3d_orbit.py BUILT_DIR --rdt ROOM.RDT --out DIR [--object LABEL ...]

Writes DIR/<label>/view-NN.png, DIR/<label>/sheet.png (an index only:
review the full-size views), DIR/poses.json and DIR/index.html.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_render import (Renderer, default_hd_root, evidence_dir,  # noqa: E402
                           load_scene)
from room3d_ray_index import RayIndex  # noqa: E402

RING = 1500.0          # plan 3.1: 1.5 m from the bounding box
EYE = 1500.0           # eye height above the object's base
APPROACH = 4000.0
MIN_DISTANCE = 300.0
SKIP_KINDS = {"void"}


def first_hit(origin, direction, triangles, limit):
    """(distance, triangle index) of the nearest triangle along `direction`."""
    if len(triangles) == 0:
        return np.inf, -1
    v0, v1, v2 = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    e1, e2 = v1 - v0, v2 - v0
    p = np.cross(direction, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-9
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s = origin - v0
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    v = (q @ direction) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1.0) & (t < limit)
    if not hit.any():
        return np.inf, -1
    index = np.nonzero(hit)[0][np.argmin(t[hit])]
    return float(t[index]), int(index)


def ray_hits(origin, direction, triangles, limit):
    """Distance along `direction` (unit) to the nearest triangle in front of
    `origin` within `limit` (Moller-Trumbore, two-sided); np.inf if none."""
    if len(triangles) == 0:
        return np.inf
    v0, v1, v2 = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    e1, e2 = v1 - v0, v2 - v0
    p = np.cross(direction, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-9
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s = origin - v0
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    v = (q @ direction) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1.0) & (t < limit)
    return float(t[hit].min()) if hit.any() else np.inf


class Room:
    """The scene's geometry for pose checks."""

    def __init__(self, scene):
        mesh = scene.mesh
        self.scene = scene
        tri = mesh.positions.astype(np.float64)
        self.triangles = tri
        names = [scene.mesh.labels[i][1] if i >= 0 else "" for i in mesh.label]
        void = np.array([n == "void" for n in names])
        self.shell = tri[mesh.shell & ~void]
        self.shell_labels = mesh.label[mesh.shell & ~void]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        length = np.linalg.norm(n, axis=1) + 1e-9
        flat = np.abs(n[:, 1]) / length > 0.9
        self.floors = tri[flat & ~void]
        self.solid = tri[~void]
        self.solid_normals = np.cross(self.solid[:, 1] - self.solid[:, 0], self.solid[:, 2] - self.solid[:, 0])
        self._solid_index = RayIndex(self.solid)
        self._floor_index = RayIndex(self.floors)
        self._shell_index = RayIndex(self.shell, labels=self.shell_labels)

    def inside_solid(self, point):
        """True when `point` is inside a closed object: the first face above
        it turns its back to it (under a stair's treads, inside a column), or
        most of the first faces along the six axes do."""
        point = np.asarray(point, float)
        up = np.array([0.0, -1.0, 0.0])
        _, index = self._solid_index.first_hit(point, up, 40000.0)
        if index >= 0 and self.solid_normals[index] @ up > 0:
            return True
        backs = hits = 0
        for direction in np.vstack([np.eye(3), -np.eye(3)]):
            distance, index = self._solid_index.first_hit(point, direction, 40000.0)
            if index < 0:
                continue
            hits += 1
            if self.solid_normals[index] @ direction > 0:
                backs += 1
        return hits > 0 and backs * 2 > hits

    def floor_below(self, point, reach=6000.0):
        """Height (room y) of the first walkable-ish face under `point`."""
        d, _ = self._floor_index.first_hit(np.asarray(point, float), np.array([0.0, 1.0, 0.0]), reach)
        return None if not np.isfinite(d) else point[1] + d

    def clear_pose(self, target, eye, own=None):
        """`eye` pulled in front of any shell surface between it and
        `target` (the object's own faces, index `own`, do not count: the ray
        starts inside it); None when nothing usable is left."""
        target, eye = np.asarray(target, float), np.asarray(eye, float)
        offset = eye - target
        distance = float(np.linalg.norm(offset))
        if distance < 1:
            return None
        direction = offset / distance
        hit, _ = self._shell_index.first_hit(target, direction, distance, exclude=own)
        if np.isfinite(hit):
            distance = hit - 100.0
            eye = target + direction * distance
        if distance < MIN_DISTANCE:
            return None
        if self.floor_below(eye) is None or self.inside_solid(eye):
            return None
        return eye


def own_index(scene, mask):
    """The label index of an object's triangles."""
    labels = scene.mesh.label[mask]
    return int(labels[0]) if len(labels) else None


def objects(scene):
    """{label: (kind, triangle mask)} of the marked objects."""
    out = {}
    for index, (label, kind) in enumerate(scene.mesh.labels):
        if kind in SKIP_KINDS:
            continue
        mask = scene.mesh.label == index
        if mask.any():
            out[label] = (kind, mask)
    return out


def object_poses(room, mask, own=None):
    """[(name, eye, target)] for one object: view-00..07 a ring far enough to
    frame the whole object, close-00..03 the player's eye at RING from the
    bounding box, view-08 from below, view-09 the approach."""
    pts = room.scene.mesh.positions[mask].reshape(-1, 3).astype(float)
    lo, hi = pts.min(0), pts.max(0)
    centre = (lo + hi) / 2
    base = hi[1]                          # room y points down: the base is max y
    top = lo[1]
    radius = float(np.linalg.norm((hi - lo)[[0, 2]]) / 2)
    half_height = (base - top) / 2
    # The modern lens as presented in 16:9: focal 220 over 160 units across
    # half the width and 90 down half the height.
    fit = 1.15 * max(half_height * 220.0 / 90.0, radius * 220.0 / 160.0)
    ring = max(radius + RING, fit)
    poses = []
    for k in range(8):
        angle = k * np.pi / 4
        eye = np.array([centre[0] + ring * np.cos(angle), min(base - EYE, centre[1]),
                        centre[2] + ring * np.sin(angle)])
        poses.append((f"view-{k:02d}", eye, centre))
    close = radius + RING
    look_y = max(base - 1200.0, top)
    for k in range(4):
        angle = k * np.pi / 2 + np.pi / 4
        eye = np.array([centre[0] + close * np.cos(angle), base - EYE, centre[2] + close * np.sin(angle)])
        poses.append((f"close-{k:02d}", eye, np.array([centre[0], look_y, centre[2]])))
    below_eye = np.array([centre[0] + radius + 900.0, base - 500.0, centre[2] + 300.0])
    poses.append(("view-08", below_eye, np.array([centre[0], top, centre[2]])))
    poses.append(("view-09", np.array([centre[0] + ring + APPROACH, base - EYE, centre[2]]), centre))
    out = []
    for name, eye, target in poses:
        clear = room.clear_pose(target, eye, own)
        if clear is not None:
            out.append((name, clear, target))
    return out


def contact_sheet(paths, out, columns=7, size=(342, 192)):
    sheet = Image.new("RGB", (size[0] * columns, size[1] * ((len(paths) + columns - 1) // columns)), (40, 40, 40))
    for i, path in enumerate(paths):
        im = Image.open(path).convert("RGB").resize(size)
        sheet.paste(im, ((i % columns) * size[0], (i // columns) * size[1]))
    sheet.save(out)


def orbit(scene, out, only=None, renderer=None):
    """Render every object's views; returns the poses written."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    room = Room(scene)
    renderer = renderer or Renderer(scene)
    record = {}
    for label, (kind, mask) in objects(scene).items():
        if only and label not in only:
            continue
        folder = out / label
        folder.mkdir(exist_ok=True)
        paths = []
        entries = []
        for name, eye, target in object_poses(room, mask, own_index(room.scene, mask)):
            image = renderer.render(eye, target)
            path = folder / f"{name}.png"
            Image.fromarray(image).save(path)
            paths.append(path)
            entries.append(dict(view=name, eye=[round(float(v)) for v in eye],
                                target=[round(float(v)) for v in target]))
        if paths:
            contact_sheet(paths, folder / "sheet.png")
        record[label] = dict(kind=kind, views=entries)
    (out / "poses.json").write_text(json.dumps(record, indent=1))
    rows = "".join(
        f"<h3>{html.escape(label)} <small>{html.escape(r['kind'])}, {len(r['views'])} views</small></h3>"
        f"<a href='{html.escape(label)}/'><img src='{html.escape(label)}/sheet.png' width='100%'></a>"
        for label, r in record.items() if r["views"])
    (out / "index.html").write_text(f"<html><body style='background:#222;color:#ddd'>"
                                    f"<h2>{html.escape(scene.name)} orbit renders</h2>{rows}</body></html>")
    return record


def scene_for(built, rdt):
    built = Path(built)
    obj = built / f"{built.name}.obj"
    return load_scene(obj, rdt, default_hd_root(), evidence_dir(obj.stem))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("built", type=Path)
    parser.add_argument("--rdt", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--object", nargs="*")
    args = parser.parse_args()
    record = orbit(scene_for(args.built, args.rdt), args.out, args.object)
    views = sum(len(r["views"]) for r in record.values())
    print(f"{args.out}: {len(record)} objects, {views} views")


if __name__ == "__main__":
    main()
