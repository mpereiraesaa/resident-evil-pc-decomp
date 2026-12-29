#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G falls-kerb-v2 --wrapped-init --init candidates/watergate-slate-31222.png --ref refs/falls-kerb2.png --strength 0.45 --lift 12 --seeds 4 --seed 32040 --guidance 6 --prompt "close-up photograph of a layered grey stone kerb surface coated with a thin film of green algae and moss in the cracks, damp, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, moss cushions, pebbles, rocks, leaves, joints, bricks, text, perspective"
echo ALL-DONE
