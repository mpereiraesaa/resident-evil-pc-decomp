"""tile_colours.py MODS_STAGE_DIR ROOMxxxx : per tile patch, the mean final colour multiplier (vertex colour x patch tint)
of the faces it covers, so a warm or dark tile shows up without a game run."""
import sys
from pathlib import Path
import numpy as np
d, room = Path(sys.argv[1]), sys.argv[2].lower()
proj = (d / f"{room}.proj").read_text().split("\n")
digits = [l for l in proj if l.startswith("tiles ")][0][6:]
patches = {l.split()[1]: l.split() for l in proj if l.startswith("patch")}
V, faces = [], []
for l in open(d / f"{room}.obj"):
    if l.startswith("v "): V.append([float(x) for x in l.split()[1:7]])
    elif l.startswith("f "): faces.append([int(r.split("/")[0]) - 1 for r in l.split()[1:]])
V = np.array(V)
for key, p in sorted(patches.items(), key=lambda kv: int(kv[0])):
    digit = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"[int(key)]
    cols = [V[f, 3:6].mean(0) for f, t in zip(faces, digits) if t == digit]
    if not cols: continue
    m = np.mean(cols, 0) * np.array(p[-3:], float)
    print(f"patch {key:>2} {p[2]:<12} cam {p[3]} faces {len(cols):5d}  colour x{m.round(2)}  warmth r/b {m[0] / max(m[2], 1e-3):.2f}")
