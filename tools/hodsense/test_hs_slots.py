"""Two test runs at the same time (hs_slots): slots, admission, merged files; and whole `hodsense.py run` processes side by
side, one of them killed in the middle. The games are copies of ping.exe named hs_fake_game.exe and the pads a small
TCP server: no game is started and no virtual pad is plugged (it would also steer a game that runs on this PC).

    py -3.12 -I tools/hodsense/test_hs_slots.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hs_run      # noqa: E402
import hs_setup    # noqa: E402
import hs_slots    # noqa: E402

HOLDER = "test holder of the fake lock"
QUIET = dict(log=lambda m: None)


# ------------------------------------------------------------------------------------------------ the fake run
def fake_daemon(argv):
    """paddaemon.py's lines without a pad: 'xinput' says the slot the test gave this port."""
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv else int(os.environ["FAKE_PORT1"])
    srv = socket.socket()
    srv.bind(("127.0.0.1", port))
    srv.listen(8)
    while True:
        c, _ = srv.accept()
        f = c.makefile("rw")
        try:
            for line in f:
                if line.strip() == "quit":
                    return
                f.write("slot %d\n" % (1 if port == int(os.environ["FAKE_PORT1"]) else 2) if line.strip() == "xinput" else "ok\n")
                f.flush()
        except OSError:
            pass


FAKE_EXE = "hs_fake_game.exe"   # (not the game's own name: a real launch, or the Mod Loader, would refuse to start beside it)


class FakeSetup(hs_setup.Setup):
    """hs_setup.Setup with a copy that holds only the stand-in game, and no Mod Loader."""

    def make(self):
        self.clear_leftover()
        self.made = True
        for d in (self.copy, self.kit):
            os.makedirs(d)
            open(os.path.join(d, hs_setup.MARKER), "w").close()
        shutil.copy2(os.path.join(self.src, FAKE_EXE), self.copy)

    def mods(self):
        self.env_path = os.path.join(self.run, "env.json")
        with open(self.env_path, "w") as f:
            json.dump({"FROM_MODS": "1"}, f)

    def _start(self):
        env = dict(os.environ, **json.load(open(self.env_path)), **self.slot_env())
        with open(os.path.join(self.run, "slot_env.json"), "w") as f:
            json.dump(self.slot_env(), f)
        exe = os.path.join(self.copy, FAKE_EXE)
        self.launch_t0 = time.time()
        p = subprocess.Popen([exe, "-n", "150", "127.0.0.1"], env=env, stdout=subprocess.DEVNULL)
        hs_slots.child(p.pid, "game")
        self.pid = p.pid
        self.log("game pid %d (%s)" % (p.pid, exe))
        return p.pid


def fake_run(argv):
    """One `hodsense.py run` with the stand-ins; argv as run's own."""
    import hodsense as hs
    sys.modules["hodsense"] = hs
    p1 = int(os.environ["FAKE_PORT1"])
    hs_slots.pad_port = lambda n: p1 if n == 1 else p1 + n
    hs_slots.PAD_PORT = p1
    hs_slots.GAME_EXE = FAKE_EXE
    if os.environ.get("FAKE_NET"):   # (test_hs_net: the stand-ins "listen elsewhere" once this file is there)
        import hs_net
        hs_net.Watch.__init__.__defaults__ = tuple(
            (lambda pids: {p: [("udp", "0.0.0.0", 1)] if os.path.exists(os.environ["FAKE_NET"]) else [] for p in pids})
            if x is hs_net.sockets else x for x in hs_net.Watch.__init__.__defaults__)
    hs_slots.xinput = lambda: []
    hs_slots.free_gb = lambda: 64.0
    hs_setup.PADD_CMD = [sys.executable, os.path.abspath(__file__), "--fake-daemon"]
    hs_setup.Setup = FakeSetup
    hs.pad_python_check = lambda exe=None: None
    return hs.main(["--pad", "127.0.0.1:%d" % p1, "run"] + argv)


SHOW = ("import json,os,sys,time\n"
        "h = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hold')\n"
        "t = time.time()\n"
        "while os.path.exists(h) and time.time() - t < 100: time.sleep(0.05)\n"   # (Runs.go ends it)
        "sys.path.insert(0, %r)\n"
        "import hs_setup\n"
        "d = {k: os.environ.get(k) for k in ('HODSENSE_SLOT','HODSENSE_PAD','HODSENSE_EXE')}\n"
        "print(json.dumps(dict({'in': os.path.basename(hs_setup.copy_dir())}, **d)))\n" % HERE)


class Runs(unittest.TestCase):
    """Whole runs as processes of their own."""

    @classmethod
    def setUpClass(cls):
        if os.name != "nt":
            raise unittest.SkipTest("Windows only")

    def setUp(self):
        self.t = os.path.realpath(tempfile.mkdtemp(prefix="hs_slots_"))
        self.addCleanup(self.clean)
        src = os.path.join(self.t, "games", "game_fake")
        os.makedirs(src)
        shutil.copyfile(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"),
                        os.path.join(src, FAKE_EXE))
        self.put("games/game_fake/openhod.json", "{}")
        self.put("lock.md", "## Current holder\n%s\n" % HOLDER)
        self.put("results.md", "# Results\r\n\r\nold line\r\n")
        self.put("index.md", "| ID | Feature | Status | Evidence | Still not covered |\n|---|---|---|---|---|\n" + "".join(
            "| C-%s | feature %s | owed | - | all |\n" % (k, k) for k in ("ka", "kb", "other")))
        self.put("conf.json", json.dumps({
            "games_dir": "games", "lock_file": "lock.md", "results": "results.md", "index": "index.md", "runs_dir": "runs",
            "copy_dir": "hodsense_copy", "slots_dir": "slots", "sandbox_dir": "box"}))
        self.port1 = 20000 + (os.getpid() * 8) % 24000   # (a block of ports per test process)
        self.procs, self.ended = [], []

    def clean(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
                p.wait()
        was = dict(hs_setup.CFG)
        try:   # (whatever a failed test left: what the slot files list)
            hs_slots.describe(os.path.join(self.t, "slots"))
        finally:
            hs_setup.CFG.clear()
            hs_setup.CFG.update(was)
        shutil.rmtree(self.t, ignore_errors=True)

    def put(self, rel, text):
        p = os.path.join(self.t, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        return p

    def text(self, rel):
        with open(os.path.join(self.t, rel), encoding="utf-8", newline="") as f:
            return f.read()

    def kit(self, name, seconds=1.0, hold=False, **more):
        """hold: its game stays up until go(name), however slow this PC starts the others."""
        k = {"kit": name, "title": "fake %s" % name, "status_rows": {"C-" + name: ["A1", "A2"]},
             "setup": {"copy": name, "source": "game_fake", "start": {"fast": False}},
             "launches": [{"id": "L1", "cases": [
                 {"id": "A1", "title": "its own slot", "steps": [
                     {"run": ["py", "show.py"], "as": "e", "json": True}, {"sleep": seconds}],
                  "expect": [{"expr": "(e['HODSENSE_EXE'] or 'hs_fake_game.exe').endswith('hs_fake_game.exe')", "what": "own game", "show": "e"}]},
                 {"id": "A2", "title": "path", "steps": [{"read": "file", "path": "../hodsense_copy/game/hs_fake_game.exe", "as": "f",
                                                           "none_ok": True}],
                  "expect": [{"expr": "True", "what": "read"}]}]}]}
        k.update(more)
        self.put("%s/show.py" % name, SHOW)
        if hold:
            self.put("%s/hold" % name, "")
        return self.put("%s/%s.json" % (name, name), json.dumps(k))

    def go(self, *names):
        for n in names:
            os.remove(os.path.join(self.t, n, "hold"))

    def start(self, kit, *more):
        env = dict(os.environ, FAKE_PORT1=str(self.port1))
        p = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), "--fake-run", kit, "--lock-ok", "--holder", HOLDER,
                              "--config", os.path.join(self.t, "conf.json")] + list(more),
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
        self.procs.append(p)
        return p

    def slot_files(self):
        out = {}
        for n in (1, 2, 3):
            try:
                out[n] = json.loads(self.text("slots/slot_%d.json" % n))
            except (OSError, ValueError):
                pass
        return out

    def until(self, what, cond, wait=120):   # (a busy PC needs the time)
        end = time.time() + wait
        while time.time() < end:
            got = cond()
            if got:
                return got
            if any(p.poll() not in (None, 0) for p in self.procs if p not in self.ended):
                break
            time.sleep(0.05)
        self.fail("not in time: %s\n%s" % (what, "\n".join(p.stdout.read() for p in self.procs if p.poll() is not None)))

    def playing(self, n=1):
        """The slot files once n runs have their game up."""
        def up():
            s = self.slot_files()
            return s if sum(any(c["what"] == "game" for c in i["children"]) for i in s.values()) >= n else None
        return self.until("%d games up" % n, up)

    def alive(self, c):
        got = hs_slots.identity(c["pid"])
        return bool(got) and got[0] == c["start"]

    def test_two_at_once(self):
        a = self.start(self.kit("ka", 0.1, hold=True))
        self.playing(1)
        b = self.start(self.kit("kb", 0.1, hold=True))
        up = self.playing(2)
        self.assertEqual(sorted(up), [1, 2])
        self.assertEqual({up[1]["kit"], up[2]["kit"]}, {"ka", "kb"})
        games = [c for i in up.values() for c in i["children"] if c["what"] == "game"]
        self.assertEqual(len({os.path.dirname(c["exe"]).lower() for c in games}), 2)
        self.go("ka", "kb")
        oa, ob = a.communicate(timeout=60)[0], b.communicate(timeout=60)[0]
        self.assertEqual((a.returncode, b.returncode), (0, 0), oa + "\n----\n" + ob)
        envs = {}
        for d in os.listdir(os.path.join(self.t, "runs")):
            envs[d[:2]] = json.loads(self.text("runs/%s/L1/slot_env.json" % d))
        self.assertEqual(envs, {"ka": {"HOD_PAD": "1"}, "kb": {"HOD_PAD": "2", "HOD_INSTANCE": "12"}})
        self.assertIn("{'in': 'hodsense_copy'", oa)                # (its own copy folder too, not slot 1's)
        self.assertIn("{'in': 'hodsense_copy_2'", ob)
        self.assertIn("127.0.0.1:%d" % (self.port1 + 2), ob)          # (a kit's own script is told its run's pad)
        self.assertFalse(any(self.alive(c) for i in up.values() for c in i["children"]))
        self.assertEqual(self.slot_files(), {})
        self.assertFalse(os.path.exists(os.path.join(self.t, "hodsense_copy", "game")))
        self.assertFalse(os.path.exists(os.path.join(self.t, "hodsense_copy_2", "game")))
        r = self.text("results.md")
        self.assertTrue(r.startswith("# Results\r\n\r\nold line\r\n"))
        self.assertEqual((r.count("\n"), r.count("## ")), (r.count("\r\n"), 2))
        for k in ("ka", "kb"):
            self.assertEqual(r.count("hodsense run: fake %s" % k), 1)
        rows = self.text("index.md").splitlines()
        self.assertEqual([x.split(" | ")[2] for x in rows[2:]], ["PASS", "PASS", "owed"], rows)

    def test_one_killed_in_the_middle(self):
        a = self.start(self.kit("ka", 60))
        self.playing(1)
        b = self.start(self.kit("kb", 0.1, hold=True))
        up = self.playing(2)
        a.kill()      # (as a crash: nothing of its clean-up runs)
        a.wait()
        self.ended.append(a)
        left = up[1]["children"]
        self.assertEqual([c["what"] for c in left if c["what"] in ("game", "pad daemon") and not self.alive(c)], [])       # (its game and its pads are still up)
        c = self.start(self.kit("kc", 1))                             # (the next run takes its slot and ends what it left)
        self.until("the dead run's processes gone", lambda: not any(self.alive(x) for x in left))
        self.assertEqual([x["what"] for x in up[2]["children"] if x["what"] in ("game", "pad daemon") and not self.alive(x)],
                         [])   # (the other run's are untouched; its kit's own script ends by itself)
        oc = c.communicate(timeout=60)[0]
        self.assertEqual(c.returncode, 0, oc)
        self.assertIn("slot left by a dead run (ka", oc)
        self.assertIn("slot 1 (", oc)
        self.go("kb")
        ob = b.communicate(timeout=60)[0]
        self.assertEqual(b.returncode, 0, ob)
        self.assertEqual(self.slot_files(), {})
        self.assertEqual(self.text("results.md").count("## "), 2)     # (kb and kc; the killed run wrote none)

    def test_the_lock_goes_with_the_last_run(self):
        self.put("lock.md", "## Current holder\nnone\n")
        a = self.start(self.kit("ka", 0.1, hold=True), "--lock-min", "20")
        self.playing(1)
        b = self.start(self.kit("kb", 0.1, hold=True), "--lock-min", "30")
        self.playing(2)
        self.go("ka")
        self.assertEqual(a.wait(60), 0)
        self.assertIn("kept by hodsense run", self.text("lock.md"))
        self.assertIsNone(b.poll())
        self.go("kb")
        self.assertEqual(b.wait(60), 0)
        self.assertEqual(self.text("lock.md"), "## Current holder\nnone\n")
        self.put("lock.md", "## Current holder\nSomebody else here\n")
        c = self.start(self.kit("kc", 1), "--lock-min", "20")
        self.assertIn("held by someone else", c.communicate(timeout=60)[0])
        self.assertNotEqual(c.returncode, 0)
        self.assertEqual(self.slot_files(), {})

    def test_refused_and_waiting(self):
        a = self.start(self.kit("ka", 0.1, hold=True, alone="it measures"))
        self.playing(1)
        kb = self.kit("kb", 1)
        b = self.start(kb)
        ob = b.communicate(timeout=40)[0]
        self.assertNotEqual(b.returncode, 0)
        self.assertIn("runs alone: it measures", ob)
        self.assertIn("Nothing was launched or recorded", ob)
        b = self.start(kb, "--wait", "1")
        threading.Timer(12, self.go, ("ka",)).start()   # (by then it waits)
        ob = b.communicate(timeout=60)[0]
        self.assertEqual(b.returncode, 0, ob)
        self.assertEqual((a.wait(30), "waiting for a slot" in ob, "slot 1 (" in ob), (0, True, True), ob)
        alone = [d for d in os.listdir(os.path.join(self.t, "runs")) if d.startswith("ka")]
        self.assertEqual(json.loads(self.text("runs/%s/L1/slot_env.json" % alone[0])), {})   # (started as ever)

    def test_a_game_nobody_lists_is_seen(self):
        """_pids_of finds a stand-in by its own name and path, and no other copy's."""
        src = os.path.join(self.t, "games", "game_fake", FAKE_EXE)
        p = subprocess.Popen([src, "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL)
        self.procs.append(p)
        self.assertEqual(hs_setup._pids_of(src), [p.pid])
        self.assertEqual(hs_setup._pids_of(os.path.join(self.t, "hodsense_copy", "game", FAKE_EXE)), [])

    def test_alone_run_names_its_exe(self):
        """T-sense-exe-env-alone: a kit's script in an alone run finds this run's game in HODSENSE_EXE (vk_a3_pictures
        run 20261221-230808 read none)."""
        k = self.kit("kx", 0.1, alone="it measures")
        j = json.loads(self.text("kx/kx.json"))
        j["launches"][0]["cases"][0]["expect"] = [
            {"expr": "(e['HODSENSE_EXE'] or '').replace('\\\\', '/').endswith('/game/hs_fake_game.exe')",
             "what": "this run's game", "show": "e"}]
        self.put("kx/kx.json", json.dumps(j))
        p = self.start(k)
        o = p.communicate(timeout=60)[0]
        self.assertEqual(p.returncode, 0, o)
        self.assertNotIn("FAIL", o, o)


# ------------------------------------------------------------------------------------------------ the parts
class Parts(unittest.TestCase):
    def setUp(self):
        self.t = os.path.realpath(tempfile.mkdtemp(prefix="hs_slots_"))
        self.was = dict(hs_setup.CFG)
        hs_setup.CFG.clear()
        hs_setup.CFG.update(slots_dir=os.path.join(self.t, "slots"), games_dir=os.path.join(self.t, "games"))

    def tearDown(self):
        hs_setup.CFG.clear()
        hs_setup.CFG.update(self.was)
        shutil.rmtree(self.t, ignore_errors=True)

    def claim(self, ask=None, **kw):
        kw = dict(dict(folder=os.path.join(self.t, "slots"), base=os.path.join(self.t, "copy"), mem=lambda: 64.0, pads=[], **QUIET), **kw)
        return hs_slots.claim(ask or hs_slots.need(), "k", **kw)

    def test_slots_taken_and_given_back(self):
        a, b = self.claim(), self.claim()
        self.assertEqual((a.n, b.n), (1, 2))
        with self.assertRaisesRegex(RuntimeError, "2 runs at once are the most"):
            self.claim()
        a.give_back()
        a.give_back()
        c = self.claim()
        self.assertEqual(c.n, 1)
        d = self.claim(most=3)
        self.assertEqual((b.n, d.n), (2, 3))
        self.assertEqual(len(hs_slots.look(os.path.join(self.t, "slots"))[0]), 3)

    def test_refusals(self):
        n, live = hs_slots.need, [dict(hs_slots.need(uses=["x"], writes=["w"], keeps=["r"]), slot=1, kit="a", pid=1, xinput=[1])]
        def no(ask, live=live, **kw):
            return hs_slots.refusal(ask, live, **kw) or ""
        self.assertEqual(no(n()), "")
        self.assertIn("must be alone", no(n(alone="speed")))
        self.assertEqual(no(n(alone="speed"), []), "")
        self.assertIn("uses x", no(n(uses=["x", "y"])))
        self.assertEqual(no(n(uses=["y"], writes=["w"])), "")          # (both make it: set-ups take turns)
        self.assertIn("same file: r", no(n(writes=["r"])))
        self.assertIn("same file: w", no(n(keeps=["w"])))
        self.assertIn("only in slot 1", no(n(only=1)))
        self.assertEqual(no(n(pads=3, games=3)), "")
        self.assertIn("pads: 3 needed, 2 of 4 in use (1 not a run's)", no(n(pads=3), foreign=1))
        self.assertIn("memory", no(n(), mem=5.0))
        self.assertEqual(no(n(), mem=9.5, disk=50), "")
        self.assertIn("disk", no(n(), disk=1.0))
        self.assertIn("slot file can't be read", no(n(), [{"slot": 2}]))
        self.assertEqual(hs_slots.foreign_pads(live, [1, 3]), 1)
        self.assertEqual(hs_slots.foreign_pads(live + [{"pads": 1, "xinput": []}], [1, 3]), 0)   # (still plugging)

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_nothing_outlives_the_run(self):
        """What the run's own end did not stop is ended with the slot; what can't be ended keeps the slot and the lock."""
        real, gone = hs_slots.clear_dead.__defaults__, []
        for stays in (False, True):
            p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            try:
                a = self.claim()
                a.child(p.pid, "other exe", exe=r"C:\x\harmonyrecomp.exe")
                self.assertEqual(a.info["children"], [])
                a.child(p.pid, "game")
                if stays:
                    hs_slots.clear_dead.__defaults__ = (lambda *x: "stays",) + real[1:]
                a.give_back(last=lambda: gone.append(stays), **QUIET)
                hs_slots.clear_dead.__defaults__ = real
                self.assertEqual((p.poll() is None, gone, os.path.exists(a.path)), (stays, [False], stays))
                b = self.claim()       # (the next one ends it)
                self.assertEqual(b.n, 1)
                self.assertIsNotNone(p.wait(10))
                b.give_back(**QUIET)
            finally:
                hs_slots.clear_dead.__defaults__ = real
                p.kill()
                p.wait()

    def test_a_run_that_ends_is_whole_until_its_slot_is_free(self):
        a, seen = self.claim(), []
        folder = os.path.dirname(a.path)
        with hs_slots.held(os.path.join(folder, "admit.lock")):
            t = threading.Thread(target=lambda: a.give_back(**QUIET))
            t.start()
            time.sleep(1.0)       # (it waits for this lock: another run's look sees the run, not a file that is gone)
            live, free = hs_slots.look(folder, seen.append)
            for lk in free.values():
                lk.release()
            self.assertEqual([(r["slot"], r.get("pads")) for r in live], [(1, 1)])
        t.join(20)
        self.assertFalse(os.path.exists(a.path))
        self.assertEqual(self.claim().n, 1)

    def test_one_place_for_the_slots(self):
        d = os.path.join(self.t, "main", "tools", "hodsense")
        os.makedirs(d)
        with open(os.path.join(d, "c.json"), "w") as f:
            f.write("{}")
        hs_setup.load_config(os.path.join(d, "c.json"))   # (a worktree run with main's config: main's slots)
        self.assertEqual(hs_slots.slots_dir(), os.path.join(self.t, "main", "work", "hodsense_slots"))
        hs_setup.CFG_AT[0] = None
        self.assertEqual(hs_slots.slots_dir(), os.path.join(hs_setup.ROOT, "work", "hodsense_slots"))

    def test_be_alone(self):
        a = self.claim()
        b = self.claim()
        self.assertFalse(a.be_alone("why"))
        b.give_back()
        self.assertTrue(a.be_alone("why"))
        with self.assertRaisesRegex(RuntimeError, "runs alone: why"):
            self.claim()

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_end_only_the_one_meant(self):
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            start, exe = hs_slots.identity(p.pid)
            self.assertEqual(hs_slots.end(p.pid, start + 1, exe), "other")
            self.assertEqual(hs_slots.end(p.pid, start, r"C:\other\harmonyrecomp.exe"), "other")
            with self.assertRaises(ValueError):
                hs_slots.end(p.pid)
            self.assertIsNone(p.poll())
            self.assertEqual(hs_slots.end(p.pid, start, exe), "ended")
            self.assertEqual(hs_slots.end(p.pid, start, exe), "gone")
        finally:
            p.kill()
            p.wait()

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_a_dead_runs_games(self):
        """A game of the dead run's copy that its list does not name goes too; one older than the run stays."""
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            start, _ = hs_slots.identity(p.pid)
            f, got = os.path.join(self.t, "s.json"), []
            for t0, want in ((start + 1, []), (start, [p.pid])):
                with open(f, "w") as o:
                    json.dump({"pid": 1, "pid_start": t0, "exe": "e", "children": []}, o)
                del got[:]
                self.assertTrue(hs_slots.clear_dead(f, lambda m: None, lambda pid, s, e: got.append(pid) or "ended", lambda e: [p.pid]))
                self.assertEqual(got, want)
                self.assertFalse(os.path.exists(f))
        finally:
            p.kill()
            p.wait()

    def test_merge3(self):
        m = hs_slots.merge3
        self.assertEqual(m({"a": 1, "b": 2, "c": 3}, {"a": 9, "b": 2}, {"a": 1, "b": 5, "c": 3, "d": 4}), {"a": 9, "b": 5, "d": 4})
        self.assertEqual(m({"s": {"x": [1]}}, {"s": {"x": [1, 2], "y": 1}}, {"s": {"x": [1], "z": 7}}),
                         {"s": {"x": [1, 2], "y": 1, "z": 7}})
        self.assertEqual(m({}, {"n": 1}, {}), {"n": 1})
        self.assertEqual(m({"n": 1}, {"n": 2}, {}), {"n": 2})

    def test_files_two_processes_write(self):
        """Learned data, appended sections and index rows from four processes at once: every one of them is there."""
        j, r, x = (os.path.join(self.t, f) for f in ("l.json", "r.md", "i.md"))
        with open(r, "wb") as f:
            f.write(b"top\r\n")
        with open(x, "wb") as f:
            f.write(b"| ID | Feature | Status | Evidence | Still not covered |\n|---|---|---|---|---|\n" + b"".join(
                b"| C-%d-%d | f%d-%d | owed | - | all |\n" % (p, i, p, i) for p in range(4) for i in range(8)))
        code = ("import sys; sys.path.insert(0, %r)\nimport hs_run, hs_setup, hs_slots\n"
                "hs_setup.CFG['slots_dir'] = %r\np = int(sys.argv[1])\n"
                "for i in range(8):\n"
                "    hs_slots.merge_json(%r, lambda d: d.update({'%%d-%%d' %% (p, i): i}))\n"
                "    hs_run.append_section(%r, ['## %%d-%%d' %% (p, i), 'a' * 3000, 'end %%d-%%d' %% (p, i)])\n"
                "    hs_run.update_index_row(%r, 'C-%%d-%%d' %% (p, i), 'PASS', 'ev', '-')\n" % (
                    HERE, hs_setup.CFG["slots_dir"], j, r, x))
        ps = [subprocess.Popen([sys.executable, "-B", "-c", code, str(n)], stderr=subprocess.PIPE, text=True) for n in range(4)]
        for p in ps:
            err = p.communicate(timeout=60)[1]
            self.assertEqual(p.returncode, 0, err)
        self.assertEqual(len(json.load(open(j))), 32)
        raw = open(r, "rb").read()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        lines = raw.decode().split("\r\n")
        heads = [i for i, ln in enumerate(lines) if ln.startswith("## ")]
        self.assertEqual(len(heads), 32)
        for i in heads:
            self.assertEqual(lines[i + 2], "end " + lines[i][3:])
        self.assertEqual(open(x).read().count("| PASS |"), 32)
        self.assertEqual([f for f in os.listdir(self.t) if f.endswith(".tmp")], [])

    def test_learned_files_keep_both(self):
        import hs_menu
        import hs_stage
        keep, hs_menu.LEARNED = hs_menu.LEARNED, os.path.join(self.t, "menus.json")
        try:
            a, b = hs_menu.load_learned(), hs_menu.load_learned()
            a["edges"], b["nav"] = {"a": 1}, {"b": 2}
            hs_menu.save_learned(a)
            hs_menu.save_learned(b)
            a["edges"]["c"] = 3
            hs_menu.save_learned(a)
            self.assertEqual(json.load(open(hs_menu.LEARNED)), {"edges": {"a": 1, "c": 3}, "nav": {"b": 2}})
        finally:
            hs_menu.LEARNED = keep
        p = os.path.join(self.t, "stages.json")
        m, n = hs_stage.Memory(p), hs_stage.Memory(p)
        m.enemy("zombi")["kills"] = 2
        n.enemy("skull")["kills"] = 1
        self.assertTrue(m.save() and n.save() and m.save())
        self.assertEqual({k: v["kills"] for k, v in hs_stage.Memory(p).d["enemies"].items()}, {"zombi": 2, "skull": 1})

    def kit(self, steps=(), expect=(), **more):
        return dict({"kit": "k", "title": "t", "_path": os.path.join(self.t, "kits", "k.json"),
                     "launches": [{"id": "L", "cases": [{"id": "C", "title": "c", "steps": list(steps), "expect": list(expect)}]}]}, **more)

    def need(self, the_kit, **setup):
        os.makedirs(os.path.join(self.t, "games", "game_o"), exist_ok=True)
        open(os.path.join(self.t, "games", "game_o", "openhod.json"), "w").close()
        s = dict({"source": "game_o"}, **setup)
        return hs_slots.kit_need(the_kit, [s] * len(the_kit["launches"]), the_kit["launches"], os.path.join(self.t, "kits"))

    def test_what_a_kit_needs(self):
        n = self.need(self.kit([{"read": "enemies", "as": "e"}]))
        self.assertEqual((n["alone"], n["pads"], n["games"], n["only"]), ("", 1, 1, None))
        self.assertIn("no OpenHoD build", self.need(self.kit(), source="game_old")["alone"])
        self.assertIn("instances", self.need(self.kit(), instances={"n": 2})["alone"])
        self.assertIn("pads or pipe", self.need(self.kit(), env={"HOD_PAD": "2"})["alone"])
        self.assertIn("pads or pipe", self.need(self.kit(), toml={"hid": {"drivers": "sdl3"}})["alone"])
        n = self.need(self.kit(), launch_by="modloader", ml_pads=2, api_access={"file": "run/a.json"}, kit="../kit_x")
        self.assertEqual((n["pads"], n["games"], hs_slots.ONLINE in n["uses"]), (2, 2, True))
        self.assertEqual(n["only"], 1)   # (online: the exe Windows knows)
        self.assertEqual(sum(u.startswith(("the file", "the kit folder")) for u in n["uses"]), 2)
        self.assertIn(hs_slots.SANDBOX, self.need(self.kit([{"hs": "status", "with_box_hs": "status"}]))["uses"])
        for st, ex in (({"fps": 5, "as": "f"}, {}), ({"run": ["py", "tools/hodsense/hs_prof.py"]}, {}), ({}, {"expr": "w['fps'] >= 55"}),
                       ({}, {"expr": "(w['fps'] or 0) > 57"}), ({}, {"expr": "d['ms_a_frame'] < 17.5"})):
            k = self.kit([st], [ex])
            self.assertIn("measures speed", self.need(k)["alone"], (st, ex))
            self.assertIn("it runs alone", hs_slots.alone_warning(k))
            self.assertEqual(self.need(dict(k, alone=False))["alone"], "")
            self.assertEqual(self.need(dict(k, alone="mine"))["alone"], "mine")
            self.assertIsNone(hs_slots.alone_warning(dict(k, alone="mine")))
        self.assertIsNone(hs_slots.alone_warning(self.kit([], [{"expr": "(x['fps'] or 0) > 5"}])))
        lv = {"json": "run/l.json", "make": "mklevel_mp.py"}
        n = self.need(self.kit(), level=lv)
        self.assertEqual((len(n["writes"]), n["keeps"], len(n["uses"])), (1, [], 1))
        self.assertEqual(self.need(self.kit([{"hs": "play --level run/l.json"}]), level=lv)["keeps"], n["writes"])
        os.makedirs(os.path.join(self.t, "kits"))
        with open(os.path.join(self.t, "kits", "h.py"), "w") as f:
            f.write("p = 'work/hodsense_copy/game'")
        n = self.need(self.kit([{"run": ["py", "h.py"]}]))
        self.assertEqual((n["only"], any(u.startswith("the scripts in") for u in n["uses"])), (1, True))
        for text, only in (("connect(('127.0.0.1', 47615))", 1), ("os.environ.get('HODSENSE_PAD') or '127.0.0.1:47615'", None)):
            with open(os.path.join(self.t, "kits", "h.py"), "w") as f:
                f.write(text)
            self.assertEqual(self.need(self.kit([{"run": ["py", "h.py"]}]))["only"], only, text)
        with open(os.path.join(self.t, "kits", "h.py"), "w") as f:
            f.write("c.call('drawing.far_pictures')")
        k = self.kit([{"run": ["py", "h.py"]}])
        self.assertIn("h.py times frames", self.need(k)["alone"])
        self.assertEqual(self.need(dict(k, alone=False))["alone"], "")

    def test_desktop_lock(self):
        import datetime
        f, at = os.path.join(self.t, "lock.md"), datetime.datetime(2026, 12, 20, 23, 50)
        hs_setup.CFG["slots_dir"] = os.path.join(self.t, "slots")

        def put(h):
            with open(f, "wb") as o:
                o.write(("# t\r\n## Current holder\r\n%s\r\n\r\n## Log\r\nx\r\n" % h).encode())

        def line():
            b = open(f, "rb").read().split(b"\r\n")
            self.assertEqual(b[:2] + b[3:], [b"# t", b"## Current holder", b"", b"## Log", b"x", b""])
            return b[2].decode()
        me, take = "Game test coordinator 99", lambda m=30, now=at, who="Game test coordinator 99": hs_setup.lock_take(who, m, f, now)
        put("none")
        self.assertIsNone(take())
        self.assertEqual(line(), me + " (since 2026-12-20 23:50, expected end 00:20 KST, kept by hodsense run)")
        self.assertIsNone(take(10))            # (a shorter second run: the later end stays, over midnight too)
        self.assertIn("end 00:20", line())
        self.assertIsNone(take(60))
        self.assertIn("end 00:50", line())
        self.assertIn("someone else", take(who="Another session of the PC"))
        hs_setup.lock_give("Another session of the PC", f)
        self.assertIn(me, line())
        hs_setup.lock_give(me, f)
        self.assertEqual(line(), "none")
        put(me + " (since 2026-12-20 23:40, expected end 23:55 KST)")      # (taken by the session itself: it frees it itself)
        was = line()
        self.assertIsNone(take())
        hs_setup.lock_give(me, f)
        self.assertEqual(line(), was)
        put("Somebody else here (since x, expected end 23:36 KST)")
        self.assertIn("someone else", take())
        put("Somebody else here (since x, expected end 23:34 KST)")
        self.assertIsNone(take())
        self.assertIn(me, line())
        put("Somebody else here (since 2026-12-20 00:30, expected end 01:00 KST)")   # (a killed run's: hours past, still free)
        self.assertIsNone(take())
        put(me + " (since 2026-12-20 00:30, expected end 01:00 KST, kept by hodsense run)")
        self.assertIsNone(take())              # (my own stale line: a new one, not one with a passed end)
        self.assertIn("since 2026-12-20 23:50, expected end 00:20", line())
        put("Somebody else here, no end named")
        self.assertIn("someone else", take())

    def test_localized(self):
        k = {"_path": "x/hodsense_copy/k.json", "a": ["work/hodsense_copy/game/x.toml", r"work\\hodsense_copy\\kit", "my_hodsense_copy2", 3],
             "b": {"p": "127.0.0.1:47615"}}
        got = hs_slots.localized(k, "C:/r/work/hodsense_copy", 2)
        self.assertEqual(got["a"], ["work/hodsense_copy_2/game/x.toml", r"work\\hodsense_copy_2\\kit", "my_hodsense_copy2", 3])
        self.assertEqual((got["b"]["p"], got["_path"]), ("127.0.0.1:47620", k["_path"]))
        self.assertIs(hs_slots.localized(k, "C:/r/work/hodsense_copy", 1), k)

    def test_a_game_in_slot_6_is_another_test_copy(self):
        """run_kit's list of the test copies, read by the save check before a start: with "parallel": 6 a game in slot 5 or 6
        is another run's for a run in slot 2; a game that is no test copy, or in this run's own, still refuses."""
        sys.path.insert(0, os.path.join(HERE, ".."))
        from unittest import mock
        from hodlib import modstores, procs
        base = os.path.join(self.t, "copy")
        saves = os.path.join(hs_slots.slot_copy_dir(base, 2), "game", "user")
        exe, seen = [""], {}

        def run(kit, args, out):
            for where in (5, 6, 2, None):
                exe[0] = os.path.join(hs_slots.slot_copy_dir(base, where) if where else self.t, "game", "openhod.exe")
                seen[where] = modstores.only_other_test_copies(saves)
        slot = mock.Mock(n=2, path=os.path.join(self.t, "slots", "slot2.json"))
        args = mock.Mock(launch=None, lock_ok=True, holder=HOLDER, lock_min=None, wait=None, attach=False, pad="")
        for parallel, want in ((6, True), (None, False)):   # (without it two runs at most: no run is in slot 5 or 6)
            hs_setup.CFG.update(copy_dir=base, parallel=parallel)
            with mock.patch.object(hs_setup, "lock_ok", return_value=(True, "")), \
                    mock.patch.object(hs_setup, "base_copy_dir", return_value=base), \
                    mock.patch.object(hs_run, "slot_need", return_value={"alone": None}), \
                    mock.patch.object(hs_slots, "claim", return_value=slot), \
                    mock.patch.object(hs_run, "_run_kit", side_effect=run), \
                    mock.patch.object(procs, "processes", return_value=[(7, "openhod.exe")]), \
                    mock.patch.object(procs, "image_path", side_effect=lambda pid: exe[0]):
                hs_run.run_kit({"kit": "k", "launches": []}, args, out=lambda m: None)
            self.assertEqual(seen, {5: want, 6: want, 2: False, None: False}, parallel)

    def test_own_pads_of_the_mod_loader(self):
        sys.path.insert(0, os.path.join(HERE, "..", "modloader"))
        sys.path.insert(0, os.path.join(HERE, ".."))
        import instances
        was = os.environ.pop("HOD_OWN_PADS", None)
        try:
            self.assertEqual([instances.own_pad(n) for n in (1, 2, 3, 4)], ["1", "2", "3", "4f"])
            os.environ["HOD_OWN_PADS"] = "3,4"
            self.assertEqual([instances.own_pad(n) for n in (1, 2, 3)], ["3", "4", "3"])
        finally:
            os.environ.pop("HOD_OWN_PADS", None)
            if was is not None:
                os.environ["HOD_OWN_PADS"] = was


if __name__ == "__main__":
    if "--fake-daemon" in sys.argv:
        fake_daemon(sys.argv)
    elif "--fake-run" in sys.argv:
        sys.exit(fake_run(sys.argv[sys.argv.index("--fake-run") + 1:]))
    else:
        unittest.main()
