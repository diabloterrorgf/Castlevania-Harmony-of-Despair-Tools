"""tools/worktree_data.py and the tests' own paths.json (HOD_PATHS_JSON), in a temp folder: what a worktree lacks is joined or
copied, taking it off never touches what the links lead to, and nothing that was there is replaced.

  .venv/Scripts/python.exe -I tools/test_worktree_data.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import worktree_data as W  # noqa: E402
from hodlib import gamepaths  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def put(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def tree(d):
    return sorted(os.path.relpath(os.path.join(b, f), d) for b, _, fs in os.walk(d) for f in fs)


def main():
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="hod_worktree_"))
    was = os.environ.get("HOD_PATHS_JSON")
    try:
        top, wt = os.path.join(tmp, "main checkout"), os.path.join(tmp, "main checkout", "work", "wt")
        git = lambda *a, cwd=top: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], cwd=cwd,   # noqa: E731
                                                 check=True, capture_output=True)
        put(os.path.join(top, "tools", "a.py"))
        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "one")
        git("worktree", "add", "-q", wt)
        for n in ("library/one.txt", "recomps/gamefiles/assets/data.bin", "work/re/image.bin", "tools/bin/tool.exe", "Castlevania - Test.zip",
                  "projects/ch1_remake.json", "work/host/h.txt"):
            put(os.path.join(top, *n.split("/")), "main " + n)
        put(os.path.join(top, "work", "host", "deep", "d.txt"), "main d")
        put(os.path.join(top, "tools", "bin", "helper", "helper.exe"), "main helper")
        put(os.path.join(wt, "work", "host", "own.txt"), "mine")
        put(os.path.join(wt, "work", "host", "deep", "own.txt"), "mine")
        put(os.path.join(wt, "tools", "bin", "helper", "helper.exe.lock"), "a build that failed here")
        check(W.main_checkout(top) is None, "the main checkout is no worktree")
        check(os.path.normcase(W.main_checkout(wt) or "") == os.path.normcase(top), "a worktree knows its main checkout")
        before = tree(top)
        made = W.on(top, wt)
        check(sorted(made) == ["library", "recomps/gamefiles"] and W.joined(wt) == [n for n in W.JOIN if n in made],
              "the big folders are joined: %s" % made)
        check(all(os.path.isfile(os.path.join(wt, *n.split("/"))) for n in ("library/one.txt", "work/re/image.bin", "projects/ch1_remake.json",
              "Castlevania - Test.zip")) and not W.is_link(os.path.join(wt, "work", "re")), "the small ones are copies")
        check(tree(os.path.join(wt, "work", "host")) == sorted([os.path.join("deep", "d.txt"), os.path.join("deep", "own.txt"), "h.txt", "own.txt"]),
              "a folder that was there gets what it lacks and keeps its own")
        check(tree(os.path.join(wt, "tools", "bin")) == [os.path.join("helper", "helper.exe.lock"), "tool.exe"],
              "a helper program's folder is never mixed from two builds")
        put(os.path.join(wt, "work", "host", "h.txt"), "changed")
        check(W.on(top, wt) == [], "again: nothing new, so a run takes off only what it joined itself")
        with open(os.path.join(wt, "work", "host", "h.txt"), encoding="utf-8") as f:
            check(f.read() == "changed", "and no file that is there is replaced")
        check("external" in W.missing(top, wt) and "library" not in W.missing(top, wt), "what neither has is named")
        put(os.path.join(wt, "work", "re", "image.bin"), "changed")
        with open(os.path.join(top, "work", "re", "image.bin"), encoding="utf-8") as f:
            check(f.read() == "main work/re/image.bin", "a test's write to a copy stays in the worktree")
        tool = os.path.join(wt, "tools", "bin", "tool.exe")   # (a build in the worktree)
        check(os.path.isfile(tool) and not W.is_link(os.path.dirname(tool)), "tools/bin is the worktree's own copy")
        put(tool, "built here")
        with open(os.path.join(top, "tools", "bin", "tool.exe"), encoding="utf-8") as f:
            check(f.read() == "main tools/bin/tool.exe", "a build there leaves the main checkout's program as it was")
        shutil.rmtree(os.path.dirname(tool))   # (joined, as before 25 December 2026)
        W._link(os.path.join(top, "tools", "bin"), os.path.dirname(tool))
        check(W.joined(wt)[-1] == "tools/bin", "an old link to tools/bin is known")
        W.on(top, wt)
        check(not W.is_link(os.path.dirname(tool)) and os.path.isfile(tool) and os.path.isfile(os.path.join(top, "tools", "bin", "tool.exe")),
              "and replaced by a copy")
        shutil.rmtree(os.path.dirname(tool))
        W._link(os.path.join(top, "tools", "bin"), os.path.dirname(tool))
        part = os.path.join(wt, "work", "all_tests", "part1", "library")   # (a test run that was stopped left this)
        os.makedirs(os.path.dirname(part))
        W._link(os.path.join(top, "library"), part)
        check(W.off(["library"], wt) == ["library"] and W.off(["library"], wt) == [], "one folder taken off, once")
        check(sorted(W.off(root=wt)) == ["recomps/gamefiles", "tools/bin", "work/all_tests/part1/library"] and W.joined(wt) == [] and
              not W.links_below(wt), "all of them taken off, a stopped run's too")
        shutil.rmtree(wt)
        check([n for n in tree(top) if not n.startswith((".git", "work" + os.sep + "wt"))] ==
              [n for n in before if not n.startswith((".git", "work" + os.sep + "wt"))], "the worktree deleted: the main checkout has every file")

        # the tests' paths.json in place of the checkout's
        p = os.path.join(tmp, "paths.json")
        put(p, json.dumps({"exe": "C:/tests/harmonyrecomp.exe"}))
        os.environ["HOD_PATHS_JSON"] = p
        check(gamepaths._override() == {"exe": "C:/tests/harmonyrecomp.exe"}, "HOD_PATHS_JSON: read in place of the checkout's paths.json")
        root = gamepaths.ROOT
        gamepaths.ROOT = tmp
        put(os.path.join(tmp, "paths.json"), json.dumps({"exe": "own"}))
        os.environ["HOD_PATHS_JSON"] = os.path.join(tmp, "none.json")
        check(gamepaths._override() == {"exe": "own"}, "not for a ROOT a test made up")
        gamepaths.ROOT = root
        check(gamepaths._override() == {}, "a file that isn't there: no choice, not the player's")
    finally:
        os.environ.pop("HOD_PATHS_JSON", None)
        if was is not None:
            os.environ["HOD_PATHS_JSON"] = was
        W.off(root=os.path.join(tmp, "main checkout", "work", "wt"))
        shutil.rmtree(tmp, onexc=lambda f, q, e: (os.chmod(q, 0o600), f(q)))
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
