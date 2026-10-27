#!/bin/bash
# lightinstall.sh ROOM : install a reviewed rig for a room whose lighting YOU own (never another
# agent's lit room). Re-exports the worktree profile and refuses unless it equals the lab rig,
# refuses if either alias already has lighting (back that up and replace it by hand, posting the
# exact files first), then copies .lights and .lighting.json for both character aliases and the
# cache into room3d-playtest and prints their SHA-256 for the receipt.
set -e -o pipefail
source "$(dirname "$0")/env.sh"; source "$K/lightenv.sh"
r=${1,,}; S=$RF_S/l$r; st=${r:0:1}; D=$PLAY/mods/Stage$st; a=room${r:0:3}1
cd $RF_W
$PY tools/room3d_mansion_lighting.py ROOM${r^^} --assets $B/../assets --out $S/re/room$r.lights 2>&1 | grep -v Warning
cmp $S/re/room$r.lights $S/room$r.lights || { echo "LAB RIG DIFFERS FROM THE PROFILE"; exit 1; }
rm -rf $S/re
for n in room$r $a; do [ -e $D/$n.lights ] || [ -e $D/$n.lighting.json ] && { echo "LIGHTING ALREADY INSTALLED: $n"; exit 1; }; done
for n in room$r $a; do cp $S/room$r.lights $D/$n.lights; cp $S/room$r.lighting.json $D/$n.lighting.json; done
c=$(ls $S/cache); [ -e $PLAY/lighting-cache/$c ] || cp $S/cache/$c $PLAY/lighting-cache/
cmp $S/cache/$c $PLAY/lighting-cache/$c
sha256sum $D/room$r.lights $D/$a.lights $D/room$r.lighting.json $D/$a.lighting.json $PLAY/lighting-cache/$c | sed "s|$B/||"
