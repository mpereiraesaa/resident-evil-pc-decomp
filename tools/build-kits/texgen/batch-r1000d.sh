#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G green-glass --ref refs/r1000-glass.png --lift 6 --seeds 3 --seed 10700 --guidance 6 --prompt "thick dark green bottle glass surface, subtle vertical streaks, tiny trapped bubbles, soft glossy highlights, flat close-up scan, evenly lit" --negative "label, text, bottle shape, background"
echo ALL-DONE
