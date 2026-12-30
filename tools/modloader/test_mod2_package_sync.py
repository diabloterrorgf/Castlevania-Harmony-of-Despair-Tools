"""The Mod Loader's package sync with format 2 mods on (T-loader-test-mod2-package-sync): modloader._hodmod_packages_sync
runs for real on the made-up game of test_mod2check (its item tables, official packages and text banks) and makes the
format 2 mods' shared package (hodlib/sharedpack.py): made when a format 2 mod is on, left as it is when nothing changed,
made again when another format 2 mod joins (its items' UUIDs in openhod_ids.json), taken out when none is on. The mods
are the tools' own collision-shapes (format 2 since v13: Jump and Speed Boots) and the plodders example. Nothing is
built for the game and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_mod2_package_sync.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "hodlib"))
import test_mod2check as t  # noqa: E402
from hodlib import build_package, chapterpack, mod2check, modpackage, sharedpack  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []
JUMP, SPEED = "baba0f77-e5ec-4b96-bbc5-0a0252485b81", "dc63a87a-cf30-4920-bee4-ded3f0825280"
PLODDERS = "720107c8-089b-402a-b53c-8de7863aa85a"
SHAPES = os.path.join(TOOLS, "modloader", "mods", "collision-shapes.hodmod")
PLOD = os.path.join(ROOT, "examples", "silly_soma_item", "example-prismatic-plodders.hodmod")


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


class All(frozenset):
    """An OpenHoD build whose stamp lists every feature."""

    def __contains__(self, x):
        return True


def shared_ids(root):
    """The item UUIDs in the installed shared package's openhod_ids.json, its folder name (None: not installed)."""
    inst = modpackage.installed(root).get(ml.SHARED_KEY)
    if not inst:
        return None, set()
    try:
        with open(os.path.join(inst["folder"], mod2check.IDS_FILE), encoding="utf-8") as f:
            ids = json.load(f)
    except (OSError, ValueError):
        return inst["name"], set()
    return inst["name"], {e.get("uuid") for e in ids.get("items") or [] if isinstance(e, dict)}


def main():
    mod2check.TOOLS_READY = True
    t.fake_images()
    tmp = tempfile.mkdtemp(prefix="mod2_sync_")
    names = ("HODMODS", "marketplace", "headers_dir", "game_data_dir", "_relist", "state", "_character_hosts",
             "_mod_enemy_kits", "_player_modules", "SHARED_PARTS")
    saved = {n: getattr(ml, n) for n in names}
    saved_hdr, saved_install = build_package.header_template, sharedpack.install
    try:
        ld = t.Loader(tmp, feats=All())
        hd = os.path.join(tmp, "headers")
        os.makedirs(hd)
        hdr = os.path.join(hd, "x.header")
        with open(hdr, "wb") as f:
            f.write(bytes(chapterpack.HEADER_SIZE))
        cfg = {"exe": ld.exe, "content_root": ld.root}
        made = []

        def install(p, *a, **k):
            made.append(p)
            return saved_install(p, *a, **k)
        ml.HODMODS, ml.marketplace, ml.headers_dir, ml.game_data_dir = ld.m, (lambda c: ld.root), (lambda c: hd), \
            (lambda c: ld.gd)
        ml._relist = lambda cfg, notes: None
        ml.state = lambda sync=False: {"free_packages": list(range(40, 64))}
        for n in ("_character_hosts", "_mod_enemy_kits", "_player_modules"):   # (host characters, kits: not these mods')
            setattr(ml, n, lambda *a, **k: None)
        build_package.header_template = lambda h: hdr
        sharedpack.install = install
        ml.SHARED_PARTS = os.path.join(tmp, "shared_parts")   # (the parts cache in the temp folder, never the loader's own)

        def sync():
            made[:] = []
            failed = []
            notes = ml._hodmod_packages_sync(cfg, failed)
            return notes, failed

        shutil.copyfile(SHAPES, os.path.join(ld.dir, "collision-shapes.hodmod"))
        ld.store["hodmods.json"]["collision-shapes"] = {"enabled": True, "order": 0}
        mods, _stack = ld.scan()
        check(mods["collision-shapes"]["enabled"] and mods["collision-shapes"]["patch"].m.get("mod2"),
              "collision-shapes is a format 2 mod and on (%s)" % mods["collision-shapes"]["reason"])

        notes, failed = sync()
        folder, ids = shared_ids(ld.root)
        check(not failed and folder and len(made) == 1, "a format 2 mod on: the shared package is made (%s; %s %s)" % (
            folder, failed, notes))
        check({JUMP, SPEED} <= ids, "its openhod_ids.json names the boots by UUID (%d items)" % len(ids))
        check(not any(k[0] == "collision-shapes" for k in modpackage.installed(ld.root)),
              "the format 2 mod has no package of its own")

        notes, failed = sync()
        check(not failed and not made and shared_ids(ld.root)[0] == folder,
              "nothing changed: the shared package is left as it is (%s)" % failed)

        shutil.copyfile(PLOD, os.path.join(ld.dir, "example-prismatic-plodders.hodmod"))
        ld.store["hodmods.json"]["example-prismatic-plodders"] = {"enabled": True, "order": 1}
        mods, _stack = ld.scan()
        on = mods["example-prismatic-plodders"]["enabled"]
        check(on, "the plodders example is on too (%s)" % mods["example-prismatic-plodders"]["reason"])
        notes, failed = sync()
        folder2, ids = shared_ids(ld.root)
        check(not failed and len(made) == 1 and folder2 == folder and {JUMP, SPEED, PLODDERS} <= ids,
              "a second format 2 mod: the same package made again with both mods' items (%s, %d items, %s)" % (
                  folder2, len(ids), failed))

        ld.store["hodmods.json"]["example-prismatic-plodders"]["enabled"] = False   # (each sync scans again itself)
        notes, failed = sync()
        folder3, ids = shared_ids(ld.root)
        check(not failed and len(made) == 1 and {JUMP, SPEED} <= ids and PLODDERS not in ids,
              "that mod off again: made again without its items (%s, %d items)" % (folder3, len(ids)))

        ld.store["hodmods.json"]["collision-shapes"]["enabled"] = False
        notes, failed = sync()
        check(not failed and shared_ids(ld.root)[0] is None and not os.path.isdir(os.path.join(ld.root, folder)),
              "no format 2 mod on: the shared package is taken out (%s)" % failed)
    finally:
        for n, v in saved.items():
            setattr(ml, n, v)
        build_package.header_template, sharedpack.install = saved_hdr, saved_install
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
