#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-tilefloor --wrapped-init --ref refs/gh-tilefloor.png --init refs/gh-tilefloor-init.png --strength 0.45 --seeds 4 --seed 41100 --guidance 6 --prompt "top-down photograph of an old worn tan linoleum floor with square brown inlaid tiles in a grid, scuffed and mottled, dull, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, wood grain, planks, marble veins, text, perspective, shadow"
echo ALL-DONE
