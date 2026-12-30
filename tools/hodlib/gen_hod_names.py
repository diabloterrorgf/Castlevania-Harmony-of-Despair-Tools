"""Writes tools/hodlib/hod_names.json, the static name check's list of what the behaviour engine puts under `hod`
(luanames.py), from the engine's own dump: tools/hodproxy/tests/harness/out/hod_names.txt, written by test_bh_api.exe
(build_api.cmd; its dump_hod_names walks the live `hod` table two levels deep, so the list is the engine's, never a
copy kept by hand), and OpenHoD's own calls, which that build does not have, from their registration in
tools/hodproxy/behaviour/bh_api.h (openhod_names). Run it after adding a hod.* call:
  python -I tools/hodlib/gen_hod_names.py [hod_names.txt]
`--openhod` only adds OpenHoD's calls to the hod_names.json there is (no dump needed).
`--check` exits 1 when hod_names.json differs from the dump (a call added without re-running this)."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DUMP = os.path.join(ROOT, "tools", "hodproxy", "tests", "harness", "out", "hod_names.txt")
OUT = os.path.join(HERE, "hod_names.json")
API = os.path.join(ROOT, "tools", "hodproxy", "behaviour", "bh_api.h")
VALUES = os.path.join(ROOT, "tools", "hodproxy", "behaviour", "bh_values_api.h")   # (OpenHoD only: what api 2 adds)


def from_dump(path):
    names = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                k, t = line.rsplit(" ", 1)
                names[k] = t
    return names


def openhod_names(path=API, values=VALUES):
    """{name: "function"}: the functions bh_api.h puts into the hod table under HOD_FORK_HOST, and api 2's (bh_values_api.h)."""
    with open(path, encoding="utf-8") as f:
        src = f.read()
    out = {}
    for block in re.findall(r"(?ms)^#ifdef HOD_FORK_HOST\b.*?^#endif", src):
        for name in re.findall(r'lua_pushcfunction\(L, \w+\);[^\n]*\n\s*lua_setfield\(L, -2, "(\w+)"\);', block):
            out[name] = "function"
        for regs in re.findall(r"(?s)static const luaL_Reg (?:\w+)\[\] = \{(.*?)\};\s*luaL_setfuncs\(", block):   # (a table of them)
            for name in re.findall(r'\{"(\w+)",\s*\w+\}', regs):
                out[name] = "function"
    with open(values, encoding="utf-8") as f:
        regs = re.search(r"(?s)static const luaL_Reg kFns2\[\] = \{(.*?)\};", f.read())
    for name in re.findall(r'\{"(\w+)",\s*\w+\}', regs.group(1)):
        out[name] = "function"
    return out


def render(names):
    return json.dumps({"about": "what the behaviour engine puts under `hod` (two levels): gen_hod_names.py",
                       "names": dict(sorted(names.items()))}, indent=1) + "\n"


def main(argv):
    check = "--check" in argv
    args = [a for a in argv if a not in ("--check", "--openhod")]
    if "--openhod" in argv:
        with open(OUT, encoding="utf-8") as f:
            names = json.load(f)["names"]
    else:
        names = from_dump(args[0] if args else DUMP)
    names.update(openhod_names())
    text = render(names)
    if check:
        try:
            same = open(OUT, encoding="utf-8").read() == text
        except OSError:
            same = False
        print("hod_names.json is %s" % ("up to date" if same else "OUT OF DATE: run gen_hod_names.py"))
        return 0 if same else 1
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("%d names -> %s" % (len(names), OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
