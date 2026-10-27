#!/bin/bash
# lightwalk.sh CACHEDIR S:RR : QA walk (walk.sh) of the room lit by the trial rig, with the installed
# exe, waiting for modern lighting before each modern-pass stop. The walk loads its mesh from
# $RF_QA_BUILD/built/<room>/: the trial .lights must sit there too (lighttry.sh puts it there), or
# the modern pass waits for lighting forever. Character from RE1_CHAR. Frames in $RF_QA: delete
# them once reviewed. The fixed pass shows the background art (--source), not the lit mesh.
source "$(dirname "$0")/env.sh"; source "$K/lightenv.sh"
C=$(realpath -e "$1") || exit 1; shift
cd $RF_W
export RE1_LIGHTING_CACHE_DIR="$(winpath $C)"
tag=$(echo "$@" | tr -d ': ')
O=$RF_QA/lwalk-$tag${RE1_CHAR:+-$RE1_CHAR}
rm -rf "$O"
flock $LOCK env RE1_QA_WAIT_LIGHTING=1 RE1_PROFILE=1 $PY tools/qa_playtest.py --rooms "$@" ${RE1_CHAR:+--character $RE1_CHAR} \
  --exe $PLAY/residentevil.exe --out $O --spacing 1500 --source --prefix $RF_PREFIX \
  --built $RF_QA_BUILD/built --mods $RF_QA_BUILD/mods \
  --extra-mod $B/../assets/hd-backgrounds --extra-mod $B/hd-graphics --assets $B/../assets > $O.log 2>&1
grep -E 'wps;|session done|SESSION STOPPED' $O.log
grep -h 'blocked' $O/session/re1_debug.log | cut -c1-140
