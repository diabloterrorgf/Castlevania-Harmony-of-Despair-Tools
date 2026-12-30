"""A kit run sees its game's crash at once (hs_gone, hs_run.Runner): the crash is told with its time, the case it hit
fails, later cases that need the game are SKIP with the reason, and no check answers from an earlier case's values.
Real processes (small Pythons) stand in for the game; no game is started.

    py -3 -I tools/hodsense/test_hs_gone.py
"""
import ctypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hs_gone     # noqa: E402
import hs_run      # noqa: E402
import hs_scene    # noqa: E402

AV = 0xC0000005


def end(proc, code):
    """Ends our own child process with that exit code, as a crash does."""
    k = ctypes.WinDLL("kernel32")
    k.TerminateProcess(ctypes.c_void_p(int(proc._handle)), ctypes.c_uint(code))
    k.WaitForSingleObject(ctypes.c_void_p(int(proc._handle)), 5000)


class Backend:
    """What the Runner needs of a game: reads answer from `vals`, `hs` commands from functions in `cmds`."""
    api_access, mi = None, None
    sleep, now = staticmethod(time.sleep), staticmethod(time.monotonic)

    def __init__(self, tmp):
        self.logf, self.cmds, self.ran = os.path.join(tmp, "harmonyrecomp_001.log"), {}, []
        open(self.logf, "w").close()

    def log_path(self, src):
        return self.logf if src == "game" else ""

    def hs(self, argv):
        self.ran.append(" ".join(argv))
        return self.cmds[argv[0]](argv)

    def ml(self, loader, path, body):
        self.ran.append(path)
        return self.cmds["ml"](path)

    def run(self, argv):
        self.ran.append(argv[0])
        return 0, ["ok"]


@unittest.skipUnless(os.name == "nt", "process handles: Windows")
class Gone(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hs_gone_")
        self.kids, self.out = [], []
        self.b = Backend(self.tmp)
        self.b.cmds["status"] = lambda argv: (0, ["alive"])
        self.r = None

    def tearDown(self):
        if self.r:
            self.r.unwatch()
        hs_gone.ACTIVE[0] = None
        for p in self.kids:
            p.kill()
            p.wait()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def game(self):
        p = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(120)"])
        self.kids.append(p)
        return p

    def runner(self, cases, pid=None, new_pid=None):
        self.r = hs_run.Runner({"kit": "t", "launches": [{"id": "L1", "cases": cases}]}, self.b, self.out.append)
        self.r.watch_game(pid, new_pid)
        lm = self.r.mark()
        for c in cases:
            self.r.run_case(c, lm, self.tmp)
        self.r.finish()
        return [(c["id"], res) for c, res, _ in self.r.results], {c["id"]: ev for c, _, ev in self.r.results}

    def test_crash_in_a_case(self):
        p = self.game()

        def crash(argv):
            with open(self.b.logf, "a") as f:
                f.write("the last line\n")
            end(p, AV)
            return 0, ["PASS"]
        self.b.cmds["nav"] = crash
        t0 = time.time()
        got, ev = self.runner([
            {"id": "A", "steps": [{"hs": "status", "as": "r"}], "expect": [{"expr": "r == ['alive']", "what": "no crash"}]},
            {"id": "B", "steps": [{"hs": "nav goto"}, {"sleep": 30}, {"hs": "status", "as": "r"}],
             "expect": [{"expr": "r == ['alive']", "what": "no crash"}, {"log": "game", "re": "the last line"}]},
            {"id": "C", "steps": [{"hs": "status", "as": "r"}], "expect": [{"expr": "r == ['alive']", "what": "no crash"}]},
            {"id": "D", "steps": [{"run": ["py", "x.py"]}]},
            {"id": "E", "needs": "learn", "steps": [{"hs": "status"}]}], p.pid)
        self.assertLess(time.time() - t0, 5)
        self.assertEqual(got, [("A", "PASS"), ("B", "FAIL"), ("C", "SKIP"), ("D", "PASS"), ("E", "NEEDS")])
        self.assertRegex(ev["B"][0], r"^FAIL the game \(pid %d\) crashed at \d\d:\d\d:\d\d \(exit code 0xC0000005" % p.pid)
        at = re.search(r"at (\d\d:\d\d:\d\d)", ev["B"][0]).group(1)
        self.assertIn(at, [time.strftime("%H:%M:%S", time.localtime(t0 + i)) for i in range(6)])
        self.assertFalse([x for x in ev["B"] if "no crash:" in x], ev["B"])       # (A's answer is not B's)
        self.assertTrue([x for x in ev["B"] if "the last line" in x], ev["B"])      # (the log is still read)
        self.assertIn("crashed at " + at, ev["C"][0])
        self.assertEqual(self.b.ran, ["status", "nav goto", "py"])

    def test_a_wait_ends_when_the_game_does(self):
        p = self.game()

        class Watcher:
            def __init__(self, *_a):
                pass

            def sample(self):
                if self_.t is None:
                    self_.t = time.monotonic()
                    end(p, AV)
                return {"kind": "unreadable", "page": None, "presence": 0}
        self_, self.t, keep = self, None, hs_scene.Watcher
        hs_scene.Watcher = Watcher

        def wait(argv):
            return 0 if hs_scene.wait_until(None, argv[1], 60)[0] else 1, ["end"]
        self.b.cmds["wait"] = wait
        try:
            got, ev = self.runner([{"id": "A", "steps": [{"wait": "stage", "timeout": 60}]}], p.pid)
        finally:
            hs_scene.Watcher = keep
        self.assertLess(time.monotonic() - self.t, 3)
        self.assertEqual(got, [("A", "FAIL")])
        self.assertIn("crashed at", ev["A"][0])

    def test_open_waiting_ends_too(self):
        p = self.game()
        self.r = hs_run.Runner({"kit": "t", "launches": []}, self.b, self.out.append)
        self.r.watch_game(p.pid)
        end(p, AV)
        p.wait()

        def api():
            hs_gone.poll()
            raise ConnectionError("no pipe")
        t0 = time.monotonic()
        with self.assertRaises(hs_gone.GameGone):
            hs_run.open_waiting(api, ["wait", "title", "--timeout", "60"])
        self.assertLess(time.monotonic() - t0, 3)

    def test_crash_between_and_after_cases(self):
        p = self.game()
        self.b.cmds["status"] = lambda argv: (0, ["alive"])
        self.r = hs_run.Runner({"kit": "t", "launches": []}, self.b, self.out.append)
        self.r.watch_game(p.pid)
        case = {"id": "A", "steps": [{"hs": "status"}]}
        self.r.run_case(case, {}, self.tmp)
        end(p, AV)
        p.wait()
        r2 = [self.r.run_case(dict(case, id=i), {}, self.tmp)[0] for i in "BC"]
        self.assertEqual(r2, ["FAIL", "SKIP"])
        self.assertIn("before this case began", self.r.results[1][2][0])
        p = self.game()
        self.r.results.clear()
        self.r.watch_game(p.pid)
        self.r.run_case(case, {}, self.tmp)
        end(p, AV)
        p.wait()
        self.r.finish()
        self.assertEqual(self.r.results[0][1], "FAIL")
        self.assertIn("after this case", self.r.results[0][2][-1])

    def test_a_report_alone_is_no_crash(self):
        """The game writes a crash report for a fault its own code catches too, and plays on (crash_log.cpp WriteReport)."""
        p = self.game()

        def report(argv):
            open(os.path.join(self.tmp, "crash_1.txt"), "w").close()
            return 0, ["PASS"]
        self.b.cmds["nav"] = report
        self.b.cmds["play"] = lambda argv: end(p, AV) or (0, ["PASS"])
        got, ev = self.runner([{"id": "A", "steps": [{"hs": "nav x"}, {"sleep": 0.6}]}, {"id": "B", "steps": [{"hs": "status"}]},
                               {"id": "C", "steps": [{"hs": "play"}]}], p.pid)
        self.assertEqual(got, [("A", "PASS"), ("B", "PASS"), ("C", "FAIL")], ev)
        self.assertIn("report crash_1.txt", ev["C"][0])

    def test_after_a_crash_cases_without_the_game(self):
        p = self.game()
        self.b.cmds["nav"] = lambda argv: end(p, AV) or (0, ["PASS"])
        got, ev = self.runner([
            {"id": "A", "steps": [{"hs": "nav x"}]},
            {"id": "B", "steps": [{"sleep": 0.1}, {"run": ["py"]}]},   # (its own work: it runs)
            {"id": "C", "steps": [{"sleep": 0.1}], "expect": [{"log": "game", "re": "x"}]}], p.pid)   # (waits for the game's log)
        self.assertEqual(got, [("A", "FAIL"), ("B", "PASS"), ("C", "SKIP")], ev)

    def test_the_game_log_is_never_a_crash_report(self):
        import hs_setup
        su = hs_setup.Setup.__new__(hs_setup.Setup)
        su.copy = self.tmp
        d = os.path.join(self.tmp, "logs")
        os.makedirs(d)
        for i, f in enumerate(("harmonyrecomp_001.log", "harmonyrecomp_002.log", "crash_20261216_033146_1.txt")):
            open(os.path.join(d, f), "w").close()
            os.utime(os.path.join(d, f), (1000 + i, 1000 + i))
        self.assertEqual(os.path.basename(su.logs()["game"]), "harmonyrecomp_002.log")

    def test_a_normal_end_is_no_crash(self):
        for code, step in ((0, {"hs": "close --timeout 60"}), (1, {"run": ["py"]}), (0, {"hs": "press"})):
            p = self.game()

            def stop(argv, p=p, code=code):
                end(p, code)
                p.wait()
                return 0, ["PASS"]
            self.b.cmds["close"] = self.b.cmds["press"] = stop
            self.b.run = stop
            got, ev = self.runner([{"id": "A", "steps": [step, {"sleep": 0.1}]}, {"id": "B", "steps": [{"hs": "status"}]}], p.pid)
            self.assertEqual(got, [("A", "PASS"), ("B", "PASS")], ev)

    def test_a_mod_loader_game_and_the_next_one(self):
        g = []
        self.b.cmds["ml"] = lambda path: g.append(self.game()) or {"ok": True}
        self.b.cmds["nav"] = lambda argv: end(g[-1], AV) or (0, ["PASS"])
        go = {"ml": "/api/launch", "body": {}}
        got, ev = self.runner([{"id": "A", "steps": [go, {"hs": "status"}]}, {"id": "B", "steps": [{"hs": "nav x"}]},
                               {"id": "C", "steps": [{"hs": "status"}]}, {"id": "D", "steps": [go, {"hs": "status"}]},
                               {"id": "E", "steps": [{"hs": "status"}]}],
                              new_pid=lambda: next((p.pid for p in reversed(g) if p.poll() is None), None))
        self.assertEqual(got, [("A", "PASS"), ("B", "FAIL"), ("C", "SKIP"), ("D", "PASS"), ("E", "PASS")], ev)

    def test_a_failed_step_hides_older_values_for_its_case_only(self):
        self.b.cmds["nav"] = lambda argv: (1, ["FAIL nav"])
        p = self.game()
        got, ev = self.runner([
            {"id": "A", "steps": [{"hs": "status", "as": "r"}]},
            {"id": "B", "steps": [{"hs": "nav x"}, {"hs": "status", "as": "r"}], "expect": [{"expr": "r == ['alive']", "what": "w"}]},
            {"id": "C", "steps": [], "expect": [{"expr": "r == ['alive']", "what": "w"}]}], p.pid)
        self.assertEqual(got, [("A", "PASS"), ("B", "FAIL"), ("C", "PASS")])
        self.assertTrue([x for x in ev["B"] if x.startswith("FAIL w")], ev["B"])


if __name__ == "__main__":
    unittest.main()
