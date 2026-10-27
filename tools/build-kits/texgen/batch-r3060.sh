#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G moss-block-v2 --wrapped-init --ref refs/moss-wall.png --init refs/moss-init.png --strength 0.68 --seeds 4 --seed 36010 --guidance 6 --prompt "photograph of an old dungeon wall of rough craggy split stones with jagged cracked faces covered in olive green moss and algae, uneven courses, a few stones missing leaving deep dark holes, damp, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, bricks, smooth, plants, leaves, text, perspective, shadow"
echo ALL-DONE
