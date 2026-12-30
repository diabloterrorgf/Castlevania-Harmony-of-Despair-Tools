"""Offline tests of the Mod Loader's Reload (spec v0.20 F, v0.21 F; the engine's side: bh_reload.h): the block's
"reload" key, behaviourmod.reload_files / reload_request / clear_reload, and hodmods.Mods.reloadable /
reload_behaviour on a start made by write_mods. python -I tools/modloader/test_reload.py"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import behaviourmod as bt, hodmod  # noqa: E402
from modloader import hodmods  # noqa: E402

FAILS = []
FAM = ("harmonyrecomp",)


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, part, errors=(bt.BehaviourError,)):
    try:
        fn()
    except errors as e:
        return part in str(e)
    return False


def block(files, **extra):
    b = {"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}], "families": ["harmonyrecomp"],
         "data": {"cfg": "files/behaviour/cfg.json"}}
    b.update(extra)
    return bt.parse_block(b, set(files), FAM)


def read(root, mid, name):
    with open(os.path.join(root, "behaviour", mid, name), "rb") as f:
        return f.read()


def test_block():
    files = {"files/behaviour/main.lua": b"x = 1", "files/behaviour/cfg.json": b"{}"}
    check(block(files)["reload"] == "stage", "block: reload is stage by default")
    check(block(files, reload="now")["reload"] == "now", "block: reload now")
    check(raises(lambda: block(files, reload="soon"), 'behaviour.reload: "stage"'), "block: a bad reload is refused")


def test_files(root):
    files = {"files/behaviour/main.lua": b"x = 1", "files/behaviour/cfg.json": b'{"n": 1}'}
    b1 = block(files)
    store = {"uuid": "0" * 31 + "1"}
    bt.write_mods(root, [("rm", b1, files, True)], stores={"rm": store})
    started = read(root, "rm", "behaviour.txt")
    check(b"uuid " in started and b"debug 1" in started, "start: behaviour.txt with its store and debug lines")
    new = dict(files, **{"files/behaviour/main.lua": b"x = 2", "files/behaviour/cfg.json": b'{"n": 5}'})
    changed = bt.reload_files(root, "rm", block(new), new, True)
    check(sorted(changed) == ["cfg.json", "main.lua"], "reload_files: the changed files: %r" % changed)
    check(read(root, "rm", "main.lua") == b"x = 2" and read(root, "rm", "cfg.json") == b'{"n": 5}',
          "reload_files: new script and data written")
    check(read(root, "rm", "behaviour.txt") == started, "reload_files: behaviour.txt kept (store lines and all)")
    check(bt.reload_files(root, "rm", block(new), new, True) == [], "reload_files: nothing changed: nothing written")
    more = dict(new, **{"files/behaviour/more.json": b"1"})
    b3 = bt.parse_block({"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
                         "families": ["harmonyrecomp"], "data": {"cfg": "files/behaviour/cfg.json",
                                                            "more": "files/behaviour/more.json"}}, set(more), FAM)
    check(raises(lambda: bt.reload_files(root, "rm", b3, more, True), "rm changed (its data files)"),
          "reload_files: a new data file needs a new start")
    check(not os.path.exists(os.path.join(root, "behaviour", "rm", "more.json")), "reload_files: refused: nothing written")
    two = dict(new, **{"files/behaviour/b.lua": b"y = 1"})
    b4 = bt.parse_block({"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"},
                                               {"id": "b", "lua": "files/behaviour/b.lua"}],
                         "families": ["harmonyrecomp"], "data": {"cfg": "files/behaviour/cfg.json"}}, set(two), FAM)
    check(raises(lambda: bt.reload_files(root, "rm", b4, two, True), "(its scripts)"), "reload_files: a new script")
    check(raises(lambda: bt.reload_files(root, "rm", block(new), new, False), "(its Debug switch)"),
          "reload_files: the Debug switch is the start's")
    check(raises(lambda: bt.reload_files(root, "other", block(new), new, True), "not one of this start's"),
          "reload_files: a mod not in this start")


def test_request(root):
    bt.clear_reload(root)
    path = os.path.join(root, "behaviour", bt.RELOAD_FILE)
    s1 = bt.reload_request(root, "rm", "stage")
    s2 = bt.reload_request(root, "zz", "now")
    s3 = bt.reload_request(root, "rm", "stage")
    with open(path, "rb") as f:
        text = f.read()
    check(text == b"rm %d stage\nzz %d now\n" % (s3, s2), "reload_request: one line per mod, LF: %r" % text)
    check(s3 != s1 and 0 < s3 <= 4000000000, "reload_request: a new number each time, 32-bit")
    check(raises(lambda: bt.reload_request(root, "rm", "soon"), "bad reload request"), "reload_request: bad kind")
    bt.clear_reload(root)
    check(not os.path.exists(path), "clear_reload: the file goes")


class Patch:
    def __init__(self, files, uuid="0" * 31 + "1", **extra):
        self.files, self.uuid = files, uuid
        self.m = {"behaviour": block(files, **extra)}


def test_mods(root):
    files = {"files/behaviour/main.lua": b"x = 1", "files/behaviour/cfg.json": b"{}"}

    def entry(mid, p, debug):
        return {"id": mid, "title": mid.upper(), "patch": p, "check": {"plan": {"features": ["behaviour"]}},
                "chosen": {bt.DEBUG_OPTION: "on"} if debug else {}}
    M = hodmods.Mods.__new__(hodmods.Mods)
    M.bh_start = None
    M.feature_root = lambda: root
    act = [entry("ra", Patch(files, reload="now"), True), entry("rb", Patch(files), False)]
    bt.write_mods(root, [("ra", act[0]["patch"].m["behaviour"], files, True),
                         ("rb", act[1]["patch"].m["behaviour"], files, False)])
    check(M.reloadable() == [], "reloadable: none before a start")
    M.bh_start = {"act": act, "installed": None, "fields": False}
    check(M.reloadable() == [{"id": "ra", "title": "RA", "when": "now"}], "reloadable: the Debug mods, with when")
    now = {"ra": Patch(dict(files, **{"files/behaviour/main.lua": b"x = 9"}), reload="now")}
    M.patch_of = lambda mid: now.get(mid)
    r = M.reload_behaviour("ra")
    check(r["when"] == "now" and r["changed"] == ["main.lua"] and r["seq"] > 0, "reload_behaviour: %r" % r)
    check(read(root, "ra", "main.lua") == b"x = 9", "reload_behaviour: the mod file's new script written")
    with open(os.path.join(root, "behaviour", bt.RELOAD_FILE), "rb") as f:
        check(f.read() == b"ra %d now\n" % r["seq"], "reload_behaviour: the request line")
    check(raises(lambda: M.reload_behaviour("rb"), "turn Debug on for RB", hodmod.PatchError),
          "reload_behaviour: not a Debug mod: refused")
    check(raises(lambda: M.reload_behaviour("nope"), "Reload is for this start's", hodmod.PatchError),
          "reload_behaviour: not in this start")
    now["ra"] = Patch(files, uuid="0" * 31 + "2", reload="now")
    check(raises(lambda: M.reload_behaviour("ra"), "another uuid", hodmod.PatchError), "reload_behaviour: a new uuid")
    now["ra"] = None
    check(raises(lambda: M.reload_behaviour("ra"), "gone or has no scripts", hodmod.PatchError),
          "reload_behaviour: the file gone")
    two = dict(files, **{"files/behaviour/b.lua": b"y = 1"})
    p = Patch(files, reload="now")
    p.files, p.m = two, {"behaviour": bt.parse_block(
        {"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"},
                               {"id": "b", "lua": "files/behaviour/b.lua"}], "families": ["harmonyrecomp"],
         "data": {"cfg": "files/behaviour/cfg.json"}, "reload": "now"}, set(two), FAM)}
    now["ra"] = p
    check(raises(lambda: M.reload_behaviour("ra"), "was not reloaded: ra changed (its scripts)", hodmod.PatchError),
          "reload_behaviour: a changed manifest is refused")


def main():
    root = tempfile.mkdtemp(prefix="reload_")
    try:
        test_block()
        test_files(root)
        test_request(root)
        test_mods(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failed" % len(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
