"""Offline test of the save backups made before every game start and of the level editor Play's put-back of the save
(hodlib/savebackups.py; modloader.start_save_backup / launch_game; server.play_save_begin / play_save_end /
play_save_recover_at_start), on a temporary loader data folder, content root and save folders, with a fake game process
(never the real game, saves or loader_data).

  .venv/Scripts/python.exe -I tools/modloader/test_save_backups.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "editor"))
from hodlib import savebackups as sb  # noqa: E402
from modloader import hodmods, modloader as ml  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, exc, what):
    try:
        fn()
    except exc:
        check(True, what)
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s (raised %r)" % (what, e))
        return
    check(False, what + " (nothing raised)")


def tree(root):
    """{relative path: bytes} of every file, plus every folder (value None)."""
    out = {}
    for here, dirs, files in os.walk(root):
        for d in dirs:
            out[os.path.relpath(os.path.join(here, d), root)] = None
        for f in files:
            with open(os.path.join(here, f), "rb") as fh:
                out[os.path.relpath(os.path.join(here, f), root)] = fh.read()
    return out


def save_dir(root, xuid, name="dchd_savedata"):
    return os.path.join(root, xuid, ml.TITLE_ID, "00000001", name)


def make_saves(root):
    a = save_dir(root, "AAAA000000000001")
    b = save_dir(root, "BBBB000000000002")
    for d, fill in ((a, b"\x11"), (b, b"\x22")):
        os.makedirs(d)
        with open(os.path.join(d, "savedata.dat"), "wb") as f:
            f.write(fill * ml.SAVE_SIZE)
    with open(os.path.join(a, "extra.bin"), "wb") as f:
        f.write(b"keep me")
    os.makedirs(os.path.join(a, "sub"))
    with open(os.path.join(a, "sub", "deep.txt"), "wb") as f:
        f.write(b"deep")
    mods = os.path.join(root, "hodmods")   # (mod save data next to the saves: modstores.py)
    for rel, data in (("_profiles/AAAA000000000001/numbers.json", b'{"numbers": "B"}'),
                      ("0123456789abcdef0123456789abcdef-SAVES/AAAA000000000001/store.json", b"store v1"),
                      ("store.lock", b""), ("_backups/old.zip", b"zip"), ("glyphs.keep", b"k")):
        os.makedirs(os.path.dirname(os.path.join(mods, rel)), exist_ok=True)
        with open(os.path.join(mods, rel), "wb") as f:
            f.write(data)
    return a, b


def play_changes(root, a, b):
    """What a game could do to the saves while it runs."""
    with open(os.path.join(a, "savedata.dat"), "r+b") as f:
        f.seek(100)
        f.write(b"\xff\xfe")
    os.remove(os.path.join(a, "extra.bin"))
    with open(os.path.join(a, "new_file.tmp"), "wb") as f:
        f.write(b"new")
    os.makedirs(os.path.join(a, "newdir"))
    with open(os.path.join(a, "newdir", "x"), "wb") as f:
        f.write(b"x")
    shutil.rmtree(os.path.join(a, "sub"))
    with open(os.path.join(b, "savedata.dat"), "wb") as f:
        f.write(b"\x33" * ml.SAVE_SIZE)
    mods = os.path.join(root, "hodmods")
    with open(os.path.join(mods, "_profiles", "AAAA000000000001", "numbers.json"), "wb") as f:   # (the start's remap)
        f.write(b'{"numbers": "N"}')
    with open(os.path.join(mods, "0123456789abcdef0123456789abcdef-SAVES", "AAAA000000000001", "store.json"), "wb") as f:
        f.write(b"store v2")
    os.makedirs(os.path.join(mods, "fedcba9876543210fedcba9876543210-SAVES", "AAAA000000000001"))
    with open(os.path.join(mods, "fedcba9876543210fedcba9876543210-SAVES", "AAAA000000000001", "store.json"), "wb") as f:
        f.write(b"a new mod's store")
    c = save_dir(root, "CCCC000000000003")   # (a whole new profile's save)
    os.makedirs(c)
    with open(os.path.join(c, "savedata.dat"), "wb") as f:
        f.write(b"\x44" * ml.SAVE_SIZE)
    return c


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def fake_mods(data):
    ns = types.SimpleNamespace(save_backups=os.path.join(data, "save_backups"), _saves=ml.save_folders,
                               list=lambda cfg: [], active=lambda mods: [], jobs=types.SimpleNamespace(view=lambda i: None),
                               after_start=lambda cfg, act, find: None)
    ns.backup_saves = lambda cfg, why: hodmods.Mods.backup_saves(ns, cfg, why)   # (the real backup code)
    return ns


def main():
    tmp = tempfile.mkdtemp(prefix="save_backups_")
    real_ml = {k: getattr(ml, k) for k in ("DATA", "HODMODS", "config", "game_running", "_pkg_in_use", "check_installed",
                                           "start_setup", "_watch_launch", "_launch_set")}
    real_detect, real_lc = ml.gamepaths.detect, ml.gamepaths.launch_command
    real_start = ml.procs.start_detached
    fakes = []
    try:
        data = os.path.join(tmp, "loader_data")
        root = os.path.join(tmp, "content")
        a, b = make_saves(root)
        before = tree(root)
        cfg = {"exe": os.path.join(tmp, "game", "harmonyrecomp.exe"), "content_root": root}
        ml.DATA = data
        ml.HODMODS = fake_mods(data)
        ml.game_running = lambda: False

        # ---- the setting
        check(sb.keep_count(data) == 10, "default: 10 backups kept")
        for bad in (0, 101, "x", None):
            raises(lambda bad=bad: sb.set_keep(data, bad), ValueError, "set_keep refuses %r" % (bad,))
        check(sb.set_keep(data, 3)[0] == 3 and sb.keep_count(data) == 3, "set_keep stores 3")

        # ---- Start: a backup before every start, pruned to the setting; reason backups never counted or pruned
        bk = sb.folder(data)
        os.makedirs(os.path.join(bk, "20200101-000000_my-mod_abcd", "x"))   # (a mod that backs up saves as it goes on)
        with open(os.path.join(bk, "savedata_20200101-000000_abcdef.dat"), "wb") as f:   # (a chapter clear's copy)
            f.write(b"c")
        order = []

        def setup(cfg_, check_needs=True, saved=None, allow_unmet=False):
            order.append(("setup", len(sb.automatic(data))))
            return {"act": [], "env": {}, "feats": {}, "off": [], "also": [], "save_notes": ["remap note"]}
        ml.config = lambda: cfg
        ml._pkg_in_use = lambda cfg_: False
        ml._PKG_DIRTY[0] = False
        ml.check_installed = lambda cfg_: ([], [])
        ml.start_setup = setup
        ml._watch_launch = lambda *a_: None
        launched = []
        ml.gamepaths.detect = lambda: {"exe": "", "content_root": ""}
        ml.gamepaths.launch_command = lambda paths, **k: [sys.executable]
        ml.procs.start_detached = lambda cmd, **k: launched.append(cmd)
        def mark(i):   # (the game saved between starts: each start's backup differs)
            with open(os.path.join(b, "savedata.dat"), "r+b") as f:
                f.write(bytes([i]))
        for i in range(5):
            mark(0x60 + i)
            ml.launch_game()
            if ml._WATCHER is not None:
                ml._WATCHER.join(5)
        autos = sb.automatic(data)
        # a refused Start pressed again and again (saves unchanged): no new backup, nothing pushed out
        def refuse(cfg_, check_needs=True, saved=None, allow_unmet=False):
            raise ml.chapterpack.PackError("the game was not started: refused")
        ml.start_setup = refuse
        for _i in range(4):
            raises(ml.launch_game, ml.chapterpack.PackError, "a refused Start")
        check(sb.automatic(data) == autos, "refused Starts with the same saves make no backup: the older ones stay")
        mod_store = os.path.join(root, "hodmods", "0123456789abcdef0123456789abcdef-SAVES", "AAAA000000000001", "store.json")
        with open(mod_store, "wb") as f:   # (only the mod save data changed: a new backup)
            f.write(b"store v1b")
        raises(ml.launch_game, ml.chapterpack.PackError, "a refused Start")
        check(len(sb.automatic(data)) == 3 and sb.automatic(data)[-1] not in autos,
              "changed mod save data: a new backup (pruned to 3)")
        with open(mod_store, "wb") as f:
            f.write(b"store v1")
        ml.start_setup = setup
        mark(0x22)   # (back as it was)
        autos = sb.automatic(data)
        order = order[:5]
        check(len(launched) == 5 and [o[1] for o in order[:5]] == [1, 2, 3, 3, 3],
              "launch_game backs up before start_setup every start: %r" % order)
        check(len(autos) == 3 and all("_start_" in os.path.basename(p) for p in autos), "pruned to the setting (3)")
        check(all(tree(os.path.join(p, "AAAA000000000001", ml.TITLE_ID, "00000001", "dchd_savedata"))
                  == tree(a) for p in autos), "each start backup holds the profile's whole save folder")
        check(all(sorted(os.listdir(os.path.join(p, sb.MOD_DATA))) == ["0123456789abcdef0123456789abcdef-SAVES", sb.LEVELS_MARK, "_profiles"]
                  for p in autos), "and the mod save data (stores, numbers.json), not the lock, _backups or other files")
        check(os.path.isdir(os.path.join(bk, "20200101-000000_my-mod_abcd"))
              and os.path.isfile(os.path.join(bk, "savedata_20200101-000000_abcdef.dat")),
              "reason backups are not counted or pruned")
        check("remap note" in (ml.LAUNCH.get("msg") or ""), "the start's own save notes are still said")
        newest = autos[-1]
        check(sb.set_keep(data, 1) == (1, autos[:2]) and sb.automatic(data) == [newest],
              "a lower setting prunes at once, the newest kept")
        sb.set_keep(data, 3)
        empty = os.path.join(tmp, "empty_content")
        os.makedirs(empty)
        check(sb.start_backup(ml.HODMODS, {"content_root": empty}, data) is None, "no save yet: no start backup")

        # ---- the editor's Play: backup before, byte-identical put-back after the game closes
        import server
        from hodlib import library
        real_srv = {k: getattr(server, k) for k in ("mod_loader", "_play_game_up")}
        real_root, real_paths = library.CONTENT_ROOT, library.PATHS
        try:
            server.mod_loader = lambda: ml
            library.CONTENT_ROOT = root
            library.PATHS = dict(real_paths, exe=cfg["exe"], layout="player")   # (an exe that never runs)
            game = {"p": None}
            server._play_game_up = lambda: bool(game["p"] and game["p"].poll() is None)

            rec, notes = server.play_save_begin()
            check(notes == [] and os.path.isfile(os.path.join(bk, sb.PENDING)) and "_play_" in rec["backup"],
                  "Play: a backup and a pending record before the game starts")
            check(tree(os.path.join(rec["backup"], "BBBB000000000002")) == tree(os.path.join(root, "BBBB000000000002")),
                  "the Play backup holds every profile")
            chapter = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.5)"])   # (play_chapter.py)
            game["p"] = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"])     # (the game)
            fakes += [chapter, game["p"]]
            server.PLAY_RUN["proc"] = chapter
            done = {}
            t = threading.Thread(target=lambda: done.update(r=server.play_save_end(rec["id"], poll=0.2)), daemon=True)
            t.start()
            c = play_changes(root, a, b)
            time.sleep(1.5)
            check(os.path.isfile(os.path.join(a, "new_file.tmp")) and t.is_alive(), "nothing put back while the game runs")
            t.join(20)
            check(not t.is_alive() and done.get("r"), "put back once the game has closed")
            check(tree(root) == before, "Play leaves the save byte-identical (changed, deleted, new files and folders), "
                                        "mod stores and numbers.json too")
            check(not os.path.exists(c) and not os.path.exists(os.path.join(root, "CCCC000000000003")),
                  "a save folder the game made is removed, with its empty parents")
            after = os.path.join(rec["backup"], sb.AFTER)
            check(os.path.isfile(os.path.join(after, "AAAA000000000001", ml.TITLE_ID, "00000001", "dchd_savedata", "new_file.tmp"))
                  and os.path.isfile(os.path.join(after, "CCCC000000000003", ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")),
                  "the save as the game left it is kept in _after_play")
            check(not os.path.exists(os.path.join(bk, sb.PENDING)), "the pending record is gone")
            check(server.play_save_end(rec["id"], poll=0.01) is None, "a second put-back does nothing")

            # (a second Play before the first one's put-back has looked: put back by the Play itself, nothing to tell)
            server.play_save_begin()
            with open(os.path.join(b, "savedata.dat"), "wb") as f:
                f.write(b"\x55" * ml.SAVE_SIZE)
            rec, notes = server.play_save_begin()
            check(notes == [] and tree(root) == before, "a quick second Play: the save put back, no warning: %s" % notes)

            # a Play that never started its game (refused after the backup): put back at once
            rec = server.play_save_begin()[0]
            server.PLAY_RUN["proc"] = None
            with open(os.path.join(b, "savedata.dat"), "wb") as f:
                f.write(b"\x55" * ml.SAVE_SIZE)
            check(server.play_save_end(rec["id"], poll=0.01) and tree(root) == before, "no game: put back at once")

            # ---- crash recovery: the editor died mid-Play (its pid is gone)
            def crashed_play():
                r = server.play_save_begin()[0]
                r["pid"] = dead_pid()
                sb._write_json(os.path.join(bk, sb.PENDING), r)
                play_changes(root, a, b)
                return r
            # (1) the next Mod Loader Start
            crashed_play()
            n_before = len(sb.automatic(data))
            notes = ml.start_save_backup(cfg)
            check(tree(root) == before and notes and "ended without putting the save back" in notes[0],
                  "a kill mid-Play: the next Mod Loader Start puts the save back and says so: %r" % notes)
            check(not os.path.exists(os.path.join(bk, sb.PENDING)) and len(sb.automatic(data)) == min(3, n_before + 1),
                  "then makes its own start backup")
            # (2) the next editor start, once the game has closed
            crashed_play()
            game["p"] = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1.5)"])
            fakes.append(game["p"])
            server.PLAY_SAVE_POLL, old_poll = 0.2, server.PLAY_SAVE_POLL
            del server.PLAY_SAVE_NOTES[:]
            t0 = time.time()
            res = server.play_save_recover_at_start()
            server.PLAY_SAVE_POLL = old_poll
            check(res and time.time() - t0 >= 1.0 and tree(root) == before,
                  "a kill mid-Play: the next editor start puts it back once the game has closed")
            check(len(server.PLAY_SAVE_NOTES) == 1 and "ended without putting the save back" in server.PLAY_SAVE_NOTES[0],
                  "and tells the player (the page asks at its start)")
            del server.PLAY_SAVE_NOTES[:]
            # (3) the next Play
            crashed_play()
            rec, notes = server.play_save_begin()
            check(notes and "ended without putting the save back" in notes[0] and tree(root) == before
                  and tree(os.path.join(rec["backup"], "AAAA000000000001")) == tree(os.path.join(root, "AAAA000000000001")),
                  "a kill mid-Play: the next Play puts it back first, then backs up the save as it was")
            # the pending Play backup is never pruned, even when it is the oldest
            for _i in range(4):
                sb.start_backup(ml.HODMODS, cfg, data)
            def counted():   # (the late put-backs of the crashed Plays above are kept and not counted)
                return [p for p in sb.automatic(data) if not os.path.isfile(os.path.join(p, sb.AFTER, sb.LATE))]
            check(rec["backup"] in sb.automatic(data) and len(counted()) == 3,
                  "a Play backup not put back yet survives pruning")
            # a Play still starting its game (editor alive, moments ago): the Mod Loader's Start waits
            raises(lambda: ml.start_save_backup(cfg), ml.chapterpack.PackError, "Start refuses while Play starts the game")
            # game running: no put-back
            game["p"] = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
            fakes.append(game["p"])
            raises(lambda: sb.play_restore(data, ml.save_folders, game_running=server._play_game_up), sb.Busy,
                   "no put-back while the game runs")
            game["p"].kill()
            game["p"].wait()
            check(server.play_save_end(rec["id"], poll=0.01) and tree(root) == before, "and then it goes back")
            # a backup missing one save folder: refused before anything changes; _mirror never empties a folder
            rec = server.play_save_begin()[0]
            check(rec["folders"] == sb.backup_names(rec["backup"]) and len(rec["folders"]) == 2,
                  "the pending record names the save folders the backup itself holds: %r" % rec["folders"])
            shutil.rmtree(os.path.join(rec["backup"], "BBBB000000000002"))
            play_changes(root, a, b)
            changed = tree(root)
            raises(lambda: sb.play_restore(data, server._play_saves_now), OSError, "a backup missing a save folder is refused")
            check(tree(root) == changed and sb.play_pending(data), "the save is left as it is, the record kept")
            raises(lambda: sb._mirror(os.path.join(tmp, "no_such_backup"), b), OSError, "_mirror refuses a missing src")
            one, two, order, sync, put = os.path.join(tmp, "one"), os.path.join(tmp, "two"), [], os.fsync, sb.saveio.replace
            os.makedirs(one)
            with open(os.path.join(one, "savedata.dat"), "wb") as f:
                f.write(b"save")
            os.utime(os.path.join(one, "savedata.dat"), (1790000000,) * 2)
            os.chmod(os.path.join(one, "savedata.dat"), 0o444)
            os.fsync, sb.saveio.replace = lambda fd: order.append("sync") or sync(fd), lambda x, y: order.append("put") or put(x, y)
            try:
                sb._mirror(one, two)
            finally:
                os.fsync, sb.saveio.replace = sync, put
            check(order == ["sync", "put"] and tree(one) == tree(two) and os.path.getmtime(os.path.join(two, "savedata.dat")) == 1790000000,
                  "_mirror: a file is on the disk before it takes its place, with its time: %s" % order)
            for d in (one, two):
                os.chmod(os.path.join(d, "savedata.dat"), 0o666)
            check(tree(root) == changed, "and leaves the folder untouched")
            os.remove(os.path.join(bk, sb.PENDING))
            shutil.rmtree(root)
            make_saves(root)
            check(tree(root) == before, "(saves made again for the next step)")
            # a pending record whose backup was deleted: dropped, said
            rec = server.play_save_begin()[0]
            shutil.rmtree(rec["backup"])
            res = sb.play_restore(data, ml.save_folders)
            check(res and res.get("missing") and "is gone" in sb.note(res) and sb.play_pending(data) is None,
                  "a pending Play whose backup is gone is dropped and said")
            # put back late (its editor died): the player may have gone on in that save, so its only copy is never pruned
            def played(how):
                rec = server.play_save_begin()[0]
                f = sorted(p for p in tree(root) if p.endswith("savedata.dat"))[0]
                with open(os.path.join(root, f), "r+b") as h:
                    h.write(b"PLAYED ON")
                how(rec)
                return rec["backup"], os.path.join(rec["backup"], sb.AFTER, f)
            soon, _f = played(lambda rec: server.play_save_end(rec["id"], poll=0.01))
            again, _f = played(lambda rec: server.play_save_begin())   # (Play pressed again: its record is put back next)
            sb.play_restore(data, server._play_saves_now, late=False)
            late, kept = played(lambda rec: server.play_save_recover_at_start())
            loader, kept2 = played(lambda rec: sb.play_restore(data, server._play_saves_now))
            # its put-back failed half-way, the player goes on for days, the next Play tries again
            rec = server.play_save_begin()[0]
            f = sorted(p for p in tree(root) if p.endswith("savedata.dat"))[0]
            def put(text):
                with open(os.path.join(root, f), "r+b") as h:
                    h.write(text)
            put(b"FIRST")
            real_mirror = sb._mirror
            sb._mirror = lambda *_a: (_ for _ in ()).throw(OSError("held by a sync client"))
            try:
                check(server.play_save_end(rec["id"], poll=0.01) is None and rec["id"] in server.PLAY_SAVE_LATE,
                      "a put-back that failed counts as late from then on")
            finally:
                sb._mirror = real_mirror
            put(b"DAYS LATER")
            server.play_save_begin()
            sb.play_restore(data, server._play_saves_now, late=False)
            after = os.path.join(rec["backup"], sb.AFTER)
            kept3 = [open(os.path.join(after, p), "rb").read(10) for p in tree(after) if p.endswith(f)]
            check(sorted(x[:5] for x in kept3) == [b"DAYS ", b"FIRST"] and os.path.isfile(os.path.join(after, sb.LATE)),
                  "the retry keeps the save as it is now, beside the first copy: %s" % kept3)
            check(not [p for p in tree(after) if ".part" in p], "no half copy is left")
            for _i in range(3):
                sb._empty_backup(data, "start")
            sb.prune(data, 1)
            check(not os.path.exists(soon) and not os.path.exists(again),
                  "a Play put back by its own editor, at its end or at the next Play, is pruned as before")
            check(all(os.path.isfile(k) and open(k, "rb").read(9) == b"PLAYED ON" for k in (kept, kept2)),
                  "one put back late, by the editor's next start or the Mod Loader, is kept")
            check(late not in counted() and loader not in counted() and len(counted()) == 1, "and is not counted")
        finally:
            for k, v in real_srv.items():
                setattr(server, k, v)
            library.CONTENT_ROOT, library.PATHS = real_root, real_paths
    finally:
        for p in fakes:
            if p.poll() is None:
                p.kill()
        for k, v in real_ml.items():
            setattr(ml, k, v)
        ml.gamepaths.detect, ml.gamepaths.launch_command = real_detect, real_lc
        ml.procs.start_detached = real_start
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failure(s)" % len(FAILS) if FAILS else "\nall ok")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
