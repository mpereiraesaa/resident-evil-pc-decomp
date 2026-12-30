#!/usr/bin/env python3
"""A rigged head at rest, blinking and speaking, front and three-quarter.

Reads the <stem>-sculpt.pkl of tools/sculpt_chris.py and turns its jaw and lids
as the game does (src/game/LipSync.cpp), so a new face can be judged before it
is installed. Run through tools/run_software_room_tool.py like the sculpt tool.

    preview_face_rig.py --emd EM1027.EMD --sculpt em1027-sculpt.pkl --pages mods/latino --out face.png
"""
import argparse
import pickle

import numpy as np

import proto_skinned_entity as proto
import sculpt_chris as sculpt

JAW_MAX = 0.21          # kJawMaxRadians
POSES = (("rest", 0.0, 0.0), ("blink", 0.0, 1.0), ("speaking", 0.45, 0.0), ("wide", 1.0, 0.0))


def turn(P, pivot, axis, angle):
    d = P - pivot
    c, s = np.cos(angle), np.sin(angle)
    return pivot + d * c + np.cross(axis, d) * s + axis * (d @ axis)[:, None] * (1 - c)


def pose(face, joints, jaw, lids):
    """The bind-pose vertices with the jaw `jaw` and the lids `lids` closed (0..1)."""
    j = face["virtual"][0]
    a, b = turn(j["probe"][None], j["pivot"], j["axis"], 0.1)[0], turn(j["probe"][None], j["pivot"], j["axis"], -0.1)[0]
    sign = 1.0 if a[1] > b[1] else -1.0                       # the chin goes down (+y in game space)
    opened = turn(face["V"], j["pivot"], j["axis"], sign * jaw * JAW_MAX)
    lid = next((v for v in face["virtual"] if v["kind"] == 4), None)
    folded = face["V"]
    if lid is not None:
        h = (face["V"] - lid["pivot"]) @ lid["axis"]
        folded = face["V"] + np.outer((lids - 1.0) * h, lid["axis"])
    out = np.zeros_like(face["V"])
    for k in range(face["J"].shape[1]):
        n = face["J"][:, k] - joints                          # jaw 0, upper lips 1, lower lips 2, lids 3
        at = np.where((n == 0)[:, None] | (n == 2)[:, None], opened, face["V"])
        at = np.where((n == 3)[:, None], folded, at)
        out += face["W"][:, k:k + 1] * at
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("emd", "sculpt", "pages", "out"):
        ap.add_argument(f"--{name}", required=True)
    args = ap.parse_args()
    from PIL import Image, ImageDraw
    emd = proto.Emd(args.emd)
    with open(args.sculpt, "rb") as f:
        face = next(m for m in pickle.load(f)["meshes"] if m["name"] == "face")
    tex, rows = sculpt.page_atlas(emd, args.pages)
    renderer = proto.Renderer(480, 480, tex)
    centre = proto.to_view(face["V"]).mean(0)
    sheet = []
    for offset in ((620, 0, 0), (440, 40, 440)):
        tiles = []
        for name, jaw, lids in POSES:
            m = dict(face, V=pose(face, emd.joint_count, jaw, lids))
            im = Image.fromarray(renderer.frame(sculpt.mesh_items([m], rows, None), centre + np.array(offset), centre))
            ImageDraw.Draw(im).text((6, 6), name, fill=(240, 240, 120))
            tiles.append(np.asarray(im))
        sheet.append(np.hstack(tiles))
    Image.fromarray(np.vstack(sheet)).save(args.out)


if __name__ == "__main__":
    main()
