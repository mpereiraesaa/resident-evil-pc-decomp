#!/bin/bash
# memslot.sh [--heavy] CMD... : run CMD holding one of the host's two memory slots,
# so at most two heavy CPU jobs (room builds/exports, gates, texgen, big llvmpipe
# renders: 2-5 GB each) run at once across all agents. The host has 31 GB and
# ~13 GB of it is taken by desktop, sessions and Wine.
# --heavy takes both slots: dense full exports (10C0-class, >6 GB) and 1280x960
# renders over every 4K material (~9 GB). GPU work still also takes gpu.lock.
D=/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/texgen
if [ "$1" = --heavy ]; then
  shift
  exec flock $D/mem.slot1 flock $D/mem.slot2 "$@"
fi
while :; do
  for s in 1 2; do
    flock -n -E 75 $D/mem.slot$s "$@"
    rc=$?
    [ $rc -ne 75 ] && exit $rc
  done
  sleep 5
done
