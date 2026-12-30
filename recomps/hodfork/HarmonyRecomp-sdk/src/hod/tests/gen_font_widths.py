"""tests/font_widths.inc: how wide the game's menu fonts draw a letter (numbers only, no picture), for test_texts.cpp.

    python src/hod/tests/gen_font_widths.py GAME_FOLDER/data/arc/font.arc

GAME_FOLDER is a copy of the game with its assets. Every letter of the two Latin menu fonts, and the letters of the Japanese
ones that OpenHoD's texts (texts.inc and textkeys.cpp) use: run it again after a new Japanese letter.

font.arc: big-endian magic 0x19751120, version, entry count, then 16 bytes an entry from +0x10 (name offset, data offset, size,
stored size), each entry's data zlib. A font's table (data/font/NNname.kbf): "kbf", +0x10 the space's width, +0x14 the letter
count, 16-byte records from +0x30: u32 code, 2 zero bytes, width, height, x offset (signed), y offset, advance. The game's text
draw sub_82370BF0 moves its pen by the width (the advance when that is 0) and half the x offset. A widget's font 0 / 1 is
03mlscv / 04arrab, in Japanese 00heiseigothic_l / 01heiseigothic (sub_82370628).
Checked against measured pictures of the game: 76 letters of the Graphics page's help line took 1660 of the 1920 units, this
gives 1667.
"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = (("kMenuLatin", "03mlscv", False), ("kSmallLatin", "04arrab", False),
         ("kMenuJapanese", "00heiseigothic_l", True), ("kSmallJapanese", "01heiseigothic", True))


def tables(path):
    with open(path, "rb") as f:
        data = f.read()
    magic, _version, count = struct.unpack_from(">III", data, 0)
    if magic != 0x19751120:
        raise SystemExit("%s is not a font.arc" % path)
    out = {}
    for i in range(count):
        name_at, at, _size, stored = struct.unpack_from(">IIII", data, 16 + 16 * i)
        name = data[name_at:data.index(b"\0", name_at)].decode("latin-1")
        if name.endswith(".kbf"):
            out[os.path.basename(name)[:-4]] = zlib.decompress(data[at:at + stored])
    return out


def widths(kbf):
    out = {}
    for i in range(struct.unpack_from(">I", kbf, 0x14)[0]):
        code, _, w, _h, x, _y, adv = struct.unpack_from(">IHBBbBB", kbf, 0x30 + 16 * i)
        out[code] = (w or adv) + int(x / 2)
    out[0x20] = kbf[0x10]
    return out


def used():
    """The letters of OpenHoD's texts (every one in the two sources: a few too many do no harm)."""
    letters = set()
    for rel in ("texts.inc", "textkeys.cpp"):
        with open(os.path.join(HERE, "..", rel), encoding="utf-8") as f:
            letters |= {ord(c) for c in f.read() if ord(c) >= 0x20}
    return letters | set(range(0x20, 0x7F))


def main(argv):
    if len(argv) != 1:
        raise SystemExit(__doc__)
    kbf, letters = tables(argv[0]), used()
    lines = ["// Made by gen_font_widths.py: {code, width} of the game's menu fonts. Do not edit."]
    for name, font, only_used in FONTS:
        w = widths(kbf[font])
        rows = ["{0x%X, %d}" % (c, w[c]) for c in sorted(w) if not only_used or c in letters]
        lines.append("constexpr Width %s[] = {  // %s" % (name, font))
        lines += ["    " + ", ".join(rows[i:i + 9]) + "," for i in range(0, len(rows), 9)]
        lines.append("};")
    with open(os.path.join(HERE, "font_widths.inc"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("font_widths.inc: %d lines" % len(lines))


if __name__ == "__main__":
    main(sys.argv[1:])
