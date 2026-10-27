#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G watergate-paving --ref refs/watergate-paving.png --lift 16 --seeds 3 --seed 31000 --guidance 6.5 --prompt "crazy paving garden path seen from directly above, irregular flat slabs of pale grey limestone of mixed sizes, some large rounded slabs, dark soil and moss filled joints, patches of green moss, weathered damp stone, flat scan, evenly lit" --negative "bricks, regular grid, rectangles, cobbles, round pebbles, grass lawn, text, perspective, shadows, red, orange"
$G watergate-rubble --ref refs/watergate-rubble.png --lift 18 --seeds 3 --seed 31100 --guidance 6.5 --prompt "old dry stone retaining wall of a canal basin, rounded and roughly squared dark grey granite rubble stones of mixed size in irregular courses, deep dark joints, damp wet surface with faint highlights, flat orthographic scan, evenly lit" --negative "bricks, mortar grid, regular rectangles, plants, ivy, moss heavy, text, perspective, red, sand"
$G watergate-coping --ref refs/watergate-coping.png --lift 18 --seeds 3 --seed 31200 --guidance 6.5 --prompt "dressed granite ashlar blocks, large rectangular grey stone blocks with rough pitted chiselled faces and worn arrises, thin dark joints, coursed masonry, damp weathered, flat orthographic scan, evenly lit" --negative "bricks, small stones, rounded rubble, plants, text, perspective, red, smooth polished"
$G watergate-wood --ref refs/watergate-wood.png --lift 14 --seeds 3 --seed 31300 --guidance 6.5 --prompt "weathered grey timber plank, old silvered oak wood grain running lengthwise, fine cracks and checks, faint lichen, unpainted outdoor fence wood, close-up flat orthographic scan, evenly lit" --negative "paint, varnish, knots heavy, nails, red, orange, text, perspective, plywood"
echo ALL-DONE
