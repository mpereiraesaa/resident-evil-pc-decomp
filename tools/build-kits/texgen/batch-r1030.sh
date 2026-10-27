#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G green-damask --ref refs/r1030-damask.png --lift 4 --seeds 4 --seed 13000 --guidance 7 --prompt "victorian damask wallpaper, repeating pale sea-green ornamental medallions and scrolling leaves on a dark bottle-green ground, two-tone flock print, flat scan, evenly lit" --negative "gold, red, blur, perspective, frame, border, text"
$G dark-oak-boards --ref refs/r1030-planks.png --lift 8 --seeds 3 --seed 13100 --guidance 6.5 --prompt "dark brown aged oak floorboards seen from directly above, long straight boards running vertically, thin dark seams, worn varnish with lighter scuffs, fine grain, flat scan" --negative "red, orange, parquet, herringbone, perspective, rug"
echo ALL-DONE
