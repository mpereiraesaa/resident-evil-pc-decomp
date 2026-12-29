#!/usr/bin/env python3
"""The dining room's chimney breast and fireplace crest, sculpted to scale.

    python tools/sculpt_crest.py --out assets/room3d-models \\
        --textures assets/room3d-textures

One asset unit is one game unit, Y up from the mantel (game y -1640), X from
the emblem's centre (z 8200), +Z out from the west wall (x 2100). The game
draws the emblem itself (items 0x1f/0x20 of ROOM1050) at x 2320-2404, so the
breast's face stands at 2400 with a niche of the emblem's outline cut into
it: the emblem fills the niche, and taking it shows the niche's wooden back.
Everything else is measured on RC1053, whose camera agrees with the emblem's
place; RC1056 supplies the shield's picture.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_sculpt import Sculpt, catmull_rom, plate, prism, tube  # noqa: E402

ART = Path(__file__).resolve().parents[1] / "assets/hd-backgrounds"
NAME = "sculpt-dining-crest-v2"
FACE = 300                  # the breast's face, 2400 - 2100
HALF_WIDTH, TOP = 1310, 4010      # the panel between the posts, up to the gallery
# The emblem's outline from the RDT model (z, y about its centre), right half.
EMBLEM = [(0, 366), (117, 323), (201, 249), (262, 163), (262, -266)]
EMBLEM_Y, FOOT_Y, EMBLEM_BACK = -2600, -1640, 220
CLEARANCE = 14


def niche(margin):
    """The emblem's outline grown by `margin`, right half, foot to top."""
    half = [(x * (1 + margin / 262), FOOT_Y - EMBLEM_Y - y * (1 + margin / 366)) for x, y in EMBLEM[:-1]]
    x, y = EMBLEM[-1]
    return half + [(x + margin, FOOT_Y - EMBLEM_Y - y + margin)]


def breast(s):
    """Two halves meeting on the centre line, so the niche is a notch in each."""
    hole = niche(CLEARANCE)
    outline = [(0, 0), (HALF_WIDTH, 0), (HALF_WIDTH, TOP), (0, TOP), (0, hole[-1][1])] + hole[::-1]
    for side in (-1, 1):
        s.add(*prism([(side * x, y) for x, y in outline], (0, 0, 0), (1, 0, 0), (0, 1, 0), FACE, centred=False),
              "wall", f"breast{side}")
    back = niche(CLEARANCE + 12)
    outline = back + [(-x, y) for x, y in back[:0:-1]]
    s.add(*prism(outline, (0, 0, EMBLEM_BACK - 20), (1, 0, 0), (0, 1, 0), 12, centred=False), "small", "niche-back")


# The shield's edges by column: u = -1 .. 1 across.
SHIELD_U = [-1, -0.92, -0.86, -0.7, -0.53, -0.35, -0.18, 0, 0.18, 0.35, 0.53, 0.7, 0.86, 0.92, 1]
SHIELD_V = [0, 0.04, 0.08, 0.25, 0.42, 0.59, 0.76, 0.92, 0.96, 1]


def shield_foot(u):
    return np.interp(abs(u), [0, 0.25, 0.53, 0.8, 1], [1555, 1640, 1782, 1960, 2108])


def shield_head(u):
    return np.interp(abs(u), [0, 1], [2905, 3001])


def shield(s):
    """A ridged plate with a raised border; `face_uv` maps RC1056's picture."""
    grid = np.zeros((len(SHIELD_U), len(SHIELD_V), 3))
    for i, u in enumerate(SHIELD_U):
        for j, v in enumerate(SHIELD_V):
            border = abs(u) > 0.9 or not 0.05 < v < 0.95
            grid[i, j] = (450 * u, shield_foot(u) + (shield_head(u) - shield_foot(u)) * v,
                          FACE + 62 + 60 * (1 - abs(u)) + (12 if border else 0))
    s.add(*plate(grid, 30), "shield", "shield")


def shield_uv(vertices):
    u = vertices[:, 0] / 450
    foot, head = shield_foot(u), shield_head(u)
    return np.column_stack([(u + 1) / 2, np.clip((vertices[:, 1] - foot) / (head - foot), 0, 1)])


def shield_picture(size=(512, 768)):
    """RC1056's shield straightened: each column runs head to foot."""
    art = np.asarray(Image.open(ART / "Stage1/RC1056.webp").convert("RGB"), np.float32)
    # Its outline in that picture (1280 x 960), a little inside the edge.
    across = np.linspace(0, 1, size[0])
    x = np.interp(across, [0, 0.5, 1], [486, 632, 766])
    head = np.interp(across, [0, 0.5, 1], [32, 56, 30])
    foot_x = np.interp(across, [0, 0.5, 1], [508, 634, 748])
    foot = np.interp(across, [0, 0.1, 0.235, 0.375, 0.5, 0.625, 0.765, 0.9, 1],
                     [294, 322, 356, 390, 409, 386, 350, 312, 284])
    down = np.linspace(0, 1, size[1])[:, None]
    px, py = x + (foot_x - x) * down, head + (foot - head) * down
    ix, iy = px.astype(int), py.astype(int)
    fx, fy = (px - ix)[..., None], (py - iy)[..., None]
    out = ((art[iy, ix] * (1 - fx) + art[iy, ix + 1] * fx) * (1 - fy) +
           (art[iy + 1, ix] * (1 - fx) + art[iy + 1, ix + 1] * fx) * fy)
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))


def sword(s, side):
    """Hilt low on one side, point high on the other, crossing behind the shield."""
    hilt = np.array([side * 640.0, 1390.0, 0.0])
    point = np.array([-side * 800.0, 2920.0, 0.0])
    length = np.linalg.norm(point - hilt)
    d = (point - hilt) / length
    across = np.array([-d[1], d[0], 0.0]) * side
    z = np.array([0, 0, FACE + (14 if side < 0 else 30)])      # one passes over the other
    blade = [(-26, 420), (26, 420), (18, length - 110), (0, length), (-18, length - 110)]
    s.add(*prism(blade, hilt + z, across, d, 12), "steel", f"blade{side}")
    s.add(*tube(np.array([hilt + d * 430 + z, hilt + d * (length - 150) + z]), [9, 6], 5), "steel", f"fuller{side}")
    s.add(*prism([(-34, 0), (34, 0), (28, 420), (-28, 420)], hilt + z, across, d, 40), "wood", f"grip{side}")
    guard = [(-190, 385), (190, 385), (190, 445), (-190, 445)]
    s.add(*prism(guard, hilt + z, across, d, 52), "wood", f"guard{side}")
    collar = [(-66, length - 520), (66, length - 520), (58, length - 486), (-58, length - 486)]
    s.add(*prism(collar, hilt + z, across, d, 30), "steel", f"collar{side}")


# Centre lines of the scrollwork's left half in RC1053, as pixels of the
# picture (x from the crest's centre line, y down), traced at four times size.
SCROLLS = {
    "side": ([(-190, 1020), (-196, 996), (-178, 984), (-156, 1000), (-148, 1034), (-160, 1072), (-172, 1108),
              (-160, 1134), (-142, 1152), (-144, 1176), (-164, 1176), (-164, 1160)], 10),
    "head": ([(-104, 908), (-92, 922), (-110, 926), (-128, 914), (-122, 894), (-98, 890), (-84, 904)], 9),
    "sweep": ([(-126, 918), (-104, 942), (-74, 950), (-46, 940), (-24, 924), (0, 936)], 10),
    "crescent": ([(-24, 922), (-40, 918), (-50, 904)], 7),
    "foot": ([(-120, 1226), (-138, 1230), (-136, 1208), (-114, 1200), (-94, 1216), (-86, 1246), (-62, 1268),
              (-30, 1280), (-10, 1302), (-22, 1326), (-42, 1322), (-36, 1306)], 9),
}


def scrollwork(s):
    """Pale plaster C- and S-scrolls round the niche, in six pieces."""
    for name, (points, width) in SCROLLS.items():
        for side in (-1, 1):
            pts = [(-side * x * 2.3, 1240 - (y - 968) * 2.58) for x, y in points]
            line = catmull_rom(pts, 5 * len(pts))
            path = np.column_stack([line, np.full(len(line), FACE + 6.0)])
            along = np.linspace(0, 1, len(line))
            radius = width * 2.3 * np.interp(along, [0, 0.25, 0.75, 1], [0.6, 1, 1, 0.6])
            s.add(*tube(path, radius, 8), "scroll", f"{name}{side}")
    ring = [(0, 1240 - (900 - 968) * 2.58 + 22), (0, 1240 - (900 - 968) * 2.58 - 22)]
    s.add(*tube(np.array([[x, y, FACE + 8.0] for x, y in ring]), [22, 22], 8), "scroll", "bead")


def build():
    s = Sculpt()
    breast(s)
    for side in (-1, 1):
        sword(s, side)
    shield(s)
    scrollwork(s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--textures", type=Path, help="also write the shield's picture here")
    args = ap.parse_args()
    s = build().validate()
    npz = args.out / f"{NAME}.npz"
    # The bundle hashes the file, so the UVs go in before it is described.
    vertices, faces, groups = s.arrays()
    uv = np.zeros((len(faces), 3, 2), np.float32)
    mask = groups == s.names.index("shield")
    uv[mask] = shield_uv(vertices)[faces[mask]]
    s.save_npz = lambda path: np.savez_compressed(
        path, vertices=vertices.astype(np.float32), faces=faces, groups=groups,
        group_names=np.array(s.names), face_uv=uv) or npz
    s.save_bundle(args.out, NAME, [ART / "Stage1/RC1056.webp", ART / "Stage1/RC1053.webp"], "tools/sculpt_crest.py",
                  "Chimney breast with the emblem's niche, shield, crossed swords and scrollwork; 1 unit = 1 game unit")
    if args.textures:
        shield_picture().save(args.textures / "dining-crest-shield.png")
    print(NAME, s.stats())


if __name__ == "__main__":
    main()
