#!/usr/bin/env python3
"""Models the weapon hands of the 2003-level cast (docs/REBORN_MODELS.md).

The player's weapon file (w*.emw) holds one rigid piece: the fist and the weapon in it, in
1996 a dozen triangles each. Here both are modelled anew as solids with rounded joins, inside
the outline, place and colours of the originals, and written as a skinned model of one joint
(w12.r1skin), which the game draws in place of that piece.

    python3 tools/reborn_weapons.py --out DIR [w12 ...]

Lengths are in the file's own units. The forearm comes down along +y; +x is the top of a
pistol held in the hand, -z the back of the hand.
"""
from __future__ import annotations

import argparse
import os
import struct
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree
from skimage.measure import marching_cubes

import reborn_models as reborn
from reborn_models import CLOTH, LEATHER, METAL, PLAIN, SKIN

PLAYERS = reborn.ROOT / "assets/USA/Players"


# ------------------------------------------------------------------ solids --
def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class Frame:
    """A weapon's own axes: s along it, t towards its top, z across."""

    def __init__(self, origin, along=(0, 1), top=(1, 0)):
        self.o = np.array([*origin, 0.])
        self.s, self.t = np.array([*unit(along), 0.]), np.array([*unit(top), 0.])

    def at(self, s, t, z=0.):
        return self.o + self.s * s + self.t * t + np.array([0, 0, 1.]) * z

    def local(self, P):
        d = P - self.o
        return np.stack([d @ self.s, d @ self.t, P[..., 2]], -1)


def capsule(a, b, ra, rb=None):
    a, b, rb = np.asarray(a, float), np.asarray(b, float), ra if rb is None else rb
    d = b - a

    def f(P):
        t = np.clip((P - a) @ d / max(d @ d, 1e-9), 0, 1)
        return np.linalg.norm(P - a - t[..., None] * d, axis=-1) - (ra + (rb - ra) * t)
    r = max(ra, rb)
    return f, np.minimum(a, b) - r, np.maximum(a, b) + r


def rod(a, b, r, edge=2.):
    """A cylinder with softened rims."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    length, u = np.linalg.norm(b - a), unit(b - a)

    def f(P):
        q = P - a
        s = q @ u
        d = np.stack([np.linalg.norm(q - s[..., None] * u, axis=-1) - r + edge, np.abs(s - length / 2) - length / 2 + edge], -1)
        return np.linalg.norm(np.maximum(d, 0), axis=-1) + np.minimum(d.max(-1), 0) - edge
    return f, np.minimum(a, b) - r, np.maximum(a, b) + r


def prism(frame, points, half, edge=3., z=0.):
    """The outline `points` (s, t) in `frame`, `half` thick to either side, edges rounded."""
    points = np.asarray(points, float)

    def f(P):
        q = frame.local(P)
        p = q[..., :2]
        inside = np.zeros(p.shape[:-1], bool)
        away = np.full(p.shape[:-1], 1e9)
        for a, b in zip(points, np.roll(points, -1, 0)):
            e = b - a
            t = np.clip((p - a) @ e / (e @ e), 0, 1)
            away = np.minimum(away, np.linalg.norm(p - a - t[..., None] * e, axis=-1))
            over = (a[1] > p[..., 1]) != (b[1] > p[..., 1])
            with np.errstate(divide="ignore", invalid="ignore"):
                inside ^= over & (p[..., 0] < e[0] * (p[..., 1] - a[1]) / e[1] + a[0])
        d = np.stack([np.where(inside, -away, away) + edge, np.abs(q[..., 2] - z) - half + edge], -1)
        return np.linalg.norm(np.maximum(d, 0), axis=-1) + np.minimum(d.max(-1), 0) - edge
    c = np.array([frame.at(*p, z + w) for p in points for w in (-half, half)])
    return f, c.min(0), c.max(0)


def block(frame, s, t, half, edge=3., z=0.):
    return prism(frame, [(s[0], t[0]), (s[1], t[0]), (s[1], t[1]), (s[0], t[1])], half, edge, z)


def lighter(V, F, N, colour, made, share=.35):
    """Fewer triangles where the surface is flat. Each patch of one colour is thinned by itself
    up to its untouched border, so that no colour runs into the next; grained wood is left."""
    import fast_simplification
    paint = np.c_[np.round(colour), made]
    shades, patch = np.unique(paint, axis=0, return_inverse=True)
    patch = patch.ravel()
    size = np.bincount(patch)
    least = 40 if len(shades) < 20 else .05 * len(V)                  # the many shades of the grain
    patch = np.where(size[patch] < least, len(shades), patch)
    corner = patch[F]
    of = np.where(corner[:, 1] == corner[:, 2], corner[:, 1], corner[:, 0])
    # the borders run along the grid's cells: straighten them
    edge = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    side = np.tile(of, 3)
    order = np.lexsort((edge[:, 1], edge[:, 0]))
    edge, side = edge[order], side[order]
    pair = (edge[:-1] == edge[1:]).all(1) & (side[:-1] != side[1:])
    a, b = edge[:-1][pair].T
    for _ in range(6):
        total, count = np.zeros_like(V), np.zeros(len(V))
        for p, q in ((a, b), (b, a)):
            np.add.at(total, p, V[q])
            np.add.at(count, p, 1)
        line = count == 2
        V = V.copy()
        V[line] += .5 * (total[line] / 2 - V[line])
    out = [[], [], [], [], []]
    start = 0
    for k in np.unique(of):
        used, f = np.unique(F[of == k], return_inverse=True)
        v, f = V[used], f.reshape(-1, 3)
        if k == len(shades) or len(f) < 200:
            n = N[used]
            shade = paint[used]
        else:
            thin, g = fast_simplification.simplify(v, f, 1 - share, preserve_border=True)
            far, near = cKDTree(v).query(thin)
            n = N[used][near]
            # the wide triangles of a flat side take its own direction, not that of a rounded edge
            flat = reborn.normals(np.asarray(thin, float), np.asarray(g, int))
            flat *= np.sign((flat * n).sum(1))[:, None]
            inner = (far > 1e-3) & ((flat * n).sum(1) > .5)
            n[inner] = flat[inner]
            v, f = np.asarray(thin, float), np.asarray(g, int)
            shade = np.tile(shades[k], (len(v), 1))
        for store, x in zip(out, (v, f + start, n, shade[:, :3], shade[:, 3])):
            store.append(x)
        start += len(v)
    return tuple(np.concatenate(x) for x in out)


class Solid:
    """Shapes merged on one grid of `cell` units; each place has the colour of the nearest."""

    def __init__(self, cell):
        self.cell, self.items = cell, []

    def add(self, shape, colour, made, join=0.):
        self.items.append((shape, colour, made, join, False))
        return self

    def cut(self, shape):
        self.items.append((shape, None, None, 0., True))
        return self

    def mesh(self):
        lo = np.min([i[0][1] for i in self.items if not i[4]], 0) - 3 * self.cell
        hi = np.max([i[0][2] for i in self.items if not i[4]], 0) + 3 * self.cell
        n = np.ceil((hi - lo) / self.cell).astype(int) + 1
        far = 6 * self.cell
        field, near, owner = np.full(n, far, "f4"), np.full(n, far, "f4"), np.zeros(n, "i2")
        for k, ((f, a, b), _, _, join, hole) in enumerate(self.items):
            i0 = np.maximum(((a - lo - far - join) / self.cell).astype(int), 0)
            i1 = np.minimum(((b - lo + far + join) / self.cell).astype(int) + 2, n)
            if (i1 <= i0).any():
                continue
            part = tuple(slice(p, q) for p, q in zip(i0, i1))
            P = np.stack(np.meshgrid(*[lo[c] + self.cell * np.arange(i0[c], i1[c]) for c in range(3)], indexing="ij"), -1)
            d = f(P).astype("f4")
            if hole:
                field[part] = np.maximum(field[part], -d)
                continue
            old = field[part]
            if join:
                h = np.clip(.5 + .5 * (old - d) / join, 0, 1)
                field[part] = old + (d - old) * h - join * h * (1 - h)
            else:
                field[part] = np.minimum(old, d)
            mine = d < near[part]
            near[part] = np.where(mine, d, near[part])
            owner[part] = np.where(mine, k, owner[part])
        V, F, N, _ = marching_cubes(field, 0.)
        g = np.stack(np.gradient(field), -1)
        N = np.stack([map_coordinates(g[..., c], V.T, order=1) for c in range(3)], 1)
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
        kind = owner[tuple(np.round(V).astype(int).T)]
        V = lo + V * self.cell
        out = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        if (out * N[F].sum(1)).sum() > 0:           # the models' faces wind the other way
            F = F[:, ::-1]
        colour = np.zeros((len(V), 3))
        made = np.zeros(len(V))
        for k, (_, c, m, _, hole) in enumerate(self.items):
            at = kind == k
            if hole or not at.any():
                continue
            colour[at] = c(V[at], N[at]) if callable(c) else c
            made[at] = m(V[at]) if callable(m) else m
        return lighter(V, F, N, colour, made)


# -------------------------------------------------------------------- fist --
GLOVE = {"chris": (24, 24, 29), "jill": (30, 30, 31), "rebecca": (196, 148, 118)}
FLESH_TONE = {"chris": (206, 150, 120), "jill": (224, 176, 142), "rebecca": (224, 176, 142)}


class Hand:
    """A fist about a grip, in the units of Jill's; `scale`, `turn` (degrees) and `place` set
    it in the weapon's file."""

    def __init__(self, who, scale=1., turn=0., place=(0, 0, 0), trigger=True):
        self.who, self.scale, self.trigger = who, scale, trigger
        a = np.radians(turn)
        self.A = scale * np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1.]])
        self.b = np.asarray(place, float)

    def at(self, *p):
        return self.A @ np.asarray(p, float) + self.b

    def back(self, P):
        return (P - self.b) @ self.A / self.scale ** 2

    def frame(self):
        """s along the grip's depth (+y of the hand), t along the grip (+x)."""
        return Frame(self.at(0, 0, 0)[:2], self.A[:2, 1], self.A[:2, 0])

    def solid(self, cell=3.6):
        r, glove, skin = self.scale, GLOVE[self.who], FLESH_TONE[self.who]
        S = Solid(cell * self.scale)
        bare = self.who == "rebecca"

        opening = lambda q: (np.abs((q[:, 0] + 7) / 33) ** 3 + np.abs((q[:, 1] - 67) / 24) ** 3 < 1) & (q[:, 2] < -24)

        def leather(P, N):
            """The glove, with what each of them has on the back of it."""
            c = np.tile(np.array(glove, float), (len(P), 1))
            q = self.back(P)
            if self.who == "chris":                  # open at the back
                c[opening(q)] = skin
            return c

        def made(P):
            return np.where(bare | ((self.who == "chris") & opening(self.back(P))), SKIN, LEATHER)

        def tube(a, b, ra, rb, colour, kind, join):
            S.add(capsule(self.at(*a), self.at(*b), ra * r, rb * r), colour, kind, join * r)
        fingers = ((32, 13.8, 0), (8, 14.2, 3), (-16, 13.4, 0), (-38, 11.6, -8))
        wrist = (24, 8, -8, -22)
        for (x, w, down), wx in zip(fingers, wrist):          # the back of the hand
            tube((wx, -14, -12), (x, 112 + down, -28), 25, w + 4.5, leather, made, 12)
        tube((-4, 20, 0), (-2, 84, 2), 27, 20, leather, made, 14)               # the ball of the thumb
        for k, (x, w, down) in enumerate(fingers):
            knuckle, bend = (x, 114 + down, -32), (x * .97, 171 + down, -27)
            tube(knuckle, (x * .98, 152 + down, -30), w + 2.2, w + 1.6, leather, made, 5)        # glove
            tube((x * .98, 146 + down, -30), bend, w, w - .6, skin, SKIN, 3)
            if k == 0 and self.trigger:
                tube((31, 166, -28), (31, 214, -25), 13, 12, skin, SKIN, 3)
                tube((31, 214, -25), (32, 250, -8), 12, 9.8, skin, SKIN, 3)
                continue
            tube(bend, (x * .95, 177 + down, 24), w - .4, w - 1, skin, SKIN, 3)
            tube((x * .95, 177 + down, 24), (x * .94, 144 + down, 46), w - 1, w - 2, skin, SKIN, 3)
            tube((x * .94, 144 + down, 46), (x * .93, 118 + down, 39), w - 2, w - 3.2, skin, SKIN, 3)
        tube((18, 34, 6), (33, 82, 32), 21, 16.5, leather, made, 12)             # the thumb
        tube((32, 78, 31), (36, 104, 42), 15, 13.6, skin, SKIN, 3)
        tube((36, 104, 42), (34, 142, 46), 13.4, 10.5, skin, SKIN, 3)
        if self.who == "jill":                       # the ribs on the back of her glove
            for k in range(5):
                y = 44 + 9 * k
                half = 25 + 2 * k
                S.add(capsule(self.at(-6 - half, y, -41 - .9 * k), self.at(-4 + half, y, -41 - .9 * k), 4.2 * r), (58, 52, 52), LEATHER)
        return S


# ----------------------------------------------------------------- weapons --
def ring(S, points, r, colour, made=METAL):
    for a, b in zip(points, points[1:]):
        S.add(capsule(a, b, r), colour, made)


def grip(S, hand, bottom, colour, made, top=58., half=15., depth=24., lean=-20.):
    """What the fist holds, from above it to where it shows below."""
    f = hand.frame()
    k = hand.scale
    o = [(118, top), (118 + 2 * depth, top), (118 + 2 * depth + lean, bottom), (118 + lean, bottom)]
    S.add(prism(f, [(s * k, t * k) for s, t in o], half * k, 8 * k, hand.b[2] + 5 * k), colour, made)


def pistol(hand, shift, slide, frame):
    """The Beretta: an open slide over its barrel."""
    f = Frame((47 + shift[0], 84 + shift[1]))
    S = Solid(3.)
    dark = tuple(.6 * c for c in frame)
    S.add(prism(f, [(4, 42), (4, 72), (14, 80), (326, 80), (334, 74), (334, 42)], 23, 5), slide, METAL)
    S.cut(block(f, (118, 292), (64, 96), 15, 2))
    for s in range(6):
        for z in (-23, 23):
            S.cut(block(f, (18 + 9 * s, 21.5 + 9 * s), (46, 78), 2.2, .5, z))
    S.add(rod(f.at(96, 62), f.at(344, 62), 11.5), (150, 148, 150), METAL)
    S.cut(rod(f.at(330, 62), f.at(352, 62), 7))
    S.add(prism(f, [(0, 16), (-6, 40), (322, 40), (322, 24), (300, 14), (170, 14), (150, 4), (40, 4)], 18, 4), frame, METAL)
    S.add(prism(f, [(-16, 50), (-22, 66), (-8, 70), (6, 54)], 6, 2), dark, METAL)
    S.add(block(f, (12, 22), (76, 87), 9, 1.5), dark, METAL)
    S.add(block(f, (312, 322), (76, 87), 3.5, 1), dark, METAL)
    S.add(block(f, (52, 82), (38, 48), 25, 2), dark, METAL)
    guard = [(170, 16), (176, -6), (168, -30), (140, -40), (104, -36), (88, -14)]
    ring(S, [f.at(*p) for p in guard], 5, frame)
    ring(S, [f.at(124, 8), f.at(118, -10), f.at(126, -26)], 4.5, dark)
    grip(S, hand, -84, dark, LEATHER)
    return [S]


def magnum(hand, shift, steel, wood):
    """The Colt Python."""
    f = Frame(shift)
    S = Solid(3.2)
    dark = tuple(.55 * c for c in steel)
    S.add(prism(f, [(96, 52), (92, 118), (128, 158), (160, 166), (322, 166), (322, 62), (300, 46), (150, 42)], 17, 5), steel, METAL)
    S.cut(block(f, (196, 302), (58, 148), 40, 2))
    S.add(rod(f.at(200, 103), f.at(298, 103), 44, 4), steel, METAL)
    for k in range(6):
        a = np.pi / 3 * k + .5
        S.cut(capsule(f.at(244, 103 + 49 * np.cos(a), 49 * np.sin(a)), f.at(310, 103 + 49 * np.cos(a), 49 * np.sin(a)), 11))
    S.add(rod(f.at(310, 142), f.at(512, 142), 19), steel, METAL)
    S.cut(rod(f.at(498, 142), f.at(520, 142), 9))
    S.add(rod(f.at(316, 112), f.at(496, 112), 14, 6), steel, METAL, 8)
    S.add(block(f, (300, 508), (156, 172), 7, 2), steel, METAL)
    for s in range(3):
        S.cut(block(f, (340 + 50 * s, 364 + 50 * s), (162, 168), 12, 2))
    S.add(prism(f, [(470, 168), (498, 184), (506, 184), (506, 168)], 4, 1), dark, METAL)
    S.add(prism(f, [(74, 148), (64, 168), (80, 170), (112, 146), (104, 122)], 7, 2), dark, METAL)
    ring(S, [f.at(*p) for p in [(262, 48), (262, 20), (246, 2), (214, 0), (182, 10), (170, 40)]], 5.5, steel)
    ring(S, [f.at(212, 46), f.at(206, 26), f.at(216, 10)], 5, dark)
    grip(S, hand, -92, wood, LEATHER, top=52, half=17, lean=-30)
    return [S]


def shotgun(hand, shift, steel, wood):
    f = Frame((24 + shift[0], 195 + shift[1]), (.512, .859), (.859, -.512))
    S = Solid(5.)
    dark = tuple(.6 * c for c in steel)

    def grain(P, N):
        q = f.local(P)
        g = np.sin(q[:, 1] * .22 + 2.2 * np.sin(q[:, 0] * .011) + q[:, 2] * .05) * np.sin(q[:, 1] * .09 + q[:, 0] * .004)
        return np.array(wood, float) * (1 + .22 * g[:, None])
    S.add(prism(f, [(-600, -196), (-608, 36), (-250, 34), (-120, 52), (-20, 102), (40, 102), (40, 6), (-70, -26), (-210, -74)], 27, 16), grain, LEATHER)
    S.add(block(f, (-616, -594), (-194, 36), 27, 6), (22, 20, 20), CLOTH)
    S.add(prism(f, [(-14, 4), (-10, 96), (26, 120), (352, 120), (352, 4)], 28, 7), steel, METAL)
    S.cut(block(f, (150, 250), (62, 104), 5, 2, 30))
    S.cut(block(f, (150, 250), (62, 104), 5, 2, -30))
    S.add(rod(f.at(340, 92), f.at(1044, 92), 23), steel, METAL)
    S.cut(rod(f.at(1026, 92), f.at(1060, 92), 15))
    S.add(rod(f.at(340, 40), f.at(972, 40), 20, 6), dark, METAL)
    S.add(block(f, (946, 962), (30, 92), 9, 3), steel, METAL)
    S.add(capsule(f.at(1028, 117), f.at(1028, 120), 6), (150, 130, 80), METAL)
    S.add(block(f, (566, 920), (-28, 62), 42, 24), grain, LEATHER)
    for k in range(13):
        s = 592 + 25 * k
        for z in (-46, 46):
            S.cut(rod(f.at(s, -12, z), f.at(s, 50, z), 7.5))
    ring(S, [f.at(*p) for p in [(150, 6), (150, -30), (128, -52), (78, -56), (44, -44), (22, -8)]], 6.5, dark)
    ring(S, [f.at(92, 6), f.at(86, -18), f.at(96, -38)], 5.5, dark)
    return [S]


def launcher(hand, steel):
    """The grenade launcher: a drum between the grip and a wide barrel."""
    f = Frame((228, 482), (.4906, .8713), (.8713, -.4906))
    S = Solid(5.)
    dark, light = tuple(.55 * c for c in steel), tuple(1.25 * c for c in steel)
    S.add(prism(f, [(-412, 10), (-412, 78), (-392, 92), (-262, 92), (-262, -46), (-292, -52), (-340, 0)], 31, 8), steel, METAL)
    S.add(rod(f.at(-262, 4), f.at(-6, 4), 84, 8), steel, METAL)
    for k in range(6):
        a = np.pi / 3 * k
        S.cut(capsule(f.at(-222, 4 + 92 * np.cos(a), 92 * np.sin(a)), f.at(-46, 4 + 92 * np.cos(a), 92 * np.sin(a)), 21))
    S.add(rod(f.at(-272, 4), f.at(-250, 4), 88, 4), dark, METAL)
    S.add(rod(f.at(-18, 4), f.at(6, 4), 88, 4), dark, METAL)
    S.add(rod(f.at(0, 44), f.at(691, 44), 37, 3), steel, METAL)
    for s, w in ((150, 26), (330, 26), (655, 36)):
        S.add(rod(f.at(s, 44), f.at(s + w, 44), 43, 4), light if s > 600 else dark, METAL)
    S.cut(rod(f.at(560, 44), f.at(720, 44), 28))
    S.add(block(f, (-380, 640), (84, 94), 8, 2), dark, METAL)
    S.add(prism(f, [(610, 90), (636, 116), (650, 116), (650, 90)], 4, 1), dark, METAL)
    S.add(block(f, (-240, -222), (88, 122), 12, 3), dark, METAL)
    h = hand.frame()
    ring(S, [np.array([*h.at(*p)[:2], 0.]) for p in [(262, 76), (270, 30), (250, 4), (206, 6), (176, 30)]], 6, dark)
    grip(S, hand, -80, dark, LEATHER, top=72)
    return [S]


def rocket(hand, scale, green, steel):
    """The four-tube rocket launcher."""
    k = scale
    f = Frame((335, -357) if k == 1 else (353.5, -370), (-.324, .946), (.946, .324))
    S = Solid(9.)
    dark = tuple(.5 * c for c in green)
    half = 154 * (1 + (k - 1) * .11)
    S.add(block(f, (0, 1348), (-half, half), half, 16), green, PLAIN)
    for s in (26, 1290):
        S.add(block(f, (s, s + 36), (-half - 7, half + 7), half + 7, 12), dark, PLAIN)
    for s in (420, 900):
        S.add(block(f, (s, s + 34), (-half - 6, half + 6), half + 6, 8), dark, PLAIN)
    for a in (-62, 62):
        for b in (-62, 62):
            S.add(rod(f.at(-398, a, b), f.at(30, a, b), 61, 5), steel, METAL)
            S.add(rod(f.at(-398, a, b), f.at(-376, a, b), 66, 4), steel, METAL)
            S.cut(rod(f.at(-420, a, b), f.at(-300, a, b), 50))
            S.cut(rod(f.at(1270, a * 1.1, b * 1.1), f.at(1400, a * 1.1, b * 1.1), 54))
    S.add(block(f, (200, 420), (half, half + 46), 26, 8), dark, METAL)                     # the sight
    S.add(rod(f.at(190, half + 52), f.at(430, half + 52), 24), dark, METAL)
    S.add(prism(f, [(1066, -half + 8), (1150, -half + 8), (1136, -352), (1070, -352)], 30, 12), dark, LEATHER)
    T = Solid(4.)
    h = hand.frame()
    T.add(prism(f, [(470, -half + 6), (900, -half + 6), (860, -half - 34), (500, -half - 34)], 24, 8), dark, METAL)
    grip(T, hand, -70, tuple(.8 * c for c in dark), LEATHER, top=110)
    q = hand.scale
    ring(T, [h.at(s * q, t * q) for s, t in [(262, 90), (274, 40), (250, 6), (206, 6), (180, 30)]], 6 * q, dark)
    return [S, T]


def flamethrower(hand):
    steel, dark, red = (66, 66, 76), (26, 26, 32), (74, 14, 14)
    f = Frame((9, -50), (.3155, .949), (.949, -.3155))
    S = Solid(5.)
    S.add(prism(f, [(0, 8), (0, 112), (20, 126), (720, 126), (752, 110), (752, 6), (720, 0)], 32, 9), steel, METAL)
    S.cut(block(f, (230, 690), (44, 92), 6, 3, 32))
    S.cut(block(f, (230, 690), (44, 92), 6, 3, -32))
    a, b = f.at(730, 60), f.at(1186, 16)
    S.add(rod(a, b, 27), dark, METAL)
    u = unit(b - a)
    across = np.cross(u, [0, 0, 1.])
    T = Solid(4.5)
    T.add(rod(a, b, 44, 4), steel, METAL)
    T.cut(rod(a - u * 20, b + u * 20, 36))
    for k in range(7):
        for j in range(6):
            w = np.pi / 3 * (j + .5 * (k % 2))
            out = across * np.cos(w) + np.array([0, 0, 1.]) * np.sin(w)
            p = a + u * (46 + 61 * k)
            T.cut(rod(p + out * 20, p + out * 60, 17))
    S.add(rod(b - u * 12, b + u * 26, 50, 5), steel, METAL)
    S.add(rod(b + u * 20, b + u * 150, 36, 4), steel, METAL)
    S.cut(rod(b + u * 110, b + u * 170, 27))
    S.add(block(f, (150, 560), (126, 142), 9, 3), dark, METAL)
    c, d = np.array([-412, 532, -3.]), np.array([70, 383, -3.])
    v = unit(d - c)
    S.add(rod(c + v * 92, d - v * 130, 80, 10), red, METAL)
    for p, q in ((c, c + v * 100), (d - v * 140, d - v * 40)):
        S.add(rod(p, q, 84, 10), (92, 92, 104), METAL)
    S.add(rod(d - v * 60, d + v * 60, 36, 8), (92, 92, 104), METAL)
    h, k = hand.frame(), hand.scale
    ring(S, [h.at(s * k, t * k) for s, t in [(262, 90), (274, 40), (250, 6), (206, 6), (180, 30)]], 7, dark)
    grip(S, hand, -80, dark, LEATHER, top=80)
    return [S, T]


def knife(hand, way, blade, handle):
    """A combat knife; `way` is the side of the hand its blade leaves."""
    if way < 0:
        f = Frame((20, 173), (-1, -.06), (.06, -1))
        reach, z = 445, 9
    else:
        f = Frame((-30, 169), (1, .05), (-.05, 1))
        reach, z = 503, 14
    guard = reach * .26
    S = Solid(2.6)
    S.add(prism(f, [(-112, -22), (-112, 24), (guard, 20), (guard, -20)], 15, 9, z), handle, LEATHER)
    for k in range(4):
        S.cut(rod(f.at(-96 + 14 * k, -40, z + 17), f.at(-96 + 14 * k, 40, z + 17), 3))
        S.cut(rod(f.at(-96 + 14 * k, -40, z - 17), f.at(-96 + 14 * k, 40, z - 17), 3))
    S.add(block(f, (-124, -108), (-24, 26), 16, 5, z), blade, METAL)
    S.add(block(f, (guard - 6, guard + 9), (-62, 58), 15, 5, z), handle, METAL)
    edge = prism(f, [(guard, -30), (guard, 34), (reach * .6, 38), (reach * .84, 26), (reach, -6), (reach * .9, -24), (reach * .7, -32)], 30, .5, z)

    def wedge(P):
        q = f.local(P)
        thick = np.interp(q[..., 1], [-32, -6, 4, 38], [6.5, 6.5, 5.5, .9])
        return np.maximum(edge[0](P), np.abs(q[..., 2] - z) - thick)
    S.add((wedge, edge[1], edge[2]), lambda P, N: np.where(f.local(P)[:, 1:2] > 6, 1.25, .8) * np.array(blade, float), METAL)
    return [S]


def squad_gun(hand):
    """The Minimi of a finished game."""
    steel, dark, green = (34, 34, 42), (20, 20, 26), (40, 62, 46)
    f = Frame((152, -52), (.283, .959), (.959, -.283))
    S = Solid(6.)
    p = lambda *q: [tuple(f.local(np.array([x, y, 0.]))[:2]) for x, y in q]
    S.add(prism(f, p((-149, -470), (110, -537), (150, -330), (232, -60), (96, -36), (20, -290)), 34, 14), dark, CLOTH)
    S.add(prism(f, p((48, -40), (258, -74), (388, 380), (232, 480)), 52, 10), steel, METAL)
    S.add(prism(f, p((158, 420), (350, 396), (494, 892), (340, 930)), 46, 16), dark, CLOTH)
    for k in range(6):
        s = 560 + 62 * k
        for z in (-50, 50):
            S.cut(block(f, (s, s + 34), (20, 80), 10, 4, z))
    a, b = np.array([415, 905, 0.]), np.array([582, 1290, 0.])
    u = unit(b - a)
    S.add(rod(a - u * 60, b, 19), steel, METAL)
    S.add(rod(b - u * 70, b + u * 4, 27, 4), dark, METAL)
    S.cut(rod(b - u * 30, b + u * 20, 11))
    S.add(rod(a + u * 10 + [-40, 14, 0], a + u * 230 + [-40, 14, 0], 12), dark, METAL)
    S.add(prism(f, p((-92, 420), (-52, 540), (242, 434), (202, 312)), 150, 12, -8), green, PLAIN)
    S.add(block(f, (120, 330), (100, 124), 14, 4), dark, METAL)
    h, k = hand.frame(), hand.scale
    grip(S, hand, -70, dark, LEATHER, top=90)
    ring(S, [h.at(s * k, t * k) for s, t in [(262, 90), (274, 40), (250, 6), (206, 6), (180, 30)]], 7, dark)
    return [S]


def special(hand):
    """The rocket tube of the last battle."""
    drab, dark = (62, 62, 50), (34, 34, 30)
    f = Frame((124, 16))
    S = Solid(5.)
    S.add(rod(f.at(0, 0), f.at(452, 0), 58, 6), drab, PLAIN)
    for s in (0, 150, 300, 424):
        S.add(rod(f.at(s, 0), f.at(s + 28, 0), 64, 6), dark, PLAIN)
    S.cut(rod(f.at(-30, 0), f.at(120, 0), 48))
    S.add(rod(f.at(440, 0), f.at(518, 0), 15, 6), dark, METAL)
    h, k = hand.frame(), hand.scale
    S.add(block(h, (132 * k, 190 * k), (-112 * k, 60 * k), 20 * k, 8, 0), dark, LEATHER)
    return [S]


def radio(hand):
    """The set Brad calls on."""
    case, dark = (34, 46, 36), (18, 20, 19)
    f = Frame((-99, 78), (.81, .586), (-.586, .81))
    S = Solid(2.6)
    S.add(block(f, (0, 183), (-34, 34), 17, 6, 8), case, LEATHER)
    S.add(block(f, (104, 172), (-26, 26), 18.5, 4, 8), dark, PLAIN)
    for k in range(6):
        S.cut(block(f, (110 + 10 * k, 114 + 10 * k), (-20, 20), 3, .5, 27))
    S.add(block(f, (24, 90), (-36, -30), 9, 2, 8), dark, PLAIN)               # the key at its side
    S.add(rod(f.at(178, 20, 8), f.at(196, 20, 8), 9), dark, PLAIN)
    S.add(rod(f.at(178, -16, 8), f.at(192, -16, 8), 10), dark, PLAIN)
    S.add(capsule(f.at(190, 20, 8), f.at(300, 20, 8), 6, 4), dark, PLAIN)
    return [S]


def models():
    chris = lambda **k: Hand("chris", 1.31, **k)
    jill = lambda **k: Hand("jill", **k)
    blued, grey, python = (52, 54, 64), (92, 90, 96), (158, 154, 156)
    # w00, w10 and w30 hold the same pistols again; the game uses these for them
    yield "w02", lambda: (chris(), lambda h: pistol(h, (14, 75), blued, (40, 41, 48)))
    yield "w12", lambda: (jill(), lambda h: pistol(h, (0, 0), grey, (70, 69, 74)))
    yield "w32", lambda: (Hand("rebecca"), lambda h: pistol(h, (0, 0), grey, (70, 69, 74)))
    yield "w01", lambda: (chris(trigger=False), lambda h: knife(h, 1, (176, 172, 172), (34, 34, 42)))
    yield "w11", lambda: (jill(trigger=False), lambda h: knife(h, -1, (170, 174, 174), (38, 39, 40)))
    yield "w03", lambda: (chris(), lambda h: shotgun(h, (0, 55), (44, 44, 54), (62, 26, 18)))
    yield "w13", lambda: (jill(), lambda h: shotgun(h, (0, 0), (46, 48, 48), (88, 54, 36)))
    yield "w04", lambda: (chris(), lambda h: magnum(h, (17, 77), python, (84, 34, 28)))
    yield "w14", lambda: (jill(), lambda h: magnum(h, (0, 0), python, (96, 38, 30)))
    yield "w05", lambda: (chris(), flamethrower)
    yield "w16", lambda: (jill(), lambda h: launcher(h, (78, 78, 78)))
    yield "w07", lambda: (chris(turn=18.9, place=(-10, 0, 0)), lambda h: rocket(h, 1.31, (30, 50, 34), (168, 162, 160)))
    yield "w17", lambda: (jill(turn=18.9, place=(-4, 2, 0)), lambda h: rocket(h, 1., (28, 46, 31), (162, 158, 152)))
    yield "w08", lambda: (chris(turn=-14.5, place=(1, 3, 0)), squad_gun)
    yield "w1b", lambda: (jill(trigger=False), radio)
    yield "w18", lambda: (chris(), special)


def bright_spot(tex):
    """A light, even place of the page; the tones are measured against it."""
    from scipy.ndimage import uniform_filter
    t = tex[..., :3].astype(float)
    r = max(3, tex.shape[0] // 64)
    mean = np.stack([uniform_filter(t[..., c], 2 * r + 1) for c in range(3)], -1)
    var = np.stack([uniform_filter(t[..., c] ** 2, 2 * r + 1) for c in range(3)], -1) - mean ** 2
    good = mean.min(-1) - 2 * np.sqrt(np.maximum(var, 0)).max(-1)
    good[:r] = good[-r:] = 0
    good[:, :r] = 0
    good[:, tex.shape[1] // 2 - r:] = 0              # the first palette's half
    y, x = np.unravel_index(good.argmax(), good.shape)
    return np.array([(x + .5) / tex.shape[1], (y + .5) / tex.shape[0]]), mean[y, x]


def build(stem):
    hand, weapon = dict(models())[stem]()
    page = {"chris": "char10", "jill": "char11", "rebecca": "char13"}[hand.who]
    _, tex = reborn.picture(page)
    path = next(p for p in PLAYERS.iterdir() if p.name.lower() == stem + ".emw")
    data = path.read_bytes()
    table = struct.unpack_from("<I", data, len(data) - 4)[0] + 12
    bind = np.zeros((1, 3, 4), "<f4")
    bind[0, :, :3] = np.diag([1., -1, 1])
    uv, light = bright_spot(tex)
    subs = []
    for solid in [hand.solid(), *weapon(hand)]:
        V, F, N, colour, made = solid.mesh()
        for first in range(0, len(F), 20000):      # 16-bit corners
            used, f = np.unique(F[first:first + 20000], return_inverse=True)
            v = np.zeros(len(used), reborn.V)
            v["p"], v["n"], v["uv"] = V[used], N[used], uv
            v["w"][:, 0] = 1
            subs.append(dict(part=0, el=0, v=v, f=f.reshape(-1, 3), mat=made[used],
                             tone=np.clip(colour[used] / light, 0, 4)))
    return dict(ver=4, J=1, tab=table, bind=bind, virt=b"", K=0, subs=subs), tex


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("weapons", nargs="*")
    ap.add_argument("--out", type=Path, default=reborn.SOURCE / "reborn")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for stem in args.weapons or [n for n, _ in models()]:
        m, _ = build(stem)
        target = args.out / f"{stem}.r1skin"
        part = target.with_suffix(".tmp")
        reborn.write(part, m)
        os.replace(part, target)
        print(stem, "triangles", sum(len(s["f"]) for s in m["subs"]))


if __name__ == "__main__":
    main()
