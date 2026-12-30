"""Make the GitHub release folder from the finished package (run tools/make_package.py first).

  python tools/make_github_release.py   -> dist/github-release-<version>/

The folder holds what gets dragged onto GitHub's "Draft a new release" page:
  HoD-Editor-<version>.zip         the package (Dana's five mods in it are checked: hodlib/danamods.py); its licenses, notices,
                                   terms and privacy policy are this checkout's
  HODMOD_REFERENCE_FOR_AI.md       the .hodmod reference (every field, rule and error; for modders and their AIs)
  MARKUP_AND_BUILD.md              the longer .hodmod guide
The release description (RELEASE_DESCRIPTION.md) and the upload steps (HOW_TO_UPLOAD.md) are written next to them
by hand and are kept when this runs again."""
import os
import shutil
import sys
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import danamods, legaltexts, termsgate   # noqa: E402
from hodlib.version import VERSION   # noqa: E402

PACKAGE = os.path.join(ROOT, "dist", "HoD Editor")
OUT = os.path.join(ROOT, "dist", "github-release-" + VERSION)
STAGE = os.path.join(ROOT, "work", "github_release_stage")
# (the compiled code ported from two of Dana's older mods: never shipped, hodlib/proxyrelease.DANA_PACKAGES)
LEFT_OUT_DIRS = (("tools", "nathanmodule", "src"), ("tools", "cotmmodule", "src"))
DOCS = ("HODMOD_REFERENCE_FOR_AI.md", "MARKUP_AND_BUILD.md")


def main():
    if not os.path.isdir(PACKAGE):
        raise SystemExit("no package at %s: run python tools/make_package.py first" % PACKAGE)
    with open(os.path.join(PACKAGE, "CHANGELOG.txt"), encoding="utf-8") as f:
        top = next((ln for ln in f if ln.startswith("## ")), "")
    if not top.startswith("## " + VERSION):
        raise SystemExit("the package is not %s (its CHANGELOG starts %r): run make_package.py again" % (VERSION, top))
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    stage = os.path.join(STAGE, "HoD Editor")
    shutil.copytree(PACKAGE, stage)
    mods = os.path.join(stage, "HoD Editor Files", "tools", "modloader", "mods")
    wrong = danamods.package_problems(mods)   # (the five, in format 2, and nothing else of Dana's)
    if wrong:
        raise SystemExit("Dana's mods in the package aren't as they may ship: run make_package.py again\n  " + "\n  ".join(wrong))
    for parts in LEFT_OUT_DIRS:
        d = os.path.join(stage, "HoD Editor Files", *parts)
        if os.path.isdir(d):   # (0.6.0+: make_package no longer ships them; older packages still did)
            shutil.rmtree(d)
    asked = [os.path.join(d, f) for d, _, names in os.walk(stage) for f in names if f == termsgate.ANSWER]
    if asked:   # (a package that was started once: nobody who gets it would be asked about the terms)
        raise SystemExit("the package was started and holds an answer to the terms (%s): run make_package.py again" % asked[0])
    legaltexts.copy(ROOT, stage)
    sys.path.insert(0, TOOLS)
    import leakcheck
    leaks = leakcheck.scan([stage])
    if leaks:
        raise SystemExit("these files name your user folder:\n  " + "\n  ".join(os.path.relpath(p, stage) for p in leaks))
    import usernames
    named = usernames.scan([stage])
    if named:
        raise SystemExit("these files hold an account user name (usernames.py):\n  " + "\n  ".join(os.path.relpath(p, stage) for p in named))
    os.makedirs(OUT, exist_ok=True)
    z = os.path.join(OUT, "HoD-Editor-%s.zip" % VERSION)
    if os.path.exists(z):
        os.remove(z)
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for root, _, files in os.walk(stage):
            for f in files:
                p = os.path.join(root, f)
                zf.write(p, os.path.relpath(p, STAGE))
    for f in DOCS:
        shutil.copy2(os.path.join(ROOT, "docs", f), os.path.join(OUT, f))
    shutil.rmtree(STAGE)
    print("GitHub release folder: %s (zip %d MB)" % (OUT, os.path.getsize(z) // 2 ** 20))


if __name__ == "__main__":
    main()
