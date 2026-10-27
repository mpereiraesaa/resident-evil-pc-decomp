#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G spotted-carpet --ref refs/r1020-carpet.png --lift 6 --seeds 3 --seed 12400 --guidance 6.5 --prompt "old worn dark olive grey wool carpet, scattered small pale beige round spots and faded flecks, fine pile texture, flat top-down scan, evenly lit" --negative "border, stripes, frame, persian medallion, bright"
$G cobble-mosaic --ref refs/r1020-border.png --lift 6 --seeds 3 --seed 12500 --guidance 6.5 --prompt "small rounded grey and brown cobblestone mosaic set in dark grout, irregular pebbles, floor inlay, flat top-down scan, evenly lit" --negative "large stones, grass, perspective, wall"
echo ALL-DONE
