#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G watergate-slate --ref refs/watergate-block.png --seeds 4 --seed 31220 --guidance 7 --lift 8 --prompt "close-up photograph of a rough cleft face of grey slate rock, thin stratified layers and bedding planes, split edges of layers, weathered pale grey, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, joints, mortar, bricks, tiles, moss, plants, text, perspective, concrete, smooth"
echo ALL-DONE
