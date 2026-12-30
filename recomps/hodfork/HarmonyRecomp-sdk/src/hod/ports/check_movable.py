"""No port inside a movable module may hold one of the module's own addresses as a plain number.

The modules in scripts/build.py's MOVABLE can lie at another address than the one they are built for (the SDK's codegen key
`movable`). The generated code follows by itself; a port compiled into such a module (CMakeLists.txt HOD_DLC_NET_PORTS and
HOD_FS_DLL_PORTS) is written or copied by us, and an address left in it would read whatever module lies there instead.

  check_movable.py            checks every such file and what it includes; needs no generated tree

The rest of src/hod may name such an address only where OUTSIDE says why.
"""
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
IMAGE = range(0x8BF00000, 0x8BF80000)   # (all four are built for it)
# Files outside those modules that may hold such numbers: {file: (how many, why)}
OUTSIDE = {
    "src/hod/behaviour/proxy/enemyai/hodai_dlc_bases.inc": (None, "read through Mem::here and moved_by"),
    "src/hod/behaviour/proxy/hodproxy/features.h": (2, "the proxy's rows for DLC modules: OpenHoD refuses them (hub.h)"),
}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def ports():
    """{file: the movable module it is compiled into}"""
    movable = set(re.findall(r'"(\w+)"', re.search(r"^MOVABLE = \{(.*?)\}", read(os.path.join(ROOT, "scripts", "build.py")), re.S | re.M)[1]))
    cmake = read(os.path.join(ROOT, "CMakeLists.txt"))
    out = {}
    for m in re.search(r"set\(HOD_DLC_NET_PORTS (.*?)\)", cmake, re.S)[1].split():
        if m in movable:
            out["src/hod/net/dlc/%s.cpp" % m] = m
    for m, f in re.findall(r'"(\w+) (\w+)"', re.search(r"set\(HOD_FS_DLL_PORTS (.*?)\)", cmake, re.S)[1]):
        if m in movable:
            out["src/hod/ports/%s.cpp" % f] = m
    return movable, out


def left(text):
    """[(line, number)] of the module's addresses that don't follow it."""
    out = []
    for n, line in enumerate(text.split("\n"), 1):
        code = line.split("//", 1)[0]
        code = re.sub(r"0x[0-9A-Fa-f]+u? \+ rex_moved_by|HOD_HERE(_HIGH)?\([^()]*\)", "", code)
        for m in re.finditer(r"(?<![\w.])-?(0[xX][0-9A-Fa-f]+|\d+)", code):
            v = int(m[0], 0) if m[1] == "0" or m[1][:2] in ("0x", "0X") or m[1][0] != "0" else 0
            if v & 0xFFFFFFFF in IMAGE and (v >> 32) in (0, -1):
                out.append((n, m[0]))
    return out


def bases(text):
    """The image bases the functions of a port are in, by their names."""
    return {int(a, 16) & 0xFFF80000 for a in re.findall(r"\bsub_([0-9A-F]{8})\b", text) if int(a, 16) >= 0x88000000}


def outside(seen):
    """[line] the module's addresses in the program's own code (src/hod without the tests)."""
    bad = []
    top = os.path.join(ROOT, "src", "hod")
    for d, dirs, names in os.walk(top):
        dirs[:] = [n for n in dirs if os.path.join(d, n) != os.path.join(top, "tests")]
        for n in names:
            f = os.path.relpath(os.path.join(d, n), ROOT).replace(os.sep, "/")
            if f in seen or not n.endswith((".cpp", ".h", ".inc", ".c")):
                continue
            text = read(os.path.join(ROOT, f))
            if not re.search(r"0[xX]8[bB][fF][0-7]|2347[6-9]\d{5}|2348[0-2]\d{5}|-1947[0-2]\d{5}|-1946[6-9]\d{5}", text):   # (quick: most files have none)
                continue
            hits = left(text)
            if hits and (f not in OUTSIDE or OUTSIDE[f][0] not in (None, len(hits))):
                bad += ["%s:%d: %s" % (f, line, v) for line, v in hits]
    return bad


def main():
    movable, files = ports()
    if not files:
        sys.exit("check_movable: no port of a movable module found: CMakeLists.txt or scripts/build.py has another form")
    bad, seen = [], set()
    todo = sorted(files)
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        text = read(os.path.join(ROOT, f))
        bad += ["%s:%d: %s" % (f, n, v) for n, v in left(text)]
        other = bases(text) - {IMAGE.start} if f in files else ()
        if other:   # (a new movable module: this check has to know its addresses first)
            sys.exit("check_movable: %s is in a movable module at %s: add its range to IMAGE" % (f, ", ".join("%08X" % b for b in sorted(other))))
        for inc in re.findall(r'^\s*#\s*include "([^"]+\.(?:inc|h))"', text, re.M):
            at = os.path.normpath(os.path.join(ROOT, os.path.dirname(f), inc))
            if os.path.isfile(at):   # (a header may be found through the include path: outside() reads those of src/hod)
                todo.append(os.path.relpath(at, ROOT).replace(os.sep, "/"))
            elif inc.endswith(".inc"):
                sys.exit("check_movable: %s includes %s, which isn't there" % (f, inc))
    assert left("  x = 0x8BF01D14;\n  y = -1947205632;\n") and not left("  x = HOD_HERE(0x8BF01D14); // 0x8BF01D14\n  y = static_cast<i32>(0x8BF00000u + rex_moved_by);\n")
    bad += outside(seen)
    if bad:
        sys.exit("check_movable: an address that doesn't follow its module (net/dlc/moved.h HOD_HERE, or copy it again from the generated code):\n  " + "\n  ".join(bad))
    print("check_movable: ok (%d files in %s)" % (len(seen), ", ".join(sorted(set(files.values())))))


if __name__ == "__main__":
    main()
