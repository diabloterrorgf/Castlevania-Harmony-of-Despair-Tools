"""Offline test: the Mod Loader's OpenHoD game API route (T-modloader-openhod-api). A build whose stamp serves game API 6
is started with read and control tokens (directplay.start with no chapter) and read only through the game API: the
start check (stage.list, game.scene), the mods' status (mods.loaded) and live settings (settings.set). Nothing opens
the game's process: dev_unlock_lib and hodmod.Proc are stand-ins that fail the test when
called. No game is started; the "game" is a temp folder with a stamp, and the API client is a fake.

  .venv/Scripts/python.exe -I tools/modloader/test_openhod_api_route.py
"""
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import directplay, hodmod, openhodapi  # noqa: E402
from modloader import gamesettings, hodmods  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def game(tmp, name, api):
    """A fake OpenHoD game folder: harmonyrecomp.exe (empty) + openhod.json with game_api [1, api] (None: no API)."""
    d = os.path.join(tmp, name)
    os.makedirs(d)
    exe = os.path.join(d, "harmonyrecomp.exe")
    open(exe, "wb").close()
    stamp = {"name": "OpenHoD", "features": ["direct-play", "game-api"]}
    if api is not None:
        stamp["game_api"] = [1, api]
    with open(os.path.join(d, "openhod.json"), "w", encoding="utf-8") as f:
        json.dump(stamp, f)
    return exe


class FakeProc:
    def __init__(self, pid=4242):
        self.pid, self.code = pid, None

    def poll(self):
        return self.code


class FakeClient:
    """A stand-in API client: answers[name] is a value, an ApiError to raise, or a function of args."""

    def __init__(self, answers, calls):
        self.answers, self.calls, self.closed = answers, calls, False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def close(self):
        self.closed = True

    def call(self, name, args=None, timeout=None):
        self.calls.append((name, args))
        a = self.answers.get(name)
        if isinstance(a, Exception):
            raise a
        return a(args) if callable(a) else a


def never(what):
    def f(*a, **k):
        FAILS.append("opened the game's process: " + what)
        raise AssertionError("opened the game's process: " + what)
    return f


def test_stamp(tmp):
    exe6, exe5, exe0 = game(tmp, "g6", 6), game(tmp, "g5", 5), game(tmp, "g0", None)
    check(directplay.stamp_api({"game_api": [1, 6]}) == 6, "stamp_api reads the newest API")
    check(directplay.stamp_api({"game_api": [1, True]}) == 0 and directplay.stamp_api(None) == 0
          and directplay.stamp_api({"game_api": [6]}) == 0, "stamp_api: a bad or missing value is 0")
    check(directplay.api_route(exe6), "API 6 build: the API route")
    check(not directplay.api_route(exe5), "API 5 build: the old way")
    check(not directplay.api_route(exe0), "no game_api: the old way")
    keep = os.path.join(tmp, "g6k")
    exek = game(tmp, "g6k", 6)
    os.makedirs(os.path.join(keep, "hodmods"))
    from hodlib import enemyproxy
    open(os.path.join(keep, "hodmods", enemyproxy.FORK_PROXY_KEEP), "w").close()
    check(not directplay.api_route(exek), "API 6 build with the HoD proxy on it for a proxy test: the old way")
    plain = os.path.join(tmp, "plain")
    os.makedirs(plain)
    open(os.path.join(plain, "harmonyrecomp.exe"), "wb").close()
    check(not directplay.api_route(os.path.join(plain, "harmonyrecomp.exe")) and not directplay.api_route(None),
          "not a fork (or no exe): the old way")
    return exe6


def test_start_no_chapter():
    seen = {}

    def fake_tokens(full, env=None, grants=(), start=None, **kw):
        seen.update(full=list(full), env=dict(env), grants=grants)
        return FakeProc(), {"read": "r" * 8, "control": "c" * 8}
    saved = openhodapi.start_with_tokens
    openhodapi.start_with_tokens = fake_tokens
    try:
        env = {"PATH": "x"}
        proc = directplay.start(["harmonyrecomp.exe", "--a"], env, None, start_fn=lambda *a, **k: None)
        check(seen["full"] == ["harmonyrecomp.exe", "--a"], "start(chapter=None): no --play.* arguments")
        check(env.get("HOD_LAUNCH_ID") and seen["env"].get("HOD_LAUNCH_ID") == env["HOD_LAUNCH_ID"],
              "start writes the launch id it made back into the caller's env (same id in the game)")
        check(directplay.SESSION.get("play") is None and directplay.SESSION.get("proc") is proc,
              "the session holds the game, with no stage played")
        check(directplay.owns(proc.pid) and not directplay.owns(proc.pid + 1), "owns(pid): only the game started here")
        check(directplay.running(), "running() while the game runs")
        env2 = {"HOD_LAUNCH_ID": "abc"}
        directplay.start(["g.exe"], env2, "3", start_fn=None)
        check("--play.chapter" in " ".join(seen["full"]) or any(a.startswith("--play") for a in seen["full"]),
              "start with a chapter still passes --play.*")
        check(env2["HOD_LAUNCH_ID"] == "abc" and seen["env"]["HOD_LAUNCH_ID"] == "abc", "a given launch id is kept")
        directplay.SESSION["proc"].code = 0
        check(not directplay.owns(directplay.SESSION["proc"].pid), "owns() is false once the game ended")
        try:
            directplay.client("read")
            check(False, "client() on an ended game raises")
        except ConnectionError:
            check(True, "client() on an ended game raises ConnectionError")
    finally:
        openhodapi.start_with_tokens = saved
        directplay.forget()


def with_session(answers, calls, pid=4242):
    """A game 'started here' (SESSION) whose client() is a FakeClient."""
    proc = FakeProc(pid)
    directplay.SESSION.clear()
    directplay.SESSION.update(proc=proc, instance=1, launch_id="L", tokens={"read": "r", "control": "c"}, play=None)
    levels = []

    def fake_client(level="read", timeout=10.0, name=""):
        levels.append(level)
        return FakeClient(answers, calls)
    directplay.client = fake_client
    return proc, levels


def test_readers():
    calls = []
    real_client = directplay.client
    try:
        _, levels = with_session({"stage.list": [{"chapter": 1, "stage": "stage_01"}, {"chapter": "x", "stage": "s"},
                                                 {"chapter": 2}, {"chapter": 40, "stage": "MyStage"}],
                                  "game.scene": {"presence": 2}}, calls)
        is_running, entries, screen, close = ml._api_readers()
        check(is_running(), "_api_readers: running() is directplay.running")
        check(entries() == [(1, "stage_01"), (40, "MyStage")], "_api_readers: stage.list entries (bad ones left out)")
        check(screen() == 2, "_api_readers: game.scene presence")
        check(set(levels) == {"read"}, "_api_readers use the read token only")
        check(len(levels) == 1, "_api_readers keep one client open across reads")
        close()
        calls.clear()
        with_session({"stage.list": openhodapi.ApiError("unavailable"), "game.scene": {}}, calls)
        _, entries, screen, close = ml._api_readers()
        check(entries() == [] and screen() is None, "_api_readers: a refused read is no entries / no screen")
        close()
    finally:
        directplay.client = real_client
        directplay.forget()


def test_watch_launch(tmp, exe6):
    import dev_unlock_lib
    saved = {k: getattr(dev_unlock_lib, k) for k in ("find_pid", "stage_list", "open_process") if hasattr(dev_unlock_lib, k)}
    saved_ml = {k: getattr(ml, k) for k in ("_watch_loop", "_lobby_screen")}
    real_client = directplay.client
    got = {}
    try:
        for k in saved:
            setattr(dev_unlock_lib, k, never("dev_unlock_lib." + k))
        ml._lobby_screen = never("_lobby_screen")

        def fake_loop(*a):
            got["readers"] = a[-4:-1]   # (the last one says whether the game has ended)
            return {"state": "ok"}
        ml._watch_loop = fake_loop
        cr = os.path.join(tmp, "content")
        os.makedirs(cr, exist_ok=True)
        cfg = {"exe": exe6, "content_root": cr}
        directplay.forget()
        r = ml._watch_launch(cfg, [], limit=1, every=0.01)
        check("readers" not in got and "not checked" in (ml.LAUNCH.get("msg") or ""),
              "_watch_launch: an API-6 game not started here is not read (chapters not checked)")
        with_session({"stage.list": [], "game.scene": {"presence": 0}}, [])
        r = ml._watch_launch(cfg, [], limit=1, every=0.01)
        check(r == {"state": "ok"} and "readers" in got, "_watch_launch: a game started here is read through the API")
        rd = got["readers"]
        check(rd[1]() == [] and rd[2]() == 0, "the watch loop's readers are the API ones")
    finally:
        for k, v in saved.items():
            setattr(dev_unlock_lib, k, v)
        for k, v in saved_ml.items():
            setattr(ml, k, v)
        directplay.client = real_client
        directplay.forget()


def test_attach(tmp, exe6):
    saved_proc = hodmod.Proc
    real_client = directplay.client
    hodmod.Proc = never("hodmod.Proc")
    try:
        entries = [("feat", {"features": ["beh-x"]}), ("files", {"features": [], "files": ["a"]}),
                   ("miss", {"features": ["beh-y"]}), ("mem", {"early": [1]})]
        proc, _ = with_session({"mods.loaded": {"state": "loaded", "features": ["beh-x"]}}, [])
        sess = hodmod.Session(None, entries)
        mods = hodmods.Mods.__new__(hodmods.Mods)
        proc.code = 0   # (the game has closed by the time the end is watched: the attach returns)

        real_owns = directplay.owns
        state = {"n": 0}

        def owns(pid):   # (owned at the start, gone at the end)
            state["n"] += 1
            return state["n"] == 1
        directplay.owns = owns
        try:
            mods._attach_api(sess, proc.pid, exe6, tries=3, every=0.0)
        finally:
            directplay.owns = real_owns
        st = sess.status()
        check(st["feat"]["state"] == "ended" and "ended" in st["feat"]["state"], "a feature the game took: applied, then ended")
        check(st["miss"]["state"] == "failed" and "beh-y" in st["miss"]["msg"], "a feature the game did not take: failed")
        check(st["mem"]["state"] == "failed" and "memory" in st["mem"]["msg"], "a memory-writing mod: failed")
        check(st["files"]["state"] == "ended", "a files-only mod: in place, then ended")

        # script mods and engine kinds are named by variables of their own, never in HOD_FEATURES (inputs.cpp): taken by
        # the answer's vars / feature_data (B-modloader-openhod-script-mods-failed; GTC 18, oh_play MA1 and MA4)
        def states(answer, rows, left=None):
            proc, _ = with_session({"mods.loaded": answer}, [])
            ses, said = hodmod.Session(None, rows), {}
            real = ses._set
            ses._set = lambda mid, **kw: (said.setdefault(mid, []).append((kw.get("state"), kw.get("msg") or "")), real(mid, **kw))
            mods.bh_start = left
            left_owns = iter([True])
            directplay.owns = lambda pid: next(left_owns, False)
            try:
                mods._attach_api(ses, proc.pid, exe6, tries=1, every=0.0)
            finally:
                directplay.owns = real_owns
            return said
        took = {"state": "inputs", "features": ["gimmick-tags"], "feature_data": "C:/x/features",
                "vars": ["HOD_FEATURES", "HOD_FEATURE_DATA", "HOD_BEHAVIOUR"]}
        rows = [("script", {"features": ["behaviour"]}), ("both", {"features": ["behaviour", "kinds"]}),
                ("hub", {"features": ["card-icon"]})]
        got = states(took, rows)
        for mid in ("script", "both"):
            check([s for s, _ in got[mid]] == ["applied", "ended"] and "not checked" not in got[mid][0][1],
                  "%s: scripts (and engine kinds) the game took: applied, then ended (%s)" % (mid, got[mid]))
        check(got["hub"][0][0] == "failed" and "card-icon" in got["hub"][0][1], "a hub feature the game did not take still fails")
        got = states(dict(took, vars=["HOD_FEATURES"], feature_data=None), rows)
        check("behaviour" in got["script"][0][1] and got["script"][0][0] == "failed", "no HOD_BEHAVIOUR: a script mod failed")
        check("kinds" in got["both"][0][1] and got["both"][0][0] == "failed", "no feature data folder: engine kinds failed")
        got = states({k: v for k, v in took.items() if k != "feature_data"}, rows)
        check(got["both"][0][0] == "applied", "before API 19 (no feature_data): HOD_FEATURE_DATA in vars says it")
        got = states(took, rows, {"act": [{"id": "both"}]})
        check(got["both"][0][0] == "applied" and got["script"][0][0] == "failed" and "left out" in got["script"][0][1],
              "a script mod this start left out (more than the game runs) is not shown as on")
        mods.bh_start = None

        # a game not started here: no API read, end watched by its pid (procs.find_pid), statuses say "not checked"
        sess2 = hodmod.Session(None, [("feat", {"features": ["beh-x"]})])
        from hodlib import procs
        real_find = procs.exe_pids
        seen = []

        def find(exe):
            seen.append(exe)
            return ([999], []) if len(seen) == 1 else ([4242], [])   # (running at the first look, then closed)
        procs.exe_pids = find
        directplay.forget()
        directplay.client = never("client() for a game not started here")
        try:
            msgs = []
            real_set = sess2._set

            def spy(mid, **kw):
                msgs.append(kw.get("msg", ""))
                real_set(mid, **kw)
            sess2._set = spy
            mods._attach_api(sess2, 999, exe6, tries=3, every=0.0)
        finally:
            procs.exe_pids = real_find
        check(any("not checked" in m for m in msgs) and len(seen) == 2 and sess2.status()["feat"]["state"] == "ended",
              "a game not started here (an instance 2-6): not checked, its end watched by its own pid")
        # _attach goes to _attach_api on the API route (never hodmod.Proc)
        hit = []
        mods._attach_api = lambda s, p, e, **k: hit.append(p)
        hodmods.Mods._attach(mods, sess2, 7, exe6)
        check(hit == [7], "_attach takes the API route for an API-6 build")
    finally:
        hodmod.Proc = saved_proc
        directplay.client = real_client
        directplay.forget()


def test_settings_live():
    real_client = directplay.client
    try:
        keys = list(gamesettings.SETTINGS)
        k1 = next(k for k in keys if not gamesettings.SETTINGS[k].get("restart"))
        k2 = next(k for k in keys if k != k1 and not gamesettings.SETTINGS[k].get("restart"))
        sets = []

        def do_set(args):
            if args["name"] == k2:
                raise openhodapi.ApiError("held", "a lock holds it")
            sets.append((args["name"], args["value"]))
            return {}
        calls = []
        with_session({"settings.set": do_set, "settings.get": [{"name": k1, "default": "D"}]}, calls)
        note = ml._settings_live({k1: None, k2: True})
        check(sets == [(k1, "D")], "a value taken out goes back to the game's default (settings.get's default)")
        check("took" in note and gamesettings.SETTINGS[k1]["label"] in note, "the note names what the game took")
        check("not taken now" in note and "a lock holds it" in note and "save them again" in note,
              "the note names what the game refused, why, and that its close may undo the save")
        sets.clear()
        with_session({"settings.set": do_set}, [])
        ml._settings_live({k1: 3})
        check(sets == [(k1, "3")], "a number goes in as text")
        directplay.forget()
        directplay.client = real_client
        note = ml._settings_live({k1: 1})
        check("did not reach the game" in note and "save them again" in note,
              "the game was not reached: the note says that its close puts the old values back")
        check(gamesettings.SETTINGS["kernel.user_language"].get("restart"),
              "the game language only with the game closed (the SDK locks it in game and saves the old one back)")
        check(gamesettings.live_text("x", True) == "true" and gamesettings.live_text("x", 1.5) == "1.5"
              and gamesettings.live_text("x", "a") == "a", "live_text: the SDK's text forms")
    finally:
        directplay.client = real_client
        directplay.forget()


def test_settings_page(tmp, exe6):
    """game_settings_view's live flag and game_settings_save while an API-6 game started here runs."""
    saved = {k: getattr(ml, k) for k in ("config", "game_running", "_settings_live")}
    real_client = directplay.client
    pushed = []
    try:
        ml.config = lambda: {"exe": exe6, "content_root": os.path.join(tmp, "content")}
        ml.game_running = lambda: True
        ml._settings_live = lambda ch: pushed.append(dict(ch)) or "the running game took it"
        directplay.forget()
        check(ml.game_settings_view().get("live") is False, "view: a game running but not started here is not live")
        try:
            ml.game_settings_save({})
            check(False, "save refused while a game not started here runs")
        except ml.chapterpack.PackError as e:
            check("close the game" in str(e), "save refused while a game not started here runs")
        with_session({}, [])
        check(ml.game_settings_view().get("live") is True, "view: live while the game started here runs")
        keys = list(gamesettings.SETTINGS)
        rk = next((k for k in keys if gamesettings.SETTINGS[k].get("restart")), None)
        lk = next(k for k in keys if not gamesettings.SETTINGS[k].get("restart") and gamesettings.SETTINGS[k]["type"] == "bool")
        if rk:
            s = gamesettings.SETTINGS[rk]
            val = True if s["type"] == "bool" else (s["choices"][0][0] if s["type"] == "choice" else
                                                     (s.get("min", 1) if s["type"] in ("int", "float") else "x"))
            try:
                ml.game_settings_save({rk: val})
                check(False, "a restart setting is refused while the game runs")
            except ml.chapterpack.PackError as e:
                check(s["label"] in str(e) and not pushed, "a restart setting is refused while the game runs, nothing pushed")
        out = ml.game_settings_save({lk: True})
        check(pushed == [{lk: True}] and out.get("ok") and "took" in out.get("note", ""),
              "a live setting is saved and pushed into the running game")
        pushed.clear()
        ml.game_settings_save({lk: True})
        check(pushed == [], "an unchanged value is not pushed again")
    finally:
        for k, v in saved.items():
            setattr(ml, k, v)
        directplay.client = real_client
        directplay.forget()


def test_access_endpoint(tmp):
    """/api/test/api_access (T-sense-fork-api-items-lobby): off unless --test-api-access FOLDER; only into FOLDER; only
    the game started here; only the levels asked for. And Game-sense's api_access with launch_by modloader."""
    run = os.path.join(tmp, "run")
    os.makedirs(run)
    saved = ml.TEST_API_ACCESS[0]
    try:
        ml.TEST_API_ACCESS[0] = None
        try:
            ml.test_api_access({"file": os.path.join(run, "a.json")})
            check(False, "endpoint off without --test-api-access")
        except PermissionError:
            check(True, "endpoint off without --test-api-access")
        ml.TEST_API_ACCESS[0] = os.path.abspath(run)
        for bad in (os.path.join(tmp, "a.json"), os.path.join(run, "..", "a.json"), run, ""):
            try:
                ml.test_api_access({"file": bad})
                check(False, "refused outside the folder: %r" % bad)
            except ValueError:
                check(True, "refused outside the folder: %r" % bad)
        directplay.forget()
        try:
            ml.test_api_access({"file": os.path.join(run, "a.json")})
            check(False, "refused with no game started here")
        except ValueError:
            check(True, "refused with no game started here")
        with_session({}, [])
        try:
            ml.test_api_access({"file": os.path.join(run, "a.json"), "levels": ["test"]})
            check(False, "a test level is refused")
        except ValueError:
            check(True, "a test level is refused")
        r = ml.test_api_access({"file": os.path.join(run, "sub", "a.json"), "levels": ["read"]})
        a = openhodapi.read_access(r["file"])
        check(a["launch_id"] == "L" and a["tokens"] == {"read": "r"} and r["pid"] == 4242,
              "the file holds the launch id and only the read token")
        r = ml.test_api_access({"file": os.path.join(run, "a.json"), "levels": ["read", "control"]})
        check(set(openhodapi.read_access(r["file"])["tokens"]) == {"read", "control"}, "read and control when asked")
        for bad in (2, 0, 7, True, "2"):
            try:
                ml.test_api_access({"file": os.path.join(run, "b.json"), "instance": bad})
                check(False, "instance %r refused" % (bad,))
            except ValueError:
                check(not os.path.exists(os.path.join(run, "b.json")), "instance %r refused, no file" % (bad,))
        keep = openhodapi.start_with_tokens
        openhodapi.start_with_tokens = lambda cmd, env=None, grants=(), online=False, start=None, **k: (
            start(cmd, env=env, **k), {"read": "r2", "control": "c2"})
        try:   # (Start Instance 2's game: its own tokens beside Play's)
            p2 = directplay.start_instance(2, ["x.exe"], {"HOD_INSTANCE": "2", "HOD_LAUNCH_ID": "L2"},
                                           start_fn=lambda cmd, env=None, **k: FakeProc(4343))
        finally:
            openhodapi.start_with_tokens = keep
        r = ml.test_api_access({"file": os.path.join(run, "b.json"), "instance": 2})
        a = openhodapi.read_access(r["file"])
        check((a["instance"], a["launch_id"], a["tokens"], r["pid"]) == (2, "L2", {"read": "r2"}, p2.pid),
              "instance 2: its own pipe, launch id and token")
        r = ml.test_api_access({"file": os.path.join(run, "a.json"), "levels": ["read"]})
        check(openhodapi.read_access(r["file"])["launch_id"] == "L" and directplay.SESSION["proc"].pid == 4242,
              "instance 1's session untouched")
        directplay.INSTANCES.clear()
        sys.path.insert(0, os.path.join(TOOLS, "hodsense"))
        import hs_setup
        aa = {"file": "run/a.json", "levels": ["read", "control"]}
        check(hs_setup.api_access_errs({"launch_by": "modloader", "api_access": aa}) == [],
              "Game-sense: api_access with launch_by modloader is allowed")
        check(hs_setup.api_access_errs({"launch_by": "modloader", "api_access": dict(aa, levels=["test"],
                                                                                    grants=["test"])}),
              "Game-sense: launch_by modloader has no test token")
        check(hs_setup.api_access_errs({"launch_by": "modloader", "api_access": dict(aa, grants=["read", "control",
                                                                                                 "test"])}),
              "Game-sense: launch_by modloader grants are the loader's (read, control)")
        check(hs_setup.api_access_errs({"attach": True, "api_access": aa}), "Game-sense: attach still refused")
    finally:
        ml.TEST_API_ACCESS[0] = saved
        directplay.forget()


def main():
    tmp = tempfile.mkdtemp(prefix="hod_api_route_")
    try:
        exe6 = test_stamp(tmp)
        test_start_no_chapter()
        test_readers()
        test_watch_launch(tmp, exe6)
        test_attach(tmp, exe6)
        test_settings_live()
        test_settings_page(tmp, exe6)
        test_access_endpoint(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%s (%d failed)" % ("FAILED" if FAILS else "ALL OK", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
