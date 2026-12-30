"""Offline test: no game mod ever changes a game file: a plain file-replacing mod too goes only through the HoD proxy's
redirect table (and can't be on without it), and a file an older loader wrote is put back; the Mod Loader's start setup (start_setup / start_env) and the level
editor's Play using it (play_mod_start, play_chapter --start-env). No game is started; files go to a temp folder (the
game's exe is only read, for its build).

  .venv/Scripts/python.exe -I tools/modloader/test_play_start.py
"""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import gamepaths, hodmod  # noqa: E402
from modloader import hodmods  # noqa: E402

ok = fails = 0
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def game_exe():
    """The stock build: the plain mods here run through the HoD proxy's file redirects, which OpenHoD has no use for."""
    from hodlib import gamefiles
    return gamefiles.STOCK_EXE if os.path.isfile(gamefiles.STOCK_EXE) else None


def tree(d):
    """{relative path: sha256} of every file under d."""
    out = {}
    for base, _dirs, names in os.walk(d):
        for n in names:
            p = os.path.join(base, n)
            out[os.path.relpath(p, d)] = sha(open(p, "rb").read())
    return out


def plain_via_proxy(tmp, exe):
    """A mod that only changes a file the game has: never written into the game. With the HoD proxy's redirects it goes
    in through the start's table (so it needs the start: the page note is on); without them it can't be on. A file an
    older loader wrote (a record and its backup) goes back at the next change or start."""
    gd = os.path.join(tmp, "assets")
    os.makedirs(os.path.join(gd, "data", "player"))
    stock = b"\0" * 0x30
    changed = b"\0" * 0x2C + b"\x6f\xff" + b"\0\0"
    target = os.path.join(gd, "data", "player", "x.def")
    open(target, "wb").write(stock)
    open(os.path.join(gd, "data", "player", "other.def"), "wb").write(b"other")
    builtin = os.path.join(tmp, "mods")
    os.makedirs(builtin)
    m = {"format": "hodmod", "format_version": 1, "uuid": "44444444-4444-4444-8444-444444444444", "id": "defmod", "title": "Def mod", "needs": ["file-overlay", "table-edit"],
         "overlays": [{"id": "d", "target": "data/player/x.def", "expect_sha256": sha(stock), "sha256": sha(changed),
                       "build": {"kind": "def-field", "params": {"record": 0, "size": 0x30, "offset": 0x2C, "type": "u16",
                                                                 "expect": 0, "value": 0x6FFF}}}]}
    open(os.path.join(builtin, "defmod.hodmod"), "wb").write(hodmod.build_patch(m))
    store = {"hodmods.json": {"defmod": {"enabled": True}}}
    mods = hodmods.Mods(builtin, os.path.join(tmp, "loader"), lambda n, d: store.get(n, d),
                        lambda n, v: store.__setitem__(n, v), lambda cfg: gd)
    cfg = {"exe": exe}
    before = tree(gd)
    ready = hodmods.Mods.redirects_ready
    try:
        hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
        listed = {x["id"]: x for x in mods.list(cfg)}
        check(listed["defmod"]["status"] == "compatible", "the plain mod fits the game: %r" % listed["defmod"]["reason"])
        check(listed["defmod"]["needs_start"] is True, "a plain mod works only from the loader's Start or Play (page note on)")
        check(mods.restore_files(cfg) == [], "restore with nothing to put back: no notes")
        check(mods.apply(cfg, {"defmod": {"enabled": True}}, ["defmod"]) == [], "apply: no notes")
        check(tree(gd) == before, "apply never changes a game file")
        act = mods.before_start(cfg, False)
        check([a["id"] for a in act] == ["defmod"], "before_start: the plain mod goes in")
        check(bool(mods.start_redirects) and os.path.isfile(mods.start_redirects),
              "only a plain mod on: the start still gets the redirect table (the proxy hands the game its file)")
        rows = open(mods.start_redirects, encoding="utf-8").read().splitlines() if mods.start_redirects else []
        row = [r for r in rows if r.startswith("data/player/x.def\t")]
        check(len(row) == 1 and open(row[0].split("\t", 1)[1], "rb").read() == changed,
              "the table serves the mod's version of the file: %r" % rows)
        check(tree(gd) == before, "after before_start every game file is still the game's own")
        # what 0.5.5 left: the mod's version on disk, with its record and the game's own kept
        mods.game_files(cfg).write("data/player/x.def", changed, ["defmod"])
        check(open(target, "rb").read() == changed, "(set up: an older loader's write)")
        mods.before_start(cfg, False)
        check(tree(gd) == before and not mods.game_files(cfg).records(),
              "the next start puts the game's own back and drops the record")
        mods.game_files(cfg).write("data/player/x.def", changed, ["defmod"])
        check(mods.apply(cfg, {"defmod": {"enabled": False}}, ["defmod"]) == [] and tree(gd) == before,
              "so does a change in the page")
        hodmods.Mods.redirects_ready = classmethod(lambda cls: False)
        store["hodmods.json"]["defmod"]["enabled"] = True
        listed = {x["id"]: x for x in mods.list(cfg)}
        check(listed["defmod"]["status"] == "incompatible" and "redirects" in listed["defmod"]["reason"],
              "without the proxy's redirects a plain mod can't be on (never written to disk): %r" % listed["defmod"]["reason"])
        act = mods.before_start(cfg, False)
        check(act == [] and mods.start_redirects is None and tree(gd) == before,
              "a start without redirects: the mod is out, no table, the game's files as they were")
    finally:
        hodmods.Mods.redirects_ready = ready


def setup_and_play(tmp):
    from modloader import modloader as ml
    exe = os.path.join(tmp, "game", "harmonyrecomp.exe")
    os.makedirs(os.path.dirname(exe))
    open(exe, "wb").write(b"MZ")
    cfg = {"exe": exe, "content_root": os.path.join(tmp, "content")}
    act = [{"id": "glyphs", "title": "Glyphs", "check": {"plan": {"features": ["glyphs", "collision-shapes"], "files": {"x": b"1"}}},
            "patch": None}]
    saved = {k: getattr(ml, k) for k in ("chapter_needs", "_proxy_features", "packages", "marketplace", "modpackage")}
    hm = ml.HODMODS
    fake = types.SimpleNamespace(
        before_start=lambda cfg, running, saved=None: list(act), features=lambda a: {"glyphs": hodmod.HUB_VAR, "collision-shapes": "HOD_COLLSHAPES"},
        list=lambda cfg: [], start_redirects=os.path.join(tmp, "redirects.txt"),
        write_feature_data=lambda s, d=None, c=None: os.path.join(tmp, "featdata"),
        hub_settings=lambda a, ids: {}, hub_data=lambda a, ids: {}, hub_computed=lambda a, ids, inst=None: {},
        hub_ready=lambda fid: False, feature_root=lambda: os.path.join(tmp, "featdata"))   # (no kinds proxy)
    from hodlib import enemyproxy
    real_sync, real_current = enemyproxy.sync, enemyproxy.proxy_current
    try:
        ml.HODMODS = fake
        ml.chapter_needs = lambda pk, feats, on, builtin, kind_mods=(), on_uuids=None: ({"cotm-enemies": ["a chapter"]}, {})
        ml._proxy_features = lambda cfg, feats, wanted, why: dict(feats)
        ml.packages = lambda cfg: []
        ml.marketplace = lambda cfg: os.path.join(tmp, "content")
        ml.modpackage = types.SimpleNamespace(installed=lambda d: {})
        enemyproxy.sync = lambda exe, market: {}
        enemyproxy.proxy_current = lambda exe: True
        try:
            ml.start_setup(cfg)
            check(False, "an installed chapter that needs an off mod stops the loader's start")
        except ml.chapterpack.PackError:
            check(True, "")
        # (B-loader-online-launch-elef-refusal: the online launch's "anyway" starts with only a note)
        notes = [n for n in ml.start_setup(cfg, allow_unmet=True)["save_notes"] if "started anyway" in n]
        check(len(notes) == 1 and "a chapter" in notes[0], "allow_unmet: no refusal, a note names the chapter: %r" % notes)
        keep_dir = os.path.join(tmp, "game", enemyproxy.FOLDER)
        os.makedirs(keep_dir, exist_ok=True)
        for f in ("refectio", "familiars"):   # (markers of the retired compiled features, left by an older build)
            with open(os.path.join(keep_dir, f + ".keep"), "w") as fh:
                fh.write("old")
        saved["_proxy_features"](cfg, {}, (), {})   # (the real function: only its marker step runs with no features)
        check(not any(os.path.exists(os.path.join(keep_dir, f + ".keep")) for f in ("refectio", "familiars")),
              "a start removes the markers of retired features (they would keep the proxy next to the game)")
        st = ml.start_setup(cfg, check_needs=False)
        env = st["env"]
        check(env.get("HOD_REDIRECTS") == fake.start_redirects, "the setup names the redirect table")
        check(env.get(hodmod.HUB_VAR) == "glyphs" and env.get(hodmod.HUB_DATA_VAR) == os.path.join(tmp, "featdata"),
              "the hub's features and settings folder: %r" % env)
        check(env.get("HOD_COLLSHAPES") == "1", "a plain proxy feature is set")
        check(os.path.isfile(os.path.join(tmp, "game", enemyproxy.FOLDER, "redirects.keep")), "the proxy is kept next to the game")
        full = ml.start_env(env, {"PATH": "x", "HOD_REDIRECTS": "old", hodmod.HUB_DATA_VAR: "old", "HOD_COLLSHAPES": "1"})
        check(full == dict(env, PATH="x"), "start_env: earlier game mod variables out, this start's in: %r" % full)
        # (T-sense-stagefp-log-line: the start says how long stage_fp.txt took, so a kit reads it from the run log)
        real_fp = ml.stagefp.from_packages
        ml.stagefp.from_packages = lambda pk: {"0b5a4ad0-1c7e-4f56-9f0e-2c3d4e5f6a7b": 0x1234, "1c6b5be1-2d8f-4a67-8a1f-3d4e5f6a7b8c": 0x5678}
        try:
            kinds = ml.start_setup(cfg, check_needs=False)["kinds"]
        finally:
            ml.stagefp.from_packages = real_fp
        fp_lines = [k for k in kinds if k.startswith("stage_fp.txt: ")]
        check(len(fp_lines) == 1 and re.fullmatch(r"stage_fp\.txt: 2 chapters, \d+ ms", fp_lines[0]) is not None,
              "the start's summary times stage_fp.txt: %r" % kinds)

        # The level editor's own installs have no manifest: their needs come from the built project. Play's copy only
        # gets a note; another editor install is refused like a chapter
        ml.chapter_needs = saved["chapter_needs"]
        folder = os.path.join(tmp, "content", "HoDEditor_31")
        os.makedirs(folder, exist_ok=True)

        def editor_install(pid):
            with open(os.path.join(folder, "editor_project.json"), "w") as fh:
                json.dump({"id": pid, "needs_hodmods": ["cotm-enemies"]}, fh)
            ml.packages = lambda cfg: [{"kind": "editor", "name": "HoDEditor_31", "title": "My level", "folder": folder,
                                        "package": 31, "stages": [], "mod": None}]
        editor_install(ml.chapterpack.EDITOR_TEST_ID)
        notes = [n for n in ml.start_setup(cfg)["save_notes"] if "Play copy" in n]
        check(len(notes) == 1 and "My level" in notes[0], "Play's copy missing a mod: the start goes ahead, with a note: %r" % notes)
        check(not [n for n in ml.start_setup(cfg, check_needs=False)["save_notes"] if "Play copy" in n],
              "Play's own start adds no note about its copy")
        editor_install("old-level")
        try:
            ml.start_setup(cfg)
            check(False, "an older editor install that needs an off mod stops the start")
        except ml.chapterpack.PackError:
            check(True, "")
        ml.packages = lambda cfg: []

        # The editor's Play: the loader's setup for the game Play starts; another game in the loader: none
        import server
        from hodlib import library
        real = {k: getattr(ml, k) for k in ("config", "game_running", "_pkg_in_use", "start_setup", "hodmod_packages_differ",
                                                  "hodmod_packages_sync")}
        real_paths = library.PATHS
        calls, syncs = [], []
        old_wait, old_poll = server.PLAY_BUILD_WAIT, server.PLAY_BUILD_POLL
        try:
            ml.config = lambda: cfg
            ml.game_running = lambda: False
            ml._pkg_in_use = lambda cfg: False
            ml._PKG_DIRTY[0] = False
            ml._PKG_FAILED[0] = None
            ml.hodmod_packages_differ = lambda cfg, mods=None: False
            ml.hodmod_packages_sync = lambda cfg, bad=None: syncs.append(1)
            ml.HODMODS = types.SimpleNamespace(list=lambda cfg: [], jobs=types.SimpleNamespace(view=lambda i: None))
            ml.start_setup = lambda cfg, check_needs=True, saved=None: calls.append(check_needs) or {"env": {"HOD_REDIRECTS": "t"}, "act": [], "off": []}
            library.PATHS = dict(real_paths, exe=exe)
            r = server.play_mod_start()
            check(r and r[1]["env"] == {"HOD_REDIRECTS": "t"} and calls == [False],
                  "Play takes the loader's setup, its own level's needs checked by Play: %r %r" % (r, calls))
            # a level's collision-shape mods switched on for one run: a planned state; when that start can't go in,
            # Play starts as before without them and says why (never a refusal it did not have before)
            seen = []
            def planned(cfg, check_needs=True, saved=None):
                seen.append(saved)
                if saved is not None:
                    raise ml.chapterpack.PackError("the game was not started: My shapes clashes with X")
                return {"env": {}, "act": [], "off": []}
            ml.HODMODS = types.SimpleNamespace(list=lambda cfg: [], jobs=types.SimpleNamespace(view=lambda i: None),
                                               saved=lambda: {"my-shapes": {"enabled": False, "options": {}}})
            ml.start_setup = planned
            r = server.play_mod_start(["my-shapes"])
            check(len(seen) == 2 and seen[0]["my-shapes"]["enabled"] is True and seen[1] is None and
                  r[1].get("also_failed") == "My shapes clashes with X", "Play's mods for one run: tried, then without: %r %r" % (seen, r))
            ml.HODMODS = types.SimpleNamespace(list=lambda cfg: [], jobs=types.SimpleNamespace(view=lambda i: None))
            ml.start_setup = lambda cfg, check_needs=True, saved=None: calls.append(check_needs) or {"env": {"HOD_REDIRECTS": "t"}, "act": [], "off": []}
            syncs.clear()
            server.PLAY_SYNCED[0] = server._play_sync_sig(cfg, [])
            server.play_mod_start()
            check(syncs == [], "nothing changed: Play skips the packages' sync: %r" % syncs)
            server.PLAY_SYNCED[0] = None
            server.play_mod_start()
            check(len(syncs) == 1 and server.PLAY_SYNCED[0] is not None, "a first Play syncs and remembers it")
            syncs.clear()
            ml._PKG_DIRTY[0] = True
            server.play_mod_start()
            check(len(syncs) == 1, "a mod changed (dirty): Play syncs once")
            server.PLAY_SYNCED[0] = server._play_sync_sig(cfg, [])
            ml.HODMODS = types.SimpleNamespace(list=lambda cfg: [{"id": "g", "title": "G", "enabled": True, "version": "2"}],
                                               jobs=types.SimpleNamespace(view=lambda i: None))
            n0 = len(syncs)
            server.play_mod_start()
            check(len(syncs) == n0 + 1, "a mod's version changed: Play syncs")
            ml.HODMODS = types.SimpleNamespace(list=lambda cfg: [], jobs=types.SimpleNamespace(view=lambda i: None))
            syncs[:] = [1]
            ml._PKG_DIRTY[0] = False
            ml.hodmod_packages_differ = lambda cfg, mods=None: True
            server.play_mod_start()
            check(len(syncs) == 2, "the packages differ from what is wanted: Play syncs")
            ml.hodmod_packages_differ = lambda cfg, mods=None: False
            ml._PKG_FAILED[0] = ("x",)
            server.play_mod_start()
            check(len(syncs) == 3, "the last sync failed: Play tries it again")
            ml._PKG_FAILED[0] = None
            # a host library still being built: Play waits for it, and goes ahead when it is done
            state = {"n": 0}

            def building_sync(cfg, bad=None):
                state["n"] += 1
                if state["n"] < 3:
                    bad.append("Glyphs: its host library is being built")
                    ml._PKG_BUILDING[:] = list(bad)
                else:
                    ml._PKG_BUILDING[:] = []
            ml.hodmod_packages_sync = building_sync
            ml._PKG_DIRTY[0] = True
            server.PLAY_BUILD_POLL = 0.01
            r = server.play_mod_start()
            check(r and state["n"] == 3, "Play waited for the build, then went ahead (%r syncs)" % state["n"])
            state["n"] = -99   # (never done)
            server.PLAY_BUILD_WAIT = 0.05
            try:
                server.play_mod_start()
                check(False, "a build that never ends stops Play at last")
            except ValueError as e:
                check("being built" in str(e) and "waited" in str(e), "it says what it waited for: %r" % str(e))
            ml.hodmod_packages_sync = lambda cfg, bad=None: bad.append("Glyphs: broke")
            ml._PKG_BUILDING[:] = []
            try:
                server.play_mod_start()
                check(False, "a package that failed (not a build) stops Play at once")
            except ValueError as e:
                check("not ready" in str(e), "said: %r" % str(e))
            ml.hodmod_packages_sync = lambda cfg, bad=None: syncs.append(1)
            ml._PKG_DIRTY[0] = False
            server.PLAY_BUILD_WAIT = 0
            other = os.path.join(tmp, "other", "harmonyrecomp.exe")
            os.makedirs(os.path.dirname(other))
            open(other, "wb").write(b"MZ")
            library.PATHS = dict(real_paths, exe=other)
            check(server.play_mod_start() is None, "the loader set to another game: Play starts without game mods")
            library.PATHS = dict(real_paths, exe=exe)

            def refuse(cfg, check_needs=True, saved=None):
                raise ml.chapterpack.PackError("the game was not started: Glyphs needs X")
            ml.start_setup = refuse
            try:
                server.play_mod_start()
                check(False, "a mod that can't go in stops Play")
            except ValueError as e:
                check(str(e) == "Glyphs needs X", "said in Play's words: %r" % str(e))
            ml.HODMODS = types.SimpleNamespace(list=lambda cfg: [{"id": "g", "title": "Glyphs", "enabled": True}],
                                               jobs=types.SimpleNamespace(view=lambda i: {"state": "running"}))
            try:
                server.play_mod_start()
                check(False, "a mod still making its files stops Play")
            except ValueError as e:
                check("Glyphs" in str(e), "it names the mod: %r" % str(e))
        finally:
            for k, v in real.items():
                setattr(ml, k, v)
            server.PLAY_BUILD_WAIT, server.PLAY_BUILD_POLL = old_wait, old_poll
            ml._PKG_BUILDING[:] = []
            library.PATHS = real_paths
    finally:
        ml.HODMODS = hm
        for k, v in saved.items():
            setattr(ml, k, v)
        enemyproxy.sync, enemyproxy.proxy_current = real_sync, real_current


def play_env(tmp):
    """play_chapter --start-env: the game starts with the loader's variables (stale ones out); Extended collision is
    still Play's own choice."""
    import play_chapter as pc
    f = os.path.join(tmp, "start_env.json")
    json.dump({"HOD_REDIRECTS": "table", hodmod.HUB_VAR: "glyphs", "HOD_COLLSHAPES": "1"}, open(f, "w"))
    got = {}

    class Stop(Exception):
        pass
    real = {k: getattr(pc, k) for k in ("play_target", "close_own_game", "fastplay_request", "find_window")}
    real_start, real_find = pc.procs.start_detached, pc.dev_unlock_lib.find_pid
    old_env = dict(os.environ)
    try:
        os.environ.update({"HOD_REDIRECTS": "stale", hodmod.HUB_DATA_VAR: "stale"})
        pc.play_target = lambda a, launch: "game.exe"
        pc.close_own_game = lambda g: None
        pc.fastplay_request = lambda a: None
        pc.dev_unlock_lib.find_pid = lambda *x: (_ for _ in ()).throw(SystemExit("none"))
        pc.procs.start_detached = lambda cmd, **kw: got.update(kw["env"])

        def stop():
            raise Stop()
        pc.find_window = stop
        a = types.SimpleNamespace(start_env=f, no_proxy_start=True, collision_shapes=False)
        try:
            pc.play_fast(a, ["game.exe"])
        except Stop:
            pass
        check(got.get("HOD_REDIRECTS") == "table" and got.get(hodmod.HUB_VAR) == "glyphs", "the loader's variables: %r" % got)
        check(hodmod.HUB_DATA_VAR not in got, "an earlier start's variable is not passed on")
        check("HOD_COLLSHAPES" not in got, "Extended collision stays Play's own choice")
        got.clear()
        a = types.SimpleNamespace(start_env="", no_proxy_start=True, collision_shapes=False)
        try:
            pc.play_fast(a, ["game.exe"])
        except Stop:
            pass
        check(got.get("HOD_REDIRECTS") == "stale", "without --start-env Play passes its environment on as before")
    finally:
        for k, v in real.items():
            setattr(pc, k, v)
        pc.procs.start_detached, pc.dev_unlock_lib.find_pid = real_start, real_find
        os.environ.clear()
        os.environ.update(old_env)


def pad_daemon_press():
    """play_chapter --pad-daemon: menu presses go to the paddaemon (here a stand-in on a free port), never to keys."""
    import socket
    import threading
    import play_chapter as pc
    lines = []
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(8)

    def serve():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            f = c.makefile("rw")
            for line in f:
                lines.append(line.strip())
                f.write("ok\n")
                f.flush()
            c.close()
    threading.Thread(target=serve, daemon=True).start()
    real = (pc.PAD_PORT, pc.PAD_GAP, pc.send_vk, pc.focus, pc.find_window)
    keys = []
    try:
        pc.PAD_PORT, pc.PAD_GAP = srv.getsockname()[1], 0.0
        pc.send_vk = lambda *a, **k: keys.append(a)
        pc.focus = lambda *a: keys.append(a)
        pc.find_window = lambda: 1
        sent = sum(pc.press(0, k, gap=0) for k in ("start", "space", "s", "w", "back"))
        check(sent == 5 and not keys, "five pad presses, no keys, no focus: %r %r" % (sent, keys))
        check(lines[::2] == ["set START", "set A", "set D", "set U", "set B"] and set(lines[1::2]) == {"reset"},
              "the buttons, each released: %r" % lines)
        srv.close()
        pc.PAD_PORT = 1   # (nothing listens there)
        try:
            pc.press(0, "space", gap=0)
            check(False, "a missing pad daemon is an error")
        except SystemExit as e:
            check("pad daemon" in str(e), "the error names the pad daemon: %s" % e)
    finally:
        pc.PAD_PORT, pc.PAD_GAP, pc.send_vk, pc.focus, pc.find_window = real
        srv.close()


def main():
    tmp = tempfile.mkdtemp(prefix="playstart_test_")
    try:
        exe = game_exe()
        if exe:
            plain_via_proxy(os.path.join(tmp, "plain"), exe)
        else:
            print("plain-mod part skipped: no stock build in recomps/gamefiles")
        setup_and_play(tmp)
        play_env(tmp)
        pad_daemon_press()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
