#!/bin/bash
# polite.sh CMD... : give the current gpu.lock holder up to 5 min, then queue on the lock.
L=/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/texgen/gpu.lock
for _ in $(seq 15); do [ -z "$(lsof -t $L 2>/dev/null)" ] && break; sleep 20; done
exec flock $L "$@"
