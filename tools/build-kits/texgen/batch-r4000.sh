#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-wall --wrapped-init --ref refs/gh-wall.png --init refs/gh-wall-init.png --strength 0.5 --seeds 4 --seed 40000 --guidance 6 --prompt "photograph of an old cabin wall of weathered dark brown vertical wooden boards, rough sawn grain, dark gaps between the boards, worn and cracked, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, painted, varnish, horizontal, text, perspective, shadow"
$G gh-floor --wrapped-init --ref refs/gh-floor.png --init refs/gh-floor-init.png --strength 0.5 --seeds 4 --seed 40010 --guidance 6 --prompt "top-down photograph of an old worn wooden plank floor, warm brown boards with staggered joints, scuffed and dusty, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, parquet, tiles, varnish shine, text, perspective, shadow"
echo ALL-DONE
