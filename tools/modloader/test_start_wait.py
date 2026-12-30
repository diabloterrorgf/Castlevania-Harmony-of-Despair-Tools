"""Start while a host library is being built (playerhost / cotmkit): the start waits and goes ahead when the build
ends (the proxy session's report, 2026-11-24: the note said "Start waits for it", the build ended, and the game never
started). Nothing here starts a game or takes the Mod Loader's lock file: the package sync, the launch and LOCK are
stand-ins.

  .venv/Scripts/python.exe -I tools/modloader/test_start_wait.py
"""
import json
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import chapterpack  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


BUILDING = "Nathan: its player module is being built on this PC (a few minutes, once per game version)"


class Stop(Exception):
    pass


def waiting():
    return ml._WAIT["token"] is not None


def main():
    saved = {k: getattr(ml, k) for k in ("config", "game_running", "_pkg_in_use", "_hodmod_packages_sync",
                                         "_pkg_snapshot", "check_installed", "launch_game", "LOCK", "WAIT_NOTE",
                                         "EDITOR_CHANGED")}
    real_launch, supported = ml.launch_game, ml.directplay.supported
    calls = []
    hit = threading.Event()

    anyways, plays = [], []

    def fake_launch(pressed=None, anyway=False, play=None):
        calls.append(pressed)
        anyways.append(anyway)
        plays.append(play)
        hit.set()
        return {}

    tmp = tempfile.mkdtemp(prefix="hod_start_wait_")
    note = lambda: os.path.isfile(ml.WAIT_NOTE)   # noqa: E731
    try:
        ml.WAIT_NOTE = os.path.join(tmp, "start_wait.json")   # (never the real loader_data's)
        ml.EDITOR_CHANGED = os.path.join(tmp, "editor_changed.json")
        ml.LOCK = threading.Lock()
        ml.config = lambda: {"exe": r"C:\nowhere\harmonyrecomp.exe", "content_root": r"C:\nowhere"}
        ml.game_running = lambda: False
        ml._pkg_in_use = lambda cfg: True
        ml._pkg_snapshot = lambda cfg: None
        fails = {"list": [BUILDING], "building": [BUILDING], "during": None}

        def sync(cfg, fl):
            fl.extend(fails["list"])
            ml._PKG_BUILDING.extend(fails["building"])
            if fails["during"]:
                fails["during"]()
            return []
        ml._hodmod_packages_sync = sync
        ml.check_installed = lambda cfg: (["stop here"], [])   # (past the wait: refused before anything starts)

        # 1. only a build running: Start waits, nothing raised, nothing started
        r = real_launch()
        check(r["state"] == "waiting" and "starts by itself" in r["msg"] and BUILDING in r["msg"],
              "Start during a build: the launch waits and says so (%s)" % r["state"])
        check(waiting(), "the waiting start is remembered")
        first_press = ml._WAIT["pressed"]
        with open(ml.WAIT_NOTE, encoding="utf-8") as f:
            check(json.load(f).get("pressed") == first_press, "the waiting start is written down (HoD Tools may close)")

        # 2. a real failure next to the build: refused as before, no waiting start left
        fails.update(list=[BUILDING, "Other: its package could not be installed (disk full)"])
        try:
            real_launch()
            check(False, "a real failure beside a build is refused")
        except chapterpack.PackError as e:
            check("disk full" in str(e), "a real failure beside a build is refused")
        check(not waiting(), "the refused press leaves no waiting start")
        check(not note(), "the refused press leaves no note")

        # 3. the build ends: the waiting start goes ahead once, with its press time
        fails.update(list=[BUILDING])
        real_launch()
        press = ml._WAIT["pressed"]
        ml.launch_game = fake_launch
        ml._start_after_build("done", "")
        ml._start_after_build("done", "")   # (two builds ending together: one start)
        hit.wait(5)
        time.sleep(0.2)
        check(calls == [press], "a build that ends starts the waiting game once, with the press's own time")
        check(not waiting(), "the wait is cleared")
        check(not note(), "the started wait's note is removed")
        check(anyways == [False], "a plain Start's wait: the start after it is plain too")
        # (B-loader-online-launch-elef-refusal: the online launch's "anyway" is kept for the start after the build)
        ml.launch_game = real_launch
        real_launch(anyway=True)
        ml.launch_game = fake_launch
        hit.clear()
        ml._start_after_build("done", "")
        hit.wait(5)
        time.sleep(0.2)
        check(anyways == [False, True] and len(calls) == 2, "an 'anyway' start that waits for a build keeps 'anyway'")
        # (B-ml-start-wait-drops-chapter: so is the chapter of a Start straight into one)
        chapter = {"chapter": 41, "character": 2, "difficulty": "hard"}
        ml.launch_game = real_launch
        ml.directplay.supported = lambda exe: True
        real_launch(play=dict(chapter))
        ml.directplay.supported = supported
        ml.launch_game = fake_launch
        hit.clear()
        ml._start_after_build("done", "")
        hit.wait(5)
        time.sleep(0.2)
        check(plays == [None, None, chapter] and len(calls) == 3, "a Start into a chapter that waits for a build starts into it")
        ml.launch_game = real_launch
        real_launch()
        ml.launch_game = fake_launch
        hit.clear()
        ml._start_after_build("done", "")
        hit.wait(5)
        time.sleep(0.2)
        check(plays[3:] == [None], "...and the next plain Start that waits opens the menus")
        del calls[1:], anyways[1:]

        # 4. a failed build ends the wait with its reason
        ml.launch_game = real_launch
        real_launch()
        ml.launch_game = fake_launch
        ml._start_after_build("failed", "the compiler stopped")
        time.sleep(0.2)
        check(ml.LAUNCH["state"] == "error" and "the compiler stopped" in ml.LAUNCH["msg"] and len(calls) == 1,
              "a failed build: no start, the reason shown")

        # 5. too old, or the game started meanwhile: nothing starts
        ml._wait_arm(time.time() - ml.START_WAIT_MAX - 1)
        ml._start_after_build("done", "")
        for _ in range(50):   # (its thread done before the next press)
            if not waiting():
                break
            time.sleep(0.02)
        time.sleep(0.05)
        check(ml.LAUNCH["state"] == "error" and "more than %d minutes" % (ml.START_WAIT_MAX // 60) in ml.LAUNCH["msg"],
              "a wait past the time limit is dropped and says so")
        ml._wait_arm()
        ml.game_running = lambda: True
        ml._start_after_build("done", "")
        time.sleep(0.3)
        check(len(calls) == 1 and not waiting(), "a stale wait or a running game starts nothing")
        ml.game_running = lambda: False

        # 6. a change in the Mod Loader (Game mods' Install, Settings, ...) cancels the wait; a look does not
        class FakeHandler:
            def body(self, *a):
                raise Stop()
        for path, cancels in (("/api/hodmods/apply", True), ("/api/setup/save", True), ("/api/install", True),
                              ("/api/launch/cancel", True), ("/api/launch/stop", True),
                              ("/api/hodmods/check", False), ("/api/list/current", False)):
            ml._wait_arm()
            try:
                ml.Handler.route(FakeHandler(), path, {})
            except Exception:  # noqa: BLE001  (the route itself is not what is tested)
                pass
            check(waiting() != cancels, "%s %s a waiting start" % (path, "cancels" if cancels else "keeps"))
            if cancels:   # (the page's own call-off says so; another change's own result is what the page shows)
                told = "called off" in ml.LAUNCH["msg"]
                check(ml.LAUNCH["state"] == "idle" and told == (path in ("/api/launch/cancel", "/api/launch/stop")),
                      "%s: the waiting message is %s" % (path, "replaced by 'called off'" if told else "cleared quietly"))
        ml._wait_arm()
        ml._wait_note(1.0)
        try:
            ml.Handler.route(FakeHandler(), "/api/launch/cancel", {})
        except Stop:   # (past the call-off)
            pass
        check(not note(), "a called-off wait's note is removed")
        ml._wait_cancel()

        # 7. a build that ends during Start's own sync is not lost: its start runs once the request lets go of LOCK
        hit.clear()
        n = len(calls)
        fails["during"] = lambda: ml._start_after_build("done", "")
        ml.launch_game = fake_launch
        with ml.LOCK:   # (as do_POST holds it around /api/launch)
            r = real_launch()
        fails["during"] = None
        hit.wait(5)
        time.sleep(0.1)
        check(r["state"] == "waiting" and len(calls) == n + 1, "a build ending during Start's sync still starts it")

        # 8. ...and when the same press was refused, that build starts nothing
        hit.clear()
        n = len(calls)
        fails.update(list=[BUILDING, "Other: broken"], during=lambda: ml._start_after_build("done", ""))
        with ml.LOCK:
            try:
                real_launch()
            except chapterpack.PackError:
                pass
        fails["during"] = None
        time.sleep(0.3)
        check(len(calls) == n and not waiting(), "a refused press: the build that ended during it starts nothing")

        # 9. the start after the build tells its own refusal
        def bad_launch(pressed=None, anyway=False, play=None):
            hit.set()
            raise chapterpack.PackError("the game was not started: something else")
        hit.clear()
        ml.launch_game = bad_launch
        ml._wait_arm()
        ml._start_after_build("done", "")
        hit.wait(5)
        time.sleep(0.1)
        check(ml.LAUNCH["state"] == "error" and "something else" in ml.LAUNCH["msg"],
              "the start after the build tells its own refusal")
        check(first_press > 0, "press times are recorded")

        # 10. a build that FAILS during Start's own sync: its reason replaces the "waiting" Start returned
        fails.update(list=[BUILDING], during=lambda: ml._start_after_build("failed", "out of disk"))
        ml.launch_game = fake_launch
        n = len(calls)
        with ml.LOCK:
            r = real_launch()
        fails["during"] = None
        time.sleep(0.3)
        check(r["state"] == "waiting" and ml.LAUNCH["state"] == "error" and "out of disk" in ml.LAUNCH["msg"] and
              len(calls) == n and not waiting(), "a build failing during Start's sync: its reason shown after")

        # 11. a dropped wait says why (the game started another way)
        ml._wait_arm()
        ml.game_running = lambda: True
        ml._start_after_build("done", "")
        time.sleep(0.3)
        ml.game_running = lambda: False
        check(ml.LAUNCH["state"] == "error" and "another way" in ml.LAUNCH["msg"], "a dropped wait says why")
        check(not note(), "a dropped wait leaves no note")

        # 12. HoD Tools closed while Start waited (its note left): the next open says the start was dropped, once
        ml._wait_cancel()
        ml._launch_set(state="idle", msg="", missing=[], found=[])
        check(not ml.wait_left_over() and ml.LAUNCH["msg"] == "", "an open with no note left says nothing")
        ml._wait_note(time.time() - 60)
        n = len(calls)
        check(ml.wait_left_over(), "an open with a note left finds the dropped start")
        check(ml.LAUNCH["state"] == "idle" and "HoD Tools closed" in ml.LAUNCH["msg"] and "press Start again" in
              ml.LAUNCH["msg"] and not waiting() and len(calls) == n,
              "...and says so on the page, starting nothing and waiting for nothing (%s)" % ml.LAUNCH["msg"])
        check(not note() and not ml.wait_left_over(), "...once: the note is removed")
        with open(ml.WAIT_NOTE, "w", encoding="utf-8") as f:
            f.write("{broken")
        check(ml.wait_left_over() and not note() and "HoD Tools closed" in ml.LAUNCH["msg"],
              "a broken note is still told and removed")

        # 13. a change in the Level Editor (its own process: the stamp file) drops a start pressed before it, not one
        # pressed after it
        check(ml._editor_change_since(0) == "", "no editor stamp: nothing changed")
        n = len(calls)
        ml.launch_game = fake_launch
        ml._wait_arm(time.time() - 5)
        ml.note_editor_change("a level was installed")
        ml._start_after_build("done", "")
        time.sleep(0.3)
        check(len(calls) == n and not waiting() and ml.LAUNCH["state"] == "error" and
              "a level was installed in the Level Editor" in ml.LAUNCH["msg"] and "press Start again" in ml.LAUNCH["msg"],
              "an editor change after the press drops the waiting start and says so (%s)" % ml.LAUNCH["msg"])
        check(not note(), "...and leaves no note")
        hit.clear()
        time.sleep(0.05)   # (a press after the stamp)
        ml._wait_arm()
        ml._start_after_build("done", "")
        hit.wait(5)
        time.sleep(0.1)
        check(len(calls) == n + 1, "an editor change before the press: the waiting start goes ahead")
        with open(ml.EDITOR_CHANGED, "w", encoding="utf-8") as f:
            f.write("{broken")
        check(ml._editor_change_since(0) == "", "a broken stamp drops nothing")
        os.remove(ml.EDITOR_CHANGED)
    finally:   # (no waiting start left, and its threads done, before the real launch and LOCK come back)
        ml._wait_cancel()
        ml.directplay.supported = supported
        time.sleep(0.3)
        for k, v in saved.items():
            setattr(ml, k, v)
        for leftover in ("start_wait.json", "editor_changed.json", "editor_changed.json.tmp"):
            if os.path.isfile(os.path.join(tmp, leftover)):
                os.remove(os.path.join(tmp, leftover))
        os.rmdir(tmp)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
