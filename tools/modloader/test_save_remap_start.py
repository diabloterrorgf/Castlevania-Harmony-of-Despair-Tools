"""Offline test of the Mod Loader's start hook for the save remap (modloader.remap_saves, UUID piece C2) and its
export/import routes' functions, on a temporary loader data folder and content root (never the real ones).

  .venv/Scripts/python.exe -I tools/modloader/test_save_remap_start.py
"""
import json
import os
import shutil
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import itemslots, modstores, saveremap as sr  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []
XUID = "B13EBABEBABEBABE"
GLYPH = itemslots.KINDS["glyph"].base
REFECTIO = "11111111-1111-4111-8111-111111111111"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def main():
    tmp = tempfile.mkdtemp(prefix="saveremap_start_")
    real = {k: getattr(ml, k) for k in ("DATA", "HODMODS", "config", "game_running")}
    real_running = modstores.game_running
    modstores.game_running = lambda running=None: False
    try:
        data = os.path.join(tmp, "loader_data")
        root = os.path.join(tmp, "content")
        save = os.path.join(root, XUID, ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        os.makedirs(os.path.dirname(save))
        d = bytearray(sr.SAVE_SIZE)
        d[sr.INVENTORY + GLYPH + 8] = 0x13
        with open(save, "wb") as f:
            f.write(d)
        slots = os.path.join(data, itemslots.REGISTRY_FILE)
        cfg = {"exe": "", "content_root": root}
        ml.DATA = data
        ml.HODMODS = types.SimpleNamespace(slots_path=slots)
        ml.config = lambda: cfg
        ml.game_running = lambda: False
        check(ml.remap_saves({"exe": "", "content_root": os.path.join(tmp, "none")}, []) == [],
              "no save: nothing done")
        check(not os.path.exists(data), "and nothing written")
        itemslots.save_registry(slots, {"glyph": {REFECTIO: 8}})
        # A record C2 first kept in loader data moves next to the save once (MOD_SAVE_DATA §6.1).
        legacy = sr.legacy_snapshot_path(data, XUID, save)
        sr.write_snapshot(legacy, sr.current_numbers({"glyph": {REFECTIO: 8}}, {}), sr.sha256(d))
        notes = ml.remap_saves(cfg, [])
        new = sr.snapshot_path(data, XUID, save)
        check(new == os.path.join(root, "hodmods", "_profiles", XUID, "numbers.json") and os.path.isfile(new)
              and not os.path.exists(legacy) and os.path.isfile(legacy + ".moved"), "the record moved next to the save")
        os.remove(new)
        notes = ml.remap_saves(cfg, [])
        check(any("no number record" in n for n in notes), "first start: the no-record note")
        snap = sr.snapshot_path(data, XUID, save)
        check(sr.load_snapshot(snap)["numbers"]["glyph"] == {REFECTIO: 8}, "numbers.json from the item registry")
        itemslots.save_registry(slots, {"glyph": {REFECTIO: 12}})
        notes = ml.remap_saves(cfg, [])
        with open(save, "rb") as f:
            out = f.read()
        check(out[sr.INVENTORY + GLYPH + 12] == 0x13 and out[sr.INVENTORY + GLYPH + 8] == 0, "Refectio moved 8 -> 12")
        check(notes and "moved from glyph 8 to 12" in notes[0] and "backup kept" in notes[0], "the note: %s" % notes)
        check(os.listdir(os.path.join(data, "save_backups")), "a backup in save_backups")
        # Another game (or install) holds store.lock: the start is refused, the save untouched.
        itemslots.save_registry(slots, {"glyph": {REFECTIO: 11}})
        with open(save, "rb") as f:
            before = f.read()
        with modstores.StoreLock(root):
            try:
                ml.remap_saves(cfg, [])
                check(False, "store.lock held: refused")
            except ml.chapterpack.PackError as e:
                check("could not be checked" in str(e), "store.lock held: refused (%s)" % e)
        with open(save, "rb") as f:
            check(f.read() == before, "and the save untouched")
        modstores.game_running = lambda running=None: True
        try:
            ml.remap_saves(cfg, [])
            check(False, "a game running: refused")
        except ml.chapterpack.PackError as e:
            check("close the game" in str(e), "a game running: refused")
        modstores.game_running = lambda running=None: False
        itemslots.save_registry(slots, {"glyph": {REFECTIO: 12}})
        ml.remap_saves(cfg, [])
        bundle = os.path.join(tmp, "x.hodsave")
        r = ml.export_save(save, bundle)
        check(r["numbers"] and os.path.isfile(bundle), "export")
        r = ml.import_save(save, bundle)
        check(r["numbers"] and os.path.isfile(r["backup"]), "import")
        try:
            ml.export_save(os.path.join(tmp, "other.dat"), bundle)
            check(False, "an unknown save is refused")
        except ml.chapterpack.PackError as e:
            check("unknown save" in str(e), "an unknown save is refused")
        # A failed save write stops the start (PackError), nothing launched with a save in the wrong numbers.
        itemslots.save_registry(slots, {"glyph": {REFECTIO: 13}})
        orig = sr._write_atomic

        def failing(path, b):
            if path == save:
                raise OSError("locked")
            return orig(path, b)
        sr._write_atomic = failing
        try:
            ml.remap_saves(cfg, [])
            check(False, "a failed remap refuses the start")
        except ml.chapterpack.PackError as e:
            check("the game was not started" in str(e) and "locked" in str(e), "a failed remap refuses the start")
        finally:
            sr._write_atomic = orig
        check(sr.load_snapshot(snap)["pending"] is None, "nothing changed: no pending entry stays")
        ml.remap_saves(cfg, [])
        with open(save, "rb") as f:
            check(f.read()[sr.INVENTORY + GLYPH + 13] == 0x13, "the next start does it")
        # Damaged item registry content can't break the start: an invalid catalog section is skipped with a note.
        with open(os.path.join(data, "identity.json"), "w") as f:
            json.dump({"version": 1, "known": {}, "frozen": {}, "numbers": {"chapter": "x"}}, f)
        notes = ml.remap_saves(cfg, [])
        check(isinstance(notes, list), "a catalog with a damaged numbers section: still a list of notes")
    finally:
        for k, v in real.items():
            setattr(ml, k, v)
        modstores.game_running = real_running
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
