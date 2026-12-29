#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-coffer --wrapped-init --init refs/gh-coffer-init.png --strength 0.4 --seeds 4 --seed 41210 --guidance 6 --prompt "front view photograph of a wall of square raised and fielded wooden panels painted pale grey-beige, beveled panel edges, flat stiles between them, old worn paint, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, tiles, bricks, stone, text, perspective, shadow, wood grain"
echo ALL-DONE
