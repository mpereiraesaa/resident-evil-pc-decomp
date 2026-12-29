"""Blend ROOM1120 source-art decay with the existing 4K mansion plaster grain.

The stain input was generated from the original RC1120 wall as a material
reference. It supplies broad decay shapes; servant-plaster-mottled supplies
the 4096-square fine grain, so the finished library tile does not upscale a
small camera crop into the modern room.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def make_periodic(stain):
    a = np.asarray(stain, np.float32).copy()
    h, w = a.shape[:2]
    edge = min(h, w) // 8
    for i in range(edge):
        t = (i / edge) ** 2 * (3 - 2 * i / edge)
        opposite = (a[:, i].copy() + a[:, w - i - 1].copy()) * .5
        a[:, i] = opposite * (1 - t) + a[:, i] * t
        a[:, w - i - 1] = opposite * (1 - t) + a[:, w - i - 1] * t
    for i in range(edge):
        t = (i / edge) ** 2 * (3 - 2 * i / edge)
        opposite = (a[i].copy() + a[h - i - 1].copy()) * .5
        a[i] = opposite * (1 - t) + a[i] * t
        a[h - i - 1] = opposite * (1 - t) + a[h - i - 1] * t
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: wardrobe1120_material.py STAIN.png BASE.png OUT.png")
    stain_path, base_path, out_path = map(Path, sys.argv[1:])
    stain = make_periodic(Image.open(stain_path).convert("RGB"))
    base = Image.open(base_path).convert("RGB")
    assert base.size == (4096, 4096)
    stain = stain.resize(base.size, Image.Resampling.LANCZOS)
    b = np.asarray(base, np.float32)
    s = np.asarray(stain, np.float32)
    lum = s.mean(axis=2)
    median = float(np.median(lum))
    ratio = np.clip(lum / median, .48, 1.20)
    ratio /= float(ratio.mean())
    # Preserve the base's fine grain. The source-derived stain is a broad
    # albedo multiplier, not a baked light or a flat colour replacement.
    out = b * ratio[:, :, None]
    out[:, :, 2] *= .94
    out = np.clip(out, 0, 255).astype(np.uint8)
    Image.fromarray(out, "RGB").save(out_path)
    print(out_path, Image.open(out_path).size, "stain median", round(median, 2))


if __name__ == "__main__":
    main()
