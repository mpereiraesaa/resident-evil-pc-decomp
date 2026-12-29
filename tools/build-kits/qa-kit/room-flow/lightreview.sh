#!/bin/bash
# lightreview.sh ROOM NCAMS CHAR CACHEDIR TAG : native lit review of the room's original cameras
# 0..NCAMS-1 in the modern renderer (check_modern_gameplay_runtime, modern camera, RE1_QA=1,
# `fixed-view N` / inspect / capture each, RE1_QA_WAIT_LIGHTING=1, RE1_PROFILE=1) with the
# installed exe, under gpu.lock. Mesh and .lights: $RF_QA_BUILD/mods/StageN/room<room>.obj (stage
# the trial .lights there first: lighttry.sh does). Output $RF_QA/lrev-<room>-<char>-<tag>/session/
# gameplay-*.ppm (one per camera, in order). A camera without a switch group (an exterior or UI
# view) is rejected by the fixture: leave it out of NCAMS. Retries once when the debug-menu room
# picker misses its keys (driver stuck at await_picker; happens with Jill now and then).
set -e
source "$(dirname "$0")/env.sh"; source "$K/lightenv.sh"
room=${1,,}; n=$2; char=$3; C=$(realpath -e "$4"); tag=$5
st=${room:0:1}; rr=${room:1:2}
O=$RF_QA/lrev-$room-$char-$tag; rm -rf $O; mkdir -p $O
python3 - $n > $O.scenario.json <<'PY'
import json,sys
n=int(sys.argv[1]);s=[{"after":8,"command":"inspect"}]
for c in range(n):
    s+=[{"after":1,"command":f"fixed-view {c}"},{"after":4,"command":"inspect"},{"after":0.5,"command":"capture"}]
s+=[{"after":3,"command":"inspect"}]
print(json.dumps(s))
PY
cd $RF_W
export RE1_LIGHTING_CACHE_DIR="$(winpath $C)"
for attempt in 1 2; do
  rm -rf $O/session
  flock $LOCK env RE1_QA=1 RE1_QA_WAIT_LIGHTING=1 RE1_PROFILE=1 $PY tools/check_modern_gameplay_runtime.py \
    --exe $PLAY/residentevil.exe --assets $B/../assets --mesh $RF_QA_BUILD/mods/Stage$st/room$room.obj \
    --out $O/session --scenario $O.scenario.json --prefix $B/qa/wineprefix-$RF_PREFIX \
    --stage $st --room $rr --character $char --camera modern > $O.log 2>&1 || true
  grep -q '"driver_phase": "await_picker"' $O.log || break
  echo "attempt $attempt stalled at the room picker"
done
grep -E '"passed"|scenario_steps' $O.log | tr -d ' \n'; echo
grep -E 'preparation ready' $O/session/re1_debug.log | tail -1    # cached=1: the baked cache was used
grep -E 'profile-frames' $O/session/re1_debug.log | tail -1        # the final settled window
