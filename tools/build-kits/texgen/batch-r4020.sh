#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-parquet --wrapped-init --ref refs/gh-parquet.png --init refs/gh-parquet-init.png --strength 0.45 --seeds 4 --seed 40200 --guidance 6 --prompt "top-down photograph of an old worn wooden lattice parquet floor, dark square wood tiles set in a grid of lighter wooden strips, scuffed and dull, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, tiles of stone, ceramic, carpet, text, perspective, shadow"
$G gh-dado --wrapped-init --ref refs/gh-dado.png --init refs/gh-dado-init.png --strength 0.5 --seeds 4 --seed 40210 --guidance 6 --prompt "photograph of an old damp plaster wall painted ochre green, grainy, stained by damp tide marks and drip streaks, flaking, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, wood, text, perspective, shadow"
echo ALL-DONE
