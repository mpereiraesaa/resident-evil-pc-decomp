#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G watergate-rubble-v4 --wrapped-init --ref refs/watergate-rubble-sq.png --init refs/watergate-rubble-init.png --strength 0.5 --seeds 4 --seed 31190 --guidance 6 --prompt "photograph of an old dry stone retaining wall, rounded and roughly squared dark grey granite rubble stones of mixed size in irregular courses, deep dark joints, weathered damp surface with faint moss, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, smooth plastic, bricks, mortar grid, plants, text, perspective, faceted, low poly"
echo ALL-DONE
