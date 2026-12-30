"""hodlib/helperprog.py and tools/ownbin.cmd: a helper program in tools/bin is known to be built from this tree's sources or
from others, and no build writes through a tools/bin that is a link. In a temp folder; nothing is compiled. At the end, this
tree's own hodluac.exe.

  .venv/Scripts/python.exe -I tools/hodlib/test_helperprog.py"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import enemyrun, helperprog as H, luacheck, modtest  # noqa: E402

FAILS = []
BUILDS = {"hodmodtest": ("hodmod_test.exe", []), "enemyrun": ("hodenemy_run.exe", ["X"]), "luacheck": ("hodluac.exe", []),
          "hodxex": ("", []), "hodproxy": ("dxgi.dll", [])}


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def put(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def states(tmp):
    a, b = [[put(os.path.join(tmp, t, "engine", n), n.encode() + b"\n1\n") for n in ("one.h", "two.c")] for t in ("tree a", "tree b")]
    exe = os.path.join(tmp, "tree a", "bin", "x.exe")
    maker = put(os.path.join(tmp, "make.py"), b"import sys\nopen(sys.argv[1], 'ab').write(b'made ')\n")
    args = [sys.executable, "-I", maker, exe]
    check(H.state(exe, a) == "unknown", "no program: unknown")
    H.ensure(exe, a, args)
    check(H.state(exe, a) == "own" and H.state(exe, b) == "own", "built: own, for every tree with the same sources")
    H.ensure(exe, a, args)
    check(os.path.getsize(exe) == 5, "own: not built again")
    put(b[0], b"one.h\r\n1\r\n")
    check(H.state(exe, b) == "own", "other line ends are no other sources")
    more = [[put(os.path.join(tmp, t, n)) for t, n in (("tree a", "z/three.h"), (o, "engine/two.c"))] for o in ("a fork", "z fork")]
    check(H.digest(more[0]) == H.digest(more[1]), "where a second tree lies makes no difference")
    put(b[0], b"another branch")
    os.utime(b[0], (1, 1))
    check(H.state(exe, b) == "other", "a branch's older file with other text: other, though the program is newer")
    copy = os.path.join(tmp, "tree b", "bin", "x.exe")
    shutil.copytree(os.path.dirname(exe), os.path.dirname(copy))
    check(H.state(copy, a) == "own" and H.state(copy, b) == "other", "the same for a copy of tools/bin")
    H.ensure(copy, b, args[:-1] + [copy])
    check(H.state(copy, b) == "own" and os.path.getsize(copy) == 10 and H.state(exe, a) == "own" and os.path.getsize(exe) == 5,
          "built in the worktree: its own copy only")
    put(copy, b"by hand")
    check(H.state(copy, b) == "unknown", "a program replaced without its stamp: unknown")
    try:
        H.build(copy, b, [sys.executable, "-I", "-c", "print('why not'); raise SystemExit(3)"])
        check(False, "a failed build raises")
    except H.BuildError as e:
        check("why not" in str(e) and H.state(copy, b) == "unknown", "a failed build raises with its text and leaves no stamp")


def refusals(tmp):
    """The real build scripts, in a tree whose tools/bin is a link: they stop before anything is written."""
    import _winapi
    main, wt = os.path.join(tmp, "main (one)", "tools"), os.path.join(tmp, "a work tree", "tools")
    os.makedirs(wt)
    shutil.copy2(os.path.join(TOOLS, "ownbin.cmd"), wt)
    put(os.path.join(wt, "vsenv.cmd"), b"@exit /b 0\r\n")
    for n in BUILDS:
        put(os.path.join(main, "bin", n, "kept.txt"))
        os.makedirs(os.path.join(wt, n))
        shutil.copy2(os.path.join(TOOLS, n, "build.cmd"), os.path.join(wt, n))
    guard = lambda d: subprocess.run([os.path.join(wt, "ownbin.cmd"), d], capture_output=True, text=True, errors="replace")   # noqa: E731
    own, out = os.path.join(wt, "bin", "luacheck"), os.path.join(tmp, "elsewhere")
    check(guard(own).returncode == 0, "no tools/bin yet: allowed")
    os.makedirs(own)
    check(guard(own).returncode == 0, "a tools/bin of its own: allowed")
    shutil.rmtree(os.path.join(wt, "bin"))
    _winapi.CreateJunction(os.path.join(main, "bin"), os.path.join(wt, "bin"))
    try:
        check(H.shared(wt) and not H.shared(main), "shared(): the link is seen")
        check(guard(own).returncode == 1 and guard(os.path.join(wt, "bin")).returncode == 1 and guard(out).returncode == 0,
              "a link: refused, for a folder elsewhere allowed")
        for n, (_, args) in BUILDS.items():
            r = subprocess.run([os.path.join(wt, n, "build.cmd"), *args], capture_output=True, text=True, errors="replace")
            check(r.returncode != 0 and "refused: tools\\bin is a link" in r.stderr, "tools/%s/build.cmd refuses" % n)
        check(all(os.listdir(os.path.join(main, "bin", n)) == ["kept.txt"] for n in BUILDS), "nothing was written there")
        was, H.shared = H.shared, lambda *a: True
        try:
            H.build(os.path.join(own, "x.exe"), [], [sys.executable, "-I", "-c", ""])
            check(False, "build() refuses")
        except H.BuildError as e:
            check("worktree_data.py on" in str(e), "build() refuses and says what to do")
        finally:
            H.shared = was
    finally:
        os.rmdir(os.path.join(wt, "bin"))


def main():
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="hod_helperprog_"))
    try:
        states(tmp)
        if os.name == "nt":
            refusals(tmp)
    finally:
        shutil.rmtree(tmp)
    names = lambda files: {os.path.basename(f) for f in files}   # noqa: E731
    check({"runner.cpp", "build.cmd", "bh_engine.h", "lapi.c", "m3_env.c", "flags.txt"} <= names(modtest.sources(1)), "hodmod_test.exe's sources")
    if os.path.isdir(os.path.join(modtest.FORK_TREE, "src", "hod")):
        check({"runner.cpp", "bh_engine.h", "bh_values.h", "items.cpp", "flags.txt"} <= names(modtest.sources(2)), "hodmod_test2.exe's sources")
        check({"runner.cpp", "copies.h", "bcxclasses.h", "bh_itemext.h", "fork_stubs.inc", "hodai_vm.h"} <= names(enemyrun.sources(enemyrun.FORK_TREE)),
              "hodenemy_run.exe's sources")
    exe = luacheck.exe()
    if exe and os.name == "nt":
        s = H.state(exe, H.luacheck())
        check(s != "other", "tools/bin's hodluac.exe is built from this tree's sources (%s; else tools/luacheck/build.cmd)" % s)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
