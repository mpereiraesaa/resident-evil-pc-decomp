#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G courtyard-flagstone --ref refs/courtyard-flagstone.png --lift 18 --seeds 3 --seed 30000 --guidance 6.5 --prompt "crazy paving garden path seen from directly above, large irregular flat slabs of dark grey slate stone, angular polygon shapes of varied size, wide dark recessed mortar joints, slightly rough weathered stone surface, flat scan, evenly lit" --negative "grass, moss, bricks, regular grid, rectangles, cobbles, round pebbles, text, perspective, shadows"
$G courtyard-brick --ref refs/courtyard-brick.png --lift 20 --seeds 3 --seed 30100 --guidance 6.5 --prompt "old garden wall of small grey stone bricks, running bond, weathered greyish green bricks with rounded worn edges, thin dark mortar joints, faint moss and damp stains, flat orthographic scan, evenly lit" --negative "red brick, orange, white paint, graffiti, ivy, plants, text, perspective, window"
$G courtyard-render --ref refs/courtyard-render.png --lift 10 --seeds 3 --seed 30200 --guidance 6.5 --prompt "pale grey concrete render wall, smooth cement plaster with large soft dark grey-green damp stains and mildew blotches, faint hairline cracks, old building exterior, flat orthographic scan, evenly lit" --negative "bricks, tiles, joints, windows, text, graffiti, perspective, blue"
echo ALL-DONE
