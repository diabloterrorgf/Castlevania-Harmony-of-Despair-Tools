"""The Mod Loader's package sync writes an OpenHoD build's character declarations (T-recomp-fork-uuid-char-tools):
each installed package that holds a character carries openhod_ids.json (hodlib/forkchars.py) with the def path as
installed (this start's seat), `hidden` and `equips`; nothing is written when the build doesn't list "ids" (the
proxy route and older builds). modloader._hodmod_packages_sync runs for real; the package store and the steps
after it are faked, on a temp folder. Nothing is built and the game is never started.
  py -3 -I tools/modloader/test_fork_char_decls.py"""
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
CHAR = "11111111-1111-4111-8111-111111111111"
SOMA = "44ecf1ca-9040-5afa-90a1-5c8f89af0c52"
PKG = "44444444-4444-4444-8444-444444444444"
MADE = "data/player/player_test13.def"
NOW = "data/player/player_test15.def"   # (this start's seat)
PATCH = type("Patch", (), {"files": {}, "m": {"characters": [
    {"uuid": CHAR, "name": "Vlad", "hidden": False, "equips": {"like": SOMA}, "package": "pkg", "def": MADE}]}})()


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


def run(store, fork):
    spec = {"id": "pkg", "title": "Vlad", "max_package": 99, "uuid": PKG,
            "make": {MADE: {"kind": "def-clone", "params": {}}}}
    moved = {"id": "pkg", "title": "Vlad", "max_package": 99, "uuid": PKG,
             "make": {NOW: {"kind": "def-clone", "params": {}}}}
    mods = [({"id": "vlad", "title": "Vlad", "version": 1, "uuid": None, "patch": PATCH, "check": {}}, spec)]
    ml._pkg_wanted = lambda cfg: mods
    ml.modpackage.assemble = lambda spec, files, res, pkg, read, mod_id=None: {"data/menu/x.dds": b"x"}
    ml.modpackage.reseat = lambda spec, seat: moved
    ml.HODMODS.fork_has = lambda cfg, f: fork and f == "ids"
    failed = []
    notes = ml._hodmod_packages_sync({}, failed)
    return notes, failed


def main():
    tmp = tempfile.mkdtemp(prefix="fork_char_decls_")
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
    had_fork_has = "fork_has" in vars(ml.HODMODS)
    try:
        ml.marketplace, ml.headers_dir, ml.game_data_dir = (lambda c: mk), (lambda c: hd), (lambda c: gd)
        ml._start_bench = lambda m, spec: None
        ml._start_seat = lambda m, spec: 15
        ml.state = lambda sync=False: {"free_packages": [70, 71, 72]}
        for n in ("_player_modules", "_character_hosts", "_mod_enemy_kits"):
            setattr(ml, n, lambda *a: None)
        ml._relist = lambda cfg, notes: None
        ml._hodmod_package_number = lambda cfg, spec, taken, free: min(x for x in free if x not in taken)
        ml.modpackage.installed, ml.modpackage.install, ml.modpackage.uninstall = \
            store.installed, store.install, store.uninstall
        ml.modpackage.content_hash = lambda files, title: "changed"
        ml.hodmod.start_package = lambda spec, plan: spec
        ml.HODMODS.game_files = lambda cfg: {}
        ml.HODMODS.resources_of = lambda patch: None
        ml.HODMODS.patches = lambda: []   # (no format 2 mod here: collision-shapes is one since v13, and this test is about the format 1 sync)
        build_package.header_template = lambda hd: b"header"
        ml.hodmod.Stack = lambda *a: None

        ids = os.path.join(mk, modpackage.PREFIX + "70", "openhod_ids.json")
        notes, failed = run(store, False)
        check(not failed and not os.path.exists(ids), "a build without the ids feature: no openhod_ids.json (%s)" % failed)
        shutil.rmtree(mk)
        os.makedirs(mk)
        notes, failed = run(store, True)
        check(not failed and os.path.isfile(ids), "an OpenHoD build with ids: the package carries openhod_ids.json (%s)" % failed)
        doc = json.load(open(ids, encoding="utf-8"))
        check(doc["characters"] == [{"def": NOW, "uuid": CHAR, "name": "Vlad", "hidden": False,
                                     "equips": {"like": SOMA}}],
              "its declaration names the def as installed for this start's seat, with equips (%s)" % doc)
        check(doc["package"] == {"uuid": PKG, "name": "Vlad"}, "and the package's uuid")
        check(os.path.isfile(os.path.join(mk, modpackage.PREFIX + "70", "data", "menu", "x.dds")), "its other files are kept")
    finally:
        for n, v in saved.items():
            setattr(ml, n, v)
        for n, v in saved_mp.items():
            setattr(ml.modpackage, n, v)
        (ml.hodmod.start_package, ml.HODMODS.game_files, ml.HODMODS.resources_of,
         build_package.header_template, ml.hodmod.Stack) = saved_other
        if not had_fork_has:
            vars(ml.HODMODS).pop("fork_has", None)
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
