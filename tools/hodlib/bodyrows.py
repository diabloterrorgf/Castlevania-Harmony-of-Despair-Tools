"""Which rows of a character's palette file belong to its body, besides the costume's own row (looks and custom palettes).

Measured on all 17 playable characters (2026-12-21). OpenHoD's chars/palette_rows.cpp has the same rules and must give the same
bytes (work/custom_palette_1221/compare.py). Two kinds, both found in the file itself, no character is named:

- a FADE: at least 8 rows that go in equal steps from a costume row to a last row. The body is drawn with them while it glows
  (Nathan's gold pulse, rows 16 to 79, and white flash, 80 to 95, both from his costume 0). With other costume colors the
  rows are blended anew, to the same last row. A row of 8 or more that has the same fade at the same distance is a costume row
  too (Nathan's row 96 stands in for his row 7).
- LINKED colors: a palette p of 8 or more that parts of frames name shows row p + costume. A color number that is the costume's
  own in all 8 costumes, and not the same in all of them, belongs to the body (Charlotte's palette 12). Where a palette
  has one, its other equal numbers count as well.

Everything else is an effect, stone or ice and stays. Colors are the stored ones (0 to `top`, 31 as a rule)."""

import functools

COSTUMES, MIN_FADE = 8, 8


def _rgb(col, r, c):
    at = 0x20 + (r * 16 + c) * 4
    return col[at:at + 3]


def _is_fade(col, b, first, n):
    """Rows first .. first + n - 1 are steps 1 to n from row b to the last of them, each value at most 1 off."""
    last = first + n - 1

    def step(i):
        return all(abs(v * n - (x * (n - i) + t * i)) <= n for c in range(1, 16)
                   for v, x, t in zip(_rgb(col, first + i - 1, c), _rgb(col, b, c), _rgb(col, last, c)))

    # (in this order: the first step rules out nearly every place, the distance every block of unused rows)
    if not step(1) or sum(abs(x - y) for c in range(1, 16) for x, y in zip(_rgb(col, last, c), _rgb(col, b, c))) < 45:
        return False   # (less than 1 a value: rows that are alike, no fade)
    if not all(step(i) for i in range(2, n)):
        return False
    return True


def fades(col):
    """[(costume row, first row, number of rows)], the longest first; no two share a row."""
    found = []
    for b in range(COSTUMES):
        for first in range(COSTUMES, 257 - MIN_FADE):
            found += [(b, first, n) for n in range(MIN_FADE, 257 - first) if _is_fade(col, b, first, n)]
    out = []
    for f in sorted(found, key=lambda f: (-f[2], f[0], f[1])):
        if all(f[1] + f[2] <= g[1] or g[1] + g[2] <= f[1] for g in out):
            out.append(f)
    return out


def stand_ins(col, found):
    """[(row, first row of its fade, number of rows)] of rows 8 and up with a costume's fade at the same distance."""
    out = []
    for b, first, n in found:
        for r in range(COSTUMES, 256 - (first - b) - n + 1):
            f = r + first - b
            if bytes(col[0x20 + (f + n - 1) * 64 + 4:0x20 + (f + n) * 64]) == bytes(
                    col[0x20 + (first + n - 1) * 64 + 4:0x20 + (first + n) * 64]) and _is_fade(col, r, f, n):
                out.append((r, f, n))
    return out


def linked(col, p):
    """The color numbers of palette p that are the costume's own."""
    if p < COSTUMES or p + COSTUMES > 256:
        return []
    same = [c for c in range(1, 16) if all(_rgb(col, p + k, c) == _rgb(col, k, c) for k in range(COSTUMES))]
    return same if any(len({bytes(_rgb(col, k, c)) for k in range(COSTUMES)}) > 1 for c in same) else []


@functools.lru_cache(maxsize=64)
def _found(stock, palettes):
    """(fades, stand-ins, [(palette, its linked colors)]) of a file: the same for every look of a character."""
    f = fades(stock)
    return f, stand_ins(stock, f), [(p, linked(stock, p)) for p in sorted(palettes)]


def cover(col, stock, base, palettes):
    """Give the body's other rows the costume colors that row `base` of `col` has now. stock: the file before any change;
    palettes: the palettes its frames name."""
    row = [bytes(_rgb(col, base, c)) for c in range(16)]
    found, more, same = _found(bytes(stock), frozenset(palettes))
    for r in sorted({r for r, _f, _n in more}):
        at = 0x20 + r * 64
        col[at:at + 64] = col[0x20 + base * 64:0x20 + base * 64 + 64]
    for _b, first, n in found + more:
        for i in range(1, n):   # (the last row is the fade's target and stays)
            for c in range(1, 16):
                at = 0x20 + ((first + i - 1) * 16 + c) * 4
                t = _rgb(stock, first + n - 1, c)
                col[at:at + 3] = bytes((2 * (x * (n - i) + y * i) + n) // (2 * n) for x, y in zip(row[c], t))
    for p, colors in same:
        for c in colors:
            at = 0x20 + ((p + base) * 16 + c) * 4
            col[at:at + 3] = row[c]
