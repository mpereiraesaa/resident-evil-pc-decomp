#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
P="top-down photograph of a cave floor of jumbled broken flat rock slabs, angular shards tipped at different angles lying over one another, dark hollows between them, yellow-green moss and lichen on the stones, damp, realistic photo texture, evenly lit"
N="cartoon, stylized, illustration, game texture, tiles, paving, grid, bricks, mortar, leaves, plants, text, perspective, shadow"
$G cave-rubble --wrapped-init --ref refs/cave-rubble-olive.png --init refs/cave-rubble-init2.png --strength 0.7 --seeds 4 --seed 30180 --guidance 6 --prompt "$P" --negative "$N"
$G cave-rubble-green --wrapped-init --ref refs/cave-rubble-green.png --init refs/cave-rubble-init2.png --strength 0.7 --seeds 4 --seed 30190 --guidance 6 --prompt "$P, dark green moss" --negative "$N"
echo ALL-DONE
