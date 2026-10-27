#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
P="photograph of a dry-stacked stone wall in a cave, rough angular stones of different sizes laid in uneven courses without mortar, deep black gaps between the stones, faceted broken faces, patches of yellow-green moss and lichen, damp, realistic photo texture, evenly lit, front view"
N="cartoon, stylized, illustration, game texture, bricks, mortar, cement, smooth, regular grid, plants, leaves, text, perspective, shadow"
$G cave-stack --wrapped-init --ref refs/cave-stack-b.png --init refs/cave-stack-init2.png --strength 0.55 --seeds 4 --seed 30300 --guidance 6 --prompt "$P" --negative "$N"
$G cave-stack-green --wrapped-init --ref refs/cave-stack-green.png --init refs/cave-stack-init2.png --strength 0.55 --seeds 4 --seed 30310 --guidance 6 --prompt "$P, dark green moss" --negative "$N"
echo ALL-DONE
