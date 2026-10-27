#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G cave-rock-v2 --wrapped-init --ref refs/cave-rock.png --init refs/cave-init.png --strength 0.55 --seeds 4 --seed 37020 --guidance 6 --prompt "photograph of a rough underground cave wall of big craggy fractured rock blocks with sharp edges and deep cracks, patches of yellow-green moss and algae, damp, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, bricks, mortar, smooth, plants, leaves, text, perspective, shadow"
$G cave-floor-v2 --wrapped-init --ref refs/cave-floor.png --init refs/cave-floor-init.png --strength 0.55 --seeds 4 --seed 37030 --guidance 6 --prompt "top-down photograph of a rough cave floor of broken flat rock slabs and rubble with yellow-green moss in the cracks, damp, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, grid, leaves, text, perspective, shadow"
echo ALL-DONE
