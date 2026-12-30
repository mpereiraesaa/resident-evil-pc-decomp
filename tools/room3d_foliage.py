"""Vegetation of leaf cards: pictures of branches on a few triangles each.

The materials are `foliage.*` with one of the sheets of tools/foliage_cards.py
(2 x 2 cards) as their library texture. The packer shades the cards from the
foliage round them, not from their own planes, and the game cuts them out by
their alpha; see docs/VEGETATION.md. Everything is seeded by its position, so a
room builds the same every time. -Y is up.
"""
import math

import numpy as np

UP = np.array([0., -1., 0.])


def _positive(value, name):
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _seed(*values):
    return np.random.default_rng(int(sum(abs(float(v)) * k for v, k in zip(values, (7, 13, 17, 19, 23, 29)))) % 2**32)


def _unit(v):
    return v / max(np.linalg.norm(v), 1e-9)


def _before_a_camera(mesh, middle):
    """Whether a card would stand in the view of one of the room's original
    cameras, which cutscenes still use (`mesh.foliage_cameras`: origin, axis)."""
    for origin, axis in getattr(mesh, "foliage_cameras", ()):
        way = middle - origin
        far = np.linalg.norm(way)
        if far < 1300 or (far < 3400 and way @ axis > far * .9):
            return True
    return False


def card(mesh, material, rib, side, width, cell, upside=False):
    """A card along `rib` (its points from the picture's top to its bottom),
    `width` across along `side`, showing one of the sheet's four pictures.
    `upside`: from its bottom to its top (grass, rooted at the bottom)."""
    u0, top = (cell % 2) * .5, 1 - (cell // 2) * .5
    rib = [np.asarray(p, float) for p in rib]
    half = np.asarray(side, float) * width / 2
    if _before_a_camera(mesh, (rib[0] + rib[-1]) / 2):
        return
    for i in range(len(rib) - 1):
        a, b = (k / (len(rib) - 1) for k in (i, i + 1))
        if upside:
            a, b = 1 - a, 1 - b
        points = [rib[i] - half, rib[i] + half, rib[i + 1] + half, rib[i + 1] - half]
        uvs = [(u0, top - a * .5), (u0 + .5, top - a * .5), (u0 + .5, top - b * .5), (u0, top - b * .5)]
        mesh.poly([tuple(p) for p in points], material, authored_uvs=uvs)


def _roll(side, axis, angle):
    return side * math.cos(angle) + np.cross(axis, side) * math.sin(angle)


def tree(mesh, o, floor, use):
    """`kind = "tree", style = "cards"`: a trunk with flared roots at `at` on
    `base`, `height` tall and `radius` thick, leaning `tilt` degrees to `lean`;
    whorls of hanging branches from `clear` of its height up, `spread` out at
    the lowest and closing in to the top. `density` scales their number."""
    from room3d_botanical import _tapered
    at = np.asarray(o["at"], float)
    base, height = float(o.get("base", floor)), _positive(o.get("height", 9000), "height")
    radius, spread = _positive(o.get("radius", 180), "radius"), _positive(o.get("spread", 1900), "spread")
    clear, density = float(o.get("clear", .38)), _positive(o.get("density", 1), "density")
    if not 0 <= clear < .9:
        raise ValueError("tree clear must be in [0, 0.9)")
    bark, leaf = use(o.get("bark", "bark")), use(o.get("material", "foliage.tree"))
    rng = _seed(*at, height)
    lean = _unit(np.array([*map(float, o.get("lean", [1., 0.]))]))
    tilt = math.tan(math.radians(float(o.get("tilt", 2))))
    sway = rng.uniform(0, 6.3)

    def trunk(t):
        rise = height * t
        bow = radius * .8 * math.sin(t * 5 + sway)
        return np.array([at[0] + lean[0] * tilt * rise + bow, base - rise, at[1] + lean[1] * tilt * rise + bow * .6])
    stops = [0, .05, .16, .3, .46, .64, .82, 1.]
    thick = [1.55, 1.08, .92, .8, .66, .48, .28, .08]
    round_crown = o.get("crown", "hanging") == "round"
    for i in range(len(stops) - 1 - round_crown):                               # it ends inside a round crown
        _tapered(mesh, trunk(stops[i]), trunk(stops[i + 1]), radius * thick[i], radius * thick[i + 1], bark, segments=7)
    for i in range(5):                                                          # roots
        a = i * 1.257 + rng.uniform(-.3, .3)
        out = np.array([math.cos(a), 0, math.sin(a)])
        _tapered(mesh, trunk(.035) + out * radius * .6, trunk(0) + out * radius * rng.uniform(2.2, 3.2) - UP * 60,
                 radius * .42, radius * .12, bark, segments=5)
    if round_crown:
        _round_crown(mesh, leaf, bark, rng, trunk, radius, spread, clear, height, density)
        return
    whorls = max(5, round((1 - clear) * height / 560))
    turn = rng.uniform(0, 6.3)
    for w in range(whorls):
        t = w / (whorls - 1)
        reach = spread * (1 - .58 * t ** 1.8) * (.82 if w == 0 else 1)
        start = trunk(clear + (1 - clear) * .97 * t)
        count = max(4, round((8 - 3 * t) * density))
        for b in range(count):
            a = turn + w * 2.4 + (b + rng.uniform(-.32, .32)) * 2 * math.pi / count
            out = np.array([math.cos(a), 0, math.sin(a)])
            tangent = np.array([-math.sin(a), 0, math.cos(a)])
            length = reach * rng.uniform(.86, 1.18) * 1.12
            pitch = math.radians(rng.uniform(4, 26) - 16 * (1 - t) + 34 * t ** 3)   # up a little, then hanging
            root = start + out * radius * .3 + UP * rng.uniform(-200, 200)
            rib = [root]
            for k in range(3):
                heading = out * math.cos(pitch) + UP * math.sin(pitch)
                rib.append(rib[-1] + heading * length / 3)
                pitch -= math.radians(rng.uniform(26, 38))
            side = _roll(tangent, out, rng.uniform(-.75, .75))
            card(mesh, leaf, rib, side, length * rng.uniform(.88, 1.05), int(rng.integers(4)))
            if b % 2 == 0:
                # a spray hanging from the bough, facing out: closes the crown
                hang = rib[2] - out * reach * .12
                drop = reach * rng.uniform(.62, .85)
                card(mesh, leaf, [hang, hang - UP * drop * .5 + out * 40, hang - UP * drop], tangent, drop,
                     int(rng.integers(4)))


def _round_crown(mesh, leaf, bark, rng, trunk, radius, spread, clear, height, density):
    """A broad crown of leaf clumps on a few forking limbs (`crown = "round"`,
    `spread` its half width), rough in outline and open underneath."""
    from room3d_botanical import _tapered
    middle, tall = trunk((1 + clear) / 2), (1 - clear) * height / 2
    lobes = [(middle + np.array([0, -tall * .25, 0]), .74)]
    for i in range(5):
        a = i * 1.257 + rng.uniform(-.4, .4)
        out = np.array([math.cos(a), 0, math.sin(a)])
        lobe = middle + out * spread * rng.uniform(.42, .6) + UP * tall * rng.uniform(-.5, .45)
        lobes.append((lobe, rng.uniform(.42, .58)))
        _tapered(mesh, trunk(clear + (1 - clear) * rng.uniform(.02, .3)), lobe, radius * .4, radius * .1, bark, segments=5)
    for centre, share in lobes:
        for _ in range(max(6, round(46 * share * density * max(1, spread / 1900) ** 2))):
            way = _unit(rng.normal(size=3))
            at = centre + way * np.array([spread, tall * .8, spread]) * share * rng.uniform(.55, 1)
            tip = _unit(rng.normal(size=3) * .7 + way * .5)
            across = _unit(np.cross(tip, way) + way * rng.uniform(-.45, .45))
            size = min(spread, 1900) * rng.uniform(.5, .74)
            card(mesh, leaf, [at - tip * size / 2, at + tip * size / 2], across, size, int(rng.integers(4)))


def vine(mesh, o, floor, use):
    """`kind = "plant", style = "ivy"` in a `foliage.*vine` material: the trail
    along `points` off a wall or ceiling (`normal` away from it), `leaf_length`
    long leaves, once per entry of `offsets`; `from`/`to` order is downwards."""
    if "offsets" in o:
        for offset in o["offsets"]:
            strand = {k: v for k, v in o.items() if k != "offsets"}
            vine(mesh, dict(strand, points=(np.asarray(o["points"], float) + np.asarray(offset, float)).tolist()), floor, use)
        return
    points = np.asarray(o["points"], float)
    if points.ndim != 2 or points.shape[1:] != (3,) or len(points) < 2 or not np.isfinite(points).all():
        raise ValueError("a vine needs at least two finite XYZ points")
    normal = _unit(np.asarray(o.get("normal", [1., 0., 0.]), float))
    material, rng = use(o.get("material", "foliage.vine")), _seed(*points[0, [0, 2]], *points[-1, [0, 2]])
    width = 4 * _positive(o.get("leaf_length", 180), "leaf_length") * rng.uniform(.85, 1.1)
    down, column = rng.uniform(0, 1), int(rng.integers(4))
    gone = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    if (np.diff(gone) < 2).any():
        raise ValueError("vine points must be at least two units apart")
    sides = []
    for i in range(len(points)):
        way = points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]
        way = way - normal * (way @ normal)
        if np.linalg.norm(way) < 1e-6:
            raise ValueError("a vine must run along its wall, not through it")
        # the lowest part thins out to a tip; every other point stands off the
        # wall, so the trail has some depth from the side
        thin = min(1., .3 + (gone[-1] - gone[i]) / (1.6 * width))
        sides.append((points[i] + normal * (22 + 34 * (i % 2)), np.cross(_unit(way), normal) * width / 2 * thin, thin))
    for i in range(len(points) - 1):
        (a, half_a, thin_a), (b, half_b, thin_b) = sides[i], sides[i + 1]
        if _before_a_camera(mesh, (a + b) / 2):
            continue
        va, vb = (1 - down - g / (4 * width) for g in gone[i:i + 2])
        middle = (column + .5) / 4
        corners = [(a - half_a, (middle - thin_a / 8, va)), (a + half_a, (middle + thin_a / 8, va)),
                   (b + half_b, (middle + thin_b / 8, vb)), (b - half_b, (middle - thin_b / 8, vb))]
        for trio in ((0, 1, 2), (0, 2, 3)):                                    # it twists: no flat quads
            face = [corners[k] for k in trio]
            if np.cross(face[1][0] - face[0][0], face[2][0] - face[0][0]) @ normal < 0:
                face.reverse()
            mesh.poly([tuple(p) for p, _ in face], material, authored_uvs=[uv for _, uv in face])


def rosette(mesh, material, root, height, reach, rng, cards=6):
    """A clump from `root`: cards leaning out all round, seen from any side."""
    turn = rng.uniform(0, 6.3)
    for i in range(cards):
        a = turn + i * 2.4
        out = np.array([math.cos(a), 0, math.sin(a)])
        side = np.array([-out[2], 0, out[0]])
        steep = (.25, .75, 1.15)[i % 3]                                        # upright, half open, low
        rise, away = height * math.cos(steep * .8), reach * math.sin(steep)
        bend = root + UP * rise * .62 + out * away * .42
        tip = root + UP * rise * (1.02 - .3 * steep) + out * away
        card(mesh, material, [root, bend, tip], side, 1.05 * max(height, reach) * rng.uniform(.85, 1.1),
             int(rng.integers(4)), upside=True)


def bed(mesh, o, floor, use):
    """`kind = "planting"` in a `foliage.*` material: clumps over `box`, as
    room3d_botanical.planting sets them out."""
    x0, z0, x1, z1 = map(float, o["box"])
    margin, spacing = float(o.get("margin", 120)), _positive(o.get("spacing", 520), "spacing")
    x0, z0, x1, z1 = x0 + margin, z0 + margin, x1 - margin, z1 - margin
    if x1 <= x0 or z1 <= z0:
        raise ValueError("planting margin leaves no room in its box")
    height, spread = _positive(o.get("height", 700), "height"), _positive(o.get("spread", 380), "spread")
    material, rng = use(o["material"]), _seed(x0, z0, x1, z1)
    nx, nz = max(1, round((x1 - x0) / spacing)), max(1, round((z1 - z0) / spacing))
    for i in range(nx):
        for j in range(nz):
            k = rng.uniform(.75, 1.25)
            root = np.array([x0 + (i + .5 + rng.uniform(-.35, .35)) * (x1 - x0) / nx, float(o.get("base", floor)) + 10,
                             z0 + (j + .5 + rng.uniform(-.35, .35)) * (z1 - z0) / nz])
            rosette(mesh, material, root, height * k, spread * k, rng, int(o.get("cards", 6)))


def clump(mesh, o, floor, use):
    """`style = "sword"` in a `foliage.*` material: one clump, no pot."""
    at, rng = np.asarray(o["at"], float), _seed(*o["at"], o.get("height", 1900))
    root = np.array([at[0], float(o.get("base", floor)) + 8, at[1]])
    height, spread = _positive(o.get("height", 1900), "height"), _positive(o.get("spread", 500), "spread")
    rosette(mesh, use(o["material"]), root, height, max(spread, .45 * height), rng, int(o.get("cards", 7)))


def potted(mesh, o, floor, use):
    """`style = "leafy"` or `"sapling"` in a `foliage.*` material: the same pot,
    its stems carrying a clump at every fork."""
    x, z = map(float, o["at"])
    base, height = float(o.get("base", floor)), _positive(o.get("height", 900), "height")
    pot_r, pot_h = _positive(o.get("pot_radius", 150), "pot_radius"), _positive(o.get("pot_height", 260), "pot_height")
    pot, soil, stalk = use(o.get("pot", "porcelain")), use(o.get("soil", "soot")), use(o.get("stalk", "wood"))
    material, rng = use(o["material"]), _seed(x, z, height)
    mesh.lathe(x, z, [(pot_r * 1.25, base), (pot_r * 1.25, base - 20), (pot_r * .8, base - 25)], pot, segments=16)
    mesh.lathe(x, z, [(pot_r * .78, base - 20), (pot_r, base - pot_h + 30), (pot_r * 1.08, base - pot_h + 20),
                      (pot_r * 1.08, base - pot_h), (pot_r * .92, base - pot_h)], pot, segments=16)
    mesh.cylinder(x, z, pot_r * .9, base - pot_h + 40, base - pot_h + 30, soil, segments=12)
    stems, wide = int(o.get("stems", 3)), _positive(o.get("crown", .34 * height), "crown")
    for s in range(stems):
        a = s * 2 * math.pi / stems + rng.uniform(-.4, .4)
        tall = height * (1 if s == 0 else rng.uniform(.5, .85))
        foot = np.array([x + math.cos(a) * pot_r * .3, base - pot_h + 30, z + math.sin(a) * pot_r * .3])
        tip = foot + np.array([math.cos(a) * tall * .08, -tall * .72, math.sin(a) * tall * .08])
        mesh.tube(tuple(foot), tuple(tip), max(9, height * .008), stalk, segments=6)
        rosette(mesh, material, tip, tall * .34, wide, rng)
        rosette(mesh, material, foot + (tip - foot) * .55, tall * .26, wide * .85, rng, 4)


def hedge(mesh, o, floor, use):
    """`kind = "hedge"`: leaves over a wall from `start` [x, z] to `end`,
    growing out to the left of that direction, from `bottom` to `top`: two
    layers of `size` cards (`every` apart), the outer one rough. With `hang`
    material, trails of it (ivy, branches) over the face, `trails` metres apart."""
    a, b = (np.array([float(v[0]), 0., float(v[1])]) for v in (o["start"], o["end"]))
    along, width = _unit(b - a), float(np.linalg.norm(b - a))
    if width < 1:
        raise ValueError("a hedge needs two different ends")
    out = np.array([-along[2], 0., along[0]]) * (-1 if o.get("flip") else 1)
    bottom, top = float(o.get("bottom", floor)), float(o["top"])
    size = _positive(o.get("size", 1500), "size")
    every = _positive(o.get("every", .62 * size), "every")
    depth = _positive(o.get("depth", 420), "depth")
    leaf, rng = use(o.get("material", "foliage.hedge")), _seed(*a, *b, top)
    columns, rows = max(1, round(width / every)), max(1, round((bottom - top) / every))
    for layer in range(2):
        for i in range(columns + 1):
            ragged = rng.uniform(-.5, .75) * size
            for j in range(rows + 1):
                y = bottom - (j + .5 * (i % 2)) * (bottom - top) / rows
                if j == rows:
                    y -= ragged
                here = a + along * (i + rng.uniform(-.3, .3)) * width / columns
                here = here + out * depth * (.35 + .65 * layer + rng.uniform(-.22, .3))
                here[1] = y + rng.uniform(-.2, .2) * size
                tip = _unit(-UP + out * rng.uniform(-.55, .35) + along * rng.uniform(-.8, .8))
                across = _unit(np.cross(tip, out) + out * rng.uniform(-.5, .5))
                k = size * rng.uniform(.8, 1.2)
                card(mesh, leaf, [here - tip * k / 2, here + tip * k / 2], across, k, int(rng.integers(4)))
    if o.get("hang"):
        trail = use(o["hang"])
        step = _positive(o.get("trails", 1.4), "trails") * 1657
        for i in range(max(1, round(width / step))):
            here = a + along * (i + rng.uniform(.1, .9)) * step + out * depth * rng.uniform(1.05, 1.5)
            drop = size * rng.uniform(1.2, 1.9)
            highest = top + (bottom - top) * .1
            here[1] = rng.uniform(highest, max(highest, bottom - drop))
            card(mesh, trail, [here, here - UP * drop * .5 + out * 60, here - UP * drop], along, drop * .8, int(rng.integers(4)))


def grass(mesh, o, floor, use):
    """`kind = "grass"`: tufts of three crossed cards over `box` [x0, z0, x1,
    z1] on `base`, `spacing` apart, `height` tall within `vary` of it. `clear`
    is the share of places left bare."""
    x0, z0, x1, z1 = map(float, o["box"])
    if x1 <= x0 or z1 <= z0:
        raise ValueError("grass box needs [x0, z0, x1, z1] with x1 > x0 and z1 > z0")
    base, height = float(o.get("base", floor)), _positive(o.get("height", 420), "height")
    spacing, vary = _positive(o.get("spacing", 420), "spacing"), float(o.get("vary", .4))
    material, rng = use(o.get("material", "foliage.grass")), _seed(x0, z0, x1, z1, base)
    nx, nz = max(1, round((x1 - x0) / spacing)), max(1, round((z1 - z0) / spacing))
    for i in range(nx):
        for j in range(nz):
            place = rng.uniform(size=5)
            if place[0] < float(o.get("clear", .15)):
                continue
            root = np.array([x0 + (i + place[1]) * (x1 - x0) / nx, base + 12, z0 + (j + place[2]) * (z1 - z0) / nz])
            tall = height * (1 + (place[3] * 2 - 1) * vary)
            for k in range(3):
                a = place[4] * 6.3 + k * 1.047 + rng.uniform(-.2, .2)
                side = np.array([math.cos(a), 0, math.sin(a)])
                lean = np.array([-side[2], 0, side[0]]) * rng.uniform(-.25, .25)
                card(mesh, material, [root, root + (UP + lean) * tall], side, tall * 1.15, int(rng.integers(4)), upside=True)


def litter(mesh, o, floor, use):
    """`kind = "litter"`: fallen leaves on the ground over `box`, one copy of
    the picture every `tile` units, `lift` above `base`."""
    x0, z0, x1, z1 = map(float, o["box"])
    y, tile = float(o.get("base", floor)) - float(o.get("lift", 7)), _positive(o.get("tile", 3600), "tile")
    material = use(o.get("material", "foliage.litter"))
    points = [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
    mesh.poly(points, material, authored_uvs=[(p[0] / tile, p[2] / tile) for p in points])
