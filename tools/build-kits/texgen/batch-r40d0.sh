#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-concrete --wrapped-init --ref refs/gh-concrete.png --init refs/gh-concrete-init.png --strength 0.5 --seeds 4 --seed 41300 --guidance 6 --prompt "front view photograph of a rough cast concrete wall, pale grey-beige, small dark air pits and a few larger holes, faint damp stains, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, cracks, graffiti, text, perspective, shadow"
$G gh-concrete-floor --wrapped-init --ref refs/gh-concrete-floor.png --init refs/gh-concrete-floor-init.png --strength 0.5 --seeds 4 --seed 41310 --guidance 6 --prompt "top-down photograph of a smooth old concrete floor, dull grey-brown, faint mottling and scuffs, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, tiles, cracks, puddles, gloss, text, perspective, shadow"
echo ALL-DONE
