#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G dining-marble-cream --ref refs/r1050-marble-wall.png --lift 6 --seeds 3 --seed 17000 --guidance 6 --prompt "polished cream travertine marble wall, warm ivory stone with faint soft grey veins and light age stains, subtle cloudy variation, macro photograph, evenly lit" --negative "tiles, grid, joints, bricks, text, frame, dark"
$G dining-marble-grey --ref refs/r1050-underside.png --lift 8 --seeds 3 --seed 17100 --guidance 6 --prompt "grey blue Bardiglio marble slab, cool blue-grey stone with thin darker grey veins and pale cloudy streaks, polished, macro photograph, evenly lit" --negative "tiles, grid, joints, white, green, text, frame"
$G dining-coffer-scroll --init refs/r1050-coffer-init.png --strength 0.55 --ref refs/r1050-coffer-init.png --seeds 4 --seed 17200 --guidance 7 --prompt "victorian painted ceiling coffer panel, deep mahogany red-brown field framed by a cream moulding, cream painted scrollwork of four curling acanthus leaves around a central carved rosette, symmetrical, flat front view, evenly lit" --negative "perspective, blur, text, blue, green"
echo ALL-DONE
