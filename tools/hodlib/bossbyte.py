"""The classes that get the boss byte +0xEC from these tools. THE one list is tools/hodproxy/bossbyte.h (the proxy's
P2 compiles it; docs/research/ANY_ENEMY_BOSS.md R1); ALLOW below is generated from it (the built hodtools.exe carries
no proxy sources), and `py -3 -I tools/hodlib/bossbyte.py --check` (run by tools/hodlib/test_bossrules.py) fails when
the two differ; `--write` makes ALLOW again from the header. Used by the copy path (a base-game copy with "boss": true
gets "poke <game name> EC 01" only for a listed base, enemyproxy.base_clone_settings) and by the editor's and Enemy
Maker's notes. Every other class keeps normal HP; a Stage boss row's tag, clear and music still apply."""
import os
import re
import sys

HEADER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hodproxy", "bossbyte.h")
BEGIN, END = "// BOSS-BYTE-LIST BEGIN", "// BOSS-BYTE-LIST END"
_LINE = re.compile(r'\{"(\w{1,16})", 0x([0-9A-F]{8})\},\s*//\s*(tested|untested):\s*\S.*')

# GENERATED from tools/hodproxy/bossbyte.h by `bossbyte.py --write`: edit the header, never these lines
ALLOW = {
    "dula00": 0x821E3DC0,
    "fafni": 0x821E2658,
    "puppet": 0x821E29E0,
    "last": 0x821E2748,
    "brau": 0x821E1F38,
    "death": 0x821E2C68,
    "asyu": 0x821E1CD8,
    "x1dr00": 0x821E1AE8,
    "x1dr01": 0x821E22E0,
    "DRA3": 0x821E2478,
}
# END GENERATED
NAMES = tuple(ALLOW)


class ListError(Exception):
    pass


def allowed(base):
    """Whether the exe class (a base-game enemy's name, e.g. "dula00") gets the boss byte."""
    return base in ALLOW


def parse(text):
    """{class name: vtable} of the header's lines between BEGIN and END, in order; ListError on any other line there."""
    lines = text.splitlines()
    try:
        a = next(i for i, ln in enumerate(lines) if ln.strip() == BEGIN)
        b = next(i for i, ln in enumerate(lines) if ln.strip() == END)
    except StopIteration:
        raise ListError("bossbyte.h: the BEGIN / END markers are missing")
    out = {}
    for ln in lines[a + 1:b]:
        m = _LINE.fullmatch(ln.strip())
        if not m:
            raise ListError("bossbyte.h: not an entry line: %r" % ln.strip()[:80])
        if m.group(1) in out:
            raise ListError("bossbyte.h: %s twice" % m.group(1))
        out[m.group(1)] = int(m.group(2), 16)
    if not out:
        raise ListError("bossbyte.h: the list is empty")
    return out


def header_list():
    with open(HEADER, encoding="utf-8") as f:
        return parse(f.read())


def _block(d):
    return "ALLOW = {\n" + "".join('    "%s": 0x%08X,\n' % (k, v) for k, v in d.items()) + "}\n"


def check():
    """'' when ALLOW is the header's list (same names, vtables and order), else what differs."""
    h = header_list()
    return "" if list(h.items()) == list(ALLOW.items()) else (
        "hodlib/bossbyte.py ALLOW differs from tools/hodproxy/bossbyte.h: run py -3 -I tools/hodlib/bossbyte.py --write")


def write():
    me = os.path.abspath(__file__)
    with open(me, "rb") as f:
        src = f.read().decode("utf-8")
    nl = "\r\n" if "\r\n" in src else "\n"
    src = src.replace("\r\n", "\n")
    new = re.sub(r"(?ms)^ALLOW = \{\n.*?^\}\n", lambda _: _block(header_list()), src, count=1)
    with open(me, "wb") as f:
        f.write(new.replace("\n", nl).encode("utf-8"))


if __name__ == "__main__":
    if "--write" in sys.argv[1:]:
        write()
    why = check() if "--write" not in sys.argv[1:] else ""
    print(why or "bossbyte: ALLOW matches tools/hodproxy/bossbyte.h")
    sys.exit(1 if why else 0)
