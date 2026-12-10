"""Makes hodlib/debug_font_bold.py, the bold outlined font of the debug-draw art (debug_font_art.py's second sprite,
p_dbg01.opd, frames 32-126 = the ASCII code), from Pillow's bundled font (ImageFont.load_default(size): Aileron
Regular, CC0 1.0 / public domain, needs Pillow >= 10.1 with FreeType), drawn heavier (a stroke in its own colour) and
ringed by a black outline, so a tinted label stays readable over a moving scene with no backing (user 2026-12-08:
"extremely unreadable as the play moves"). A dev step: the glyphs are kept as data so the recipe never needs Pillow
and its bytes are the same on every machine.

  py -3 -I tools/hodlib/make_debug_font_bold.py     (rewrites tools/hodlib/debug_font_bold.py)
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

SIZE = 11          # (pixel size: drawn at one texel per 1280x720 screen pixel)
STROKE = 1         # (the heavier stems: a stroke this wide in the letter's own colour)
OUTLINE = 1        # (the black ring around the letter, in pixels)
FIRST, LAST = 32, 126
LEVELS = 14        # (body coverage 1..14: 14 the full colour, lower a blend into the black ring)
RING_CUT = 64      # (coverage from which a pixel counts as the letter when the ring is grown)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug_font_bold.py")


def render():
    """(line height, {code: (advance, x, y, w, h, digits)}), y from the line's top; digits row by row: 0 transparent,
    1 the black ring, 2-f the letter (coverage 1-14)."""
    if not features.check("freetype2"):
        raise SystemExit("Pillow without FreeType: the bundled font can't be rendered")
    font = ImageFont.load_default(size=SIZE)
    pad = SIZE
    raw = {}
    for k in range(FIRST, LAST + 1):
        ch = chr(k)
        adv = round(font.getlength(ch)) + 2 * STROKE
        im = Image.new("L", (SIZE * 4, SIZE * 4), 0)
        ImageDraw.Draw(im).text((pad, pad), ch, font=font, fill=255, stroke_width=STROKE, stroke_fill=255)
        ring = im.point(lambda v: 255 if v >= RING_CUT else 0).filter(ImageFilter.MaxFilter(2 * OUTLINE + 1))
        body = im.point(lambda v: round(LEVELS * v / 255))
        box = ring.getbbox()
        if box is None or k == 32:
            raw[k] = (adv, 0, 0, 0, 0, [])
            continue
        x0, y0, x1, y1 = box
        bp, rp = body.load(), ring.load()
        rows = []
        for y in range(y0, y1):
            rows.append([1 + bp[x, y] if bp[x, y] else 1 if rp[x, y] else 0 for x in range(x0, x1)])
        # (the next letter's ring must not land on this one's body: advance at least to this ring's last column)
        adv = max(adv, x1 - pad - OUTLINE)
        raw[k] = (adv, x0 - pad, y0 - pad, x1 - x0, y1 - y0, rows)
    top = min(g[2] for g in raw.values() if g[3])
    glyphs = {k: (adv, x, y - top if h else 0, w, h, "".join("%x" % v for r in rows for v in r))
              for k, (adv, x, y, w, h, rows) in raw.items()}
    line = max(g[2] + g[4] for g in glyphs.values())
    return line, glyphs


def main():
    line, glyphs = render()
    out = ['"""The debug-draw art\'s bold outlined font (p_dbg01.opd, frames 32-126 = the ASCII code), made by',
           "make_debug_font_bold.py from Pillow's bundled Aileron Regular (CC0 1.0) at %d px, a %d px stroke and a %d px"
           % (SIZE, STROKE, OUTLINE),
           "black ring. Generated: don't edit.",
           "",
           "  LINE    the line's height in pixels (the glyphs' y offsets are from its top)",
           "  GLYPHS  {code: (advance, x, y, w, h, digits)}: w*h hex digits row by row: 0 transparent, 1 the black ring,",
           "          2-f the letter (coverage 1-14, f the full colour)",
           '"""',
           "LINE = %d" % line,
           "GLYPHS = {"]
    for k in sorted(glyphs):
        adv, x, y, w, h, hexs = glyphs[k]
        out.append("    %d: (%d, %d, %d, %d, %d, %r),   # %s" % (k, adv, x, y, w, h, hexs, chr(k) if k != 92 else "backslash"))
    out.append("}")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("wrote %s: line %d, %d glyphs" % (OUT, line, len(glyphs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
