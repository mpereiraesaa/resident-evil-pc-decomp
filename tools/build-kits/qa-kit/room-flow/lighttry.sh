#!/bin/bash
# lighttry.sh ROOM NCAMS CHAR TAG : one lighting iteration for a room you own. Exports
# room3d/lighting/ROOM<room>.toml from YOUR worktree (tools/room3d_mansion_lighting.py) into the
# lab $RF_S/l<room>/, bakes its cache against the INSTALLED mesh, stages the trial .lights beside
# both character meshes of $RF_QA_BUILD (mods and built), then runs lightreview.sh and
# lightcheck.py (native vs original, 4:3 crop, $RF_QA/lrev-.../check.png).
set -e -o pipefail
source "$(dirname "$0")/env.sh"; source "$K/lightenv.sh"
room=${1,,}; n=$2; char=$3; tag=$4
S=$RF_S/l$room; st=${room:0:1}; a=room${room:0:3}1; mkdir -p $S
cd $RF_W
$PY tools/room3d_mansion_lighting.py ROOM${room^^} --assets $B/../assets --out $S/room$room.lights 2>&1 | grep -v Warning
rm -rf $S/cache; mkdir -p $S/cache
$BAKER $PLAY/mods/Stage$st/room$room.obj $S/room$room.lights $S/cache | cut -c1-80
cmp -s $PLAY/mods/Stage$st/room$room.obj $RF_QA_BUILD/mods/Stage$st/room$room.obj || echo "NOTE: $RF_QA_BUILD mesh differs from the installed one: the cache will miss"
for d in $RF_QA_BUILD/mods/Stage$st/room$room $RF_QA_BUILD/mods/Stage$st/$a $RF_QA_BUILD/built/room$room/room$room; do
  [ -d $(dirname $d) ] && cp $S/room$room.lights $d.lights
done
rm -rf $RF_QA/lrev-$room-$char-$tag*
$K/lightreview.sh $room $n $char $S/cache $tag
$PY $K/lightcheck.py $RF_QA/lrev-$room-$char-$tag $room
