"""Exact OBJ triangle and first-hit helpers for ROOM5080 source sampling."""
import hashlib
import numpy as np

OBJ_SHA = "c60a47c5d69ff41e044f13c63d742d0ef69fd71d173923a95a67b8644a158773"


def geometry(path, expected_sha=OBJ_SHA):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_sha:
        raise ValueError("ROOM5080 owner OBJ changed: resample the actual surfaces")
    vertices, triangles, owners, materials = [], [], [], []
    owner = material = None
    for line in path.read_text().splitlines():
        if line.startswith("# obj "):
            owner = line.split()[2]
        elif line.startswith("v "):
            vertices.append(list(map(float, line.split()[1:4])))
        elif line.startswith("usemtl "):
            material = line.split()[1]
        elif line.startswith("f "):
            face = [int(value.split("/")[0]) - 1 for value in line.split()[1:]]
            for i in range(1, len(face) - 1):
                triangles.append([vertices[j] for j in (face[0], face[i], face[i + 1])])
                owners.append(owner)
                materials.append(material)
    return (np.asarray(triangles, np.float32).astype(np.float64),
            np.asarray(owners), np.asarray(materials))


def first_hit(triangles, origin, direction):
    o, d = np.asarray(origin, float), np.asarray(direction, float)
    e1, e2 = triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
    h = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, h)
    inv = np.divide(1., det, out=np.zeros_like(det), where=np.abs(det) > 1e-9)
    s = o - triangles[:, 0]
    u = inv * np.einsum("ij,ij->i", s, h)
    q = np.cross(s, e1)
    v = inv * (q @ d)
    depth = inv * np.einsum("ij,ij->i", e2, q)
    ids = np.flatnonzero((np.abs(det) > 1e-9) & (u >= -1e-8) &
                         (v >= -1e-8) & (u + v <= 1 + 1e-8) & (depth > 1e-8))
    if not len(ids):
        raise ValueError("No source triangle hit")
    hit = int(ids[np.argmin(depth[ids])])
    return hit, float(depth[hit]), o + d * depth[hit]
