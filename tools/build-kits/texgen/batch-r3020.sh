#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G falls-ashlar --wrapped-init --ref refs/falls-ashlar.png --init refs/falls-ashlar-init.png --strength 0.5 --seeds 4 --seed 32000 --guidance 6 --prompt "photograph of an old wall of squared grey limestone ashlar blocks in regular courses, weathered, dark water stains and hairline cracks, thin dark joints, damp, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, plastic, plants, ivy, text, perspective, shadow"
$G falls-kerb --ref refs/falls-kerb.png --seeds 4 --seed 32010 --guidance 6.5 --prompt "close-up photograph of weathered grey stone covered in green moss and algae, damp, rough, realistic photo texture, evenly lit, top view" --negative "cartoon, stylized, illustration, joints, bricks, tiles, leaves, flowers, text, perspective"
$G rusted-iron --ref refs/falls-rust.png --seeds 4 --seed 32020 --guidance 6.5 --prompt "close-up photograph of heavily rusted wrought iron, orange brown rust with dark pitting and flaking, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, paint, text, perspective, bolts, rivets"
echo ALL-DONE
