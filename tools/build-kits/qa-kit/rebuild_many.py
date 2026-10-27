"""rebuild_many.py OUT ROOM... : rebuild_room for several rooms, 8 in parallel, then the room gate
(docs/ROOM3D_QUALITY_PLAN.md 3.7, without orbit images) on each; RE1_ROOM3D_GATE=0 skips the gate."""
import os, subprocess, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
PY = "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-tools-venv/bin/python"
TOOL = str(Path(__file__).with_name("rebuild_room.py"))
W = Path(os.environ.get("RE1_W", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/room3d-publication/31"))
GATE = os.environ.get("RE1_ROOM3D_GATE", "1") != "0" and (W / "tools/room3d_gate.py").exists()
out, rooms = sys.argv[1], sys.argv[2:]
def one(room):
    r = subprocess.run([PY, TOOL, room, out], capture_output=True, text=True)
    lines = [l for l in (r.stdout + r.stderr).splitlines() if "projected" in l or "Error" in l or "error" in l]
    gate = ""
    if r.returncode == 0 and GATE:
        g = subprocess.run([PY, str(W / "tools/room3d_gate.py"), room, "--qa-build", out, "--no-renders"],
                           capture_output=True, text=True)
        gate = next((l for l in g.stdout.splitlines() if "GATE" in l), "GATE ERROR " + g.stderr.strip()[-200:])
    return room, r.returncode, lines[-1] if lines else "", gate
with ThreadPoolExecutor(8) as pool:
    for room, code, line, gate in pool.map(one, rooms):
        print(room, "ok" if code == 0 else f"FAILED {code}", line, flush=True)
        if gate:
            print("   ", gate, flush=True)
