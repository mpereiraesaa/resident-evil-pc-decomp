#!/bin/bash
# gateall.sh ROOM... : rebuild each room from $RF_W into build/qa-all and gate it with orbit renders;
# prints the real blockers (not the "orbit views not reviewed" rows you sign after looking).
source "$(dirname "$0")/env.sh"
for R in "$@"; do
  cd $B && RE1_W=$RF_W $PY qa-kit/rebuild_room.py $R qa-all 2>&1 | grep -i -E 'error|traceback'
  cd $RF_W && $K/polite.sh timeout 1500 $PY tools/room3d_gate.py $R --qa-build $B/qa-all 2>&1 | grep -E 'GATE|blockers' | tail -1
  $PY - $R <<'PY'
import json, sys
r = sys.argv[1].lower()
g = json.load(open(f'/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/qa-all/gate/{r}/gate.json'))
real = [b for b in g.get('blockers', []) if 'status' not in str(b) and 'orbit views' not in str(b)]
print(r, 'real blockers', len(real))
for b in real[:12]: print('  ', str(b)[:200])
PY
done
