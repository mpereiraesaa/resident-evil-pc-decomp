#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G courtyard-canopy --ref refs/courtyard-canopy.png --lift 14 --seeds 3 --seed 30300 --guidance 6.5 --prompt "dense tree canopy foliage seen from the side at night, many overlapping glossy oval leaves of deciduous trees and climbing shrubs, dark green leaves with faint highlights, deep shadows between leaf clusters, photo texture, filling the whole frame" --negative "sky, trunk, ground, flowers, text, cartoon, blur, fog, grass"
echo ALL-DONE
