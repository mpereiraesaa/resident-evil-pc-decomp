#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G olive-damask --ref refs/r2010-damask.png --lift 4 --seeds 4 --seed 20100 --guidance 7 --prompt "victorian damask wallpaper, pale olive yellow-green acanthus leaf and palmette motifs on a darker olive brown ground, large symmetrical repeating damask, soft printed edges, antique paper, flat scan, evenly lit" --negative "blue, red, pink, grey, white, frame, text, perspective, stripes"
echo ALL-DONE
