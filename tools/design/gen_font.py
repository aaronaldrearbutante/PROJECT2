"""Generate WB Round, the project's original LCD font (src/drivers/wb_font.c / .h).

Every glyph is drawn here from straight strokes and elliptical arcs on a grid where the capital height
is 10 units (y = 0 at the top of the capitals, y = 10 on the baseline). Strokes get round ends, and each
pixel's coverage gives one of 16 grey levels (anti-aliasing). Capitals only: the firmware shows
lowercase text as capitals. Character 0x7F is the degree sign. No existing font file is used.

Run:  .venv\\Scripts\\python.exe tools\\design\\gen_font.py      (writes the two C files; deterministic)
"""
from __future__ import annotations

import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEG = "\x7f"


def L(*pts):                       # polyline
    return [tuple(p) for p in pts]


def A(cx, cy, rx, ry, a0, a1, n=None):   # elliptical arc, degrees, y down: (cx + rx cos a, cy + ry sin a)
    n = n or max(8, int(abs(a1 - a0) / 7))
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def DOT(x, y):
    return [(x, y), (x, y)]


# glyph: (width in units, [polylines])
G: dict[str, tuple[float, list]] = {
    "A": (7, [L((0, 10), (3.5, 0), (7, 10)), L((1.3, 6.4), (5.7, 6.4))]),
    "B": (6, [L((0, 0), (0, 10)), L((0, 0), (3.4, 0)) + A(3.4, 2.4, 2.4, 2.4, -90, 90)[1:] + [(0, 4.8)],
              L((0, 4.8), (3.6, 4.8)) + A(3.6, 7.4, 2.6, 2.6, -90, 90)[1:] + [(0, 10)]]),
    "C": (7, [A(3.8, 5, 3.8, 5, 42, 318)]),
    "D": (6.5, [L((0, 0), (0, 10)), L((0, 0), (1.8, 0)) + A(1.8, 5, 4.7, 5, -90, 90)[1:] + [(0, 10)]]),
    "E": (5.5, [L((5.5, 0), (0, 0), (0, 10), (5.5, 10)), L((0, 5), (4.6, 5))]),
    "F": (5.5, [L((5.5, 0), (0, 0), (0, 10)), L((0, 5), (4.6, 5))]),
    "G": (7.5, [A(3.75, 5, 3.75, 5, 0, 318), L((7.5, 5), (4.3, 5))]),
    "H": (6.5, [L((0, 0), (0, 10)), L((6.5, 0), (6.5, 10)), L((0, 5), (6.5, 5))]),
    "I": (0, [L((0, 0), (0, 10))]),
    "J": (5, [L((5, 0), (5, 7.5)) + A(2.5, 7.5, 2.5, 2.5, 0, 180)[1:]]),
    "K": (6, [L((0, 0), (0, 10)), L((6, 0), (0, 6.2)), L((2.3, 3.9), (6, 10))]),
    "L": (5, [L((0, 0), (0, 10), (5, 10))]),
    "M": (8, [L((0, 10), (0, 0), (4, 7), (8, 0), (8, 10))]),
    "N": (6.5, [L((0, 10), (0, 0), (6.5, 10), (6.5, 0))]),
    "O": (8, [A(4, 5, 4, 5, 0, 360)]),
    "P": (6, [L((0, 10), (0, 0), (3.3, 0)) + A(3.3, 2.7, 2.7, 2.7, -90, 90)[1:] + [(0, 5.4)]]),
    "Q": (8, [A(4, 5, 4, 5, 0, 360), L((5.2, 7.6), (8, 10.4))]),
    "R": (6, [L((0, 10), (0, 0), (3.3, 0)) + A(3.3, 2.7, 2.7, 2.7, -90, 90)[1:] + [(0, 5.4)], L((3.1, 5.4), (6, 10))]),
    "S": (6, [A(3, 2.6, 2.9, 2.6, 330, 90), A(3, 7.6, 3, 2.4, 270, 510)]),
    "T": (6, [L((0, 0), (6, 0)), L((3, 0), (3, 10))]),
    "U": (6.5, [L((0, 0), (0, 6.75)) + A(3.25, 6.75, 3.25, 3.25, 180, 0)[1:] + [(6.5, 0)]]),
    "V": (7, [L((0, 0), (3.5, 10), (7, 0))]),
    "W": (10, [L((0, 0), (2.5, 10), (5, 1.5), (7.5, 10), (10, 0))]),
    "X": (6.5, [L((0, 0), (6.5, 10)), L((6.5, 0), (0, 10))]),
    "Y": (7, [L((0, 0), (3.5, 5), (7, 0)), L((3.5, 5), (3.5, 10))]),
    "Z": (6, [L((0, 0), (6, 0), (0, 10), (6, 10))]),
    "0": (6, [A(3, 5, 3, 5, 0, 360)]),
    "1": (6, [L((1.4, 2.1), (3.6, 0), (3.6, 10))]),
    "2": (6, [A(3, 3, 3, 3, 200, 400), L((5.3, 4.93), (0, 10), (6, 10))]),
    "3": (6, [A(3, 2.6, 2.8, 2.6, 210, 450), A(3, 7.6, 3, 2.4, 270, 510)]),
    "4": (6, [L((4.6, 10), (4.6, 0), (0, 7), (6, 7))]),
    "5": (6, [L((5.6, 0), (0.9, 0), (0.6, 4.6)) + A(3, 6.9, 3, 3.1, 228, 510)]),
    "6": (6, [A(3, 7, 3, 3, 0, 360), L((0.2, 6.2), (4.2, 0))]),
    "7": (6, [L((0, 0), (6, 0), (2, 10))]),
    "8": (6, [A(3, 2.6, 2.6, 2.6, 0, 360), A(3, 7.4, 3, 2.6, 0, 360)]),
    "9": (6, [A(3, 3, 3, 3, 0, 360), L((5.8, 3.8), (1.8, 10))]),
    ".": (0, [DOT(0, 10)]),
    ",": (0.6, [L((0.6, 9.6), (0, 11.6))]),
    ":": (0, [DOT(0, 3.6), DOT(0, 10)]),
    ";": (0.6, [DOT(0.6, 3.6), L((0.6, 9.6), (0, 11.6))]),
    "-": (4, [L((0, 6), (4, 6))]),
    "+": (6, [L((0, 5.5), (6, 5.5)), L((3, 2.5), (3, 8.5))]),
    "/": (4, [L((4, 0), (0, 10))]),
    "%": (8, [A(1.6, 2, 1.6, 2, 0, 360), A(6.4, 8, 1.6, 2, 0, 360), L((7, 0), (1, 10))]),
    DEG: (3.4, [A(1.7, 1.7, 1.7, 1.7, 0, 360)]),
    "(": (2.4, [A(5.4, 5, 5.4, 6.2, 128, 232)]),
    ")": (2.4, [A(-3.0, 5, 5.4, 6.2, -52, 52)]),
    "#": (7, [L((2.2, 0), (1.2, 10)), L((5.8, 0), (4.8, 10)), L((0, 3.4), (7, 3.4)), L((0, 6.8), (7, 6.8))]),
    "=": (6, [L((0, 4), (6, 4)), L((0, 7.2), (6, 7.2))]),
    "_": (6, [L((0, 11.2), (6, 11.2))]),
    "!": (0, [L((0, 0), (0, 6.6)), DOT(0, 10)]),
    "?": (5, [A(2.5, 2.5, 2.5, 2.5, 190, 400), L((4.42, 4.1), (2.5, 6.4)), DOT(2.5, 10)]),
    "'": (0, [L((0, 0), (0, 2.6))]),
    '"': (2, [L((0, 0), (0, 2.6)), L((2, 0), (2, 2.6))]),
    "<": (5, [L((5, 2.2), (0, 5.6), (5, 9))]),
    ">": (5, [L((0, 2.2), (5, 5.6), (0, 9))]),
    "[": (2.4, [L((2.4, -0.6), (0, -0.6), (0, 10.6), (2.4, 10.6))]),
    "]": (2.4, [L((0, -0.6), (2.4, -0.6), (2.4, 10.6), (0, 10.6))]),
    "*": (5, [L((2.5, 0.6), (2.5, 6)), L((0.2, 1.9), (4.8, 4.7)), L((4.8, 1.9), (0.2, 4.7))]),
    "|": (0, [L((0, -1), (0, 11))]),
}

UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DIGITS = "0123456789"
# name: (cap height px, stroke width px, tracking px, characters)
FONTS = {
    "TEXT": (9, 1.45, 1.4, " " + UPPER + DIGITS + ".,:;-+/%" + DEG + "()#=_!?'\"<>[]*|"),
    "MEDIUM": (15, 2.2, 1.0, " " + UPPER + DIGITS + ".:-+/%" + DEG),
    "DISPLAY": (34, 3.6, 1.0, " " + DIGITS + ".-%C" + DEG),
}


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    n = dx * dx + dy * dy
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / n))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def render(ch: str, cap: int, stroke: float):
    """Return (pixel x offset of the box from the ink origin, y offset from the cap top, w, h, levels)."""
    s = cap / 10.0
    r = stroke / 2
    w_units, lines = G[ch]
    segs = []
    for pl in lines:
        pts = [(x * s + r, y * s) for x, y in pl]
        segs += [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    xs = [p[0] for sg in segs for p in sg]
    ys = [p[1] for sg in segs for p in sg]
    x0, x1 = math.floor(min(xs) - r - 1), math.ceil(max(xs) + r + 1)
    y0, y1 = math.floor(min(ys) - r - 1), math.ceil(max(ys) + r + 1)
    rows = []
    for py in range(y0, y1):
        row = []
        for px in range(x0, x1):
            cx, cy = px + 0.5, py + 0.5
            d = min(seg_dist(cx, cy, a[0], a[1], b[0], b[1]) for a, b in segs)
            row.append(round(max(0.0, min(1.0, r + 0.5 - d)) * 15))
        rows.append(row)
    # trim empty borders
    while rows and not any(rows[0]):
        rows.pop(0); y0 += 1
    while rows and not any(rows[-1]):
        rows.pop()
    while rows and not any(r_[0] for r_ in rows):
        rows = [r_[1:] for r_ in rows]; x0 += 1
    while rows and not any(r_[-1] for r_ in rows):
        rows = [r_[:-1] for r_ in rows]
    ink_w = w_units * s + 2 * r
    return x0, y0, (len(rows[0]) if rows else 0), len(rows), [v for r_ in rows for v in r_], ink_w


def rle(levels: list[int]) -> list[int]:
    out, i = [], 0
    while i < len(levels):
        v, n = levels[i], 1
        while i + n < len(levels) and levels[i + n] == v and n < 16:
            n += 1
        out.append(v << 4 | (n - 1))
        i += n
    return out


def build(name: str):
    cap, stroke, track, chars = FONTS[name]
    glyphs, data = [], []
    rendered = {c: render(c, cap, stroke) for c in chars if c != " "}
    digit_adv = max(math.ceil(rendered[d][5]) for d in DIGITS) + round(track)
    for c in chars:
        if c == " ":
            glyphs.append((c, 0, 0, 0, 0, 0, round(cap * 0.42) + round(track)))
            continue
        x0, y0, w, h, lv, ink_w = rendered[c]
        adv = math.ceil(ink_w) + round(track)
        if c in DIGITS:                              # tabular figures: same advance, centred
            x0 += (digit_adv - round(track) - math.ceil(ink_w)) // 2
            adv = digit_adv
        glyphs.append((c, len(data), w, h, x0, y0, adv))
        data += rle(lv)
    return cap, glyphs, data, digit_adv


def c_char(c: str) -> str:
    return {"\\": "\\\\", "'": "\\'", DEG: "\\x7f"}.get(c, c)


def main() -> int:
    hdr = ["/* GENERATED by tools/design/gen_font.py - do not edit. WB Round: original stroke font, 16 grey levels. */",
           "#ifndef WB_FONT_H", "#define WB_FONT_H", "#include <stdint.h>", "",
           "#define WB_DEG \"\\x7f\"                 /* degree sign */", "",
           "typedef struct { uint16_t off; uint8_t w, h; int8_t dx, dy; uint8_t adv; } wb_glyph_t;",
           "typedef struct {",
           "    const wb_glyph_t *glyph;          /* in the order of map */",
           "    const uint8_t *data;              /* RLE: (level << 4) | (run - 1), row by row */",
           "    int8_t map[96];                   /* character 32..127 -> glyph index, -1 = missing */",
           "    uint8_t cap;                      /* capital height in pixels */",
           "    int8_t top;                       /* first ink row relative to the capital top (<= 0) */",
           "    uint8_t bottom, digit_adv;        /* last ink row + 1; advance of every digit */",
           "} wb_font_t;", ""]
    src = ["/* GENERATED by tools/design/gen_font.py - do not edit. */", '#include "wb_font.h"', ""]
    total = 0
    for name in FONTS:
        cap, glyphs, data, digit_adv = build(name)
        total += len(data) + 7 * len(glyphs) + 96
        low = name.lower()
        hdr.append(f"extern const wb_font_t WB_{name};")
        src.append(f"static const uint8_t {low}_data[{max(1, len(data))}] = {{")
        for i in range(0, len(data), 24):
            src.append("    " + ", ".join(f"0x{b:02x}" for b in data[i:i + 24]) + ",")
        src.append("};")
        src.append(f"static const wb_glyph_t {low}_glyph[{len(glyphs)}] = {{")
        for c, off, w, h, dx, dy, adv in glyphs:
            src.append(f"    {{{off}, {w}, {h}, {dx}, {dy}, {adv}}},   /* '{c_char(c)}' */")
        src.append("};")
        idx = [-1] * 96
        for i, g in enumerate(glyphs):
            idx[ord(g[0]) - 32] = i
        bottom = max((g[5] + g[3] for g in glyphs if g[3]), default=cap)
        top = min((g[5] for g in glyphs if g[3]), default=0)
        src.append(f"const wb_font_t WB_{name} = {{{low}_glyph, {low}_data, {{" + ", ".join(map(str, idx)) +
                   f"}}, {cap}, {min(0, top)}, {bottom}, {digit_adv}}};")
        src.append("")
    hdr += ["", "#endif", ""]
    (ROOT / "src/drivers/wb_font.h").write_text("\n".join(hdr), encoding="utf-8", newline="\n")
    (ROOT / "src/drivers/wb_font.c").write_text("\n".join(src), encoding="utf-8", newline="\n")
    print(f"wb_font: {total} bytes of tables")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
