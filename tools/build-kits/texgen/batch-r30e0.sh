#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G save-rock --wrapped-init --ref refs/save-wall.png --init refs/save-wall-init.png --strength 0.35 --seeds 4 --seed 30220 --guidance 6 --prompt "photograph of a pale grey rough cave rock wall in broad smooth faces, thin dark cracks branching into fine hairline cracks, dark damp stains, a little green moss, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, grid, plants, text, perspective, shadow"
$G save-floor --wrapped-init --ref refs/save-floor.png --init refs/save-floor-init.png --strength 0.35 --seeds 4 --seed 30230 --guidance 6 --prompt "top-down photograph of a worn grey stone floor of big flat cracked slabs, thin dark cracks and fine hairlines, dusty damp stains, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, tiles, grid, bricks, mortar, plants, text, perspective, shadow"
echo ALL-DONE
