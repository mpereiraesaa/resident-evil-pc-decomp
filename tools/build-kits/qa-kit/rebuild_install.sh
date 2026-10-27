#!/bin/bash
# rebuild_install.sh ROOMxxxx... : rebuild rooms into build/qa-all, regenerate the
# stair navigation when a stair room is among them, back up and install them
# (and the exe built in worktree 31) into the play folder, then verify.
#
#   build/qa-kit/rebuild_install.sh ROOM1060 ROOM2030 ROOM6060 ROOM7030
#
# Order matters: a room whose doors borrow another room's picture
# (art_from = "ROOMxxxx:N") must come after that room. Rooms are built in the
# order given, one rebuild_many batch per room so that order holds.
# RE1_W picks the worktree (default 31); RE1_SKIP_EXE=1 leaves the exe alone.
set -euo pipefail
B=/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build
W=${RE1_W:-$B/room3d-publication/31}
PY=$B/room3d-tools-venv/bin/python
PLAY=$B/room3d-playtest
[ $# -gt 0 ] || { echo "usage: $0 ROOMxxxx..."; exit 2; }
cd "$W" && $PY tools/room3d_sync_returns.py | tail -1
cd "$B"
for room in "$@"; do
    RE1_ROOM3D_GATE=0 $PY qa-kit/rebuild_many.py qa-all "$room" 2>&1 | grep -v "Warn\|frozen" | grep -v "^<frozen"
done
# Walkable stairs are bound to the exact meshes: regenerate when a stair room changed.
if printf '%s\n' "$@" | grep -qE 'ROOM(1060|2030|6060|7030)'; then
    out=$(mktemp -d)
    (cd "$W" && $PY tools/build_stair_navigation_mod.py --assets ../../../assets --meshes ../../qa-all/mods \
        --out "$out/nav" --rooms 106 203 606 703 --install 2>&1 | grep -v "Warn\|frozen" | tail -1)
fi
backup=$PLAY/backup-$(date +%Y%m%d-%H%M%S)
mkdir -p "$backup"
for room in "$@"; do
    r=${room,,}; st=${r:4:1}; stem=${r:0:7}      # room1060 -> stage 1, files room106*
    mkdir -p "$backup/Stage$st"
    cp -a "$PLAY/mods/Stage$st/$stem"* "$backup/Stage$st/" 2>/dev/null || true
    rm -f "$PLAY/mods/Stage$st/$stem"*
    cp -a "$B/qa-all/mods/Stage$st/$stem"* "$PLAY/mods/Stage$st/"
    cmp -s "$B/qa-all/mods/Stage$st/$r.obj" "$PLAY/mods/Stage$st/$r.obj" && echo "installed $r" || echo "MISMATCH $r"
done
cp -a "$B/qa-all/mods/stairs-navigation-"*.json "$PLAY/mods/" 2>/dev/null || true
if [ "${RE1_SKIP_EXE:-0}" != "1" ] && [ -f "$W/build/windows-cross/residentevil.exe" ]; then
    cp -a "$PLAY/residentevil.exe" "$backup/"
    # A running game keeps the old file: replace by rename, never overwrite in place.
    cp "$W/build/windows-cross/residentevil.exe" "$PLAY/residentevil.exe.new"
    mv "$PLAY/residentevil.exe.new" "$PLAY/residentevil.exe"
    echo "exe installed"
fi
echo "backup $backup"
