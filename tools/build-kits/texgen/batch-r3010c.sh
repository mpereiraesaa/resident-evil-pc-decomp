#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G watergate-rubble-i2i --ref refs/watergate-rubble.png --init refs/watergate-rubble.png --strength 0.6 --lift 18 --seeds 3 --seed 31150 --guidance 6 --prompt "photograph of an old dry stone retaining wall of a canal basin, rounded and roughly squared dark grey granite rubble stones of mixed size in irregular courses, deep dark joints, damp surface, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, smooth plastic, bricks, mortar grid, plants, text, perspective"
$G watergate-pebbles --ref refs/watergate-pebbles.png --init refs/watergate-pebbles-init.png --strength 0.7 --seeds 4 --seed 31160 --guidance 6 --prompt "top-down photograph of a drained stream bed, flat broken grey slate shards and small rounded grey river pebbles lying on dark brown grit and fine gravel, damp, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, white eggs, plastic, gems, text, perspective, water surface, plants"
echo ALL-DONE
