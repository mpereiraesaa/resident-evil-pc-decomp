#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G courtyard-flagstone --ref refs/courtyard-flagstone.png --lift 18 --seeds 4 --seed 30010 --guidance 6 --prompt "photograph of a crazy paving path from directly above, large irregular flagstones of rough dark grey slate with natural grain, pitted and chipped edges, fine speckle, slabs 40 to 60 cm across, dark soil-filled joints two fingers wide, realistic photo texture, flat even overcast light" --negative "cartoon, stylized, smooth plastic, painting, grass, moss, bricks, regular grid, rectangles, round pebbles, text, perspective, shadows, straight lines"
echo ALL-DONE
