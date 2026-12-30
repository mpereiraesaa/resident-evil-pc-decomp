#!/usr/bin/env python3
"""Build the covered steel drum in ROOM1180 from the RC1181 silhouette.

The lower steel pail and the loosely gathered canvas cover are separate closed
solids.  The room reading scales the asset to the measured collision circle.
Output is a private room3d-models NPZ; this source script is reproducible.
"""

import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image


def build():
    vertices = []
    faces = []
    groups = []
    material_names = ("steel", "canvas", "mouth")

    def vertex(point):
        vertices.append(point)
        return len(vertices) - 1

    def triangle(a, b, c, material):
        faces.append((a, b, c))
        groups.append(material_names.index(material))

    def loft(rings, material, bottom_material=None, top_material=None):
        count = 64
        indices = []
        for y, radius, fold in rings:
            row = []
            for index in range(count):
                angle = 2 * math.pi * index / count
                wrinkle = fold * (0.58 * math.sin(5 * angle + y / 230) +
                                  0.28 * math.sin(9 * angle - y / 170))
                r = radius + wrinkle
                row.append(vertex((r * math.cos(angle), y, r * math.sin(angle))))
            indices.append(row)
        for lower, upper in zip(indices, indices[1:]):
            for index in range(count):
                nxt = (index + 1) % count
                triangle(lower[index], upper[index], lower[nxt], material)
                triangle(lower[nxt], upper[index], upper[nxt], material)
        bottom = vertex((0, rings[0][0], 0))
        top = vertex((0, rings[-1][0] - (36 if top_material == "mouth" else 0), 0))
        for index in range(count):
            nxt = (index + 1) % count
            triangle(bottom, indices[0][index], indices[0][nxt], bottom_material or material)
            triangle(top, indices[-1][nxt], indices[-1][index], top_material or material)

    # The round metal base remains visible below the cloth, as in RC1181.
    loft(((0, 415, 0), (45, 428, 0), (645, 431, 0), (720, 420, 0)), "steel")
    # The hanging cover has a soft belly, slack lower hem and uneven top edge.
    loft(((555, 438, 18), (600, 456, 24), (650, 474, 34),
          (740, 489, 38), (850, 493, 42), (960, 486, 45),
          (1070, 479, 48), (1170, 472, 46), (1260, 466, 40),
          (1330, 460, 38), (1395, 449, 36), (1430, 430, 25),
          (1450, 408, 23)), "canvas", top_material="mouth")

    return (
        np.asarray(vertices, dtype=np.float32),
        np.asarray(faces, dtype=np.int32),
        np.asarray(groups, dtype=np.int16),
        np.asarray(material_names),
    )


def canvas_texture(source, output):
    """Retain the library weave's large-scale variation and add 4K threads."""
    base = Image.open(source).convert("RGB").resize((4096, 4096), Image.Resampling.LANCZOS)
    pixels = np.asarray(base, dtype=np.float32).copy()
    coordinates = np.arange(4096, dtype=np.float32)
    warp = 3.2 * np.sin(coordinates * (2 * math.pi / 9.0))
    weft = 2.5 * np.sin(coordinates * (2 * math.pi / 11.0) + 0.7)
    thread = warp[None, :] + weft[:, None]
    rng = np.random.default_rng(1180)
    grain = rng.normal(0, 1.2, (4096, 4096)).astype(np.float32)
    tint = (0.88, 0.83, 0.67)
    for channel, scale in enumerate(tint):
        pixels[:, :, channel] = np.clip(pixels[:, :, channel] * scale + thread + grain, 0, 255)
    output.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels.astype(np.uint8), "RGB").save(output, optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("assets/room3d-models/room1180-covered-drum-v1.npz"))
    parser.add_argument("--canvas-source", type=Path,
                        default=Path("assets/room3d-textures/codex-canvas-backing-v1.webp"))
    parser.add_argument("--texture-out", type=Path,
                        default=Path("assets/room3d-textures/room1180-sack-canvas-v1.png"))
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    vertices, faces, groups, group_names = build()
    np.savez_compressed(args.out, vertices=vertices, faces=faces,
                        groups=groups, group_names=group_names)
    print(f"{args.out}: {len(vertices)} vertices, {len(faces)} faces")
    canvas_texture(args.canvas_source, args.texture_out)
    print(f"{args.texture_out}: 4096x4096 painted canvas")


if __name__ == "__main__":
    main()
