"""Source-matched, seamless 4K board layouts for ROOM2100/7100.

Uses the library's high-frequency wood grain, then makes staggered individual
planks with widths, end joints, and grey/brown finish read from RC2100,
RC2102, and RC2106. No camera shading is baked into the materials.
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps


ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "assets/room3d-textures"
N = 4096


def boards(name, base, courses, seed, horizontal):
    rng = np.random.default_rng(seed)
    source = np.asarray(Image.open(LIB / "dark-floorboards-warm.png").convert("RGB"), np.uint8)
    if source.shape[:2] != (N, N):
        source = np.asarray(Image.fromarray(source).resize((N, N), Image.Resampling.LANCZOS))
    # A vertical grain source becomes vertical floor boards first. The wall
    # version is transposed at the end so its long grain and joints run level.
    lum = source.mean(axis=2).astype(np.float32)
    grain = np.clip((lum - float(lum.mean())) / max(float(lum.std()), 1.0), -2, 2)
    output = np.empty((N, N, 3), np.uint8)
    width = N // courses
    for course in range(courses):
        left = course * width
        right = N if course == courses - 1 else (course + 1) * width
        offset = int(rng.integers(0, N))
        board_y = offset
        while board_y < offset + N:
            length = int(rng.integers(1380, 2450))
            tone = rng.uniform(0.82, 1.17)
            shift = int(rng.integers(0, N))
            rows = np.arange(board_y, min(board_y + length, offset + N)) % N
            sampled = grain[(rows + shift) % N, left:right]
            lit = np.asarray(base, np.float32) * tone * (1 + 0.20 * sampled[..., None])
            output[rows, left:right] = np.clip(lit, 0, 255).astype(np.uint8)
            output[rows[:7], left:right] = np.clip(np.asarray(base) * 0.19, 0, 255).astype(np.uint8)
            board_y += length
        output[:, left:left + 7] = np.clip(np.asarray(base) * 0.17, 0, 255).astype(np.uint8)
    if horizontal:
        output = output.transpose(1, 0, 2)
    path = LIB / f"{name}.png"
    Image.fromarray(output).save(path, optimize=True)
    print(path)


def attic_door():
    """Rebuild the attic's vertical plank and diagonal-brace door at 2K x 4K.

    RC2100 camera 0 shows a utilitarian stained timber Z-brace door. A full
    library picture gives the return room the same leaf without asking its
    missing Stage7 HD camera art for one.
    """
    w, h = 2048, 4096
    grain = Image.open(LIB / "walnut-figured.png").convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
    base = ImageOps.colorize(ImageOps.grayscale(grain), "#1a0d07", "#986d4a")
    draw = ImageDraw.Draw(base)
    for x in (328, 680, 1030, 1380, 1735):
        draw.rectangle((x - 7, 0, x + 8, h), fill="#26170e")
        draw.line((x + 13, 0, x + 13, h), fill="#735034", width=5)
    # The frame and diagonal battens are separate grain-filled boards with
    # dark lower edges. The Z path matches the camera-0 door silhouette.
    mask = Image.new("L", (w, h))
    m = ImageDraw.Draw(mask)
    m.rectangle((70, 80, 205, h - 80), fill=255)
    m.rectangle((w - 205, 80, w - 70, h - 80), fill=255)
    for y in (80, 1890, h - 230):
        m.rectangle((70, y, w - 70, y + 135), fill=255)
    m.polygon([(160, 285), (280, 225), (w - 160, 1845), (w - 280, 1945)], fill=255)
    m.polygon([(w - 160, 2025), (w - 280, 1930), (160, h - 285), (280, h - 225)], fill=255)
    battens = ImageOps.colorize(ImageOps.grayscale(grain.transpose(Image.Transpose.FLIP_LEFT_RIGHT)), "#21110a", "#b08254")
    base.paste(battens, (0, 0), mask)
    draw = ImageDraw.Draw(base)
    draw.rectangle((70, 80, w - 70, h - 80), outline="#27170d", width=18)
    draw.line((205, 220, w - 205, 2025), fill="#26170e", width=13)
    draw.line((w - 205, 2060, 205, h - 230), fill="#26170e", width=13)
    path = LIB / "codex-attic-door-v1.png"
    base.save(path, optimize=True)
    print(path)


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 1 or sys.argv[1] == "boards":
        boards("codex-attic-floorboards-v1", [86, 61, 43], 11, 2100, False)
        boards("codex-attic-wallboards-v1", [99, 85, 73], 11, 7100, True)
    if len(sys.argv) == 1 or sys.argv[1] == "door":
        attic_door()
