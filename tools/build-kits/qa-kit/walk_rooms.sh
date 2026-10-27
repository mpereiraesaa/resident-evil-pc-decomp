#!/bin/sh
# walk_rooms.sh PREFIX NAME S:RR... : one QA session over the given rooms.
#   RE1_QA_BUILD  build dir holding built/ and mods/ (default build/qa-all)
#   RE1_QA_SPACING  room units between stops (default 2500; 1500-1800 reaches every zone of small or L-shaped rooms)
#   Output: build/qa/NAME/ (per-room report.json, sheets/, session/*.ppm) and build/qa/NAME.log
B=/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build
Q=${RE1_QA_BUILD:-$B/qa-all}
P=$1; N=$2; shift 2
cd $B/qa-playtest
../room3d-tools-venv/bin/python tools/qa_playtest.py --rooms "$@" --source --spacing ${RE1_QA_SPACING:-2500} --out ../qa/$N --built $Q/built --mods $Q/mods --extra-mod ../hd-backgrounds --prefix $P > ../qa/$N.log 2>&1
echo "$N: $(grep -c "wps;" ../qa/$N.log) rooms; $(grep "session done" ../qa/$N.log) $(grep "SESSION STOPPED" ../qa/$N.log)"
grep "wps;" ../qa/$N.log
