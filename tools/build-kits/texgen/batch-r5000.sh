#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G lab-wall --wrapped-init --ref refs/lab-wall.png --init refs/lab-wall-init.png --strength 0.45 --seeds 4 --seed 50000 --guidance 6 --prompt "front view photograph of a smooth pale grey poured concrete wall, faint mottling, a few thin dark hairline cracks and small spots, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, graffiti, stains, text, perspective, shadow"
$G lab-floor --wrapped-init --ref refs/lab-floor.png --init refs/lab-floor-init.png --strength 0.45 --seeds 4 --seed 50010 --guidance 6 --prompt "top-down photograph of a worn grey concrete floor with dark scuff marks, smears and spatter, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, tiles, cracks, puddles, gloss, text, perspective, shadow"
$G lab-rust --wrapped-init --ref refs/lab-rust.png --init refs/lab-rust-init.png --strength 0.5 --seeds 4 --seed 50020 --guidance 6 --prompt "photograph of worn rust-orange painted steel, weathered paint with darker rust streaks running down and small pits, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, wood grain, rivets, text, perspective, shadow"
$G lab-mesh --wrapped-init --ref refs/lab-mesh.png --init refs/lab-mesh-init.png --strength 0.3 --seeds 4 --seed 50030 --guidance 6 --prompt "photograph of orange painted expanded metal diamond mesh grille over darkness, regular diamond openings, slightly worn paint, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, chain link, wire fence, wood, text, perspective, shadow"
echo ALL-DONE
