#!/usr/bin/env python3
"""Align the music bed to the EDL: Tyrant build-up (bgm_24a part) into the battle loop exactly
at the zombie reveal, battle loop continues to the smash cut, hit sting on black, title sting."""
import json
from pathlib import Path
E = Path(__file__).resolve().parents[1] / "edit/edl.json"
e = json.loads(E.read_text())
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from assemble import timeline
starts, t = timeline(e)
st = {s["name"]: round(starts[i], 3) for i, s in enumerate(e["shots"])}
z, b, ti = st["zombie-corridor"], st["black"], st["title"]
A, FULL = 33.5, 43.8                     # bgm_24 = 24a (33.5 s build-up) + 24b (10.3 s battle)
off = max(0.0, A - z)
end24 = round(FULL - off, 3)
m = e["music"]
m[0].update(at=0.0, offset=round(off, 3), dur=min(end24, b))
m[1].update(at=end24, dur=round(max(0.05, b - end24), 3), gain_db=0 if end24 < b else -90)
m[2].update(at=z); m[3].update(at=b); m[4].update(at=ti)
E.write_text(json.dumps(e, indent=1))
print("zombie", z, "black", b, "title", ti, "total", round(t, 2), json.dumps(m))
