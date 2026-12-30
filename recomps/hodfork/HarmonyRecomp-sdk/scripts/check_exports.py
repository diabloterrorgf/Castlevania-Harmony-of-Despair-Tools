#!/usr/bin/env python3
"""Does a built Linux program or Android library show the functions the game's modules ask it for?

usage: check_exports.py PROGRAM        exit 1 and one line for each function that is missing
       check_exports.py --selftest     the reader on small made-up files (src/hod/tests/run_tests.cmd runs this)

A module's port asks the game program for a function by its name (openhod::PortExport, src/hod/chars/portexport.h). When
the program doesn't export it the port runs as the stock game, with one line in the log and no error: a character then
lacks a kick or a borrowed move. CMakeLists.txt runs this after each link for Linux and Android. The names come from the
sources, so a new one needs no change here. Windows needs no check: a missing __declspec(dllexport) there is seen by
every PC run.
"""
import os
import re
import struct
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
ASK = re.compile(r'\bPortExport\s*<[^>]*>\s*\(\s*"[^"]*"\s*,\s*"(\w+)"\s*\)')
ANY = re.compile(r"\bPortExport\s*<")   # (each such call must be one ASK can read)


def asked(root=ROOT):
    """{function name: the source file that asks for it}; a call whose name can't be read raises."""
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in ("tests", "vendor")]
        for f in files:
            if not f.endswith((".h", ".cpp", ".inc")):
                continue
            p = os.path.join(d, f)
            with open(p, encoding="utf-8", errors="replace") as fh:
                text = re.sub(r"//[^\n]*", "", fh.read())
            names = ASK.findall(text)
            if len(names) != len(ANY.findall(text)):
                raise ValueError("%s: a PortExport call without a plain name" % p)
            for n in names:
                out[n] = os.path.relpath(p, root).replace("\\", "/")
    return out


def exports(data):
    """The names a 64-bit little-endian ELF file exports: defined, global or weak, not hidden."""
    if data[:6] != b"\x7fELF\x02\x01":
        raise ValueError("no 64-bit ELF file")
    at, = struct.unpack_from("<Q", data, 0x28)
    size, count = struct.unpack_from("<HH", data, 0x3A)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, at + i * size) for i in range(count)]
    out = set()
    for s in sections:
        if s[1] != 11:  # SHT_DYNSYM
            continue
        text = sections[s[6]][4]
        for i in range(s[5] // 24):
            name, info, other, section = struct.unpack_from("<IBBH", data, s[4] + i * 24)
            if section and info >> 4 in (1, 2) and other & 3 in (0, 3):
                out.add(data[text + name:data.index(b"\0", text + name)].decode("ascii", "replace"))
    return out


def missing(want, data):
    have = exports(data)
    return sorted(n for n in want if n not in have)


def selftest():
    def elf(symbols):
        text, table = b"\0", b"\0" * 24
        for name, bind, other, section in symbols:
            table += struct.pack("<IBBHQQ", len(text), bind << 4 | 2, other, section, 0x1000, 8)
            text += name.encode() + b"\0"
        body = 64 + len(table) + len(text)
        head = b"\x7fELF\x02\x01\x01".ljust(16, b"\0") + struct.pack("<HHIQQQIHHHHHH", 3, 183, 1, 0, 0, body, 0, 64, 0, 0,
                                                                    64, 3, 0)
        return (head + table + text + b"\0" * 64 + struct.pack("<IIQQQQIIQQ", 0, 11, 2, 0, 64, len(table), 2, 1, 8, 24) +
                struct.pack("<IIQQQQIIQQ", 0, 3, 2, 0, 64 + len(table), len(text), 0, 0, 1, 0))

    want = {"a": "", "b": ""}
    cases = (("both there", [("a", 1, 0, 5), ("b", 2, 0, 5)], []), ("one only asked for", [("a", 1, 0, 5), ("b", 1, 0, 0)], ["b"]),
             ("one hidden", [("a", 1, 2, 5), ("b", 1, 0, 5)], ["a"]), ("one local", [("a", 0, 0, 5), ("b", 1, 0, 5)], ["a"]),
             ("none", [], ["a", "b"]))
    bad = ["%s: %s" % (t, missing(want, elf(s))) for t, s, w in cases if missing(want, elf(s)) != w]
    names = asked()
    if "openhod_can_kick_answer" not in names:
        bad.append("the sources' names aren't found: %s" % sorted(names))
    for b in bad:
        print("FAIL: check_exports:", b)
    print("check_exports: " + ("%d wrong" % len(bad) if bad else "%d functions asked for, reader ok" % len(names)))
    return 1 if bad else 0


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    if sys.argv[1] == "--selftest":
        return selftest()
    want = asked()
    with open(sys.argv[1], "rb") as f:
        gone = missing(want, f.read())
    for n in gone:
        print("error: %s doesn't export %s, which src/%s asks for: that part would run as in the stock game" %
              (os.path.basename(sys.argv[1]), n, want[n]))
    if not gone:
        print("exports: all %d functions the modules ask for are there" % len(want))
    return 1 if gone else 0


if __name__ == "__main__":
    sys.exit(main())
