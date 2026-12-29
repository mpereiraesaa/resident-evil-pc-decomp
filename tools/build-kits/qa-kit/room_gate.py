"""room_gate.py ROOMxxxx [QA_BUILD] [--inspect DIR] : the room gate of docs/ROOM3D_QUALITY_PLAN.md 3.7.
Runs RE1_W/tools/room3d_gate.py (geometry + paint audits, orbit renders, complaint fixtures, ledger)
on QA_BUILD/built/roomxxxx (default $RE1_QA_BUILD or build/qa-all); exits non-zero when it fails."""
import os, subprocess, sys
from pathlib import Path
B = Path(__file__).resolve().parents[1]
W = Path(os.environ.get("RE1_W", B / "room3d-publication/31"))
args = [a for a in sys.argv[1:]]
room = args.pop(0)
qa = args.pop(0) if args and not args[0].startswith("--") else os.environ.get("RE1_QA_BUILD", str(B / "qa-all"))
sys.exit(subprocess.call([str(B / "room3d-tools-venv/bin/python"), str(W / "tools/room3d_gate.py"), room,
                          "--qa-build", qa, *args]))
