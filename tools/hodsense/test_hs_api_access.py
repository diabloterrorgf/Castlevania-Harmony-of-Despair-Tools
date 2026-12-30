"""Offline tests of Game-sense's setup.api_access (T-sense-openhod-api part 1): the kit check, the plan line, the
direct-play start (hs_setup.Setup._start_with_api) and the fast start (play_chapter.start_with_api) with
openhodapi.start_with_tokens stubbed (no game, temp files only), and the access file removed when the game stops.
    py -3 -I tools/hodsense/test_hs_api_access.py"""
import json
import os
import sys
import tempfile
import types
from unittest import mock
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [HERE, TOOLS]
import hs_setup  # noqa: E402
from hodlib import openhodapi  # noqa: E402

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save(p, v):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(v, f)


TOKENS = {"read": "R" * 43, "control": "C" * 43, "test": "T" * 43}


class FakeStart:
    """Stands in for openhodapi.start_with_tokens: records the call, returns this start's tokens of `grants`."""

    def __init__(self):
        self.calls = []

    def __call__(self, cmd, env=None, grants=("read", "control"), online=False, start=None, **kw):
        self.calls.append(dict(cmd=cmd, env=dict(env), grants=tuple(grants), online=online, start=start, kw=kw))
        return types.SimpleNamespace(pid=4242), {g: TOKENS[g] for g in grants if not (g == "test" and online)}


class ApiAccessTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base, hs_setup.BASE[0] = hs_setup.BASE[0], self.td.name
        self.fake, self.real = FakeStart(), openhodapi.start_with_tokens
        openhodapi.start_with_tokens = self.fake

    def tearDown(self):
        openhodapi.start_with_tokens = self.real
        hs_setup.BASE[0] = self.base
        self.td.cleanup()

    def setup_of(self, **aa):
        return {"copy": "game_x", "start": {"fast": True}, "api_access": dict({"file": "run/a.json"}, **aa)}

    def test_errs(self):
        e = hs_setup.api_access_errs
        self.assertEqual(e({"copy": "x"}), [])
        self.assertEqual(e(self.setup_of(grants=["read", "control", "test"], levels=["test"])), [])
        self.assertTrue(e(self.setup_of(levels=["test"])))                      # (test not in the default grants)
        self.assertTrue(e(self.setup_of(grants=["root"])))
        self.assertTrue(e(self.setup_of(grants=[])))
        self.assertTrue(e(self.setup_of(bogus=1)))
        self.assertTrue(e({"copy": "x", "api_access": {"levels": ["read"]}}))     # (no file)
        self.assertTrue(e({"copy": "x", "api_access": "read"}))
        for bad in ({"data": "none"}, {"start": {"exe_alone": True}},
                    {"start": {"fast": False}}, {"instances": [{}]}):
            self.assertTrue(e(dict(self.setup_of(), **bad)), bad)
        # launch_by modloader: the kit's Mod Loader writes the file (--test-api-access), read/control only
        self.assertEqual(e(dict(self.setup_of(levels=["read", "control"]), launch_by="modloader")), [])
        self.assertTrue(e(dict(self.setup_of(grants=["read", "control", "test"], levels=["test"]), launch_by="modloader")))
        self.assertTrue(e(dict(self.setup_of(grants=["read"]), launch_by="modloader")))
        self.assertEqual(e(dict(self.setup_of(), start={"direct": True, "number": 1})), [])
        online_test = dict(self.setup_of(grants=["read", "test"], levels=["test"]), netplay={"enabled": True})
        self.assertTrue(e(online_test))                                          # (online: no test token, empty file)

    def test_plan(self):
        lines = hs_setup.plan(self.setup_of(grants=["read", "control", "test"], levels=["test"]))
        self.assertTrue(any("game API" in x and "read, control, test" in x and "with test only" in x for x in lines))
        online = dict(self.setup_of(), netplay={"enabled": True})
        self.assertTrue(any("online: no test token" in x for x in hs_setup.plan(online)))
        with self.assertRaises(ValueError):
            hs_setup.plan(self.setup_of(grants=["read"], levels=["control"]))

    def test_tuple(self):
        f, g, lv, online = hs_setup.api_access(self.setup_of(grants=["read", "control", "test"], levels=["test"]))
        self.assertEqual((g, lv, online), (("read", "control", "test"), ("test",), False))
        self.assertEqual(f, os.path.abspath(os.path.join(self.td.name, "run", "a.json")))
        self.assertTrue(hs_setup.api_access(dict(self.setup_of(), netplay={"enabled": True}))[3])
        self.assertFalse(hs_setup.api_access(dict(self.setup_of(), netplay={"enabled": False}))[3])
        self.assertIsNone(hs_setup.api_access({"copy": "x"}))

    def direct(self, setup, env):
        s = hs_setup.Setup(setup, os.path.join(self.td.name, "run_dir"), lambda *_: None)
        api = hs_setup.api_access(setup)
        exe = os.path.join(self.td.name, "copy", "harmonyrecomp.exe")
        s._start_with_api(api, [exe, "--x"], env)
        return s, api

    def test_direct_start(self):
        setup = self.setup_of(grants=["read", "control", "test"], levels=["test"])
        s, api = self.direct(setup, {"PATH": "p"})
        c = self.fake.calls[-1]
        self.assertEqual(c["grants"], ("read", "control", "test"))
        self.assertFalse(c["online"])
        self.assertEqual(len(c["env"]["HOD_LAUNCH_ID"]), 32)                    # (made: the start had none)
        self.assertNotIn("HOD_LAUNCHER", c["env"])
        a = load(api[0])
        self.assertEqual(a, {"instance": 1, "launch_id": c["env"]["HOD_LAUNCH_ID"], "tokens": {"test": TOKENS["test"]}})
        s.api = api                                                            # (stop: the file goes with the game)
        s.pid = None
        s._own_pads_back = lambda: None
        s.padd = None
        s.stop()
        self.assertFalse(os.path.exists(api[0]))

    def test_direct_keeps_launch_id_and_instance(self):
        self.direct(self.setup_of(), {"HOD_LAUNCH_ID": "abc", "HOD_INSTANCE": "3"})
        a = load(os.path.join(self.td.name, "run", "a.json"))
        self.assertEqual((a["launch_id"], a["instance"], sorted(a["tokens"])), ("abc", 3, ["read"]))

    def test_direct_online_drops_test(self):
        setup = dict(self.setup_of(grants=["read", "test"], levels=["read", "test"]), netplay={"enabled": True})
        self.direct(setup, {})
        self.assertTrue(self.fake.calls[-1]["online"])
        a = load(os.path.join(self.td.name, "run", "a.json"))
        self.assertEqual(sorted(a["tokens"]), ["read"])

    def test_exe_alone_after_an_api_launch(self):
        """A reuse launch keeps the Setup: the exe alone (api_access null) must not keep the API of the launch before,
        or hs_run asks its missing api_access for the box and every case is an ERROR (kit rest18, L2)."""
        first = self.setup_of(grants=["read", "control", "test"], levels=["test"])
        s = hs_setup.Setup(first, os.path.join(self.td.name, "run_dir"), lambda *_: None)
        for own in ({"start": {"exe_alone": True}, "api_access": None}, {"data": "none", "api_access": None}):
            s.api = hs_setup.api_access(first)
            s.s, s.nodata = dict(first, **own), own.get("data") == "none"
            with mock.patch.object(s, "_start_nodata", return_value=4242):
                self.assertEqual(s.start(), 4242)
            self.assertIsNone(s.api, own)

    def test_direct_refuses_a_script(self):
        s = hs_setup.Setup(self.setup_of(), os.path.join(self.td.name, "run_dir"), lambda *_: None)
        with self.assertRaises(RuntimeError):
            s._start_with_api(hs_setup.api_access(self.setup_of()), ["powershell.exe", "-File", "x.ps1"], {})
        self.assertEqual(self.fake.calls, [])

    def test_play_chapter_above_99(self):
        import play_chapter
        lib, did = play_chapter.dev_unlock_lib, []
        a = types.SimpleNamespace(stage=None, number=300, unlock_all=False, difficulty="hard", character=None)
        with mock.patch.multiple(lib, select_stage=lambda stage=None, chapter=None: (120, chapter),
                                 clear_flags=lambda c: did.append(("read", c)) or b"\0\0",
                                 clear_chapter=lambda c, *f: did.append(("clear", c)),
                                 set_difficulty=lambda h: did.append(("hard", h))), \
                mock.patch.dict(play_chapter.SAVED_FLAGS, clear=True):
            play_chapter.set_lobby(a)
        self.assertEqual(did, [("read", 6), ("clear", 6), ("hard", True)])   # (never the record of chapter 300)

    def test_play_chapter(self):
        import play_chapter
        from hodlib import procs
        f = os.path.join(self.td.name, "pc", "acc.json")
        os.makedirs(os.path.dirname(f))
        save(f, {})                                               # (an earlier start's file: replaced)
        a = types.SimpleNamespace(api_access=f, api_grants="read,control,test", api_levels="control,test",
                                  api_online=False)
        exe = os.path.join(self.td.name, "g", "HarmonyRecomp.exe")
        env = {"HOD_INSTANCE": "2"}
        play_chapter.start_with_api(a, [exe], env)
        c = self.fake.calls[-1]
        self.assertIs(c["start"], procs.start_detached)
        self.assertEqual(c["kw"]["cwd"], os.path.dirname(exe))
        acc = load(f)
        self.assertEqual((acc["instance"], sorted(acc["tokens"]), acc["launch_id"]),
                         (2, ["control", "test"], c["env"]["HOD_LAUNCH_ID"]))
        a.api_online = True
        play_chapter.start_with_api(a, [exe], {})
        self.assertEqual(sorted(load(f)["tokens"]), ["control"])
        with self.assertRaises(SystemExit):
            play_chapter.start_with_api(a, ["powershell.exe", "-File", "x.ps1"], {})
        a.api_levels = "read,root"
        with self.assertRaises(SystemExit):
            play_chapter.start_with_api(a, [exe], {})


if __name__ == "__main__":
    unittest.main()
