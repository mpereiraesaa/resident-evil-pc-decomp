#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G hall-walnut --ref refs/hall-walnut-panel.png --seeds 3 --seed 5000 --guidance 5 --prompt "dark walnut wood veneer panel, rich warm brown straight grain with soft flame figure, satin varnish finish, fine wood pores"
$G hall-damask --ref refs/hall-damask-ceiling.png --init refs/hall-damask-ceiling.png --strength 0.75 --seeds 3 --seed 5100 --guidance 6 --prompt "Victorian damask wallpaper, ornate acanthus scrolls and floral medallions, muted brown on taupe, printed paper texture"
$G hall-plaster --ref refs/hall-plaster.png --lift 4 --seeds 3 --seed 5200 --guidance 4 --prompt "smooth cream painted plaster wall, subtle soft mottling, faint trowel marks, fine matte paint texture"
$G hall-marble-white --ref refs/hall-marble-column.png --lift 8 --seeds 3 --seed 5300 --guidance 5 --prompt "polished white statuary marble, very faint soft grey veins and misty clouds, bright clean white stone, macro photograph"
$G hall-rug-gallery --ref refs/hall-rug-gallery.png --init refs/hall-rug-gallery.png --strength 0.7 --seeds 3 --seed 5400 --guidance 6 --prompt "antique Persian wool rug, cream floral rosettes and vines on deep red field, dense knotted pile, top-down"
$G velvet-red --ref refs/velvet-red.png --seeds 3 --seed 5500 --guidance 5 --prompt "deep red velvet fabric, soft plush pile with subtle sheen and gentle folds, close-up textile"
echo ALL-DONE
