#!/usr/bin/env python3
"""HD Remaster walk and run cycles for the original player models.

Reads a player's HD common motion set (the user's private extraction,
converted to glTF with the Revil toolset's lmt_to_gltf) and writes a
<stem>.r1anim next to the HD models: per clip, the HD pose sampled at 30 fps
as 18 points (waist, neck, head, shoulders, elbows, wrists, pelvis, hips,
knees, ankles, toes) in the character's frame (x left, y up, z forward, root
motion removed), plus the phase offset that puts the HD steps on the
original clip's steps. The game (ModernPose) bends the ORIGINAL skeleton -
its bone lengths, its root position and speed - toward those points while
the original walk or run plays, so collision, speed, timing and footstep
sounds stay the original's; only the drawn pose changes.

    hd_locomotion.py --emd assets/USA/Enemy/Char10.emd --weapon assets/USA/Players/W00.EMW --hd <private>/pl00_out.glb --out assets/hd-models/char10.r1anim
"""
from __future__ import annotations

import argparse
import io
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_skinned_entity as proto  # noqa: E402
import render_hd_reference as hdref  # noqa: E402
from room3d_storage import atomic_write_bytes

# Point order shared with src/game/ModernPose.cpp (kLocoPoints).
POINTS = ["waist", "neck", "head", "Lsh", "Lelb", "Lwr", "Rsh", "Relb", "Rwr",
          "pelvis", "Lhip", "Lknee", "Lank", "Ltoe", "Rhip", "Rknee", "Rank", "Rtoe"]
# HD bone ids (the number after the colon in the joint names; stable across
# the player models even where the joint indices shift).
HD_BONE = {"waist": "0", "neck": "3", "head": "4", "Lsh": "12", "Lelb": "13", "Lwr": "14",
           "Rsh": "7", "Relb": "8", "Rwr": "9", "pelvis": "0", "Lhip": "20", "Lknee": "21",
           "Lank": "22", "Ltoe": "23", "Rhip": "16", "Rknee": "17", "Rank": "18", "Rtoe": "19"}
# clip name in the HD set -> (tag, original player animation index)
# 40/42 are guarded cycles: the left wrist stays against the abdomen. Applying
# them to ordinary movement made a healthy player look injured. 81/82 are the
# healthy locomotion cycles in these private common-motion exports. Motion
# numbers are names in the source set, not glTF array indices (Jill skips one).
CLIPS = {"Motion[81]_loop": (1, 2),   # healthy walk -> attackAnim 2
         "Motion[82]_loop": (2, 3)}   # healthy run  -> attackAnim 3
# The converter's clock runs at twice the game's: the HD loops last twice
# their glTF duration (walk 1.1 s for 1.38 m, run 0.84 s for 2.41 m).
TIME_SCALE = 2.0
OG_LEFT_ANKLE, OG_RIGHT_ANKLE = 5, 8          # player rig: legs 3-5 (left), 6-8 (right)


def bone_index(g):
    out = {}
    for k, n in enumerate(g.j["skins"][0]["joints"]):
        name = g.nodes[n].get("name", "")
        bone = name.split(":", 1)[1].rstrip("_s") if ":" in name else name
        out.setdefault(bone, k)
    return out


def hd_frames(g, clip, fps=30.0):
    """(frames, 18, 3): the clip's poses, root motion removed."""
    idx = bone_index(g)
    js = g.j["skins"][0]["joints"]
    missing = [p for p in POINTS if HD_BONE[p] not in idx]
    if missing:
        raise SystemExit(f"HD rig lacks bones for {missing}")
    d = g.clip_duration(clip)
    n = max(8, int(round(d * TIME_SCALE * fps)))
    out = np.zeros((n, len(POINTS), 3))
    for f in range(n):
        W = g.world(g.sample(clip, d * f / n))
        P = np.array([W[js[idx[HD_BONE[p]]]][:3, 3] for p in POINTS])
        P[:, [0, 2]] -= P[POINTS.index("pelvis"), [0, 2]]
        out[f] = P
    return out


def og_signal(emd, anim, weapon=None):
    """Left minus right ankle, forward, over the original clip (one value per frame)."""
    if weapon is None:
        entries = emd.clip_table("b")[anim]
        frame = emd.frame
    else:
        # An EMW starts with its EMR; the EDD offset is the penultimate DWORD.
        # Use the character's hierarchy with the weapon's locomotion frames,
        # matching jointMoveData0/1 in normal forward gameplay.
        data = Path(weapon).read_bytes()
        table = struct.unpack_from('<I', data, (len(data) & ~3) - 8)[0] & ~3
        count, offset = struct.unpack_from('<HH', data, table + anim * 4)
        entries = [struct.unpack_from('<HH', data, table + (offset & ~3) + k * 4) for k in range(count)]
        _, start, joints, stride = struct.unpack_from('<4H', data)
        def frame(index):
            values = np.frombuffer(data, '<i2', count=stride // 2, offset=(start & ~3) + index * stride)
            return values[:3].astype(float), values[6:6 + 3 * joints].reshape(joints, 3).astype(float)
    seq = [fi for fi, hold in entries for _ in range(max(1, hold & 0xFF))]
    s = []
    for fi in seq:
        root, rot = frame(fi)
        R, T = proto.pose(emd, np.array([0.0, root[1], 0.0]), rot)
        s.append(T[OG_LEFT_ANKLE][0] - T[OG_RIGHT_ANKLE][0])      # PSX x is forward
    return np.array(s)


def phase_offset(og, hd_frames_):
    """Shift (0..1) of the HD cycle that best matches the original's steps."""
    hd = hd_frames_[:, POINTS.index("Lank"), 2] - hd_frames_[:, POINTS.index("Rank"), 2]
    og = (og - og.mean()) / (np.abs(og).max() + 1e-9)
    hd = (hd - hd.mean()) / (np.abs(hd).max() + 1e-9)
    best, shift = -1e9, 0.0
    for k in range(200):
        d = k / 200
        ph = (np.arange(len(og)) / len(og) + d) % 1.0
        sample = np.interp(ph * len(hd), np.arange(len(hd) + 1), np.append(hd, hd[0]))
        score = float((sample * og).sum())
        if score > best:
            best, shift = score, d
    return shift, best / len(og)


def write_r1anim(path, clips):
    """R1ANIM01, clip count; per clip: tag, original animation index, original
    frame count, phase offset, frame count, point count, then frames x points
    x 3 floats (metres, x left / y up / z forward)."""
    with io.BytesIO() as f:
        f.write(b"R1ANIM01")
        f.write(struct.pack("<I", len(clips)))
        for c in clips:
            f.write(struct.pack("<IIIfII", c["tag"], c["anim"], c["og_frames"], c["offset"],
                                len(c["frames"]), len(POINTS)))
            f.write(np.asarray(c["frames"], "<f4").tobytes())
        atomic_write_bytes(path, f.getvalue())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emd", required=True)
    ap.add_argument("--hd", required=True, help="the HD player model with its common motions (lmt_to_gltf output)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--weapon", required=True, help="EMW supplying the actual forward walk/run motions (for phase matching)")
    args = ap.parse_args()
    emd = proto.Emd(args.emd)
    g = hdref.Gltf(args.hd)
    names = [a.get("name", "") for a in g.j["animations"]]
    clips = []
    for name, (tag, anim) in CLIPS.items():
        if name not in names:
            raise SystemExit(f"{args.hd}: no clip {name}")
        frames = hd_frames(g, names.index(name))
        og = og_signal(emd, anim, args.weapon)
        offset, score = phase_offset(og, frames)
        clips.append(dict(tag=tag, anim=anim, og_frames=len(og), offset=offset, frames=frames))
        print(f"{name}: {len(frames)} frames, original anim {anim} ({len(og)} frames), "
              f"phase offset {offset:.3f} (match {score:.2f})")
    write_r1anim(args.out, clips)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
