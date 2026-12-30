"""The Mod Loader's package sync when a host character's seat moves (T-modloader-seat-move-clash; mod author's notes
2026-12-12 §1): Nathan, Sonia and Gabriel were on seats 12-14; Sonia off moves Gabriel to seat 12 while Nathan's
package, made again later in the same sync, still holds seat 12's body file. The sync takes that pending package out
first, so Gabriel installs and Nathan is made again; a clash with a package that is not part of this sync (or with a
file both really carry) is still refused. modloader._hodmod_packages_sync runs for real; the package store
(modpackage.installed / install / uninstall), the package assembly and the steps after it are faked, on a temp folder.
Nothing is built and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_seat_move_sync.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import build_package, hodmod, modpackage  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []
PATCH = type("Patch", (), {"files": {}})()   # (the mod's own files: assemble is faked)


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


class Store:
    """The content folder: HoDGameMod_NN folders with a mod.json (key) and their data files."""

    def __init__(self, mk):
        self.mk, self.log = mk, []

    def put(self, pkg, key, files):
        d = os.path.join(self.mk, "%s%02d" % (modpackage.PREFIX, pkg))
        os.makedirs(os.path.join(d, "000info"), exist_ok=True)
        with open(os.path.join(d, "mod.json"), "w") as f:
            json.dump({"mod": key[0], "id": key[1], "package": pkg}, f)
        for r, b in files.items():
            p = os.path.join(d, *r.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(b)

    def installed(self, mk, dup=None):
        out = {}
        for name in sorted(os.listdir(mk)):
            p = os.path.join(mk, name, "mod.json")
            if name.startswith(modpackage.PREFIX) and os.path.isfile(p):
                j = json.load(open(p))
                out[(j["mod"], j["id"])] = {"package": j["package"], "folder": os.path.join(mk, name), "sha256": "",
                                            "name": name}
        return out

    def install(self, files, mk, hd, pkg, header, mid, spec, extra=None):
        self.log.append(("install", mid, pkg))   # (as modpackage.install: the folder is replaced whole)
        shutil.rmtree(os.path.join(mk, "%s%02d" % (modpackage.PREFIX, pkg)), ignore_errors=True)
        self.put(pkg, (mid, spec["id"]), files)

    def uninstall(self, mk, hd, pkg, name=None):
        self.log.append(("uninstall", name))
        shutil.rmtree(os.path.join(mk, name or "%s%02d" % (modpackage.PREFIX, pkg)), ignore_errors=True)
        return True


def body(seat, who):
    return {"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat): ("%s on %d" % (who, seat)).encode()}


def run(store, wanted, seats):
    """One sync: wanted = [(mod id, package number)], seats = {mod id: this start's seat}."""
    mods = [({"id": mid, "title": mid.title(), "version": 1, "uuid": None, "patch": PATCH, "check": {}},
             {"id": "pkg", "title": mid.title(), "max_package": 99}) for mid, _n in wanted]
    ml._pkg_wanted = lambda cfg: mods
    ml.modpackage.assemble = lambda spec, files, res, pkg, read, mod_id=None: body(seats[mod_id], mod_id)
    failed = []
    notes = ml._hodmod_packages_sync({}, failed)
    return notes, failed


def main():
    tmp = tempfile.mkdtemp(prefix="seat_move_")
    mk, hd, gd = (os.path.join(tmp, n) for n in ("content", "headers", "game"))
    for d in (mk, hd, gd):
        os.makedirs(d)
    store = Store(mk)
    names = ("_pkg_wanted", "marketplace", "headers_dir", "game_data_dir", "_start_bench", "_start_seat", "state",
             "_player_modules", "_character_hosts", "_mod_enemy_kits", "_relist", "_hodmod_package_number")
    saved = {n: getattr(ml, n) for n in names}
    saved_mp = {n: getattr(ml.modpackage, n) for n in ("installed", "install", "uninstall", "assemble", "reseat",
                                                        "content_hash")}
    saved_other = (ml.hodmod.start_package, ml.HODMODS.game_files, ml.HODMODS.resources_of,
                   build_package.header_template, ml.hodmod.Stack)
    try:
        ml.marketplace, ml.headers_dir, ml.game_data_dir = (lambda c: mk), (lambda c: hd), (lambda c: gd)
        ml._start_bench = lambda m, spec: None
        ml._start_seat = lambda m, spec: 0
        ml.state = lambda sync=False: {"free_packages": [70, 71, 72]}
        for n in ("_player_modules", "_character_hosts", "_mod_enemy_kits"):
            setattr(ml, n, lambda *a: None)
        ml._relist = lambda cfg, notes: None
        ml._hodmod_package_number = lambda cfg, spec, taken, free: min(x for x in free if x not in taken)
        ml.modpackage.installed, ml.modpackage.install, ml.modpackage.uninstall = \
            store.installed, store.install, store.uninstall
        ml.modpackage.reseat = lambda spec, seat: spec
        ml.modpackage.content_hash = lambda files, title: "changed"   # (never "as installed": each is made again)
        ml.hodmod.start_package = lambda spec, plan: spec
        ml.HODMODS.game_files = lambda cfg: {}
        ml.HODMODS.resources_of = lambda patch: None
        ml.HODMODS.patches = lambda: []   # (no format 2 mod here: collision-shapes is one since v13, and this test is about the format 1 sync)
        build_package.header_template = lambda hd: b"header"
        ml.hodmod.Stack = lambda *a: None

        # Nathan on 12 (package 63), Gabriel on 14 (58); Sonia, off, is already gone. This start: Gabriel 12, Nathan 13.
        store.put(63, ("nathan", "pkg"), body(12, "nathan"))
        store.put(58, ("gabriel", "pkg"), body(14, "gabriel"))
        notes, failed = run(store, [("gabriel", 58), ("nathan", 63)], {"gabriel": 12, "nathan": 13})
        check(not failed, "seat move: no package fails (%s)" % failed)
        got = {n: open(os.path.join(mk, "%s%02d" % (modpackage.PREFIX, p), "data", "opd", "player", "chost%d" % s,
                                    "p_ch%d.opd" % s), "rb").read() for n, p, s in (("gabriel", 58, 12), ("nathan", 63, 13))}
        check(got == {"gabriel": b"gabriel on 12", "nathan": b"nathan on 13"},
              "seat move: Gabriel's package has seat 12's body, Nathan's seat 13's (%s)" % got)
        check(not os.path.exists(os.path.join(mk, modpackage.PREFIX + "63", "data", "opd", "player", "chost12")),
              "seat move: Nathan's old seat-12 file is gone")
        check(store.log.index(("uninstall", modpackage.PREFIX + "63")) < store.log.index(("install", "gabriel", 58)),
              "seat move: Nathan's pending package is taken out before Gabriel's goes in (%s)" % store.log)

        # A swap: Gabriel 12 -> 13, Nathan 13 -> 12.
        store.log[:] = []
        notes, failed = run(store, [("gabriel", 58), ("nathan", 63)], {"gabriel": 13, "nathan": 12})
        check(not failed, "seat swap: both install (%s)" % failed)

        # A clash with a package outside this sync is still refused (and that package is left alone).
        store.put(40, ("other", "pkg"), body(14, "other"))
        store.log[:] = []
        notes, failed = run(store, [("gabriel", 58), ("other", 40)], {"gabriel": 14, "other": 14})
        check(len(failed) == 1 and "which the installed package" in failed[0],
              "a file two mods really both carry: one is refused with the clash reason (%s)" % failed)
        store.log[:] = []
        shutil.rmtree(os.path.join(mk, modpackage.PREFIX + "58"))
        store.put(30, ("stranger", "pkg"), body(12, "stranger"))   # (installed, but not wanted this start)
        ml.modpackage.uninstall = lambda *a, **k: True               # (so the off-mod clean-up leaves it in place)
        notes, failed = run(store, [("gabriel", 58)], {"gabriel": 12})
        check(len(failed) == 1 and modpackage.PREFIX + "30" in failed[0],
              "a clash with a package not in this sync is refused, naming it (%s)" % failed)
    finally:
        for n, v in saved.items():
            setattr(ml, n, v)
        for n, v in saved_mp.items():
            setattr(ml.modpackage, n, v)
        (ml.hodmod.start_package, ml.HODMODS.game_files, ml.HODMODS.resources_of, build_package.header_template,
         ml.hodmod.Stack) = saved_other
        shutil.rmtree(tmp, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
