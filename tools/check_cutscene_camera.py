#!/usr/bin/env python3
"""Report what is wrong with the camera in recorded cutscenes.

Play scenes with RE1_CINE_LOG=<file> set (ModernCamera.cpp writes one line per
30 Hz tick), then run this on the file. Within a cut it looks for jerks (the
view's speed changing abruptly); across cuts for shots too short to read; and
in every shot for a speaker or player whose head is outside the picture or
hidden behind the room.
"""
import argparse
import itertools
import math
from dataclasses import dataclass

KINDS = ("authored", "cinematic", "play")
JERK_DEGREES = 0.35     # change of the turning speed from one tick to the next
JERK_UNITS = 60.0       # the same for the eye's own speed
SHORT_TICKS = 24


@dataclass
class Tick:
    stage: int
    room: int
    camera: int
    cut: int
    kind: int
    eye: tuple
    target: tuple
    focal: float
    clip: float
    player: tuple
    speaker: tuple


def parse(line):
    v = [float(x) for x in line.split()[:19]]     # then one id:x,y,share per other character
    return Tick(*(int(x) for x in v[:5]), tuple(v[5:8]), tuple(v[8:11]), v[11], v[12],
                tuple(v[13:16]), tuple(v[16:19]))


def direction(tick):
    d = [b - a for a, b in zip(tick.eye, tick.target)]
    length = math.sqrt(sum(x * x for x in d)) or 1.0
    return [x / length for x in d]


def jerks(shot):
    """Largest change of turning speed (degrees) and of eye speed (units)."""
    turn, move = 0.0, 0.0
    for a, b, c in zip(shot, shot[1:], shot[2:]):
        da, db, dc = direction(a), direction(b), direction(c)
        turn = max(turn, math.degrees(math.sqrt(sum((z - 2 * y + x) ** 2 for x, y, z in zip(da, db, dc)))))
        move = max(move, math.sqrt(sum((z - 2 * y + x) ** 2 for x, y, z in zip(a.eye, b.eye, c.eye))))
    return turn, move


def head_ok(who, kind):
    x, y, seen = who
    # a cinematic shot shows 180 of the 240 rows, less the bars
    limit = 69 if kind == 1 else 92
    return seen >= 0.45 and abs(x) <= 160 and -limit - 6 <= y <= limit


def report(ticks):
    lines, bad = [], 0
    for _, group in itertools.groupby(ticks, key=lambda t: (t.stage, t.room, t.camera, t.cut, t.kind)):
        shot = list(group)
        t = shot[0]
        problems = []
        turn, move = jerks(shot)
        if t.kind != 2:
            if turn > JERK_DEGREES or move > JERK_UNITS:
                problems.append(f"jerk {turn:.2f} deg, {move:.0f} units")
            if len(shot) < SHORT_TICKS:
                problems.append("short")
            talking = [k.speaker for k in shot if k.speaker[2] >= 0]
            if talking and sum(head_ok(s, t.kind) for s in talking) < 0.7 * len(talking):
                problems.append("speaker not shown")
            elif not talking and t.kind == 1 and sum(head_ok(k.player, 1) for k in shot) < 0.5 * len(shot):
                problems.append("player not shown")
        bad += bool(problems)
        lines.append(f"{t.stage}:{t.room:02X} cam {t.camera} cut {t.cut:4} {KINDS[t.kind]:9} "
                     f"{len(shot) / 30:5.1f}s clip {t.clip:5.0f}  {'; '.join(problems) or 'ok'}")
    return lines, bad


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log")
    args = parser.parse_args()
    with open(args.log) as handle:
        ticks = [parse(line) for line in handle if len(line.split()) >= 19]
    lines, bad = report(ticks)
    print("\n".join(lines))
    print(f"{len(lines)} shots, {bad} with something to look at")


if __name__ == "__main__":
    main()
