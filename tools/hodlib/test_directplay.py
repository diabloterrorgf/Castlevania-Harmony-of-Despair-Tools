"""Tests for directplay.py (T-le-direct-play), offline: launch options, the cold start's session, and the re-Play
(stage.reload / stage.play + play_done) against a fake API client. No game is started."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import directplay as dp  # noqa: E402
from hodlib import openhodapi as oa  # noqa: E402

FAILS = []


def ok(what, cond):
    if not cond:
        FAILS.append(what)
        print("FAIL " + what)


# --- launch options
ok("args: chapter only", dp.play_args(32) == ["--play.chapter=32"])
ok("args: all three", dp.play_args("stage31_99", 2, "hard") == ["--play.chapter=stage31_99", "--play.character=2",
                                                               "--play.difficulty=hard"])
try:
    dp.play_args(5, 0)
    ok("args: character 0 is refused (ids count from 1)", False)
except ValueError:
    ok("args: character 0 is refused (ids count from 1)", True)
for bad in ((None,), ("",), (3, None, "easy")):
    try:
        dp.play_args(*bad)
        ok("args refuse %r" % (bad,), False)
    except ValueError:
        pass


# --- the build check (the stamp)
ok("stamp: direct-play feature", dp.stamp_supports({"features": ["direct-play"]}))
ok("stamp: game-api with API 2", dp.stamp_supports({"features": ["game-api"], "game_api": [1, 2]}))
ok("stamp: game-api with a later API", dp.stamp_supports({"features": ["x", "game-api"], "game_api": [2, 3]}))
ok("stamp: an API 1 build is refused", not dp.stamp_supports({"features": ["game-api"], "game_api": [1, 1]}))
ok("stamp: game-api without game_api is refused", not dp.stamp_supports({"features": ["game-api"]}))
ok("stamp: API 2 without the game-api feature is refused", not dp.stamp_supports({"features": [], "game_api": [1, 2]}))
ok("stamp: junk game_api is refused", not dp.stamp_supports({"features": ["game-api"], "game_api": "2"})
   and not dp.stamp_supports({"features": ["game-api"], "game_api": [1, True]}) and not dp.stamp_supports({}))
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as td:
    exe = os.path.join(td, "harmonyrecomp.exe")
    open(exe, "w").close()
    ok("supported: no stamp, not a fork", not dp.supported(exe))
    import json  # noqa: E402
    for api, want in (([1, 1], False), ([1, 2], True)):
        with open(os.path.join(td, "openhod.json"), "w") as f:
            json.dump({"features": ["game-api"], "game_api": api}, f)
        ok("supported: a stamp file with game_api %s" % api, dp.supported(exe) is want)


# --- the re-Play
class FakeProc:
    def __init__(self, alive=True):
        self.alive = alive

    def poll(self):
        return None if self.alive else 0


class FakeClient:
    """Answers stage.* with {queued, play: n} and queues a play_done per script entry."""

    def __init__(self, script):
        self.script, self.calls, self.events, self.n, self.closed = list(script), [], [], 0, False

    def subscribe(self, names, filter=None):
        return 7

    def unsubscribe(self, sid):
        return True

    def call(self, name, args=None, timeout=None):
        self.calls.append((name, args))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        self.n += 1
        self.events.append({"event": "play_done", "data": dict(step, play=self.n)})
        return {"queued": True, "play": self.n}

    def next_event(self, timeout=None):
        return self.events.pop(0) if self.events else None

    def close(self):
        self.closed = True


def session(play=("stage31_99", "2", "hard"), alive=True):
    dp.SESSION.clear()
    dp.SESSION.update(proc=FakeProc(alive), instance=1, launch_id="x", tokens={"control": "t"},
                      play=dp.play_key(*play))


def run(script, *req, **kw):
    fc = FakeClient(script)
    dp._connect = lambda timeout=10.0: fc
    try:
        return dp.replay(*req, **kw), fc
    except dp.PlayError as e:
        return e, fc


session()
how, fc = run([{"ok": True}], "stage31_99", 2, "hard")
ok("same request: the chapter by its name all the same (the game may have gone on to another)", how == "reload" and fc.calls == [
    ("stage.play", {"chapter": "stage31_99", "character": 2, "difficulty": "hard"})] and fc.closed)

session()
how, fc = run([{"ok": True}], "stage31_99", 3, "hard")
ok("another character: stage.play with the request", how == "play" and fc.calls == [
    ("stage.play", {"chapter": "stage31_99", "character": 3, "difficulty": "hard"})])
how, fc = run([{"ok": True}], "stage31_99", 3, "hard")
ok("the session remembers the last play: the next same one reloads", how == "reload")

session()
fc = FakeClient([{"ok": True}])
ok("no chapter named (the CLI): stage.reload", dp.replay_on(fc, None) == "reload" and fc.calls == [("stage.reload", {})])

session()
how, fc = run([{"error": "chapter not in the stage list"}], "stage31_99", 2, "hard")
ok("refused: a PlayError with the game's words, and no other stage is started", isinstance(how, dp.PlayError)
   and "chapter not in the stage list" in str(how) and len(fc.calls) == 1)
session()
how, fc = run([oa.ApiError("permission", need="control")], "stage31_99", 2, "hard")
ok("not allowed: a PlayError naming it", isinstance(how, dp.PlayError) and "stage.play: permission" in str(how))

session(alive=False)
how, fc = run([], "stage31_99", 2, "hard")
ok("a game that is gone: PlayError, nothing called", isinstance(how, dp.PlayError) and fc.calls == [])
ok("running() follows the process", not dp.running())

session()
fc = FakeClient([{"ok": True}])
fc.events.append({"event": "play_done", "data": {"play": 99, "ok": False}})   # (an earlier request's end)
dp._connect = lambda timeout=10.0: fc
ok("an earlier request's play_done is skipped", dp.replay("stage31_99", 2, "hard") == "reload")

session()
fc = FakeClient([{"ok": True}])
fc.events.clear()
fc.next_event = lambda timeout=None: None   # (no play_done ever)
dp._connect = lambda timeout=10.0: fc
t = [0.0]
try:
    dp.replay("stage31_99", 2, "hard", timeout=0.2)
    ok("no play_done: a timeout PlayError", False)
except dp.PlayError as e:
    ok("no play_done: a timeout PlayError", "did not finish" in str(e))

session()
fc = FakeClient([{"ok": True}])
fc.next_event = lambda timeout=None: setattr(fc, "closed", True)   # (the pipe closed: no spin until the timeout)
dp._connect = lambda timeout=10.0: fc
t0 = __import__("time").time()
try:
    dp.replay("stage31_99", 2, "hard", timeout=30)
    ok("a closed pipe: PlayError at once", False)
except dp.PlayError as e:
    ok("a closed pipe: PlayError at once", "closed" in str(e) and __import__("time").time() - t0 < 5)

dp.forget()
ok("forget empties the session", not dp.SESSION and not dp.running())

print("test_directplay: %s" % ("FAIL %d" % len(FAILS) if FAILS else "all passed"))
sys.exit(1 if FAILS else 0)
