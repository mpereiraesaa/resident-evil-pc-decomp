#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G stripe-wallpaper-rust --ref refs/r1080-wallpaper.png --lift 4 --seeds 4 --seed 19000 --guidance 7 --prompt "victorian striped wallpaper, cream ground with vertical stripes of rust orange ornamental damask, alternating narrow bands of linked oval medallions and broad bands of stylised flame and leaf motifs, slightly faded and stained antique paper, flat scan, evenly lit" --negative "horizontal, diagonal, blue, green, gold, frame, text, perspective"
$G blotched-stone-floor --ref refs/r1080-floor.png --lift 6 --seeds 3 --seed 19100 --guidance 6.5 --prompt "worn cream travertine stone floor seen from directly above, large soft dark brown water stains and blotches, mottled sepia clouds, scattered small dark spots, old mansion corridor floor, flat scan, evenly lit" --negative "tiles, grid, joints, cracks, text, perspective, rug"
echo ALL-DONE
