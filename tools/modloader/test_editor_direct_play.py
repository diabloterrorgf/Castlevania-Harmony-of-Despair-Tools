"""Offline test of the Level Editor's Play on an OpenHoD build with direct play (server.play_direct, T-le-direct-play) and
the Mod Loader's Start into a chapter (modloader.launch_game(play=...)): the game start, the save backup and the API are
all faked, nothing is started.

  py -3 -I tools/modloader/test_editor_direct_play.py
"""
import os
import sys
import threading
import time
import types

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import directplay, library, gamepaths, procs  # noqa: E402
import server  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


class FakeML:
    class HODMODS:
        @staticmethod
        def after_start(*a):
            FakeML.after = a

    @staticmethod
    def start_env(env):
        return dict(env, HOD_X="1")


calls = {"start": [], "replay": [], "save": 0}
state = {"running": False}
real = {k: getattr(server, k) for k in ("mod_loader", "play_save_begin", "play_save_end", "play_mod_start", "stop_play_run",
                                        "play_changes", "_play_start_record")}
real_dp = {k: getattr(directplay, k) for k in ("start", "running", "replay")}
real_lib, real_gp = library.PATHS, gamepaths.launch_command
try:
    server.mod_loader = lambda: FakeML
    server.play_save_begin = lambda: (calls.__setitem__("save", calls["save"] + 1) or {"id": "r1"}, ["a note"])
    server.play_save_end = lambda *a, **k: None
    server.stop_play_run = lambda: None
    server.play_changes = lambda also_on, stage: []   # (what a running game must be started again for: test_play_twice.py)
    server._play_start_record = lambda mod_start, also_on, stage: {}
    server.play_mod_start = lambda also_on=(): (
        {"exe": "x"}, {"env": {"HOD_REDIRECTS": "r"}, "act": [{"id": "m"}], "off": [], "also_failed": ""})
    library.PATHS = dict(real_lib, exe=os.path.join(os.environ.get("TEMP", "."), "harmonyrecomp.exe"), layout="player")
    gamepaths.launch_command = lambda paths, keys=False: [library.PATHS["exe"]]
    directplay.start = lambda cmd, env, ch, chr_, diff, **kw: calls["start"].append((list(cmd), env, ch, chr_, diff)) or object()
    directplay.running = lambda: state["running"]
    directplay.replay = lambda ch, chr_, diff, timeout=0: calls["replay"].append((ch, chr_, diff)) or "reload"

    warn = []
    server.PLAY_DIRECT.clear()
    server.play_direct("stage31_99", "2", "hard", (), warn)
    check(len(calls["start"]) == 1 and calls["start"][0][2:] == ("stage31_99", "2", "hard"), "no game: a cold start with the stage, character, difficulty")
    check(calls["start"][0][1].get("HOD_X") == "1" and calls["start"][0][1].get("HOD_REDIRECTS") == "r", "the game mods' start variables are in its environment")
    check(calls["save"] == 1 and "a note" in warn, "the save is backed up first and its notes said")
    check(FakeML.after[1] == [{"id": "m"}], "the loader follows the game's mods")
    check(server.PLAY_DIRECT.get("code") == 0 and not server.PLAY_DIRECT.get("running"), "status: started, not running")

    state["running"] = True
    server.play_direct("stage31_99", "2", "hard", (), warn)
    for _ in range(50):
        if not server.PLAY_DIRECT.get("running"):
            break
        time.sleep(0.05)
    check(len(calls["start"]) == 1 and calls["replay"] == [("stage31_99", "2", "hard")], "a running game: replay, no second start")
    check(calls["save"] == 1, "a re-Play takes no second save backup")
    check(server.PLAY_DIRECT.get("code") == 0 and "re-read" in server.PLAY_DIRECT.get("last", ""), "status says the stage was re-read")

    def refuse(*a, **k):
        raise directplay.PlayError("not in a stage")
    directplay.replay = refuse
    server.play_direct("stage31_99", "2", "hard", (), warn)
    for _ in range(50):
        if not server.PLAY_DIRECT.get("running"):
            break
        time.sleep(0.05)
    check(len(calls["start"]) == 2 and calls["start"][1][2:] == ("stage31_99", "2", "hard") and calls["save"] == 2,
          "a game that won't restart the stage: closed (with the save backup) and started cold by itself")
    check(server.PLAY_DIRECT.get("code") == 0 and "closed first" in server.PLAY_DIRECT["last"], "and the status says so")
    server.play_save_begin = lambda: (_ for _ in ()).throw(ValueError("it did not close"))
    server.play_direct("stage31_99", "2", "hard", (), warn)
    for _ in range(50):
        if not server.PLAY_DIRECT.get("running"):
            break
        time.sleep(0.05)
    check(server.PLAY_DIRECT.get("code") == 1 and "not in a stage" in server.PLAY_DIRECT["last"]
          and "did not close" in server.PLAY_DIRECT["last"], "and when that fails too, both reasons are said")

    # a game closed while the stage restarts stays closed; a crashed one is started again
    server.play_save_begin = lambda: ({"id": "r1"}, [])
    directplay.running = lambda: directplay.SESSION.get("proc") is not None and directplay.SESSION["proc"].poll() is None

    def ends(code, stop=False, late=0.0):
        """A re-Play whose game ends with this code (stop: by /api/game/stop) -> (cold starts it made, the status)."""
        n, go = len(calls["start"]), threading.Event()
        proc = types.SimpleNamespace(code=None)
        proc.poll = lambda: proc.code
        directplay.SESSION["proc"] = proc

        def lost(*a, **k):
            go.wait(5)
            raise directplay.PlayError("the game closed the API pipe")
        directplay.replay = lost
        server.play_direct("stage31_99", "2", "hard", (), [])
        if stop:
            server.play_stop_game()
        if not late:
            proc.code = code
        st = dict(server.PLAY_DIRECT)
        go.set()
        time.sleep(late)   # (its pipe is gone already, its process ends only now)
        proc.code = code
        for t in threading.enumerate():
            if t is not threading.current_thread() and t.daemon:
                t.join(2)
        return len(calls["start"]) - n, dict(server.PLAY_DIRECT), st
    real_kill = procs.kill_exe
    procs.kill_exe = lambda x, wait=0: None
    try:
        got = ends(0)
        check(got[0] == 0 and got[1]["code"] == 1 and not got[1]["running"] and "press Play again" in got[1]["last"],
              "the player closes the game while the stage restarts: it stays closed, and that is said: %r" % (got,))
        got = ends(0, late=0.5)
        check(got[0] == 0 and "press Play again" in got[1]["last"], "the same when its process ends after its pipe: %r" % (got,))
        got = ends(0xC0000005)
        check(got[0] == 1, "the game crashes while the stage restarts: started cold: %r" % (got,))
        got = ends(1, stop=True)
        check(got[0] == 0 and not got[2]["running"] and not got[1]["running"],
              "the game stopped from here (or for a newer Play) while the stage restarts: not started again: %r" % (got,))
    finally:
        procs.kill_exe = real_kill

    # the Mod Loader's Start into a chapter: refused before anything starts
    from modloader import modloader as ml
    from hodlib import chapterpack
    real_cfg, real_sup, real_run = ml.config, directplay.supported, ml.game_running
    ml.config = lambda: {"exe": "C:/none/harmonyrecomp.exe", "content_root": "C:/none"}
    try:
        directplay.supported = lambda exe: False
        try:
            ml.launch_game(play={"chapter": 1})
            check(False, "another build: Start into a chapter is refused")
        except chapterpack.PackError as e:
            check("OpenHoD build with direct play" in str(e), "another build: Start into a chapter is refused")
        directplay.supported = lambda exe: True
        ml.game_running = lambda: True
        try:
            ml.launch_game(play={"chapter": 1})
            check(False, "a running game: refused")
        except chapterpack.PackError as e:
            check("close it" in str(e), "a running game: refused, says to close it")
        ml.game_running = lambda: False
        try:
            ml.launch_game(play={"chapter": 1, "difficulty": "easy"})
            check(False, "a bad difficulty is refused before any start")
        except ValueError:
            check(True, "a bad difficulty is refused before any start")
    finally:
        ml.config, directplay.supported, ml.game_running = real_cfg, real_sup, real_run
finally:
    for k, v in real.items():
        setattr(server, k, v)
    for k, v in real_dp.items():
        setattr(directplay, k, v)
    library.PATHS, gamepaths.launch_command = real_lib, real_gp

print("test_editor_direct_play: %s" % ("FAIL %d" % len(FAILS) if FAILS else "all passed"))
sys.exit(1 if FAILS else 0)
