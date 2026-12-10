"""The debug-draw art (resource recipe kind debug-font-art; HITBOX_OVERLAY_DESIGN.md §1): one sprite with a white
8x8 block (frame 0), a 5x7 font (frames 32-126: the ASCII code; lower case drawn as upper case), white, and the same
5x7 font in bold (frames 128-222: ASCII 32-126 + 96; each row widened one column to the right, 6x7: the Hitbox
overlay's labels in the world, user 2026-12-08), and a second sprite, p_dbg01.opd, with a bold outlined font (frames
32-126: the ASCII code; debug_font_bold.py, Aileron drawn heavier, ringed in black: tinted, the letter takes the
colour and the ring stays black, so it reads over any scene; the Hitbox overlay's legend, its advances in that mod's
Lua), in the game's effect sprite container (ooe_glyphs.write_files: the player's own
data/opd/skill/rbc/ files, so no game bytes ship). A mod tints the frames with vertex colours (hod.draw_quads' color,
hod.draw's tint): flat colour quads and short text, e.g. the Hitbox overlay's boxes and legend.

  files(read) -> {"p_dbg00.opd", "f_dbg00.csr", "c_dbg00.col", "p_dbg01.opd", "f_dbg01.csr", "c_dbg01.col": bytes}
  FOLDER      the game folder the files go in ("data/opd/skill/dbg/")
"""
from . import debug_font_bold as bold
from . import ooe_glyphs as og

NAME = "dbg00"
BOLD_NAME = "dbg01"
FOLDER = "data/opd/skill/dbg/"
OUTPUTS = ("p_%s.opd" % NAME, "f_%s.csr" % NAME, "c_%s.col" % NAME,
           "p_%s.opd" % BOLD_NAME, "f_%s.csr" % BOLD_NAME, "c_%s.col" % BOLD_NAME)
BLOCK = 8                  # (frame 0: an 8x8 white block)
GLYPH_W, GLYPH_H = 5, 7    # (each glyph's cell on the page is 6x8)
FIRST, LAST = 32, 126
BOLD5_BASE = 96            # (the bold 5x7 font: frame = ASCII code + 96, so 128-222)
BOLD5_TOP = 57             # (its glyphs are packed on the page from this row, below the 5x7 font)
BOLD5_W = GLYPH_W + 1      # (each row widened one column: 6x7)

# 5x7 glyphs: 7 rows each, bit 4 the left column
FONT = {
    " ": (0, 0, 0, 0, 0, 0, 0),
    "!": (4, 4, 4, 4, 4, 0, 4), '"': (10, 10, 0, 0, 0, 0, 0), "#": (10, 31, 10, 10, 10, 31, 10),
    "$": (4, 15, 20, 14, 5, 30, 4), "%": (25, 25, 2, 4, 8, 19, 19), "&": (12, 18, 20, 8, 21, 18, 13),
    "'": (4, 4, 0, 0, 0, 0, 0), "(": (2, 4, 8, 8, 8, 4, 2), ")": (8, 4, 2, 2, 2, 4, 8),
    "*": (0, 4, 21, 14, 21, 4, 0), "+": (0, 4, 4, 31, 4, 4, 0), ",": (0, 0, 0, 0, 12, 4, 8),
    "-": (0, 0, 0, 31, 0, 0, 0), ".": (0, 0, 0, 0, 0, 12, 12), "/": (1, 1, 2, 4, 8, 16, 16),
    "0": (14, 17, 19, 21, 25, 17, 14), "1": (4, 12, 4, 4, 4, 4, 14), "2": (14, 17, 1, 2, 4, 8, 31),
    "3": (31, 2, 4, 2, 1, 17, 14), "4": (2, 6, 10, 18, 31, 2, 2), "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (6, 8, 16, 30, 17, 17, 14), "7": (31, 1, 2, 4, 8, 8, 8), "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12), ":": (0, 12, 12, 0, 12, 12, 0), ";": (0, 12, 12, 0, 12, 4, 8),
    "<": (2, 4, 8, 16, 8, 4, 2), "=": (0, 0, 31, 0, 31, 0, 0), ">": (8, 4, 2, 1, 2, 4, 8),
    "?": (14, 17, 1, 2, 4, 0, 4), "@": (14, 17, 1, 13, 21, 21, 14),
    "A": (14, 17, 17, 31, 17, 17, 17), "B": (30, 17, 17, 30, 17, 17, 30), "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (28, 18, 17, 17, 17, 18, 28), "E": (31, 16, 16, 30, 16, 16, 31), "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (14, 17, 16, 23, 17, 17, 15), "H": (17, 17, 17, 31, 17, 17, 17), "I": (14, 4, 4, 4, 4, 4, 14),
    "J": (7, 2, 2, 2, 2, 18, 12), "K": (17, 18, 20, 24, 20, 18, 17), "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17), "N": (17, 17, 25, 21, 19, 17, 17), "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16), "Q": (14, 17, 17, 17, 21, 18, 13), "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30), "T": (31, 4, 4, 4, 4, 4, 4), "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4), "W": (17, 17, 17, 21, 21, 21, 10), "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 17, 10, 4, 4, 4), "Z": (31, 1, 2, 4, 8, 16, 31),
    "[": (14, 8, 8, 8, 8, 8, 14), "\\": (16, 16, 8, 4, 2, 1, 1), "]": (14, 2, 2, 2, 2, 2, 14),
    "^": (4, 10, 17, 0, 0, 0, 0), "_": (0, 0, 0, 0, 0, 0, 31), "`": (8, 4, 0, 0, 0, 0, 0),
    "{": (2, 4, 4, 8, 4, 4, 2), "|": (4, 4, 4, 4, 4, 4, 4), "}": (8, 4, 4, 2, 4, 4, 8), "~": (0, 0, 8, 21, 2, 0, 0),
}


class DebugFontError(Exception):
    pass


def glyph_rows(code):
    """The 7 row masks of an ASCII code 32-126 (lower case: the upper case glyph)."""
    ch = chr(code)
    return FONT[ch.upper() if ch.isalpha() else ch]


def bold5_rows(code):
    """The 7 row masks of the bold 5x7 glyph of an ASCII code 32-126, 6 columns wide (bit 5 the left column): each
    row of glyph_rows ORed with itself one column to the right."""
    return tuple((bits << 1) | bits for bits in glyph_rows(code))


def layout():
    """(frames, pages, palette) for ooe_glyphs.write_files: frame k is ASCII k for 32-126, frame 0 the block, frame
    k + 96 the bold 5x7 ASCII k, the others empty."""
    page = [0] * (og.PAGE * og.PAGE)
    frames = [[] for _ in range(LAST + 1)]
    for v in range(BLOCK):
        for u in range(BLOCK):
            page[v * og.PAGE + u] = 1
    frames[0] = [(0, 0, 0, 0, 0, BLOCK, BLOCK, 0)]
    per_row = og.PAGE // (GLYPH_W + 1)
    for k in range(FIRST + 1, LAST + 1):   # (space: an empty frame)
        i = k - FIRST - 1
        gx, gy = (i % per_row) * (GLYPH_W + 1), 16 + (i // per_row) * (GLYPH_H + 1)
        for row, bits in enumerate(glyph_rows(k)):
            for col in range(GLYPH_W):
                if bits & (1 << (GLYPH_W - 1 - col)):
                    page[(gy + row) * og.PAGE + gx + col] = 1
        frames[k] = [(0, 0, 0, gx, gy, GLYPH_W, GLYPH_H, 0)]
    frames += [[] for _ in range(BOLD5_BASE + FIRST - len(frames))] + bold5_frames(page)
    # (0 transparent, 1 white; 2-15 unused, kept grey so the palette keeps its 16 entries)
    palette = [(0, 0, 0), (31, 31, 31)] + [(round(31 * v / 15),) * 3 for v in range(1, 15)]
    return frames, [page], palette


def bold5_frames(page):
    """The bold 5x7 font's frames (ASCII 32-126 in order; space empty), its 6x7 glyphs on the page from row
    BOLD5_TOP, each in a 7x8 cell."""
    per_row = og.PAGE // (BOLD5_W + 1)
    out = [[]]
    for k in range(FIRST + 1, LAST + 1):
        i = k - FIRST - 1
        gx, gy = (i % per_row) * (BOLD5_W + 1), BOLD5_TOP + (i // per_row) * (GLYPH_H + 1)
        if gy + GLYPH_H > og.PAGE:
            raise DebugFontError("the bold 5x7 font does not fit the page")
        for row, bits in enumerate(bold5_rows(k)):
            for col in range(BOLD5_W):
                if bits & (1 << (BOLD5_W - 1 - col)):
                    page[(gy + row) * og.PAGE + gx + col] = 1
        out.append([(0, 0, 0, gx, gy, BOLD5_W, GLYPH_H, 0)])
    return out


def bold_layout():
    """(frames, pages, palette) of the bold outlined font's sprite (p_dbg01.opd): frame k is ASCII k for 32-126, the
    others empty; its glyphs shelf-packed on one page with a free texel between them. Digits 0 transparent, 1 the black
    ring, 2-15 the letter's coverage 1-14 (palette: index 0 transparent, 1 near-black, 2-15 greys up to white, which
    the tint scales: the letter takes the tint, the ring stays black)."""
    page = [0] * (og.PAGE * og.PAGE)
    frames = [[] for _ in range(LAST + 1)]
    x, y, shelf = 0, 0, 0
    for k in sorted(range(FIRST, LAST + 1), key=lambda c: (-bold.GLYPHS[c][4], c)):
        adv, ox, oy, w, h, digits = bold.GLYPHS[k]
        if not w or not h:
            continue
        if x + w > og.PAGE:
            x, y, shelf = 0, y + shelf + 1, 0
        if y + h > og.PAGE:
            raise DebugFontError("the bold font does not fit the page")
        shelf = max(shelf, h)
        for v in range(h):
            for u in range(w):
                page[(y + v) * og.PAGE + x + u] = int(digits[v * w + u], 16)
        frames[k] = [(ox, oy, 0, x, y, w, h, 0)]
        x += w + 1
    palette = [(0, 0, 0), (1, 1, 1)] + [(round(31 * v / 14),) * 3 for v in range(1, 15)]
    return frames, [page], palette


def bold_advances():
    """The bold font's advances, ASCII 32-126, as the Hitbox overlay's Lua keeps them: one character each,
    '0' + advance."""
    return "".join(chr(48 + bold.GLYPHS[k][0]) for k in range(FIRST, LAST + 1))


def files(read):
    """{output name: bytes}; read(rel under data/) -> the game's file bytes. Raises DebugFontError."""
    frames, pages, palette = layout()
    bframes, bpages, bpalette = bold_layout()
    try:
        out = og.write_files(NAME, frames, pages, [palette], read)
        out.update(og.write_files(BOLD_NAME, bframes, bpages, [bpalette], read))
        return out
    except og.GlyphArtError as e:
        raise DebugFontError(str(e)) from None
