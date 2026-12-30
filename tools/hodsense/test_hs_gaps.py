"""A kit's checks can't pass or fail for the wrong reason (T-sense-check-silent-gaps): any game's crash or standstill fails
its case, a SKIP never hides a failed step, `run --check` names checks that can't fail, texts the build doesn't have and
misspelled keys (hs_gone.GamesWatch, hs_run.Runner, hs_break, hs_lint, hodlib/openhodapi _Answer). No game is started.

    py -3.12 -I tools/hodsense/test_hs_gaps.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import hs_break    # noqa: E402
import hs_gone     # noqa: E402
import hs_lint     # noqa: E402
import hs_run      # noqa: E402

AV = 0xC0000005
HELPERS = hs_run.Runner.env(None, {}, {})


class Games:
    """Made-up processes for GamesWatch: end(pid, code)."""

    def __init__(self):
        self.pids, self.ends = {}, {}

    def process(self, pid):
        return (lambda: None), (lambda: (self.ends[pid], time.time()) if pid in self.ends else None)


class Backend:
    api_access, mi = "access.json", object()
    sleep, now = staticmethod(lambda s: time.sleep(min(s, 0.01))), staticmethod(time.monotonic)

    def __init__(self, tmp):
        self.logf, self.cmds, self.still, self.shots_dir = os.path.join(tmp, "g.log"), {}, {}, None
        open(self.logf, "w").close()

    def log_path(self, src):
        return self.logf if src == "game" else ""

    def hs(self, argv):
        return self.cmds[argv[0]](argv)

    def ml(self, loader, path, body):
        return self.cmds["ml"](path)

    def run(self, argv):
        return self.cmds["run"](argv)

    def pad_seq(self, seq):
        raise OSError("no pad")

    box_pad = box_hs = None

    def stands_still(self, n, seconds):
        return "instance %d: stands still" % n if self.still.get(n) else None


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp, self.g, self.out = tempfile.mkdtemp(prefix="hs_gaps_"), Games(), []
        self.b, settle = Backend(self.tmp), hs_gone.settle
        hs_gone.settle = lambda *_: None      # (made-up processes don't go down later)
        self.addCleanup(setattr, hs_gone, "settle", settle)
        self.b.cmds.update(status=lambda a: (0, ["alive"]), run=lambda a: (0, ["{}"]), ml=lambda p: {"ok": 1})

    def tearDown(self):
        hs_gone.ACTIVE[0] = None
        shutil.rmtree(self.tmp, ignore_errors=True)

    def play(self, cases, games=True):
        r = hs_run.Runner({"kit": "t", "launches": [{"id": "L", "cases": cases}]}, self.b, self.out.append)
        r.LATE_S = 0.5
        r.host_slot = lambda st: __import__("contextlib").nullcontext()
        if games:
            self.g.pids.update({1: 11, 2: 22})
            r.many = hs_gone.ACTIVE[0] = hs_gone.GamesWatch(lambda fresh: self.g.pids, process=self.g.process)
        lm = r.mark()
        for c in cases:
            r.run_case(c, lm, self.tmp)
        r.finish()
        return [x for _, x, _ in r.results], [ev for _, _, ev in r.results]


class SeveralGames(Case):
    def ends(self, pid, code):
        def f(*_):
            self.g.ends[pid] = code
            return 0, ["ok"]
        return f

    def test_second_game_crashes(self):
        self.b.cmds["go"] = self.ends(22, AV)
        st = {"hs": "status", "as": "r"}
        got, ev = self.play([{"id": "A", "steps": [{"hs": "go"}, st], "expect": [{"expr": "r == ['alive']"}]},
                             {"id": "B", "steps": [st], "expect": [{"expr": "r == ['alive']"}]}])
        self.assertEqual(got, ["FAIL", "SKIP"])
        self.assertIn("instance 2: the game (pid 22) crashed", ev[0][0])

    def test_restarted_game_is_watched_anew(self):
        self.b.cmds["go"] = self.ends(22, AV)

        def again(path):
            self.g.pids[2] = 23
            return {"ok": 1}
        self.b.cmds["ml"] = again
        got, _ = self.play([{"id": "A", "steps": [{"hs": "go"}]}, {"id": "B", "steps": [{"ml": "/api/launch_instance"}, {"hs": "status"}]},
                            {"id": "C", "steps": [{"hs": "status"}]}])
        self.assertEqual(got, ["FAIL", "PASS", "PASS"])

    def test_wanted_ends(self):
        self.b.cmds["run"] = self.ends(22, 1)
        got, ev = self.play([{"id": "A", "steps": [{"run": ["py", "x.py"]}, {"hs": "status"}]}])
        self.assertEqual(got, ["PASS"])
        self.assertTrue([x for x in ev[0] if "was ended" in x])
        self.b.cmds["go"] = self.ends(23, 1)
        self.g.pids[2] = 23
        for may, want in ((None, "FAIL"), ([2], "PASS"), ([1], "FAIL")):
            self.g.ends.clear()
            c = {"id": "B", "steps": [{"hs": "go"}, {"hs": "status"}]}
            self.g.pids.clear()
            self.b.cmds["go"] = self.ends(22, 1)
            self.assertEqual(self.play([dict(c, may_end=may) if may else c])[0], [want], may)

    def test_an_exception_is_never_wanted(self):
        self.b.cmds["run"] = self.ends(22, AV)
        self.assertEqual(self.play([{"id": "A", "steps": [{"run": ["py"]}, {"hs": "status"}], "may_end": [2]}])[0], ["FAIL"])

    def test_after_the_last_case(self):
        r = hs_run.Runner({"kit": "t", "launches": []}, self.b, self.out.append)
        self.g.pids[2] = 22
        r.many = hs_gone.GamesWatch(lambda fresh: self.g.pids, process=self.g.process)
        r.results = [({"id": "A"}, "PASS", [])]
        r.many.look()
        self.g.ends[22] = AV
        r.finish()
        self.assertEqual(r.results[0][1], "FAIL")

    def test_process_lists_only_where_a_game_may_start(self):
        asked = []
        w = hs_gone.GamesWatch(lambda fresh: asked.append(fresh) or self.g.pids, process=self.g.process)
        r = hs_run.Runner({"kit": "t", "launches": []}, self.b, self.out.append)
        r.many = w
        for st in ({"hs": "status"}, {"sleep": 1}, {"ml": "/api/launch"}, {"run": ["py"]}):
            r.after_step(st)
        self.assertEqual(asked, [False, False, True, True])

    def test_standing_still(self):
        self.b.still[2] = True
        skip = [{"expr": "True", "what": "NOT REACHED", "after_fail": True}]
        got, ev = self.play([{"id": "A", "steps": [{"hs": "status"}], "skip_if": skip}])
        self.assertEqual(got, ["FAIL"])
        self.assertIn("instance 2: stands still", ev[0][0])
        for start in ("/api/launch_instance", "/api/launch"):   # (a case that starts the game itself)
            self.assertEqual(self.play([{"id": "A", "steps": [{"ml": start}, {"hs": "status"}], "skip_if": skip}])[0], ["FAIL"])
        self.assertEqual(self.play([{"id": "A", "steps": [{"run": ["py"]}]}])[0], ["PASS"])
        self.b.still.clear()
        self.assertEqual(self.play([{"id": "A", "steps": [{"hs": "status"}], "skip_if": skip}])[0], ["SKIP"])


class Hidden(Case):
    def test_skip_after_a_failed_step(self):
        self.b.cmds["bad"] = lambda a: (1, ["FAIL no way"])
        c = {"id": "A", "steps": [{"hs": "bad"}], "skip_if": [{"expr": "True", "what": "NOT REACHED"}]}
        self.assertEqual(self.play([c])[0], ["FAIL"])
        self.assertEqual(self.play([dict(c, skip_if=[dict(c["skip_if"][0], after_fail=True)])])[0], ["SKIP"])

    def test_skip_for_a_reason_known_before(self):
        self.b.cmds.update(guard=lambda a: (0, ["no"]), bad=lambda a: (1, ["no"]))
        skip = [{"expr": "g == ['no']", "what": "NOT JUDGED"}]
        for steps, want in (([{"hs": "guard", "as": "g"}, {"hs": "bad"}], "SKIP"), ([{"hs": "bad", "as": "g"}], "FAIL"),
                            ([{"hs": "bad"}, {"hs": "guard", "as": "g"}], "FAIL")):
            self.assertEqual(self.play([{"id": "A", "steps": steps, "skip_if": skip}])[0], [want], steps)

    def test_watch(self):
        read = {1: {"state": 1}, 2: None}
        r = hs_run.Runner.read
        try:
            hs_run.Runner.read = lambda self, st: read[st["player"]]
            self.b.api_access = None
            w = {"watch": "ctrl", "seconds": 0.02, "every_ms": 5, "as": "w"}
            self.assertEqual(self.play([{"id": "A", "steps": [dict(w, player=[1, 2])]}])[0], ["FAIL"])
            got = self.play([{"id": "A", "steps": [dict(w, player=1)]}])
            self.assertEqual(got[0], ["PASS"], got)
            self.assertEqual(self.play([{"id": "A", "steps": [dict(w, player=1, with_pad="A:10")]}])[0], ["FAIL"])
            self.b.cmds["bad"] = lambda a: (1, ["FAIL no way"])
            self.assertEqual(self.play([{"id": "A", "steps": [dict(w, player=1, with_hs="bad")]}])[0], ["FAIL"])
            self.assertEqual(self.play([{"id": "A", "steps": [dict(w, player=1, with_hs="bad", with_ok_rc=[0, 1])]}])[0], ["PASS"])
        finally:
            hs_run.Runner.read = r

    def test_late_log_line(self):
        def late(a):
            import threading

            def write():
                with open(self.b.logf, "a") as f:
                    f.write("it is there\n")
            threading.Timer(0.2, write).start()
            return 0, ["ok"]
        self.b.cmds["go"] = late
        self.assertEqual(self.play([{"id": "A", "steps": [{"hs": "go"}], "expect": [{"log": "game", "re": "it is there"}]}])[0], ["PASS"])
        self.assertEqual(self.play([{"id": "A", "steps": [{"hs": "status"}], "expect": [{"log": "game", "re": "never"}]}])[0], ["FAIL"])

    def test_values_are_kept(self):
        self.play([{"id": "A/1", "steps": [{"hs": "status", "as": "r"}], "expect": [{"expr": "len(r) == 1 or True"}]}])
        v = hs_break.load(self.tmp)["A_1"]
        self.assertEqual(v["vars"], {"r": ["alive"]})
        self.assertEqual(hs_break.unfailed([{"expr": "len(r) == 1 or True"}, {"expr": "len(r) == 1"}], v,
                                           lambda a, b: hs_lint._env(HELPERS, a, b)), ["len(r) == 1 or True"])


class Break(unittest.TestCase):
    def test_can_fail_never_waits(self):   # (box_wav waits 3 minutes for a file: the check of all kits hung on it)
        def box_wav(name):
            raise SystemExit("called")
        self.assertIsNone(hs_break.can_fail("box_wav('a.wav')['wav'] == 'x'", {"box_wav": box_wav}))

    def test_can_fail(self):
        for want, exprs in ((True, ("a['x'] < 350", "tk['moved'] is not None", "g['new'] == []", "approx(b['x'], 400, 8)",
                                    "not v.get('error')", "'x' in t[0]", "values(w, 'x')[0] != 3", "alive_at_end(p)",
                                    "sum(1 for x in w if x['k'] == 's') >= 2", "{x['id'] for x in w} == {1, 2}",
                                    "n('f') >= 1 and all(int(g[0]) < 15 for g in matches('f'))", "t.startswith('ab')",
                                    "len([1 for e in matches('u') if any(0 <= round(float(e[2]) - float(h[2]), 3) < 0.3 for h in matches('o'))]) < 2")),
                            (False, ("a['x'] < 5 or True", "len(w) >= 0", "n('f') >= 0", "1", "a is None or a is not None",
                                     "all(x['d'] >= 0 or x['d'] < 0 for x in w)"))):
            for e in exprs:
                self.assertIs(hs_break.can_fail(e, HELPERS), want, e)

    def test_twins(self):
        steps = [{"read": "ctrl", "as": "a"}, {"api": "x", "inst": 2, "as": "b"}, {"read": "ctrl", "as": "c"}]
        def t(*ex):
            return hs_break.twins({"steps": steps, "expect": [{"expr": e} for e in ex]})
        self.assertEqual(t("a['x'] == b['x']"), ["a['x'] == b['x']"])
        self.assertEqual(t("approx(a['x'], b['x'], 2)"), ["approx(a['x'], b['x'], 2)"])
        self.assertEqual(t("a['x'] == b['x']", "a['x'] > 600"), [])
        self.assertEqual(t("a['x'] == c['x']"), [])    # (one game, before and after)


class Lint(unittest.TestCase):
    def kit(self, step=None, **case):
        return {"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [dict({"id": "A", "steps": [step or {"sleep": 1}]}, **case)]}]}

    def test_unknown_keys(self):
        self.assertEqual(hs_run.validate(self.kit()), [])
        for bad in (dict(self.kit(), setpu={}), dict(self.kit(), setup={"levle": {}}), dict(self.kit(), setup={"start": {"direkt": 1}})):
            self.assertIn("unknown key", " ".join(hs_run.validate(bad)))
        k = self.kit()
        k["launches"][0]["caess"] = []
        self.assertIn("(meant: cases?)", " ".join(hs_run.validate(k)))
        self.assertEqual(hs_run.validate(dict(self.kit(), note="n", compare="c")), [])

    def test_steps(self):
        for st in ({"hs": "walk --too 4"}, {"hs": "walk"}, {"hs": "no-such"}, {"wait": "stag"}, {"press": "A+B"}, {"press": "Q"}, {"pad": "A:1.5"},
                   {"pad": "Q:100"}, {"hold": "A+Q"}, {"api": "entity.get", "args": {"h": "$e.0.h"}}, {"press": "A", "until": "pag:3"}):
            self.assertEqual(len(hs_run.validate(self.kit(st))), 1, (st, hs_run.validate(self.kit(st))))
        for st in ({"hs": "walk --to 400"}, {"wait": "page:39"}, {"wait": "expr:s['page'] == 3"}, {"pad": "R+X:120,_:40"}, {"press": "LSU"},
                   {"hold": "A+B"}, {"watch": "ctrl", "with_hs": "key F6", "with_ok_rc": [0, 1]}, {"hs": "wait stage --timeout 90"}):
            self.assertEqual(hs_run.validate(self.kit(st)), [], st)
        self.assertIn("after_fail", hs_run.validate(self.kit(expect=[{"expr": "x", "after_fail": True}]))[-1])
        self.assertIn("never pass", " ".join(hs_run.validate(self.kit(expect=[{"log": "game", "re": "x", "min": 3, "max": 1}]))))

    def build(self, *texts):
        d = tempfile.mkdtemp(prefix="hs_gaps_b_")
        self.addCleanup(shutil.rmtree, d, True)
        schema = {"functions": {"api.describe": {}, "entity.get": {"args": {"h": {"type": "handle"}}}}}
        with open(os.path.join(d, "harmonyrecomp.exe"), "wb") as f:
            f.write(b"\0\0" + json.dumps(schema).encode() + b"\0" + b"\0".join(t.encode() for t in texts) + b"\0")
        return hs_lint.Build(d)

    def test_log_texts(self):
        t = hs_lint.Texts(self.build("openhod: grab: {}", "hold {} handle {:08X} at ({:.1f}, {:.1f}), {}", "R1 guard: {} record(s) dropped so far",
                                     "[online] mods: %llu messages and values out, %llu went without a member that was", "landed"), [])
        for rx in (r"openhod: grab: hold death handle [0-9A-F]{8} at \(", r"R1 guard: \d+ record", r"mods: (\d+) messages and values out",
                   r"\): landed", "panic|fatal", r"\d+"):
            self.assertIsNone(t.lacks(rx), rx)
        for rx in (r"(\d+) never reached a member", "R1 guard: nothing was thrown away"):
            self.assertIsNotNone(t.lacks(rx), rx)

    def test_api_names(self):
        s = self.build().schema()
        self.assertEqual(hs_lint.api_warnings({}, "w", {"api": "entity.get", "args": {"h": "$x.h"}}, s), [])
        self.assertEqual(len(hs_lint.api_warnings({}, "w", {"api": "entity.gte", "args": {}}, s)), 1)
        self.assertEqual(len(hs_lint.api_warnings({}, "w", {"api": "entity.get", "args": {"h": "$x", "field": 1}}, s)), 1)

    def test_imports(self):
        d = tempfile.mkdtemp(prefix="hs_gaps_i_")
        self.addCleanup(shutil.rmtree, d, True)
        for sub, name, text in (("a", "step.py", "import os, sys\nHERE = os.path.dirname(os.path.abspath(__file__))\n"
                                 "sys.path[:0] = [HERE, os.path.join(HERE, '..', 'b')]\nimport speed\nimport make_kit\n"),
                                ("a", "make_kit.py", ""), ("b", "make_kit.py", ""), ("b", "speed.py", "")):
            os.makedirs(os.path.join(d, sub), exist_ok=True)
            with open(os.path.join(d, sub, name), "w") as f:
                f.write(text)
        w = hs_lint.import_warnings([os.path.join(d, "a", "step.py")])
        self.assertEqual(len(w), 1, w)
        self.assertIn("make_kit", w[0])

    def test_dead_only(self):
        self.assertTrue(hs_lint._is_dead_only("not e['dead']"))
        self.assertFalse(hs_lint._is_dead_only("not e['dead'] and not e['dying']"))


class Asked(unittest.TestCase):
    def test_a_field_no_answer_has(self):
        d = tempfile.mkdtemp(prefix="hs_gaps_a_")
        self.addCleanup(shutil.rmtree, d, True)
        code = ("import sys; sys.path.insert(0, %r)\nfrom hodlib import openhodapi as o\n"
                "for r in o._noted({'enemies': [{'x': 1}, {'x': 2, 'words': 3}]}, 'stage.enemies').get('enemies'):\n"
                "    r.get('held'), r.get('x'), r.get('words')\n" % os.path.dirname(HERE))
        subprocess.run([sys.executable, "-I", "-c", code], check=True, env=dict(os.environ, HODSENSE_ASKED=os.path.join(d, "asked")))
        r = hs_run.Runner({"kit": "t", "launches": []}, None)
        got = r.asked(d)
        self.assertEqual(len(got), 1, got)
        self.assertIn("'held'", got[0])
        self.assertEqual(r.asked(d), [])
        from hodlib import openhodapi as o
        self.assertIs(type(o._noted({}, "x")), dict)


if __name__ == "__main__":
    unittest.main()
