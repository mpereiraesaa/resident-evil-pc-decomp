"""Fit privately authored triangle assets into a room's material/mesh pipeline.

Assets are data-only NPZ files with vertices (Y up, front +Z) and outward
triangle faces. Derived Capcom assets stay outside public source control,
beside the texture library, and retain their authoring provenance there.
"""
from pathlib import Path
import math
import re
import zipfile

import numpy as np


def model_library():
    for parent in Path(__file__).resolve().parents:
        candidate = parent / 'assets' / 'room3d-models'
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError('private assets/room3d-models library is unavailable')


def load_asset(library, name):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}', name):
        raise ValueError('mesh asset must be a library filename')
    root = Path(library).resolve()
    path = (root / (name if name.endswith('.npz') else name + '.npz')).resolve()
    if not path.is_relative_to(root):
        raise ValueError('mesh asset leaves its library')
    # Bound decompression before NumPy allocates arrays; object/pickle payloads
    # are never accepted. This limit comfortably covers 100k vertices/faces.
    with zipfile.ZipFile(path) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > 32 * 1024 * 1024:
            raise ValueError('mesh asset exceeds array storage limit')
    with np.load(path, allow_pickle=False) as data:
        vertices, faces = data['vertices'], data['faces']
        groups = data['groups'] if 'groups' in data.files else None
        names = data['group_names'] if 'group_names' in data.files else None
    if (vertices.ndim != 2 or vertices.shape[1:] != (3,) or
        not 4 <= len(vertices) <= 100000 or vertices.dtype.kind not in 'fiu' or
        not np.isfinite(vertices).all()):
        raise ValueError('invalid mesh asset vertices')
    if (faces.ndim != 2 or faces.shape[1:] != (3,) or
        not 4 <= len(faces) <= 100000 or faces.dtype.kind not in 'iu' or
        faces.min() < 0 or faces.max() >= len(vertices)):
        raise ValueError('invalid mesh asset triangle indices')
    vertices = vertices.astype(float)
    triangles = vertices[faces]
    area = np.linalg.norm(np.cross(triangles[:,1]-triangles[:,0], triangles[:,2]-triangles[:,0]),axis=1)
    if not (area > 1e-12).all() or np.ptp(vertices[:,1]) <= 1e-9:
        raise ValueError('degenerate mesh asset geometry')
    edges = np.concatenate((faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]))
    _, inverse, counts = np.unique(np.sort(edges,axis=1),axis=0,return_inverse=True,return_counts=True)
    direction = np.where(edges[:,0] < edges[:,1],1,-1)
    if not (counts == 2).all() or np.any(np.bincount(inverse,weights=direction)):
        raise ValueError('mesh asset must be closed with consistent winding')
    centred = triangles - vertices.mean(0)
    volume = np.einsum('ij,ij->i',centred[:,0],np.cross(centred[:,1],centred[:,2])).sum()/6
    if not math.isfinite(volume) or volume <= 1e-12:
        raise ValueError('mesh asset winding must face outward')
    if groups is None and names is None:
        return vertices, faces
    # Optional per-face material groups: `groups` names a group index per
    # face, `group_names` the group names a reading maps to its materials.
    if (groups is None or names is None or groups.ndim != 1 or len(groups) != len(faces) or
        groups.dtype.kind not in 'iu' or names.ndim != 1 or names.dtype.kind not in 'US' or
        not 1 <= len(names) <= 64 or groups.min() < 0 or groups.max() >= len(names)):
        raise ValueError('invalid mesh asset material groups')
    try:
        names = [n.decode('ascii') if isinstance(n, bytes) else str(n) for n in names]
    except UnicodeDecodeError:
        raise ValueError('invalid mesh asset group names') from None
    if len(set(names)) != len(names) or not all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,31}', n) for n in names):
        raise ValueError('invalid mesh asset group names')
    return vertices, faces, groups.astype(int), names


def face_materials(loaded, entry, use):
    """One material per face: the reading's `material` for every face, or
    for a grouped asset its `materials = { group = "material" }` table
    (groups it leaves out fall back to `material`; names the asset lacks
    are ignored)."""
    faces = loaded[1]
    default = entry.get('material', 'stone')
    if len(loaded) == 2:
        return [use(default)] * len(faces)
    groups, names = loaded[2], loaded[3]
    table = entry.get('materials', {})
    if not isinstance(table, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in table.items()):
        raise ValueError('library mesh materials must map group names to materials')
    # Names the asset lacks are allowed: one table serves every variant of an
    # object (a lance suit has no wooden shaft).
    per_group = [use(table.get(n, default)) for n in names]
    return [per_group[g] for g in groups]


def load_authored_uvs(library, name, loaded, requested):
    """Validate optional per-corner charts before emitting any asset geometry.

    load_asset's established return tuple and default output stay unchanged.
    Only groups explicitly selected by a reading bypass world/leaf mapping.
    """
    if requested is None:
        return None
    if not isinstance(requested, list) or not requested or len(requested) > 32 or len(loaded) != 4:
        raise ValueError('authored_uv_groups needs nonempty named asset groups')
    names = loaded[3]
    if (any(not isinstance(n, str) or n not in names for n in requested) or
        len(set(requested)) != len(requested)):
        raise ValueError('unknown/duplicate authored UV group')
    root = Path(library).resolve()
    path = (root / (name if name.endswith('.npz') else name + '.npz')).resolve()
    if not path.is_relative_to(root):
        raise ValueError('mesh asset leaves its library')
    with zipfile.ZipFile(path) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > 32 * 1024 * 1024:
            raise ValueError('mesh asset exceeds array storage limit')
    with np.load(path, allow_pickle=False) as data:
        if 'face_uv' not in data.files:
            raise ValueError('authored UV array missing')
        uv = data['face_uv']
    if (uv.shape != (len(loaded[1]), 3, 2) or uv.dtype.kind not in 'fiu' or
        not np.isfinite(uv).all() or np.abs(uv.astype(float)).max() > 65536):
        raise ValueError('invalid authored face UV array')
    mask = np.array([names[g] in requested for g in loaded[2]], bool)
    return uv.astype(float), mask


def library_mesh(mesh, entry, floor, use, library=None):
    loaded = load_asset(model_library() if library is None else library, entry['asset'])
    vertices, faces = loaded[0], loaded[1]
    authored = load_authored_uvs(model_library() if library is None else library,
                                 entry['asset'], loaded, entry.get('authored_uv_groups'))
    at = np.asarray(entry['at'], float)
    height, base, turn = float(entry['height']), float(entry.get('base',floor)), float(entry.get('turn',0))
    pitch = float(entry.get('pitch',0))
    facing = entry.get('facing','north')
    origin = entry.get('origin','centre')
    if (at.shape != (2,) or not np.isfinite(at).all() or
        not all(math.isfinite(v) for v in (height,base,turn,pitch)) or height <= 0 or
        facing not in ('north','east','south','west') or origin not in ('centre','back')):
        raise ValueError('invalid library mesh placement')
    lo, hi = vertices.min(0), vertices.max(0)
    # `origin = "back"`: the asset's back plane (its least z, a wall trophy's
    # plaque) stands on `at` instead of its footprint centre.
    local = vertices - np.array([(lo[0]+hi[0])/2,lo[1],lo[2] if origin == 'back' else (lo[2]+hi[2])/2])
    local *= height / (hi[1]-lo[1])
    if pitch:
        # Opt-in tilt about the asset's own x axis (degrees, Y-up frame,
        # right-handed: positive leans the top towards +z, the front). The
        # origin (the foot's centre, or the back plane's foot with
        # origin = "back") stays put; `height` remains the asset's own.
        cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
        local = np.column_stack((local[:,0], local[:,1]*cp-local[:,2]*sp, local[:,1]*sp+local[:,2]*cp))
    angle = math.radians(dict(north=0,east=90,south=180,west=270)[facing]+turn)
    s, c = math.sin(angle), math.cos(angle)
    world = np.column_stack((at[0]+local[:,0]*c+local[:,2]*s,
                             base-local[:,1],
                             at[1]-local[:,0]*s+local[:,2]*c))
    if not np.isfinite(world).all() or np.max(np.abs(world)) > np.finfo(np.float32).max:
        raise ValueError('library mesh placement exceeds game float coordinates')
    materials = face_materials(loaded, entry, use)
    previous = mesh._vertex_precision
    mesh._vertex_precision = max(previous,5)
    try:
        for index, (face, material) in enumerate(zip(faces, materials)):
            # Y reflection reverses orientation; keep normals outward even at
            # concave facial/clothing detail, without a guessed interior point.
            if authored is not None and authored[1][index]:
                mesh.poly(world[face[[0,2,1]]], material,
                          authored_uvs=authored[0][index][[0,2,1]])
            else:
                mesh.poly(world[face[[0,2,1]]],material)
    finally:
        mesh._vertex_precision = previous
