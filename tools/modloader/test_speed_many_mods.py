"""The speed work for many mods and large levels keeps the results (2026-12-22): the shared package's files put in several
at a time (sharedpack.install: the same bytes, and everything back as it was when one fails), what a scan looks at once
(proxylog.py, enemyproxy.runtime_of: read again when the file changes), and the saved level's text.
  py -3 -I tools/modloader/test_speed_many_mods.py"""
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import chapterpack, enemyproxy, sharedpack  # noqa: E402
from modloader import hodmods  # noqa: E402

FAILS = []


def check(ok, what):
    print("%s %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def tree(folder):
    out = {}
    for d, _s, fs in os.walk(folder):
        for f in fs:
            with open(os.path.join(d, f), "rb") as h:
                b = h.read()
            if f == "mod.json":
                b = json.dumps(dict(json.loads(b), installed=""), sort_keys=True).encode()
            out[os.path.relpath(os.path.join(d, f), folder).replace(os.sep, "/")] = b
    return out


def plan(root, tag, count, change=()):
    """A Plan of `count` files, half made and half from a kept part; change: the numbers whose bytes differ."""
    def body(n):
        return b"%d %s" % (n, b"new" if n in change else b"old") * 50
    folder = os.path.join(root, "part_" + tag)
    made, parts, listing, kept = {}, {}, {}, {}
    for n in range(count):
        rel, b = "data/d%02d/f%04d.bin" % (n % 17, n), body(n)
        listing[rel] = [len(b), sharedpack._sha(b)]
        if n % 2:
            made[rel] = b
            continue
        kept[rel] = b
        p = os.path.join(folder, "f", *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(b)
    part = sharedpack.Part(folder, {r: (len(b), sharedpack._sha(b)) for r, b in kept.items()}, {}, {}, {}, {}, ())
    parts = {r: part for r in kept}
    info = "000info/package40.dat"
    made[info] = b"PackageInfo\r\n"
    listing[info] = [len(made[info]), sharedpack._sha(made[info])]
    return sharedpack.Plan(40, made, parts, listing, [], {}, (), {}, {}, "want " + tag, {}, {}, [])


def packages(tmp):
    content, headers, hdr = (os.path.join(tmp, n) for n in ("content", "headers", "x.header"))
    with open(hdr, "wb") as f:
        f.write(bytes(chapterpack.HEADER_SIZE))
    a, b = plan(tmp, "a", 120), plan(tmp, "b", 120, change=range(40, 60))
    at_once, got = sharedpack.FILES_AT_ONCE, {}
    for n in (1, at_once):   # (one at a time is what it did before)
        sharedpack.FILES_AT_ONCE = n
        shutil.rmtree(content, ignore_errors=True)
        one = sharedpack.install(a, content, headers, hdr)
        first = tree(one)
        two = sharedpack.install(b, content, headers, hdr, one)
        got[n] = (first, tree(two), sorted(os.listdir(content)), tree(headers))
    check(at_once > 1 and got[1] == got[at_once] and len(got[1][0]) == 122 and got[1][0] != got[1][1],
          "a package of 121 files, and one with 20 of them changed: the same files, 1 or %d at a time" % at_once)
    before = tree(one)
    broken = plan(tmp, "c", 120, change=range(80, 90))
    with open(broken.parts["data/%s" % "d12/f0080.bin"].path("data/d12/f0080.bin"), "wb") as f:
        f.write(b"damaged")
    try:
        sharedpack.install(broken, content, headers, hdr, two)
        said = ""
    except sharedpack.PackError as e:
        said = str(e)
    check("a kept file was damaged (data/d12/f0080.bin)" in said, "a damaged kept file is refused: %s" % said)
    check(not os.path.exists(broken.parts["data/d12/f0080.bin"].folder), "... that part is dropped, so it is made again")
    check(os.path.isdir(two) and tree(two) == before and sorted(os.listdir(content)) == got[1][2],
          "... and the package that was there is whole again, nothing left beside it")


def each():
    ran, lock, going = [], threading.Lock(), [0, 0]

    def put(rel, want):
        with lock:
            going[0] += 1
            going[1] = max(going)
        time.sleep(0.002)
        with lock:
            going[0] -= 1
            ran.append(rel)
        if want == "bad":
            raise ValueError(rel)
    names = [("f%d" % n, "") for n in range(300)]
    touched = []
    sharedpack._each(names, put, lambda: touched.append(1))
    check(sorted(ran) == sorted(n for n, _w in names) and 1 < going[1] <= sharedpack.FILES_AT_ONCE and len(touched) == 2,
          "every file once, at most %d at a time (%d seen)" % (sharedpack.FILES_AT_ONCE, going[1]))
    try:
        sharedpack._each([(n, "bad" if n in ("f20", "f21") else "") for n, _w in names], put, lambda: None)
        said = None
    except ValueError as e:
        said = str(e)
    done = len(ran)
    time.sleep(0.05)
    check(said == "f20" and going[0] == 0 and len(ran) == done, "the first bad one is raised, with none running any more")
    ran[:] = []
    sharedpack._each([("A", ""), ("b", ""), ("a", "")], put, lambda: None)
    check(ran == ["A", "b", "a"], "names that differ only in case: one after the other, in the list's order")


def looks(tmp):
    check(hodmods.Mods._proxylog() is hodmods.Mods._proxylog() and callable(hodmods.Mods._proxylog().fork_logs), "proxylog.py is loaded once")
    exe = os.path.join(tmp, "game.exe")
    for n in ("rexruntime.dll", "rexkernel.dll"):
        open(os.path.join(tmp, n), "w").close()

    def write(b):
        with open(exe, "wb") as f:
            f.write(b)
    write(b"MZ rexruntime.dll ")
    one = enemyproxy.runtime_of(exe), enemyproxy.runtime_of(exe)
    write(b"MZ rexkernel.dll and more")
    two = enemyproxy.runtime_of(exe)
    os.remove(os.path.join(tmp, "rexkernel.dll"))
    three = enemyproxy.runtime_of(exe)
    os.remove(exe)
    check(one == (("rexruntime.dll", "harmonyrecomp"),) * 2 and two == ("rexkernel.dll", "hodfork") and three == one[0] and
          enemyproxy.runtime_of(exe) == (None, None), "runtime_of: a changed exe, a library or an exe that goes are seen (%s, %s, %s)" % (one[0], two, three))


def text():
    f, d = io.StringIO(), {"a": [1, -2.5, 1e22, None, True, "\u00e9\u2028\"\\"], "b": {"3": {}, "x": []}, 7: float("inf")}
    json.dump(d, f)
    check(f.getvalue() == json.dumps(d), "a level's saved text: json.dumps writes what json.dump did")


if __name__ == "__main__":
    tmp_ = tempfile.mkdtemp(prefix="speed_many_")
    try:
        packages(tmp_)
        each()
        looks(tmp_)
        text()
    finally:
        shutil.rmtree(tmp_, ignore_errors=True)
    print("\n%d failure(s)" % len(FAILS))
    sys.exit(1 if FAILS else 0)
