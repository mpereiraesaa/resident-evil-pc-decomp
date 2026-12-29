#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G r1000-plaster --ref refs/r1000-plaster.png --lift 4 --seeds 3 --seed 10000 --guidance 6 --prompt "pale greenish cream painted plaster wall, soft cloudy mottling, faint old water stains, subtle hand trowel texture, aged servant room wall, macro photograph" --negative "cracks, holes, text, frame, border"
$G r1000-planks --ref refs/r1000-planks.png --lift 6 --seeds 3 --seed 10100 --guidance 6 --prompt "dark aged oak floorboards seen from directly above, long narrow parallel planks running vertically, worn varnish, fine wood grain, thin seams between boards, flat scan" --negative "perspective, rug, furniture, nails pattern"
$G r1000-linen --ref refs/r1000-linen.png --lift 4 --seeds 3 --seed 10200 --guidance 6 --prompt "soft pale grey cotton bed sheet, gentle creases and shallow folds, fine woven fabric texture, flat top-down textile scan, evenly lit" --negative "pattern, print, pillow, stripes"
$G r1000-wood --ref refs/r1000-wood.png --lift 10 --seeds 3 --seed 10300 --guidance 6 --prompt "warm brown oak furniture board, straight fine grain, satin varnish, subtle pores, flat scan, evenly lit" --negative "knots, planks seams, nails"
echo ALL-DONE
