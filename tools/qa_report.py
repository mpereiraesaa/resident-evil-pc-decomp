#!/usr/bin/env python3
"""Read the in-game bug reports (src/game/QaReport.cpp).

    qa_report.py REPORT_DIR [REPORT_DIR ...] [--play PLAY_FOLDER]
    qa_report.py --latest [N] [--play PLAY_FOLDER]

A tester holds Create + R3 (or presses F12) and the game writes
diagnostic_files/NNNN-sSrRR-HHMMSS/ in the play folder. For each report this
converts screen.ppm to PNG beside them and prints where it was
taken, the camera, and what the modern camera's centre ray hit: the face of
the installed room OBJ under that point, its material and the `# obj` label
(the reading's object, door, wall or zone) - the line to look at in
room3d/readings and room3d/qa. It writes the same as summary.json.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

DEFAULT_PLAY = Path(__file__).resolve().parents[3] / "room3d-playtest"


def to_png(folder):
    for name in ("screen",):
        ppm = folder / f"{name}.ppm"
        png = folder / f"{name}.png"
        if ppm.exists() and not png.exists():
            Image.open(ppm).save(png)


def load_faces(obj):
    """Triangles of an OBJ with their material and `# obj` label."""
    verts, tris, mats, labels = [], [], [], []
    material, label = None, None
    with open(obj, encoding="ascii", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                verts.append([float(v) for v in line.split()[1:4]])
            elif line.startswith("usemtl"):
                material = line.split()[1]
            elif line.startswith("# obj"):
                parts = line.split()
                label = None if len(parts) < 3 or parts[2] == "-" else " ".join(parts[2:])
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) - 1 for t in line.split()[1:]]
                for k in range(1, len(idx) - 1):
                    tris.append((idx[0], idx[k], idx[k + 1]))
                    mats.append(material)
                    labels.append(label)
    v = np.asarray(verts, float)
    return v[np.asarray(tris)], mats, labels


def nearest_face(tri, point):
    """Index and distance of the triangle nearest `point` (exact point-triangle distance)."""
    p = np.asarray(point, float)
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    ab, ac, ap = b - a, c - a, p - a
    n = np.cross(ab, ac)
    nn = np.einsum("ij,ij->i", n, n)
    ok = nn > 1e-9
    # Project onto the plane, then clamp the barycentric coordinates.
    d = np.einsum("ij,ij->i", ap, n) / np.where(ok, nn, 1)
    q = p - n * d[:, None]
    v0, v1, v2 = ab, ac, q - a
    d00 = np.einsum("ij,ij->i", v0, v0)
    d01 = np.einsum("ij,ij->i", v0, v1)
    d11 = np.einsum("ij,ij->i", v1, v1)
    d20 = np.einsum("ij,ij->i", v2, v0)
    d21 = np.einsum("ij,ij->i", v2, v1)
    den = np.where(ok, d00 * d11 - d01 * d01, 1)
    bv = (d11 * d20 - d01 * d21) / den
    bw = (d00 * d21 - d01 * d20) / den
    inside = ok & (bv >= -1e-4) & (bw >= -1e-4) & (bv + bw <= 1 + 1e-4)
    dist = np.where(inside, np.abs(d) * np.sqrt(np.where(ok, nn, 1)),
                    np.minimum.reduce([np.linalg.norm(a - p, axis=1), np.linalg.norm(b - p, axis=1),
                                       np.linalg.norm(c - p, axis=1)]))
    dist = np.where(ok, dist, np.inf)
    i = int(np.argmin(dist))
    return i, float(dist[i])


def summarise(folder, play):
    report = json.loads((folder / "report.json").read_text())
    to_png(folder)
    stage, room, variant = report["stage"], report["room"], report["character_variant"]
    obj = play / "mods" / f"Stage{stage}" / f"room{stage:X}{room:02X}{variant}.obj"
    out = dict(report=report["report"], folder=str(folder), room=report["room_name"],
               character="Jill" if variant else "Chris", obj=str(obj), camera=report["camera"],
               player=report["player"])
    hits = {}
    for key in ("center_hit", "center_hit_shell"):
        hit = report["camera"].get(key)
        if not hit or not obj.exists():
            continue
        if "faces" not in out:
            out["faces"] = load_faces(obj)
        tri, mats, labels = out["faces"]
        i, dist = nearest_face(tri, hit["point"])
        hits[key] = dict(point=hit["point"], distance=hit["distance"], material=mats[i],
                         object=labels[i], face_error=round(dist, 2))
    out.pop("faces", None)
    out["hits"] = hits
    (folder / "summary.json").write_text(json.dumps(out, indent=2) + "\n")
    cam = report["camera"]
    print(f"#{report['report']:04d}  {report['room_name']} ({out['character']})  {folder.name}")
    print(f"  player  ({report['player']['x']}, {report['player']['y']}, {report['player']['z']})"
          f" facing {report['player']['facing']}")
    if cam["mode"] == "modern":
        print(f"  camera  modern from {cam['from']} to {cam['to']}")
    else:
        print(f"  camera  fixed {report['fixed_camera']}")
    for key, h in hits.items():
        print(f"  {key:17s} {h['object'] or '(shell)'} / {h['material']} at {h['point']}"
              f" ({h['distance']:.0f} away)")
    print(f"  lighting {'modern' if report['room3d']['modern_lighting'] else 'static'};"
          f" enemies {len(report['enemies'])}")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reports", nargs="*", type=Path)
    parser.add_argument("--latest", type=int, nargs="?", const=1)
    parser.add_argument("--play", type=Path, default=DEFAULT_PLAY)
    args = parser.parse_args()
    folders = list(args.reports)
    if args.latest:
        root = args.play / "diagnostic_files"
        folders += sorted((p for p in root.iterdir() if (p / "report.json").exists()),
                          key=lambda p: p.name)[-args.latest:]
    if not folders:
        parser.error("give report folders or --latest")
    for folder in folders:
        summarise(folder, args.play)


if __name__ == "__main__":
    sys.exit(main())
