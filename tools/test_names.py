"""The maker of HarmonyRecomp is named in what we publish only where it is owed: the thank-you in the credits and the licence
notices (user, 2026-12-26). Everywhere else the text says HarmonyRecomp vX.Y.Z, or the older PC build. Looks at every file git
knows, inside packed mods and zips too, and at file names. Our own history (docs/research, docs/start_here, work/) is left as it is;
its few files that are published are checked in tools/test_publish_snapshot.py.

  .venv/Scripts/python.exe -I tools/test_names.py             the check
  ...                         tools/test_names.py FOLDER      a folder that isn't a git checkout (a package, a public snapshot)

The fork's own: src/hod/tests/check_names.py there.
"""
import io
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORD = b"wrexx" + b"ial"
HISTORY = ("docs/research/", "docs/start_here/", "work/")
# path (or its end, in a package) -> (at most this many lines, why)
ALLOWED = {
    "README.md": (4, "the credit; the other lines are being taken out (T-docs-readme-openhod)"),
    "NOTICE.md": (1, "HarmonyRecomp's licence line, with its link"),
    "tools/modloader/static/credits.json": (1, "the thank-you in Credits & License"),
    "tools/recompfork/app_licenses.py": (1, "HarmonyRecomp's licence in the phone app, with its link"),
    "tools/hodlib/hodmod.py": (1, "the word mods from before December 2026 have for the older PC build: read, never written (its test takes the word from there)"),
    "tools/hodlib/tests/yoko-dive-kick-v2.hodmod": (9, "... a mod of that time, as players have it"),
    "tools/hodlib/test_no_shared_dlls.py": (6, "the folder name in level and enemy files of older tools, whose DLLs are ignored"),
    "tools/hodsense/hs_setup.py": (2, "links in test kits made before 23 December 2026: taken off before such a kit is deleted"),
}
FAILS = []


def check(c, what, detail=""):
    print(("ok   " if c else "FAIL ") + what + ("" if c else "\n       " + str(detail)))
    if not c:
        FAILS.append(what)


def hits(name, data, depth=0):
    """[line or place] of the word in a file's bytes, also in the files of a zip."""
    if zipfile.is_zipfile(io.BytesIO(data)) and depth < 3:
        out = []
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                out += ["%s: %s" % (n, h) for h in ([n] if WORD in n.lower().encode() else []) + hits(n, z.read(n), depth + 1)]
        return out
    return [x.strip()[:150].decode("utf-8", "replace") for x in data.split(b"\n") if WORD in x.lower()] if WORD in data.lower() else []


def files(folder):
    if folder == ROOT and os.path.exists(os.path.join(ROOT, ".git")):   # (else the source from a zip: every file)
        r = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, check=True)
        return [f for f in r.stdout.decode("utf-8").split("\0") if f]
    return [os.path.relpath(os.path.join(b, f), folder).replace("\\", "/") for b, ds, fs in os.walk(folder) for f in fs if "/.git" not in b.replace("\\", "/")]


def allowed(path):
    for p, (n, _why) in ALLOWED.items():
        if path == p or path.endswith("/" + p) or (path.endswith(".txt") and path.rsplit("/", 1)[-1] == p.replace(".md", ".txt")):
            return n
    return 0


def scan(folder=ROOT, names=None):
    """-> ([what breaks it], {allowed path: lines found}). names: only these files (a public snapshot's: test_publish_snapshot.py)"""
    bad, used = [], {}
    for f in names if names is not None else files(folder):
        if names is None and folder == ROOT and f.startswith(HISTORY):
            continue
        if WORD in f.lower().encode():
            bad.append("the file name " + f)
        try:
            with open(os.path.join(folder, f), "rb") as h:
                found = hits(f, h.read())
        except OSError:   # (taken out and not committed yet)
            continue
        if found:
            n = allowed(f)
            used[f] = len(found)
            if len(found) > n:
                bad.append("%s: %d lines, %d allowed: %s" % (f, len(found), n, " | ".join(found[:4])))
    return bad, used


def main():
    folder = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    # the test's own test: a plain file, a packed one
    word = WORD.decode().capitalize()
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hodmod.json", '{"summary": "%s"}' % word)
    check(hits("a", ("x\nmade for %s\n" % word).encode()) == ["made for " + word] and len(hits("a.hodmod", b.getvalue())) == 1 and
          not hits("a", b"HarmonyRecomp"), "the word is found in a text and inside a packed mod")
    bad, used = scan(folder)
    check(not bad, "the maker of HarmonyRecomp is named in the credits and the licence notices only", "\n       ".join(bad[:40]) +
          "\n       Say HarmonyRecomp v0.6.0, or the older PC build; a place that must keep the word goes into ALLOWED with its reason.")
    if folder == ROOT:
        idle = sorted(set(ALLOWED) - set(used))
        check(not idle, "every allowed place still needs it", idle)
        for f in ("README.md", "NOTICE.md", "tools/modloader/static/credits.json"):
            check(used.get(f), "the credit is there: " + f)
    print("FAILED: %d" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
