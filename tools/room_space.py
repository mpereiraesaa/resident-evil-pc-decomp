#!/usr/bin/env python3
"""Give the rooms real-world proportions around a 1.75 m person.

The original corridors are as little as 1.6 m wide: fine for a fixed camera
outside the wall, a box for one that follows the player. This solves, per
room, a smooth plan-view displacement that moves the drawn walls outward
where the free width is below a target, and a little everywhere so that arms
do not pass through walls. Doors, furniture and fittings keep their shape and
move with the wall they stand at. The game moves its collision, triggers and
walk zones by the same field (src/game/RoomSpace.h); scripts, enemies and
arrivals keep the original coordinates. See docs/ROOM_PROPORTIONS.md.

    room_space.py measure [ROOM ...]            widths of the installed rooms, in metres
    room_space.py build   [ROOM ...] [--out D]  solve, move walls, bake light into build/room-space
    room_space.py check   [ROOM ...]            collision against the moved walls
    room_space.py shapes  [ROOM ...]            furniture that the built field stretches or squashes
    room_space.py install [ROOM ...]            game closed; originals kept in assets/room3d-original

Rooms are named as files are (room5010 or 5010). Settings: room3d/space.toml.
"""
import argparse
import contextlib
import io
import os
import re
import struct
import subprocess
import sys
import tomllib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(name, "1")      # one process per room is the parallelism

import numpy as np  # noqa: E402
from scipy import ndimage, sparse
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from room3d_storage import atomic_copy2, compact_mods  # noqa: E402
from world_map import commands  # noqa: E402

TOOL = ROOT / "build/room3d-space"
INSTALLED = ROOT / "assets/room3d"
ORIGINAL = ROOT / "assets/room3d-original"
WORK = ROOT / "build/room-space"
METRE = 2900 / 1.75       # the characters are 2900 units tall
CELL = 200
ARM_ROOM = 160           # RoomSpace.h kArmRoom


def build_tool():
    sources = [ROOT / "tools/room3d_space.cpp", ROOT / "tools/room3d_pack.cpp", ROOT / "src/game/Room3D.cpp", ROOT / "src/game/RoomSpace.h",
               ROOT / "src/marni/ModernLightingBake.h", ROOT / "src/marni/ModernLighting.h"]
    if TOOL.exists() and TOOL.stat().st_mtime >= max(p.stat().st_mtime for p in sources):
        return
    subprocess.run(["g++", "-m32", "-std=c++17", "-O2", "-ffunction-sections", "-fdata-sections", "-Isrc",
                    str(sources[0]), "-Wl,--gc-sections", "-o", str(TOOL), "-lpthread"], cwd=ROOT, check=True)


def settings(stem):
    """Defaults, then the room's own table; the two player variants share one."""
    with open(ROOT / "room3d/space.toml", "rb") as f:
        data = tomllib.load(f)
    result = dict(data["default"])
    result.update(data.get("room", {}).get(stem[4:7].upper(), {}))
    return result


def source_of(stem):
    """The room as authored: the kept original when an install replaced it."""
    kept = ORIGINAL / f"Stage{stem[4]}" / f"{stem}.r1m"
    return kept if kept.exists() else INSTALLED / f"Stage{stem[4]}" / f"{stem}.r1m"


class Room:
    def __init__(self, path):
        dump = WORK / "dump" / (path.stem + ".bin")
        dump.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([str(TOOL), "dump", str(path), str(dump)], check=True)
        raw = dump.read_bytes()
        dump.unlink()
        count, materials, doors, rig = struct.unpack("4I", raw[:16])
        kind = np.dtype([("p", "<f4", (3, 3)), ("flags", "<i4"), ("object", "<u4"), ("material", "<i4")])
        faces = np.frombuffer(raw, kind, count, 16)
        self.p = faces["p"].astype(float)
        self.shell = (faces["flags"] & 1) > 0
        self.walk = (faces["flags"] & 2) > 0
        self.object = faces["object"]
        offset = 16 + count * kind.itemsize
        size = (len(raw) - offset - doors * 24 - rig) // max(materials, 1)
        names = [raw[offset + i * size:offset + (i + 1) * size].split(b"\0")[0].decode() for i in range(materials)]
        self.names = np.array(names)[faces["material"]]
        self.doors = np.frombuffer(raw, "<f4", doors * 6, offset + materials * size).reshape(doors, 2, 3).astype(float)
        cross = np.cross(self.p[:, 1] - self.p[:, 0], self.p[:, 2] - self.p[:, 0])
        length = np.linalg.norm(cross, axis=1)
        self.normal = cross / np.maximum(length, 1e-9)[:, None]
        self.area = length / 2
        up = self.walk & (self.normal[:, 1] < -0.97)
        if up.sum() < 0.3 * self.walk.sum() and (self.walk & (self.normal[:, 1] > 0.97)).sum() > up.sum():
            self.normal = -self.normal          # wound the other way
            up = self.walk & (self.normal[:, 1] < -0.97)
        self.floor = up

    def levels(self):
        """Heights of the flat floors that make up most of the room."""
        y = self.p[self.floor][:, :, 1].mean(axis=1)
        area = self.area[self.floor]
        found = []
        for value in np.unique(np.round(y / 100) * 100):
            size = area[np.abs(y - value) < 60].sum()
            if size > 0.08 * area.sum() and all(abs(value - other) > 400 for other in found):
                found.append(float(value))
        return found


def wall_segments(room, level):
    """Plan segments (a, b, inward normal) of the shell's walls around head and body height."""
    vertical = room.shell & ~room.walk & (np.abs(room.normal[:, 1]) < 0.35)
    top, bottom = room.p[:, :, 1].min(axis=1), room.p[:, :, 1].max(axis=1)
    out = []
    for height in (level - 700, level - 1500, level - 2100):
        pick = vertical & (top < height) & (bottom > height)
        p, n = room.p[pick], room.normal[pick]
        if not len(p):
            continue
        side = p[:, :, 1] < height
        ends = np.zeros((len(p), 2, 2))
        filled = np.zeros(len(p), int)
        for i in range(3):
            j = (i + 1) % 3
            cut = side[:, i] != side[:, j]
            t = (height - p[cut, i, 1]) / (p[cut, j, 1] - p[cut, i, 1])
            point = p[cut, i][:, [0, 2]] + t[:, None] * (p[cut, j] - p[cut, i])[:, [0, 2]]
            index = np.nonzero(cut)[0]
            ends[index, np.minimum(filled[index], 1)] = point
            filled[index] += 1
        flat = n[:, [0, 2]] / np.maximum(np.linalg.norm(n[:, [0, 2]], axis=1), 1e-9)[:, None]
        out.append(np.concatenate([ends.reshape(-1, 4), flat], axis=1))
    segments = np.concatenate(out) if out else np.zeros((0, 6))
    return segments[np.linalg.norm(segments[:, 2:4] - segments[:, :2], axis=1) > 1]


def cast(origins, directions, segments, limit):
    """Distance to the first wall segment, and whether it faces the ray."""
    best = np.full(len(origins), limit)
    facing = np.zeros(len(origins), bool)
    a, e, n = segments[:, :2], segments[:, 2:4] - segments[:, :2], segments[:, 4:6]
    for start in range(0, len(origins), 512):
        o, d = origins[start:start + 512, None], directions[start:start + 512, None]
        den = d[..., 0] * e[:, 1] - d[..., 1] * e[:, 0]
        w = a - o
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (w[..., 0] * e[:, 1] - w[..., 1] * e[:, 0]) / den
            s = (w[..., 0] * d[..., 1] - w[..., 1] * d[..., 0]) / den
        t = np.where((np.abs(den) > 1e-6) & (s >= -0.001) & (s <= 1.001) & (t > 5), t, np.inf)
        k = t.argmin(axis=1)
        rows = np.arange(len(k))
        near = t[rows, k]
        hit = near < limit
        best[start:start + 512][hit] = near[hit]
        facing[start:start + 512] = hit & ((d[:, 0] * n[k]).sum(axis=1) < -0.3)
    return best, facing


def wall_samples(room, level, options):
    """Points along the walls with their inward normal, free width and room behind."""
    segments = wall_segments(room, level)
    if not len(segments):
        return np.zeros((0, 7)), segments
    length = np.linalg.norm(segments[:, 2:4] - segments[:, :2], axis=1)
    points, weights = [], []
    for s, l in zip(segments, length):
        count = max(1, int(round(l / 150)))
        for t in (np.arange(count) + 0.5) / count:
            points.append([*(s[:2] + t * (s[2:4] - s[:2])), s[4], s[5]])
            weights.append(l / count)
    points, weights = np.array(points), np.array(weights)
    width, facing = cast(points[:, :2], points[:, 2:4], segments, 12000.0)
    # the narrowest free width in a fan ignores a niche or a pillar opposite
    for angle in (-0.35, 0.35):
        c, s = np.cos(angle), np.sin(angle)
        turned = np.stack([points[:, 2] * c - points[:, 3] * s, points[:, 2] * s + points[:, 3] * c], axis=1)
        other, ok = cast(points[:, :2], turned, segments, 12000.0)
        width = np.where(ok & facing, np.maximum(width, other * c), width)
    # behind: the next wall that faces another walked space, not this wall's
    # own panels or its unseen back
    middle = (segments[:, :2] + segments[:, 2:4]) / 2
    fronts = segments[inside(middle + 250 * segments[:, 4:6], room.p[room.floor][:, :, [0, 2]])]
    behind = np.full(len(points), 12000.0)
    if len(fronts):
        turn = np.arctan2(fronts[:, 5], fronts[:, 4])
        own = np.arctan2(points[:, 3], points[:, 2])
        for value in np.unique(np.round(own, 1)):
            mine = np.abs(own - value) < 0.0501
            back = np.cos(turn - value) < -0.3
            if back.any():
                behind[mine] = cast(points[mine, :2], -points[mine, 2:4], fronts[back], 12000.0)[0]
    # `held`: plan boxes whose walls stay, for what another storey has behind them
    for x0, z0, x1, z1 in options.get("held", ()):
        behind[(points[:, 0] >= x0) & (points[:, 0] <= x1) & (points[:, 1] >= z0) & (points[:, 1] <= z1)] = 0
    return np.column_stack([points, width, behind, weights]), segments


def inside(points, triangles):
    """Which plan points lie over the triangles."""
    out = np.zeros(len(points), bool)
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    keep = np.abs(den) > 1
    a, b, c, den = a[keep], b[keep], c[keep], den[keep]
    for start in range(0, len(points), 2048):
        p = points[start:start + 2048, None]
        u = ((b[:, 1] - c[:, 1]) * (p[..., 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (p[..., 1] - c[:, 1])) / den
        v = ((c[:, 1] - a[:, 1]) * (p[..., 0] - c[:, 0]) + (a[:, 0] - c[:, 0]) * (p[..., 1] - c[:, 1])) / den
        out[start:start + 2048] = ((u >= -1e-3) & (v >= -1e-3) & (u + v <= 1.001)).any(axis=1)
    return out


def wall_runs(samples):
    """Samples that belong to one straight wall: same way out, one plane give
    or take its panels and pillars, no gap longer than a doorway."""
    if not len(samples):
        return np.zeros(0, int)
    # one row per direction; across the wall 320 units of relief, along it 1300 of doorway
    angle = np.arctan2(samples[:, 3], samples[:, 2])
    pairs = []
    for turn in (0.0, 0.5):                        # two overlapping sets of direction bins
        step = np.radians(12)
        bins = np.floor(angle / step + turn).astype(int) % int(round(2 * np.pi / step))
        for value in np.unique(bins):
            index = np.nonzero(bins == value)[0]
            mean = samples[index, 2:4].mean(axis=0)
            mean /= np.linalg.norm(mean)
            across = samples[index, :2] @ mean
            along = samples[index, :2] @ np.array([-mean[1], mean[0]])
            for relief, gap in ((320.0, 500.0), (60.0, 2700.0)):
                tree = cKDTree(np.column_stack([across / relief, along / gap]))
                found = tree.query_pairs(1.0, output_type="ndarray")
                if len(found):
                    pairs.append(index[found])
    if not pairs:
        return np.arange(len(samples))
    pairs = np.concatenate(pairs)
    graph = sparse.coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), (len(samples),) * 2)
    return connected_components(graph, directed=False)[1]


def run_push(samples, options):
    """One push per wall run, and which samples hold it."""
    push = np.zeros(len(samples))
    keep = np.zeros(len(samples), bool)
    runs = wall_runs(samples)
    limits = {}
    for run in np.unique(runs):
        index = np.nonzero(runs == run)[0]
        length = samples[index, 6].sum()
        if length < options["shortest_wall"]:
            continue
        order = index[np.argsort(samples[index, 4])]
        total = np.cumsum(samples[order, 6])
        width = samples[order[np.searchsorted(total, 0.15 * total[-1])], 4]
        behind = np.percentile(samples[index, 5], 5)
        if behind < 1500 and np.ptp(samples[index, :2], axis=0).max() < 1500:
            continue                                              # one side of a pillar: it keeps its thickness
        value = np.clip((options["target"] - width) / 2, options["clearance"], options["most"])
        room_behind = max(0.0, (behind - options["partition"]) / 2)
        push[index] = min(value, room_behind)
        keep[index] = True
        limits[run] = index, options["target"] - width, min(room_behind, options["most"])
    # Where the wall opposite cannot give its half, this one gives the rest.
    if limits:
        tree = cKDTree(samples[:, :2] / 400)
        first = push.copy()
        for index, wanted, limit in limits.values():
            across = samples[index, :2] + samples[index, 2:4] * samples[index, 4:5]
            distance, other = tree.query(across / 400)
            facing = (distance < 1) & ((samples[other, 2:4] * samples[index, 2:4]).sum(axis=1) < -0.7)
            if samples[index[facing], 6].sum() > 0.4 * samples[index, 6].sum():
                given = np.median(np.where(keep[other[facing]], first[other[facing]], 0.0))
                push[index] = max(first[index[0]], min(wanted - given, limit))
    return push, keep


def stair_samples(room):
    """Points on steps with the direction the flight climbs in plan: people's
    height comes from the original's own stairs, so treads must stay under them."""
    p = room.p[room.floor]
    centre, height = p.mean(axis=1), p[:, :, 1].mean(axis=1)
    levels = room.levels()
    step = np.ones(len(p), bool)
    for level in levels:
        step &= np.abs(height - level) > 80
    centre = centre[step]
    if len(centre) < 6:
        return np.zeros((0, 4))
    keep = np.unique(np.round(centre / 150).astype(int), axis=0, return_index=True)[1]
    centre = centre[keep]
    tree = cKDTree(centre[:, [0, 2]])
    out = []
    for point in centre:
        near = centre[tree.query_ball_point(point[[0, 2]], 900)]
        if len(near) < 4 or np.ptp(near[:, 1]) < 150:
            continue
        plane = np.linalg.lstsq(np.column_stack([near[:, [0, 2]] - point[[0, 2]], np.ones(len(near))]), near[:, 1], rcond=None)[0]
        slope = np.hypot(plane[0], plane[1])
        if 0.15 < slope < 3:
            out.append([point[0], point[2], plane[0] / slope, plane[1] / slope])
    return np.array(out).reshape(-1, 4)


def solve(room, options):
    """The displacement field: (x0, z0, nx, nz, d[nz, nx, 2]) and its wall samples."""
    low = room.p[:, :, [0, 2]].reshape(-1, 2).min(axis=0) - 1000
    high = room.p[:, :, [0, 2]].reshape(-1, 2).max(axis=0) + 1000
    # a far backdrop (forest, sky) must not blow the grid up: follow the floor
    floor = room.p[room.floor][:, :, [0, 2]].reshape(-1, 2)
    low, high = np.maximum(low, floor.min(axis=0) - 6000), np.minimum(high, floor.max(axis=0) + 6000)
    nx, nz = (np.ceil((high - low) / CELL).astype(int) + 1)
    nodes = nx * nz

    samples = [wall_samples(room, level, options)[0] for level in room.levels()]
    samples = np.concatenate(samples) if samples else np.zeros((0, 7))
    # outward faces, the sides of recesses and jambs do not bound where people walk
    plan = room.p[room.floor][:, :, [0, 2]]
    if len(samples):
        front = inside(samples[:, :2] + 250 * samples[:, 2:4], plan)
        samples = samples[front & (samples[:, 4] > options["narrowest"])]
    push, keep = run_push(samples, options)
    samples, push = samples[keep], push[keep]
    treads = stair_samples(room)

    # stiffness of each grid edge: high under things that keep their shape
    stiff = np.zeros((nz, nx))
    centres = np.stack(np.meshgrid(low[0] + CELL * np.arange(nx), low[1] + CELL * np.arange(nz)), axis=-1)

    def block(a, b, value):
        i0, j0 = np.floor((a - low) / CELL).astype(int)
        i1, j1 = np.ceil((b - low) / CELL).astype(int)
        stiff[max(j0, 0):max(j1 + 1, 0), max(i0, 0):max(i1 + 1, 0)] = np.maximum(
            stiff[max(j0, 0):max(j1 + 1, 0), max(i0, 0):max(i1 + 1, 0)], value)

    for door in room.doors:
        a, b = door[0, [0, 2]], door[1, [0, 2]]
        block(a - 60, b + 60, options["stiff"])
    levels = room.levels()
    prop = ~room.shell & ~room.walk
    for name in np.unique(room.object[prop]):
        p = room.p[prop & (room.object == name)].reshape(-1, 3)
        a, b = p.min(axis=0), p.max(axis=0)
        size = np.sort(b[[0, 2]] - a[[0, 2]])
        over = min((level - b[1] for level in levels if level - b[1] > -200), default=0)
        if size[1] > options["largest_prop"] or (over > 2300 and size[1] > 1400):     # a beam, a pipe run
            continue
        near = ((samples[:, :2] > a[[0, 2]] - 250) & (samples[:, :2] < b[[0, 2]] + 250)).all(axis=1)
        touch = ((samples[:, :2] > a[[0, 2]] - 100) & (samples[:, :2] < b[[0, 2]] + 100)).all(axis=1)
        if any((samples[touch, k] > 0.7).any() and (samples[touch, k] < -0.7).any() for k in (2, 3)):
            continue                                              # it reaches from wall to wall: widens too
        if size[0] < 250 and size[1] > 700 and all((np.abs(samples[near, k]) > 0.7).any() for k in (2, 3)):
            continue                                              # trim up to a corner: its wall gets shorter
        block(a[[0, 2]], b[[0, 2]], options["stiff"])

    index = np.arange(nodes).reshape(nz, nx)
    rows, cols, values = [], [], []

    def edges(a, b, weight):
        a, b, weight = a.ravel(), b.ravel(), weight.ravel()
        rows.extend([a, b, a, b]); cols.extend([a, b, b, a]); values.extend([weight, weight, -weight, -weight])

    edges(index[:, :-1], index[:, 1:], 1 + np.minimum(stiff[:, :-1], stiff[:, 1:]))
    edges(index[:-1], index[1:], 1 + np.minimum(stiff[:-1], stiff[1:]))
    laplace = sparse.coo_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(cols))), (nodes, nodes))
    rest = (CELL / options["reach"]) ** 2
    system = sparse.block_diag([laplace + rest * sparse.identity(nodes)] * 2).tocsc()
    right = np.zeros(2 * nodes)
    if len(samples):
        u = (samples[:, 0] - low[0]) / CELL
        v = (samples[:, 1] - low[1]) / CELL
        i, j = np.clip(u.astype(int), 0, nx - 2), np.clip(v.astype(int), 0, nz - 2)
        a, b = u - i, v - j
        shape = np.stack([(1 - a) * (1 - b), a * (1 - b), (1 - a) * b, a * b], axis=1)
        node = np.stack([j * nx + i, j * nx + i + 1, (j + 1) * nx + i, (j + 1) * nx + i + 1], axis=1)
        out = -samples[:, 2:4]                                    # outward
        row = np.repeat(np.arange(len(samples)), 8)
        col = np.concatenate([node, node + nodes], axis=1).ravel()
        val = np.concatenate([shape * out[:, :1], shape * out[:, 1:]], axis=1).ravel()
        constraint = sparse.csr_matrix((val, (row, col)), (len(samples), 2 * nodes))
        weight = options["hold"] * samples[:, 6] / 150
        system = system + (constraint.T @ sparse.diags(weight) @ constraint)
        right = constraint.T @ (weight * push)
        if len(treads):                 # steps may widen, not slide along the flight
            u, v = (treads[:, 0] - low[0]) / CELL, (treads[:, 1] - low[1]) / CELL
            i, j = np.clip(u.astype(int), 0, nx - 2), np.clip(v.astype(int), 0, nz - 2)
            a, b = u - i, v - j
            shape = np.stack([(1 - a) * (1 - b), a * (1 - b), (1 - a) * b, a * b], axis=1)
            node = np.stack([j * nx + i, j * nx + i + 1, (j + 1) * nx + i, (j + 1) * nx + i + 1], axis=1)
            still = sparse.csr_matrix((np.concatenate([shape * treads[:, 2:3], shape * treads[:, 3:4]], axis=1).ravel(),
                                       (np.repeat(np.arange(len(treads)), 8), np.concatenate([node, node + nodes], axis=1).ravel())),
                                      (len(treads), 2 * nodes))
            system = system + 4 * options["hold"] * (still.T @ still)
        moved = splu(system.tocsc()).solve(right)
        got = constraint @ moved
        largest = 1.05 * max(push.max(), 1)
        moved = np.clip(moved, -largest, largest)
    else:
        moved, got = right, push
    # portals and walked stairs keep their place
    field = np.stack([moved[:nodes], moved[nodes:]], axis=-1).reshape(nz, nx, 2)
    for x, z, radius in options.get("still", []):
        distance = np.linalg.norm(centres - [x, z], axis=-1)
        field *= np.clip((distance - radius) / 1500, 0, 1)[..., None]
    return low, field, samples, push, got


def straight_carpets(boxes, low, field):
    """(box, moved box) of each carpet: every edge moves as one line, by the
    median of the field along it, and never 300 past where it moves least, so
    that it stays off the walls. A box of eight numbers says itself where it goes."""
    def along(x, z, axis):
        u, v = (x - low[0]) / CELL, (z - low[1]) / CELL
        i = np.clip(u.astype(int), 0, field.shape[1] - 2)
        j = np.clip(v.astype(int), 0, field.shape[0] - 2)
        a, b, f = u - i, v - j, field[..., axis]
        return f[j, i] * (1 - a) * (1 - b) + f[j, i + 1] * a * (1 - b) + f[j + 1, i] * (1 - a) * b + f[j + 1, i + 1] * a * b

    moved = []
    for box in boxes:
        if len(box) == 8:
            moved.append((list(map(float, box[:4])), list(map(float, box[4:]))))
            continue
        x0, z0, x1, z1 = map(float, box)
        x, z = np.linspace(x0, x1, 60), np.linspace(z0, z1, 60)
        edges = [along(np.full(60, x0), z, 0), along(x, np.full(60, z0), 1),
                 along(np.full(60, x1), z, 0), along(x, np.full(60, z1), 1)]
        to = [x0 + max(np.median(edges[0]), edges[0].max() - 300), z0 + max(np.median(edges[1]), edges[1].max() - 300),
              x1 + min(np.median(edges[2]), edges[2].min() + 300), z1 + min(np.median(edges[3]), edges[3].min() + 300)]
        moved.append((list(map(float, box)), [round(float(v), 1) for v in to]))
    return moved


def write_field(path, low, field, room):
    nz, nx, _ = field.shape
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        f.write(f"RE1SPACE 1 {low[0]:.0f} {low[1]:.0f} {CELL} {nx} {nz}\n")
        for row in np.round(field).astype(int):
            f.write(" ".join(str(v) for v in row.ravel()) + "\n")
        nodes = np.stack(np.meshgrid(low[0] + CELL * np.arange(nx), low[1] + CELL * np.arange(nz)), axis=-1)
        plan = room.p[room.floor][:, :, [0, 2]]
        for row in inside(nodes.reshape(-1, 2), plan).reshape(nz, nx):
            f.write("".join("01"[int(v)] for v in row) + "\n")


def width_report(room, options):
    """Free widths along the walls, weighted by wall length, in metres."""
    parts = [wall_samples(room, level, options)[0] for level in room.levels()]
    samples = np.concatenate(parts) if parts else np.zeros((0, 7))
    if not len(samples):
        return None
    front = inside(samples[:, :2] + 250 * samples[:, 2:4], room.p[room.floor][:, :, [0, 2]])
    samples = samples[front & (samples[:, 4] > options["narrowest"])]
    if not len(samples):
        return None
    order = np.argsort(samples[:, 4])
    total = np.cumsum(samples[order, 6])
    at = lambda q: samples[order[np.searchsorted(total, q * total[-1])], 4] / METRE
    return at(0.05), at(0.25), at(0.5), float(samples[samples[:, 4] < 2.0 * METRE, 6].sum() / total[-1])


def stems(names):
    if names:
        found = []
        for name in names:
            name = name.lower().removeprefix("room")
            found += [f"room{name}"] if len(name) == 4 else [f"room{name}0", f"room{name}1"]
        return found
    return sorted(p.stem for p in INSTALLED.glob("Stage*/room*.r1m"))


def build(stem, workers=3):
    options = settings(stem)
    source = source_of(stem)
    out = WORK / f"Stage{stem[4]}" / f"{stem}.r1m"
    if options.get("skip"):
        out.unlink(missing_ok=True)
        return f"{stem} skipped: {options['skip']}"
    twin = out.with_name(f"{stem[:-1]}0.r1m")
    if stem[-1] == "1" and options.get("twins", True) and source.read_bytes() == source_of(stem[:-1] + "0").read_bytes():
        if twin.exists():
            for suffix in (".r1m", ".space"):
                copy = out.with_suffix(suffix)
                copy.unlink(missing_ok=True)
                os.link(twin.with_suffix(suffix), copy)
            return f"{stem} same as {twin.stem}"
    room = Room(source)
    if not room.floor.any():
        return f"{stem} skipped: no floor of its own"
    if options.get("keep_field"):               # uneven rock ([relief]): solved once, from its flat walls
        kept = INSTALLED / f"Stage{stem[4]}" / f"{stem}.space"
        out.parent.mkdir(parents=True, exist_ok=True)
        for path in (out, out.with_suffix(".space")):
            path.unlink(missing_ok=True)
        atomic_copy2(kept, out.with_suffix(".space"))
        subprocess.run([str(TOOL), "apply", str(source), str(kept), str(out), "--workers", str(workers)], check=True)
        return f"{stem} moved by its installed field"
    before = width_report(room, options)
    pair = options.get("same_as")               # one model with the room across the stair: one field
    basis = Room(source_of(f"room{pair}{stem[-1]}")) if pair else room
    low, field, samples, push, got = solve(basis, settings(f"room{pair}0") if pair else options)
    if pair:
        low = low + np.array(options["shift"])
    space = out.with_suffix(".space")
    write_field(space, low, field, room)
    twin.unlink(missing_ok=True) if stem[-1] == "0" else None
    carpets = [part for box, to in straight_carpets(options.get("carpets", []), low, field)
               for part in ("--straight", ",".join(map(str, box + to)))]
    subprocess.run([str(TOOL), "apply", str(source), str(space), str(out), "--workers", str(workers), *carpets], check=True)
    moved = Room(out)
    after = width_report(moved, options)
    rows, stretched = collision(stem, space)
    if not stretched:                       # a .layout stretch is applied first in the game
        solid = ((rows[:, 9] & 0x300) != 0) & np.isin(rows[:, 8] & 0xFF, (1, 3, 5))
        rows = np.unique(rows[solid], axis=0)
        placed = keep_ladders(rows, reach_walls(moved, rows), ladders(stem))
        with open(space, "a") as f:
            for row, to in zip(rows, placed):
                if (to != row[4:8]).any():
                    f.write("box " + " ".join(str(v) for v in [*row[:4], *to]) + "\n")
    text = lambda r: "-" if r is None else f"{r[0]:.2f}/{r[1]:.2f}/{r[2]:.2f} under2m {100 * r[3]:.0f}%"
    missed = float(np.abs(got - push).max()) if len(push) else 0
    return f"{stem} {text(before)} -> {text(after)} most {np.abs(field).max():.0f} missed {missed:.0f}"


def collision(stem, field):
    """The RDT's solid boxes before and after the field, from the game's own code."""
    rdt = ROOT / f"assets/USA/Stage{stem[4]}/{stem.upper()}.RDT"
    text = subprocess.run([str(TOOL), "check", str(rdt), str(field)], check=True, capture_output=True, text=True).stdout
    rows = np.array([[int(v) for v in line.split()[1:]] for line in text.splitlines() if line.startswith("box")])
    layout = INSTALLED / f"Stage{stem[4]}" / f"{stem}.layout"
    return rows.reshape(-1, 10), layout.exists() and "_x " in layout.read_text()


def ladders(stem):
    """The points people walk to before they climb: action zones of kind 0x0C."""
    rdt = ROOT / f"assets/USA/Stage{stem[4]}/{stem.upper()}.RDT"
    return [struct.unpack_from("<2H", a, 13) for op, a in commands(rdt) if op == 0x0D and a[9] == 0x0C]


def keep_ladders(rows, placed, points):
    """A box that holds a ladder stays where it was: the climb starts within 900
    units of the point inside it and ends a fixed way beyond, so a face moved
    towards the people leaves them walking against it for ever."""
    for row, to in zip(rows, placed):
        if any(row[0] <= x <= row[2] and row[1] <= z <= row[3] for x, z in points):
            to[:] = row[:4]
    return placed


def body_obstacles(room, low, shape, step):
    """Grid of what a body cannot be inside: walls, furniture, no floor."""
    nz, nx = shape
    grid = np.stack(np.meshgrid(low[0] + step * np.arange(nx), low[1] + step * np.arange(nz)), axis=-1)
    solid = ~inside(grid.reshape(-1, 2), room.p[room.floor][:, :, [0, 2]]).reshape(shape)
    p = room.p[~room.walk]
    top, bottom = p[:, :, 1].min(axis=1), p[:, :, 1].max(axis=1)
    reach = np.zeros(len(p), bool)
    for level in room.levels():
        reach |= (top < level - 150) & (bottom > level - 2000)
    p = p[reach]
    for start in range(0, len(p), 200000):              # points on every triangle, one step apart
        part = p[start:start + 200000][:, :, [0, 2]]
        size = np.linalg.norm(part - np.roll(part, 1, axis=1), axis=2).max(axis=1)
        count = np.clip(np.ceil(size / step).astype(int), 1, 64)
        for n in np.unique(count):
            t = part[count == n]
            for i in range(n + 1):
                for j in range(n + 1 - i):
                    at = t[:, 0] + (t[:, 1] - t[:, 0]) * i / n + (t[:, 2] - t[:, 0]) * j / n
                    cell = np.round((at - low) / step).astype(int)
                    ok = (cell >= 0).all(axis=1) & (cell[:, 0] < nx) & (cell[:, 1] < nz)
                    solid[cell[ok, 1], cell[ok, 0]] = True
    return solid


def reach_walls(room, rows):
    """Boxes [x0 z0 x1 z1] whose faces stop people well short of the wall are
    drawn back to it, where the strip between is bare floor."""
    step = 50
    floor = room.p[room.floor][:, :, [0, 2]].reshape(-1, 2)
    low = floor.min(axis=0) - 1000
    shape = tuple(np.ceil((floor.max(axis=0) + 1000 - low) / step).astype(int)[::-1])
    solid = body_obstacles(room, low, shape, step)
    boxes = rows[:, 4:8].astype(float)
    kinds = rows[:, 8] & 0xFF
    free = standing(boxes, kinds, low, shape, step, 390)
    out = boxes.copy()
    deepest = 1300
    for n, box in enumerate(boxes):
        if kinds[n] == 3:
            continue
        for side in range(4):                                # low x, low z, high x, high z
            axis, away = side % 2, 1 if side >= 2 else -1    # away: from the box to the people
            lo, hi = box[1 - axis], box[3 - axis]
            spans = np.arange(max(lo, low[1 - axis]), min(hi, low[1 - axis] + step * (shape[axis] - 1)), step)
            if not len(spans):
                continue
            along = np.round((spans - low[1 - axis]) / step).astype(int)
            front = int(round((box[side] + away * 420 - low[axis]) / step))
            back = np.round((box[side] - away * np.arange(-150, deepest, step) - low[axis]) / step).astype(int)
            if not 0 <= front < shape[1 - axis]:
                continue
            back = back[(back >= 0) & (back < shape[1 - axis])]
            pick = (lambda a, b: (b, a)) if axis == 0 else (lambda a, b: (a, b))
            walked = free[pick(front, along)]
            if walked.sum() < 4 or not len(back):
                continue
            strip = solid[pick(back[:, None], along[walked][None])] if axis == 0 else solid[back[:, None], along[walked][None]]
            hit = np.where(strip.any(axis=0), strip.argmax(axis=0) * step - 150, deepest)
            if np.percentile(hit, 50) >= deepest:            # open floor behind: closed for another reason
                continue
            depth = np.percentile(hit, 8) - ARM_ROOM
            if depth > 60:
                out[n, side] = box[side] - away * depth
        for a in (0, 1):
            if out[n, a + 2] - out[n, a] < 40:
                out[n, a], out[n, a + 2] = box[a], box[a + 2]
    return np.clip(np.round(out), 0, 65535).astype(int)


def standing(boxes, kinds, low, shape, step, radius):
    """Grid of where a body of this radius can stand."""
    xs, zs = low[0] + step * np.arange(shape[1]), low[1] + step * np.arange(shape[0])
    free = np.ones(shape, bool)
    for (x0, z0, x1, z1), kind in zip(boxes, kinds):
        if kind & 0xFF == 3:
            free &= np.hypot(xs[None] - (x0 + x1) / 2, zs[:, None] - (z0 + z1) / 2) >= (x1 - x0) / 2 + radius
        else:
            i = (xs > x0 - radius) & (xs < x1 + radius)
            j = (zs > z0 - radius) & (zs < z1 + radius)
            free[np.ix_(j, i)] = False
    return free


def pushables(stem):
    """(slot, centre, half size) of the room's objects that can be pushed, from its scripts."""
    import mine_room_scd
    data = (ROOT / f"assets/USA/Stage{stem[4]}/{stem.upper()}.RDT").read_bytes()
    found, at = set(), struct.unpack_from("<I", data, 0x60)[0]
    while at + 2 < len(data) and (size := struct.unpack_from("<H", data, at)[0]):
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            mine_room_scd.decode(data, at + 2, min(at + size, len(data)), stem)
        for match in re.finditer(r"0x([0-9a-f]+): 1F omodel_set", text.getvalue()):
            record = data[int(match[1], 16):int(match[1], 16) + 28]
            x, _, z = struct.unpack_from("<3h", record, 4)
            size_x, size_z = struct.unpack_from("<2h", record, 24)
            if record[2] & 0x23 == 1 and size_x and size_z:      # cmd_omodel_set: solid, free to move
                found.add((record[1], (x, z), (size_x / 2, size_z / 2)))
        at += size
    return sorted(found)


def travel(boxes, centre, half, axis, way):
    """How far an object slides along an axis before a box stops it."""
    free, other = 6000.0, 1 - axis
    for box in boxes:
        low, high = box[:2], box[2:]
        if not (low[other] + 1 < centre[other] + half[other] and centre[other] - half[other] < high[other] - 1):
            continue
        ahead = low[axis] - centre[axis] - half[axis] if way > 0 else centre[axis] - half[axis] - high[axis]
        if ahead > -1:
            free = min(free, max(ahead, 0))
        elif (low[axis] + high[axis] - 2 * centre[axis]) * way > 0 and -ahead < high[axis] - low[axis] + 2 * half[axis]:
            free = 0.0                                          # already against it
    return free


def check(stem):
    """The widened floor against the drawn walls: nobody can leave the room,
    nothing that was reachable is closed off, and people stop at the walls."""
    path = WORK / f"Stage{stem[4]}" / f"{stem}.r1m"
    if not path.exists():
        return f"{stem} not built"
    rows, stretched = collision(stem, path.with_suffix(".space"))
    if stretched:
        return f"{stem} has its own .layout stretch: check it in the game"
    solid = ((rows[:, 9] & 0x300) != 0) & np.isin(rows[:, 8] & 0xFF, (1, 3, 5))
    rows = rows[solid]
    room = Room(path)
    floor = room.p[room.floor][:, :, [0, 2]].reshape(-1, 2)
    step, radius = 100, 390
    low = floor.min(axis=0) - 1500
    shape = tuple(np.ceil((floor.max(axis=0) + 1500 - low) / step).astype(int)[::-1])
    old = standing(rows[:, :4], rows[:, 8], low, shape, step, radius)
    new = standing(rows[:, 4:8], rows[:, 8], low, shape, step, radius)
    # the room is what lies over its floor; islands of the void do not count
    grid = np.stack(np.meshgrid(low[0] + step * np.arange(shape[1]), low[1] + step * np.arange(shape[0])), axis=-1)
    ground = room.p[room.floor]
    if "same_as" in settings(stem):             # the other storey's floor is not this room's
        ground = ground[np.abs(ground[:, :, 1]).max(axis=1) < 1000]
    over = inside(grid.reshape(-1, 2), ground[:, :, [0, 2]]).reshape(shape)
    old_parts, _ = ndimage.label(old & over)
    new_parts, count = ndimage.label(new)
    sizes = np.bincount(old_parts.ravel())
    problems = []
    kept = np.zeros(shape, bool)
    for part in np.nonzero(sizes > 60)[0]:
        if part == 0:
            continue
        cells = old_parts == part
        hit = np.bincount(new_parts[cells])
        hit[0] = 0
        if hit.sum() == 0:
            problems.append(f"{part} closed")
            continue
        kept |= new_parts == hit.argmax()
        lost = 1 - hit.sum() / cells.sum()
        if lost > 0.03:
            problems.append(f"lost {100 * lost:.0f}% of part {part}")
        if (hit > 40).sum() > 1:
            problems.append(f"part {part} split")
    for slot, centre, half in pushables(stem):      # puzzles need their original straight paths
        for axis, way in ((0, 1), (0, -1), (1, 1), (1, -1)):
            before, after = (travel(rows[:, k:k + 4], centre, half, axis, way) for k in (0, 4))
            if after < before - 60:
                problems.append(f"object {slot} slides {before:.0f} -> {after:.0f} along {'-+'[way > 0]}{'xz'[axis]}")
    edge = kept[0].any() or kept[-1].any() or kept[:, 0].any() or kept[:, -1].any()
    whole, _ = ndimage.label(old)              # some rooms never closed their unused side
    rims = np.unique(np.concatenate([whole[0], whole[-1], whole[:, 0], whole[:, -1]]))
    was_open = np.isin(whole[(old_parts > 0) & (sizes[old_parts] > 60)], rims[rims > 0]).any()
    if edge and not was_open:
        problems.append("OPEN to the outside")
    off = 0 if was_open else (kept & ~over).sum() / max(kept.sum(), 1)
    if off > 0.01:
        problems.append(f"{100 * off:.0f}% of the floor is off the drawn one")
    # where people stop against where the wall is drawn
    rim = kept & ~ndimage.binary_erosion(kept)
    segments = np.concatenate([wall_segments(room, level) for level in room.levels()] or [np.zeros((0, 6))])
    gap = "-"
    if rim.any() and len(segments):
        points = np.concatenate([segments[:, :2] + (segments[:, 2:4] - segments[:, :2]) * t for t in np.linspace(0, 1, 9)])
        distance = cKDTree(points).query(grid[rim])[0]
        gap = "/".join(f"{v / METRE:.2f}" for v in np.percentile(distance, (5, 25, 50)))
    return f"{stem} floor {(old & over & (old_parts > 0)).sum() / 274:.0f} -> {kept.sum() / 274:.0f} m2 centre to wall {gap} " + ("; ".join(problems) or "ok")


def shapes(stem):
    """Furniture whose plan size the built field changes by more than an eighth."""
    path = WORK / f"Stage{stem[4]}" / f"{stem}.space"
    if stem[-1] == "1" or not path.exists():
        return ""
    lines = path.read_text().splitlines()
    x, z, cell, nx, nz = map(int, lines[0].split()[2:])
    field = np.array([line.split() for line in lines[1:1 + nz]], float).reshape(nz, nx, 2)
    room = Room(source_of(stem))
    prop = ~room.shell & ~room.walk
    found = []
    for name in np.unique(room.object[prop]):
        p = room.p[prop & (room.object == name)].reshape(-1, 3)
        plan = p[:, [0, 2]]
        size, height = np.ptp(plan, axis=0), np.ptp(p[:, 1])
        if size.max() > 3200 or size.min() < 250 or height < 300:
            continue
        at = np.stack([(plan[:, 1] - z) / cell, (plan[:, 0] - x) / cell])
        moved = plan + np.stack([ndimage.map_coordinates(field[..., k], at, order=1, mode="nearest") for k in (0, 1)], axis=1)
        now = np.ptp(moved, axis=0)
        if (np.abs(now - size) > np.maximum(60, size / 8)).any():
            found.append(f"{stem} object {name} at {p.mean(axis=0).round().astype(int).tolist()}: "
                         f"{size.round().astype(int).tolist()} -> {now.round().astype(int).tolist()}")
    return "\n".join(found)


def install(stem):
    built = WORK / f"Stage{stem[4]}" / f"{stem}.r1m"
    target = INSTALLED / f"Stage{stem[4]}" / f"{stem}.r1m"
    kept = ORIGINAL / f"Stage{stem[4]}" / f"{stem}.r1m"
    if settings(stem).get("skip"):
        if kept.exists():
            atomic_copy2(kept, target)
            target.with_suffix(".space").unlink(missing_ok=True)
        return f"{stem} installed as authored"
    if not built.exists():
        return f"{stem} not built"
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        atomic_copy2(target, kept)
    atomic_copy2(built, target)
    atomic_copy2(built.with_suffix(".space"), target.with_suffix(".space"))
    return f"{stem} installed"


def tidy(names, work=None):
    """After an install: the built copies are the installed ones, drop them."""
    work = work or WORK
    for stem in names:
        for suffix in (".r1m", ".space"):
            (work / f"Stage{stem[4]}" / (stem + suffix)).unlink(missing_ok=True)


def measure(stem):
    report = width_report(Room(INSTALLED / f"Stage{stem[4]}" / f"{stem}.r1m"), settings(stem))
    return f"{stem} -" if report is None else "%s narrowest %.2f quarter %.2f median %.2f m, under 2 m %.0f%%" % (
        stem, *report[:3], 100 * report[3])


def run(command, stem):
    try:
        return {"measure": measure, "build": build, "check": check, "shapes": shapes, "install": install}[command](stem)
    except Exception as error:   # one bad room must not stop the rest
        return f"{stem} FAILED {type(error).__name__}: {error}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["measure", "build", "check", "shapes", "install"])
    parser.add_argument("rooms", nargs="*")
    parser.add_argument("--keep", action="store_true", help="install: keep the built copies in build/room-space")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 3))
    args = parser.parse_args()
    build_tool()
    names = [s for s in stems(args.rooms) if source_of(s).exists()]

    failed = 0
    with ProcessPoolExecutor(args.jobs) as pool:
        for variant in "01":                       # the second variants are mostly links to the first
            for line in pool.map(run, [args.command] * len(names), [s for s in names if s[-1] == variant]):
                failed += " FAILED " in line
                if line:
                    print(line, flush=True)
    if args.command == "install":
        for root in (INSTALLED, ORIGINAL):         # the two players' copies are one file on the disk
            compact_mods(root, apply=True)
        if not failed and not args.keep:
            tidy(names)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
