"""Offline test of OpenHoD saves (the stock 15,104 bytes plus an OHSV extension area) in the Mod Loader's save tools
(T-modloader-fork-save-length): the score reset (modloader.clear_chapters) resets the stock block's records and the
CHUU entries of chapters with a UUID in the game's hodmods\\identity.txt, keeping the rest of the area byte for byte;
the start's save remap (saveremap.remap_profile) leaves an OpenHoD save to the game, which loads its mod content by
UUID (OPENHOD_UUID_CONTENT §6.1). On temporary folders only.

  py -3 -I tools/modloader/test_fork_save_length.py
"""
import json
import os
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import itemslots, saveconvert as sc, saveremap as sr  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []
XUID = "B13EBABEBABEBABE"
U40 = "44444444-4444-4444-8444-444444444444"
U20 = "22222222-2222-4222-8222-222222222222"
UGONE = "66666666-6666-4666-8666-666666666666"
MUSIC = "77777777-7777-4777-8777-777777777777"
GLYPH = itemslots.KINDS["glyph"].base
REFECTIO = "11111111-1111-4111-8111-111111111111"


def check(cond, what, got=None):
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond or got is None else "  got %r" % (got,)))
    if not cond:
        FAILS.append(what)


def entry(u):
    return {"uuid": u, "high_score": [4000, 5000], "best_time": [60000, 70000], "bgm": [1, 2, 3],
            "bgm_flags": [1, 0, 1], "cleared": [1, 1], "music": MUSIC}


def main():
    tmp = tempfile.mkdtemp(prefix="fork_savelen_")
    real = {k: getattr(ml, k) for k in ("config", "game_running", "DATA")}
    try:
        game = os.path.join(tmp, "fork")
        os.makedirs(os.path.join(game, "hodmods"))
        open(os.path.join(game, "harmonyrecomp.exe"), "wb").write(b"MZ")
        json.dump({"hodfork": 1, "version": "0.14.0-hod.1"}, open(os.path.join(game, "hodfork.json"), "w"))
        with open(os.path.join(game, "hodmods", "identity.txt"), "w") as f:
            f.write("chapter 40 %s Forty\nchapter 20 %s Twenty\n" % (U40, U20))
        root = os.path.join(tmp, "content")
        save = os.path.join(root, XUID, ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        os.makedirs(os.path.dirname(save))
        stock = bytearray(sc.STOCK_SIZE)
        for c in (3, 20):   # (chapter 3 official, 20 a mod's: records in the stock block)
            for h in (0, 1):
                i = 2 * (c - 1) + h
                struct.pack_into(">i", stock, ml.SAVE_HIGH_SCORE + 4 * i, 1234)
                struct.pack_into(">i", stock, ml.SAVE_BEST_TIME + 4 * i, 4321)
                stock[ml.SAVE_CLEARED + i] = 1
        other = (b"OHIT", 1, 1, bytes(range(40)))   # (another chunk: kept byte for byte)
        area = sc.build_area([other, (sc.CHUU, 1, 1, sc.encode_chuu([entry(UGONE), entry(U40), entry(U20)]))])
        orig = bytes(stock) + area
        with open(save, "wb") as f:
            f.write(orig)
        data = os.path.join(tmp, "loader_data")
        os.makedirs(data)
        cfg = {"exe": os.path.join(game, "harmonyrecomp.exe"), "content_root": root}
        ml.config = lambda: cfg
        ml.game_running = lambda: False
        ml.DATA = data
        check(sc.is_openhod(orig) and not sc.is_openhod(bytes(stock)) and not sc.is_openhod(orig + b"x"),
              "is_openhod: stock block + a readable area only")

        # chuu_reset alone: in place, the rest byte for byte
        new, done = sc.chuu_reset(orig, [U40], cleared=False)
        check(done == [U40] and len(new) == len(orig), "chuu_reset: one entry", done)
        e = {x["uuid"]: x for x in sc.decode_chuu(sc.split_save(new)[1][1][3])}
        check(e[U40]["high_score"] == [-1, -1] and e[U40]["best_time"] == [600000, 600000] and e[U40]["bgm"] == [0, 0, 0]
              and e[U40]["bgm_flags"] == [0, 0, 0] and e[U40]["cleared"] == [1, 1]
              and e[U40]["music"] == "00000000-0000-0000-0000-000000000000", "chuu_reset: records reset, cleared kept", e[U40])
        check(e[UGONE] == entry(UGONE) and e[U20] == entry(U20), "chuu_reset: other entries untouched")
        diff = [i for i in range(len(orig)) if orig[i] != new[i]]
        check(diff and min(diff) > sc.STOCK_SIZE, "chuu_reset: only area bytes changed")
        try:
            sc.chuu_reset(bytes(stock), [U40])
            check(False, "chuu_reset: a stock save refused")
        except sc.ConvertError:
            check(True, "chuu_reset: a stock save refused")

        # clear_chapters on the OpenHoD save: 3 (official), 20 (UUID, in the stock block range), 40 (UUID, 33-99)
        bk = ml.clear_chapters(save, [3, 20, 40], cleared=True)
        out = open(save, "rb").read()
        check(os.path.isfile(bk) and open(bk, "rb").read() == orig, "clear_chapters: a backup of the original")
        check(len(out) == len(orig) and sc.is_openhod(out), "clear_chapters: still an OpenHoD save, same length")
        for c in (3, 20):
            i = 2 * (c - 1)
            check(struct.unpack_from(">i", out, ml.SAVE_HIGH_SCORE + 4 * i)[0] == -1 and out[ml.SAVE_CLEARED + i] == 0,
                  "clear_chapters: stock block chapter %d reset" % c)
        chunks = sc.split_save(out)[1]
        check(chunks[0] == other, "clear_chapters: the other chunk byte for byte")
        e = {x["uuid"]: x for x in sc.decode_chuu(chunks[1][3])}
        check(e[U40]["high_score"] == [-1, -1] and e[U40]["cleared"] == [0, 0] and e[U20]["high_score"] == [-1, -1],
              "clear_chapters: CHUU entries of 20 and 40 reset (cleared too)")
        check(e[UGONE] == entry(UGONE), "clear_chapters: a dormant chapter's entry untouched")
        area_hdr = out[sc.STOCK_SIZE:sc.STOCK_SIZE + 12]
        check(area_hdr == orig[sc.STOCK_SIZE:sc.STOCK_SIZE + 12], "clear_chapters: the area header unchanged")
        # a damaged area: refused, the save untouched
        bad = os.path.join(root, XUID, ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        with open(bad, "wb") as f:
            f.write(bytes(stock) + b"XXXX" + bytes(20))
        try:
            ml.clear_chapters(bad, [3])
            check(False, "clear_chapters: a save with a damaged area refused")
        except ml.chapterpack.PackError as ex:
            check("unexpected save size" in str(ex), "clear_chapters: a save with a damaged area refused", str(ex))

        # the start's remap leaves an OpenHoD save to the game
        with open(save, "wb") as f:
            f.write(orig)
        nums = sr.current_numbers({"glyph": {REFECTIO: 12}}, {})
        r = sr.remap_profile(save, XUID, nums, data)
        check(r["state"] == "openhod" and not r["notes"] and r["backup"] is None, "remap_profile: an OpenHoD save left to the game", r)
        check(open(save, "rb").read() == orig, "remap_profile: the file untouched")
        check(not os.path.exists(sr.snapshot_path(data, XUID, save)), "remap_profile: no numbers.json written")
    finally:
        for k, v in real.items():
            setattr(ml, k, v)
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
