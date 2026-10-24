#!/usr/bin/env python3
"""Body shape for the skinned characters from their HD Remaster reference.

The 1996 bodies are boxes: Jill's and Rebecca's torsos have no bust, waist or
hips to speak of. This reshapes the game-ready skin's torso, hips and
buttocks (from the upper thighs to the underarms) toward the reference
body's cross-sections, so the proportions follow the official HD design,
while everything else stays the original: the arms and legs below the
thighs, the gear, the skeleton and weights, and the texture mapping (only
vertex positions move).

How: both bodies are cut into thin height slices in the reference's metric
frame (the original is scaled by the ratio of the two figures' heights). In
each slice the outline is a radius per angle about the slice centre (two
centres, one per leg, below the crotch). Every original vertex moves along
its angle by the ratio of the reference radius to the original radius at
its height and angle, faded in and out at the ends of the region and away
from the arms.

    body_shape_transfer.py --emd assets/USA/Enemy/CHAR11.EMD --gameready <stem>-gameready.pkl \\
        --reference <private>/pl01.glb --materials body leg sholder --out <stem>-shaped.pkl \\
        [--preview out.png --pages mods/latino]
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_skinned_entity as proto  # noqa: E402
import sculpt_chris as sc  # noqa: E402

ARM_JOINTS = (9, 10, 11, 12, 13, 14)  # player rig: both arms (3-8 are the legs)
HIP_JOINT = 3                           # player rig: the left thigh's root
NTH = 96                                # angle bins
SLICE = 0.012                           # slice height (m)


def figure_height(points):
    return float(points[:, 1].max() - points[:, 1].min())


def reference_skeleton(glb):
    """Hip and shoulder heights of the reference rig (bind pose, metres)."""
    import render_hd_reference as hdref
    g = hdref.Gltf(glb)
    W = g.world({})
    J = np.array([W[n][:3, 3] for n in g.j["skins"][0]["joints"]])
    H = J[:, 1].max()
    hips = J[(np.abs(J[:, 0]) > 0.05) & (np.abs(J[:, 0]) < 0.16) & (J[:, 1] > 0.45 * H) & (J[:, 1] < 0.7 * H)]
    arms = J[(np.abs(J[:, 0]) > 0.1) & (np.abs(J[:, 0]) < 0.2) & (J[:, 1] > 0.75 * H)]
    return float(hips[:, 1].max()), float(arms[:, 1].min())


def radial_profiles(P, lo, hi, crotch):
    """{(slice, side): (centre (x, z), radius per angle bin)} of the points
    between heights lo and hi; side 0 above the crotch, -1/+1 per leg below."""
    out = {}
    nslices = int(np.ceil((hi - lo) / SLICE))
    for i in range(nslices):
        y0 = lo + i * SLICE
        S = P[(P[:, 1] >= y0 - SLICE) & (P[:, 1] < y0 + 2 * SLICE)]   # a little overlap for density
        if y0 + SLICE < crotch:
            groups = [(-1, S[S[:, 0] < 0]), (1, S[S[:, 0] >= 0])]
        else:
            groups = [(0, S)]
        for side, G in groups:
            if len(G) < 24:
                continue
            # centre: across, the middle of the width; in depth, the middle of
            # the flanks (the outermost twentieth to each side), which a bust or
            # buttocks do not move - a depth midpoint would halve them
            cx = 0.5 * (G[:, 0].min() + G[:, 0].max())
            half = 0.5 * (G[:, 0].max() - G[:, 0].min())
            flank = G[np.abs(G[:, 0] - cx) > 0.95 * half]
            cz = flank[:, 2].mean() if len(flank) >= 4 else 0.5 * (G[:, 2].min() + G[:, 2].max())
            c = np.array([cx, cz])
            d = G[:, [0, 2]] - c
            th = ((np.arctan2(d[:, 1], d[:, 0]) + np.pi) / (2 * np.pi) * NTH).astype(int) % NTH
            r = np.hypot(d[:, 0], d[:, 1])
            rb = np.full(NTH, np.nan)
            np.fmax.at(rb, th, r)
            if np.isnan(rb).sum() > NTH // 3:
                continue
            k = np.arange(NTH)
            good = ~np.isnan(rb)
            rb = np.interp(k, np.concatenate([k[good] - NTH, k[good], k[good] + NTH]), np.tile(rb[good], 3))
            rb = (np.roll(rb, 1) + 2 * rb + np.roll(rb, -1)) / 4
            out[(i, side)] = (c, rb)
    # neighbouring slices agree: centre and outline averaged over +-2 slices
    smooth = {}
    for (i, side), (c, rb) in out.items():
        nb = [out[(i + d, side)] for d in (-2, -1, 0, 1, 2) if (i + d, side) in out]
        smooth[(i, side)] = (np.mean([n[0] for n in nb], 0), np.mean([n[1] for n in nb], 0))
    return smooth


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def transfer(gr, ref_points, ref_height, ref_hip, ref_shoulder, strength=0.9, log=None):
    """A copy of the game-ready dict with the body mesh reshaped. Heights
    are aligned at the hip joints (the region is the hips up), radii are
    scaled by the ratio of the two figures' heights."""
    body = next(m for m in gr["meshes"] if m["name"] == "body")
    og_all = sc.psx_to_hd(np.vstack([m["V"] for m in gr["meshes"]]))
    s = figure_height(og_all) / ref_height                # original units per reference metre
    og_hip = sc.psx_to_hd(gr["bindT"][HIP_JOINT])[1]
    V = sc.psx_to_hd(body["V"])
    Vm = V / s
    Vm[:, 1] = ref_hip + (V[:, 1] - og_hip) / s           # reference heights, hips aligned
    og_samples = sc.surface_samples(Vm[body["F"]], n=160000, seed=1)
    crotch_ref = ref_hip - 0.09                           # the legs part just below the hip joints
    lo = ref_hip - 0.2                                    # the lower buttocks
    hi = ref_shoulder - 0.075                             # the underarm
    ref_prof = radial_profiles(ref_points, lo, hi, crotch_ref)
    shift = 0.0
    og_prof = radial_profiles(og_samples, lo, hi, crotch_ref)
    arm_w = np.zeros(len(V))
    for j in ARM_JOINTS:
        arm_w += np.where(body["J"] == j, body["W"], 0.0).sum(1)
    newV = Vm.copy()
    moved = 0
    for v in range(len(Vm)):
        y = Vm[v, 1]
        if y < lo or y >= hi:
            continue
        w = smoothstep(lo, lo + 0.06, y) * (1 - smoothstep(hi - 0.08, hi, y)) * (1 - min(1.0, 2.0 * arm_w[v]))
        if w <= 0.001:
            continue
        i = int((y - lo) / SLICE)
        side = 0 if y + SLICE >= crotch_ref else (-1 if Vm[v, 0] < 0 else 1)
        if (i, side) not in ref_prof or (i, side) not in og_prof:
            continue
        (rc, rr), (oc, orr) = ref_prof[(i, side)], og_prof[(i, side)]
        d = Vm[v, [0, 2]] - oc
        r = np.hypot(*d)
        if r < 1e-4:
            continue
        a = (np.arctan2(d[1], d[0]) + np.pi) / (2 * np.pi) * NTH
        k0 = int(np.floor(a)) % NTH
        f = a - np.floor(a)
        r_ref = (1 - f) * rr[k0] + f * rr[(k0 + 1) % NTH]
        r_og = (1 - f) * orr[k0] + f * orr[(k0 + 1) % NTH]
        ratio = np.clip(r_ref / max(r_og, 1e-4), 0.72, 1.6)
        k = 1 + strength * w * (ratio - 1)
        newV[v, [0, 2]] = oc + d * k
        moved += 1
    # relax the displacement field a little: the slice/angle bins leave steps
    disp = newV - Vm
    nb = [[] for _ in range(len(Vm))]
    for a_, b_, c_ in body["F"]:
        nb[a_] += [b_, c_]
        nb[b_] += [a_, c_]
        nb[c_] += [a_, b_]
    for _ in range(3):
        disp = np.array([0.5 * disp[i] + 0.5 * disp[n].mean(0) if n else disp[i] for i, n in enumerate(nb)])
    out_m = (Vm + disp) * s
    out_m[:, 1] = V[:, 1]                                 # heights unchanged
    new_body = dict(body, V=sc.hd_to_psx(out_m))
    new_body["N"] = proto.vertex_normals(new_body["V"], new_body["F"])
    if log is not None:
        log.update(scale=float(s), hip_ref=ref_hip, hip_og=float(og_hip), region=[float(lo), float(hi)],
                   moved=int(moved), max_shift=float(np.abs(disp).max() * s))
    return dict(gr, meshes=[new_body if m is body else m for m in gr["meshes"]])


def reference_points(glb, materials, n=240000):
    """Surface samples of the chosen materials, and the full figure height
    (every Group[0] material, cap and boots included)."""
    import render_hd_reference as hdref
    g = hdref.Gltf(glb)
    every = set()
    for nd in g.nodes:
        if nd.get("name") == "Group[0]" and "mesh" in nd:
            every |= {g.j["materials"][pr["material"]]["name"].split("__")[1] for pr in g.j["meshes"][nd["mesh"]]["primitives"]}
    parts = sc.reference_bind(glb, "Group[0]", every)
    missing = {m.partition("@")[0] for m in materials} - set(parts)
    if missing:
        raise SystemExit(f"reference has no materials {sorted(missing)} in Group[0]")
    # "material@lo:hi" keeps only that material's triangles between heights
    # lo and hi (m), e.g. a shirt's tails that hang over the hips
    sel = []
    for spec in materials:
        name, _, rng = spec.partition("@")
        T = parts[name][0][parts[name][1]]
        if rng:
            lo, hi = (float(x) for x in rng.split(":"))
            cy = T.mean(1)[:, 1]
            T = T[(cy >= lo) & (cy < hi)]
        sel.append(T)
    tris = np.vstack(sel)
    allP = np.vstack([V for V, _ in parts.values()])
    return sc.surface_samples(tris, n=n, seed=2), figure_height(allP)


def preview(emd, before, after, pages, path):
    from PIL import Image
    tex, rows, _ = proto.atlas(emd, [Path(pages)])
    r = proto.Renderer(420, 640, tex)
    R, T = proto.pose(emd, proto.bind_root(emd), before["bind_rot"])
    tgt = (0, 1250, 0)
    tiles = []
    for name, eye in (("front", (0, 1250, 6200)), ("side", (6200, 1250, 0)), ("3/4 back", (-4400, 1500, -4400))):
        row = []
        for label, g in (("original skin", before), ("HD body shape", after)):
            items = proto.skin_items(emd, g, R, T, rows, clay_colour=(0.62, 0.6, 0.57))
            row.append(proto.label(r.frame(items, eye, tgt), f"{label} ({name})"))
        tiles.append(np.hstack(row))
    Image.fromarray(np.hstack(tiles)).save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emd", required=True)
    ap.add_argument("--gameready", required=True)
    ap.add_argument("--reference", required=True)
    ap.add_argument("--materials", nargs="+", required=True)
    ap.add_argument("--strength", type=float, default=1.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--preview")
    ap.add_argument("--pages")
    args = ap.parse_args()
    gr = pickle.loads(Path(args.gameready).read_bytes())
    log = {}
    points, height = reference_points(args.reference, args.materials)
    hip, shoulder = reference_skeleton(args.reference)
    shaped = transfer(gr, points, height, hip, shoulder, args.strength, log)
    Path(args.out).write_bytes(pickle.dumps(shaped))
    print(json.dumps(log))
    if args.preview:
        preview(proto.Emd(args.emd), gr, shaped, args.pages, args.preview)


if __name__ == "__main__":
    main()
