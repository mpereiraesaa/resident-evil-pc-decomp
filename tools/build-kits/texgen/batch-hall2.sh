#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G hall-plaster --ref refs/hall-plaster.png --lift 6 --seeds 3 --seed 6200 --guidance 6 --prompt "aged cream lime plaster wall, soft cloudy mottling, faint hand trowel strokes, fine hairline texture, old European mansion wall, macro photograph"
$G hall-rug-gallery --ref refs/hall-rug-gallery.png --seeds 3 --seed 6400 --guidance 7 --prompt "antique Persian Tabriz carpet pattern, repeating cream and gold floral rosettes and palmettes on a deep red field, fine knotted wool, flat top-down scan of the rug"
$G velvet-red --ref refs/velvet-red.png --seeds 3 --seed 6500 --guidance 7 --prompt "plain deep crimson velvet fabric swatch, soft plush pile, subtle sheen, flat top-down textile scan, uniform"
$G hall-marble-white --ref refs/hall-marble-column.png --lift 22 --seeds 3 --seed 6300 --guidance 5 --prompt "polished white statuary marble, bright white stone, very faint soft grey veins drifting, misty pale clouds, macro photograph"
echo ALL-DONE
