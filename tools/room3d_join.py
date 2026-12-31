"""Joins the exported model of the room across a stair to a room's own.

A reading with `[join] reading = "ROOMxxxx", at = [x, y, z]` draws that room
too, its origin at `at` in this room's coordinates, so both storeys are one
model whichever room the player is in. Works on the exported files
(room.obj, .mtl, .cameras, .lights) before they are packed."""
import math
from pathlib import Path

from room3d_modern_lighting import MAX_LIGHTS, lamp_gain, raise_lamps
from room3d_storage import atomic_copy2, atomic_write_text


def _number(value):
    return f"{value:.6f}".rstrip("0").rstrip(".")


def _moved(words, at):
    return [_number(float(v) + d) for v, d in zip(words, at)]


def _split_void(text):
    """An object text without its enclosure (the dark box round the room, group
    `void`, always last), and the enclosure's vertices."""
    head, mark, tail = text.partition("# obj enclosure void\n")
    return head, [line for line in tail.splitlines() if line.startswith("v ")]


def _void(own, other, at, count):
    """One enclosure round both rooms: two would cut through each other."""
    corners = [[float(v) for v in line.split()[1:4]] for line in own]
    corners += [[float(v) + d for v, d in zip(line.split()[1:4], at)] for line in other]
    if not corners:
        return []
    low, high = ([f(c[i] for c in corners) for i in range(3)] for f in (min, max))
    lines, turn = ["# obj enclosure void", "g void", "usemtl soot"], ((0, 0), (1, 0), (1, 1), (0, 1))
    for axis in range(3):
        a, b = (axis + 1) % 3, (axis + 2) % 3
        for side in (low, high):
            for u, v in turn:
                point = [0, 0, 0]
                point[axis], point[a], point[b] = side[axis], (low, high)[u][a], (low, high)[v][b]
                lines += [f"v {' '.join(map(_number, point))} 0.3000 0.3000 0.3200", f"vt {u}.00000 {v}.00000"]
            lines.append("f " + " ".join(f"{count['v'] + i}/{count['vt'] + i}" for i in range(1, 5)))
            count["v"] += 4
            count["vt"] += 4
    return lines


def join_objects(own, other, at, suffix):
    """The text of `own` with `other`'s faces after it, moved by `at`; its
    groups and materials get `suffix` (the game reads what a surface is from
    the start of its group's name). Face indices are absolute in both."""
    (own, own_void), (other, other_void) = _split_void(own), _split_void(other)
    count = {kind: sum(line.startswith(kind + " ") for line in own.splitlines()) for kind in ("v", "vt", "vn")}
    out, groups = [own.rstrip("\n")], []
    for line in other.splitlines():
        kind, _, rest = line.partition(" ")
        if kind == "v":
            words = rest.split()
            line = " ".join(["v", *_moved(words[:3], at), *words[3:]])
        elif kind in ("g", "o", "usemtl") and rest.strip():
            if kind == "g" and rest + suffix not in groups:
                groups.append(rest + suffix)
            line = f"{kind} {rest}{suffix}"
        elif kind == "f":
            corners = []
            for corner in rest.split():
                parts = corner.split("/")
                for i, name in enumerate(("v", "vt", "vn")[:len(parts)]):
                    if parts[i]:
                        if int(parts[i]) < 0:
                            raise ValueError("relative face indices cannot be joined")
                        parts[i] = str(int(parts[i]) + count[name])
                corners.append("/".join(parts))
            line = "f " + " ".join(corners)
        elif kind == "mtllib":
            continue
        out.append(line)
    total = {kind: count[kind] + sum(line.startswith(kind + " ") for line in other.splitlines()) for kind in count}
    return "\n".join(out + _void(own_void, other_void, at, total)) + "\n", groups


TUBE = 800.0   # samples of one lamp tube stand no farther apart than this


def _whole_tubes(rig):
    """A rig with each lit tube as one lamp: three samples in a row become the
    middle one at their joint strength. Enough for a room seen across a stair."""
    lines = rig.splitlines()
    lamps = [line.split() for line in lines if line.startswith("light ")]
    spots = {int(line.split()[1]) for line in lines if line.startswith("spot ")}
    kept, new_index, i = [], {}, 0
    while i < len(lamps):
        three = lamps[i:i + 3]
        places = [[float(v) for v in lamp[1:4]] for lamp in three]
        tube = (len(three) == 3 and not spots & {i, i + 1, i + 2}
                and all(lamp[4:10] == three[0][4:10] and lamp[11:] == three[0][11:] for lamp in three)
                and all(abs(a + c - 2 * b) < 1.0 for a, b, c in zip(*places)) and math.dist(places[0], places[1]) <= TUBE)
        lamp = list(three[1]) if tube else list(three[0])
        if tube:
            lamp[8] = _number(3 * float(lamp[8]))
        for k in range(3 if tube else 1):
            new_index[i + k] = len(kept)
        kept.append(" ".join(lamp))
        i += 3 if tube else 1
    rest = [line for line in lines if not line.startswith("light ")]
    for n, line in enumerate(rest):
        if line.startswith("spot "):
            words = line.split()
            rest[n] = " ".join(["spot", str(new_index[int(words[1])]), *words[2:]])
    return "\n".join(kept + rest) + "\n"


def join_lights(own, other, at):
    """Both rigs' lights under `own`'s settings; `spot` lines count lights.
    The game refuses a rig of more than MAX_LIGHTS and then lights nothing."""
    lines = own.splitlines()
    first = sum(line.startswith("light ") for line in lines)
    gain = lamp_gain(other)
    if first + sum(line.startswith("light ") for line in other.splitlines()) > MAX_LIGHTS:
        other = _whole_tubes(other)
    for line in other.splitlines():
        words = line.split()
        if words and words[0] == "light":
            lines.append(" ".join(["light", *_moved(words[1:4], at), *words[4:]]))
        elif words and words[0] == "spot":
            lines.append(" ".join(["spot", str(int(words[1]) + first), *words[2:]]))
    count = sum(line.startswith("light ") for line in lines)
    if count > MAX_LIGHTS:
        raise ValueError(f"the joined rooms have {count} lamps, the game holds {MAX_LIGHTS}")
    return raise_lamps("\n".join(lines) + "\n", lamp_gain(own), (first, gain))


def join_room(folder, name, other_folder, other_name, at, cameras):
    """Adds the exported `other_name` to the exported room `name` in place."""
    folder, other_folder, suffix = Path(folder), Path(other_folder), "_" + other_name
    text, groups = join_objects((folder / f"{name}.obj").read_text(), (other_folder / f"{other_name}.obj").read_text(), at, suffix)
    atomic_write_text(folder / f"{name}.obj", text)
    materials = [(folder / f"{name}.mtl").read_text().rstrip("\n")]
    for line in (other_folder / f"{other_name}.mtl").read_text().splitlines():
        if line.startswith("newmtl "):
            line = f"{line.rstrip()}{suffix}"
        elif line.startswith("map_Kd "):
            texture = line.split(maxsplit=1)[1]
            atomic_copy2(other_folder / texture, folder / texture)
        materials.append(line)
    atomic_write_text(folder / f"{name}.mtl", "\n".join(materials) + "\n")
    # The original cameras stand outside their own room, inside the other one.
    hides = [f"hide {camera} {group}" for camera in range(cameras) for group in groups]
    atomic_write_text(folder / f"{name}.cameras", (folder / f"{name}.cameras").read_text().rstrip("\n") + "\n" + "\n".join(hides) + "\n")
    if (folder / f"{name}.lights").exists() and (other_folder / f"{other_name}.lights").exists():
        atomic_write_text(folder / f"{name}.lights", join_lights((folder / f"{name}.lights").read_text(),
                                                                 (other_folder / f"{other_name}.lights").read_text(), at))
