#!/usr/bin/env python3
"""Leaf cards: photographed leaves arranged into branches, clumps and litter.

    foliage_cards.py SOURCES [--out assets/room3d-textures]

SOURCES holds one folder per set from ambientCG (CC0, https://ambientcg.com),
each the unpacked "1K-JPG" download: Foliage001, Foliage008, LeafSet005, LeafSet014, LeafSet017,
LeafSet022, LeafSet023, LeafSet024, LeafSet030. The pictures are written with
alpha, in the library's format; every one is a sheet of 2 x 2 cards except the
litter, which tiles, and the vines.

    foliage-branch   hanging sprays of long leaves, the stem at the top
    foliage-hedge    dense clumps, no visible stem
    foliage-ivy      ivy trails, the root at the top
    foliage-grass    tufts, rooted at the bottom edge
    foliage-litter   fallen leaves seen from above, sparse
    foliage-vine     four thin trails side by side, repeating downwards
    foliage-strap    fans of long arching leaves, rooted at the bottom edge
    foliage-shrub    leafy stems, rooted at the bottom edge
"""
import argparse
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import texture_library  # noqa: E402

CELL = 1024          # drawn at twice the size a card is stored in


def pieces(folder, smallest=1500):
    """The separate leaves of one set, upright as photographed (RGBA)."""
    from scipy import ndimage
    colour = Image.open(next(folder.glob("*_Color.jpg"))).convert("RGB")
    alpha = Image.open(next(folder.glob("*_Opacity.jpg"))).convert("L").resize(colour.size)
    mask = np.asarray(alpha) > 110
    labels, count = ndimage.label(mask)
    found = []
    for index, box in enumerate(ndimage.find_objects(labels), 1):
        own = labels[box] == index
        if own.sum() < smallest:
            continue
        rgba = np.dstack([np.asarray(colour)[box], np.where(own, np.asarray(alpha)[box], 0)]).astype(np.uint8)
        leaf = Image.fromarray(rgba, "RGBA")
        leaf.thumbnail((CELL, CELL * 9 // 10))
        found.append(leaf)
    if not found:
        raise ValueError(f"no leaves in {folder}")
    return found


def tone(leaf, level, hue=(1.0, 1.0, 1.0), grey=0.0):
    """How `stamp` colours a leaf: its brightness, slightly towards `hue` and
    towards grey. Done there, on the shrunken leaf."""
    return leaf, level, hue, grey


def _toned(leaf, level, hue, grey):
    a = np.asarray(leaf, np.float32).copy()
    luma = a[..., :3] @ np.array([.3, .59, .11], np.float32)
    a[..., :3] = (a[..., :3] * (1 - grey) + luma[..., None] * grey) * level * np.array(hue, np.float32)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")


def stamp(sheet, leaf, at, angle, length, width=1.0):
    """Put a leaf whose stalk is at its bottom on `at`, pointing along `angle`
    (0 = right, 90 = down the picture), `length` long, `width` of its shape."""
    leaf, *colour = leaf
    k = length / leaf.height
    size = (max(2, round(leaf.width * k * width)), max(2, round(length)))
    small = _toned(leaf.resize(size, Image.BILINEAR, reducing_gap=2.0), *colour)
    side = 2 * max(size) + 4
    canvas = Image.new("RGBA", (side, side))
    canvas.paste(small, (side // 2 - size[0] // 2, side // 2 - size[1]))      # stalk on the centre
    canvas = canvas.rotate(-(angle + 90), Image.BICUBIC)
    _over(sheet, canvas, at)


def _over(sheet, canvas, at):
    x, y = round(at[0] - canvas.width / 2), round(at[1] - canvas.height / 2)
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + canvas.width, sheet.width), min(y + canvas.height, sheet.height)
    if x1 > x0 and y1 > y0:
        sheet.alpha_composite(canvas.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))


def twig(sheet, points, width, colour=(46, 38, 26, 255)):
    from PIL import ImageDraw
    draw = ImageDraw.Draw(sheet)
    for i, (a, b) in enumerate(zip(points, points[1:])):
        draw.line([tuple(a), tuple(b)], fill=colour, width=max(2, round(width * (1 - i / len(points)))))


def curve(start, angle, length, bend, steps=16):
    """A twig from `start`, turning `bend` degrees towards straight down."""
    points, here = [np.array(start, float)], math.radians(angle)
    for _ in range(steps):
        here += math.radians(bend) / steps
        points.append(points[-1] + np.array([math.cos(here), math.sin(here)]) * length / steps)
    return points


def branch(rng, leaves):
    """A hanging spray: a main stem and side twigs, long leaves in layers,
    the ones behind darker."""
    sheet = Image.new("RGBA", (CELL, CELL))
    stem = curve((CELL * .5, 14), 90 + rng.uniform(-14, 14), CELL * .74, rng.uniform(-14, 14))
    twigs = [(stem, 11)]
    for i in range(9):
        k = 1 + i * 14 // 9
        sign = 1 if i % 2 else -1
        spread = rng.uniform(48, 74) * (1 - .35 * i / 9)
        reach = CELL * rng.uniform(.30, .40) * (1 - .35 * i / 9)
        twigs.append((curve(stem[k], 90 - sign * spread, reach, sign * spread * rng.uniform(.5, .8)), 6))
    for layer, (level, share) in enumerate(((.38, 1.), (.66, .9), (1., .75))):
        if layer == 1:
            for points, width in twigs:
                twig(sheet, points, width)
        order = [(p, i) for p in range(len(twigs)) for i in range(2, 17)]
        rng.shuffle(order)
        for p, i in order:
            if rng.random() > share * .74:
                continue
            points = twigs[p][0]
            along = points[i] - points[i - 1]
            angle = math.degrees(math.atan2(along[1], along[0]))
            angle += rng.choice([-1, 1]) * rng.uniform(16, 52)
            angle += (90 - angle) * .28                                       # leaves hang
            leaf = leaves[rng.integers(len(leaves))]
            shade = level * rng.uniform(.8, 1.12)
            stamp(sheet, tone(leaf, shade, (rng.uniform(.88, 1.06), 1, rng.uniform(.8, 1)), .12), points[i], angle,
                  CELL * rng.uniform(.13, .2), rng.uniform(.42, .62))
    return sheet


def clump(rng, leaves):
    """A dense tuft of small leaves with a ragged edge, for hedges."""
    sheet = Image.new("RGBA", (CELL, CELL))
    for level, count, reach in ((.3, 150, .34), (.55, 150, .34), (.8, 120, .32), (1., 80, .28)):
        for _ in range(count):
            a, r = rng.uniform(0, 2 * math.pi), math.sqrt(rng.random()) * reach * CELL
            r *= 1 + .16 * math.sin(3 * a + 1) + .1 * math.sin(7 * a)
            at = (CELL * .5 + r * math.cos(a), CELL * .5 + r * math.sin(a))
            angle = math.degrees(a) * .5 + 45 + rng.uniform(-70, 70)
            stamp(sheet, tone(leaves[rng.integers(len(leaves))], level * rng.uniform(.75, 1.1),
                              (rng.uniform(.85, 1.08), 1, .9), .15), at, angle, CELL * rng.uniform(.07, .115),
                  rng.uniform(.6, .95))
    return sheet


def ivy(rng, leaves):
    sheet = Image.new("RGBA", (CELL, CELL))
    trails = []
    for i in range(5):
        x = CELL * (.2 + .15 * i) + rng.uniform(-30, 30)
        trails.append(curve((x, 6), 90 + rng.uniform(-22, 22), CELL * rng.uniform(.55, .88), rng.uniform(-24, 24)))
    for level, share in ((.4, .9), (.72, .8), (1., .6)):
        for points in trails:
            twig(sheet, points, 6)
            for i in range(1, 17):
                for _ in range(2):
                    if rng.random() > share:
                        continue
                    at = points[i] + rng.uniform(-46, 46, 2)
                    stamp(sheet, tone(leaves[rng.integers(len(leaves))], level * rng.uniform(.7, 1.), (.92, 1, .85), .1),
                          at, 90 + rng.uniform(-60, 60), CELL * rng.uniform(.06, .12) * (1.15 - .03 * i))
    return sheet


def tuft(rng, blades):
    """Grass from the bottom edge, the outer blades leaning out."""
    sheet = Image.new("RGBA", (CELL, CELL))
    for level, count in ((.42, 34), (.7, 30), (1., 22)):
        for _ in range(count):
            u = rng.uniform(-1, 1)
            at = (CELL * (.5 + .22 * u), CELL - 2)
            blade = blades[rng.integers(len(blades))]
            dry = rng.random() < .16
            stamp(sheet, tone(blade, level * rng.uniform(.8, 1.1), (1.5, 1.12, .8) if dry else (1., 1, .8), .2),
                  at, -90 + 30 * u + rng.uniform(-13, 13), CELL * rng.uniform(.42, .86) * (1 - .28 * abs(u)), 1.1)
    return sheet


def vines(rng, leaves):
    """Four thin trails side by side with their leaves apart, each wrapping
    from the bottom to the top, for walls that show between them."""
    sheet = Image.new("RGBA", (2 * CELL, 2 * CELL))
    side, column = 2 * CELL, CELL // 2
    for c in range(4):
        ways = rng.uniform(0, 6.3, 3)

        def x_of(y, c=c, ways=ways):
            t = y / side * 2 * math.pi
            return (c + .5) * column + column * (.1 * math.sin(t + ways[0]) + .06 * math.sin(2 * t + ways[1]))
        for level, every, reach in ((.45, 47, 58), (.75, 43, 50), (1., 52, 40)):
            if level == .75:
                line = [np.array([x_of(y), y]) for y in range(0, side + 1, 16)]
                for a, b in zip(line, line[1:]):
                    twig(sheet, [a, b], 9)
            for i, y in enumerate(np.arange(0, side, every)):
                angle = (90 + (62 if i % 2 else -62)) + rng.uniform(-34, 34)
                at = (x_of(y) + rng.uniform(-reach, reach) * .4, y)
                leaf = tone(leaves[rng.integers(len(leaves))], level * rng.uniform(.75, 1.1), (rng.uniform(.85, 1.05), 1, .9), .1)
                length = CELL * rng.uniform(.10, .155)
                for dy in (-side, 0, side):
                    if -300 < y + dy < side + 300:
                        stamp(sheet, leaf, (at[0], y + dy), angle, length, rng.uniform(.55, .7) if dy == 0 else .62)
    return sheet


def strap(rng, blades):
    """A fan of long arching leaves from the bottom edge, for potted plants."""
    sheet = Image.new("RGBA", (CELL, CELL))
    for level, count in ((.45, 9), (.72, 8), (1., 7)):
        for i in range(count):
            u = (i + rng.uniform(.1, .9)) / count * 2 - 1
            shade = tone(blades[rng.integers(len(blades))], level * rng.uniform(.8, 1.1), (.95, 1, .8), .12)
            stamp(sheet, shade, (CELL * (.5 + .05 * u), CELL - 4), -90 + 58 * u + rng.uniform(-6, 6),
                  CELL * rng.uniform(.62, .93) * (1 - .3 * abs(u)), rng.uniform(1.15, 1.6))
    return sheet


def shrub(rng, leaves):
    """Leafy stems growing up from the bottom edge, for beds."""
    sheet = Image.new("RGBA", (CELL, CELL))
    stems = []
    for i in range(7):
        u = i / 3 - 1
        stems.append(curve((CELL * (.5 + .1 * u), CELL - 2), -90 + 34 * u + rng.uniform(-6, 6),
                           CELL * rng.uniform(.6, .8) * (1 - .22 * abs(u)), rng.uniform(4, 26) * u))
    for level, share in ((.4, .95), (.7, .85), (1., .65)):
        for points in stems:
            twig(sheet, points, 9)
            for i in range(2, 17):
                for sign in (-1, 1):
                    if rng.random() > share:
                        continue
                    along = points[i] - points[i - 1]
                    angle = math.degrees(math.atan2(along[1], along[0])) + sign * rng.uniform(28, 74)
                    leaf = tone(leaves[rng.integers(len(leaves))], level * rng.uniform(.75, 1.1), (.92, 1, .85), .1)
                    stamp(sheet, leaf, points[i], angle, CELL * rng.uniform(.12, .19), rng.uniform(.6, .85))
    return sheet


def litter(rng, leaves):
    """Fallen leaves on nothing, wrapping at the edges."""
    side = 2 * CELL
    big = Image.new("RGBA", (side, side))
    for _ in range(330):
        leaf = tone(leaves[rng.integers(len(leaves))], rng.uniform(.4, 1.), (1, .95, .85), .25)
        x, y = rng.uniform(0, side, 2)
        angle, length = rng.uniform(0, 360), side * rng.uniform(.03, .06)
        for dx in (-side, 0, side):
            for dy in (-side, 0, side):
                if -200 < x + dx < side + 200 and -200 < y + dy < side + 200:
                    stamp(big, leaf, (x + dx, y + dy), angle, length)
    return big


def bleed(image):
    """Give clear pixels the colour of the nearest leaf, so filtering and the
    small mips have no dark rim."""
    from scipy import ndimage
    a = np.asarray(image).copy()
    solid = a[..., 3] > 127
    nearest = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    a[..., :3] = a[..., :3][nearest[0], nearest[1]]
    return Image.fromarray(a, "RGBA")


# Fresh leaves in daylight are far greener than anything the game shows: how
# grey each sheet is made, and its tint.
GRADES = {
    "foliage-branch": (.38, (.92, 1., .84)),
    "foliage-hedge": (.42, (.88, 1., .86)),
    "foliage-ivy": (.12, (.72, .92, .66)),
    "foliage-grass": (.35, (1., .98, .8)),
    "foliage-litter": (.3, (.95, .9, .8)),
    "foliage-vine": (.58, (.86, .95, .76)),
    "foliage-strap": (.3, (.92, 1., .8)),
    "foliage-shrub": (.4, (.88, 1., .84)),
}


def grade(image, grey, tint):
    a = np.asarray(image, np.float32).copy()
    luma = (a[..., :3] @ np.array([.3, .59, .11], np.float32))[..., None]
    a[..., :3] = np.clip((a[..., :3] * (1 - grey) + luma * grey) * np.array(tint, np.float32), 0, 255)
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def sheet_of(cards):
    big = Image.new("RGBA", (2 * CELL, 2 * CELL))
    for i, card in enumerate(cards):
        big.paste(card, (i % 2 * CELL, i // 2 * CELL))
    return big


def finish(image, side=1024):
    """Bleed first and shrink premultiplied, so edges keep the leaf's colour."""
    a = np.asarray(image, np.float32)
    alpha = a[..., 3:] / 255
    small = [Image.fromarray(plane).resize((side, side), Image.LANCZOS)
             for plane in np.moveaxis(np.dstack([a[..., :3] * alpha, a[..., 3]]), 2, 0)]
    out = np.dstack([np.asarray(p) for p in small])
    out[..., :3] /= np.maximum(out[..., 3:] / 255, 1e-3)
    return bleed(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA"))


PICTURES = ("foliage-branch", "foliage-hedge", "foliage-ivy", "foliage-grass", "foliage-litter",
            "foliage-vine", "foliage-strap", "foliage-shrub")


def make(name, s, out):
    r = np.random.default_rng(3050)
    if name == "foliage-branch":
        leaves = pieces(s / "LeafSet022") + pieces(s / "LeafSet014")
        image = sheet_of([branch(r, leaves) for _ in range(4)])
    elif name == "foliage-hedge":
        leaves = pieces(s / "LeafSet024") + pieces(s / "LeafSet014")
        image = sheet_of([clump(r, leaves) for _ in range(4)])
    elif name == "foliage-ivy":
        leaves = pieces(s / "LeafSet017")
        image = sheet_of([ivy(r, leaves) for _ in range(4)])
    elif name == "foliage-grass":
        blades = pieces(s / "Foliage001")
        image = sheet_of([tuft(r, blades) for _ in range(4)])
    elif name == "foliage-vine":
        image = vines(r, pieces(s / "LeafSet023") + pieces(s / "LeafSet024"))
    elif name == "foliage-strap":
        straps = [leaf.rotate(90, expand=True) for leaf in pieces(s / "Foliage008")]      # photographed lying, pale foot left
        image = sheet_of([strap(r, straps) for _ in range(4)])
    elif name == "foliage-shrub":
        leaves = pieces(s / "LeafSet022") + pieces(s / "LeafSet005")[1:]
        image = sheet_of([shrub(r, leaves) for _ in range(4)])
    else:
        image = litter(r, [leaf.rotate(90, expand=True) for leaf in pieces(s / "LeafSet030")])
    image = grade(finish(image), *GRADES[name])
    path = texture_library.save(image, name, out)
    cover = (np.asarray(image)[..., 3] > 127).mean()
    return f"{path.name}: {image.size[0]} px, {cover:.0%} covered, {path.stat().st_size // 1024} KB"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sources", type=Path)
    parser.add_argument("--only", nargs="*", default=PICTURES, choices=PICTURES)
    parser.add_argument("--out", type=Path, default=texture_library.texture_library())
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(3) as pool:
        for line in pool.map(make, args.only, [args.sources] * len(args.only), [args.out] * len(args.only)):
            print(line)


if __name__ == "__main__":
    main()
