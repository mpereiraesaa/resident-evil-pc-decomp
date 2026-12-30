#!/usr/bin/env python3
"""Redraw the game's small sheets of letters at eight times their size.

    build/room3d-tools-venv/bin/python tools/hd_font.py [--preview OUT.png]

`Data/fontus.tim` holds letters of 8x14 and 8x8 pixels, `Data/Font03t.tim` the
number panel's, and `t_press.tim` / `t_start.tim` the title screen's words. The
new sheets keep every cell where it was, and each letter
fills the same box of pixels as the old one, so all text keeps its place and
length. Letters are drawn from an open Courier-style face; symbols and the
panel's signs are traced from the original pixels. The result goes through the
game's hash-named HD textures: assets/hd-backgrounds/hires/misc/<hash>.webp.
Delete those files, or set RE1_HD_FONT=0, for the original text.
"""
import argparse
import io
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from room3d_storage import atomic_write_bytes

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "assets/USA/Data"
OUTPUT = ROOT / "assets/hd-backgrounds/hires/misc"
SLAB = "/usr/share/fonts/opentype/urw-base35/NimbusMonoPS-Regular.otf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
S = 8                                        # new pixels to an old one
OVER = 3                                     # drawn this much larger, then averaged
INK, EDGE = (222, 222, 206), (49, 49, 74)    # palette entries 1 and 8

# The 8x14 sheet, 18 to a row from v=28 (src/game/PrintText.cpp). A space is a
# cell the tracing draws: dots, bars and signs.
GAME = ("            012345" "6789     ? ABCDEFG" "HIJKLMNOPQRSTUVWXY" "Z(/)   abcdefghijk"
        "lmnopqrstuvwxyzÄäÖ" "öÜüßÀàÂâÈèÉéÊêÏïÎî" "ÔôÙùÛûÇç          ")
ASCII = {chr(c): (c - 32) for c in range(33, 127) if chr(c) not in "@\\^~"}
ASCII["©"], ASCII["¥"] = 32, 60


def read_tim(path):
    """Palette indices and 16-bit palette of a 4-bit TIM with one palette."""
    data = path.read_bytes()
    palette = np.frombuffer(data, "<u2", 16, 20)
    words, height = np.frombuffer(data, "<u2", 2, 60)
    packed = np.frombuffer(data, np.uint8, int(words) * 2 * int(height), 64)
    pixels = np.stack([packed & 15, packed >> 4], 1).reshape(int(height), int(words) * 4)
    return pixels, palette


def sheet_hash(pixels, palette):
    """The name MarniLoadClassicHdPixels looks for."""
    colour = palette[pixels].astype(np.uint32)
    channels = [(colour >> 10 & 31) << 3, (colour >> 5 & 31) << 3, (colour & 31) << 3,
                np.where(colour & 0x7FFF, 255, 0)]
    return f"{zlib.crc32(np.stack(channels, -1).astype(np.uint8).tobytes()):08X}"


def ink_of(pixels, palette):
    """How much of each old pixel is letter: entries 1-7 fade from light to dark."""
    light = (palette[pixels] & 31).astype(float) / 27
    return np.where((pixels >= 1) & (pixels <= 7), light, 0)


def trace(coverage):
    """Old pixels as smooth shapes, S times as large."""
    big = ndimage.zoom(np.pad(coverage, 2, mode="edge"), S, order=3, mode="nearest", grid_mode=True)
    big = ndimage.gaussian_filter(big, S * .22)[2 * S:-2 * S, 2 * S:-2 * S]
    return np.clip((big - .42) * S * .55 + .5, 0, 1)


def trace_cells(coverage, top, cell, joined=()):
    """trace(), each cell by itself so none leaves a speck in the next. `joined`
    names cells that carry on into their neighbour (the long bar)."""
    whole = trace(coverage)
    wide, high = cell
    for v in range(top, coverage.shape[0] - high + 1, high):
        for u in range(0, coverage.shape[1] - wide + 1, wide):
            if (v, u) not in joined:
                own = np.pad(coverage[v:v + high, u:u + wide], 2)
                whole[v * S:(v + high) * S, u * S:(u + wide) * S] = trace(own)[2 * S:-2 * S, 2 * S:-2 * S]
    return whole


def box_of(ink, floor=.3):
    """x0, y0, x1, y1 of a cell's letter in old pixels, or None."""
    ys, xs = np.nonzero(ink >= floor)
    return (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1) if len(xs) else None


def letter(text, face, box, shape, weight):
    """`text` stretched into `box`, with every stroke `weight` old pixels wide,
    or as wide as the face has it (None)."""
    k = S * OVER
    # The even-width face puts a dot in its zero and bars on its I.
    if face == SANS and (text == "0" or text == "I" and box[2] - box[0] < 2.5):
        face = SANS.replace("SansMono", "Sans")
    font = ImageFont.truetype(face, 400)
    left, top, right, bottom = font.getbbox(text)
    plain = Image.new("L", (right - left, bottom - top))
    ImageDraw.Draw(plain).text((-left, -top), text, 255, font)
    plain = plain.crop(plain.getbbox())      # without the face's own side margins
    x0, y0, x1, y1 = (v * k for v in box)
    # A thin copy is fitted first and then thickened evenly: stretching alone
    # would make a narrow letter's uprights thinner than its bars.
    thin = .45 * k
    grow = max(0., (weight * k - thin) / 2) if weight else 0.
    wide, high = max(2, round(x1 - x0 - 2 * grow)), max(2, round(y1 - y0 - 2 * grow))
    fitted = np.asarray(plain.resize((wide, high), Image.LANCZOS)) > 110
    canvas = np.zeros((shape[0] * k, shape[1] * k), bool)
    oy, ox = round(y0 + grow), round(x0 + grow)
    canvas[oy:oy + high, ox:ox + wide] = fitted
    canvas = ndimage.distance_transform_edt(~canvas) <= grow
    return canvas.reshape(shape[0] * S, OVER, shape[1] * S, OVER).mean((1, 3))


def sign(kind, box, shape, weight=1.1):
    """A pad button (triangle, ring, cross or square) or a full stop."""
    k = S * OVER
    half = weight / 2
    x0, y0, x1, y1 = box[0] + half, box[1] + half, box[2] - half, box[3] - half
    y, x = (np.mgrid[0:shape[0] * k, 0:shape[1] * k] + .5) / k
    if kind == ".":                          # a full stop filling its box
        middle = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        far = np.hypot(x - middle[0], y - middle[1]) + half - (box[2] - box[0]) / 2
    elif kind == "o":
        a, b = (x1 - x0) / 2, (y1 - y0) / 2
        u, v = x - (x0 + x1) / 2, y - (y0 + y1) / 2
        r = np.hypot(u / a, v / b)
        far = np.abs(r - 1) * r / np.maximum(np.hypot(u / a**2, v / b**2), 1e-6)
    else:
        mid = (x0 + x1) / 2
        lines = {"^": [(mid, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, mid, y0)],
                 "x": [(x0, y0, x1, y1), (x1, y0, x0, y1)],
                 "#": [(x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)]}[kind]
        far = np.full(x.shape, 99.)
        for ax, ay, bx, by in lines:
            t = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax)**2 + (by - ay)**2), 0, 1)
            far = np.minimum(far, np.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)))
    return (far <= half).reshape(shape[0] * S, OVER, shape[1] * S, OVER).mean((1, 3))


def edge_of(ink):
    """The dark line round a letter, one old pixel wide."""
    far = ndimage.distance_transform_edt(ink < .5)
    return np.maximum(ink, np.clip(S * 1.0 - far + .5, 0, 1))


def redraw_game_font(pixels, palette):
    """(ink, alpha) of the new fontus sheet."""
    old = ink_of(pixels, palette)
    ink, alpha = [np.zeros((pixels.shape[0] * S, pixels.shape[1] * S)) for _ in range(2)]
    bar = [(28 + 6 * 14, column * 8) for column in (15, 16)]
    # The small letters, the letters, and the row of pad buttons.
    for first, last, right, cell in ((0, 24, 256, (8, 8)), (28, 140, 144, (8, 14)), (140, 154, 168, (14, 14))):
        for sheet, source in ((ink, old), (alpha, (pixels != 0).astype(float))):
            sheet[first * S:last * S, :right * S] = trace_cells(source[first:last, :right], 0, cell,
                                                                [(v - first, u) for v, u in bar])

    def put(u, v, new, outlined=True):
        part = np.s_[v * S:v * S + new.shape[0], u * S:u * S + new.shape[1]]
        ink[part] = new
        alpha[part] = edge_of(new) if outlined else new

    for text, index in ASCII.items():                       # 8x8, no dark line
        u, v = index % 32 * 8, index // 32 * 8
        box = box_of(old[v:v + 8, u:u + 8])
        if box and text not in ".:;,'-_=|!`":
            put(u, v, letter(text, SANS, box, (8, 8), .95), False)
    for index, text in enumerate(GAME):
        u, v = index % 18 * 8, 28 + index // 18 * 14
        box = box_of(old[v:v + 14, u:u + 8])
        if box and text != " ":
            put(u, v, letter(text, SLAB, box, (14, 8), 1.15))
    for index, big, small in ((3, "L", "2"), (4, "R", "2"), (5, "L", "1"), (6, "R", "1")):
        put(index * 8, 28, np.maximum(letter(big, SLAB, (0, 1, 4.7, 11), (14, 8), 1.),
                                      letter(small, SLAB, (5.2, 5, 7.9, 11), (14, 8), .75)))
    for index, kind in ((7, "^"), (8, "o"), (9, "x"), (10, "#")):
        put(index * 8, 28, sign(kind, box_of(old[28:42, index * 8:index * 8 + 8]), (14, 8)))
    for index, big in enumerate("STAR", 116):               # S.T.A.R.S. as single cells
        u, v = index % 18 * 8, 28 + index // 18 * 14
        box = box_of(old[v:v + 14, u:u + 6])
        put(u, v, np.maximum(letter(big, SLAB, (box[0], box[1], 6.1, box[3]), (14, 8), 1.15),
                             sign(".", (6.6, box[3] - 1.3, 7.9, box[3]), (14, 8))))
    row = 140
    for index, (big, small) in enumerate(("L2", "R2", "L1", "R1")):
        put(index * 14, row, np.maximum(letter(big, SLAB, (1, 1, 7.5, 11), (14, 14), 1.15),
                                        letter(small, SLAB, (8.6, 5, 13, 11), (14, 14), 1.)))
    for index, kind in enumerate("^ox#", 4):
        put(index * 14, row, sign(kind, box_of(old[row:row + 14, index * 14:index * 14 + 14]), (14, 14)))
    for index, big in enumerate("URDL", 8):
        put(index * 14, row, np.maximum(letter(big, SLAB, (1, 1, 10, 11), (14, 14), 1.15),
                                        sign(".", (11, 9.2, 12.8, 11), (14, 14))))
    return ink, alpha


def redraw_panel_font(pixels, palette):
    """(ink, alpha) of the new Font03t sheet: arrows, underlined and ringed digits."""
    old = ink_of(pixels, palette)
    ink, alpha = trace(old), trace((pixels != 0).astype(float))
    for size, weight, rows in ((8, .95, ((0, 4, "0123456789"), (8, 3, "123456789"))),
                               (14, 1.15, ((28, 4, "01234"), (42, 0, "56789"), (56, 1, "12345678"), (70, 0, "9")))):
        for v, first, digits in rows:
            for column, digit in enumerate(digits, first):
                u = column * size
                ringed = v == 8 or v >= 56
                high = size if ringed else size * 11 // 14  # above the underline
                box = box_of(old[v:v + high, u:u + size])
                ink[v * S:(v + high) * S, u * S:(u + size) * S] = letter(digit, SANS, box, (high, size), weight)
                if size == 14 and not ringed:
                    cell = np.s_[v * S:(v + size) * S, u * S:(u + size) * S]
                    alpha[cell] = edge_of(ink[cell])
    return ink, np.maximum(ink, alpha)


COPYRIGHT = (["©", *"CAPCOMCO.,", "LT", *"D.1996,1997,"], ["©", *"CAPCOMU.S.A.,INC.1996,97ALLRIGHTSRESERVED."])
MENU = ("NEWGAME", "LOADGAME")


def redraw_title(pixels, palette, first):
    """RGBA of the title's words. Every letter stands free of the next, so the
    old sheet gives each one's box. `first` is the top line."""
    lines = [first, *COPYRIGHT, *MENU, *COPYRIGHT, *MENU, *COPYRIGHT]
    used = pixels != 0
    alpha = np.zeros((used.shape[0] * S, used.shape[1] * S))
    shade = np.zeros((*alpha.shape, 3))
    tops = np.nonzero(np.diff(np.pad(used.any(1), 1).astype(int)))[0].reshape(-1, 2)
    assert len(tops) == len(lines), "another release's title sheet"
    for (top, end), line in zip(tops, lines):
        part = used[top:end]
        runs = np.nonzero(np.diff(np.pad(part.any(0), 1).astype(int)))[0].reshape(-1, 2)
        assert len(runs) == len(line), "another release's title sheet"
        entry = 1 if (pixels[top:end] == 1).any() else 2        # chosen or dimmed
        colour = [(int(palette[entry]) >> s & 31) * 255 / 31 for s in (0, 5, 10)]
        shade[max(0, top - 2) * S:(end + 2) * S] = colour
        for (left, right), text in zip(runs, line):
            if text in ".,":
                dot = trace(np.pad(part[:, left:right].astype(float), 1))[S:-S, S:-S]
                alpha[top * S:end * S, left * S:right * S] = dot
                continue
            x0, y0, x1, y1 = box_of(part[:, left:right].astype(float))
            big = end - top == 11
            slim = .4 if x1 - x0 <= 2 else 0.               # I and 1, or they fade beside the rest
            new = letter(text, BOLD if big else SANS, (x0 + 1 - slim, y0, x1 + 1 + slim, y1),
                         (end - top, right - left + 2), None if big else 1. + slim)
            spot = np.s_[top * S:end * S, max(0, left - 1) * S:(right + 1) * S]
            alpha[spot] = np.maximum(alpha[spot], new[:, -alpha[spot].shape[1]:] if left < 1 else
                                     new[:, :alpha[spot].shape[1]])
    return np.dstack([shade, alpha * 255]).round().astype(np.uint8)


def picture(ink, alpha, plain_rows=0):
    """RGBA. Clear pixels keep the colour beside them, so filtering adds no halo."""
    colour = np.array(EDGE) + (np.array(INK) - EDGE) * ink[..., None]
    colour[:plain_rows] = INK
    return np.dstack([colour, alpha * 255]).round().astype(np.uint8)


def sheets():
    """{hash: RGBA} for every sheet."""
    game, game_palette = read_tim(DATA / "fontus.tim")
    panel, panel_palette = read_tim(DATA / "font03t.tim")
    press, press_palette = read_tim(DATA / "t_press.tim")
    start, start_palette = read_tim(DATA / "t_start.tim")
    return {
        sheet_hash(press, press_palette): redraw_title(press, press_palette, "PRESSANYBUTTON"),
        sheet_hash(start, start_palette): redraw_title(start, start_palette, "PRESSSTARTBUTTON"),
        sheet_hash(game, game_palette): picture(*redraw_game_font(game, game_palette), 24 * S),
        sheet_hash(panel, panel_palette): picture(*redraw_panel_font(panel, panel_palette)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--preview", type=Path, help="write the sheets over grey here, install nothing")
    args = parser.parse_args()
    for number, (name, rgba) in enumerate(sheets().items()):
        image = Image.fromarray(rgba, "RGBA")
        if args.preview:
            back = Image.new("RGBA", image.size, (70, 90, 110, 255))
            back.alpha_composite(image)
            back.convert("RGB").save(args.preview.with_stem(f"{args.preview.stem}{number}"))
            continue
        data = io.BytesIO()
        image.save(data, "WEBP", lossless=True, exact=True, method=6)
        OUTPUT.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(OUTPUT / f"{name}.webp", data.getvalue())
        print(f"{name}.webp {image.width}x{image.height} {len(data.getvalue()) // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
