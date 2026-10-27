#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G lab-stain --wrapped-init --ref refs/lab-stain.png --init refs/lab-stain-init.png --strength 0.45 --seeds 4 --seed 50100 --guidance 6 --prompt "top-down photograph of a pale cream concrete floor with broad brown water stains and faint tide lines, a few thin dark cracks, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, tiles, puddles, gloss, rust, text, perspective, shadow"
echo ALL-DONE
