#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G peeling-plaster-rust --ref refs/r20b0-chimney.png --lift 4 --seeds 4 --seed 20300 --guidance 7 --prompt "old cream yellow plaster wall with large patches of peeled paint exposing rust brown damp stained plaster underneath, irregular flaking edges, water stains, decaying abandoned mansion, flat scan, evenly lit" --negative "bricks, tiles, text, frame, perspective, green, blue, grey"
echo ALL-DONE
