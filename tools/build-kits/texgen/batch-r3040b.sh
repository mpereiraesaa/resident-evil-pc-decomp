#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G generate guard-flags-v3 --wrapped-init --ref refs/guard-flags.png --init refs/guard-flags-init.png --strength 0.6 --seeds 4 --seed 34040 --guidance 6 --prompt "top-down photograph of old broken pale grey flagstones on dark earth, irregular cracked slabs with moss and soil in the gaps, damp, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, grid, leaves, text, perspective, shadow"
echo ALL-DONE
