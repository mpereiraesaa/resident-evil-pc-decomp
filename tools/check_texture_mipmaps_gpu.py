#!/usr/bin/env python3
"""Check complete hardware mip chains on a real GL driver, including odd/tall room images.

Requires the developer's moderngl/numpy environment; does not start the game.
"""
import argparse
import json
from pathlib import Path
import moderngl
import numpy as np


def check(output):
    ctx = moderngl.create_standalone_context(backend='egl')
    results = []
    for w, h in [(4, 4), (16, 16), (128, 128), (3, 5), (1, 17), (2048, 2662), (2048, 4267)]:
        image = np.empty((h, w, 4), np.uint8)
        image[:, :, 0] = np.linspace(0, 255, w).round().astype(np.uint8)[None, :] if w > 1 else 127
        image[:, :, 1] = np.linspace(0, 255, h).round().astype(np.uint8)[:, None]
        image[:, :, 2] = 91; image[:, :, 3] = 202
        texture = ctx.texture((w, h), 4, image.tobytes())
        count = max(w, h).bit_length()
        texture.build_mipmaps(base=0, max_level=count - 1)
        assert texture.read(level=0) == image.tobytes()
        a, b = w, h
        for level in range(1, count):
            a, b = max(1, a // 2), max(1, b // 2)
            mip = np.frombuffer(texture.read(level=level), np.uint8).reshape(b, a, 4)
            # Uniform channels and transparency must survive every level.
            assert np.abs(mip[:, :, 2].astype(int) - 91).max() <= 1
            assert np.abs(mip[:, :, 3].astype(int) - 202).max() <= 1
        last = np.frombuffer(texture.read(level=count - 1), np.uint8)
        if w == h and not (w & (w - 1)):
            assert abs(int(last[0]) - 127.5) <= 3 and abs(int(last[1]) - 127.5) <= 3
        else:
            assert 0 < int(last[0]) < 255 and 0 < int(last[1]) < 255
        results.append(dict(width=w, height=h, levels=count, final_rgba=last.tolist(), complete=True))
        texture.release()
    record = dict(renderer=ctx.info['GL_RENDERER'], cases=results,
                  scope='Real-driver arbitrary-dimension mip completeness, unchanged base pixels, stable color/alpha and gradient averages. Odd-dimension GPU filtering need not match the legacy edge-discarding CPU box filter.')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    check(p.parse_args().out)
