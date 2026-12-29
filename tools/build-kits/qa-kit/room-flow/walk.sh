#!/bin/bash
# walk.sh S:RR... : QA walk the qa-all build of these rooms in YOUR wine prefix ($RF_PREFIX),
# character from RE1_CHAR (chris|jill). Frames go to $RF_QA: delete them once reviewed.
source "$(dirname "$0")/env.sh"
cd $RF_W
# The walk's exe has no texture cache of its own: use the installed game's baked one.
export RE1_TEXTURE_CACHE_DIR='Z:\home\manuel\personal\ing_pereira\engineering\resident-evil-pc-decomp\build\room3d-playtest\texture-cache'
tag=$(echo "$@" | tr -d ': ')
O=$RF_QA/walk-$tag${RE1_CHAR:+-$RE1_CHAR}
flock $LOCK env RE1_QA_WAIT_LIGHTING=0 $PY tools/qa_playtest.py --rooms "$@" ${RE1_CHAR:+--character $RE1_CHAR} \
  --out $O --spacing 1500 --source --prefix $RF_PREFIX --built $B/qa-all/built --mods $B/qa-all/mods \
  --extra-mod $B/../assets/hd-backgrounds --extra-mod $B/hd-graphics --assets $B/../assets > $O.log 2>&1
grep -E 'wps;|session done|SESSION STOPPED' $O.log
grep -E 'unavailable|stream ready' $O/session/re1_debug.log | tail -2
echo "sheets: $O/<room>/contact.png and sheets/"
