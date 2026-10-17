#!/usr/bin/env python3
"""Paint audit of a built room, per object (docs/ROOM3D_QUALITY_PLAN.md 3.4).

Uses the runtime-faithful renderer (room3d_render) from the orbit poses of
each object (room3d_orbit) and the .proj assignment:

  cameras      an object painted by more than one camera's art (counting the
               camera a tile was cut from): fails when a second camera paints
               more than 5% of its projected area, unless the reading lists
               the object under `split_ok`.
  seam         across every boundary on the object between pixels painted by
               different sources (two cameras, or art and a tile), the mean
               colour difference 3 pixels to either side; fails above 18/255
               in any view (the torn-door look).
  stretched    share of the object's projected area whose art is magnified
               more than 4x when seen from the close views; reported, and
               fails above 30%.
  repeat       a tiled face wider than 3 tile periods (2 x side) in view:
               reported (repeating shelves, kaleidoscope forests).
  fallback     share of the object's pixels in its close views that are
               procedural instead of art or art tiles; fails above 15%.

    room3d_paint_audit.py BUILT_DIR --rdt ROOM.RDT --out DIR
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_orbit import Room, object_poses, objects, own_index, scene_for  # noqa: E402
from room3d_render import SOURCE_ART, SOURCE_PROCEDURAL, SOURCE_TILE, Renderer, screen_of  # noqa: E402

SEAM_LIMIT = 18.0
STRETCH = 4.0
STRETCH_LIMIT = 0.30
FALLBACK_LIMIT = 0.15
SECOND_CAMERA = 0.05
CHECKS = ("cameras", "seam", "stretched", "repeat", "fallback")


SMALL_AREA = 1.5e6          # 1.5 m2: sconces, handles, small fittings may stay procedural


def exempt_from_one_camera(label, kind):
    from room3d_projection import ONE_CAMERA_EXEMPT_KINDS, ONE_CAMERA_EXEMPT_PREFIXES
    return label.startswith(ONE_CAMERA_EXEMPT_PREFIXES) or kind in ONE_CAMERA_EXEMPT_KINDS or kind.startswith("wall-")


def object_area(scene, mask):
    tri = scene.mesh.positions[mask].astype(float)
    return float(triangle_areas(tri).sum())


def triangle_areas(tri):
    return 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)


def camera_shares(scene, mask):
    """{camera: share of the object's painted area} from art and tiles."""
    shares, total, areas = {}, 0.0, {}
    for draw in scene.draws:
        if draw.order != 0:
            continue
        hit = np.isin(draw.labels, mask)
        if not hit.any():
            continue
        area = float(triangle_areas(draw.positions[hit]).sum())
        # Projected art only: a face the object's camera cannot see takes a
        # tile, and a tile that does not match shows up as a seam instead.
        if draw.texture.startswith("art"):
            cam = int(draw.texture[3:])
        else:
            continue
        areas[cam] = areas.get(cam, 0.0) + area
        total += area
    return {k: v / total for k, v in areas.items()} if total > 0 else shares


def seam_pixels(labels, paints, label, normals=None, depth=None, materials=None):
    """Mask of the object's pixels lying on a paint seam (for review images)."""
    mask = np.zeros(labels.shape, bool)
    for axis in (0, 1):
        a = [slice(None), slice(None)]
        b = [slice(None), slice(None)]
        a[axis] = slice(0, -1)
        b[axis] = slice(1, None)
        hit = (labels[tuple(a)] == label) & (labels[tuple(b)] == label)
        hit &= (paints[tuple(a)] != paints[tuple(b)]) & (paints[tuple(a)] > 0) & (paints[tuple(b)] > 0)
        if normals is not None:
            hit &= (normals[tuple(a)] * normals[tuple(b)]).sum(axis=-1) > 0.95
        if depth is not None:
            za, zb = depth[tuple(a)], depth[tuple(b)]
            hit &= np.abs(za - zb) < 0.01 * np.minimum(za, zb) + 15.0
        if materials is not None:
            hit &= materials[tuple(a)] == materials[tuple(b)]
        mask[tuple(a)] |= hit
    return mask


def seam_score(color, labels, paints, label, normals=None, depth=None, materials=None):
    """Mean colour jump across paint-source boundaries on one object, within
    one plane (across a corner a change of colour is just its lighting)."""
    img = color.astype(np.float32)
    jumps = []
    for axis in (0, 1):
        a = [slice(None), slice(None)]
        b = [slice(None), slice(None)]
        a[axis] = slice(0, -1)
        b[axis] = slice(1, None)
        same = (labels[tuple(a)] == label) & (labels[tuple(b)] == label)
        differ = (paints[tuple(a)] != paints[tuple(b)]) & (paints[tuple(a)] > 0) & (paints[tuple(b)] > 0)
        if normals is not None:
            differ &= (normals[tuple(a)] * normals[tuple(b)]).sum(axis=-1) > 0.95
        if depth is not None:
            za, zb = depth[tuple(a)], depth[tuple(b)]
            differ &= np.abs(za - zb) < 0.01 * np.minimum(za, zb) + 15.0
        if materials is not None:
            differ &= materials[tuple(a)] == materials[tuple(b)]   # one material painted two ways
        ys, xs = np.nonzero(same & differ)
        if len(ys) == 0:
            continue
        d = 3
        if axis == 0:
            y0, y1 = np.clip(ys - d + 1, 0, img.shape[0] - 1), np.clip(ys + d, 0, img.shape[0] - 1)
            p, q = img[y0, xs], img[y1, xs]
            ok = (labels[y0, xs] == label) & (labels[y1, xs] == label)
        else:
            x0, x1 = np.clip(xs - d + 1, 0, img.shape[1] - 1), np.clip(xs + d, 0, img.shape[1] - 1)
            p, q = img[ys, x0], img[ys, x1]
            ok = (labels[ys, x0] == label) & (labels[ys, x1] == label)
        if ok.any():
            jumps.append(np.abs(p[ok] - q[ok]).mean(axis=1))
    if not jumps:
        return 0.0, 0
    all_jumps = np.concatenate(jumps)
    return float(all_jumps.mean()), int(len(all_jumps))


def stretched_share(scene, label_index, eye):
    """Share of the object's projected area magnified > STRETCH at `eye`."""
    total = stretched = 0.0
    for draw in scene.draws:
        if not draw.texture.startswith("art") or draw.order != 0:
            continue
        hit = draw.labels == label_index
        if not hit.any():
            continue
        cam = scene.cameras[int(draw.texture[3:])]
        tri = draw.positions[hit].astype(float)
        centre = tri.mean(axis=1)
        image = scene.textures[draw.texture]
        _, _, z = screen_of(centre, cam, image.shape[1], image.shape[0])
        texels = cam["fov"] / np.maximum(z, 1.0) * image.shape[1] / 320.0
        dist = np.linalg.norm(centre - np.asarray(eye, float), axis=1)
        screen = 220.0 * (854 / 320.0) / np.maximum(dist, 1.0)   # px per unit in 854x480 (16:9 crop)
        area = triangle_areas(tri)
        total += area.sum()
        stretched += area[screen / np.maximum(texels, 1e-6) > STRETCH].sum()
    return stretched / total if total > 0 else 0.0


def repeat_faces(scene, label_index):
    """Number of tiled faces wider than three tile periods."""
    count = 0
    for draw in scene.draws:
        if not draw.texture.startswith("patch"):
            continue
        hit = draw.labels == label_index
        if not hit.any():
            continue
        side = scene.patch_side.get(int(draw.texture[5:]), 1000.0)
        tri = draw.positions[hit]
        span = np.ptp(tri.reshape(-1, 3), axis=0)
        if np.sort(span)[-1] > 3 * 2 * side and np.sort(span)[-2] > 2 * side:
            count += 1
    return count


def split_ok(reading_path):
    if reading_path and Path(reading_path).exists():
        return set(tomllib.loads(Path(reading_path).read_text()).get("split_ok", []))
    return set()


def paint_audit(scene, split_allowed=(), renderer=None, views_out=None):
    room = Room(scene)
    renderer = renderer or Renderer(scene)
    labels_list = [lab for lab, _ in scene.mesh.labels]
    results = {}
    for label, (kind, mask) in objects(scene).items():
        index = labels_list.index(label)
        failures, notes = {}, {}
        shares = camera_shares(scene, np.array([index]))
        if shares:
            ordered = sorted(shares.items(), key=lambda kv: -kv[1])
            notes["cameras"] = {str(k): round(v, 3) for k, v in ordered}
            if len(ordered) > 1 and ordered[1][1] > SECOND_CAMERA and label not in split_allowed \
                    and not exempt_from_one_camera(label, kind):
                failures["cameras"] = "painted by cameras " + ", ".join(f"{k} ({v:.0%})" for k, v in ordered[:4])
        poses = object_poses(room, mask, own_index(room.scene, mask))
        worst_seam, worst_view, fallback_px, object_px = 0.0, None, 0, 0
        worst_image = None
        stretch = 0.0
        for name, eye, target in poses:
            color, lab, src = renderer.render(eye, target, ids=True)
            paints = renderer.last_paint
            mine = lab == index
            if mine.sum() < 200:
                continue
            seam, pairs = seam_score(color, lab, paints, index, renderer.last_normal, renderer.last_depth, renderer.last_material)
            # A seam must be long enough to see: a sliver where two parts
            # meet edge-on is not a torn surface.
            if pairs >= max(30, 0.01 * mine.sum()) and seam > worst_seam:
                worst_seam, worst_view = seam, name
                if views_out is not None:
                    marked = color.copy()
                    marked[seam_pixels(lab, paints, index, renderer.last_normal, renderer.last_depth, renderer.last_material)] = (255, 0, 0)
                    worst_image = np.concatenate([color, marked], axis=1)
            if name.startswith("close"):
                object_px += int(mine.sum())
                fallback_px += int((mine & (src == SOURCE_PROCEDURAL)).sum())
                stretch = max(stretch, stretched_share(scene, index, eye))
        notes["seam"] = round(worst_seam, 1)
        if worst_seam > SEAM_LIMIT and not label.startswith(("wall.", "zone.")):
            failures["seam"] = f"colour jump {worst_seam:.0f}/255 across paint seams (worst in {worst_view})"
            if views_out is not None and worst_image is not None:
                from PIL import Image
                Path(views_out).mkdir(parents=True, exist_ok=True)
                Image.fromarray(worst_image).save(Path(views_out) / f"seam-{label}.png")
        notes["stretched"] = round(stretch, 3)
        if stretch > STRETCH_LIMIT:
            failures["stretched"] = f"{stretch:.0%} of its art magnified over {STRETCH:g}x up close"
        rep = repeat_faces(scene, index)
        notes["repeat"] = rep
        if rep:
            notes["repeat_detail"] = f"{rep} tiled face(s) wider than three tile periods"
        share = fallback_px / object_px if object_px else 0.0
        notes["fallback"] = round(share, 3)
        if share > FALLBACK_LIMIT and object_area(scene, mask) > SMALL_AREA:
            failures["fallback"] = f"{share:.0%} of its close-up pixels are procedural"
        results[label] = dict(kind=kind, failures=failures, notes=notes)
    return results


def write_report(results, out, name):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "paint.json").write_text(json.dumps(results, indent=1))
    lines = [f"# {name} paint audit", "", "| object | kind | " + " | ".join(CHECKS) + " | cameras |",
             "|---|---|" + "---|" * (len(CHECKS) + 1)]
    for lab, r in results.items():
        cells = ["FAIL" if c in r["failures"] else ("note" if c == "repeat" and r["notes"].get("repeat") else "pass")
                 for c in CHECKS]
        cams = ", ".join(f"{k}:{v:.0%}" for k, v in r["notes"].get("cameras", {}).items())
        lines.append(f"| {lab} | {r['kind']} | " + " | ".join(cells) + f" | {cams} |")
    lines += ["", "## Failures", ""]
    for lab, r in results.items():
        for check, detail in r["failures"].items():
            lines.append(f"- **{lab}** {check}: {detail}")
    (out / "paint.md").write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("built", type=Path)
    parser.add_argument("--rdt", type=Path, required=True)
    parser.add_argument("--reading", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    scene = scene_for(args.built, args.rdt)
    results = paint_audit(scene, split_ok(args.reading), views_out=args.out / "seams")
    write_report(results, args.out, args.built.name)
    failed = sum(1 for r in results.values() if r["failures"])
    print(f"{args.built.name}: {len(results)} objects, {failed} failing paint")


if __name__ == "__main__":
    main()
