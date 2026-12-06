"""Writes tools/hodlib/hod_names.json, the static name check's list of what the behaviour engine puts under `hod`
(luanames.py), from the engine's own dump: tools/hodproxy/tests/harness/out/hod_names.txt, written by test_bh_api.exe
(build_api.cmd; its dump_hod_names walks the live `hod` table two levels deep, so the list is the engine's, never a
copy kept by hand). Run it after adding a hod.* call:
  python -I tools/hodlib/gen_hod_names.py [hod_names.txt]
`--check` exits 1 when hod_names.json differs from the dump (a call added without re-running this)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DUMP = os.path.join(ROOT, "tools", "hodproxy", "tests", "harness", "out", "hod_names.txt")
OUT = os.path.join(HERE, "hod_names.json")


def from_dump(path):
    names = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                k, t = line.rsplit(" ", 1)
                names[k] = t
    return names


def render(names):
    return json.dumps({"about": "what the behaviour engine puts under `hod` (two levels): gen_hod_names.py",
                       "names": dict(sorted(names.items()))}, indent=1) + "\n"


def main(argv):
    check = "--check" in argv
    args = [a for a in argv if a != "--check"]
    names = from_dump(args[0] if args else DUMP)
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
