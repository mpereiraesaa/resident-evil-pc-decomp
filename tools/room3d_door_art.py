#!/usr/bin/env python3
"""Door leaves textured from the original art, rectified (docs/ROOM3D_QUALITY_PLAN.md 4.2).

A door is the thing the player walks up to and looks at: painted from the
fixed cameras' projection it either tears between two pictures or, when no
camera covers it, falls back to a flat procedural door that reads as a
cartoon next to the rendered art. Instead each door leaf (the builder's
`doorart.N` material, one rectangle with UVs over the whole leaf) gets its own
texture cut from the HD backgrounds: for every texel of the leaf, the camera
that sees that spot largest without anything in front of it, sampled from its
art. Texels no camera sees are mirrored from the other half of the leaf (doors
are symmetric), and anything still empty is the procedural door recoloured to
the art's tone. The projection leaves these materials alone ("nopaint" and
"notile" in the .cameras sidecar).
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import room3d_images as images  # noqa: E402
from room3d_projection import camera_basis  # noqa: E402

SIZE = 512            # texture side (texels)
GRID = 48             # visibility samples per side of the leaf
NEAR = 200.0
MIN_DENSITY = 0.02    # art pixels per room unit below which a view is too far to use
MARGIN = 400.0        # room units around an occluder also counted hidden: the
                      # reading's columns stand up to ~200 off the art's, and
                      # the art's bases and capitals are wider than the mesh's


# Groups whose faces the modern camera culls when seen from behind (the room's
# shell); everything else is drawn two-sided (room3d_render.SHELL_PREFIXES).
SHELL_PREFIXES = ("wall", "floor", "ceiling", "door", "gallery", "stair", "shaft", "solid")


def mesh_triangles(lines, shell=False):
    """(n, 3, 3) triangles of an OBJ given as lines (polygons fanned); with
    `shell`, also an (n,) bool: the triangle belongs to a culled shell group
    (or comes before any group line)."""
    verts, tris, flags = [], [], []
    current = True
    for line in lines:
        if line.startswith("v "):
            verts.append([float(v) for v in line.split()[1:4]])
        elif line.startswith("g "):
            current = any(g.startswith(SHELL_PREFIXES) for g in line.split()[1:])
        elif line.startswith("f "):
            idx = [int(ref.split("/")[0]) - 1 for ref in line.split()[1:]]
            for k in range(1, len(idx) - 1):
                tris.append((idx[0], idx[k], idx[k + 1]))
                flags.append(current)
    verts = np.array(verts, np.float64)
    out = verts[np.array(tris, int)] if tris else np.zeros((0, 3, 3))
    return (out, np.array(flags, bool)) if shell else out


def project(points, camera):
    """320x240 screen x, y and view depth of room points for an RDT camera."""
    view = (np.asarray(points, float) - np.array(camera["origin"], float)) @ camera_basis(camera).T
    z = view[..., 2]
    safe = np.maximum(z, 1.0)
    return view[..., 0] / safe * camera["fov"] + 160.0, view[..., 1] / safe * camera["fov"] + 120.0, z


def segment_blocked(starts, end, triangles):
    """True for each start whose straight segment to `end` crosses a triangle."""
    blocked = np.zeros(len(starts), bool)
    if len(triangles) == 0:
        return blocked
    v0 = triangles[:, 0][None]
    e1 = (triangles[:, 1] - triangles[:, 0])[None]
    e2 = (triangles[:, 2] - triangles[:, 0])[None]
    for i in range(0, len(starts), 64):
        o = starts[i:i + 64, None, :]
        d = end[None, None, :] - o                     # segment, t in (0, 1)
        p = np.cross(d, e2)
        det = np.einsum("rtk,rtk->rt", e1.repeat(len(o), 0), p)
        ok = np.abs(det) > 1e-6
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        s = o - v0
        u = np.einsum("rtk,rtk->rt", s, p) * inv
        q = np.cross(s, e1)
        v = np.einsum("rtk,rtk->rt", d, q) * inv
        t = np.einsum("rtk,rtk->rt", e2.repeat(len(o), 0), q) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4) & (t < 0.999)
        blocked[i:i + 64] = hit.any(axis=1)
    return blocked


def bilinear(image, x, y):
    h, w = image.shape[:2]
    x = np.clip(x, 0, w - 1.001)
    y = np.clip(y, 0, h - 1.001)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    a, b = image[y0, x0], image[y0, x0 + 1]
    c, d = image[y0 + 1, x0], image[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def dilate(mask, cells):
    """Grow a boolean mask by `cells` in each direction (a square kernel)."""
    # A margin wider than the mask (a small leaf, a keypad) covers all of it.
    cells = min(cells, max(mask.shape) - 1)
    out = mask.copy()
    for dy in range(-cells, cells + 1):
        for dx in range(-cells, cells + 1):
            shifted = np.zeros_like(mask)
            ys = slice(max(dy, 0), mask.shape[0] + min(dy, 0))
            yd = slice(max(-dy, 0), mask.shape[0] + min(-dy, 0))
            xs = slice(max(dx, 0), mask.shape[1] + min(dx, 0))
            xd = slice(max(-dx, 0), mask.shape[1] + min(-dx, 0))
            shifted[yd, xd] = mask[ys, xs]
            out |= shifted
    return out


def extend_rows(colour, filled):
    """Fill the gaps of each texel row from its nearest painted texel left or
    right (a door's hidden strip continues its stile, not a foreign camera)."""
    colour, filled = colour.copy(), filled.copy()
    cols = np.arange(colour.shape[1])
    for y in range(colour.shape[0]):
        have = np.nonzero(filled[y])[0]
        if len(have) == 0 or len(have) == len(cols):
            continue
        nearest = have[np.abs(cols[:, None] - have[None, :]).argmin(axis=1)]
        colour[y] = colour[y, nearest]
        filled[y] = True
    return colour, filled


def from_symmetry(colour, filled, double, enough=0.3):
    """A door from what its camera sees of it. A double door is its best-seen
    leaf, its hidden strip continued from the nearest visible column, and that
    leaf mirrored into the other one (the leaves mirror each other; each leaf
    is not symmetric in itself). A single door is not symmetric (its knob):
    its hidden strip just continues from the nearest visible column. None when
    too little is seen to build from."""
    if not double:
        if filled.mean() < enough:
            return None
        out, _ = extend_rows(colour, filled)
        return out
    half = colour.shape[1] // 2
    left, right = filled[:, :half].mean(), filled[:, half:].mean()
    if max(left, right) < enough:
        return None
    if left >= right:
        leaf, _ = extend_rows(colour[:, :half], filled[:, :half])
    else:
        leaf, _ = extend_rows(colour[:, half:], filled[:, half:])
        leaf = leaf[:, ::-1]                    # as the left leaf
    out = np.concatenate([leaf, leaf[:, ::-1]], axis=1)
    if out.shape[1] < colour.shape[1]:
        out = np.concatenate([out, out[:, -1:]], axis=1)
    return out


def extend_columns(colour, filled):
    """Fill the gaps of each texel column from its nearest painted texel above
    or below (a door's stiles and rails run vertically and horizontally: a
    hidden top or bottom rail continues the picture, not a foreign camera)."""
    colour, filled = colour.copy(), filled.copy()
    rows = np.arange(colour.shape[0])
    for x in range(colour.shape[1]):
        have = np.nonzero(filled[:, x])[0]
        if len(have) == 0 or len(have) == len(rows):
            continue
        nearest = have[np.abs(rows[:, None] - have[None, :]).argmin(axis=1)]
        colour[:, x] = colour[nearest, x]
        filled[:, x] = True
    return colour, filled


def rebuild_below(colour, filled, start, panels, rail=0.06, shade=(1.0, 0.8)):
    """A door whose lower part is black in every view (the floor's shadow):
    rows from `start` (fraction of the height from the top) down are rebuilt
    as the door's own upper section (rows 0..`panels`: top rail and upper
    panels, stopping above the handle) followed by a bottom rail. The light
    is evened down the whole leaf (the art darkens toward the black rows),
    and the rebuilt rows shade from `shade[0]` to `shade[1]` at the floor."""
    size = colour.shape[0]
    r0, rp, rr = int(start * size), int(panels * size), max(1, int(rail * size))
    colour, filled = colour.copy(), filled.copy()
    # The art fades toward the black rows: even the light down the seen part
    # first (a wide window, the gradient and not the rails), so the join and
    # the rows rebuilt from it carry one level.
    rows = colour[:r0].mean(axis=(1, 2))
    k = max(3, r0 // 4)
    smooth = np.convolve(np.pad(rows, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="same")[k:-k]
    target = float(np.median(smooth))
    colour[:r0] *= np.clip(target / np.maximum(smooth, 1e-3), 0.5, 2.5)[:, None, None]
    height = size - r0
    body = np.asarray(Image.fromarray(np.clip(colour[:rp], 0, 255).astype(np.uint8)).resize(
        (colour.shape[1], height - rr)), np.float32)
    lower = np.concatenate([body, colour[:rr]], axis=0)
    lower *= np.linspace(shade[0], shade[1], height)[:, None, None]
    colour[r0:], filled[r0:] = lower, True
    return colour, filled


def preserve_source_light(colour, source, known, controls):
    """Restore broad source illumination after replacing damaged panel detail.

    Controls are [blur radius in atlas pixels, minimum gain, maximum gain].
    The ratio of the two blurred luminance maps restores the photographed
    shadow without copying its damaged detail or erasing the repaired grain.
    A positive gain floor keeps rebuilt detail visible in deep source shade.
    This opt-in requires a fully observed source, never procedural pixels.
    """
    if (not isinstance(controls, (list, tuple)) or len(controls) != 3
            or any(isinstance(v, bool) or not isinstance(v, (int, float))
                   or not np.isfinite(v) for v in controls)):
        raise ValueError("art_preserve_light needs [blur radius, minimum gain, maximum gain]")
    radius, minimum, maximum = controls
    if not (0 < radius <= max(known.shape) and 0 < minimum <= maximum):
        raise ValueError("art_preserve_light needs a positive atlas-sized radius and ordered positive gains")
    if not known.all():
        raise ValueError("art_preserve_light source includes unknown pixels")

    def light(pixels):
        luminance = np.clip(pixels.mean(axis=2), 0, 255).astype(np.uint8)
        return np.asarray(Image.fromarray(luminance).filter(ImageFilter.GaussianBlur(radius)), np.float32)

    gain = np.clip(light(source) / np.maximum(light(colour), 1), minimum, maximum)
    return colour * gain[..., None]


def repair_regions(colour, filled, repairs):
    """Restore explicit leaf regions from that picture's already-known art.

    Rectangles are normalized (left, top, right, bottom). Repairs run in
    order, copying their source before writing overlapping destinations.
    No unknown/procedural pixels may supply a repair.
    """
    if not isinstance(repairs, (list, tuple)):
        raise ValueError("art_repairs must be a list of source/target rectangles")
    if not repairs:
        return colour, filled
    height, width = filled.shape

    def rectangle(value):
        if (not isinstance(value, (list, tuple)) or len(value) != 4
                or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not np.isfinite(v) for v in value)
                or not (0 <= value[0] < value[2] <= 1 and 0 <= value[1] < value[3] <= 1)):
            raise ValueError("art_repairs rectangles need finite ordered coordinates in [0,1]")
        x0, y0, x1, y1 = [round(v * size) for v, size in zip(value, (width, height, width, height))]
        if x0 == x1 or y0 == y1:
            raise ValueError("art_repairs rectangle covers no pixels")
        return x0, y0, x1, y1

    colour, filled = colour.copy(), filled.copy()
    for repair in repairs:
        if (not isinstance(repair, dict) or not {"source", "target"} <= set(repair)
                or set(repair) - {"source", "target", "feather", "match_light"}):
            raise ValueError("art_repairs entries require source and target rectangles")
        sx0, sy0, sx1, sy1 = rectangle(repair["source"])
        tx0, ty0, tx1, ty1 = rectangle(repair["target"])
        if not filled[sy0:sy1, sx0:sx1].all():
            raise ValueError("art_repairs source includes unknown pixels; choose visible HD art")
        feather = repair.get("feather", 0)
        if (isinstance(feather, bool) or not isinstance(feather, (int, float))
                or not np.isfinite(feather) or not 0 <= feather < 0.5):
            raise ValueError("art_repairs feather must be finite in [0,0.5)")
        source = colour[sy0:sy1, sx0:sx1].copy()
        shape = (tx1 - tx0, ty1 - ty0)
        if source.shape[:2] != (shape[1], shape[0]):
            source = np.stack([np.asarray(Image.fromarray(source[..., k].astype(np.float32)).resize(
                shape, Image.Resampling.BILINEAR)) for k in range(source.shape[2])], axis=2)
        match_light = repair.get("match_light", False)
        if not isinstance(match_light, bool):
            raise ValueError("art_repairs match_light must be true or false")
        if match_light:
            border = np.zeros(source.shape[:2], bool)
            border[[0, -1], :] = True
            border[:, [0, -1]] = True
            border &= filled[ty0:ty1, tx0:tx1]
            if border.sum() < 8:
                raise ValueError("art_repairs match_light needs known boundary pixels")
            old_light = float(np.median(colour[ty0:ty1, tx0:tx1][border].mean(axis=1)))
            new_light = float(np.median(source[border].mean(axis=1)))
            if min(old_light, new_light) <= 1:
                raise ValueError("art_repairs match_light boundary is too dark; choose visible wood")
            source *= np.clip(old_light / new_light, 0.25, 4)
        if feather:
            h, w = source.shape[:2]
            yy, xx = np.mgrid[:h, :w]
            # A patch reaching the picture border has no neighboring pixels
            # there to blend into. Do not retain a hardware ghost at that edge.
            distances = []
            if tx0: distances.append(xx)
            if tx1 < width: distances.append(w - 1 - xx)
            if ty0: distances.append(yy)
            if ty1 < height: distances.append(h - 1 - yy)
            edge = np.minimum.reduce(distances) if distances else np.full((h, w), np.inf)
            alpha = np.clip(edge / (min(h, w) * feather), 0, 1)
            alpha = np.where(filled[ty0:ty1, tx0:tx1], alpha, 1)[..., None]
            colour[ty0:ty1, tx0:tx1] = source * alpha + colour[ty0:ty1, tx0:tx1] * (1 - alpha)
        else:
            colour[ty0:ty1, tx0:tx1] = source
        filled[ty0:ty1, tx0:tx1] = True
    return colour, filled


def leaf_points(leaf, us, vs):
    """Room points of leaf parameters u, v in [0, 1] (v = 0 at the floor)."""
    o, eu, ev = (np.array(leaf[k], float) for k in ("origin", "eu", "ev"))
    return o + us[..., None] * eu * leaf["lu"] + vs[..., None] * ev * leaf["lv"]


def rectify(leaf, cameras, art, triangles, shell=None):
    """(SIZE, SIZE, 3) texture of one leaf and the share of it taken from art.

    Row 0 of the image is the top of the leaf; column 0 is u = 0."""
    facing = np.cross(np.array(leaf["eu"], float), np.array(leaf["ev"], float))
    centre = leaf_points(leaf, np.array(0.5), np.array(0.5))
    # Visibility on a coarse grid, per camera.
    g = (np.arange(GRID) + 0.5) / GRID
    gu, gv = np.meshgrid(g, 1.0 - g)                       # row 0 = top
    grid_pts = leaf_points(leaf, gu, gv).reshape(-1, 3)
    t = (np.arange(SIZE) + 0.5) / SIZE
    tu, tv = np.meshgrid(t, 1.0 - t)
    texel_pts = leaf_points(leaf, tu, tv)
    views = []
    corners = leaf_points(leaf, np.array([0, 1, 1, 0.0]), np.array([0, 0, 1, 1.0]))
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]) \
        if len(triangles) and shell is not None else None
    all_triangles = triangles
    for index, camera in cameras.items():
        image = art.get(index)
        if image is None:
            continue
        eye = np.array(camera["origin"], float)
        # A shell face seen from behind hides nothing: the runtime culls it
        # (a camera standing outside the room, behind the wall it looks
        # through). Objects are drawn two-sided: all their faces hide.
        if normals is not None:
            triangles = all_triangles[~shell | (np.einsum("ij,ij->i", normals, eye - all_triangles[:, 0]) > 0)]
        # A leaf is seen from whichever side the camera is on (a window's glass
        # may be emitted facing the wall); the rays leave from that side.
        normal = facing if np.dot(eye - centre, facing) > 0 else -facing
        sx, sy, z = project(corners, camera)
        if (z <= NEAR).all():
            continue
        if (z <= NEAR).any():
            # A long rug/ceiling can pass behind a camera which still sees
            # much of it. Clip only the bounds polygon; the existing grid
            # and texel depth masks retain just its visible portion.
            clipped = []
            plane = NEAR + 0.01
            for i in range(len(corners)):
                a, b = corners[i - 1], corners[i]
                za, zb = z[i - 1], z[i]
                if (za > plane) != (zb > plane):
                    clipped.append(a + (b - a) * ((plane - za) / (zb - za)))
                if zb > plane:
                    clipped.append(b)
            if not clipped:
                continue
            sx, sy, _ = project(np.asarray(clipped), camera)
        if sx.max() < 0 or sx.min() > 320 or sy.max() < 0 or sy.min() > 240:
            continue
        # Triangles in front of the leaf in this camera's view: candidates to hide it.
        tx, ty, tz = project(triangles.reshape(-1, 3), camera)
        tx, ty, tz = tx.reshape(-1, 3), ty.reshape(-1, 3), tz.reshape(-1, 3)
        front = (tz.max(axis=1) > NEAR) & (tz.min(axis=1) < z.max()) \
            & (tx.max(axis=1) >= sx.min()) & (tx.min(axis=1) <= sx.max()) \
            & (ty.max(axis=1) >= sy.min()) & (ty.min(axis=1) <= sy.max())
        starts = grid_pts + normal * 25.0
        visible = ~segment_blocked(starts, eye, triangles[front])
        gx, gy, gz = project(grid_pts, camera)
        visible &= (gz > NEAR) & (gx >= 0) & (gx < 320) & (gy >= 0) & (gy < 240)
        hidden = ~visible.reshape(GRID, GRID)
        cell = max(leaf["lu"], leaf["lv"]) / GRID
        visible = ~dilate(hidden, int(np.ceil(leaf.get("margin", MARGIN) / cell)))
        # Texel scores: art pixels per room unit, zero where hidden.
        px, py, pz = project(texel_pts, camera)
        cos = np.clip(np.einsum("ijk,k->ij", eye - texel_pts, normal) / np.linalg.norm(eye - texel_pts, axis=-1), 0, 1)
        density = camera["fov"] * (image.shape[1] / 320.0) / np.maximum(pz, 1.0) * cos
        vis = visible[np.minimum((np.arange(SIZE) * GRID) // SIZE, GRID - 1)][:, np.minimum((np.arange(SIZE) * GRID) // SIZE, GRID - 1)]
        score = np.where(vis & (pz > NEAR) & (px >= 0) & (px < 320) & (py >= 0) & (py < 240), density, -1.0)
        score[score < (leaf.get("min_density") or MIN_DENSITY)] = -1.0
        if (score > 0).any():
            views.append((float(np.clip(score, 0, None).sum()), index, score,
                          bilinear(image, px * image.shape[1] / 320.0, py * image.shape[0] / 240.0)))
    # One primary camera paints all it sees (the one that sees the most of the
    # leaf largest): a door from one picture, not a patchwork. What it cannot
    # see comes first from its own picture of the other half (doors are
    # symmetric, and the same light), then from the other cameras, best first.
    # `art_camera` names the primary when the largest view is not the best
    # picture (a close camera that sees the door dark and cut off at the top).
    colour = np.zeros((SIZE, SIZE, 3), np.float32)
    filled = np.zeros((SIZE, SIZE), bool)
    chosen = leaf.get("art_camera")
    if leaf.get("art_exclusive") and chosen is not None:
        # Only the named camera: what it cannot see continues its own picture
        # (another view of a niche's shadowed corner paints a black block).
        views = [v for v in views if v[1] == chosen]
    for k, (_, index, score, sample) in enumerate(sorted(views, key=lambda v: (v[1] != chosen, -v[0]))):
        take = (score > 0) & ~filled
        colour[take] = sample[take]
        filled |= take
        if k == 0 and leaf.get("leaf_crop"):
            # One whole leaf as its camera shows it (u0..u1 of the doorway),
            # widened to half the door and mirrored into the other leaf.
            u0, u1 = leaf["leaf_crop"]
            c0, c1 = int(u0 * SIZE), max(int(u1 * SIZE), int(u0 * SIZE) + 1)
            # Rows the camera does not see (the head under an arch) continue the
            # leaf's own rail and stiles from below, never black.
            part, _ = extend_columns(colour[:, c0:c1], filled[:, c0:c1])
            part, _ = extend_rows(part, np.ones(part.shape[:2], bool) & (part.sum(axis=2) > 0))
            half = np.asarray(Image.fromarray(np.clip(part, 0, 255).astype(np.uint8)).resize((SIZE // 2, SIZE)), np.float32)
            return np.concatenate([half, half[:, ::-1]], axis=1), np.ones_like(filled), float(filled.mean())
        if k == 0 and leaf.get("mirror", True) and leaf["material"].startswith("doorart") and filled.mean() < 0.98:
            built = from_symmetry(colour, filled, leaf.get("double", leaf["lu"] > 2400))
            if built is not None:
                return built, np.ones_like(filled), float(filled.mean())
        if k == 0 and leaf.get("mirror", True):
            mirror = filled[:, ::-1] & ~filled
            colour[mirror] = colour[:, ::-1][mirror]
            filled |= mirror
            if leaf.get("double", leaf["lu"] > 2400):
                # A double door: each leaf is symmetric about its own middle
                # too, so a strip hidden on both (behind a column) mirrors from
                # the leaf's other side. (A copy of the other leaf, shifted,
                # repeated its stiles out of place.)
                half = SIZE // 2
                local = np.concatenate([colour[:, :half][:, ::-1], colour[:, half:][:, ::-1]], axis=1)
                known = np.concatenate([filled[:, :half][:, ::-1], filled[:, half:][:, ::-1]], axis=1)
                have = known & ~filled
                colour[have] = local[have]
                filled |= have
                mirror = filled[:, ::-1] & ~filled
                colour[mirror] = colour[:, ::-1][mirror]
                filled |= mirror
        if k == 0 and leaf["material"].startswith("doorart"):
            colour, filled = extend_columns(colour, filled)
    if not leaf["material"].startswith("doorart"):
        # A picture/window is not a symmetric door. Let every camera supply
        # real upper pixels before extending a cropped primary view upward.
        colour, filled = extend_columns(colour, filled)
    share = float(filled.mean())
    return colour, filled, share


def recolour(procedural, colour, filled):
    """The procedural door, scaled to the mean tone of the art that was found."""
    if not filled.any():
        return procedural
    target = colour[filled].mean(axis=0)
    mean = procedural.reshape(-1, 3).mean(axis=0) + 1e-3
    return np.clip(procedural * (target / mean), 0, 255)


def fade_alpha_at_polygon_edge(alpha, outline, feather=12.0):
    """Bring an art-cutout's alpha to zero at its actual mesh boundary.

    ``outline`` is in image UV coordinates (origin at the top left). A
    rectangular texture edge is insufficient for an irregular floor mark:
    the renderer clips to the polygon and otherwise exposes a hard line where
    the photographed colour still has coverage.
    """
    if len(outline) < 3 or not np.isfinite(feather) or feather <= 0:
        raise ValueError("alpha outline needs at least three points and a positive feather")
    height, width = alpha.shape
    yy, xx = np.mgrid[:height, :width].astype(np.float32)
    xx += 0.5
    yy += 0.5
    edge_distance = np.full(alpha.shape, np.inf, np.float32)
    points = [(float(u) * width, float(v) * height) for u, v in outline]
    for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        if length_sq <= 0:
            continue
        along = np.clip(((xx - ax) * dx + (yy - ay) * dy) / length_sq, 0, 1)
        distance = np.hypot(xx - (ax + along * dx), yy - (ay + along * dy))
        np.minimum(edge_distance, distance, out=edge_distance)
    fade = np.clip(edge_distance / feather, 0, 1)
    fade *= fade * (3 - 2 * fade)
    return np.uint8(np.round(alpha.astype(np.float32) * fade))


def red_chroma_coverage(colour, mode):
    """Keep a photographed blood mark while dropping its surrounding surface."""
    red, green, blue = (colour[..., i] for i in range(3))
    excess = red - np.maximum(green, blue)
    if mode == "red_chroma":
        # Carpet and other cool backings: preserve the original mask exactly.
        return np.clip((excess - 3.0) / 24.0, 0.0, 1.0)
    if mode == "red_chroma_wall":
        # Ochre plaster has a small red excess even where it is unstained.
        # Require the red excess to be a substantial fraction of the pixel.
        relative = excess / np.maximum(red, 1.0)
        return (np.clip((relative - 0.30) / 0.20, 0.0, 1.0)
                * np.clip((excess - 12.0) / 16.0, 0.0, 1.0))
    raise ValueError(f"unknown art alpha mask: {mode}")


def paint(out, leaves, mesh_lines, cameras_of, art_of):
    """Overwrite each leaf's texture in `out` with its rectified art.

    `cameras_of(leaf)` gives {index: camera} in the frame of the mesh;
    `art_of(leaf, index)` gives that camera's background (float RGB) or None.
    Returns {material: share of the leaf painted from art}."""
    if not leaves:
        return {}
    triangles, shell = mesh_triangles(mesh_lines, shell=True)
    shares = {}
    for leaf in leaves:
        if leaf.get("art_from") and leaf.get("repairs"):
            raise ValueError("art_repairs needs a rectified source; use art_from = { room = ..., door = ... }")
        if leaf.get("art_from") and leaf.get("preserve_light") is not None:
            raise ValueError("art_preserve_light needs a rectified source; use art_from = { room = ..., door = ... }")
        gain = leaf.get("gain", 1)
        if (isinstance(gain, bool) or not isinstance(gain, (int, float))
                or not np.isfinite(gain) or gain <= 0):
            raise ValueError("art_gain must be a finite positive number")
        cameras = cameras_of(leaf)
        art = {i: art_of(leaf, i) for i in cameras}
        if "source_mesh_lines" in leaf:
            occluders, shell_of = mesh_triangles(leaf["source_mesh_lines"], shell=True)
        else:
            occluders, shell_of = triangles, shell
        if not leaf.get("occlusion", True):
            occluders, shell_of = occluders[:0], shell_of[:0]
        colour, filled, share = rectify(leaf, cameras, art, occluders, shell_of)
        source_light = (colour.copy(), filled.copy()) if leaf.get("preserve_light") is not None else None
        if leaf.get("rebuild_below"):
            colour, filled = rebuild_below(colour, filled, *leaf["rebuild_below"])
        colour, filled = repair_regions(colour, filled, leaf.get("repairs", []))
        if source_light is not None:
            colour = preserve_source_light(colour, *source_light, leaf["preserve_light"])
        if gain != 1:
            colour = np.clip(colour * gain, 0, 255)
        path = out / leaf["map"]
        procedural = np.asarray(images.load(path).convert("RGB").resize((SIZE, SIZE)), np.float32)
        base = recolour(procedural, colour, filled)
        result = np.where(filled[..., None], colour, base)
        picture = Image.fromarray(np.clip(result, 0, 255).astype(np.uint8))
        alpha_mask = leaf.get("alpha_mask")
        if alpha_mask:
            # The feather follows the source's chroma falloff, then removes
            # hard sampling edges. The wall mode is stricter than the carpet
            # mode because warm plaster is itself red-brown.
            coverage = red_chroma_coverage(result, alpha_mask) * filled
            mask = Image.fromarray(np.uint8(np.round(coverage * 255)))
            picture = picture.convert("RGBA")
            mask = np.asarray(mask.filter(ImageFilter.GaussianBlur(2)))
            if leaf.get("alpha_outline"):
                mask = fade_alpha_at_polygon_edge(
                    mask, leaf["alpha_outline"], leaf.get("alpha_feather", 12.0))
            picture.putalpha(Image.fromarray(mask))
        images.save(picture, path)
        shares[leaf["material"]] = share
    # A door no camera shows usably (black in the art, or behind a column)
    # takes the picture of a door of its kind that one does.
    for leaf in [l for l in leaves if l.get("art_from")]:
        source = out / leaf["art_from"]          # that door's texture file (this build or a sibling's)
        if not images.exists(source):
            print(f"{leaf['material']}: {leaf['art_from']} not built yet, its own picture kept")
            continue
        original = images.load(source)
        result = original.copy()
        if leaf.get("gain", 1) != 1:
            rgb = np.asarray(original.convert("RGB"), np.float32)
            result = Image.fromarray(np.clip(rgb * leaf["gain"], 0, 255).astype(np.uint8))
            if "A" in original.getbands():
                result.putalpha(original.getchannel("A"))
        images.save(result, out / leaf["map"])
        shares[leaf["material"]] = 1.0
    return shares
