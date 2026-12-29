#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G moss-block-v3 --wrapped-init --ref refs/moss-wall.png --init refs/moss-init2.png --strength 0.5 --seeds 4 --seed 36110 --guidance 6 --prompt "photograph of an old dungeon wall of rough squarish split stones tightly fitted with thin dark joints, cracked faceted faces with fine fractures, olive green moss and algae, a few stones sunk back, damp, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, bricks, mortar, smooth, plants, leaves, holes, text, perspective, shadow"
echo ALL-DONE
