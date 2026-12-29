#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-rug-40c0 --picture --ref refs/gh-rug-40c0.png --init refs/gh-rug-40c0-init.png --strength 0.5 --seeds 4 --seed 41220 --guidance 6.5 --prompt "top-down photograph of a whole old worn Persian rug, cream beige field with small dark brown flowers, a large dark brown diamond medallion with cream blossoms around a pale latticed centre, a dark brown border with cream floral clusters, realistic photo, evenly lit" --negative "cartoon, stylized, illustration, perspective, shadow, text, frame, floor, furniture, fringe"
echo ALL-DONE
