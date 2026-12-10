"""The debug-draw art (hodlib/debug_font_art.py, resource recipe kind debug-font-art; HITBOX_OVERLAY_DESIGN.md §1):
written into a synthetic copy of the game's effect sprite container (test_ooe_glyphs.template_files), read back, the
block and glyph pixels on the page, the recipe's outputs and their game paths.
Run: py -3 tools/hodlib/test_debug_font_art.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from hodlib import debug_font_art as dfa, ooe_glyphs as og, resrecipes, sotn_sprites as ss  # noqa: E402
from test_ooe_glyphs import reader_over, template_files  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    frames, pages, palette = dfa.layout()
    check(len(frames) == 223 and frames[0] == [(0, 0, 0, 0, 0, 8, 8, 0)] and frames[32] == [] and frames[1] == [] and
          frames[127] == [] and frames[128] == [], "layout: frame 0 the 8x8 block, 1-31, space, 127, 128 empty, 223 frames")
    page = pages[0]
    check(all(page[v * og.PAGE + u] == 1 for v in range(8) for u in range(8)), "layout: the block is white (index 1)")
    x, y = frames[ord("T")][0][3:5]
    check([page[y * og.PAGE + x + c] for c in range(5)] == [1] * 5 and page[(y + 1) * og.PAGE + x + 2] == 1 and
          page[(y + 1) * og.PAGE + x] == 0, "layout: T's top row and stem")
    check(frames[ord("a")] != frames[ord("A")] and dfa.glyph_rows(ord("a")) == dfa.glyph_rows(ord("A")),
          "layout: lower case has its own frame with the upper case glyph")
    check(all(dfa.glyph_rows(k) for k in range(33, 127)), "layout: every printable ASCII code has a glyph")
    check(palette[0] == (0, 0, 0) and palette[1] == (31, 31, 31) and len(palette) == 16, "layout: 5-bit white at 1")
    # the bold 5x7 font (frames 128-222: ASCII + 96)
    old = [p for f in frames[:127] for p in f]
    b5 = [p for f in frames[128:] for p in f]
    check(len(frames[128:]) == 95 and all(len(f) == 1 for k, f in enumerate(frames[128:], 32) if k != 32),
          "bold5: one part for each printable ASCII code 33-126")
    boxes = [(p[3], p[4], p[3] + p[5], p[4] + p[6]) for p in old + b5]
    check(all(b[2] <= og.PAGE and b[3] <= og.PAGE for b in boxes) and
          not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
                  for i, a in enumerate(boxes) for b in boxes[i + 1:]), "bold5: no two glyphs overlap on the page")
    p = frames[ord("T") + 96][0]
    x, y = p[3:5]
    check(p[:3] == (0, 0, 0) and p[5:7] == (6, 7) and [page[y * og.PAGE + x + c] for c in range(6)] == [1] * 6 and
          [page[(y + 1) * og.PAGE + x + c] for c in range(6)] == [0, 0, 1, 1, 0, 0], "bold5: T's top row and 2-wide stem")
    check(dfa.bold5_rows(ord("I")) == tuple((r << 1) | r for r in dfa.glyph_rows(ord("I"))) and
          dfa.bold5_rows(ord("a")) == dfa.bold5_rows(ord("A")), "bold5: each row widened one column, lower case as upper")
    read = reader_over(template_files())
    out = dfa.files(read)
    check(set(out) == set(dfa.OUTPUTS), "files: the sprite, its page and palette")
    doc = ss.OpdDoc(out["p_dbg00.opd"])
    check(len(doc.frames) == 223 and len(doc.frame_parts(ord("Z") + 96)) == 1 and len(doc.frame_parts(0)) == 1 and len(doc.frame_parts(32)) == 0 and
          len(doc.frame_parts(ord("Z"))) == 1, "files: the sprite reads back with its frames")
    check(doc.palette == "c_dbg00.col" and [t for t in doc.textures] == [ss.texture_entry("f_dbg00.csr")],
          "files: the sprite names its own page and palette")
    # the bold outlined font: its own sprite p_dbg01.opd, frames 32-126 = the ASCII code
    bframes, bpages, bpal = dfa.bold_layout()
    bpage = bpages[0]
    check(len(bframes) == 127 and len(bpages) == 1 and len(bpal) == 16 and bpal[1] != (0, 0, 0) and
          bpal[15] == (31, 31, 31), "bold: 127 frames, one page, a near-black ring and white top")
    check(all(len(f) == 1 for k, f in enumerate(bframes) if 33 <= k <= 126) and not bframes[32] and
          not any(bframes[:32]), "bold: one part for each printable ASCII code 33-126, nothing else")
    bboxes = [(p[3], p[4], p[3] + p[5], p[4] + p[6]) for f in bframes for p in f]
    check(all(b[2] <= og.PAGE and b[3] <= og.PAGE for b in bboxes) and
          not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
                  for i, a in enumerate(bboxes) for b in bboxes[i + 1:]), "bold: no two glyphs overlap on the page")
    adv, ox, oy, w, h, digits = dfa.bold.GLYPHS[ord("H")]
    p = bframes[ord("H")][0]
    got = [bpage[(p[4] + v) * og.PAGE + p[3] + u] for v in range(h) for u in range(w)]
    check(p[:3] == (ox, oy, 0) and got == [int(c, 16) for c in digits] and 15 in got and 1 in got,
          "bold: H's pixels (white letter, black ring) and offset from the pen")
    check(all(g[0] >= g[1] + g[3] - 1 for k, g in dfa.bold.GLYPHS.items() if g[3]),
          "bold: each advance reaches the glyph's ring (the next letter's ring never lands on this letter)")
    check(len(dfa.bold_advances()) == 95 and all(48 < ord(c) < 92 for c in dfa.bold_advances()),
          "bold: the advances string")
    bdoc = ss.OpdDoc(out["p_dbg01.opd"])
    check(len(bdoc.frames) == 127 and len(bdoc.frame_parts(ord("Z"))) == 1 and len(bdoc.frame_parts(32)) == 0 and
          bdoc.palette == "c_dbg01.col" and [t for t in bdoc.textures] == [ss.texture_entry("f_dbg01.csr")],
          "files: the bold sprite reads back with its frames, page and palette")
    # the recipe kind
    check(resrecipes.CAPABILITY.get("debug-font-art") == "sprite-edit", "recipe: capability sprite-edit")
    check(resrecipes.parse("debug-font-art", {}) == {}, "recipe: takes no params")
    try:
        resrecipes.parse("debug-font-art", {"x": 1})
        check(False, "recipe: params refused")
    except resrecipes.RecipeError:
        check(True, "recipe: params refused")
    check(all(resrecipes.output("debug-font-art", {}, n) == ("file", "data/opd/skill/dbg/" + n, True)
              for n in dfa.OUTPUTS), "recipe: new game files in data/opd/skill/dbg/")
    made = resrecipes.run("debug-font-art", {}, None, read)
    check(made == out, "recipe: run makes the same bytes")
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
