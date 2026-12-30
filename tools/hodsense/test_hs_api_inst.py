"""Offline tests of several OpenHoD games in one kit (launch_by modloader with ml_pads and setup.api_access): each
instance is read through its own access file, the heal loop goes through player.heal (T-sense-openhod-api).

    py -3 -I tools/hodsense/test_hs_api_inst.py"""
import json
import os
import shlex
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import hs_api  # noqa: E402
import hs_heal  # noqa: E402
import hs_mi  # noqa: E402
import hs_run  # noqa: E402
import hs_setup  # noqa: E402


class Game:
    """A fake API client: one local player (number), one remote."""

    def __init__(self, name, number, hp=100.0, hp_max=300.0):
        self.name, self.number, self.hp, self.hp_max, self.closed, self.calls = name, number, hp, hp_max, False, []

    def call(self, fn, args=None):
        self.calls.append(fn)
        if fn == "players":
            return [{"h": "p:9:1", "local": False, "number": 12}, {"h": "p:1:1", "local": True, "number": self.number}]
        if fn == "player.get":
            assert args["h"] == "p:1:1"
            return {"hp": self.hp, "hp_max": self.hp_max}
        if fn == "player.heal":
            assert args["h"] == "p:1:1"
            self.hp += args["hp"]
            return {"hp": self.hp}
        raise AssertionError(fn)

    def batch(self, calls):
        return [{"ok": self.call(c if isinstance(c, str) else c[0], None if isinstance(c, str) else c[1])} for c in calls]

    def close(self):
        self.closed = True


class Instances(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hs_inst_")
        self.games = {1: Game("g1", 8), 2: Game("g2", 9)}
        self.pids = {1: 11, 2: 22}
        self.asked, self.opened = [], []
        self.keep = hs_api.pool_client, hs_api.pool_release

        def pool_client(path, *a, **k):
            with open(path) as f:
                n = json.load(f)["instance"]
            self.opened.append(n)
            return self.games[n]
        hs_api.pool_client, hs_api.pool_release = pool_client, lambda c: c.close()
        self.logs = []
        self.mp = hs_mi.MlPads(2, lambda: [11, 22], self.tmp, self.logs.append, api=True)
        for n in (1, 2):
            self.mp.bridges[n] = type("Br", (), {"addr": lambda s: "127.0.0.1:1", "close": lambda s: None})()
        self.be = be = hs_run.LiveBackend(11, {}, 1)
        be.api_access, be.api_levels, be.ml_url = os.path.join(self.tmp, "a.json"), ("read", "control"), "http://x"
        be.ml = self.ml
        be.mi, self.mp.backend = self.mp, be

    def tearDown(self):
        hs_api.pool_client, hs_api.pool_release = self.keep

    def ml(self, _where, path, body):
        self.asked.append(body)
        n = body.get("instance", 1)
        if n not in self.pids:
            return {"error": "instance %d was not started" % n}
        with open(body["file"], "w") as f:
            json.dump({"instance": n}, f)
        return {"ok": True, "file": body["file"], "pid": self.pids[n]}

    def test_each_instance_its_own_file_and_player(self):
        self.assertEqual(self.mp.player_of(1), hs_api.slot_of(8))
        self.assertEqual(self.mp.player_of(2), hs_api.slot_of(9))
        self.assertEqual([b["file"] for b in self.asked], [os.path.join(self.tmp, x) for x in ("a.json", "a.inst2.json")])
        self.assertEqual([b.get("instance") for b in self.asked], [None, 2])   # (an older loader still serves instance 1)
        self.assertEqual(self.asked[1]["levels"], ["read", "control"])
        self.assertEqual(self.opened, [1, 2])

    def test_hs_command_line(self):
        import subprocess
        ran, keep = [], subprocess.run

        def run(cmd, **k):
            ran.append(cmd)
            return type("R", (), {"returncode": 0, "stdout": "ok\n", "stderr": ""})()
        hs_mi.subprocess.run = run
        try:
            self.assertEqual(self.mp.hs(2, ["read", "status"])[0], 0)
            self.assertEqual(self.mp.hs(2, ["press", "A"])[0], 0)
            del self.pids[2]
            self.games[2].closed = True     # (its game ended: no file to be had, so the command fails by name)
            rc, lines = self.mp.hs(2, ["read", "status"])
        finally:
            hs_mi.subprocess.run = keep
        self.assertEqual(ran[0][ran[0].index("--api-access") + 1], os.path.join(self.tmp, "a.inst2.json"))
        self.assertEqual(ran[0][ran[0].index("--pid") + 1], "22")
        self.assertNotIn("--api-access", ran[1])            # (a pad command reads no state)
        self.assertEqual((rc, len(ran)), (1, 2))
        self.assertIn("instance 2's game API is not there", lines[0])

    def test_hs_pictures_in_the_run_folder(self):
        import subprocess
        ran, keep = [], subprocess.run

        def run(cmd, **k):
            ran.append(cmd)
            return type("R", (), {"returncode": 0, "stdout": "ok\n", "stderr": ""})()
        hs_mi.subprocess.run = run
        try:
            self.mp.hs(2, ["overlay", "shot"])
            self.be.shots_dir = os.path.join(self.tmp, "run", "shots")
            self.mp.hs(2, ["overlay", "shot"])
        finally:
            hs_mi.subprocess.run = keep
        self.assertNotIn("--shots-dir", ran[0])     # (no run folder yet)
        at = ran[1].index("--shots-dir")
        self.assertEqual(ran[1][at + 1], self.be.shots_dir)
        self.assertLess(at, ran[1].index("overlay"))   # (hodsense's own option, not the command's)

    def test_wrong_game_refused(self):
        self.pids[2] = 33
        with self.assertRaises(RuntimeError) as e:
            self.be.api_sense(2)
        self.assertIn("pid 33", str(e.exception))

    def test_step_on_an_instance(self):
        seen = []

        class R:
            b, player = self.be, 1

            def step(self, st, *_a):
                seen.append((self.b.sense()._client().name, self.b.pid, self.player, self.b.api_file()))
                return True, "x"

            def out(self, s):
                pass
        r = R()
        hs_mi.step(r, None, {"watch": "ctrl", "inst": 2, "seconds": 1}, {}, {}, self.tmp)
        self.assertEqual(seen, [("g2", 22, hs_api.slot_of(9), os.path.join(self.tmp, "a.inst2.json"))])
        self.assertEqual((self.be.api_inst, self.be.pid, self.be.sense()._client().name), (1, 11, "g1"))

    def test_heal_through_the_api(self):
        self.games[2].hp = 10.0
        lp = hs_heal.HealLoop(2, self.mp.pid_of, 2.0, self.logs.append, clock=lambda: 50.0, client_fn=self.mp._api_client,
                              mem_fn=lambda pid: self.fail("memory"), players_fn=lambda m: self.fail("memory"))
        lp.tick()
        self.assertEqual((self.games[1].hp, self.games[2].hp), (300.0, 300.0))
        self.assertEqual((lp.heals, lp.guards, lp.errors), ({1: 1, 2: 1}, {1: 0, 2: 1}, {1: 0, 2: 0}))
        self.games[1].hp = 200.0
        lp.tick()                                           # (healed under every_s ago and over the guard: later)
        self.assertEqual(self.games[1].hp, 200.0)
        self.games[2].hp = 0.0
        lp.tick()
        self.assertEqual(self.games[2].hp, 0.0)             # (dead: no revive)
        self.be.close()
        n = len(self.opened)
        lp.tick()                                           # (the launch is over: no new pipe)
        self.assertEqual((len(self.opened), lp.errors), (n, {1: 1, 2: 1}))
        self.assertTrue(self.games[1].closed and self.games[2].closed)

    def test_kit_check(self):
        s = {"launch_by": "modloader", "ml_pads": 2, "keep_alive": {"mem": True}, "api_access": {"file": "a.json"}}
        self.assertIn("player.heal", "".join(hs_setup.api_access_errs(s)))
        s["api_access"]["levels"] = ["read", "control"]
        self.assertEqual(hs_setup.api_access_errs(s), [])
        self.assertIn("ml_pads", "".join(hs_setup.api_access_errs({"instances": {"n": 2}, "api_access": {"file": "a.json"}})))

    def test_access_files_found(self):
        for f in ("a.json", "a.inst2.json", "a.inst3.json", "b.inst2.json"):
            open(os.path.join(self.tmp, f), "w").close()
        got = hs_setup._inst_access_files((os.path.join(self.tmp, "a.json"),))
        self.assertEqual(sorted(map(os.path.basename, got)), ["a.inst2.json", "a.inst3.json"])


class Box(unittest.TestCase):
    """setup.api_access.box: the box's game read through its API (hs_run.LiveBackend.box_hs)."""
    FILE = "C:\\share\\out\\api\\box.json"

    def setUp(self):
        self.lines, self.reply = [], {"ok": True}
        self.be = be = hs_run.LiveBackend(11, {}, 1)
        be.api_box = {"file": self.FILE, "ml_port": 8780}

        def box(line):
            self.lines.append(line)
            if line.startswith("ml "):
                return self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
            return json.dumps({"rc": 0, "out": ['{"x": 1}']})
        be.box = box

    def argv(self, i=-1):
        """What the box's agent hands its hodsense (it splits the line POSIX-style)."""
        self.assertTrue(self.lines[i].startswith("hs "))
        return shlex.split(self.lines[i][3:])

    def test_state_command(self):
        self.assertEqual(self.be.box_hs(["--player", "2", "read", "status"]), (0, ['{"x": 1}']))
        cmd, path, body = self.lines[0].split(None, 2)   # (as the agent splits it)
        self.assertEqual((cmd, path), ("ml", "/api/test/api_access"))
        self.assertEqual(json.loads(body), {"file": self.FILE, "levels": ["read", "control"]})
        self.assertEqual(self.argv(), ["--api-access", self.FILE, "--player", "2", "read", "status"])

    def test_box_read(self):
        self.assertEqual(self.be.box_read({"read": "status", "on": "box"}), {"x": 1})
        self.assertEqual(self.argv()[:2], ["--api-access", self.FILE])

    def test_api_command(self):
        self.be.box_hs(["api", "players", "--args", "{}"])
        self.assertEqual(len(self.lines), 1)   # (the box's hodsense asks the Mod Loader itself)
        self.assertEqual(self.argv(), ["api", "players", "--args", "{}", "--access", self.FILE, "--ml-port", "8780"])

    def test_pad_command_and_no_box_setup(self):
        self.be.box_hs(["press", "A"])
        self.assertEqual(self.lines, ["hs press A"])
        self.be.api_box = None
        self.be.box_hs(["read", "status"])
        self.assertEqual(self.lines[1:], ["hs read status"])

    def test_no_access_file_never_reads_memory(self):
        for self.reply, word in (({"http": 403, "body": "the test access endpoint is off"}, "endpoint is off"),
                                 ("error URLError: refused", "FAIL")):
            del self.lines[:]
            rc, out = self.be.box_hs(["read", "status"])
            self.assertEqual((rc, len(self.lines)), (1, 1))
            self.assertIn(word, out[0])

    def test_kit_check(self):
        def errs(step, box):
            aa = {"file": "a.json"}
            if box is not None:
                aa["box"] = box
            return [e for e in hs_run.validate({"id": "k", "launches": [{"id": "L", "setup": {
                "copy": "x", "start": {"fast": True}, "api_access": aa}, "cases": [{"id": "C", "steps": [step]}]}]})
                if "OpenHoD run" in e or "api_access.box" in e]
        good = {"file": self.FILE, "ml_port": 8780}
        self.assertEqual(errs({"box_hs": "read status"}, good), [])
        self.assertTrue(errs({"box_hs": "api players --access C:/x.json"}, good))
        self.assertTrue(errs({"hs": "status", "with_box_hs": "--api-access C:/x.json play"}, good))
        self.assertTrue(errs({"read": "banks", "on": "box", "as": "b"}, good))
        self.assertEqual(errs({"read": "banks", "on": "box", "as": "b"}, None), [])
        for bad in ({}, None.__class__, {"file": "api/box.json", "ml_port": 8780}, {"file": self.FILE},
                    {"file": self.FILE, "ml_port": "8780"}):
            self.assertTrue(errs({"box_hs": "status"}, bad), bad)


class OneGameOnline(unittest.TestCase):
    """One game of this launch in a room with a phone or another PC (no ml_pads): its steps act for its own player, which
    online is not player 1 (the host 9, a guest 10); offline and without an answer everything is as ever."""

    def setUp(self):
        self.mains = []
        self.be = hs_run.LiveBackend(4242, {}, 1, "127.0.0.1:47111", None)
        real = self.be.hs_mod
        self.be.hs_mod = type("Hs", (), {"api_argv": staticmethod(real.api_argv), "main": lambda _s, full: self.mains.append(full) or 0})()
        self.be.api_access = "a.json"
        self.r = hs_run.Runner({"kit": "k", "title": "t", "launches": []}, self.be, lambda m: None)

    def play(self, number, local=True):
        self.game = Game("pc", number)
        if not local:
            self.game.call = lambda fn, args=None: []
        self.be._api_sense = hs_api.ApiSense(self.game, lambda: self.game)

    def player(self, step):
        del self.mains[:]
        ok, txt = self.r.step(step, {}, {}, "")
        self.assertTrue(ok, txt)
        self.assertEqual((self.be.player, self.r.player), (1, 1))   # (for this step only)
        full = self.mains[0]
        return full[full.index("--player") + 1]

    def test_acts_for_its_own_player(self):
        for number, want in ((32, "9"), (33, "10"), (65, "66"), (0, "1"), (2, "1")):   # (offline 0 to 3: the kit's player)
            self.play(number)
            for argv in ("walk --to 862", "strike nearest", "act open boss --timeout 60", "play --until time"):
                self.assertEqual(self.player({"hs": argv}), want, (number, argv))
        self.play(33, local=False)                                  # (not in a stage)
        self.assertEqual(self.player({"hs": "walk --to 862"}), "1")

    def test_a_kit_that_names_a_player_keeps_it(self):
        self.play(33)
        self.assertEqual(self.player({"hs": "walk --to 862", "player": 1}), "1")
        self.player({"hs": "--player 9 status"})
        self.assertEqual([self.mains[0][i + 1] for i, a in enumerate(self.mains[0]) if a == "--player"][-1], "9")

    def test_reads_and_watches(self):
        self.play(33)
        seen = []
        self.r.read_sense = lambda sn, st, pl: seen.append(pl) or {"x": 1}
        self.r._watch = lambda st, end, every, outl, t0: seen.append(self.r.player) or [{"x": 1}]
        self.assertTrue(self.r.step({"read": "ctrl", "fields": ["x"], "as": "v"}, {}, {}, "")[0])
        self.assertTrue(self.r.step({"watch": "ctrl", "fields": ["x"], "seconds": 0.1, "as": "w"}, {}, {}, "")[0])
        self.assertEqual(seen, [10, 10])

    def test_no_answer_and_no_question(self):
        self.play(33)
        self.game.batch = lambda calls: (_ for _ in ()).throw(TimeoutError("no frame"))
        self.assertEqual(self.player({"hs": "walk --to 862"}), "1")
        self.play(33)
        self.player({"hs": "wait stage"})                           # (these name no player: the game is not asked for one)
        self.player({"hs": "key HOME"})
        self.assertEqual(self.game.calls, [])
        self.be.api_access = None                                   # (no game API: nothing is asked, nothing is opened)
        self.be.online_slot = lambda: self.fail("asked")
        self.assertEqual(self.player({"hs": "walk --to 862"}), "1")


if __name__ == "__main__":
    unittest.main()
