#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-vine --wrapped-init --ref refs/gh-vine.png --init refs/gh-vine-init.png --strength 0.5 --seeds 4 --seed 40800 --guidance 6 --prompt "photograph of an old wall of pale cream-green painted vertical wooden boards overgrown with dark green ivy hanging down in long strands with thin brown stems, damp, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, flowers, bricks, stone, text, perspective, shadow"
$G gh-greyfloor --wrapped-init --ref refs/gh-greyfloor.png --init refs/gh-greyfloor-init.png --strength 0.5 --seeds 4 --seed 40810 --guidance 6 --prompt "top-down photograph of an old worn grey-green wooden plank floor, weathered boards with staggered joints, dirty and dull, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, parquet, tiles, varnish shine, text, perspective, shadow"
echo ALL-DONE
