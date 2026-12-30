"""Offline test of pressing Play twice on an OpenHoD build (B-le-replay-kinds-stale): the game reads a level's time
limit, boss rooms, music zones, collision shapes and level script only when it starts, so a second Play with any of them
changed closes the game and starts it again, and one with the same data restarts the stage in the running game. The
level is a real Play copy in a temp folder and the Mod Loader's own start setup writes the kind files; only the game
process, its API and the save backup are faked.

  py -3 -I tools/modloader/test_play_twice.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
import types

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import behaviourmod, build_package, chapterpack, directplay, enemyproxy, gamepaths, kinds, library, procs  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
from modloader import modloader as ml  # noqa: E402
import server  # noqa: E402

FAILS = []
STAGE = "stage31_99"
ROOM = {"room": 2, "end": "clear", "camera": True, "bar": True, "doors": [{"x": 640, "y": 480, "name": "bossDoor"}],
        "bind": [{"x": 1300, "y": 500, "name": "zombi"}]}
ZONE = {"x": 256, "y": 192, "w": 512, "h": 384, "cue": "BGM_DLC01_05"}
LEVEL = {"id": chapterpack.EDITOR_TEST_ID, "uuid": "11111111-2222-4333-8444-555555555555", "name": "Twice",
         "needs_hodmods": ["collision-shapes"]}


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


class Proc:
    """The game process: ended once it is killed."""
    def __init__(self):
        self.code = None

    def poll(self):
        return self.code


tmp = tempfile.mkdtemp(prefix="play_twice_")
real = {(o, k): getattr(o, k) for o, k in (
    (ml, "HODMODS"), (ml, "config"), (ml, "marketplace"), (ml, "chapter_needs"), (ml, "_proxy_features"), (ml, "game_data_dir"),
    (ml, "remap_saves"), (ml, "write_fork_identity"), (ml, "titles_sync"),
    (server, "play_save_begin"), (server, "play_save_end"), (server, "stop_play_run"), (server, "play_mod_start"),
    (directplay, "replay"), (directplay.openhodapi, "start_with_tokens"), (enemyproxy, "sync"), (enemyproxy, "_game_running"),
    (enemyproxy, "_sync"), (enemyproxy, "fork_heap_lines"), (server, "play_shape_mods"),
    (procs, "kill_exe"), (procs, "find_pid"), (library, "PATHS"), (library, "CONTENT"), (gamepaths, "launch_command"))}
try:
    exe = os.path.join(tmp, "game", "harmonyrecomp.exe")
    market = os.path.join(tmp, "content")
    feat = os.path.join(tmp, "featdata")
    folder = os.path.join(market, "HoDEditor_31")
    for d in (os.path.dirname(exe), feat, os.path.join(folder, "000info"), os.path.join(folder, "data", "stage")):
        os.makedirs(d)
    with open(exe, "wb") as f:
        f.write(b"MZ fake exe importing rexruntime.dll")
    with open(os.path.join(os.path.dirname(exe), enemyproxy.FORK_STAMP), "w") as f:
        json.dump({"hodfork": 1, "mod_host_api": 2, "game_api": [1, 15], "features": [
            "direct-play", "behaviour", "level-scripts", "kinds", "kinds2", "kinds3", "kinds4", "gates", "boss", "labels", "boss-rooms", "boss-rules",
            "gimmick-tags", "enemy-paths", "music-zones", "stage-time", "wide-maps"]}, f)
    with open(os.path.join(folder, "000info", "package31.dat"), "wb") as f:
        f.write(b"\0" * 16)

    def stage_def(bgm):
        with open(os.path.join(folder, "data", "stage", "stage31_def.dat"), "wb") as fh:
            fh.write(StageDef(STAGE, STAGE, 31, 0, 0, 0, 0, 0, bgm, "BGM").serialize())
    stage_def("BGM")

    def level(**kw):
        """Play's built copy, as Play writes it before it starts or restarts the game."""
        with open(os.path.join(folder, "editor_project.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(LEVEL, **kw), fh)

    elef = {"id": "collision-shapes", "title": "Enhanced Level Editor Features", "patch": types.SimpleNamespace(
        m={"uuid": build_package.ELEF_UUID, "behaviour": {"kinds": kinds.legacy_block()}},
        uuid=build_package.ELEF_UUID),
        "check": {"plan": {"features": ["kinds"], "files": {}, "fork_stage_time": True}}}
    listed = [{"id": "collision-shapes", "title": elef["title"], "enabled": True, "version": "1"},
              {"id": "other", "title": "Other mod", "enabled": False, "version": "1"}]
    cfg = {"exe": exe, "content_root": market}
    saved = {}
    ml.HODMODS = types.SimpleNamespace(
        before_start=lambda c, running, saved=None: [elef], features=lambda act: {"kinds": "HOD_KINDS"}, list=lambda c: listed,
        start_redirects=None, hub_ready=lambda fid: False, feature_root=lambda: feat, write_feature_data=lambda *a, **k: feat,
        hub_settings=lambda a, ids: {}, hub_data=lambda a, ids: {}, hub_computed=lambda a, ids, inst=None: {},
        fork_has=lambda c, fid: False, saved=lambda: saved, after_start=lambda *a: None)
    ml.config = lambda: dict(cfg)
    ml.marketplace = lambda c: market
    ml.game_data_dir = lambda c: ""
    ml.chapter_needs = lambda *a, **k: ({}, set())
    ml._proxy_features = lambda c, feats, wanted, why: dict(feats)
    ml.remap_saves = lambda c, pk, rows: []
    ml.write_fork_identity = lambda *a: None
    ml.titles_sync = lambda c: []
    enemyproxy.sync = lambda *a, **k: {}
    enemyproxy._game_running = lambda e: False
    pending = []   # (what a sync next to the game would still change)
    enemyproxy._sync = lambda e, m, dry=False: ({}, list(pending))
    library.CONTENT = market
    starts, replays, game = [], [], {}

    def start_with_tokens(cmd, env=None, grants=(), start=None, **kw):
        """The game starts: it reads its kind files once, here."""
        game.update(proc=Proc(), read={})
        root = os.path.join(feat, "kinds")
        for n in os.listdir(root) if os.path.isdir(root) else []:
            with open(os.path.join(root, n), encoding="utf-8") as fh:
                game["read"][n] = fh.read()
        game["features"] = env.get("HOD_FEATURES") or ""
        game["scripts"] = {}
        for x in behaviourmod.listed(feat, env.get("HOD_BEHAVIOUR")):
            if x:
                with open(os.path.join(feat, "behaviour", x, "main.lua"), encoding="utf-8") as fh:
                    game["scripts"][x] = fh.read()
        starts.append(cmd)
        return game["proc"], {"read": "r", "control": "c"}

    def save_begin():   # (as the real one: the running game is closed first)
        if game.get("proc"):
            game["proc"].code = 0
        return {"id": "r"}, []
    directplay.openhodapi.start_with_tokens = start_with_tokens
    directplay.replay = lambda ch, chr_=None, diff=None, timeout=0: replays.append(ch) or "reload"
    directplay.forget()
    server.play_save_begin, server.play_save_end = save_begin, lambda *a, **k: None
    server.stop_play_run = lambda: None
    server.play_mod_start = lambda also_on=(): (dict(cfg), ml.start_setup(dict(cfg), check_needs=False))
    library.PATHS = dict(library.PATHS, exe=exe, layout="player")
    gamepaths.launch_command = lambda paths, keys=False: [exe]

    def play(also_on=()):
        """One press of Play -> ("start" or "replay", its warnings)."""
        n, r, warn = len(starts), len(replays), []
        server.play_direct(STAGE, "2", "normal", list(also_on), warn)
        for _ in range(100):
            if not server.PLAY_DIRECT.get("running"):
                break
            time.sleep(0.02)
        return ("start" if len(starts) > n else "") + ("replay" if len(replays) > r else ""), " ".join(warn)

    minutes = dict(custom_time_limit=True, time_limit_minutes=10)
    level(**minutes)
    got = play()
    check(got == ("start", ""), "the first Play starts the game: %r" % (got,))
    check(game["read"].get("stage_time.txt") == "stagetime 1\n%s 600\n" % STAGE, "and it read the level's time limit: %r" % game["read"])
    got = play()
    check(got == ("replay", ""), "Play again, nothing changed: the running game restarts the stage: %r" % (got,))
    level(name="Other tiles", **minutes)
    check(play() == ("replay", ""), "an edit the game reads with the stage's files: still a restart")

    for what, word, kw, want in (
            ("the time limit", "time limits", dict(minutes, time_limit_minutes=12), ("stage_time.txt", "%s 720\n" % STAGE)),
            ("a boss room added", "boss rooms", dict(minutes, boss_rooms=[ROOM]), ("boss_rooms.txt", "room %s 2 clear" % STAGE)),
            ("the boss room's number", "boss rooms", dict(minutes, boss_rooms=[dict(ROOM, room=3)]),
             ("boss_rooms.txt", "room %s 3 clear" % STAGE)),
            ("a music zone", "music zones", dict(minutes, music_zones=[ZONE]), ("music_zones.txt", "%s 256 192" % STAGE)),
            ("the music zone moved", "music zones", dict(minutes, music_zones=[dict(ZONE, x=0)]), ("music_zones.txt", "%s 0 192" % STAGE))):
        level(**kw)
        got = play()
        check(got[0] == "start" and word in got[1] and "started again" in got[1],
              "%s changed: closed and started again, and said: %r" % (what, got))
        check(want[1] in game["read"].get(want[0], ""), "%s changed: the game now has the new one: %r" % (what, game["read"].get(want[0])))
        check(play() == ("replay", ""), "%s changed: the Play after that restarts the stage" % what)
    level()
    check(play()[0] == "start" and not set(game["read"]) & {"stage_time.txt", "boss_rooms.txt", "music_zones.txt"},
          "all taken out: started again, none of their tables is left: %r" % sorted(game["read"]))

    level(level_script="x = 1\n")
    got = play()
    check(got[0] == "start" and "level scripts" in got[1] and list(game["scripts"].values()) == ["x = 1\n"],
          "a level script: started again with it: %r %r" % (got, game["scripts"]))
    check(play() == ("replay", ""), "the same level script: a restart")
    level(level_script="x = 2\n")
    check(play()[0] == "start" and list(game["scripts"].values()) == ["x = 2\n"], "an edited level script: started again with it")

    stage_def("BGM2")
    got = play()
    check(got[0] == "start" and "stage music" in got[1], "another stage music: started again: %r" % (got,))
    stage_def("BGM2")
    check(play() == ("replay", ""), "the stage definition written again, the same: a restart")

    real_data = ml.level_start_data

    def broken(*a):
        raise KeyError("x")
    ml.level_start_data = broken
    listed[0]["version"] = "2"
    check(play()[0] == "start", "the start's data can't be kept: Play starts the game anyway")
    ml.level_start_data = real_data
    check(play()[0] == "start" and play() == ("replay", ""), "and the next Play starts it again, the one after restarts the stage")

    got = play(["other"])
    check(got[0] == "start" and "game mods" in got[1], "a level that switches another game mod on: started again: %r" % (got,))
    check(play(["other"]) == ("replay", ""), "the same mods again: a restart")
    listed[1]["enabled"] = True
    check(play() == ("replay", ""), "that mod now on in the Mod Loader: the same mods, a restart")
    listed[1]["version"] = "2"
    check(play()[0] == "start", "a newer version of a mod: started again")

    def put(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)

    def cold(what, word):
        """One thing the game reads only at its start changed: Play starts it again, and the Play after restarts."""
        got = play()
        check(got[0] == "start" and word in got[1], "%s: started again, and said: %r" % (what, got))
        check(play() == ("replay", ""), "%s: the Play after that restarts the stage" % what)

    hm = os.path.join(os.path.dirname(exe), "hodmods")
    stage_dir, arc_dir = os.path.join(folder, "data", "stage"), os.path.join(folder, "data", "arc")
    live = [os.path.join(stage_dir, STAGE + x) for x in ("_set.dat", "_set_hard.dat", "_hit.hit2", "_far.dds")] + [
        os.path.join(stage_dir, "map31_99.dds")] + [os.path.join(arc_dir, STAGE + x) for x in ("_fg.arc", "_bg.arc", "_bg.tmap")]
    for x in live:
        put(x, b"1")
    cold("the stage's files there for the first time", "read at the start")
    for x in live:
        put(x, b"22")
        check(play() == ("replay", ""), "%s changed (tiles, enemies): a restart" % os.path.basename(x))
    put(os.path.join(stage_dir, STAGE + "_room_ids.json"), b"{}")
    check(play() == ("replay", ""), "a file only the tools read: a restart")
    put(os.path.join(folder, "data", "enemy", "enemy_300.dds"), b"art")
    cold("a custom enemy's art in the level's package", "read at the start")
    put(os.path.join(folder, "data", "enemy", "enemy_300.dds"), b"ART")
    cold("that art changed", "read at the start")
    os.remove(live[-1])
    cold("a stage file gone", "read at the start")
    put(os.path.join(hm, "modules.txt"), b"a")
    cold("the list of enemy modules", "enemies' modules")
    put(os.path.join(hm, "modules", "x.dll"), b"a")
    cold("an enemy module", "enemies' modules")
    put(os.path.join(hm, "game.log"), b"a")
    check(play() == ("replay", ""), "the game's own log next to it: a restart")
    put(os.path.join(market, "HoDMod_20", "data", "x.dat"), b"a")
    cold("another level installed", "other installed levels")
    os.makedirs(os.path.join(market, "HoDEditor_31.abc.old"))
    check(play() == ("replay", ""), "a swap's leftover folder: a restart")
    saved["collision-shapes"] = {"enabled": True, "options": {"a": 1}}
    cold("an option of a game mod", "mods' settings")
    modfile = os.path.join(tmp, "elef.hodmod")
    put(modfile, b"a")
    listed[0]["file"] = modfile
    cold("a game mod's file", "mods' settings")
    put(modfile, b"new text keys")
    cold("a game mod's file edited with the same version (its text keys)", "mods' settings")
    cfg["overlay_style"] = {"size": 2}
    cold("the Mod Loader's settings", "Loader's settings")
    pending.append("list")
    check(play()[0] == "start" and play()[0] == "start", "enemy modules that could not be put next to the game: never a restart")
    pending.clear()
    check(play()[0] == "start" and play() == ("replay", ""), "put there: started again, then a restart")

    # the heap sizes a start gives the game (its copy.txt lines, not written while it runs)
    enemyproxy.fork_heap_lines = lambda e, m, choice=None: {"object_heap_mib": 64}
    cold("more object memory", "memory size")
    enemyproxy.fork_heap_lines = real[(enemyproxy, "fork_heap_lines")]
    cold("the stock object memory again", "memory size")

    # the Mod Loader not set up for this game: no game mods, but the level's own files still count
    with_mods, cfg["exe"] = server.play_mod_start, ""
    server.play_mod_start = lambda also_on=(): None
    check(play()[0] == "start" and play() == ("replay", ""), "no Mod Loader settings: started again, then a restart")
    put(live[0], b"no loader")
    check(play() == ("replay", ""), "no Mod Loader settings, an enemy moved: a restart")
    stage_def("BGM3")
    cold("no Mod Loader settings, another stage music", "read at the start")
    put(os.path.join(market, "HoDMod_20", "data", "x.dat"), b"abc")
    cold("no Mod Loader settings, another level changed", "other installed levels")
    server.PLAY_STARTED["state"] = None
    check(play()[0] == "start" and play() == ("replay", ""), "no Mod Loader settings, the start's state not kept: started again")
    server.play_mod_start, cfg["exe"] = with_mods, exe
    check(play()[0] == "start" and play() == ("replay", ""), "set up now: started again with the mods, then a restart")

    # /api/export?replay=1: the copy goes in beside the running game, or the game is closed first
    killed, builds = [], []
    procs.kill_exe = lambda x, wait=0: killed.append(x) or game["proc"].__setattr__("code", 0)
    server.play_shape_mods = lambda stage: ([], [])

    def build(change=None, fail=None):
        def go():
            builds.append(bool(game["proc"].poll() is None))   # (whether the game runs while the copy goes in)
            if fail and builds[-1]:
                raise fail
            if change:
                change()
            return {"stage": STAGE, "n": len(builds)}
        killed.clear()
        builds.clear()
        return server.play_export(go)
    res = build(lambda: put(live[0], b"333"))
    check(builds == [True] and not killed and game["proc"].poll() is None, "an enemy moved: the copy goes in beside the running game")
    check(play() == ("replay", ""), "and Play restarts the stage")
    res = build(lambda: put(os.path.join(folder, "data", "enemy", "enemy_300.dds"), b"other"))
    check(builds == [True, False] and killed and res["n"] == 2, "a custom enemy's art: the game is closed and the copy made again")
    check(play() == ("start", ""), "and Play starts the game cold")
    res = build(fail=ValueError("the game is using HoDEditor_31"))
    check(builds == [True, False] and killed, "the game holds a file of the copy: closed, then the copy goes in")
    play()
    try:
        server.play_export(lambda: (_ for _ in ()).throw(ValueError("bad level")))
        said = ""
    except ValueError as e:
        said = str(e)
    check(said == "bad level", "a level that can't be built: its own words")
    play()
    directplay.SESSION["proc"] = Proc()
    res = build()
    check(killed and len(builds) == 1, "a game this Play did not start: closed before the copy goes in")
    play()

    # the folder swap with a file open the way OpenHoD's file system opens it (read, sharing read, write and delete)
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                    wintypes.DWORD, wintypes.HANDLE]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k32.CreateFileW(live[0], 0x80000000, 7, None, 3, 0x02000080, None)
        try:
            os.rename(folder, folder + ".held.old")
            held = False
        except PermissionError:
            held = True
        check(held and os.path.exists(live[0]), "a file of the copy held open: the swap fails and changes nothing")
        k32.CloseHandle(h)
        os.rename(folder, folder + ".held.old")
        check(not os.path.exists(folder), "let go: the folder can be swapped")
        os.rename(folder + ".held.old", folder)

    n = len(starts)
    level(collision_shapes="bad")
    real_tables = ml._kinds_tables

    def refuse(*a):
        raise chapterpack.PackError("the game was not started: bad shapes")
    ml._kinds_tables = refuse
    try:
        play()
        said = ""
    except ValueError as e:
        said = str(e)
    ml._kinds_tables = real_tables
    check(said == "bad shapes" and len(starts) == n and game["proc"].poll() is None,
          "level data a start would refuse: said, the running game stays: %r" % said)
    level(level_script="x = 2\n")
    directplay.SESSION["proc"] = Proc()
    check(play()[0] == "start", "a running game this Play did not start: started again")
finally:
    for (o, k), v in real.items():
        setattr(o, k, v)
    directplay.forget()
    shutil.rmtree(tmp, ignore_errors=True)

print("test_play_twice: %s" % ("FAIL %d" % len(FAILS) if FAILS else "all passed"))
sys.exit(1 if FAILS else 0)
