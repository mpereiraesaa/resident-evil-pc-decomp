"""Rock relief: turns the flat rock faces of a cave into an uneven surface.

A reading opts in with

    [relief]
    materials = ["rock.cave"]   # faces to displace; everything else keeps its shape
    step = 130                  # largest side of the new faces
    hollow = 300                # how far the rock may sink behind its flat plane
    stone = 85                  # how far the stones of the picture stand out of their joints
    arch = 480                  # how far the corner of wall and ceiling closes in
    foot = 130                  # how far the wall's foot stands into the room
    ribs = 260                  # raw rock: broken faces, ribs and ledges this deep (0 = laid stone)
    rubble = 0.7                # loose rocks along the walls' feet: 0 none, 1 many

Faces are cut on lines shared by the whole room and each point moves by a
function of its place alone, so neighbours stay joined. The rock lies flat
near doors, lamps and furniture, which therefore still fit it. At body height
it never comes farther than INWARD into the room: the collision stays at the
flat plane, and arms have that much clearance (docs/ROOM_PROPORTIONS.md). Over
head height ledges hang out farther. Loose rocks lie within RUBBLE of a wall,
where no foot treads, and never by a door or another thing.
"""
import numpy as np
from scipy.spatial import cKDTree

INWARD = 90.0            # of the clearance of 160 every wall gets
FLAT, FULL = 120.0, 700.0   # no relief this near to other things; all of it from here
HEAD = 2350.0            # nothing taller walks here
STONE_TONES = (8, 5, 3, 0, 7)   # of the game's tones: light, dark, earthy, the wall's own, brown
RUBBLE = 390.0           # the body keeps about 440 from the wall
DEFAULTS = {"step": 130.0, "hollow": 300.0, "stone": 85.0, "arch": 480.0, "foot": 130.0, "ribs": 0.0, "rubble": 0.0}


def settings(reading):
    given = reading.get("relief")
    if given is None:
        return None
    unknown = set(given) - set(DEFAULTS) - {"materials"}
    if unknown or not given.get("materials"):
        raise ValueError(f"[relief] needs materials and takes {sorted(DEFAULTS)}; unknown: {sorted(unknown)}")
    result = {**DEFAULTS, **given}
    if any(isinstance(result[k], bool) or not isinstance(result[k], (int, float)) or result[k] < 0 for k in DEFAULTS):
        raise ValueError("[relief] sizes must be positive numbers")
    if result["step"] < 60:
        raise ValueError("[relief] step must be at least 60")
    return result


def noise(points, period, seed):
    """Smooth value noise in 0..1 of points in space."""
    p = points / period + 1000.0
    cell = np.floor(p).astype(np.int64)
    f = p - cell
    f = f * f * (3 - 2 * f)
    total = np.zeros(len(points))
    for corner in range(8):
        d = np.array([corner & 1, corner >> 1 & 1, corner >> 2 & 1])
        c = cell + d
        h = (c[:, 0] * 374761393 + c[:, 1] * 668265263 + c[:, 2] * 1274126177 + seed * 974634777) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        value = ((h ^ (h >> 16)) & 0xFFFF) / 65535.0
        total += value * np.where(d == 1, f, 1 - f).prod(axis=1)
    return total


def broken(points, period, seed):
    """Angular rock, about -1..1: every point belongs to the nearest of a loose
    grid of stones, each a plane with its own height and slant. Stones are
    wider than high, and lean out over the ones below (-Y is up)."""
    p = points / (np.array([1.25, 0.8, 1.25]) * period) + 1000.0
    cell = np.floor(p).astype(np.int64)

    def chance(c, k):
        h = (c[:, 0] * 374761393 + c[:, 1] * 668265263 + c[:, 2] * 1274126177 + (seed * 8 + k) * 974634777) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0

    best, height = np.full(len(p), np.inf), np.zeros(len(p))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = cell + (dx, dy, dz)
                away = p - c - np.stack([chance(c, k) for k in range(3)], axis=1)
                distance = (away ** 2).sum(axis=1)
                nearer = distance < best
                best = np.where(nearer, distance, best)
                slant = np.stack([chance(c, 4) - 0.5, -0.45 * chance(c, 5), chance(c, 6) - 0.5], axis=1) * 1.7
                height = np.where(nearer, 1.3 * (chance(c, 3) - 0.5) + (away * slant).sum(axis=1), height)
    return np.clip(height, -1, 1)


def height_map(image):
    """A picture's stones as heights 0..1: joints are its darkest parts."""
    from PIL import ImageFilter
    small = image.convert("L").resize((256, 256))
    wide = small.filter(ImageFilter.GaussianBlur(5))
    grey = np.asarray(wide, dtype=float)
    low, high = np.percentile(grey, (10, 75))
    return np.clip((grey - low) / max(high - low, 1.0), 0, 1)


def sample(heights, uv):
    """Bilinear, wrapping; v runs down the picture."""
    h, w = heights.shape
    x, y = uv[:, 0] * w - 0.5, uv[:, 1] * h - 0.5
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    a, b = x - i, y - j
    at = lambda jj, ii: heights[jj % h, ii % w]
    return ((at(j, i) * (1 - a) + at(j, i + 1) * a) * (1 - b) + (at(j + 1, i) * (1 - a) + at(j + 1, i + 1) * a) * b)


def cut_lines(values, step):
    """The room's cutting planes on one axis: every face border, then even parts."""
    borders = np.unique(np.round(values, 3))
    lines = []
    for a, b in zip(borders, borders[1:]):
        n = max(1, int(np.ceil((b - a) / step)))
        lines.extend(a + (b - a) * np.arange(n) / n)
    return np.array([*lines, borders[-1]])


def is_rectangle(face):
    """An upright or level rectangle with sides along the axes."""
    p = np.array(face["points"])
    if len(p) != 4:
        return False
    flat = np.ptp(p, axis=0) < 0.01
    low, high = p.min(axis=0), p.max(axis=0)
    corners = (np.abs(p - low) < 0.01) | (np.abs(p - high) < 0.01)
    return bool(flat.sum() == 1 and corners.all())


def displaced(faces, others, options, heights, floor, seed):
    """[(face, points, uvs)] of the cut and moved faces.

    `faces`: dicts with points, uvs, material, normal. `others`: points on the
    things the rock must lie flat against. `heights`: {material: height map}."""
    lines = [cut_lines([p[k] for f in faces for p in f["points"]], options["step"]) for k in range(3)]
    corners, uvs, normals, owner = [], [], [], []
    for number, face in enumerate(faces):
        p, uv = np.array(face["points"], float), np.array(face["uvs"], float)
        e, g = p[1] - p[0], p[3] - p[0]
        ea, ga = int(np.abs(e).argmax()), int(np.abs(g).argmax())

        def parts(axis, start, side):
            low, high = sorted((start[axis], start[axis] + side[axis]))
            inner = lines[axis][(lines[axis] > low + 0.5) & (lines[axis] < high - 0.5)]
            t = (np.array([low, *inner, high]) - start[axis]) / side[axis]
            return np.sort(t)

        s, t = parts(ea, p[0], e), parts(ga, p[0], g)
        s0, t0 = (m.ravel() for m in np.meshgrid(s[:-1], t[:-1]))
        s1, t1 = (m.ravel() for m in np.meshgrid(s[1:], t[1:]))
        a = np.stack([s0, s1, s1, s0], axis=1)[..., None]
        b = np.stack([t0, t0, t1, t1], axis=1)[..., None]
        corners.append(p[0] + a * e + b * g)
        uvs.append(uv[0] + a * (uv[1] - uv[0]) + b * (uv[3] - uv[0]))
        normals.append(np.repeat(np.array(face["normal"], float)[None], len(s0), axis=0))
        owner.extend([number] * len(s0))
    corners, uvs, normals = (np.concatenate(v) for v in (corners, uvs, normals))
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    owner = np.array(owner)

    # One point per place: what its faces ask for is averaged.
    flat = np.round(corners.reshape(-1, 3), 1)
    places, index = np.unique(flat, axis=0, return_inverse=True)
    index = index.ravel()
    each = np.repeat(normals, 4, axis=0)
    level = np.abs(each[:, 1]) > 0.7
    stone = np.zeros(len(flat))
    for material in {f["material"] for f in faces}:
        mine = np.repeat(np.array([faces[o]["material"] == material for o in owner]), 4)
        stone[mine] = sample(heights[material], uvs.reshape(-1, 2)[mine]) if material in heights else 0.5
    count = np.bincount(index, minlength=len(places)).astype(float)
    mean = lambda v: np.bincount(index, v, minlength=len(places)) / count
    way = np.stack([mean(each[:, k]) for k in range(3)], axis=1)
    length = np.linalg.norm(way, axis=1)
    way = np.where(length[:, None] > 0.1, way / np.maximum(length, 0.1)[:, None], 0)
    stone = mean(stone)
    has_level, has_wall = mean(level.astype(float)) > 0, mean((~level).astype(float)) > 0

    hollow = 0.65 * noise(places, 2600.0, seed) + 0.35 * noise(places, 1100.0, seed + 1)
    hollow = np.clip((hollow - 0.25) / 0.5, 0, 1)
    out = -options["hollow"] * hollow + options["stone"] * (stone - 0.5) * 2
    if options["ribs"]:
        rough = 0.70 * broken(places, 1450.0, seed + 5) + 0.30 * broken(places, 5.2 * options["step"], seed + 6)
        # A bed of rock now and then stands out as a ledge, sharp below.
        bed = (-places[:, 1] + 420 * noise(places, 2100.0, seed + 8)) / 1350.0
        ledge = (bed - np.floor(bed)) ** 3 * np.clip(noise(places, 1500.0, seed + 9) * 2.2 - 0.7, 0, 1)
        out = 0.35 * out + options["ribs"] * (1.5 * rough - 0.35 + 0.9 * ledge)
        up = np.clip((floor - places[:, 1] - HEAD) / 500.0, 0, 1)
        out = np.minimum(out, INWARD + up * 1.1 * options["ribs"])
    out = np.minimum(out, INWARD) if not options["ribs"] else out
    move = way * out[:, None]

    # The corner of wall and ceiling closes in: a tunnel, not a box.
    corner = has_level & has_wall
    if corner.any() and options["arch"]:
        distance, near = cKDTree(places[corner]).query(places)
        reach = 1500.0
        amount = options["arch"] * (0.55 + 0.9 * noise(places, 1700.0, seed + 2))
        close = np.clip(1 - distance / reach, 0, 1) ** 2 * amount
        move += way * close[:, None]
    # Its foot stands in the room, so it always meets the flat floor.
    if options["foot"]:
        rise = np.clip(1 - (floor - places[:, 1]) / 450.0, 0, 1) * has_wall
        side = way * [1, 0, 1]
        inward = (move * side).sum(axis=1)
        wanted = options["foot"] * (0.35 + 0.65 * noise(places, 500.0, seed + 3))
        move += side * ((wanted - inward) * rise)[:, None]
        move[places[:, 1] >= floor - 0.5, 1] = 0
    if len(others):
        distance, _ = cKDTree(others).query(places)
        free = np.clip((distance - FLAT) / (FULL - FLAT), 0, 1)
        move *= (free * free * (3 - 2 * free))[:, None]
    moved = corners + move[index].reshape(-1, 4, 3)
    return [(faces[o], p, uv) for o, p, uv in zip(owner, moved, uvs)]


def stone(rng, size):
    """(points, triangles) of one broken rock of about `size`, base at y 0."""
    from scipy.spatial import ConvexHull
    p = rng.normal(size=(13, 3))
    p /= np.linalg.norm(p, axis=1)[:, None]
    p *= rng.uniform(0.75, 1.0, (13, 1)) * np.array([1.0, rng.uniform(0.6, 0.95), rng.uniform(0.6, 0.95)]) * size / 2
    hull = ConvexHull(p)
    faces = [t if np.dot(np.cross(p[t[1]] - p[t[0]], p[t[2]] - p[t[0]]), p[t].mean(axis=0)) > 0 else t[::-1] for t in hull.simplices]
    p[:, 1] += -np.percentile(p[:, 1], 86)      # up is -Y: sunk a little into the ground
    return p, faces


def rubble(faces, others, amount, floor, seed):
    """[(triangle, normal, tone)] of loose rocks where rock walls meet the floor."""
    rng = np.random.default_rng(seed)
    keep_off = cKDTree(others[:, [0, 2]]) if len(others) else None
    walls = [(np.array(f["points"], float), np.array(f["normal"], float)) for f in faces
             if abs(f["normal"][1]) < 0.3 and max(p[1] for p in f["points"]) > floor - 30]
    found = []
    for points, normal in walls:
        foot = points[points[:, 1] > floor - 30]
        a, b = foot[0], foot[np.linalg.norm(foot - foot[0], axis=1).argmax()]
        length = np.linalg.norm(b - a)
        side = normal * [1, 0, 1] / max(np.linalg.norm(normal * [1, 0, 1]), 1e-6)
        # The wall comes in small pieces: each gets its share of the heaps.
        for at in rng.uniform(0, length, rng.poisson(length / 620)):
            heap = noise((a + (b - a) * at / length)[None], 1900.0, seed + 11)[0]
            count = 1 + int(16 * amount * max(heap - 0.40, 0) * rng.uniform(0.6, 1.6))
            for k in range(count):
                size = min(rng.uniform(330, 620) if k == 0 else 130 + rng.exponential(110), 620)
                reach = RUBBLE - size * 0.40              # the wall's foot covers the rest
                out = rng.uniform(min(130, reach), reach)
                place = a + (b - a) * np.clip((at + rng.normal(0, 260)) / length, 0, 1) + side * out
                if keep_off is not None and keep_off.query(place[[0, 2]])[0] < 420 + size:
                    continue
                p, triangles = stone(rng, size)
                tone = STONE_TONES[int(place[0] * 7 + place[2] * 3 + k) % len(STONE_TONES)]
                turn = rng.uniform(0, 2 * np.pi)
                c, s = np.cos(turn), np.sin(turn)
                p = p @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T + [place[0], floor, place[2]]
                for t in triangles:
                    q = p[t]
                    n = np.cross(q[1] - q[0], q[2] - q[0])
                    if q[:, 1].min() < floor and np.linalg.norm(n) > 1:
                        found.append((q, n / np.linalg.norm(n), tone))
    return found


def points_on(faces, spacing=250.0):
    """Points spread over faces, for distances to them."""
    found = []
    for points in faces:
        p = np.array(points, float)
        for k in range(1, len(p) - 1):
            a, b, c = p[0], p[k], p[k + 1]
            n = min(40, max(1, int(np.ceil(max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b)) / spacing))))
            i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
            keep = i + j <= n
            i, j = i[keep][:, None] / n, j[keep][:, None] / n
            found.append(a + i * (b - a) + j * (c - a))
    return np.unique(np.round(np.concatenate(found)), axis=0) if found else np.zeros((0, 3))


class Relief:
    """Holds the rock faces a mesh is given until everything else is built."""

    def __init__(self, options, seed):
        self.options, self.seed = options, seed
        self.materials = set(options["materials"])
        self.faces, self.others = [], []
        self.toned = None      # the palette's `toned`: loose rocks differ in tint and wear

    def take(self, points, uvs, material, normal, group, floor_material):
        """True when the face is kept back to be displaced."""
        face = {"points": points, "uvs": uvs, "material": material, "normal": normal, "group": group}
        shell = (group or "").startswith(("wall", "ceiling"))
        if material in self.materials and shell and is_rectangle(face):
            self.faces.append(face)
            return True
        if material != floor_material:
            self.others.append(points)
        return False

    def finish(self, mesh, heights, floor):
        if not self.faces:
            raise ValueError("[relief] found no faces of its materials on the walls or ceilings")
        taken, self.faces = self.faces, []
        others = points_on(self.others)
        for face, points, uvs in displaced(taken, others, self.options, heights, floor, self.seed):
            mesh.set_group(face["group"])
            mesh.emit([tuple(p) for p in points], [tuple(uv) for uv in uvs], face["material"],
                      face["normal"], authored_uv=True)
        if self.options["rubble"]:
            mesh.set_group("rubble")
            material = next((f["material"] for f in taken if abs(f["normal"][1]) < 0.3), taken[0]["material"])
            for points, normal, tone in rubble(taken, others, self.options["rubble"], floor, self.seed):
                # The wall's own picture, at a scale that shows its grain.
                flat = np.abs(normal).argmax()
                u, v = {0: (2, 1), 1: (0, 2), 2: (0, 1)}[flat]
                mesh.emit([tuple(p) for p in points], [(p[u] / 1100, p[v] / 1100) for p in points],
                          self.toned(material, tone) if tone and self.toned else material,
                          tuple(normal), authored_uv=True)
