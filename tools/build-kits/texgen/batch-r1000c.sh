#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G black-leather --ref refs/r1000-enamel.png --lift 14 --seeds 3 --seed 10500 --guidance 6 --prompt "worn black leather case surface, fine pebbled grain, faint scuffs and soft sheen, flat top-down scan, evenly lit" --negative "stitches, seams, logo, text, buckle"
$G black-enamel --ref refs/r1000-enamel.png --lift 14 --seeds 3 --seed 10600 --guidance 6 --prompt "old black lacquered enamel metal surface, glossy, very fine hairline scratches and tiny worn specks, flat scan, evenly lit" --negative "text, logo, rust, bolts, pattern"
echo ALL-DONE
