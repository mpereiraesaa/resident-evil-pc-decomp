#!/usr/bin/env python3
"""Every door of a reading, rectified from the art with a wide margin and
world coordinates ticked, to fit each door's `span` and `top` to its leaf.

    room3d_door_probe.py room3d/readings/ROOM1060.toml --out build/qa/doors-1060

For each door leaf (`door_art` must be on in the reading) it writes
doorart.N.png: the art around the door (40% wider each side, 35% taller),
without occlusion, so what stands in front of the door shows too. Magenta
ticks along the top give the coordinate along the wall, cyan ticks the
height; the yellow box is the door as the reading has it. Fit `span` and
`top` to the LEAF's inner edges: the built architrave goes round the leaf,
so a span taken at the painted casing's outer edge paints casing and wall
onto the door (docs/ROOM3D_HANDOFF.md, doors).
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import room3d_door_art as A  # noqa: E402
import room3d_reading as R  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def probe(reading_path, rdt, out, margin=0.4, scale_v=1.35, width=768, height=512):
    out.mkdir(parents=True, exist_ok=True)
    builder = R.Builder(R.load_reading(reading_path), rdt)
    builder.build()
    source = R.ArtSource(builder, rdt)
    written = []
    for leaf in builder.door_leaves:
        if not leaf["material"].startswith("doorart"):
            continue
        wide = dict(leaf)
        m = margin * leaf["lu"]
        origin = np.array(leaf["origin"], float) - np.array(leaf["eu"], float) * m
        wide.update(origin=tuple(origin), lu=leaf["lu"] + 2 * m, lv=leaf["lv"] * scale_v, mirror=False,
                    double=False, leaf_crop=None)
        cameras = source.cameras(leaf.get("art_room"), leaf.get("art_dy", 0))
        art = {i: source.image(leaf.get("art_room"), i) for i in cameras}
        colour, _, share = A.rectify(wide, cameras, art, np.zeros((0, 3, 3)))
        image = Image.fromarray(np.clip(colour, 0, 255).astype(np.uint8)).resize((width, height))
        draw = ImageDraw.Draw(image)
        along = 0 if leaf["eu"][0] else 2
        for k in range(11):
            u = k / 10
            x = int(u * width)
            w = origin + np.array(leaf["eu"], float) * u * wide["lu"]
            draw.line([(x, 0), (x, 12)], fill=(255, 0, 255), width=2)
            draw.text((x + 2, 14), f"{int(w[along])}", fill=(255, 0, 255))
        for k in range(8):
            v = k / 7
            y = int((1 - v) * height)
            draw.line([(0, y), (12, y)], fill=(0, 255, 255), width=2)
            draw.text((14, y - 12), f"{int(leaf['origin'][1] - v * wide['lv'])}", fill=(0, 255, 255))
        x0, x1 = int(m / wide["lu"] * width), int((m + leaf["lu"]) / wide["lu"] * width)
        draw.rectangle([x0, int((1 - leaf["lv"] / wide["lv"]) * height), x1, height - 1], outline=(255, 255, 0), width=2)
        path = out / f"{leaf['material']}.png"
        image.save(path)
        written.append(path)
        print(f"{leaf['material']}: wall along {'x' if along == 0 else 'z'}, art room {leaf.get('art_room') or builder.reading['room']}, "
              f"seen {share:.0%} -> {path}")
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reading", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--assets", type=Path, default=ROOT.parents[2] / "assets")
    args = parser.parse_args()
    room = args.reading.stem
    rdt = args.assets / "USA" / f"Stage{room[4]}" / f"{room}.RDT"
    probe(args.reading, rdt, args.out)


if __name__ == "__main__":
    main()
