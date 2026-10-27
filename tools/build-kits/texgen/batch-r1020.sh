#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G stained-grey-plaster --ref refs/r1020-plaster.png --lift 4 --seeds 3 --seed 12000 --guidance 6.5 --prompt "pale grey-green painted plaster wall, scattered small brown water stains and faint rusty streaks, fine hairline cracks, soft mottling, old neglected mansion room, flat scan, evenly lit" --negative "tiles, grid, bricks, frame, text, big holes"
$G stained-ceiling-grey --ref refs/r1020-ceiling.png --lift 4 --seeds 3 --seed 12100 --guidance 6.5 --prompt "old grey plaster ceiling with brown water damage stains and peeling patches, faint cracks, mottled grime, flat scan, evenly lit" --negative "beams, wood, tiles, grid, lamp"
$G walnut-figured --ref refs/r1020-burl.png --lift 6 --seeds 3 --seed 12200 --guidance 6 --prompt "figured dark walnut veneer, flowing cathedral grain with swirling figure, polished, flat scan, evenly lit" --negative "knots, planks seams, nails, panels, frame"
$G golden-walnut --ref refs/r1020-desk.png --lift 4 --seeds 3 --seed 12300 --guidance 6 --prompt "warm golden brown walnut veneer table top, smooth flowing grain with gentle figure, satin polish, flat scan, evenly lit" --negative "knots, seams, planks, nails, paper"
echo ALL-DONE
