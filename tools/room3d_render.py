#!/usr/bin/env python3
"""Render a built Room3D room from any pose, the way the game's modern camera
draws it (docs/ROOM3D_QUALITY_PLAN.md 3.1).

The runtime (src/game/Room3D.cpp, LoadRoomMesh and the GPU draw list) paints
each triangle in one of four ways, and this module reproduces each:

* projected art: UVs are where the corner lands in its camera's 320x240
  frame (RDT camera moved by its "artcam" offset), texture is that camera's
  background (the HD .webp when the pack has one), colour is the camera gain;
* projected art fading into a tile: the tile is drawn underneath (box-mapped,
  vertex colour times the patch tint), the art over it with the corner alpha;
* tiled art: a square of a camera's art resampled through its projection,
  lighting flattened by a wide box blur, mirrored to 2n x 2n, box-mapped with
  a repeat of 2 * side, vertex colour times the patch tint;
* procedural: the material's texture times vertex colour, Kd and the
  material's "tint" line.

The modern camera culls shell faces turned away from the eye (groups wall*,
floor*, ceiling*, door*, gallery*, stair*, shaft*, solid*, and faces before
any group line); everything else is two-sided. Hidden-camera groups do not
apply to the free camera.

Besides the colour image, every render can return per-pixel object labels
(from the builder's "# obj LABEL KIND" comments) and the source class of
each pixel (art, tile, procedural, void), which the audits use.

    room3d_render.py BUILT_DIR --rdt ROOM.RDT --eye X Y Z --target X Y Z --out view.png
"""

from __future__ import annotations

import argparse
import math
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_projection import art_cameras, camera_basis  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 854, 480
MODERN_FOCAL = 220.0            # ModernCamera.cpp kFocal, in 320x240 units
SHELL_PREFIXES = ("wall", "floor", "ceiling", "door", "gallery", "stair", "shaft", "solid")
SOURCE_VOID, SOURCE_ART, SOURCE_TILE, SOURCE_PROCEDURAL = 0, 1, 2, 3
SOURCE_NAMES = {SOURCE_VOID: "void", SOURCE_ART: "art", SOURCE_TILE: "tile",
                SOURCE_PROCEDURAL: "procedural"}


# --------------------------------------------------------------------- files --
def projection_camera(c):
    if "0" <= c <= "9":
        return ord(c) - ord("0")
    if "a" <= c <= "v":
        return ord(c) - ord("a") + 10
    return -1


def tile_index(c):
    if "0" <= c <= "9":
        return ord(c) - ord("0")
    if "a" <= c <= "z":
        return ord(c) - ord("a") + 10
    if "A" <= c <= "Z":
        return ord(c) - ord("A") + 36
    return -1


@dataclass
class Patch:
    index: int
    material: str
    camera: int
    side: float
    origin: np.ndarray
    a: np.ndarray
    b: np.ndarray
    tint: np.ndarray


@dataclass
class Projection:
    faces: str = ""
    tints: dict = field(default_factory=dict)
    gains: dict = field(default_factory=dict)
    patches: dict = field(default_factory=dict)
    tiles: str = ""
    fades: str = ""


def read_projection(path):
    """The .proj sidecar as LoadProjection parses it."""
    proj = Projection()
    if not path.exists():
        return proj
    lines = path.read_text().splitlines()
    if not lines or not lines[0].startswith("proj1") or len(lines) < 2:
        return proj
    proj.faces = lines[1].strip()
    for line in lines[2:]:
        w = line.split()
        if not w:
            continue
        if w[0] == "tint" and len(w) >= 5:
            proj.tints[w[1]] = np.clip(np.array(w[2:5], dtype=float), 0, 4)
        elif w[0] == "gain" and len(w) >= 5:
            proj.gains[int(float(w[1]))] = np.clip(np.array(w[2:5], dtype=float), 0.25, 4)
        elif w[0] == "tiles" and len(w) >= 2:
            proj.tiles = w[1]
        elif w[0] == "fade" and len(w) >= 2:
            proj.fades = w[1]
        elif w[0] == "patch" and len(w) >= 17:
            v = np.array(w[3:17], dtype=float)
            if v[0] < 0 or v[0] >= 32 or v[1] < 10:
                continue
            proj.patches[int(float(w[1]))] = Patch(int(float(w[1])), w[2], int(v[0]), float(v[1]),
                                                   v[2:5], v[5:8], v[8:11], np.clip(v[11:14], 0, 16))
    return proj


def read_mtl(path):
    """{material: (Kd, texture path or None)}."""
    materials, current = {}, None
    if not path.exists():
        return materials
    for line in path.read_text().splitlines():
        w = line.split("#", 1)[0].split()
        if not w:
            continue
        if w[0] == "newmtl":
            current = w[1]
            materials[current] = [np.ones(3), None, False]
        elif current and w[0] == "Kd":
            materials[current][0] = np.array(w[1:4], dtype=float)
            materials[current][2] = True
        elif current and w[0] == "map_Kd":
            materials[current][1] = path.parent / " ".join(w[1:])
    return materials


def read_opacities(path):
    """Match runtime MTL d parsing: invalid records retain the last valid value."""
    result, current = {}, None
    if not path.exists():
        return result
    for line in path.read_text().splitlines():
        words = line.split("#", 1)[0].split()
        if words and words[0] == "newmtl" and len(words) >= 2:
            current = words[1]
            result[current] = 1.0
        elif current is not None and words and words[0] == "d" and len(words) == 2:
            try:
                value = float(words[1])
            except ValueError:
                continue
            if math.isfinite(value) and 0 <= value <= 1:
                result[current] = value
    return result


def read_backdrops(obj_path):
    sidecar = Path(obj_path).with_suffix(".cameras")
    out = set()
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            w = line.split("#", 1)[0].split()
            if len(w) >= 2 and w[0] == "backdrop":
                out.add(int(w[1]))
    return out


@dataclass
class Mesh:
    positions: np.ndarray          # (T, 3, 3)
    colors: np.ndarray             # (T, 3, 3) vertex colours from the OBJ
    uvs: np.ndarray                # (T, 3, 2)
    alpha: np.ndarray              # (T, 3) fade alpha (1 unless faded)
    face: np.ndarray               # (T,) OBJ face index
    material: list                 # (T,) material name
    shell: np.ndarray              # (T,) bool
    groups: list                   # (T,) frozenset of group names
    label: np.ndarray              # (T,) object index into labels (-1: none)
    labels: list                   # [(label, kind)]


def read_obj(path):
    """Triangles of a (split) room OBJ with everything the runtime keeps."""
    verts, cols, texcoords = [], [], []
    pos, col, uv, alpha, face_of, mats, shells, groups_of, label_of = ([] for _ in range(9))
    labels, label_index = [], {}
    material, groups, shell, current = "default", frozenset(), True, -1
    face_count = 0
    corner_base = 0
    corners = []          # (triangle, vertex slot, corner index) for fades
    for line in Path(path).read_text().splitlines():
        if line.startswith("# obj "):
            w = line.split()
            if w[2] == "-":
                current = -1
            else:
                key = (w[2], w[3] if len(w) > 3 else "")
                if key not in label_index:
                    label_index[key] = len(labels)
                    labels.append(key)
                current = label_index[key]
            continue
        w = line.split("#", 1)[0].split()
        if not w:
            continue
        kind = w[0]
        if kind == "v":
            v = [float(x) for x in w[1:]]
            verts.append(v[:3])
            cols.append(v[3:6] if len(v) >= 6 else [1.0, 1.0, 1.0])
        elif kind == "vt":
            texcoords.append([float(w[1]), float(w[2])])
        elif kind == "g":
            groups = frozenset(w[1:])
            shell = any(g.startswith(SHELL_PREFIXES) for g in groups)
        elif kind == "usemtl":
            material = w[1] if len(w) > 1 else "default"
        elif kind == "f":
            refs = []
            for ref in w[1:]:
                fields = ref.split("/")
                vi = int(fields[0])
                vi = vi - 1 if vi > 0 else len(verts) + vi
                ti = int(fields[1]) if len(fields) > 1 and fields[1] else None
                if ti is not None:
                    ti = ti - 1 if ti > 0 else len(texcoords) + ti
                refs.append((vi, ti))
            for i in range(1, len(refs) - 1):
                tri = (refs[0], refs[i], refs[i + 1])
                pos.append([verts[r[0]] for r in tri])
                col.append([cols[r[0]] for r in tri])
                uv.append([texcoords[r[1]] if r[1] is not None else [0.0, 0.0] for r in tri])
                alpha.append([1.0, 1.0, 1.0])
                face_of.append(face_count)
                mats.append(material)
                shells.append(shell)
                groups_of.append(groups)
                label_of.append(current)
                for slot, corner in enumerate((0, i, i + 1)):
                    corners.append((len(pos) - 1, slot, corner_base + corner))
            corner_base += len(refs)
            face_count += 1
    mesh = Mesh(np.array(pos, dtype=np.float32).reshape(-1, 3, 3),
                np.array(col, dtype=np.float32).reshape(-1, 3, 3),
                np.array(uv, dtype=np.float32).reshape(-1, 3, 2),
                np.array(alpha, dtype=np.float32).reshape(-1, 3),
                np.array(face_of, dtype=np.int32), mats,
                np.array(shells, dtype=bool), groups_of,
                np.array(label_of, dtype=np.int32), labels)
    mesh.corners = corners
    mesh.face_count = face_count
    return mesh


# ------------------------------------------------------------------ the art --
def art_path(stage, room, camera, hd_root, originals):
    """The background the runtime would load for (stage, room, camera): the HD
    pack's RCsrrc.webp, else the original (evidence camera*-original.png)."""
    file_stage = stage - 5 if stage > 5 else stage     # revisit stages reuse 1/2
    if hd_root:
        hd = Path(hd_root) / f"Stage{file_stage}" / f"RC{file_stage}{room:02X}{camera:X}.webp"
        if hd.exists():
            return hd
    if originals:
        original = Path(originals) / f"camera{camera}-original.png"
        if original.exists():
            return original
    return None


def load_rgb(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)


def load_material_image(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGBA" if "A" in image.getbands() else "RGB"), dtype=np.float32)


def screen_of(points, camera, width, height):
    view = (np.asarray(points, float) - np.array(camera["origin"], float)) @ camera_basis(camera).T
    z = view[..., 2]
    sx = (view[..., 0] / np.maximum(z, 1.0) * camera["fov"] + 160.0) * width / 320.0
    sy = (view[..., 1] / np.maximum(z, 1.0) * camera["fov"] + 120.0) * height / 240.0
    return sx, sy, z


def build_patch_texture(patch, camera, image, *, flatten_light=True):
    """BuildPatchTexture: resample and mirror the square to 2n x 2n.

    Lighting is flattened by default. Static metal exemplars can preserve
    photographed highlights with flatten_light=False. Returns RGB and density.
    """
    if not isinstance(flatten_light, bool):
        raise ValueError("exemplar flatten_light must be true or false")
    height, width = image.shape[:2]
    corners = np.array([patch.origin, patch.a, patch.b], float)
    sx, sy, z = screen_of(corners, camera, width, height)
    if (z < 1.0).any():
        return None, 0.0
    side_a = math.hypot(sx[1] - sx[0], sy[1] - sy[0])
    side_b = math.hypot(sx[2] - sx[0], sy[2] - sy[0])
    n = 32
    while n < 512 and n < max(side_a, side_b):
        n *= 2
    s = (np.arange(n) + 0.5) / n
    ss, tt = np.meshgrid(s, s)                         # [j, i]
    p = (patch.origin + ss[..., None] * (patch.a - patch.origin)
         + tt[..., None] * (patch.b - patch.origin))
    px, py, _ = screen_of(p, camera, width, height)
    x = np.clip(px - 0.5, 0, width - 1.001)
    y = np.clip(py - 0.5, 0, height - 1.001)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    tile = ((image[y0, x0] * (1 - fx) + image[y0, x0 + 1] * fx) * (1 - fy)
            + (image[y0 + 1, x0] * (1 - fx) + image[y0 + 1, x0 + 1] * fx) * fy)
    lum = tile @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    mean = lum.mean()
    radius = n // 4
    blur = lum
    for axis in (1, 0):
        padded = np.concatenate([np.flip(blur, axis).take(range(n - radius, n), axis=axis),
                                 blur,
                                 np.flip(blur, axis).take(range(0, radius), axis=axis)], axis=axis)
        csum = np.cumsum(padded, axis=axis, dtype=np.float64)
        csum = np.concatenate([np.zeros_like(csum.take([0], axis=axis)), csum], axis=axis)
        width_k = 2 * radius + 1
        blur = ((csum.take(range(width_k, width_k + n), axis=axis)
                 - csum.take(range(0, n), axis=axis)) / width_k).astype(np.float32)
    factor = np.clip(mean / np.maximum(blur, 1.0), 0.5, 2.0)
    flat = np.minimum(tile * factor[..., None], 255.0) if flatten_light else tile
    mirrored = np.concatenate([flat, flat[:, ::-1]], axis=1)
    mirrored = np.concatenate([mirrored, mirrored[::-1]], axis=0)
    density = max(side_a, side_b) / max(np.linalg.norm(patch.a - patch.origin),
                                         np.linalg.norm(patch.b - patch.origin), 1.0)
    return mirrored, density


def box_axes(n):
    ax, ay, az = np.abs(n[..., 0]), np.abs(n[..., 1]), np.abs(n[..., 2])
    length = np.sqrt(ax * ax + ay * ay + az * az)
    a = np.zeros(n.shape, np.float32)
    b = np.zeros(n.shape, np.float32)
    floor = ay >= 0.7071 * length
    xwall = ~floor & (ax > az)
    zwall = ~floor & ~xwall
    a[floor, 0] = 1
    b[floor, 2] = 1
    a[xwall, 2] = 1
    b[xwall, 1] = -1
    a[zwall, 0] = 1
    b[zwall, 1] = -1
    return a, b


def tile_uvs(tri, side):
    """TileUVs: box-mapped, a mirrored repeat of 2 * side."""
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    a, b = box_axes(n)
    scale = 1.0 / (2.0 * side[:, None])
    u = np.einsum("tvk,tk->tv", tri, a) * scale
    w = 1.0 - np.einsum("tvk,tk->tv", tri, b) * scale
    return np.stack([u, w], axis=-1)


# ------------------------------------------------------------------- scene --
@dataclass
class Draw:
    texture: str                   # key into Scene.textures
    wrap: bool
    linear: bool
    blend: bool
    order: int                     # draw pass: 0 opaque, 1 alpha over
    positions: np.ndarray          # (N, 3, 3)
    uvs: np.ndarray                # (N, 3, 2)
    colors: np.ndarray             # (N, 3, 4)
    source: int                    # SOURCE_* of these pixels
    labels: np.ndarray             # (N,)
    shell: np.ndarray              # (N,)
    materials: np.ndarray = None   # (N,) index into Scene.material_names
    dissolve: bool = False         # material alpha, separate from projected-art fades
    paint: int = 0                 # 1 + camera for art, 64 + patch for tiles, 200 procedural


@dataclass
class Scene:
    name: str
    mesh: Mesh
    draws: list
    textures: dict                 # key -> float RGB (H, W, 3) 0-255
    cameras: dict
    bounds: tuple


def room_ids(obj_path):
    m = re.match(r"room(\d)([0-9a-f]{2})", Path(obj_path).stem.lower())
    return int(m.group(1)), int(m.group(2), 16)


def load_scene(obj_path, rdt_path, hd_root=None, originals=None):
    """Everything the runtime draws for the built room at `obj_path`."""
    obj_path, rdt_path = Path(obj_path), Path(rdt_path)
    stage, room = room_ids(obj_path)
    mesh = read_obj(obj_path)
    proj = read_projection(obj_path.with_suffix(".proj"))
    valid = bool(proj.faces) and len(proj.faces) == mesh.face_count
    materials = read_mtl(obj_path.with_suffix(".mtl"))
    opacities = read_opacities(obj_path.with_suffix(".mtl"))
    cameras = {c["index"]: c for c in art_cameras(rdt_path, obj_path)}
    backdrops = read_backdrops(obj_path)
    textures = {}

    # Fades: per face corner, opacity 0-9.
    if valid and proj.fades:
        for tri, slot, corner in mesh.corners:
            if corner < len(proj.fades) and proj.fades[corner].isdigit():
                mesh.alpha[tri, slot] = int(proj.fades[corner]) / 9.0

    # Camera art and the tiles cut from it.
    art_ok, patch_ok, densities = set(), {}, {}
    if valid:
        for k, camera in cameras.items():
            backdrop = k in backdrops
            if backdrop and not any(p.camera == k for p in proj.patches.values()):
                continue
            path = art_path(stage, room, k, hd_root, originals)
            if path is None or camera["roll"] != 0 or camera["fov"] <= 0:
                continue
            image = load_rgb(path)
            if not backdrop:
                textures[f"art{k}"] = image
                art_ok.add(k)
            for patch in proj.patches.values():
                if patch.camera == k and patch.index not in patch_ok:
                    tile, density = build_patch_texture(patch, camera, image)
                    if tile is not None:
                        textures[f"patch{patch.index}"] = tile
                        patch_ok[patch.index] = patch
                        densities[patch.index] = density

    material_keys = {}
    for name, (kd, tex, _) in materials.items():
        if tex is not None and Path(tex).exists():
            textures[f"mat:{name}"] = load_material_image(tex)
            material_keys[name] = f"mat:{name}"
    textures["white"] = np.full((1, 1, 3), 255.0, np.float32)

    T = len(mesh.material)
    projection = np.full(T, -1, np.int32)
    tile = np.full(T, -1, np.int32)
    if valid:
        cams = np.array([projection_camera(c) for c in proj.faces], np.int32)
        projection = cams[mesh.face]
        if proj.tiles:
            tiles = np.array([tile_index(c) for c in proj.tiles] + [-1], np.int32)
            idx = np.minimum(mesh.face, len(proj.tiles))
            tile = tiles[idx]
    projected = np.array([p in art_ok for p in projection]) & (projection >= 0)
    has_tile = np.array([t in patch_ok for t in tile])

    material_names = sorted(set(mesh.material))
    material_index = np.array([material_names.index(m) for m in mesh.material], np.int32)
    groups = {}

    def add(key, mask, uvs, colors, wrap, linear, blend, order, source):
        if not mask.any():
            return
        # Dissolved geometry is split per object so panes can sort from either side.
        if order == 2 and len(np.unique(mesh.label[mask])) > 1:
            for label in np.unique(mesh.label[mask]):
                add(key, mask & (mesh.label == label), uvs, colors, wrap, linear, blend, order, source)
            return
        k = (key, order, int(mesh.label[mask][0]) if order == 2 else -1)
        paint = (1 + int(key[3:]) if key.startswith("art") else 64 + int(key[5:]) if key.startswith("patch") else 200)
        entry = groups.setdefault(k, dict(key=key, wrap=wrap, linear=linear, blend=blend,
                                          order=order, source=source, paint=paint, parts=[]))
        entry["parts"].append((mesh.positions[mask], uvs[mask], colors[mask],
                               mesh.label[mask], mesh.shell[mask], material_index[mask]))

    ones = np.ones((T, 3, 1), np.float32)
    # Projected art.
    for k in sorted(art_ok):
        mask = projected & (projection == k)
        if not mask.any():
            continue
        cam = cameras[k]
        sx, sy, _ = screen_of(mesh.positions[mask], cam, 320, 240)
        art_uv = np.zeros((T, 3, 2), np.float32)
        art_uv[mask, :, 0] = sx / 320.0
        art_uv[mask, :, 1] = 1.0 - sy / 240.0
        gain = proj.gains.get(k, np.ones(3))
        fading = mask & has_tile & (mesh.alpha < 0.999).any(axis=1)
        plain = mask & ~fading
        colors = np.concatenate([np.broadcast_to(gain, (T, 3, 3)), ones], axis=-1).astype(np.float32)
        add(f"art{k}", plain, art_uv, colors, False, True, False, 0, SOURCE_ART)
        if fading.any():
            for index in np.unique(tile[fading]):
                sub = fading & (tile == index)
                patch = patch_ok[int(index)]
                tuv = np.zeros((T, 3, 2), np.float32)
                tuv[sub] = tile_uvs(mesh.positions[sub], np.full(sub.sum(), patch.side, np.float32))
                under = np.concatenate([mesh.colors * patch.tint, ones], axis=-1).astype(np.float32)
                add(f"patch{int(index)}", sub, tuv, under, True, True, False, 0, SOURCE_TILE)
            over = np.concatenate([np.ones((T, 3, 3), np.float32), mesh.alpha[..., None]], axis=-1)
            add(f"art{k}", fading, art_uv, over, False, True, True, 1, SOURCE_ART)

    # Tiled art and procedural materials.
    rest = ~projected
    for index in sorted(patch_ok):
        sub = rest & has_tile & (tile == index)
        if not sub.any():
            continue
        patch = patch_ok[index]
        tuv = np.zeros((T, 3, 2), np.float32)
        tuv[sub] = tile_uvs(mesh.positions[sub], np.full(sub.sum(), patch.side, np.float32))
        colors = np.concatenate([mesh.colors * patch.tint, ones], axis=-1).astype(np.float32)
        add(f"patch{index}", sub, tuv, colors, True, True, False, 0, SOURCE_TILE)
    procedural = rest & ~has_tile
    names = np.array(mesh.material, dtype=object)
    # Static paint: a material whose texture is a square cut from the art.
    sidecar = obj_path.with_suffix(".cameras")
    static = {line.split()[2] for line in (sidecar.read_text().splitlines() if sidecar.exists() else [])
              if line.startswith("# statictile ")}
    for name in sorted(set(names[procedural])):
        sub = procedural & (names == name)
        kd = materials.get(name, [np.ones(3), None, False])[0]
        tint = proj.tints.get(name, np.ones(3)) if valid else np.ones(3)
        colors = np.concatenate([mesh.colors * kd * tint, ones], axis=-1).astype(np.float32)
        key = material_keys.get(name, "white")
        # A door leaf's own texture is rectified art (room3d_door_art).
        source = (SOURCE_ART if name.split(".")[0] in ("doorart", "flatart")
                  else SOURCE_TILE if name in static else SOURCE_PROCEDURAL)
        opacity = opacities.get(name, 1.0)
        if opacity < 1:
            colors[..., 3] *= opacity
        add(key, sub, mesh.uvs, colors, True, source != SOURCE_PROCEDURAL,
            opacity < 1, 2 if opacity < 1 else 0, source)

    draws = []
    for entry in sorted(groups.values(), key=lambda e: e["order"]):
        parts = entry.pop("parts")
        draws.append(Draw(texture=entry["key"], wrap=entry["wrap"], linear=entry["linear"],
                          blend=entry["blend"], order=entry["order"], dissolve=entry["order"] == 2,
                          positions=np.concatenate([p[0] for p in parts]),
                          uvs=np.concatenate([p[1] for p in parts]),
                          colors=np.concatenate([p[2] for p in parts]),
                          source=entry["source"], paint=entry["paint"],
                          labels=np.concatenate([p[3] for p in parts]),
                          shell=np.concatenate([p[4] for p in parts]),
                          materials=np.concatenate([p[5] for p in parts])))
    lo = mesh.positions.reshape(-1, 3).min(0)
    hi = mesh.positions.reshape(-1, 3).max(0)
    scene = Scene(obj_path.stem, mesh, draws, textures, cameras, (lo, hi))
    scene.densities = densities
    scene.material_names = material_names
    scene.patch_camera = {i: patch.camera for i, patch in patch_ok.items()}
    scene.patch_side = {i: patch.side for i, patch in patch_ok.items()}
    scene.valid_projection = valid
    return scene


# ---------------------------------------------------------------- renderer --
VERTEX_SHADER = """
#version 330
uniform mat4 mvp;
in vec3 in_pos;
in vec2 in_uv;
in vec4 in_color;
in vec3 in_normal;
in float in_shell;
in float in_label;
in float in_mat;
out vec2 uv;
out vec4 color;
out vec3 world;
flat out vec3 normal;
flat out float shell;
flat out float label;
flat out float mat;
void main() {
    gl_Position = mvp * vec4(in_pos, 1.0);
    uv = in_uv;
    color = in_color;
    world = in_pos;
    normal = in_normal;
    shell = in_shell;
    label = in_label;
    mat = in_mat;
}
"""

FRAGMENT_SHADER = """
#version 330
uniform sampler2D tex;
uniform vec3 eye;
uniform int mode;          // 0 colour, 1 ids, 2 normals
uniform float source;
uniform float paint;
uniform int alpha_blend;
uniform int material_dissolve;
in vec2 uv;
in vec4 color;
in vec3 world;
flat in vec3 normal;
flat in float shell;
flat in float label;
flat in float mat;
out vec4 fragment;
void main() {
    if (shell > 0.5 && dot(normal, eye - world) < 0.0) discard;
    vec4 texel = texture(tex, vec2(uv.x, 1.0 - uv.y));
    // Source-ID diagnostics include even a fully dissolved material. Only
    // holes in the image itself have no cutout surface to identify.
    if (material_dissolve == 1 && texel.a <= 0.01) discard;
    if (mode == 3) {
        if (alpha_blend == 1 && material_dissolve == 0) discard;
        float m = mat + 1.0;
        fragment = vec4(mod(m, 256.0) / 255.0, floor(m / 256.0) / 255.0, 0.0, 1.0);
        return;
    }
    if (mode == 2) {
        if (alpha_blend == 1 && material_dissolve == 0) discard;
        fragment = vec4(normalize(normal) * 0.5 + 0.5, 1.0);
        return;
    }
    if (mode == 1) {
        if (alpha_blend == 1 && material_dissolve == 0 && color.a < 0.5) discard;
        float id = label + 1.0;
        fragment = vec4(mod(id, 256.0) / 255.0, floor(id / 256.0) / 255.0, source / 255.0, paint / 255.0);
        return;
    }
    fragment = vec4(texel.rgb * color.rgb, texel.a * color.a);
}
"""


def look_at(eye, target, focal, width, height, near=20.0, far=200000.0):
    """View-projection matrix of the game's convention: room y points down,
    `focal` in 320x240 units. Like the runtime's presentation
    (MarniDX BuildPresentationMatrix, MARNI_PRESENT_CROP_16_9), the frame's
    320 units span the full width and the height is cropped: a 16:9 view
    shows 320 x 180 units, a 4:3 view 320 x 240."""
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    forward = target - eye
    forward /= np.linalg.norm(forward)
    world_down = np.array([0.0, 1.0, 0.0])
    right = np.cross(world_down, forward)
    if np.linalg.norm(right) < 1e-6:
        right = np.array([1.0, 0.0, 0.0])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    view = np.eye(4)
    view[0, :3], view[1, :3], view[2, :3] = right, -down, -forward
    view[:3, 3] = -view[:3, :3] @ eye
    fx = focal / 160.0
    fy = fx * width / height
    proj = np.zeros((4, 4))
    proj[0, 0], proj[1, 1] = fx, fy
    proj[2, 2] = -(far + near) / (far - near)
    proj[2, 3] = -2 * far * near / (far - near)
    proj[3, 2] = -1
    return (proj @ view).astype("f4")


class Renderer:
    """Headless GPU (EGL) renderer for one scene."""

    def __init__(self, scene, width=WIDTH, height=HEIGHT):
        import moderngl
        self.scene, self.width, self.height = scene, width, height
        self.ctx = moderngl.create_standalone_context(backend="egl")
        self.program = self.ctx.program(vertex_shader=VERTEX_SHADER, fragment_shader=FRAGMENT_SHADER)
        self.textures = {}
        for key, image in scene.textures.items():
            data = np.ascontiguousarray(np.clip(image, 0, 255).astype("u1"))
            tex = self.ctx.texture((data.shape[1], data.shape[0]), data.shape[2], data.tobytes())
            if min(data.shape[:2]) >= 2048:
                # Generated high-resolution materials (build/texgen): mipmapped and
                # anisotropic, as the game samples them (MarniDX CreateTextureMipmapped).
                tex.build_mipmaps()
                tex.anisotropy = 8.0
            self.textures[key] = tex
        self.vaos = []
        for draw in scene.draws:
            n = np.cross(draw.positions[:, 1] - draw.positions[:, 0],
                         draw.positions[:, 2] - draw.positions[:, 0])
            count = len(draw.positions)
            data = np.concatenate([
                draw.positions.reshape(-1, 3),
                draw.uvs.reshape(-1, 2),
                draw.colors.reshape(-1, 4),
                np.repeat(n, 3, axis=0).reshape(-1, 3),
                np.repeat(draw.shell.astype("f4"), 3)[:, None],
                np.repeat(draw.labels.astype("f4"), 3)[:, None],
                np.repeat(draw.materials.astype("f4"), 3)[:, None],
            ], axis=1).astype("f4")
            vbo = self.ctx.buffer(data.tobytes())
            vao = self.ctx.vertex_array(self.program, [(vbo, "3f 2f 4f 3f 1f 1f 1f",
                                                        "in_pos", "in_uv", "in_color", "in_normal",
                                                        "in_shell", "in_label", "in_mat")])
            self.vaos.append((draw, vao, count))
        self.depth = self.ctx.depth_texture((width, height))
        self.fbo = self.ctx.framebuffer(color_attachments=[self.ctx.texture((width, height), 4)],
                                        depth_attachment=self.depth)
        self.fbo.use()

    def _pass(self, mvp, eye, mode, forward):
        import moderngl
        ctx = self.ctx
        self.fbo.use()
        clear = (1.0, 0.0, 1.0, 1.0) if mode == 0 else (0.0, 0.0, 0.0, 0.0)
        self.fbo.depth_mask = True
        ctx.clear(*clear, depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.CULL_FACE)
        ctx.depth_func = "<="
        self.program["mvp"].write(mvp.T.tobytes())
        self.program["eye"].value = tuple(float(v) for v in eye)
        self.program["mode"].value = mode
        ordered = [v for v in self.vaos if not v[0].dissolve]
        transparent = [v for v in self.vaos if v[0].dissolve]
        if mode == 0:
            transparent.sort(key=lambda v: float(np.dot(v[0].positions.mean(axis=(0, 1)) - eye, forward)), reverse=True)
        ordered += transparent
        for draw, vao, count in ordered:
            if mode == 0 and draw.dissolve and not np.any(draw.colors[..., 3] > 0):
                continue
            self.fbo.depth_mask = not (mode == 0 and draw.dissolve)
            tex = self.textures[draw.texture]
            tex.repeat_x = tex.repeat_y = draw.wrap
            filt = moderngl.LINEAR if draw.linear else moderngl.NEAREST
            mipped = draw.linear and min(tex.size) >= 2048
            tex.filter = (moderngl.LINEAR_MIPMAP_LINEAR if mipped else filt, filt)
            tex.use(0)
            self.program["tex"].value = 0
            self.program["source"].value = float(draw.source)
            self.program["paint"].value = float(draw.paint)
            self.program["alpha_blend"].value = 1 if draw.blend else 0
            self.program["material_dissolve"].value = 1 if draw.dissolve else 0
            if draw.blend and mode == 0:
                ctx.enable(moderngl.BLEND)
                ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
            else:
                ctx.disable(moderngl.BLEND)
            vao.render(moderngl.TRIANGLES)
        ctx.disable(moderngl.BLEND)
        self.fbo.depth_mask = True
        raw = self.fbo.read(components=4)
        return np.frombuffer(raw, dtype="u1").reshape(self.height, self.width, 4)[::-1]

    def render(self, eye, target, focal=MODERN_FOCAL, ids=False):
        """RGB uint8 (H, W, 3); with ids=True also (labels (H, W) int, -1 for
        none, sources (H, W) SOURCE_*, paints (H, W): 1 + camera for art, 64 +
        patch for tiles, 200 procedural, 0 void)."""
        mvp = look_at(eye, target, focal, self.width, self.height)
        forward = np.asarray(target, dtype=float) - np.asarray(eye, dtype=float)
        color = self._pass(mvp, eye, 0, forward)[..., :3].copy()
        if not ids:
            return color
        raw = self._pass(mvp, eye, 1, forward).astype(np.int32)
        labels = raw[..., 0] + raw[..., 1] * 256 - 1
        sources = raw[..., 2]
        self.last_paint = raw[..., 3]
        normal = self._pass(mvp, eye, 2, forward)[..., :3].astype(np.float32) / 127.5 - 1.0
        self.last_normal = normal
        d = np.frombuffer(self.depth.read(), dtype='f4').reshape(self.height, self.width)[::-1]
        near, far = 20.0, 200000.0
        self.last_depth = 2 * far * near / (far + near - (d * 2 - 1) * (far - near))
        m = self._pass(mvp, eye, 3, forward).astype(np.int32)
        self.last_material = m[..., 0] + m[..., 1] * 256 - 1
        return color, labels, sources

    def release(self):
        self.ctx.release()


def default_hd_root(start=ROOT, environ=os.environ):
    """The HD camera backgrounds: `RE1_HD_BACKGROUNDS` if set, else the
    nearest assets/hd-backgrounds above the tools (any checkout or worktree;
    the repository's ignored assets/ folder, beside the game data), else the
    old build/hd-backgrounds; None when there is none."""
    if environ.get("RE1_HD_BACKGROUNDS"):
        return Path(environ["RE1_HD_BACKGROUNDS"])
    for parent in (start, *start.parents):
        if (parent / "assets" / "hd-backgrounds").is_dir():
            return parent / "assets" / "hd-backgrounds"
    old = start.parents[1] / "hd-backgrounds"
    return old if old.exists() else None


def shared_build_dir(start=ROOT):
    """The repository's build/ folder, from the main checkout or a worktree below it."""
    return next((parent for parent in start.parents if parent.name == "build"), start / "build")


def evidence_dir(stem, start=ROOT):
    return shared_build_dir(start) / "room3d-evidence" / stem.lower()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("built", type=Path, help="built room dir (with roomxxxx.obj/.proj)")
    parser.add_argument("--rdt", type=Path, required=True)
    parser.add_argument("--eye", type=float, nargs=3, required=True)
    parser.add_argument("--target", type=float, nargs=3, required=True)
    parser.add_argument("--focal", type=float, default=MODERN_FOCAL)
    parser.add_argument("--hd", type=Path, default=default_hd_root())
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    obj = next(args.built.glob("room*.obj"))
    if obj.name.endswith(".base.obj"):
        obj = args.built / (args.built.name + ".obj")
    scene = load_scene(obj, args.rdt, args.hd, evidence_dir(obj.stem))
    renderer = Renderer(scene)
    Image.fromarray(renderer.render(args.eye, args.target, args.focal)).save(args.out)
    print(args.out)


if __name__ == "__main__":
    main()
