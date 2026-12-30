"""Offline checks for the Save format row of the Install/update OpenHoD dialog (modloader.fork_save_kinds,
fork_save_convert, /api/forkinstall/saveconvert; hodlib/saveconvert.py). A stand-in fork folder and content root in a
temp folder; no game is started.
  py -3 -I tools/modloader/test_forkinstall_saves.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import modstores, saveconvert as sc  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []
XUID = "B13EBABEBABEBABE"
U40 = "11111111-2222-4333-8444-555555555555"


def check(c, what, extra=""):
    print(("ok   " if c else "FAIL ") + what + ("" if c else "  [%s]" % (extra,)))
    if not c:
        FAILS.append(what)


def refused(fn, *a):
    try:
        fn(*a)
    except ml.chapterpack.PackError as e:
        return str(e)
    return None


def mkbuild(d, version):
    os.makedirs(d)
    open(os.path.join(d, "harmonyrecomp.exe"), "wb").write(b"MZ")
    json.dump({"hodfork": 1, "version": version}, open(os.path.join(d, "hodfork.json"), "w"))


def tree(d):
    return sorted(os.path.relpath(os.path.join(r, f), d) for r, _, fs in os.walk(d) for f in fs)


def main():
    tmp = tempfile.mkdtemp(prefix="fksv_")
    real = {k: getattr(ml, k) for k in ("config", "game_running")}
    any_game = modstores.game_running
    modstores.game_running = lambda running=None: ml.game_running()   # (not whether a game runs on this PC just now)
    try:
        game = os.path.join(tmp, "fork")
        mkbuild(game, "0.14.0-hod.1")
        exe = os.path.join(game, "harmonyrecomp.exe")
        root = os.path.join(tmp, "content")
        save = os.path.join(root, XUID, ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        os.makedirs(os.path.dirname(save))
        save2 = os.path.join(root, "C0FFEEC0FFEEC0FF", ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        os.makedirs(os.path.dirname(save2))
        save3 = os.path.join(root, "DEADDEADDEADDEAD", ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        os.makedirs(os.path.dirname(save3))
        stock = bytes((i * 7) & 0xFF for i in range(sc.STOCK_SIZE))
        entry = {"uuid": U40, "high_score": [4000, -1], "best_time": [600000, 1234], "bgm": [1, 2, 3],
                 "bgm_flags": [0, 1, 0], "cleared": [1, 0], "music": None}
        osave = stock + sc.build_area([(sc.CHUU, 1, 1, sc.encode_chuu([entry]))])
        for p, data in ((save, osave), (save2, stock), (save3, stock[:100])):
            with open(p, "wb") as f:
                f.write(data)
        hm = os.path.join(root, "hodmods")
        os.makedirs(hm)
        with open(os.path.join(hm, "identity.txt"), "w") as f:
            f.write("chapter 40 %s Forty\n" % U40)
        cfg = {"exe": exe, "content_root": root}
        ml.config = lambda: cfg
        ml.game_running = lambda: False

        # the view's saves
        kinds = {s["xuid"]: s for s in ml.fork_save_kinds(cfg)}
        check(kinds[XUID]["kind"] == "openhod" and kinds["C0FFEEC0FFEEC0FF"]["kind"] == "stock", "view: openhod and stock kinds")
        check(kinds["DEADDEADDEADDEAD"]["kind"] == "unreadable" and "100 bytes" in kinds["DEADDEADDEADDEAD"]["note"],
              "view: a short file is unreadable, with the message", kinds["DEADDEADDEADDEAD"])
        check(all(k in kinds[XUID] for k in ("path", "modified")), "view: path and modified kept")
        v = ml.fork_install_view()
        check(v["fork"] is True and len(v.get("saves", [])) == 3, "fork_install_view: a fork lists its saves", v.get("saves"))
        user = os.path.join(game, "user")
        mine = os.path.join(user, XUID, ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        os.makedirs(os.path.dirname(mine))
        shutil.copyfile(save, mine)
        ml.gamesettings.write(exe, {"harmony.save_location": "install"})
        v = ml.fork_install_view()
        check(v["old_saves"] and v["old_saves"][0]["path"] == user and not v["old_saves"][0]["documents"] and v["old_saves"][0]["saves"] and "documents_used" in v,
              "fork_install_view: the saves of the OpenHoD in use are offered to a new copy", v["old_saves"])
        shutil.rmtree(user)
        cfg2 = {"exe": os.path.join(tmp, "nofork.exe"), "content_root": root}
        ml.config = lambda: cfg2
        check("saves" not in ml.fork_install_view(), "fork_install_view: no saves row when not a fork")
        check(refused(ml.fork_save_convert, {"path": save, "mode": "to-stock"}) is not None, "refused when the game is not a fork")
        ml.config = lambda: cfg

        # refusals
        ml.game_running = lambda: True
        before = open(save, "rb").read()
        r = refused(ml.fork_save_convert, {"path": save, "mode": "to-stock", "dry": False})
        check(r == "close the game first" and open(save, "rb").read() == before, "refused while the game runs", r)
        ml.game_running = lambda: False
        outside = os.path.join(tmp, "elsewhere", "savedata.dat")
        os.makedirs(os.path.dirname(outside))
        with open(outside, "wb") as f:
            f.write(osave)
        r = refused(ml.fork_save_convert, {"path": outside, "mode": "to-stock", "dry": False})
        check(r is not None and "not one of this game's saves" in r and open(outside, "rb").read() == osave,
              "refused: a path that is not in saves()", r)
        r = refused(ml.fork_save_convert, {"path": os.path.join(root, XUID, "..", "elsewhere", "savedata.dat"), "mode": "to-stock"})
        check(r is not None, "refused: a path with .. out of the save folders", r)
        check(refused(ml.fork_save_convert, {"path": save, "mode": "sideways"}) is not None, "refused: an unknown mode")
        r = refused(ml.fork_save_convert, {"path": save3, "mode": "to-stock", "dry": False})
        check(r is not None and r.startswith("save not converted:") and open(save3, "rb").read() == stock[:100],
              "a bad save: refused as 'save not converted', untouched", r)
        r = refused(ml.fork_save_convert, {"path": save, "mode": "to-openhod", "dry": True})
        check(r is not None and r.startswith("save not converted:"), "to-openhod on an OpenHoD save refused", r)

        # a dry run writes nothing
        files = tree(tmp)
        res = ml.fork_save_convert({"path": save, "mode": "to-stock", "dry": True})
        check(res["ok"] is True and res["dry"] is True and res["report"], "dry run: a report", res)
        check(tree(tmp) == files and open(save, "rb").read() == osave, "dry run writes nothing")
        res = ml.fork_save_convert({"path": save2, "mode": "to-openhod", "dry": True})
        check(tree(tmp) == files and open(save2, "rb").read() == stock, "dry run to-openhod writes nothing", res)

        # the real conversion
        res = ml.fork_save_convert({"path": save, "mode": "to-stock", "dry": False})
        out = open(save, "rb").read()
        d = os.path.dirname(save)
        baks = [n for n in os.listdir(d) if n.startswith("savedata.dat.bak-")]
        check(res["ok"] and res["dry"] is False and len(out) == sc.STOCK_SIZE == 15104 and out == stock, "to-stock: a 15,104-byte stock save")
        check(len(baks) == 1 and open(os.path.join(d, baks[0]), "rb").read() == osave, "to-stock: the original kept as .bak", baks)
        check(os.path.isfile(os.path.join(root, "hodmods", "_save_ext", XUID, "chunks.bin")), "to-stock: chunks kept aside")
        check({s["xuid"]: s["kind"] for s in ml.fork_save_kinds(cfg)}[XUID] == "stock", "view after: the save is stock")

        # and back
        res = ml.fork_save_convert({"path": save, "mode": "to-openhod", "dry": False})
        back = open(save, "rb").read()
        s1, ch1 = sc.split_save(back)
        check(s1 == stock and ch1 and any(e["uuid"] == U40 for e in sc.decode_chuu(ch1[0][3])), "to-openhod: the chunks come back", res)

        # to-openhod without identity.txt: refused with the converter's message
        os.remove(os.path.join(hm, "identity.txt"))
        r = refused(ml.fork_save_convert, {"path": save2, "mode": "to-openhod", "dry": False})
        check(r is not None and "identity" in r and open(save2, "rb").read() == stock, "to-openhod without identity.txt: refused, message shown", r)

        # the route and the page
        check("/api/forkinstall/saveconvert" in ml.READ_ONLY_POSTS, "route listed in READ_ONLY_POSTS")
        src = open(ml.__file__, encoding="utf-8").read()
        check('path == "/api/forkinstall/saveconvert"' in src and "fork_save_convert(req)" in src, "route dispatched")
        js = open(os.path.join(HERE, "static", "forkinstall.js"), encoding="utf-8").read()
        html = open(os.path.join(HERE, "static", "index.html"), encoding="utf-8").read()
        lj = open(os.path.join(HERE, "static", "loader.js"), encoding="utf-8").read()
        check("/api/forkinstall/saveconvert" in js and "dry: true" in js and "To stock" in js and "To OpenHoD" in js,
              "forkinstall.js: dry run first, both buttons")
        check('id="fi-saveconv"' in html and "Save format" in html and "kept as a .bak file" in html, "index.html: the Save format row")
        check("'/api/forkinstall/saveconvert'" in lj, "loader.js: listed as read-only")
    finally:
        modstores.game_running = any_game
        for k, v in real.items():
            setattr(ml, k, v)
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
