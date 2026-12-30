"""Offline test of an OpenHoD start with a save from the proxy route (modloader.convert_stock_saves, B-loader-openhod-first-
start-items) and of the message about a needed game mod that is on but can't run (needs_text). No game is started.
  .venv/Scripts/python.exe -I tools/modloader/test_convert_start.py"""
import inspect
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import chapterpack, forkidentity, itemslots, modstores, savebackups, saveconvert as sc, saveio, saveremap as sr  # noqa: E402
from modloader import hodmods, modloader as ml  # noqa: E402

FAILS = []
XUID = "B13EBABEBABEBABE"
REFECTIO = "05bc1db2-b513-4296-b7c8-8472b8f7e7ab"
GLYPH = itemslots.KINDS["glyph"].base


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def read(p):
    with open(p, "rb") as f:
        return f.read()


def save_in(root, numbers, damaged=False):
    """A stock save owning glyph 10 (the mod's number on the proxy route), with its number record."""
    save = os.path.join(root, XUID, ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
    os.makedirs(os.path.dirname(save))
    d = bytearray(sr.SAVE_SIZE)
    d[sr.INVENTORY + GLYPH + 10] = 0x21
    with open(save, "wb") as f:
        f.write(d)
    if numbers:
        np = sc.numbers_path(root, XUID)
        os.makedirs(os.path.dirname(np))
        with open(np, "w", encoding="utf-8") as f:
            f.write("{damaged" if damaged else json.dumps({"version": 1, "numbers": {"glyph": {REFECTIO: 10}}, "save_sha256": sr.sha256(bytes(d))}))
    return save, bytes(d)


def beside(save):
    return sorted(n for n in os.listdir(os.path.dirname(save)) if n != "savedata.dat")


def read_only(tmp, exe):
    """A save marked read-only (from a CD or a backup) is converted as any other; one that can't be written stays as it was, and the
    player reads why (B-loader-readonly-old-save-refused)."""
    def start(root):
        return ml.convert_stock_saves({"exe": exe, "content_root": root}, exe)

    def refused(root):
        try:
            start(root)
        except chapterpack.PackError as e:
            return str(e)
        return ""
    root = os.path.join(tmp, "ro1")
    save, before = save_in(root, True)
    os.chmod(save, stat.S_IREAD)
    notes = start(root)
    check(len(read(save)) > sc.STOCK_SIZE and read(save)[:sc.STOCK_SIZE] == before and len(notes) == 1, "a read-only save is converted (%s)" % notes)
    check(os.stat(save).st_mode & stat.S_IWUSR, "and is no longer read-only, as after a save of the game's")
    baks = beside(save)
    check(len(baks) == 1 and ".bak-" in baks[0] and read(os.path.join(os.path.dirname(save), baks[0])) == before, "its original is kept (%s)" % baks)
    # everything read-only, folders too: the record beside the save and the lock file
    root = os.path.join(tmp, "ro2")
    save, before = save_in(root, True)
    open(os.path.join(root, "hodmods", modstores.LOCK), "wb").close()
    for here, _dirs, files in os.walk(root, topdown=False):
        for f in files:
            os.chmod(os.path.join(here, f), stat.S_IREAD)
        if os.name == "nt":   # (a mark that means nothing there; elsewhere a folder nobody can write in)
            os.chmod(here, stat.S_IREAD)
    start(root)
    check(len(read(save)) > sc.STOCK_SIZE and not os.path.exists(sc.numbers_path(root, XUID)), "a whole read-only save folder is converted, its record set aside")
    check(start(root) == [], "the next start: nothing to do")
    if os.name != "nt":
        return
    # held open by another program (no sharing for a replacement), read-only or not
    for name, mark in (("busy1", False), ("busy2", True)):
        root = os.path.join(tmp, name)
        save, before = save_in(root, True)
        if mark:
            os.chmod(save, stat.S_IREAD)
        with open(save, "rb"):
            said = refused(root)
        check("another program" in said and "Your save is as it was" in said and "WinError" not in said, "a file in use: said plainly (%s)" % said)
        check(read(save) == before and beside(save) == [], "the save is untouched, nothing is left beside it (%s)" % beside(save))
        check(bool(os.stat(save).st_mode & stat.S_IWUSR) != mark, "and its mark is as it was")
        check(os.path.isfile(sc.numbers_path(root, XUID)), "its record stays, too")
        start(root)
        check(len(read(save)) > sc.STOCK_SIZE, "closed: the next start converts it")
    # a folder nobody may write in
    root = os.path.join(tmp, "shut")
    save, before = save_in(root, True)
    folder, me = os.path.dirname(save), "%s\\%s" % (os.environ["USERDOMAIN"], os.environ["USERNAME"])
    icacls = lambda *a: subprocess.run(["icacls", folder, *a], capture_output=True).returncode
    check(icacls("/deny", me + ":(WD,AD)") == 0, "(the test's folder is shut)")
    try:
        said = refused(root)
        check(folder in said and "the folder is protected" in said and "Your save is as it was" in said, "a protected folder: said plainly, with its name (%s)" % said)
        check(read(save) == before and beside(save) == [], "the save is untouched")
    finally:
        icacls("/remove:d", me)
    start(root)
    check(len(read(save)) > sc.STOCK_SIZE, "opened again: converted")


def main():
    tmp = tempfile.mkdtemp(prefix="convert_start_")
    real = modstores.game_running
    modstores.game_running = lambda running=None: False
    try:
        exe = os.path.join(tmp, "game", "harmonyrecomp.exe")
        os.makedirs(os.path.dirname(exe))
        # (this start: the mod is of format 2 now, and its item is number 11)
        forkidentity.write(exe, {"glyph": {}}, None, declared={REFECTIO: GLYPH + 11})
        root = os.path.join(tmp, "a")
        save, before = save_in(root, True)
        cfg = {"exe": exe, "content_root": root}
        notes = ml.convert_stock_saves(cfg, exe)
        stock, chunks = sc.split_save(read(save))
        by = {t: data for t, _v, _f, data in chunks or []}
        items = {e["uuid"]: e["byte"] for e in sc.decode_ohit(by[sc.OHIT])} if sc.OHIT in by else {}
        check(items == {REFECTIO: 0x21}, "the item is kept by its uuid, whatever its number is now (%s)" % items)
        nums = sc.decode_ohmt(by[sc.OHMT])["numbers"] if sc.OHMT in by else []
        check(any(n == GLYPH + 10 and u == REFECTIO for _k, n, u in nums), "OHMT names the number the save had it at")
        check(stock == before and len(notes) == 1 and "converted for OpenHoD" in notes[0], "stock bytes unchanged, one note")
        baks = [n for n in os.listdir(os.path.dirname(save)) if ".bak-" in n]
        check(len(baks) == 1 and read(os.path.join(os.path.dirname(save), baks[0])) == before, "the original is kept")
        after = read(save)
        check(ml.convert_stock_saves(cfg, exe) == [] and read(save) == after, "the next start: nothing to do")
        # another mod's item has the number the save's record gives this one: the record is right for the save
        real_data, real_mods = ml.DATA, ml.HODMODS
        ml.DATA = os.path.join(tmp, "loader_data")
        os.makedirs(ml.DATA)
        ml.HODMODS = types.SimpleNamespace(slots_path=os.path.join(ml.DATA, itemslots.REGISTRY_FILE))
        newcomer, second = "11111111-2222-4333-8444-555555555555", "11111111-2222-4333-8444-666666666666"
        itemslots.save_registry(ml.HODMODS.slots_path, {"glyph": {newcomer: 10, second: 12}})
        try:
            root = os.path.join(tmp, "taken")
            save, before = save_in(root, True)
            d = bytearray(before)
            d[sr.INVENTORY + GLYPH + 12] = 0x31   # (what an older mod left at a number nobody names: the new item starts without it)
            with open(save, "wb") as f:
                f.write(d)
            ml.convert_stock_saves({"exe": exe, "content_root": root}, exe, pk=[])
            by = {t: data for t, _v, _f, data in sc.split_save(read(save))[1]}
            items = {e["uuid"]: e["byte"] for e in sc.decode_ohit(by[sc.OHIT])}
            nums = {u: n for k, n, u in sc.decode_ohmt(by[sc.OHMT])["numbers"] if k == sc.KIND_ITEM}
            check(items == {REFECTIO: 0x21} and nums.get(REFECTIO) == GLYPH + 10 and newcomer not in nums and nums.get(second) == GLYPH + 12,
                  "its number is another mod's item's now: it keeps its count, the other gets none of it (%s)" % items)
            # a record that can't be read doesn't stop the start for good: left to the remap, which sets it aside
            root = os.path.join(tmp, "unread")
            save, before = save_in(root, True, damaged=True)
            c = {"exe": exe, "content_root": root}
            check(ml.convert_stock_saves(c, exe, pk=[]) == [] and read(save) == before, "a damaged record: the conversion before the remap leaves the save")
            ml.HODMODS.start_seats = types.SimpleNamespace(seatless=True, numbers=lambda: {}, owner={}, bench={})
            ml.remap_saves(c, [])
            ml.convert_stock_saves(c, exe)
            by = {t: data for t, _v, _f, data in sc.split_save(read(save))[1] or []}
            items = {e["uuid"]: e["byte"] for e in sc.decode_ohit(by[sc.OHIT])} if sc.OHIT in by else {}
            check(items == {newcomer: 0x21}, "after the remap set it aside: converted by this start's numbers (%s)" % items)
        finally:
            ml.DATA, ml.HODMODS = real_data, real_mods
        root = os.path.join(tmp, "b")
        save, before = save_in(root, False)
        check(ml.convert_stock_saves({"exe": exe, "content_root": root}, exe) == [] and read(save) == before,
              "a stock save with no number record stays as it is")
        root = os.path.join(tmp, "c")
        save, before = save_in(root, True, damaged=True)
        try:
            ml.convert_stock_saves({"exe": exe, "content_root": root}, exe)
            check(False, "a damaged number record: refused")
        except chapterpack.PackError as e:
            check("could not be converted" in str(e) and read(save) == before, "a damaged number record: refused, save unchanged (%s)" % e)
        root = os.path.join(tmp, "inst")
        save, before = save_in(root, True)
        ml.convert_stock_saves({"exe": exe, "content_root": os.path.join(tmp, "b")}, exe, root=root)
        check(len(read(save)) > sc.STOCK_SIZE, "an instance's own saves too (root)")
        read_only(tmp, exe)
        # the Level Editor's Play converts too, and its put-back brings back what the conversion used up
        root = os.path.join(tmp, "play")
        save, before = save_in(root, True)
        ext = sc.paths(root, XUID)[0]
        os.makedirs(os.path.dirname(ext))
        kept = [(b"OHCR", 1, 0, b"rows")]
        with open(ext, "wb") as f:
            f.write(sc.chunks_bytes(kept))
        pcfg, data = {"exe": exe, "content_root": root}, os.path.join(tmp, "play_data")
        found = lambda r: ml.save_folders({"content_root": r})  # noqa: E731
        mods = hodmods.Mods(os.path.join(tmp, "none"), data, lambda n, d: d, lambda n, v: None, lambda c: None, None, ml.save_folders)
        savebackups.play_begin(mods, pcfg, data, found(root))
        ml.convert_stock_saves(pcfg, exe)
        check(len(read(save)) > sc.STOCK_SIZE and not os.path.isfile(ext), "Play: converted, the chunks kept aside put back into it")
        savebackups.play_restore(data, found)
        check(read(save) == before and os.path.isfile(ext) and os.path.isfile(sc.numbers_path(root, XUID)), "after Play: save, number record and kept chunks as before")
        ml.convert_stock_saves(pcfg, exe)
        check(b"OHCR" in [c[0] for c in sc.split_save(read(save))[1] or []], "the next Start's save has them")
        src = inspect.getsource(ml.start_setup)
        at = [src.find(x) for x in ("write_fork_identity(fork_exe, pkgs)", "convert_stock_saves(cfg, fork_exe, pk=pkgs)", "remap_saves(cfg, pkgs", "convert_stock_saves(cfg, fork_exe)")]
        check(at[0] >= 0 and at == sorted(at), "start_setup: identity.txt, the conversion by the save's own record, the remap, a save it gave its first record")

        src = inspect.getsource(ml.launch_instance)
        at = [src.find(x) for x in ("convert_stock_saves(cfg, fork_exe, root=user, pk=pk)", "remap_saves(cfg, pk, bench, root=user)", "convert_stock_saves(cfg, fork_exe, root=user)")]
        check(at[0] >= 0 and at == sorted(at), "an instance: the same order")

        builtin = {"collision-shapes": "Enhanced Level Editor Features"}
        need = {"collision-shapes": ["My level", "My other level"]}
        mods = [{"id": "collision-shapes", "enabled": True, "status": "incompatible", "reason": "only OpenHoD runs it"}]
        t = ml.needs_text(need, builtin, mods)
        check("is on but can't run in this game (only OpenHoD runs it)" in t and "turn it on" not in t, "on but can't run: says why (%s)" % t)
        for m in ([], [dict(mods[0], enabled=False)]):
            check("turn it on in Game mods" in ml.needs_text(need, builtin, m), "off: says to turn it on")
    finally:
        modstores.game_running = real
        saveio.rmtree(tmp, ignore_errors=True)
    print("\n%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
