#!/usr/bin/env bash
# One locked session per room; the lock is released between rooms so other agents interleave.
cd "$(dirname "$0")/.."
LOCK=/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/texgen/gpu.lock
for name in "$@"; do
  stage=${name:0:1}; room=${name:1:2}
  out=takes/run-room$name
  [ -e "$out" ] && rm -rf "$out"
  echo "$(date +%T) start room$name"
  flock "$LOCK" python3 tools/teaser_session.py --shot takes/room$name.json --out "$out" --stage $stage --room $room --timeout 330 > takes/room$name.console.log 2>&1
  rm -rf "$out/mods" "$out/residentevil.exe"
  echo "$(date +%T) done room$name $(tail -1 takes/room$name.console.log)"
done
