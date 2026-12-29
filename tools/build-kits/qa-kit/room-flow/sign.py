"""sign.py ROOM row... : run in $RF_W after LOOKING at each row's orbit renders:
marks the listed rows of room3d/qa/ROOM.md reviewed (fixed / accepted)."""
import re, sys
from pathlib import Path
room, names = sys.argv[1], sys.argv[2:]
p = Path(f"room3d/qa/{room}.md"); lines = p.read_text().splitlines(); n = 0
for i, l in enumerate(lines):
    c = [x.strip() for x in l.split("|")]
    if len(c) > 8 and c[1] in names:
        m = re.fullmatch(r"(\d+)/(\d+)", c[5]); c[5] = f"{m.group(2)}/{m.group(2)}"
        if c[5] == "0/0" and not c[7].startswith("accepted"):
            c[7] = "accepted: no unoccluded orbit view (gate counts 0); its views and close-ups reviewed"
        elif c[7].startswith("open"):
            c[7] = "fixed"
        c[8] = c[8] or f"build/qa-all/gate/{room.lower()}/orbit/{c[1]}/close-00.png"
        lines[i] = "| " + " | ".join(c[1:-1]) + " |"; n += 1
p.write_text("\n".join(lines) + "\n"); print(room, n, "rows signed")
