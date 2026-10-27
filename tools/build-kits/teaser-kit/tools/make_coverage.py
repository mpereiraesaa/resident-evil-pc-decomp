#!/usr/bin/env python3
"""Coverage shot scripts per room: fixed-camera cycle, follow walk, face close-up.
Writes build/teaser/takes/<room>.json and prints the timeline (seconds from record start)."""
import json, math, sys
from pathlib import Path
OUT = Path(__file__).resolve().parents[1] / "takes"
TAU = 2 * math.pi
# room: (stage, room, cams, fixed pose (x,z,heading,walk_s), follow (x,z,heading,walk_s), face (x,z,heading) or None)
ROOMS = {
 "1050": (1, 0x05, 7, (7350, 11510, 0, 0), (5850, 13010, 0, 8), (16350, 13010, 1024)),
 "1080": (1, 0x08, 4, (24165, 12000, 1024, 0), (24165, 23400, 1024, 8), (24165, 9000, 3072)),
 "10a0": (1, 0x0A, 5, (8000, 3568, 0, 0), (3406, 3568, 0, 8), (9000, 3568, 0)),
 "2080": (2, 0x08, 2, (5630, 4284, 0, 0), (4130, 4284, 0, 4), (7130, 4284, 2048)),
 "2050": (2, 0x05, 4, (9736, 7590, 0, 0), (4486, 7590, 0, 8), (9736, 7590, 2048)),
 "1070": (1, 0x07, 7, (11619, 7100, 0, 0), (4119, 7100, 0, 6), None),
 "2060": (2, 0x06, 7, (5802, 6910, 0, 0), (4302, 3910, 3072, 5), None),
 "20a0": (2, 0x0A, 6, (4826, 5250, 0, 0), (4076, 3750, 3072, 3), None),
 "1010": (1, 0x01, 6, (3000, 12000, 3072, 0), (3000, 9000, 3072, 4), None),
 "2030": (2, 0x03, 5, (17046, 23900, 1024, 0), (17046, 23900, 1024, 0.5), None),
 "1060": (1, 0x06, 8, (17046, 9000, 3072, 0), (17046, 12500, 3072, 4.2), (17046, 11000, 1024)),
}
HOLD = 3.0
def yaw(h):
    y = h * TAU / 4096
    return math.atan2(math.sin(y), math.cos(y))
def build(name):
    stage, room, cams, fx, fol, face = ROOMS[name]
    steps = [{"command": "control"}, {"command": "freeze 1"}, {"wait_ready": True},
             {"command": f"player {fx[0]} 0 {fx[1]} {fx[2]}", "after": 0.5}]
    t = 0.0; marks = []
    total = cams * HOLD + 1.5 + fol[3] + 2.0 + (5.0 if face else 0) + 1.0 + 0.6 * (cams + 8)
    steps.append({"record": round(total, 1), "after": 0.5})
    for c in range(cams):
        steps.append({"command": f"fixed-view {c}", "after": 0.0 if c == 0 else HOLD})
        marks.append((f"fixed {c}", t)); t += HOLD
    steps.append({"command": "control", "after": HOLD})
    steps.append({"command": f"player {fol[0]} 0 {fol[1]} {fol[2]}"})
    steps.append({"command": f"aim {yaw(fol[2]):.4f} 0.05"})
    steps.append({"keys": [[38, 300, int(fol[3] * 1000)]], "after": 0.3})
    marks.append(("follow walk", t + 1.0)); t += 1.0 + fol[3] + 1.0
    if face:
        fxp, fzp, fh = face
        y = fh * TAU / 4096
        dx, dz = -math.cos(y) * 2500, math.sin(y) * 2500   # target behind him: camera in front
        steps.append({"command": f"player {fxp} 0 {fzp} {fh}", "after": fol[3] + 1.0})
        steps.append({"command": f"contact-view {dx:.0f} -1700 {dz:.0f} 1100", "after": 0.3})
        marks.append(("face close-up", t + 1.0)); t += 5.0
        steps.append({"command": "contact-end", "after": 4.5})
    steps.append({"command": "inspect", "after": 1.0})
    (OUT / f"room{name}.json").write_text(json.dumps(steps, indent=1) + "\n")
    print(f"room{name} stage {stage} room {room:02X} record {total:.1f}s:", ", ".join(f"{m}@{s:.1f}" for m, s in marks))
for n in (sys.argv[1:] or ROOMS):
    build(n)
