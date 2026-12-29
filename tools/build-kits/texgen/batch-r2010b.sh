#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G olive-ogee-damask --ref refs/r2010-damask.png --lift 4 --seeds 4 --seed 20200 --guidance 7.5 --prompt "victorian ogee lattice damask wallpaper, rows of symmetrical palmette medallions of pale yellow-green acanthus leaves, each framed by a darker olive ogee diamond outline, on an olive brown ground, small regular repeat, soft printed edges, antique paper, flat scan, evenly lit" --negative "blue, red, pink, grey, white, frame, text, perspective, stripes, fern, feathers, large single motif"
echo ALL-DONE
