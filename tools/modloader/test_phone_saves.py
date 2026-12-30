"""Clearing records in the save from the phone's app (phone_saves.py), with made-up OpenHoD saves in a temporary folder.

  py -3 -I tools/modloader/test_phone_saves.py"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import phone_saves as P  # noqa: E402
from modloader import test_openhod_clear as O  # noqa: E402

FAILS = []


def check(good, what):
    print(("ok    " if good else "FAIL  ") + what)
    if not good:
        FAILS.append(what)


def tree(top):
    return {os.path.relpath(os.path.join(d, n), top).replace(os.sep, "/"): O.read(os.path.join(d, n)) for d, _, names in os.walk(top) for n in names}


def main():
    ml = O.ml
    cfg, save = O.loader("phone", True)
    r = P.run(ml, cfg, "save_records", "")
    check(r["groups"] == [] and "no save yet" in r["text"], "no save: said")
    whole = O.openhod(O.entries())
    O.write(save, whole)
    store = os.path.join(cfg["content_root"], "hodmods", "a" * 32 + "-SAVES", O.XUID, "store.json")
    O.write(store, b"the mod's own")
    other = os.path.join(cfg["content_root"], "E000000000000001", ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
    O.write(other, O.openhod(O.entries(O.U12)))
    r = P.run(ml, cfg, "save_records", "")
    items = {i["key"]: i for g in r["groups"] for i in g["items"]}
    chapter = next(g for g in r["groups"] if g["id"] == "chapter")
    check(items["chapter:40"]["change"] and items["chapter:41"]["empty"] and chapter["uncleared"] and not chapter["base"] and any(g["base"] for g in r["groups"]), "what the PC's page shows is there")
    check(json.loads(json.dumps(r)) == r and "press Start" not in json.dumps(r).replace("Press", "press") and O.read(save) == whole, "as plain data, in a phone's words; looking changes nothing")
    folder = os.path.join(ml.DATA, "save_backups")
    before = tree(cfg["content_root"])
    r = P.run(ml, cfg, "save_clear", json.dumps({"keys": ["chapter:40"], "uncleared": {}}))
    check(O.read(save) == O.openhod(O.entries(O.U40)) and O.read(other) == before[os.path.relpath(other, cfg["content_root"]).replace(os.sep, "/")] and "Cleared" in r["text"], "one chapter is cleared, the other player's save isn't touched")
    copies = [n for n in os.listdir(folder) if "_clear_" in n]
    kept = tree(os.path.join(folder, copies[0]))
    check(len(copies) == 1 and kept["%s/%s/00000001/dchd_savedata/savedata.dat" % (O.XUID, ml.TITLE_ID)] == whole and kept["_mod_save_data/%s-SAVES/%s/store.json" % ("a" * 32, O.XUID)] == b"the mod's own",
          "a whole copy of the saves before is kept, the mods' with them")
    P.run(ml, cfg, "save_clear", json.dumps({"keys": ["chapter:12"], "uncleared": {"chapter": True}}))
    check(b"\0" in O.read(save) and len([n for n in os.listdir(folder) if "_clear_" in n]) == 2, "with the cleared marks; a second copy")

    def refused(keys):
        try:
            P.run(ml, cfg, "save_clear", json.dumps({"keys": keys}))
        except ValueError as e:
            return str(e)
        return ""
    now, had = O.read(save), sorted(os.listdir(folder))
    said = refused(["kills:x"])
    check("nothing was cleared" in said and O.read(save) == now and sorted(os.listdir(folder)) == had, "what isn't there: refused, and no copy more: %s" % said)
    write, ml._write_save = ml._write_save, lambda p, b: (_ for _ in ()).throw(OSError(28, "No space left on device"))
    try:
        said = refused(["official:3"])
    finally:
        ml._write_save = write
    check("stopped" in said and "Put earlier saves back" in said and "_backups" not in said and O.read(save) == now and len([n for n in os.listdir(folder) if "_clear_" in n]) == len([n for n in had if "_clear_" in n]) + 1,
          "broken off while it writes: the copy stays, and the words name the app's own button: %s" % said)
    now, had = O.read(save), sorted(os.listdir(folder))
    known = P._identity(ml, cfg)
    os.rename(known, known + ".away")
    group = next(g for g in P.run(ml, cfg, "save_records", "")["groups"] if g["id"] == "chapter")
    os.rename(known + ".away", known)
    check(group["items"] == [] and "Not known yet" in group["unknown"] and "unknown" not in chapter, "a save that was never started here: it says that the levels aren't known yet")
    real = shutil.copytree

    def full(src, dst, *a, **k):
        os.makedirs(dst)
        raise OSError(28, "No space left on device")
    shutil.copytree = full
    try:
        said = refused(["official:3"])
    finally:
        shutil.copytree = real
    check("no copy" in said and "nothing was cleared" in said and O.read(save) == now and sorted(os.listdir(folder)) == had, "no space for the copy: nothing is cleared: %s" % said)
    for n in range(1, 8):
        O.write(save, whole)
        P.run(ml, cfg, "save_clear", json.dumps({"keys": ["official:%d" % n]}))
    check(len([n for n in os.listdir(folder) if "_clear_" in n]) == P.COPIES, "no more than %d such copies stay" % P.COPIES)
    shutil.rmtree(O.TOP, ignore_errors=True)
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
