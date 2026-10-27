#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-tank-wall --wrapped-init --ref refs/gh-tank-wall.png --init refs/gh-tank-wall-init.png --strength 0.45 --seeds 4 --seed 41400 --guidance 6 --prompt "front view photograph of a smooth pale grey poured concrete wall with brown damp water stains and drips, faint shuttering seams, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, graffiti, text, perspective, shadow"
$G gh-tank-plinth --wrapped-init --ref refs/gh-tank-plinth.png --init refs/gh-tank-plinth-init.png --strength 0.4 --seeds 4 --seed 41410 --guidance 6 --prompt "front view photograph of a grey-green concrete wall base, damp and rough, a strip of green moss and small weeds growing along the top edge, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, flowers, text, perspective, shadow"
$G gh-tank-floor --wrapped-init --ref refs/gh-tank-floor.png --init refs/gh-tank-floor-init.png --strength 0.45 --seeds 4 --seed 41420 --guidance 6 --prompt "top-down photograph of a polished grey concrete floor, mottled with darker damp patches and fine hairline cracks, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, tiles, puddles, reflections, text, perspective, shadow"
echo ALL-DONE
