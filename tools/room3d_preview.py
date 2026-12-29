"""Offline OBJ preview for room comparison; no game state or assets are modified.

Projection follows Room3D.cpp (320x240 centre, RDT focal length, near=2*f).
This diagnostic rasterizer is not a replacement for in-game validation.
"""

import ctypes
import sys
import threading
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import room3d_native  # noqa: E402


def face_chart(points):
    """Continuous unit chart shared by all triangles of one planar OBJ face."""
    points = np.asarray(points, float)
    origin = points[0]
    u = points[1] - origin
    normal = np.cross(u, points[2] - origin)
    if min(np.linalg.norm(u), np.linalg.norm(normal)) < 1e-10:
        return None
    u /= np.linalg.norm(u)
    normal /= np.linalg.norm(normal)
    axes = np.array([u, np.cross(normal, u)])
    projected = (points - origin) @ axes.T
    return origin, axes, projected.min(0), np.maximum(np.ptp(projected, axis=0), 1e-10)


def load_obj(path, camera_index, only_groups=None, only_materials=None,
             with_face_charts=False, with_sampler=False):
    vertices, uvs, triangles, materials = [], [], [], {}
    charts = []
    hidden = set()
    sidecar = path.with_suffix(".cameras")
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.split()
            if len(words) == 3 and words[0] == "hide" and int(words[1]) == camera_index:
                hidden.add(words[2])
    groups, material = set(), ""
    for line in path.read_text().splitlines():
        words = line.split("#", 1)[0].split()
        if not words:
            continue
        kind, args = words[0], words[1:]
        if kind == "mtllib":
            current = None
            for mline in (path.parent / " ".join(args)).read_text().splitlines():
                m = mline.split("#", 1)[0].split()
                if not m:
                    continue
                if m[0] == "newmtl":
                    current = materials.setdefault(m[1], [np.ones(3), None, False])
                elif m[0] == "Kd" and current is not None:
                    current[0] = np.array(m[1:4], dtype=float)
                elif m[0] == "map_Kd" and current is not None:
                    current[1] = (
                        np.asarray(
                            Image.open(path.parent / " ".join(m[1:])).convert("RGB")
                        )
                        / 255.0
                    )
                elif m[0] == "re1_sampler" and current is not None:
                    current[2] = len(m) > 1 and m[1] == "linear_wrap"
        elif kind == "v":
            v = list(map(float, args))
            vertices.append(v[:3] + (v[3:6] if len(v) >= 6 else [1, 1, 1]))
        elif kind == "vt":
            uvs.append(list(map(float, args[:2])))
        elif kind == "g":
            groups = set(args)
        elif kind == "usemtl":
            material = " ".join(args)
        elif (
            kind == "f"
            and not groups.intersection(hidden)
            and (only_groups is None or groups.intersection(only_groups))
            and (only_materials is None or material in only_materials)
        ):
            face = []
            for ref in args:
                fields = ref.split("/")
                vi = int(fields[0])
                v = vertices[vi - 1 if vi > 0 else vi]
                ti = int(fields[1]) if len(fields) > 1 and fields[1] else None
                uv = uvs[ti - 1 if ti > 0 else ti] if ti is not None else [0, 0]
                face.append(v[:3] + uv + v[3:])
            chart = face_chart([v[:3] for v in face]) if with_face_charts else None
            for i in range(1, len(face) - 1):
                triangles.append((np.array([face[0], face[i], face[i + 1]]), material))
                if with_face_charts:
                    charts.append(chart)
    if not with_sampler:
        # Keep the two-field material contract used by reconstruction tools.
        materials = {name: values[:2] for name, values in materials.items()}
    return (triangles, materials, charts) if with_face_charts else (triangles, materials)


def camera_basis(camera):
    if camera["roll"] != 0:
        raise ValueError("Nonzero camera roll is unsupported, as in Room3D.cpp")
    forward = np.array(camera["target"], dtype=float) - camera["origin"]
    length = np.linalg.norm(forward)
    horizontal = np.linalg.norm(forward[[0, 2]])
    if min(length, horizontal) < 1:
        raise ValueError("Degenerate camera basis")
    right = np.array([forward[2], 0, -forward[0]]) / horizontal
    forward /= length
    return np.array([right, np.cross(forward, right), forward])


def clip_near(poly, near):
    inside = [point[2] >= near for point in poly]
    if all(inside):
        return list(poly)
    if not any(inside):
        return []
    output = []
    for index, a in enumerate(poly):
        following = (index + 1) % len(poly)
        b = poly[following]
        if inside[index]:
            output.append(a)
        if inside[index] != inside[following]:
            output.append(a + (b - a) * ((near - a[2]) / (b[2] - a[2])))
    return output


def sample_texture(texture, uv, wrap):
    """Nearest diagnostic sample with the MTL's runtime address mode."""
    u = np.mod(uv[..., 0], 1) if wrap else np.clip(uv[..., 0], 0, 1)
    v = np.mod(uv[..., 1], 1) if wrap else np.clip(uv[..., 1], 0, 1)
    tx = np.rint(u * (texture.shape[1] - 1)).astype(int)
    ty = np.rint((1 - v) * (texture.shape[0] - 1)).astype(int)
    return texture[ty, tx]


class _NativeScene:
    """One OBJ held by tools/native/room3d_raster.cpp; its textures (8-bit,
    as decoded) are read only when a picture is asked for."""

    def __init__(self, library, path):
        self.library, self.path = library, path
        self.handle = library.r3_open(str(path).encode())
        self.pictures, self.textured, self.lock = [], False, threading.Lock()

    def load_textures(self):
        with self.lock:
            if self.textured:
                return
            decoded = {}
            for name, (kd, texture, wrap) in read_mtl(self.path).items():
                if texture is not None and texture not in decoded:
                    decoded[texture] = np.asarray(Image.open(texture).convert("RGB"), dtype=np.uint8).copy()
                pixels = decoded.get(texture)
                self.library.r3_material(
                    self.handle, name.encode(), (ctypes.c_double * 3)(*kd),
                    None if pixels is None else pixels.ctypes.data,
                    0 if pixels is None else pixels.shape[1], 0 if pixels is None else pixels.shape[0], wrap)
            self.pictures, self.textured = list(decoded.values()), True

    def __del__(self):
        if self.handle:
            self.library.r3_close(self.handle)


def read_mtl(path):
    """{material: (kd, texture path or None, wraps)} of an OBJ's libraries."""
    materials = {}
    with open(path) as lines:
        libraries = [line.split("#", 1)[0].split()[1:] for line in lines if line.startswith("mtllib")]
    for library in libraries:
        current = None
        for line in (path.parent / " ".join(library)).read_text().splitlines():
            m = line.split("#", 1)[0].split()
            if not m:
                continue
            if m[0] == "newmtl":
                current = materials.setdefault(m[1], [np.ones(3), None, False])
            elif m[0] == "Kd" and current is not None:
                current[0] = np.array(m[1:4], dtype=float)
            elif m[0] == "map_Kd" and current is not None:
                current[1] = path.parent / " ".join(m[1:])
            elif m[0] == "re1_sampler" and current is not None:
                current[2] = len(m) > 1 and m[1] == "linear_wrap"
    return {name: tuple(values) for name, values in materials.items()}


_scene_key, _scene, _scene_lock = None, None, threading.Lock()


def _native_scene(path):
    """The last OBJ used, kept while it and its materials are unchanged: a
    room is rendered once per camera."""
    global _scene_key, _scene
    library = room3d_native.library()
    if library is None:
        return None
    path = Path(path)
    stamps = [path] + sorted(path.parent.glob("*.mtl")) + sorted(path.parent.glob("*.png"))
    stamps = [(str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in stamps if not p.name.startswith("preview-")]
    with _scene_lock:
        if _scene_key != stamps:
            _scene = _NativeScene(library, path)
            _scene_key = stamps
        return _scene if _scene.handle else None


def render(path, camera, width=320, height=240, return_depth=False, only_groups=None, only_materials=None,
           depth_only=False):
    """(image, covered) or, with return_depth, (image, covered, depth).
    depth_only reads no texture and returns None for the image."""
    basis = camera_basis(camera)
    focal = camera["fov"]
    if focal <= 0:
        raise ValueError("Nonpositive focal length")
    scene = _native_scene(path)
    if scene is None:
        image, covered, depth = _render_python(path, camera, width, height, only_groups, only_materials)
        image = None if depth_only else image
        return (image, covered, depth) if return_depth else (image, covered)
    if not depth_only:
        scene.load_textures()
    hidden = set()
    sidecar = Path(path).with_suffix(".cameras")
    if sidecar.exists():
        for line in sidecar.read_text().splitlines():
            words = line.split()
            if len(words) == 3 and words[0] == "hide" and int(words[1]) == camera["index"]:
                hidden.add(words[2])

    def names(values):
        return None if values is None else "\n".join(sorted(values)).encode()
    pixels = None if depth_only else np.zeros((height, width, 3), dtype=np.uint8)
    depth = np.empty((height, width), dtype=float)
    scene.library.r3_render(scene.handle, (ctypes.c_double * 3)(*map(float, camera["origin"])),
                            (ctypes.c_double * 9)(*basis.ravel()), float(focal), width, height,
                            names(hidden), names(only_groups), names(only_materials),
                            None if pixels is None else pixels.ctypes.data, depth.ctypes.data)
    image = None if pixels is None else Image.fromarray(pixels)
    return (image, np.isfinite(depth), depth) if return_depth else (image, np.isfinite(depth))


def _render_python(path, camera, width=320, height=240, only_groups=None, only_materials=None):
    """Reference for the native rasteriser, and the fallback without it."""
    triangles, materials = load_obj(path, camera["index"], only_groups,
                                    only_materials, with_sampler=True)
    basis = camera_basis(camera)
    focal = camera["fov"]
    if focal <= 0:
        raise ValueError("Nonpositive focal length")
    pixels = np.zeros((height, width, 3), dtype=float)
    depth = np.full((height, width), np.inf)
    default_material = (np.ones(3), None, False)
    for triangle, name in triangles:
        triangle[:, :3] = (triangle[:, :3] - camera["origin"]) @ basis.T
        polygon = clip_near(triangle, max(1, focal * 2))
        kd, texture, wrap = materials.get(name, default_material)
        for i in range(1, len(polygon) - 1):
            t = np.array([polygon[0], polygon[i], polygon[i + 1]])
            screen = t[:, :2] / t[:, 2:3] * focal
            screen = (screen + [160, 120]) * [width / 320, height / 240]
            lo = np.maximum(np.floor(screen.min(axis=0)).astype(int), [0, 0])
            hi = np.minimum(
                np.ceil(screen.max(axis=0)).astype(int), [width - 1, height - 1]
            )
            if np.any(lo > hi):
                continue
            a, b, c = screen
            denominator = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(denominator) < 1e-8:
                continue
            yy, xx = np.mgrid[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1]
            x, y = xx + 0.5, yy + 0.5
            w0 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / denominator
            w1 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / denominator
            weights = np.stack([w0, w1, 1 - w0 - w1], axis=-1)
            inside = (weights >= -1e-7).all(axis=-1)
            reciprocal = weights / t[:, 2]
            inv_z = reciprocal.sum(axis=-1)
            safe = np.where(inv_z > 0, inv_z, 1)
            z = 1 / safe
            update = inside & (inv_z > 0) & (z < depth[yy, xx])
            if not update.any():
                continue
            attrs = (reciprocal @ t[:, 3:]) / safe[..., None]
            color = attrs[..., 2:] * kd
            if texture is not None:
                color *= sample_texture(texture, attrs[..., :2], wrap)
            pixels[yy[update], xx[update]] = color[update]
            depth[yy[update], xx[update]] = z[update]
    image = Image.fromarray((np.clip(pixels, 0, 1) * 255).astype("uint8"))
    return image, np.isfinite(depth), depth
