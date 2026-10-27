#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G web-floor --wrapped-init --ref refs/web-floor.png --init refs/web-floor-init.png --strength 0.5 --seeds 4 --seed 30160 --guidance 6 --prompt "top-down photograph of a cave floor covered by a thick matted sheet of old grey spider web, silk torn into rounded holes showing dark rock beneath, loose strands, dusty, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, net, rope, grid, honeycomb tiles, leaves, text, perspective, shadow"
echo ALL-DONE
