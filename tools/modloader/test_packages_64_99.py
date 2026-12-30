"""Game mods' packages, the mods' shared package and music packs in packages 64-99 (T-recomp-fork-mod-packages-64-99):
only on an OpenHoD build that lists "wide-text-banks", after 63 down are taken; a switch back to another game takes
them below 64 again. modloader's pickers and _hodmod_packages_sync run for real; the package store and the assembly
are test_seat_move_sync's fakes, on a temp folder. Nothing is built and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_packages_64_99.py"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import test_seat_move_sync as sms  # noqa: E402
from hodlib import build_package, chapterpack, customenemies  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []
LOW = customenemies.PREFERRED_PACKAGES


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def refused(fn, word, what):
    try:
        fn()
    except chapterpack.PackError as e:
        check(word in str(e), "%s (%s)" % (what, e))
    else:
        check(False, what + ": not refused")


def pickers():
    top = chapterpack.top_package
    check([top(False), top(True), top(False, 20), top(True, 20), top(False, 63), top(True, 63)] == [63, 99, 20, 20, 63, 99],
          "top_package: 99 only with wide text banks, a package's own lower limit stays")
    low = min(LOW)
    check(ml._best_package([low, 40, 50, 70, 99], 99) == 50, "63 down first")
    check(ml._best_package([low, 70, 99], 99) == 99, "then 99 down, before the numbers custom enemies need")
    check(ml._best_package([low, 70, 99], 63) == low, "another game: the numbers custom enemies need come last, never 64 up")
    check(ml._best_package([70], 63) is None, "none left")
    st = {"free_packages": [70, 71]}
    refused(lambda: ml._music_number(st), "can't use higher", "music pack, another game: refused, with the reason")
    check(ml._music_number(st, None, 99) == 71 and ml._music_number(st, 80, 99) == 80, "music pack, wide text banks")
    check(ml._music_number({"free_packages": [50]}, 80, 63) == 50, "a music pack at 80 moves below 64 with another game")


def sync():
    tmp = tempfile.mkdtemp(prefix="pkg64_")
    mk, hd, gd = (os.path.join(tmp, n) for n in ("content", "headers", "game"))
    for d in (mk, hd, gd):
        os.makedirs(d)
    store = sms.Store(mk)
    new = {(ml, "marketplace"): lambda c: mk, (ml, "headers_dir"): lambda c: hd, (ml, "game_data_dir"): lambda c: gd,
           (ml, "_start_bench"): lambda m, s: None, (ml, "_start_seat"): lambda m, s: 0,
           (ml, "_player_modules"): lambda *a: None, (ml, "_character_hosts"): lambda *a: None,
           (ml, "_mod_enemy_kits"): lambda *a: None, (ml, "_relist"): lambda c, n: None,
           (ml, "state"): lambda sync=False: {"free_packages": free}, (ml, "wide_text_banks"): lambda c: wide,
           (ml, "_pkg_wanted"): None, (ml.modpackage, "assemble"): None,
           (ml.modpackage, "installed"): store.installed, (ml.modpackage, "install"): store.install,
           (ml.modpackage, "uninstall"): store.uninstall, (ml.modpackage, "reseat"): lambda s, seat: s,
           (ml.modpackage, "content_hash"): lambda f, t: "changed",
           (ml.hodmod, "start_package"): lambda s, plan: s, (ml.hodmod, "Stack"): lambda *a: None,
           (ml.HODMODS, "game_files"): lambda c: {}, (ml.HODMODS, "resources_of"): lambda p: None,
           (ml.HODMODS, "patches"): lambda: [],   # (no format 2 mod here: collision-shapes is one since v13)
           (build_package, "header_template"): lambda h: b"header"}
    saved = {k: getattr(*k) for k in new}
    for (o, n), v in new.items():
        setattr(o, n, v)

    def at():
        return sorted((k[0], v["package"]) for k, v in store.installed(mk).items())
    try:
        wide, free = True, [70, 99]
        _n, failed = sms.run(store, [("gabriel", 0)], {"gabriel": 12})
        check(not failed and at() == [("gabriel", 99)], "sync, wide text banks, 1-63 full: package 99 (%s %s)" % (at(), failed))
        wide, free = True, [50, 70]
        _n, failed = sms.run(store, [("gabriel", 0)], {"gabriel": 12})
        check(not failed and at() == [("gabriel", 99)], "the next start keeps its number (%s)" % at())
        wide = False
        _n, failed = sms.run(store, [("gabriel", 0)], {"gabriel": 12})
        check(not failed and at() == [("gabriel", 50)], "another game: below 64 again, 99 gone (%s %s)" % (at(), failed))
        shutil.rmtree(os.path.join(mk, "HoDGameMod_50"))
        free = [70]
        _n, failed = sms.run(store, [("gabriel", 0)], {"gabriel": 12})
        check(len(failed) == 1 and "up to 63" in failed[0] and not at(), "another game, 1-63 full: refused (%s)" % failed)
    finally:
        for (o, n), v in saved.items():
            setattr(o, n, v)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    pickers()
    sync()
    print("%s: %d failed" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    sys.exit(1 if FAILS else 0)
