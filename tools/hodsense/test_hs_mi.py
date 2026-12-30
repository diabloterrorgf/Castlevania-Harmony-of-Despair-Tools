"""Offline tests of hs_mi.py (multi-instance kits): py -3.12 -I -B tools/hodsense/test_hs_mi.py
No game, no pad daemon, no window: the old harness, the windows and padd.py are fakes; the pad bridge is real (a local
socket) and is driven by hodsense's own Pad client."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hodsense as hs      # noqa: E402
import hs_mi               # noqa: E402
import hs_run              # noqa: E402

OWNER_LINE = "pad: on (XInput pad 4 is this copy's only pad, read while the owner block HoDPadOwner names instance %d)\n"


class FakePadd:
    def __init__(self):
        self.lines = []

    def cmd(self, line):
        self.lines.append(line)
        return "ok"

    def close(self):
        pass


class FakeMictl:
    GAME, KIT, RUN = "C:/x/game_mi", "C:/x/mi_kit", "C:/x/run_mi"

    def __init__(self, tmp):
        self.killed = []
        # (mictl.LDATA is KIT/tools/modloader/loader_data; install_hodmods writes there, so it is under the test's tmp)
        self.LDATA = os.path.join(tmp, "mi_kit", "tools", "modloader", "loader_data")

    def kill(self, pid, tree=True):
        self.killed.append((pid, tree))

    def ml_start(self, extra_env=None):
        self.ml_env = extra_env

    def post(self, path, body=None):
        """The kit Mod Loader's /api/online routes (the tunnel starts): a guest starts the next instance's window."""
        self.posts.append((path, body))
        if path == "/api/online/state":
            return {"phase": "hosting", "own_address": "127.0.0.1:1", "error": ""}
        if path in ("/api/online/launch", "/api/online/guest"):
            if path in self.post_fail:
                return {"error": "refused"}
            k = 1 if path == "/api/online/launch" else max(self.win.wins) + 1
            self.win.wins[k] = 1000 + k
            self.win.pid[1000 + k] = 500 + k
        return {"error": ""}


class FakeHarness:
    def __init__(self, tmp, win):
        self.m, self.tmp, self.win = FakeMictl(tmp), tmp, win
        self.m.posts, self.m.post_fail, self.m.win = [], set(), win
        self.res = {"steps": [], "ok": True}
        self.pad = FakePadd()
        self.calls, self.mods = [], None
        self.fail_start = set()
        self.tunnel = False
        self.server_log = os.path.join(tmp, "hrnp.log")

    def preflight(self):
        self.calls.append("preflight")

    def sync_kit(self):
        raise AssertionError("the harness's sync_kit (--kit-src copies) must not run under hodsense")

    def start_stack(self):   # (the harness's order: the tunnel's kit step and profile, then the Mod Loader)
        self.calls.append("stack")
        if self.tunnel:
            self.sync_kit()
            with open(self.netem_path, "w") as f:
                json.dump({"seed": 1, "default": {}}, f)
        self.m.ml_start({"HOD_FAKE_STEAM": "1", "HOD_TUNNEL_NETEM": self.netem_path} if self.tunnel else None)

    def write_mods(self, mods):
        self.mods = mods

    def start_instance(self, k):
        self.calls.append("start %d" % k)
        if k in self.fail_start:
            self.res["steps"].append({"step": "window %d up" % k, "ok": False, "info": "no window"})
            return False
        self.win.wins[k] = 1000 + k
        self.win.pid[1000 + k] = 500 + k
        if k == 2:
            self.win.fg = 1002          # (instance 2 took the focus at its start: must be seen)
        return True

    def log_path(self, n, which):
        return os.path.join(self.tmp, "inst%d_%s.log" % (n, which))

    def collect(self):
        self.calls.append("collect")

    def stop(self):
        self.calls.append("stop")


class FakeWin:
    def __init__(self):
        self.wins, self.pid, self.fg, self.clocks, self.tiled = {}, {}, None, {}, 0
        self.black = set()

    def windows(self):
        return dict(self.wins)

    def pids(self):
        return {n: self.pid[h] for n, h in self.wins.items()}

    def foreground(self):
        return self.fg

    def iconic(self, hw):
        return False

    def picture(self, hw):
        return hs_mi.picture_stats([1000] + [0] * 255) if hw in self.black else hs_mi.picture_stats([100] * 256)

    def tile(self):
        self.tiled += 1

    def sheet(self, name, run_dir):
        return os.path.join(run_dir, "shots", name + ".png"), sorted(n for n, h in self.wins.items() if h in self.black)

    def clock(self, pid):
        c = self.clocks.get(pid)
        if c is None:
            return None
        self.clocks[pid] = c + 1.0      # (each read one game second later: 60 frames)
        return c

    def local_slot(self, pid):
        return pid - 500

    def stage(self, pid):
        st = getattr(self, "stages", {}).get(pid)
        if st == "raise":
            raise OSError("unreadable")
        return st


class FakeLevel:
    """KitLevel's interface: install(lv) -> chapter, uninstall(), entry."""

    def __init__(self, chapter=20):
        self.ch, self.entry, self.calls = chapter, None, []

    def install(self, lv):
        self.calls.append(("install", lv["json"]))
        self.entry = "e1"
        return self.ch

    def uninstall(self):
        self.calls.append(("uninstall",))
        self.entry = None


FAKE_SERVER = '''import json, os
class sharepack:
    PROJECTS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "projects")
def export_chapter(p, out, private_modules=False):
    path = os.path.join(out, "%s-%s.hodchapter" % (p["name"], p["id"]))
    json.dump(p, open(path, "w"))
    return path
'''
FAKE_ML = '''import json, os
from hodlib import gamepaths
RESERVED, MAX_STAGES = 11, 32
TOP = 32                     # (a test raises it with a top_chapter() of its own: chapters 33-99)
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")
def _load():
    return json.load(open(DATA)) if os.path.isfile(DATA) else {"mods": [], "inst": {}}
def _store(d):
    json.dump(d, open(DATA, "w"))
def config():
    return {"content_root": gamepaths._override()["content_root"]}
def marketplace(cfg):
    return os.path.join(cfg["content_root"], "0000000000000000")
def headers_dir(cfg):
    return os.path.join(cfg["content_root"], "0000000000000000", "Headers")
def _marker(ch):
    return os.path.join(config()["content_root"], "0000000000000000", "HoDMod_%d" % ch)
def state():
    d = _load()
    slots = [{"entries": [{"kind": "base"}] if c <= RESERVED or c == 13 else []} for c in range(1, max(MAX_STAGES, TOP) + 1)]
    for mid, ch in d["inst"].items():
        slots[ch - 1]["entries"].append({"mod_id": mid})
    return {"slots": slots, "mods": [dict(m, installed={"chapter": d["inst"][m["id"]]} if m["id"] in d["inst"] else None)
                                     for m in d["mods"]]}
def track(path, copied):
    d = _load()
    for m in d["mods"]:
        if m["path"] == path:
            return m
    e = {"id": "id%d" % (len(d["mods"]) + 1), "path": path}
    d["mods"].append(e)
    _store(d)
    return e
def install(mid, ch):
    d = _load()
    d["inst"][mid] = ch
    _store(d)
    os.makedirs(_marker(ch))
    return {"ok": True}
def forget(mid, delete_file):
    d = _load()
    ch = d["inst"].pop(mid, None)
    if ch:
        os.rmdir(_marker(ch))
    m = next(x for x in d["mods"] if x["id"] == mid)
    if delete_file and os.path.exists(m["path"]):
        os.remove(m["path"])
    d["mods"] = [x for x in d["mods"] if x["id"] != mid]
    _store(d)
'''


def fake_kit(root):
    """A kit folder with stand-ins for the editor's server, the Mod Loader and hodlib; a game_mi copy beside it."""
    kit, game = os.path.join(root, "mi_kit"), os.path.join(root, "game_mi")
    for d in ("tools/editor", "tools/modloader", "tools/hodlib"):
        os.makedirs(os.path.join(kit, d))
    os.makedirs(os.path.join(game, "user", "0000000000000000"))
    files = {"tools/editor/server.py": FAKE_SERVER, "tools/modloader/__init__.py": "",
             "tools/modloader/modloader.py": FAKE_ML, "tools/hodlib/__init__.py": "",
             "tools/hodlib/gamepaths.py": "_override = None\n", "tools/hodlib/chapterpack.py": 'EDITOR_CHAPTER = 32\nMOD_PREFIX = "HoDMod_"\n'}
    for rel_, text in files.items():
        with open(os.path.join(kit, rel_), "w") as f:
            f.write(text)
    return kit, game


def forget_kit_modules(kit):
    for name in list(sys.modules):
        f = getattr(sys.modules[name], "__file__", None) or ""
        if os.path.normcase(f).startswith(os.path.normcase(kit)):
            del sys.modules[name]
    sys.path[:] = [p for p in sys.path if not os.path.normcase(p).startswith(os.path.normcase(kit))]


class Clock:
    def __init__(self):
        self.t = 0.0

    def sleep(self, s):
        self.t += s

    def now(self):
        return self.t


def make_setup(tmp, n=3, **kw):
    win = FakeWin()
    h = FakeHarness(tmp, win)
    clk = Clock()
    ran = []

    def runner(cmd, timeout):
        ran.append(cmd)
        argv = cmd[cmd.index("--player") + 2:]
        if argv[:2] == ["read", "status"]:
            return 0, ["", json.dumps({"slot": int(cmd[cmd.index("--player") + 1]), "x": 10.0})]
        return (1, ["FAIL x"]) if argv[0] == "bad" else (0, ["PASS %s" % " ".join(argv)])
    s = {"instances": dict({"n": n, "mods": {"charlotte-jump-kick": {"enabled": True}}, "focus_watch_s": 1}, **kw)}
    su = hs_mi.MiSetup(s, os.path.join(tmp, "L1"), log=lambda m: None, harness=h, win=win, probe=lambda: "down",
                       runner=runner, sleep=clk.sleep, now=clk.now)
    return su, h, win, ran


class Steps(unittest.TestCase):
    def test_seq_from_steps(self):
        self.assertEqual(hs_mi.seq_from_steps("hold A 120; w 350; A; w 250; D+A; w 1200"),
                         "A:120,_:350,A:100,_:150,_:250,D+A:100,_:150,_:1200")
        with self.assertRaises(ValueError):
            hs_mi.seq_from_steps("hold A")
        self.assertEqual(hs.parse_seq(hs_mi.seq_from_steps("RB; w 1500"))[-1], ("_", 1500))

    def test_translate(self):
        self.assertEqual(hs_mi.translate("set A,R", 2), ["set 2 A,R"])
        self.assertEqual(hs_mi.translate("reset", 3), ["reset 3"])
        self.assertEqual(hs_mi.translate("set A", 5), ["owner 4 5", "set 4 A"])
        self.assertEqual(hs_mi.translate("set", 1), ["reset 1"])
        self.assertIsNone(hs_mi.translate("rsy 0.5", 1))
        self.assertEqual(hs_mi.translate("", 1), [])

    def test_bridge_with_hodsense_pad(self):
        sent = []

        def send(line):
            sent.append(line)
            return "ok"
        b = hs_mi.Bridge(6, send)
        try:
            p = hs.Pad(("127.0.0.1", b.port))
            p.hold(["A", "R"])
            p.hold([])
            p.close()
            for _ in range(40):          # (the release on close comes from the bridge's thread)
                if sent[-1:] == ["reset 4"] and len(sent) >= 6:
                    break
                time.sleep(0.05)
            self.assertEqual(sent[:4], ["owner 4 6", "set 4 A,R", "owner 4 6", "reset 4"])
            self.assertEqual(sent[-2:], ["owner 4 6", "reset 4"])
            self.assertEqual(b.errors, [])
            self.assertEqual(hs_mi.pad_of(6), 4)
        finally:
            b.close()

    def test_bridge_reports_padd_errors(self):
        b = hs_mi.Bridge(2, lambda line: "error pad 1-1")
        try:
            p = hs.Pad(("127.0.0.1", b.port))
            p.hold(["A"])
            p.close()
            self.assertTrue(b.errors and "set 2 A" in b.errors[0], b.errors)
        finally:
            b.close()


def kit(launch_setup, steps, expect=(), top=None):
    return {"kit": "k", "title": "t", "setup": top or {}, "launches": [
        {"id": "L1", "setup": launch_setup, "cases": [{"id": "C1", "title": "c", "steps": steps,
                                                       "expect": list(expect)}]}]}


class Validate(unittest.TestCase):
    GOOD = [{"wait": "title"}, {"inst_hs": "lobby quick --mode coop", "inst": 2},
            {"inst_pad": "R:600,_:200", "inst": 4}, {"windows": 5, "sheet": "room", "as": "w"},
            {"hs": "play --minutes 1 --snap end", "with_inst_hs": {"2": "play --minutes 1 --no-learn", "4": "status"},
             "with_as": "g", "with_ok_rc": [0, 1, 2]},
            {"watch": "status", "seconds": 2, "with_inst_hs": {"3": "status"}},
            {"inst_hs": "read status", "inst": 3, "as": "p3", "with_inst_hs": {"2": "status"}}]

    def errs(self, k):
        return hs_run.validate(k)

    def test_good(self):
        k = kit({"instances": {"n": 4, "mods": {}, "override": {"n": 2, "drop": ["u"]}}}, self.GOOD,
                [{"log": "inst4_proxy", "re": "pad: on"}, {"log": "inst1_game", "text": "online"}])
        self.assertEqual(self.errs(k), [])
        lv = {"make": "work/x/mklevel.py", "json": "work/x/run/l.json", "id": "zzl", "name": "zz_l", "title": "T",
              "chapter": 20}
        self.assertEqual(self.errs(kit({"instances": {"n": 2}, "level": lv}, [{"windows": 1, "as": "w"}])), [])
        self.assertEqual(self.errs(kit({"instances": {"n": 2}}, [{"inst_stop": 1}, {"windows": 1}])), [])
        self.assertEqual(self.errs(kit({"instances": {"n": 2}}, [{"poison_kill": "zombi", "inst": 2}])), [])
        self.assertTrue(any("1-2" in e for e in self.errs(kit({"instances": {"n": 2}}, [{"poison_kill": "zombi", "inst": 3}]))))
        self.assertEqual(self.errs(kit({"instances": {"n": 2}}, [{"windows": 1}], top={"level": {"json": "a"}})), [])
        # chapter 33-99 with netplay on only after Play's start; a kit-wide key a launch drops with null
        hi = dict(lv, chapter=33)
        self.assertEqual(self.errs(kit({"instances": {"n": 2}, "level": hi, "mods": None,
                                        "netplay": {"enabled": True, "when": "after_start"}}, [{"windows": 1}],
                                       top={"mods": [{"id": "x"}], "level": dict(lv, extra_chapters=[34])})), [])
        self.assertEqual(self.errs(kit({"netplay": {"enabled": True, "name": "hs", "when": "after_start"}},
                                       [{"press": "A"}])), [])

    def test_netplay_and_high_chapters(self):
        lv = {"json": "a", "chapter": 33}
        cases = [
            ({"instances": {"n": 2}, "level": lv}, "needs setup.netplay"),
            ({"instances": {"n": 2}, "level": lv, "netplay": {"when": "make"}}, "needs setup.netplay"),
            ({"instances": {"n": 2}, "level": dict(lv, chapter=1000000), "netplay": {"when": "after_start"}},
             "chapter must be 12-31 or 33-999999"),
            ({"instances": {"n": 2}, "netplay": {"when": "later"}}, "netplay.when"),
            ({"netplay": {"when": "later"}}, "netplay.when"),
            ({"netplay": {"enabled": "yes"}}, "netplay.enabled"),
            ({"netplay": {"port": 1}}, "unknown key 'port'"),
            ({"netplay": "on"}, "setup.netplay is"),
        ]
        for setup, want in cases:
            errs = self.errs(kit(setup, [{"press": "A"}]))
            self.assertTrue(any(want in e for e in errs), (setup, errs))
        errs = self.errs(kit({"instances": {"n": 2}}, [{"windows": 1}], top={"mods": [{"id": "x"}]}))
        self.assertTrue(any("setup.mods does not go" in e for e in errs), errs)   # (not dropped: still refused)

    def test_instance_levels(self):
        tmp = tempfile.mkdtemp(prefix="hs_il_")
        try:
            lvf = os.path.join(tmp, "b.json")
            with open(lvf, "w") as f:
                json.dump({"name": "zz_b"}, f)
            lv = {"json": "a.json"}
            good = {"instances": {"n": 3}, "level": lv, "instance_levels": {"2": {"json": lvf}, "3": {"json": lvf, "id": "zzb"}}}
            self.assertEqual(self.errs(kit(good, [{"windows": 1}])), [])
            self.assertEqual(self.errs(kit({"instances": {"n": 3}, "level": lv}, [{"windows": 1}])), [])   # (no key: as before)
            bad = [
                ({"2": {"json": lvf}}, {"instances": {"n": 2}}, "needs setup.level"),
                ({"1": {"json": lvf}}, {}, "instance 1 is Play"),
                ({"3": {"json": lvf}}, {}, "no instance of this launch (2-2)"),
                ({"x": {"json": lvf}}, {}, "no instance of this launch"),
                ({"2": {"json": os.path.join(tmp, "nope.json")}}, {}, "level name not found or unreadable"),
                ({"2": {"json": lvf, "chapter": 20}}, {}, "does not go there"),
                ({"2": {"json": lvf, "modules": ["DLL_ABBAT"]}}, {}, "does not go there"),
                ({"2": {"json": lvf, "name": ""}}, {}, "name must be"),
                ({"2": {"make": "no/such/make.py", "json": "x.json"}}, {}, "is not a file"),
                ({"2": "b.json"}, {}, "{\"json\""),
                ({}, {}, "setup.instance_levels is"),
                ({"2": {"json": lvf}}, {"instances": {"n": 2, "override": {"n": 2}}}, "never written"),
                ({"2": {"json": lvf}}, {"instances": {"n": 2, "tunnel": True}}, "does not go with setup.instances.tunnel"),
            ]
            for il, extra, want in bad:
                s = {"instances": {"n": 2}, "level": lv, "instance_levels": il}
                s.update(extra)
                if "level" in extra:
                    s.pop("level")
                if want == "needs setup.level":
                    s.pop("level")
                errs = self.errs(kit(s, [{"windows": 1}]))
                self.assertTrue(any(want in e for e in errs), (il, extra, errs))
            errs = self.errs(kit({"level": lv, "instance_levels": {"2": {"json": lvf}}}, [{"press": "A"}]))
            self.assertTrue(any("goes with setup.instances" in e for e in errs), errs)
            errs = self.errs(kit({"instances": {"n": 2}, "level": lv, "instance_levels": {"2": {"json": lvf}}},
                                 [{"windows": 1}], top={"mods": None}))
            self.assertFalse(any("instance_levels" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp)

    def test_diff_package(self):
        tmp = tempfile.mkdtemp(prefix="hs_dp_")
        try:
            a, b = os.path.join(tmp, "a"), os.path.join(tmp, "b")
            for root, files in ((a, {"mod.json": "1", "data/x.dat": "same", "data/y.dat": "old", "s.lua": "L"}),
                                (b, {"mod.json": "2", "data/x.dat": "same", "data/y.dat": "new", "data/z.dat": "extra",
                                     "s.lua": "L"})):
                for rel, t in files.items():
                    os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
                    with open(os.path.join(root, rel), "w") as f:
                        f.write(t)
            self.assertEqual([r for r, _ in hs_mi.diff_package(a, b)], ["data/y.dat", "data/z.dat"])
            os.remove(os.path.join(b, "data", "x.dat"))
            with self.assertRaises(RuntimeError):   # (a file the shared package has and this one lacks)
                hs_mi.diff_package(a, b)
            with open(os.path.join(b, "data", "x.dat"), "w") as f:
                f.write("same")
            with open(os.path.join(b, "s.lua"), "w") as f:
                f.write("OTHER")
            with self.assertRaises(RuntimeError):   # (a different level script)
                hs_mi.diff_package(a, b)
            kl = hs_mi.KitLevel(os.path.join(tmp, "kit"), os.path.join(tmp, "game_mi"), lambda *x: None)
            with self.assertRaises(RuntimeError):   # (no shared level installed)
                kl.install_instance(2, {"json": "x"}, tmp)
            kl.entry, kl.pkg, kl.pkg_folder = "e", 5, a
            with self.assertRaises(RuntimeError):   # (instance 1 is never written)
                kl.install_instance(1, {"json": "x"}, tmp)
            self.assertFalse(os.path.exists(os.path.join(tmp, "instances")))
        finally:
            shutil.rmtree(tmp)

    def test_bad(self):
        cases = [
            ({"instances": {"n": 7}}, [{"windows": 1}], "2-6"),
            ({"instances": {"n": 2, "x": 1}}, [{"windows": 1}], "unknown key"),
            ({"instances": {"n": 2}, "level": {"make": "m.py"}}, [{"windows": 1}], "setup.level with instances"),
            ({"instances": {"n": 2}, "level": "a.json"}, [{"windows": 1}], "setup.level with instances"),
            ({"instances": {"n": 2}, "level": {"json": "a", "play": True}}, [{"windows": 1}], "'play' does not go"),
            ({"instances": {"n": 2}, "level": {"json": "a", "chapter": 32}}, [{"windows": 1}], "chapter must be 12-31"),
            ({"instances": {"n": 2}, "level": {"json": "a", "chapter": 11}}, [{"windows": 1}], "chapter must be 12-31"),
            ({"instances": {"n": 2}, "level": {"json": "a", "name": ""}}, [{"windows": 1}], "level.name must be"),
            ({"instances": {"n": 2}, "level": {"json": "a", "modules": "DLL_ABBAT"}}, [{"windows": 1}], "level.modules"),
            ({"instances": {"n": 2}, "level": {"json": "a", "modules": ["../x"]}}, [{"windows": 1}], "level.modules"),
            ({"instances": {"n": 2}, "level": {"json": "a"}, "cleanup": False}, [{"windows": 1}], "cleanup false"),
            ({"instances": {"n": 2}, "reuse": True}, [{"windows": 1}], "setup.reuse"),
            ({"instances": {"n": 2, "override": {"n": 1}}}, [{"windows": 1}], "override.n"),
            ({}, [{"inst_hs": "status", "inst": 2}], "needs a launch with setup.instances"),
            ({"instances": {"n": 2}}, [{"inst_hs": "status", "inst": 3}], "\"inst\": 1-2"),
            ({"instances": {"n": 2}}, [{"inst_stop": 3}], "inst_stop is an instance number 1-2"),
            ({"instances": {"n": 2}}, [{"inst_stop": True}], "inst_stop is an instance number 1-2"),
            ({"instances": {"n": 2}}, [{"inst_hs": "status"}], "\"inst\": 1-2"),
            ({"instances": {"n": 2}}, [{"inst_hs": "run x", "inst": 2}], "not run"),
            ({"instances": {"n": 2}}, [{"inst_pad": "Q:100", "inst": 2}], "unknown buttons"),
            ({"instances": {"n": 2}}, [{"press": "A", "inst": 2}], "only on inst_hs"),
            ({"instances": {"n": 2}}, [{"windows": -1}], "windows is seconds"),
            ({"instances": {"n": 2}}, [{"press": "A", "sheet": "x"}], "only on a windows step"),
            ({"instances": {"n": 2}}, [{"windows": 1, "sheet": "a/b"}], "file name"),
            ({"instances": {"n": 2}}, [{"press": "A", "with_inst_hs": {"2": "status"}}], "only on an hs"),
            ({"instances": {"n": 2}}, [{"hs": "status", "with_inst_hs": {"1": "status"}}], "already acting"),
            ({"instances": {"n": 2}}, [{"hs": "status", "with_inst_hs": {"3": "status"}}], "instance '3'"),
            ({"instances": {"n": 6}}, [{"inst_hs": "status", "inst": 4, "with_inst_hs": {"5": "status"}}],
             "share pad 4"),
            ({"instances": {"n": 2}}, [{"hs": "status", "with_as": "g"}], "goes with with_inst_hs"),
            ({"instances": {"n": 2}}, [{"hs": "status", "with_inst_hs": {"2": "play --snap room:x"}}], "event"),
        ]
        for setup, steps, want in cases:
            errs = self.errs(kit(setup, steps))
            self.assertTrue(any(want in e for e in errs), (setup, steps, errs))
        errs = self.errs(kit({"instances": {"n": 2}}, [{"windows": 1}], [{"log": "inst3_proxy", "re": "x"}]))
        self.assertTrue(any("no such instance" in e for e in errs), errs)
        errs = self.errs(kit({}, [{"press": "A"}], [{"log": "inst2_proxy", "re": "x"}]))
        self.assertTrue(any("no such instance" in e for e in errs), errs)
        for setup in ({}, {"instances": {"n": 2, "tunnel": True}}):   # (the room log: room-server launches only)
            errs = self.errs(kit(setup, [{"windows": 1}] if setup else [{"press": "A"}], [{"log": "room", "re": "x"}]))
            self.assertTrue(any("log room" in e for e in errs), (setup, errs))
        errs = self.errs(kit({"instances": {"n": 2}}, [{"windows": 1}], [{"log": "room", "re": r"\(2 members\)"}]))
        self.assertFalse(any("room" in e for e in errs), errs)
        errs = self.errs(kit({"instances": {"n": 2}}, [{"windows": 1}], [{"log": "inst9_proxy", "re": "x"}]))
        self.assertTrue(any("log source" in e for e in errs), errs)


class MlPads(unittest.TestCase):
    """setup.ml_pads: the kit Mod Loader's own games on padd.py's pads 1..N (MlPads), offline."""
    ML = {"launch_by": "modloader", "ml_pads": 2}

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hs_mi_ml_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_validate(self):
        good = [{"ml": "/api/launch_instance", "body": {"n": 2}}, {"inst_hs": "lobby quick --mode coop", "inst": 2},
                {"inst_pad": "A:100", "inst": 2}, {"run": ["py", "x.py"], "json": True, "as": "q2"}, {"inst_pad": "$q2.seq", "inst": 2},
                {"hs": "play --minutes 1", "with_inst_hs": {"2": "play --minutes 1 --no-learn"}},
                {"watch": "status", "seconds": 2, "inst": 2},
                {"inst_stop": 2}, {"ml": "/api/launch_instance", "body": {"n": 2}}]
        self.assertEqual(hs_run.validate(kit(dict(self.ML), good)), [])
        cases = [
            (dict(self.ML, ml_pads=7), [{"press": "A"}], "ml_pads must be 2-6"),
            (dict(self.ML, ml_pads=True), [{"press": "A"}], "ml_pads must be 2-6"),
            ({"ml_pads": 2}, [{"press": "A"}], "launch_by \"modloader\""),
            (dict(self.ML, instances={"n": 2}), [{"windows": 1}], "does not go with setup.instances"),
            (dict(self.ML), [{"inst_hs": "status", "inst": 3}], "\"inst\": 1-2"),
            (dict(self.ML), [{"windows": 1}], "not ml_pads"),
            (dict(self.ML), [{"inst_stop": 1}], "inst_stop 1 does not go with setup.ml_pads"),
            (dict(self.ML), [{"inst_stop": 3}], "inst_stop is an instance number 1-2"),
            (dict(self.ML), [{"netem": {}}], "not ml_pads"),
            ({"launch_by": "modloader"}, [{"inst_hs": "status", "inst": 2}], "or setup.ml_pads"),
        ]
        for setup, steps, want in cases:
            errs = hs_run.validate(kit(setup, steps))
            self.assertTrue(any(want in e for e in errs), (setup, steps, errs))

    def make(self, slots_before=(), xinput="slots 1,2", up_after=1):
        made = {}

        class Proc:
            pid = 4242

            def __init__(self):
                self.rc = None

            def poll(self):
                return self.rc

        class Link(FakePadd):
            def __init__(self, port):
                super().__init__()
                self.port, self.pings = port, 0
                made["link"] = self

            def cmd(self, line):
                self.lines.append(line)
                if line == "ping":
                    self.pings += 1
                    return "ok" if self.pings >= up_after else "error refused"
                if line == "xinput":
                    return xinput
                if line == "quit":
                    made["proc"].rc = 0
                    return "bye"
                return "ok"

        def popen(argv, **kw):
            made["argv"] = argv
            made["proc"] = Proc()
            return made["proc"]
        pids = []
        mp = hs_mi.MlPads(2, lambda: list(pids), self.tmp, lambda m: None, popen=popen,
                          slots=lambda: list(slots_before), link=Link, sleep=lambda s: None)
        return mp, made, pids

    def test_start_bridges_and_steps(self):
        mp, made, pids = self.make(up_after=3)
        mp.start()
        try:
            a = made["argv"]
            self.assertEqual(a[a.index("--x360") + 1], "2")
            self.assertEqual(a[a.index("--ds4") + 1], "0")
            self.assertEqual(int(a[a.index("--port") + 1]), mp.port)
            self.assertEqual(sorted(mp.bridges), [1, 2])
            mp.drive(2, "A+R:50,_:10")
            self.assertIn("set 2 A,R", made["link"].lines)
            self.assertIn("reset 2", made["link"].lines)
            with self.assertRaises(RuntimeError):     # (no game started yet)
                mp.pid_of(1)
            self.assertEqual(mp.player_of(2), 2)       # (no game: the start order)
            pids += [11, 22]
            self.assertEqual((mp.pid_of(1), mp.pid_of(2)), (11, 22))
            pids[:] = [22, 33]                         # (game 1 ended, a third started: no shift)
            self.assertEqual((mp.pid_of(2), mp.pid_of(3), mp.pid_of(1)), (22, 33, 11))
            # hs_mi.step routes inst_hs / with_inst_hs to MlPads.hs
            ran = []
            mp.hs = lambda n, argv, timeout=1800, player=None: (ran.append((n, argv)), (0, ["PASS"]))[1]

            class B:
                pass
            b = B()
            b.mi = mp
            r = hs_run.Runner({"kit": "k", "title": "t", "launches": []}, b, lambda m: None)
            ok, txt = hs_mi.step(r, "inst_hs", {"inst_hs": "lobby quick --mode coop", "inst": 2}, {}, {}, self.tmp)
            self.assertTrue(ok, txt)
            self.assertEqual(ran, [(2, ["lobby", "quick", "--mode", "coop"])])
            mp.check()
        finally:
            mp.stop()
        self.assertIn("quit", made["link"].lines)
        self.assertEqual(mp.bridges, {})

    def test_inst_stop(self):
        """The game goes by its own PID; the one started after it has its number and its pad."""
        mp, _, pids = self.make()
        killed = []

        def kill(pid):
            killed.append(pid)
            pids.remove(pid)
        mp.kill = kill
        pids += [11, 22]

        class B:
            mi = mp
        r = hs_run.Runner({"kit": "k", "title": "t", "launches": []}, B(), lambda m: None)
        ok, txt = hs_mi.step(r, "inst_stop", {"inst_stop": 2}, {}, {}, self.tmp)
        self.assertEqual((ok, txt, killed), (True, "inst_stop 2: instance 2 (pid 22) stopped", [22]))
        with self.assertRaisesRegex(RuntimeError, "not killing"):      # (gone: its PID may be another process's now)
            mp.stop_instance(2)
        with self.assertRaisesRegex(RuntimeError, "has started 1 game"):
            mp.stop_instance(3)
        self.assertEqual(killed, [22])

        def post():
            pids.append(33)
            return {"ok": True}
        self.assertEqual(mp.launch(2, post), {"ok": True})
        self.assertEqual((mp.pid_of(1), mp.pid_of(2)), (11, 33))
        mp.kill = lambda pid: None                                     # (a game that does not go: said, not passed over)
        with self.assertRaisesRegex(RuntimeError, "still runs"):
            mp.stop_instance(2)

    def test_refusals(self):
        mp, made, _ = self.make(slots_before=[1])
        with self.assertRaises(RuntimeError) as e:
            mp.start()
        self.assertIn("slot(s) 1", str(e.exception))
        self.assertNotIn("argv", made)                 # (padd.py never started beside another pad)
        mp, made, _ = self.make(xinput="slots 2,3")
        with self.assertRaises(RuntimeError) as e:
            mp.start()
        self.assertIn("not 1-2", str(e.exception))
        self.assertIsNone(mp.proc)                     # (stopped again)
        mp, made, _ = self.make(up_after=10 ** 6)
        with self.assertRaises(RuntimeError) as e:
            mp.start()
        self.assertIn("did not come up", str(e.exception))

    def test_four_games(self):
        """Four games: the 4th reads pad 4 in the background too (HOD_OWN_PADS), also when no other run is up."""
        import hs_setup
        for p in ("..", os.path.join("..", "modloader")):
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), p))
        import instances
        self.assertEqual(hs_run.validate(kit(dict(self.ML, ml_pads=4), [{"inst_pad": "R:60", "inst": 4}, {"inst_stop": 4}])), [])
        su = hs_setup.Setup(dict(self.ML, copy="game_mltest", ml_pads=4), os.path.join(self.tmp, "run"), lambda m: None)
        shared, own = hs_setup.shared_run, os.environ.pop("HOD_OWN_PADS", None)
        hs_setup.shared_run = lambda: False
        try:
            self.assertEqual(su.slot_env(), {})
            su.mlpads = type("Mp", (), {"n": 3, "slots_got": [1, 2, 3]})
            self.assertEqual(su.slot_env(), {})
            self.assertEqual(instances.own_pad(4), "4f")   # (what the 4th game would get)
            su.mlpads = type("Mp", (), {"n": 4, "slots_got": [1, 2, 3, 4]})
            os.environ.update(su.slot_env())
            self.assertEqual([instances.own_pad(n) for n in (1, 2, 3, 4)], ["1", "2", "3", "4"])
        finally:
            hs_setup.shared_run = shared
            os.environ.pop("HOD_OWN_PADS", None)
            if own is not None:
                os.environ["HOD_OWN_PADS"] = own

    def test_setup_own_pads(self):
        import hs_setup
        su = hs_setup.Setup({"copy": "game_mltest", "launch_by": "modloader", "ml_pads": 2},
                            os.path.join(self.tmp, "run"), lambda m: None)
        su.kit = os.path.join(self.tmp, "kit")
        p = su._own_pads_path()
        su._own_pads_on()
        self.assertTrue(json.load(open(p))["own_pads"])
        su._own_pads_back()
        self.assertFalse(os.path.exists(p))            # (there was none: removed again)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        old = '{"devices": {"1": ""}, "own_pads": false}'
        with open(p, "w") as f:
            f.write(old)
        su._own_pads_on()
        d = json.load(open(p))
        self.assertTrue(d["own_pads"])
        self.assertEqual(d["devices"], {"1": ""})
        stopped = []

        class Mp:
            pids = {1: 11, 2: 22}

            def heal_stop(self):
                pass

            def forget(self):
                self.pids = {}

            def stop(self):
                stopped.append(1)
        su.mlpads = Mp()
        su.stop(pads=False)                            # (a reuse launch next: pads kept, the old games forgotten)
        self.assertEqual(open(p).read(), old)          # (stop puts it back)
        self.assertEqual((su.mlpads.pids, stopped), ({}, []))
        su.stop()
        self.assertEqual((su.mlpads, stopped), (None, [1]))
        su.copy = os.path.join(self.tmp, "copy")       # (the kit Mod Loader's game logs are kept before the kit goes)
        ld = os.path.join(su.kit, "tools", "modloader", "loader_data")
        for sub in ("game_logs/1", "instances/2"):
            os.makedirs(os.path.join(ld, sub), exist_ok=True)
            with open(os.path.join(ld, sub, "harmonyrecomp.log"), "w") as f:
                f.write("[online] game messages: 1 sent\n")
        rec = os.path.join(su.copy, "user", "cache", "shaders", "shareable")   # (and the game's shader recording)
        os.makedirs(rec)
        for n in ("58410A7A.rtv.d3d12.xpso", "58410A7A.xsh", "other.bin"):
            with open(os.path.join(rec, n), "wb") as f:
                f.write(b"XEPS")
        su.keep_logs()
        self.assertEqual(sorted(os.listdir(os.path.join(su.run, "logs"))),
                         ["kit_game_logs_1_harmonyrecomp.log", "kit_instances_2_harmonyrecomp.log",
                          "user_cache_shaders_shareable_58410A7A.rtv.d3d12.xpso",
                          "user_cache_shaders_shareable_58410A7A.xsh"])
        plan = hs_setup.plan({"copy": "game_mltest", "source": "game_x", "launch_by": "modloader", "ml_pads": 2,
                              "env": {"HOD_R1_TYPES": "3"}})
        self.assertTrue(any("ml_pads" in x for x in plan) and any("HOD_R1_TYPES" in x for x in plan), plan)


class Tunnel(unittest.TestCase):
    """setup.instances.tunnel / env and the netem step (work/mi_harness.py --tunnel's set-up, offline)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hs_mi_tun_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def errs(self, k):
        return hs_run.validate(k)

    def test_validate(self):
        tun = {"instances": {"n": 3, "tunnel": True, "env": {"HOD_DEV_FEATURES": "netprobe"}}}
        good = [{"netem": {}}, {"netem": {"seed": 2, "default": {"delay_ms": 25, "loss": 0.05},
                                          "links": {"1>2": {"loss": 0.1}}}},
                {"netem": "work/x/loss5.json"}, {"inst_hs": "lobby quick --mode coop", "inst": 2}]
        self.assertEqual(self.errs(kit(tun, good)), [])
        self.assertEqual(self.errs(kit({"instances": {"n": 2, "env": {"A": "1"}}}, [{"windows": 1}])), [])
        lv = {"json": "a", "chapter": 33}
        cases = [
            ({"instances": {"n": 2}}, [{"netem": {}}], "netem needs setup.instances.tunnel"),
            ({}, [{"netem": {}}], "needs a launch with setup.instances"),
            (tun, [{"netem": {"default": {"loss": 2}}}], "loss must be a number"),
            (tun, [{"netem": {"default": {"lag": 1}}}], "unknown key 'lag'"),
            (tun, [{"netem": {"links": {"1-2": {}}}}], "source>target"),
            (tun, [{"netem": 5}], "netem is a profile object"),
            (tun, [{"netem": "loss.txt"}], "netem is a profile object or a .json"),
            (tun, [{"netem": {}, "with_inst_hs": {"2": "status"}}], "with_inst_hs goes only"),
            ({"instances": {"n": 2, "tunnel": "yes"}}, [{"windows": 1}], "tunnel is true or false"),
            ({"instances": {"n": 2, "tunnel": True, "override": {"n": 2}}}, [{"windows": 1}], "does not go with override"),
            ({"instances": {"n": 2, "tunnel": True}, "netplay": {"when": "make"}}, [{"windows": 1}],
             "setup.netplay does not go with setup.instances.tunnel"),
            ({"instances": {"n": 2, "tunnel": True}, "level": lv, "netplay": {"when": "after_start"}},
             [{"windows": 1}], "refuses an online room"),
            ({"instances": {"n": 2, "env": {"A": 1}}}, [{"windows": 1}], "instances.env is"),
            ({"instances": {"n": 2, "env": ["A=1"]}}, [{"windows": 1}], "instances.env is"),
            ({"instances": {"n": 2, "env": {"HOD_TUNNEL_NETEM": "x"}}}, [{"windows": 1}], "set by the stack"),
            ({"instances": {"n": 2, "env": {"HOD_START_NOACTIVATE": "0"}}}, [{"windows": 1}], "set by the stack"),
        ]
        for setup, steps, want in cases:
            errs = self.errs(kit(setup, steps))
            self.assertTrue(any(want in e for e in errs), (setup, steps, errs))

    def _kit_netem(self, h, text="class LocalSteam:\n    pass\n"):
        h.m.KIT = os.path.join(self.tmp, "kit")
        d = os.path.join(h.m.KIT, "tools", "modloader")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "netem.py"), "w") as f:
            f.write(text)

    def test_env_without_tunnel(self):
        su, h, win, ran = make_setup(self.tmp, n=2, env={"HOD_TEST_VAR": "netprobe"})
        su.prepare()
        su.pads()
        self.assertEqual(h.m.ml_env, {"HOD_LISTEN": "127.0.0.1", "HOD_LOG_FULL": "1", "HOD_TEST_VAR": "netprobe"})
        self.assertEqual(h.m.ml_start.__func__, FakeMictl.ml_start)      # (the wrapper is taken away again)
        self.assertFalse(h.tunnel)
        su.start()
        self.assertEqual(h.calls[:4], ["preflight", "stack", "start 1", "start 2"])   # (Play / Start Instance)
        self.assertEqual(h.m.posts, [])
        self.assertFalse(os.path.exists(su.netem_path))

    def test_tunnel_flow(self):
        su, h, win, ran = make_setup(self.tmp, n=3, tunnel=True, env={"HOD_TEST_VAR": "netprobe"})
        self._kit_netem(h)
        su.prepare()
        su.pads()
        self.assertEqual(h.m.ml_env, {"HOD_LISTEN": "127.0.0.1", "HOD_LOG_FULL": "1", "HOD_TEST_VAR": "netprobe", "HOD_FAKE_STEAM": "1",
                                      "HOD_TUNNEL_NETEM": su.netem_path})
        self.assertTrue(os.path.isabs(su.netem_path) and su.netem_path.endswith(os.path.join("L1", "netem.json")))
        with open(su.netem_path) as f:
            self.assertEqual(json.load(f), {})                            # (conditions off until a netem step)
        self.assertEqual(su.start(), 501)
        self.assertNotIn("start 1", h.calls)                              # (no Play / Start Instance: the loader's room)
        self.assertEqual([p for p, _ in h.m.posts if p != "/api/online/state"],
                         ["/api/online/host", "/api/online/steady", "/api/online/launch", "/api/online/guest",
                          "/api/online/guest"])
        self.assertIn(("/api/online/steady", {"on": True}), h.m.posts)
        self.assertEqual(sorted(su.pids), [1, 2, 3])
        # the netem step: written whole (no temp file left), then off again
        prof = {"seed": 3, "default": {"delay_ms": 25, "loss": 0.05}}
        txt = su.set_netem(prof)
        self.assertIn('"loss": 0.05', txt)
        with open(su.netem_path) as f:
            self.assertEqual(json.load(f), prof)
        self.assertFalse(os.path.exists(su.netem_path + ".tmp"))
        with self.assertRaises(RuntimeError):
            su.set_netem({"default": {"loss": 5}})
        with open(su.netem_path) as f:
            self.assertEqual(json.load(f), prof)                          # (a bad profile is never written)
        su.set_netem({})
        # stop: the games by PID, then the loader leaves the room, then the stack
        su.stop()
        self.assertEqual(h.m.posts[-1][0], "/api/online/leave")
        self.assertEqual(sorted(h.m.killed), [(501, False), (502, False), (503, False)])
        self.assertEqual(h.calls[-1], "stop")

    def test_tunnel_refusals(self):
        su, h, win, ran = make_setup(self.tmp, n=2, tunnel=True)
        self._kit_netem(h, "# an older Mod Loader: no fake Steam\n")
        su.prepare()
        with self.assertRaises(RuntimeError) as e:
            su.pads()
        self.assertIn("LocalSteam", str(e.exception))
        su, h, win, ran = make_setup(self.tmp, n=2, tunnel=True)
        self._kit_netem(h)
        su.prepare()
        su.pads()
        h.m.post_fail = {"/api/online/guest"}
        with self.assertRaises(RuntimeError) as e:
            su.start()
        self.assertIn("refused", str(e.exception))
        su2, h2, _w, _r = make_setup(self.tmp, n=2)
        with self.assertRaises(RuntimeError):
            su2.set_netem({})                                             # (no tunnel: nothing reads the file)

    def test_plain_hs_step_uses_host_slot(self):
        """A plain hs step of a multi-instance launch runs as instance 1's own slot (online p9), then puts it back."""
        class Be:
            player = 1

            def __init__(self):
                self.seen = []

            def hs(self, argv):
                self.seen.append(self.player)
                return 0, ["PASS"]

        class Mi:
            def player_of(self, n):
                return 9 if n == 1 else None
        be = Be()
        be.mi = Mi()
        r = hs_run.Runner({"kit": "k", "title": "t", "launches": []}, be, lambda m: None)
        ok, _txt = r.step({"hs": "walk --to 10"}, {}, {}, self.tmp)
        self.assertTrue(ok)
        self.assertEqual(be.seen, [9])
        self.assertEqual((be.player, r.player), (1, 1))                   # (put back after the step)
        r.step({"hs": "status", "player": 2}, {}, {}, self.tmp)
        self.assertEqual(be.seen[-1], 1)                                  # (an explicit player: left as it is)
        be.mi = None
        r.step({"hs": "status"}, {}, {}, self.tmp)
        self.assertEqual(be.seen[-1], 1)                                  # (one game: as before)

    def test_press_until_wait_read_watch_use_host_slot(self):
        """press_until, wait, read and watch steps of a multi-instance launch also run as instance 1's own slot
        [T-sense-mi-host-slot-steps]."""
        class Be:
            player = 1

            def __init__(self):
                self.seen = []

            def hs(self, argv):
                self.seen.append((argv[0], self.player))
                return 0, ["PASS"]

            def press(self, btn, ms):
                pass

            pad_seq = box_pad = box_hs = staticmethod(lambda x: None)

            def sleep(self, s):
                pass

            def now(self):
                return 0.0

        class Mi:
            def player_of(self, n):
                return 9 if n == 1 else None
        be = Be()
        be.mi = Mi()
        r = hs_run.Runner({"kit": "k", "title": "t", "launches": []}, be, lambda m: None)
        got = []
        r.read = lambda st: got.append(st.get("player", r.player)) or {"x": 1}
        r._watch = lambda st, end, every, outl, t0: got.append(st.get("player", r.player)) or [{"x": 1}]
        self.assertTrue(r.step({"wait": "title"}, {}, {}, self.tmp)[0])
        self.assertTrue(r.step({"press": "A", "until": "title"}, {}, {}, self.tmp)[0])
        self.assertEqual(be.seen, [("wait", 9), ("wait", 9), ("wait", 9)])
        self.assertTrue(r.step({"read": "status"}, {}, {}, self.tmp)[0])
        self.assertTrue(r.step({"watch": "status", "seconds": 0}, {}, {}, self.tmp)[0])
        self.assertEqual(got, [9, 9])
        self.assertEqual((be.player, r.player), (1, 1))
        be.seen.clear()
        got.clear()
        r.step({"watch": "status", "seconds": 0, "player": 10}, {}, {}, self.tmp)    # (what hs_mi.step passes on for "inst": 2)
        self.assertEqual(got, [10])
        r.step({"wait": "title", "player": 2}, {}, {}, self.tmp)
        self.assertEqual(be.seen[-1], ("wait", 1))                        # (an explicit player: left as it is)

    def test_wide_maps_kit_check(self):
        """Enhanced Level Editor Features in instances.mods: a kit Mod Loader from before wide-maps is refused."""
        def kit_ml(h, text):
            h.m.KIT = os.path.join(self.tmp, "kitw")
            d = os.path.join(h.m.KIT, "tools", "modloader")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "modloader.py"), "w") as f:
                f.write(text)
        mods = {"collision-shapes": {"enabled": True}}
        su, h, win, ran = make_setup(self.tmp, n=2, mods=mods)
        kit_ml(h, "# an older Mod Loader\n")
        su.prepare()
        with self.assertRaises(RuntimeError) as e:
            su.pads()
        self.assertIn("wide-maps", str(e.exception))
        su, h, win, ran = make_setup(self.tmp, n=2, mods=mods)
        kit_ml(h, 'WIDE_MAPS_ID = "wide-maps"\n')
        su.prepare()
        su.pads()                                                         # (a current kit: no refusal)
        su, h, win, ran = make_setup(self.tmp, n=2, mods={"collision-shapes": {"enabled": False}})
        kit_ml(h, "# an older Mod Loader\n")
        su.prepare()
        su.pads()                                                         # (the mod off: not checked)

    def test_netem_step_through_runner(self):
        su, h, win, ran = make_setup(self.tmp, n=2, tunnel=True)
        self._kit_netem(h)
        su.prepare()
        su.pads()
        su.start()
        prof_file = os.path.join(self.tmp, "loss10.json")
        with open(prof_file, "w") as f:
            json.dump({"default": {"delay_ms": 25, "loss": 0.1}}, f)
        be = hs_run.SimBackend(self.tmp)
        be.mi = su
        steps = [{"netem": {"default": {"loss": 0.05}}, "as": "n1"}, {"netem": prof_file, "as": "n2"}]
        c = {"id": "NE1", "title": "t", "steps": steps,
             "expect": [{"expr": "n1['default']['loss'] == 0.05 and n2['default']['loss'] == 0.1"}]}
        k = {"kit": "k", "title": "t", "launches": [{"id": "L1", "setup": su.s, "cases": [c]}]}
        self.assertEqual(hs_run.validate(k), [])
        out = []
        r = hs_run.Runner(dict(k, _path=os.path.join(self.tmp, "k.json")), be, out.append)
        self.assertEqual(r.run_case(c, r.mark(), self.tmp)[0], "PASS", "\n".join(out))
        with open(su.netem_path) as f:
            self.assertEqual(json.load(f)["default"], {"delay_ms": 25, "loss": 0.1})
        su.stop()

    def test_plan(self):
        txt = "\n".join(hs_mi.plan({"instances": {"n": 2, "tunnel": True, "env": {"HOD_DEV_FEATURES": "netprobe"}}}))
        self.assertIn("Steam tunnel test room (no room server)", txt)
        self.assertIn("instance 2: Mod Loader \"Add a local guest\"", txt)
        self.assertIn("HOD_DEV_FEATURES=netprobe", txt)
        self.assertIn("leaves the test room", txt)


class Setup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hs_mi_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_keep_alive(self):
        """setup.keep_alive with instances: packed into the kit's store, enabled for every instance, counted per
        instance at stop, taken out at remove; a dead run's leftover of that name is replaced."""
        import zipfile
        import hs_setup
        su, h, win, ran = make_setup(self.tmp, n=2)
        logs = []
        su.log = logs.append
        su.s["keep_alive"] = {"every_s": 0.5}
        store = os.path.join(h.m.LDATA, "hodmods")
        os.makedirs(store)
        dst = os.path.join(store, hs_mi.KEEP_ALIVE_FILE)
        with open(dst, "wb") as f:
            f.write(b"old")
        self.assertTrue(any("keep_alive" in x for x in hs_mi.plan(su.s)))
        su.prepare()
        self.assertIn(dst, su.hodmods_in)
        with zipfile.ZipFile(dst) as z:
            names = z.namelist()
            man = json.loads(z.read("hodmod.json"))
            lua = [z.read(x).decode() for x in names if x.endswith("main.lua")]
        self.assertEqual(man["id"], hs_setup.KEEP_ALIVE_ID)
        self.assertTrue(lua and "local EVERY_S = 0.5" in lua[0], names)
        self.assertTrue(any("replaced" in x for x in logs), logs)
        su.pads()
        su.start()
        self.assertEqual(h.mods, {"charlotte-jump-kick": {"enabled": True}, hs_setup.KEEP_ALIVE_ID: {"enabled": True}})
        with open(h.log_path(1, "proxy"), "w") as f:
            f.write("keep_alive on: heal every 30 ticks\nkeep_alive heal +5 (1 of 6)\nkeep_alive saved: hit 9\n")
        su.stop()
        self.assertIn("keep_alive instance 1: on, 1 heals, 1 killing hits cut", logs)
        self.assertTrue(any(x.startswith("keep_alive instance 2: NOT SEEN") for x in logs), logs)
        su.remove()
        self.assertFalse(os.path.exists(dst))

    def test_keep_alive_off(self):
        su, h, win, ran = make_setup(self.tmp, n=2)
        su.s["keep_alive"] = False
        su.prepare()
        su.pads()
        su.start()
        self.assertEqual(h.mods, {"charlotte-jump-kick": {"enabled": True}})
        self.assertFalse(os.path.exists(os.path.join(h.m.LDATA, "hodmods", hs_mi.KEEP_ALIVE_FILE)))

    def test_flow(self):
        su, h, win, ran = make_setup(self.tmp, n=4)
        su.prepare()
        su.make()
        su.level()
        su.mods()
        su.pads()
        self.assertEqual(sorted(su.bridges), [1, 2, 3, 4])
        pid = su.start()
        self.assertEqual(pid, 501)
        self.assertEqual(h.mods, {"charlotte-jump-kick": {"enabled": True}})
        self.assertEqual(h.calls[:6], ["preflight", "stack", "start 1", "start 2", "start 3", "start 4"])
        self.assertEqual(win.tiled, 1)
        self.assertEqual(su.fg_seen, {1: False, 2: True, 3: False, 4: False})
        lg = su.logs()
        self.assertEqual(lg["proxy"], lg["inst1_proxy"])
        self.assertTrue(lg["inst4_game"].endswith("inst4_game.log"))
        self.assertEqual(lg["room"], h.server_log)      # (the room server's log: member counts)
        self.assertTrue(hs_run.INST_LOG_RE.match("room"))
        # windows: instance 2 in front, instance 3 black, clocks on 1 and 2 only
        win.clocks = {501: 10.0, 502: 20.0}
        win.black = {1003}
        w = su.windows(5, "nf", self.tmp)
        self.assertTrue(w[2]["fg"] and not w[1]["fg"])
        self.assertTrue(w[1]["lit"] and not w[3]["lit"])
        self.assertEqual((w[1]["fps"], w[3]["fps"]), (12.0, None))   # (clock +1 s over 5 s: 12 game frames/s)
        self.assertEqual(w[0]["blank"], [3])
        self.assertEqual(w[4]["local_slot"], 4)
        self.assertTrue(w[2]["started_fg"])
        # hs on instance 4: refused until its proxy shows owner mode, then a subprocess with its bridge + PID
        with self.assertRaises(RuntimeError):
            su.hs(4, ["status"])
        with open(h.log_path(4, "proxy"), "w") as f:
            f.write(OWNER_LINE % 4)
        rc, lines = su.hs(4, ["status"])
        self.assertEqual(rc, 0)
        cmd = ran[-1]
        self.assertEqual(cmd[cmd.index("--pid") + 1], "504")
        self.assertEqual(cmd[cmd.index("--pad") + 1], su.pad_addr(4))
        self.assertEqual(cmd[cmd.index("--player") + 1], "4")
        # drive instance 4: owner block first, then pad 4
        su.drive(4, "A:100,_:50")
        self.assertIn("owner 4 4", h.pad.lines)
        self.assertIn("set 4 A", h.pad.lines)
        # (the bridge thread sends "owner 4 4" + "reset 4" when drive(4)'s connection closes, a moment after drive returns,
        # in more than one burst: wait until the lines end with that reset and stay quiet, or they land after the clear
        # [T-sense-test-flow-flaky])
        deadline, quiet_since, seen = time.time() + 5, time.time(), -1
        while time.time() < deadline:
            if len(h.pad.lines) != seen:
                seen, quiet_since = len(h.pad.lines), time.time()
            elif h.pad.lines[-1:] == ["reset 4"] and time.time() - quiet_since >= 0.3:
                break
            time.sleep(0.01)
        self.assertEqual(h.pad.lines[-1:], ["reset 4"])
        h.pad.lines.clear()
        su.drive(2, "D+A:100")
        self.assertEqual(h.pad.lines[:1], ["set 2 A,D"])
        # stop: every started PID by PID (no tree), then the stack
        su.stop(pads=True)
        self.assertEqual(sorted(h.m.killed), [(501, False), (502, False), (503, False), (504, False)])
        self.assertEqual(h.calls[-2:], ["collect", "stop"])
        self.assertEqual(su.bridges, {})

    def test_refusals(self):
        su, h, win, ran = make_setup(self.tmp, n=2)
        su.probe = lambda: "ok"
        with self.assertRaises(RuntimeError):     # (hodsense's one-pad daemon up: XInput slot order would be wrong)
            su.prepare()
        win.wins, win.pid = {1: 1001}, {1001: 777}  # (a game_mi process that is not ours)
        su.stop()                                  # (prepare failed: nothing is stopped, not even by PID)
        self.assertEqual((h.m.killed, h.calls), ([], []))
        hs_mi.MiSetup({"instances": {"n": 2}}, os.path.join(self.tmp, "L0"), log=lambda m: None).stop()   # (no harness)
        su, h, win, ran = make_setup(self.tmp, n=3)
        su.prepare()
        su.pads()
        h.fail_start = {2}
        with self.assertRaises(RuntimeError):
            su.start()
        su.stop(pads=False)
        self.assertEqual(h.m.killed, [(501, False)])    # (instance 1 was up: stopped by its PID)
        self.assertNotIn("stop", h.calls)                 # (pads=False: the stack stays)

    def test_level(self):
        su, h, win, ran = make_setup(self.tmp, n=2)
        su.s["level"] = {"json": "work/x/l.json", "name": "zz_l"}
        lvl = FakeLevel(20)
        su.kitlevel = lvl
        with self.assertRaises(RuntimeError):      # (before prepare: never an install)
            su.level()
        self.assertEqual(lvl.calls, [])
        su.prepare()
        self.assertEqual(su.level(), 20)
        su.pads()
        su.start()
        self.assertEqual(h.calls[:4], ["preflight", "stack", "start 1", "start 2"])   # (the level went in before both)
        rows = [(1, "st1")] * 11 + [(20, "zz_l"), (14, "other")]
        win.stages = {501: {"pos": 11, "rows": rows}, 502: {"pos": 12, "rows": rows}}
        w = su.windows(0)
        self.assertEqual((w[1]["chapter"], w[1]["stage_name"], w[1]["on_level"], w[1]["level_listed"]),
                         (20, "zz_l", True, True))
        self.assertEqual((w[2]["chapter"], w[2]["on_level"], w[2]["level_listed"]), (14, False, True))
        win.stages = {501: "raise", 502: {"pos": 40, "rows": rows[:11]}}
        w = su.windows(0)
        self.assertEqual((w[1]["chapter"], w[1]["on_level"], w[1]["level_listed"]), (None, False, False))
        self.assertEqual((w[2]["stage_pos"], w[2]["chapter"], w[2]["on_level"]), (40, None, False))
        su.stop()
        su.remove()
        self.assertEqual(lvl.calls, [("install", "work/x/l.json"), ("uninstall",)])
        su.remove()                                 # (twice: nothing more to take out)
        self.assertEqual(len(lvl.calls), 2)
        # no level: the chapter fields are there, level_* None
        su, h, win, ran = make_setup(self.tmp, n=2)
        su.prepare()
        self.assertIsNone(su.level())
        su.pads()
        su.start()
        w = su.windows(0)
        self.assertEqual((w[1]["on_level"], w[1]["level_listed"], w[1]["chapter"]), (None, None, None))
        su.stop()
        su.remove()
        self.assertIsNone(su.kitlevel)

    def test_netplay_around_play(self):
        game = os.path.join(self.tmp, "game_mi")
        os.makedirs(game)
        toml = os.path.join(game, "harmonyrecomp.toml")
        orig = b"netplay_enabled = true\r\nnetplay_name = \"MI host\"\r\n[video]\r\nfullscreen = false\r\n"
        with open(toml, "wb") as f:
            f.write(orig)
        seen = {}
        su, h, win, ran = make_setup(self.tmp, n=3)
        h.m.GAME = game
        real = h.start_instance

        def start(k):     # (what each instance's start finds in game_mi's toml)
            seen[k] = open(toml, "rb").read()
            return real(k)
        h.start_instance = start
        su.s["netplay"] = {"enabled": True, "name": "hs host", "when": "after_start"}
        su.prepare()
        su.netplay()                               # (hs_run's make call: nothing yet, the stack comes first)
        self.assertEqual(open(toml, "rb").read(), orig)
        su.pads()
        su.start()
        self.assertIn(b"netplay_enabled = false\r\n", seen[1])          # (Play: offline, start_setup's check passes)
        self.assertIn(b'netplay_name = "MI host"', seen[1])
        for k in (2, 3):                                                   # (on again before Start Instance 2)
            self.assertIn(b"netplay_enabled = true\r\n", seen[k])
            self.assertIn(b'netplay_name = "hs host"', seen[k])
            self.assertTrue(seen[k].endswith(b"[video]\r\nfullscreen = false\r\n"))   # (top-level keys only, CRLF kept)
        self.assertTrue(os.path.isfile(toml + ".hodsense_bak"))
        su.stop()
        su.remove()
        self.assertEqual(open(toml, "rb").read(), orig)
        self.assertFalse(os.path.exists(toml + ".hodsense_bak"))
        # "when": "make" (the default): the lines before Play, nothing after
        seen.clear()
        su, h, win, ran = make_setup(self.tmp, n=2)
        h.m.GAME = game
        real2 = h.start_instance
        h.start_instance = lambda k: (seen.__setitem__(k, open(toml, "rb").read()), real2(k))[1]
        su.s["netplay"] = {"enabled": False}
        su.prepare()
        su.pads()
        su.start()
        self.assertIn(b"netplay_enabled = false", seen[1])
        self.assertEqual(seen[1], seen[2])
        # a run that died with the backup still there: the next prepare puts it back first
        su.stop()
        su2, h2, _, _ = make_setup(self.tmp, n=2)
        h2.m.GAME = game
        su2.prepare()
        self.assertEqual(open(toml, "rb").read(), orig)
        self.assertFalse(os.path.exists(toml + ".hodsense_bak"))
        # never anything but a game_mi copy
        su3, h3, _, _ = make_setup(self.tmp, n=2)
        other = os.path.join(self.tmp, "game")
        os.makedirs(other)
        with open(os.path.join(other, "harmonyrecomp.toml"), "wb") as f:
            f.write(orig)
        h3.m.GAME = other
        su3.s["netplay"] = {"when": "after_start"}
        su3.prepare()
        su3.pads()
        with self.assertRaises(RuntimeError):
            su3.start()
        self.assertEqual(open(os.path.join(other, "harmonyrecomp.toml"), "rb").read(), orig)
        self.assertNotIn("start 1", h3.calls)

    def test_stage_long_list(self):
        import struct
        base = 0x41000000

        def game(n, pos, run):   # (n entries: chapter 1000 + i, in a fake guest memory)
            mem = bytearray(0x10000)
            mgr, lst, ents, name = 0x100, 0x1000, 0x4000, 0x200
            put = lambda a, v: struct.pack_into(">I", mem, a, v)  # noqa: E731
            put(mgr + hs_mi.MGR_INDEX, run)
            put(mgr + 0xCC, base + lst)
            put(mgr + 0xD0, base + lst + 4 * n)
            mem[name:name + 4] = b"abc\0"
            for i in range(n):
                put(lst + 4 * i, base + ents + 0x20 * i)
                put(ents + 0x20 * i, 1000 + i)
                put(ents + 0x20 * i + 0x10, base + name)

            class M:
                @staticmethod
                def read(a, k):
                    if a == hs_mi.SEL_STAGE:
                        return bytes([pos])
                    if a == hs_mi.STAGE_MGR:
                        return struct.pack(">I", base + mgr)
                    return bytes(mem[a - base:a - base + k]) if base <= a < base + len(mem) else None
            w = hs_mi.Win32(None)
            w._mem = lambda pid: M
            return w.stage(1)
        idle = hs_mi.IDLE_INDEX
        s = game(150, 140, 140)   # (more than the 128 it took before)
        self.assertEqual((len(s["rows"]), s["rows"][149], s["pos"]), (150, (1149, "abc"), 140))
        self.assertTrue(hs_mi.stage_facts(s, 1140)["on_level"])
        self.assertEqual(game(256, 255, 255)["pos"], 255)
        s = game(1100, 255, 1050)   # (a position past the byte; the list goes over a page's end)
        self.assertEqual((len(s["rows"]), s["pos"]), (1100, 1050))
        self.assertTrue(hs_mi.stage_facts(s, 2050)["on_level"])
        s = game(300, 255, idle)    # (in the lobby: not known, never chapter 1255)
        self.assertEqual((s["pos"], s["run"]), (None, None))
        self.assertFalse(hs_mi.stage_facts(s, 1255)["on_level"])
        self.assertEqual(game(300, 7, idle)["pos"], 7)

    def test_stage_facts(self):
        self.assertEqual(hs_mi.stage_facts(None, None)["on_level"], None)
        f = hs_mi.stage_facts({"pos": 0, "rows": [(21, "a")]}, 21)
        self.assertEqual((f["chapter"], f["stage_name"], f["chapters"], f["on_level"]), (21, "a", [21], True))
        self.assertFalse(hs_mi.stage_facts({"pos": None, "rows": [(21, "a")]}, 21)["on_level"])
        # Survival on a build with "survival-chapters": the chosen position runs
        f = hs_mi.stage_facts({"pos": 1, "rows": [(1, "stage00_00"), (21, "stage21_00")], "run": 1}, 21)
        self.assertEqual((f["on_level"], f["run_name"], f["on_run_level"]), (True, "stage21_00", True))
        # an older one: +0xFC3 still says chapter 1, the running index 0 holds the arena (swapped in by survival-arena)
        f = hs_mi.stage_facts({"pos": 1, "rows": [(21, "stage21_00"), (1, "stage00_00")], "run": 0}, 21)
        self.assertEqual((f["on_level"], f["run_chapter"], f["run_name"], f["on_run_level"]), (False, 21, "stage21_00", True))
        f = hs_mi.stage_facts({"pos": 0, "rows": [(1, "stage00_00"), (21, "s")], "run": 0}, 21)   # (stock Survival)
        self.assertFalse(f["on_run_level"])
        self.assertFalse(hs_mi.stage_facts({"pos": 0, "rows": [(21, "s")], "run": None}, 21)["on_run_level"])
        self.assertIsNone(hs_mi.stage_facts({"pos": 0, "rows": [(21, "s")], "run": 0}, None)["on_run_level"])

    def test_stale_entries(self):
        import zipfile

        def pack(name, eid, surv):
            p = os.path.join(self.tmp, name)
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("manifest.json", json.dumps({"editor_id": eid}))
                if surv:
                    z.writestr(hs_mi.SURV_SETS[0], b"x")
            return p
        here = os.path.join(self.tmp, "kit", "chapters", "zz_survival_check-zzsurvcheck.hodchapter")
        old = pack("zz_survival_check-zzsurvcheck.hodchapter", "zzsurvcheck", True)    # (the 12-05 test's export)
        other = pack("zz_b-zzsurvb.hodchapter", "zzsurvb", True)                        # (another zz test arena)
        renamed = pack("x.hodchapter", "zzsurvcheck", True)                             # (same id, other file name)
        user = pack("Catacombs.hodchapter", "mwld", False)                              # (a real chapter: stays)
        user_arena = pack("arena.hodchapter", "myarena", True)                          # (a non-test arena: stays)
        mods = [{"id": "a", "path": old, "installed": {"chapter": 14}},
                {"id": "b", "path": other, "installed": {"chapter": 15}},
                {"id": "b2", "path": other.replace("zzsurvb", "zzsurvc"), "installed": None},   # (file gone)
                {"id": "c", "path": renamed, "installed": None},
                {"id": "d", "path": user, "installed": {"chapter": 16}},
                {"id": "e", "path": user_arena, "installed": {"chapter": 17}}]
        got = {m["id"]: why for m, why in hs_mi.stale_entries(mods, here, "zzsurvcheck", True)}
        self.assertEqual(set(got), {"a", "b", "c"}, got)
        self.assertIn("file name", got["a"])
        self.assertIn("zz test", got["b"])
        self.assertIn("level id", got["c"])
        # not an arena: other zz arenas are not touched
        self.assertEqual({m["id"] for m, _ in hs_mi.stale_entries(mods, here, "zzsurvcheck", False)}, {"a", "c"})
        self.assertEqual(hs_mi._pack(os.path.join(self.tmp, "none.hodchapter")), (None, False))

    def test_kitlevel(self):
        import hs_setup
        saved_path, saved_mods, saved_pe = list(sys.path), dict(sys.modules), hs_setup._pefile
        kit, game = fake_kit(self.tmp)
        lj = os.path.join(self.tmp, "l.json")
        with open(lj, "w") as f:
            json.dump({"id": "zzl", "name": "zz_l", "title": "L"}, f)
        logs = []
        hs_setup._pefile = lambda: None
        try:
            # refusal: a folder that is not a game_mi copy (never the install)
            bad = hs_mi.KitLevel(kit, os.path.join(self.tmp, "game"), logs.append)
            with self.assertRaises(RuntimeError):
                bad.install({"json": lj})
            # a leftover of an earlier run (same export path, installed as chapter 12) is taken out first
            ml_state = os.path.join(kit, "tools", "modloader", "state.json")
            old = os.path.join(kit, "chapters", "zz_mi-zzmi.hodchapter")
            os.makedirs(os.path.join(game, "user", "0000000000000000", "HoDMod_12"))
            with open(ml_state, "w") as f:
                json.dump({"mods": [{"id": "old1", "path": old}], "inst": {"old1": 12}}, f)
            kl = hs_mi.KitLevel(kit, game, logs.append)
            ch = kl.install({"json": lj, "id": "zzmi", "name": "zz_mi"})
            self.assertEqual(ch, 12)                    # (first free: 12, the leftover's, now free again)
            self.assertTrue(any("leftover" in x for x in logs), logs)
            st = json.load(open(ml_state))
            self.assertEqual(st["inst"], {kl.entry: 12})
            self.assertTrue(os.path.isfile(old) and os.path.isfile(os.path.join(kit, "projects", "zz_mi.json")))
            self.assertTrue(os.path.isdir(os.path.join(game, "user", "0000000000000000", "HoDMod_12")))
            kl.uninstall()
            st = json.load(open(ml_state))
            self.assertEqual((st["inst"], st["mods"]), ({}, []))
            self.assertFalse(os.path.exists(old) or os.path.exists(os.path.join(kit, "projects", "zz_mi.json")))
            self.assertFalse(os.path.exists(os.path.join(game, "user", "0000000000000000", "HoDMod_12")))
            kl.uninstall()                              # (again: nothing to do)
            # another kit's chapter is set aside for the run and put back after
            other = os.path.join(game, "user", "0000000000000000", "HoDMod_20")
            os.makedirs(other)
            kl = hs_mi.KitLevel(kit, game, logs.append)
            kl.install({"json": lj})
            self.assertFalse(os.path.exists(other))
            kl.uninstall()
            self.assertTrue(os.path.isdir(other))
            os.rmdir(other)
            # a chapter given by the kit
            kl = hs_mi.KitLevel(kit, game, logs.append)
            self.assertEqual(kl.install({"json": lj, "chapter": 25}), 25)
            kl.uninstall()
            # chapter 33: refused by an older kit Mod Loader (no top_chapter) and by one whose proxy lacks "chapters"
            ml = sys.modules["modloader.modloader"]
            kl = hs_mi.KitLevel(kit, game, logs.append)
            with self.assertRaises(RuntimeError) as cm:
                kl.install({"json": lj, "chapter": 33})
            self.assertIn("older Mod Loader", str(cm.exception))
            kl.uninstall()
            ml.top_chapter = lambda: 32
            kl = hs_mi.KitLevel(kit, game, logs.append)
            with self.assertRaises(RuntimeError) as cm:
                kl.install({"json": lj, "chapter": 33})
            self.assertIn("no chapters feature", str(cm.exception))
            kl.uninstall()
            ml.TOP, ml.top_chapter = 99, lambda: 99
            kl = hs_mi.KitLevel(kit, game, logs.append)
            self.assertEqual(kl.install({"json": lj, "chapter": 33}), 33)
            self.assertTrue(os.path.isdir(os.path.join(game, "user", "0000000000000000", "HoDMod_33")))
            kl.uninstall()
            self.assertFalse(os.path.exists(os.path.join(game, "user", "0000000000000000", "HoDMod_33")))
            del ml.top_chapter
            ml.TOP = 32
            # level.modules: a clone's built module copied into the kit's store before the export; a missing one stops it
            kl = hs_mi.KitLevel(kit, game, logs.append)
            with self.assertRaises(RuntimeError) as cm:
                kl.install({"json": lj, "modules": ["DLL_QQQQ9"]})
            self.assertIn("no built module", str(cm.exception))
            if os.path.isdir(os.path.join(hs_mi.REPO, "projects", "enemymods", "DLL_ABBAT")):
                kl = hs_mi.KitLevel(kit, game, logs.append)
                kl.install({"json": lj, "modules": ["DLL_ABBAT"]})
                self.assertTrue(os.path.isdir(os.path.join(kit, "projects", "enemymods", "DLL_ABBAT", "harmonyrecomp")))
                kl.uninstall()
            # a Survival arena: an older export of the same level elsewhere (the 12-05 leftover, chapter 14) is
            # forgotten (its file stays); a non-test arena still installed stops the install
            import zipfile
            sj = os.path.join(self.tmp, "s.json")
            with open(sj, "w") as f:
                json.dump({"id": "zzsurv", "name": "zz_surv", "title": "S", "survival": {}}, f)
            elsewhere = os.path.join(self.tmp, "zz_surv-zzsurv.hodchapter")
            with zipfile.ZipFile(elsewhere, "w") as z:
                z.writestr("manifest.json", json.dumps({"editor_id": "zzsurv"}))
                z.writestr(hs_mi.SURV_SETS[0], b"x")
            os.makedirs(os.path.join(game, "user", "0000000000000000", "HoDMod_14"))
            with open(ml_state, "w") as f:
                json.dump({"mods": [{"id": "lo", "path": elsewhere}], "inst": {"lo": 14}}, f)
            logs[:] = []
            kl = hs_mi.KitLevel(kit, game, logs.append)
            self.assertEqual(kl.install({"json": sj}), 12)
            self.assertTrue(any("leftover" in x and "lo" in x for x in logs), logs)
            self.assertTrue(os.path.isfile(elsewhere))
            self.assertFalse(os.path.exists(os.path.join(game, "user", "0000000000000000", "HoDMod_14")))
            self.assertEqual([m["id"] for m in json.load(open(ml_state))["mods"]], [kl.entry])
            kl.uninstall()
            arena2 = os.path.join(self.tmp, "arena.hodchapter")
            with zipfile.ZipFile(arena2, "w") as z:
                z.writestr("manifest.json", json.dumps({"editor_id": "myarena"}))
                z.writestr(hs_mi.SURV_SETS[1], b"x")
            os.makedirs(os.path.join(game, "user", "0000000000000000", "HoDMod_15"))
            with open(ml_state, "w") as f:
                json.dump({"mods": [{"id": "ua", "path": arena2}], "inst": {"ua": 15}}, f)
            kl = hs_mi.KitLevel(kit, game, logs.append)
            with self.assertRaises(RuntimeError) as cm:
                kl.install({"json": sj})
            self.assertIn("other Survival arenas", str(cm.exception))
            self.assertEqual(json.load(open(ml_state))["inst"], {"ua": 15})
            real = hs_mi.survival_chapters   # (Survival's chapter chosen in the lobby: other arenas are no hindrance)
            hs_mi.survival_chapters = lambda exe: True
            try:
                kl = hs_mi.KitLevel(kit, game, logs.append)
                self.assertEqual(kl.install({"json": sj}), 12)
                self.assertEqual(sorted(json.load(open(ml_state))["inst"].values()), [12, 15])
                kl.uninstall()
            finally:
                hs_mi.survival_chapters = real
        finally:
            hs_setup._pefile = saved_pe
            forget_kit_modules(kit)
            sys.path[:] = saved_path
            for k in list(sys.modules):
                if k not in saved_mods:
                    del sys.modules[k]
            sys.modules.update(saved_mods)

    def test_plan(self):
        p = hs_mi.plan({"instances": {"n": 2}, "netplay": {"when": "after_start"},
                        "level": {"json": "l.json", "chapter": 33}})
        txt = "\n".join(p)
        self.assertIn("netplay_enabled = false before Play", txt)
        self.assertIn("as chapter 33", txt)
        p = hs_mi.plan({"instances": {"n": 5, "override": {"n": 2, "drop": ["u1"]}, "mods": {"m": {}}}})
        txt = "\n".join(p)
        self.assertIn("instance 2: inst_override (own feature data, drop u1)", txt)
        self.assertIn("instance 5: Start Instance 5, pad 4 (shared: owner block)", txt)
        self.assertIn("pads 1-4", txt)


class Runner(unittest.TestCase):
    """A whole case through hs_run.Runner: instance 1 = the sim game, instances 2-3 = the fake set-up."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hs_mi_run_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_case(self):
        su, h, win, ran = make_setup(self.tmp, n=3)
        su.prepare()
        su.pads()
        su.start()
        for k in (2, 3):
            open(h.log_path(k, "proxy"), "w").close()
        inner = su.runner

        def runner(cmd, timeout):     # (instance 2's play: its proxy logs a receive meanwhile)
            if "play" in cmd and cmd[cmd.index("--pid") + 1] == "502":
                with open(h.log_path(2, "proxy"), "a") as f:
                    f.write("net: recv tag 7 size 4 from 1\n")
            return inner(cmd, timeout)
        su.runner = runner
        be = hs_run.SimBackend(self.tmp)
        be.mi = su
        plain = be.log_path
        be.log_path = lambda src: su.logs().get(src) if hs_run.INST_LOG_RE.match(src) else plain(src)
        steps = [{"inst_hs": "read status", "inst": 2, "as": "p2"},
                 {"inst_pad": "R:600,_:200", "inst": 2},
                 {"windows": 1, "sheet": "c1", "as": "w"},
                 {"hs": "status", "with_inst_hs": {"2": "play --minutes 1 --no-learn", "3": "status"}, "with_as": "g"},
                 {"inst_hs": "status", "inst": 3}]
        c = {"id": "MI1", "title": "t", "steps": steps, "expect": [
            {"expr": "p2['slot'] == 2 and w[1]['up'] and not w[3]['fg'] and set(g) == {2, 3}", "what": "values"},
            {"log": "inst2_proxy", "re": r"net: recv"},
            {"log": "inst3_proxy", "re": r"net: recv", "absent": True},
            {"eyes": "the kick pose", "shot": "c1"}]}
        k = {"kit": "k", "title": "t", "launches": [{"id": "L1", "setup": su.s, "cases": [c]}]}
        self.assertEqual(hs_run.validate(k), [])
        out = []
        r = hs_run.Runner(dict(k, _path=os.path.join(self.tmp, "k.json")), be, out.append)
        res = r.run_case(c, r.mark(), self.tmp)
        self.assertEqual(res[0], "LOOK", "\n".join(out))
        self.assertTrue(any("play --minutes 1" in " ".join(x) for x in ran), ran)
        self.assertIn("set 2 R", h.pad.lines)
        ev = r.results[-1][2]
        self.assertTrue(any(x.startswith("inst_hs read status") for x in ev), ev)
        self.assertTrue(any("shots:" in x and "c1.png" in x for x in ev), ev)
        # a failing instance command fails the step (and the case)
        c2 = {"id": "MI2", "title": "t", "steps": [{"inst_hs": "bad", "inst": 2}], "expect": [{"expr": "True"}]}
        self.assertEqual(r.run_case(c2, r.mark(), self.tmp)[0], "FAIL")
        c3 = {"id": "MI3", "title": "t", "steps": [{"hs": "status", "with_inst_hs": {"2": "bad"}}],
              "expect": [{"expr": "True"}]}
        self.assertEqual(r.run_case(c3, r.mark(), self.tmp)[0], "FAIL")
        be.mi = None      # (a launch without instances: the step says so)
        self.assertEqual(r.run_case(dict(c2, id="MI4"), r.mark(), self.tmp)[0], "FAIL")
        su.stop()


if __name__ == "__main__":
    unittest.main(verbosity=1)
