#!/usr/bin/env python3
"""Change the light of installed rooms without rebuilding them.

    room_light.py list  [ROOM ...]         gain in the installed room and in its profile
    room_light.py apply [ROOM ...]         give installed rooms their profile's air, lamp colours,
                                       strengths and lamp_gain
    room_light.py set GAIN ROOM ...        try a gain on installed rooms only
    room_light.py relight [ROOM ...]       bake shadows and occlusion again with the current baker

ROOM is 109 or ROOM1090; without a variant every one is meant. The light rig is
stored as text inside the packed room, already moved with its widened walls, so
only the light itself changes: geometry, lamp positions and shadows stay
(`relight` is the opposite: the rig stays and the shadows are baked anew). The
.lights beside the room and the authored copy in assets/room3d-original get the
same gain. See docs/MODERN_LIGHTING.md.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import tomllib

from room3d_mansion_lighting import load_profile, profile_path
from room3d_modern_lighting import lamp_gain, raise_lamps
from room3d_storage import atomic_write_bytes, atomic_write_text, compact_mods

ROOT = Path(__file__).resolve().parents[1]
INSTALLED = ROOT / "assets/room3d"
ORIGINAL = ROOT / "assets/room3d-original"
PROFILES = ROOT / "room3d/lighting"
READINGS = ROOT / "room3d/readings"
VENV = ROOT / "build/room3d-tools-venv/bin/python"
RIG = b"modern_lighting 1\n"


def rig_span(data):
    """Where a packed room keeps its rig: (start of the text, its length)."""
    at = data.find(RIG)
    while at >= 0:
        size = struct.unpack_from("<I", data, at - 4)[0] if at >= 8 else 0
        present = struct.unpack_from("<I", data, at - 8)[0] if at >= 8 else 0
        text = data[at:at + size]
        if present == 1 and len(RIG) < size <= 32768 and len(text) == size and text.endswith(b"\n") and text.isascii():
            return at, size
        at = data.find(RIG, at + 1)
    raise ValueError("no light rig in this packed room")


def has_rig(stem):
    """A few rooms (3:11) are lit by nothing but their textures."""
    try:
        rig_span((INSTALLED / f"Stage{stem[4]}" / f"{stem}.r1m").read_bytes())
    except ValueError:
        return False
    return True


def read_rig(path):
    data = path.read_bytes()
    at, size = rig_span(data)
    return data[at:at + size].decode()


def with_gain(data, gain, foreign=None):
    at, size = rig_span(data)
    text = raise_lamps(data[at:at + size].decode(), gain, foreign).encode()
    return data[:at - 4] + struct.pack("<I", len(text)) + text + data[at + size:]


def foreign_lamps(stem):
    """The lamps a room holds of the one across its stair: (first, their gain)."""
    reading = READINGS / f"ROOM{stem[4:7].upper()}0.toml"
    join = tomllib.loads(reading.read_text()).get("join") if reading.exists() else None
    if not join:
        return None
    own = json.loads((INSTALLED / f"Stage{stem[4]}" / f"{stem}.lighting.json").read_text())["exported_lights"]
    return own, profile_gain(join["reading"].lower())


AIR = ("ambient", "exposure", "fog", "effects")


def with_profile(text, wanted):
    """An installed rig with the air and lamps of `wanted`, the rig its profile
    encodes. Its lamp positions stay: they moved with the widened walls. The
    lamps of a room joined by a stair come after its own and stay as they are."""
    air = {line.split()[0]: line for line in wanted.splitlines() if line.startswith(AIR)}
    lamps = [line.split()[4:] for line in wanted.splitlines() if line.startswith("light ")]
    out, index = [], 0
    for line in text.splitlines():
        words = line.split()
        if words[0] in air:
            line = air[words[0]]
        elif words[0] == "light":
            if index < len(lamps):
                line = " ".join([*words[:4], *lamps[index]])
            index += 1
        out.append(line)
    if index < len(lamps):
        raise ValueError(f"the profile has {len(lamps)} lamps, the installed room {index}: build the room")
    return "\n".join(out) + "\n"


def profile_rig(stem):
    from room3d_mansion_lighting import encode_resolved, resolve_profile
    path = profile_path(PROFILES, stem)
    if not path.exists():
        return None
    profile, _, lamps = resolve_profile(path, READINGS, ROOT / "assets")
    return encode_resolved(profile, lamps)


def set_profile(stem):
    wanted = profile_rig(stem)
    if wanted is None:
        return
    folder = f"Stage{stem[4]}"
    for path in (INSTALLED / folder / f"{stem}.r1m", ORIGINAL / folder / f"{stem}.r1m"):
        if path.exists():
            data = path.read_bytes()
            at, size = rig_span(data)
            text = with_profile(data[at:at + size].decode(), wanted).encode()
            new = data[:at - 4] + struct.pack("<I", len(text)) + text + data[at + size:]
            if new != data:
                atomic_write_bytes(path, new)
    side = INSTALLED / folder / f"{stem}.lights"
    if side.exists():
        atomic_write_text(side, with_profile(side.read_text(), wanted))


def set_gain(stem, gain):
    folder, foreign = f"Stage{stem[4]}", foreign_lamps(stem)
    for path in (INSTALLED / folder / f"{stem}.r1m", ORIGINAL / folder / f"{stem}.r1m"):
        if path.exists():
            old = path.read_bytes()
            new = with_gain(old, gain, foreign)
            if new != old:
                atomic_write_bytes(path, new)
    side = INSTALLED / folder / f"{stem}.lights"
    if side.exists():
        atomic_write_text(side, raise_lamps(side.read_text(), gain, foreign))


def relight(names):
    """Bake the packed rooms' lighting again: geometry, textures and rig stay."""
    import room_space
    room_space.build_tool()
    groups = {}                     # the two players' copies are mostly one file
    for stem in names:
        for base in (INSTALLED, ORIGINAL):
            path = base / f"Stage{stem[4]}" / f"{stem}.r1m"
            if path.exists():
                groups.setdefault(hashlib.sha256(path.read_bytes()).digest(), []).append(path)

    def one(paths):
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as folder:
            out = Path(folder) / "room.r1m"
            subprocess.run([str(room_space.TOOL), "apply", str(paths[0]), "-", str(out), "--workers", "4"], check=True)
            new = out.read_bytes()
        if new == paths[0].read_bytes():
            return 0
        for path in paths:
            atomic_write_bytes(path, new)
        return len(paths)

    with ThreadPoolExecutor(4) as pool:
        changed = list(pool.map(one, groups.values()))
    return len(groups), sum(changed)


def share_copies():
    """The two players' rooms are mostly one file: keep it on the disk once."""
    for root in (INSTALLED, ORIGINAL):
        compact_mods(root, apply=True)


def profile_gain(stem):
    path = profile_path(PROFILES, stem)
    return float(load_profile(path).get("lamp_gain", 1)) if path.exists() else 1.0


def stems(names):
    found = sorted(p.stem for p in INSTALLED.glob("Stage*/room????.r1m"))
    if not names:
        return [stem for stem in found if has_rig(stem)]
    wanted = [re.sub("^room", "", name.lower()) for name in names]
    chosen = [stem for stem in found if any(stem[4:].startswith(name) for name in wanted)]
    for name in wanted:
        if len(name) < 3 or not any(stem[4:].startswith(name) for stem in chosen):
            raise SystemExit(f"no installed room {name}")
    return chosen


def main():
    if sys.argv[1:2] in (["relight"], ["apply"]) and VENV.exists() and Path(sys.prefix).resolve() != VENV.parents[1].resolve():
        os.execv(VENV, [str(VENV), __file__, *sys.argv[1:]])     # they need numpy
    command, *names = sys.argv[1:] or ["help"]
    if command == "list":
        for stem in stems(names):
            print(stem, "installed %.3g profile %.3g" % (
                lamp_gain(read_rig(INSTALLED / f"Stage{stem[4]}" / f"{stem}.r1m")), profile_gain(stem)))
    elif command == "apply":
        for stem in stems(names):
            set_profile(stem)
            set_gain(stem, profile_gain(stem))
        share_copies()
    elif command == "relight":
        print("%d different rooms baked, %d files changed" % relight(stems(names)))
        share_copies()
    elif command == "set" and len(names) > 1:
        for stem in stems(names[1:]):
            set_gain(stem, float(names[0]))
        share_copies()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
