"""The maker of HarmonyRecomp is named in this repository only where it is owed: the credit in OPENHOD.md and README.md, and the notices of the
files that hold HarmonyRecomp's code (user, 2026-12-26). Everywhere else the text says HarmonyRecomp, or the older PC build.

  py -3 -I src/hod/tests/check_names.py      exit code 1 with the lines that break it

HoD Tools has the same test for its own files: tools/test_names.py.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WORD = "wrexx" + "ial"
# path -> (how many lines, what each has to hold, why)
ALLOWED = {"OPENHOD.md": (2, re.compile(r"github\.com/|and contributors"), "the credit, with the link"),
           "README.md": (2, re.compile(r"github\.com/"), "the credit, with the link: the first thing readers of the source see")}
NOTICE = re.compile(r"and contributors")   # (a ported file's notice names its source beside it)
SOURCES = ("src/online/game/",)


def lines(root=ROOT):
    r = subprocess.run(["git", "-C", root, "grep", "-n", "-i", "-I", WORD], capture_output=True, text=True, encoding="utf-8")
    if r.returncode not in (0, 1):
        raise SystemExit("git grep: " + r.stderr)
    return [x.split(":", 2) for x in r.stdout.splitlines()]


def names(root=ROOT):
    r = subprocess.run(["git", "-C", root, "ls-files"], capture_output=True, text=True, encoding="utf-8", check=True)
    return [f for f in r.stdout.splitlines() if WORD in f.lower()]


def bad(found):
    out, seen = [], {}
    for path, no, text in found:
        if path in ALLOWED:
            seen[path] = seen.get(path, 0) + 1
            if ALLOWED[path][1].search(text) and seen[path] <= ALLOWED[path][0]:
                continue
        elif path.startswith(SOURCES) and NOTICE.search(text):
            continue
        out.append("%s:%s: %s" % (path, no, text.strip()[:140]))
    return out


def main():
    # the test's own test
    assert bad([["src/a.h", "1", "// as on X"]]) and not bad([["src/online/game/a.h", "1", "(X and contributors, BSD-3-Clause)"]])
    assert bad([["OPENHOD.md", "1", "X and contributors"]] * 3) and not bad([["OPENHOD.md", "1", "X and contributors"]] * 2)
    out = bad(lines()) + ["the file name " + f for f in names()]
    print("\n".join(out) or "check_names: ok")
    if out:
        print("check_names: %d places name the maker of HarmonyRecomp; say HarmonyRecomp, or the older PC build" % len(out))
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main())
