"""Offline tests of Game-sense's software pads (softpad.py and its place in hs_setup, hs_mi, hs_slots, hs_run). No game,
no driver: the games are pipe clients that answer as src/hod/softpad/feed.cpp of the fork does.
Run: py -3 -I tools/hodsense/test_hs_softpad.py"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import hs_mi  # noqa: E402
import hs_run  # noqa: E402
import hs_setup  # noqa: E402
import hs_slots  # noqa: E402
import softpad  # noqa: E402


class FakeGame:
    """Reads the pads as the game does and keeps every state it was sent."""

    def __init__(self, address, instance=1, answers=True):
        self.states, self.up, self.answers, self.leaves = [], threading.Event(), answers, False
        kind, _, name = address.partition(":")
        end = time.monotonic() + 5
        while True:
            try:
                if kind == "pipe":
                    self.f = open(name, "r+b", buffering=0)
                else:
                    self.s = socket.socket(socket.AF_UNIX)
                    self.s.connect(name)
                    self.f = self.s.makefile("rwb", buffering=0)
                break
            except OSError:
                if time.monotonic() > end:
                    raise
                time.sleep(0.01)
        self.f.write(json.dumps({"softpad": 1, "instance": instance, "pid": 1000 + instance}).encode() + b"\n")
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        buf = b""
        try:
            while True:
                got = self.f.read(4096)
                if not got:
                    return
                buf += got
                while b"\n" in buf:
                    line, _, buf = buf.partition(b"\n")
                    m = json.loads(line)
                    self.states.append({p.pop("id"): p for p in m["pads"]})
                    self.up.set()
                    if self.leaves:   # (closed by the thread that reads: from another one a pipe's close waits for the read)
                        self.f.close()
                        return
                    if self.answers:
                        self.f.write(b'{"ack":%d}\n' % m["seq"])
        except (OSError, ValueError):
            pass


def soon(f, s=5.0):
    end = time.monotonic() + s
    while not f():
        if time.monotonic() > end:
            return False
        time.sleep(0.01)
    return True


def ask(port, *lines):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        f = s.makefile("rw", newline="\n")
        out = []
        for ln in lines:
            f.write(ln + "\n")
            f.flush()
            out.append(f.readline().strip())
        return out


class Lines(unittest.TestCase):
    def test_state_of(self):
        for text, want in (("reset", {}), ("set", {}), ("set A,R", {"b": 0x1008}), ("set LT,X", {"lt": 255, "b": 0x4000}),
                           ("set LSU", {"ly": 32767}), ("ls -1 0.5", {"lx": -32767, "ly": 16384}), ("rsy -1", {"ry": -32767}),
                           ("raw A,LT 0 1 -1 0 0.5 1", {"b": 0x1000, "lt": 255, "rt": 255, "lx": 0, "ly": 32767, "rx": -32767, "ry": 0}),
                           ("raw - 0 0 0 0 0 0", {"lx": 0, "ly": 0, "rx": 0, "ry": 0, "lt": 0, "rt": 0})):
            self.assertEqual(softpad.state_of(text.split()), want, text)
        self.assertIsNone(softpad.state_of(["jump"]))
        for bad in ("set A,JUMP", "ls 2 0", "ls 1", "raw A 0 0", "raw A 0 0 0 0 2 0", "rsy x"):
            with self.assertRaises(ValueError, msg=bad):
                softpad.state_of(bad.split())

    def test_line_error(self):
        for good in ("unplug 1", "plug 3", "pad 2 set A", "raw A 0 0 0 0 0 0", "set A,B", "reset", "pads"):
            self.assertIsNone(softpad.line_error(good), good)
        for bad in ("", "plug", "plug 0", "unplug 1 2", "pad 2", "pad x set A", "set JUMP", "jump", "quit"):
            self.assertIsNotNone(softpad.line_error(bad), bad)

    def test_same_buttons_as_the_vigem_daemon(self):
        import hodsense
        self.assertEqual(hodsense.PAD_BUTTONS, set(softpad.BITS) | {"LT", "RT", "LSU"})


class Games(unittest.TestCase):
    def server(self, **kw):
        s = softpad.Server(softpad.new_address(), log=lambda t: None, **kw)
        self.addCleanup(s.close)
        return s

    def test_every_state_reaches_the_game(self):
        s = self.server()
        g = FakeGame(s.address, 12)   # (one port: whatever number the run gave its game)
        self.assertTrue(g.up.wait(5))
        self.assertEqual(g.states, [{1: {}}])
        n = len(g.states)
        for i in range(200):   # (short taps: each comes, in order)
            self.assertEqual(s.do(1, "set A"), "ok")
            self.assertEqual(s.do(1, "reset"), "ok")
        self.assertEqual(g.states[n:], [{1: {"b": 0x1000}}, {1: {}}] * 200)
        self.assertEqual(s.do(1, "games"), "games 1012")

    def test_plug_and_several_pads(self):
        s = self.server(pads=0)
        g = FakeGame(s.address)
        self.assertTrue(g.up.wait(5))
        self.assertEqual(g.states[-1], {})
        self.assertEqual(s.do(1, "reset"), "ok")   # (the set-up's probe, before a controller is in)
        self.assertTrue(s.do(1, "set A").startswith("error"))
        for k in (1, 2, 6):
            self.assertEqual(s.do(1, "plug %d" % k), "ok")
        self.assertEqual(s.do(1, "pad 6 raw X 0 0 0 1 0 0"), "ok")
        self.assertEqual(s.do(1, "pads"), "pads 1 2 6")
        self.assertEqual(g.states[-1][6]["b"], 0x4000)
        self.assertEqual(s.do(1, "plug 6"), "ok")   # (in already: nothing changes)
        self.assertEqual(g.states[-1][6]["b"], 0x4000)
        s.do(1, "unplug 6")
        self.assertEqual(sorted(g.states[-1]), [1, 2])
        s.do(1, "plug 6")
        self.assertEqual(g.states[-1][6], {})

    def test_games_side_by_side(self):
        s = self.server(games=5)
        gs = [FakeGame(s.address, k) for k in range(1, 6)]
        self.assertTrue(all(g.up.wait(5) for g in gs))
        s.do(5, "set B")
        s.do(2, "set A")
        self.assertEqual([g.states[-1][1].get("b", 0) for g in gs], [0, 0x1000, 0, 0, 0x2000])
        other = FakeGame(s.address, 6)   # (no such port: no pads, never another game's)
        self.assertTrue(other.up.wait(5))
        s.do(1, "set X")
        time.sleep(0.1)
        self.assertEqual(other.states, [{}])

    def test_no_game_a_stuck_game_and_a_game_that_goes(self):
        s = self.server()
        t = time.monotonic()
        self.assertEqual(s.do(1, "set A"), "ok")
        self.assertLess(time.monotonic() - t, 0.2)
        g = FakeGame(s.address)
        self.assertTrue(g.up.wait(5))
        self.assertEqual(g.states, [{1: {"b": 0x1000}}])   # (what is held already when it starts)
        g.leaves = True
        self.assertEqual(s.do(1, "reset"), "ok")
        self.assertTrue(soon(lambda: not s.games))
        stuck = FakeGame(s.address, answers=False)
        self.assertTrue(stuck.up.wait(5))
        t = time.monotonic()
        self.assertEqual(s.do(1, "reset"), "ok")
        self.assertLess(time.monotonic() - t, softpad.ACK_WAIT + 0.5)


class Process(unittest.TestCase):
    """The server as Game-sense starts it."""

    def start(self, n=1, address=None, **kw):
        socks = [socket.socket() for _ in range(n)]
        for s in socks:
            s.bind(("127.0.0.1", 0))
        ports = [s.getsockname()[1] for s in socks]
        for s in socks:
            s.close()
        address = address or softpad.new_address()
        return self.again(address, ports), address, ports

    def again(self, address, ports):
        p = subprocess.Popen(hs_setup.SOFTPAD_CMD + ["--feed", address, "--ports", ",".join(map(str, ports))], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT)
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait(), p.stdout.close()))
        self.assertTrue(soon(lambda: hs_setup.pad_probe(("127.0.0.1", ports[-1])) == "ok"))
        return p

    def test_connection_that_ends_lets_go(self):
        p, address, (port,) = self.start()
        g = FakeGame(address)
        self.assertTrue(g.up.wait(5))
        import hodsense
        pad = hodsense.Pad(("127.0.0.1", port))   # (Game-sense's own client)
        pad.hold(["A", "R"])
        self.assertEqual(g.states[-1][1], {"b": 0x1008})
        self.assertEqual(ask(port, "lines", "soft", "nonsense")[:2], ["lines ls rs raw pad plug unplug start pads games soft", "soft " + address])
        self.assertEqual(g.states[-1][1], {"b": 0x1008})   # (another client's questions let nothing go)
        for x in (pad.f, pad.s):
            x.close()
        self.assertTrue(soon(lambda: g.states[-1][1] == {}))
        self.assertEqual(hs_setup.soft_feed_of(("127.0.0.1", port)), address)
        with socket.create_connection(("127.0.0.1", port)) as s:
            s.sendall(b"quit\n")
        self.assertEqual(p.wait(10), 0)
        self.assertEqual(g.states[-1], {})   # (the pads go out before the server does)

    def test_started_again_at_the_same_address(self):
        p, address, ports = self.start(2)
        p.kill()
        p.wait()
        self.again(address, ports)
        g = FakeGame(address, 2)
        self.assertTrue(g.up.wait(5))
        ask(ports[1], "set A")
        self.assertIn({1: {"b": 0x1000}}, g.states)

    def test_ml_soft_pads(self):
        with tempfile.TemporaryDirectory() as td:
            said = []
            m = hs_mi.MlSoftPads(3, lambda: [], td, said.append)
            m.feed = softpad.new_address()
            m.start()
            try:
                gs = [FakeGame(m.feed, k) for k in (1, 2, 3)]
                self.assertTrue(all(g.up.wait(5) for g in gs))
                m.drive(3, "A:50,_:20")
                self.assertIn({1: {"b": 0x1000}}, gs[2].states)
                self.assertNotIn({1: {"b": 0x1000}}, gs[0].states + gs[1].states)
                self.assertEqual(m.slots_got, [])
                m.check()
                pid = m.proc.pid
                m.proc.kill()
                m.proc.wait()
                m.check()   # (gone mid-run: again, at the same address and ports)
                self.assertNotEqual(m.proc.pid, pid)
                g = FakeGame(m.feed, 2)
                self.assertTrue(g.up.wait(5))
                m.drive(2, "B:50")
                self.assertIn({1: {"b": 0x2000}}, g.states)
            finally:
                p = m.proc
                m.stop()
            self.assertIsNotNone(p.poll())


    def test_six_games_of_the_mod_loader(self):
        """Each game with the environment the Mod Loader's own start gives instance n (instances.start_env): its own pads."""
        sys.path.insert(0, os.path.dirname(HERE))
        from modloader import instances
        with tempfile.TemporaryDirectory() as td:
            m = hs_mi.MlSoftPads(instances.MAX, lambda: [], td, lambda t: None)
            m.feed = softpad.new_address()
            m.start()
            try:
                self.assertEqual(os.environ[hs_mi.PORTS_ENV].split(","), [m.pad_addr(n) for n in range(1, instances.MAX + 1)])
                play = {softpad.ENV: m.feed}   # (instance 1, Play: no number of its own)
                sets = {"own_pads": False, "devices": {}}
                envs = [play] + [instances.start_env(play, n, td, sets) for n in range(2, instances.MAX + 1)]
                gs = []
                for env in envs:
                    self.assertNotIn("HOD_PAD", env)
                    gs.append(FakeGame(env[softpad.ENV], int(env.get("HOD_INSTANCE") or 1)))
                self.assertTrue(all(g.up.wait(5) for g in gs))
                at = threading.Barrier(len(gs))

                def play_one(n):   # (all at the same time)
                    at.wait()
                    m.drive(n, "A:20,_:5," * n + "B:20")
                ts = [threading.Thread(target=play_one, args=(n,)) for n in range(1, len(gs) + 1)]
                for t in ts:
                    t.start()
                for t in ts:
                    t.join()
                for n, g in enumerate(gs, 1):
                    seen = [s[1].get("b", 0) for s in g.states]
                    self.assertEqual((seen.count(0x1000), seen.count(0x2000)), (n, 1), n)
                again = FakeGame(envs[3][softpad.ENV], 4)   # (instance 4 started again beside the others)
                self.assertTrue(again.up.wait(5))
                m.drive(4, "X:20")
                self.assertIn({1: {"b": 0x4000}}, again.states)
                self.assertNotIn({1: {"b": 0x4000}}, gs[4].states)
            finally:
                m.stop()
            self.assertNotIn(hs_mi.PORTS_ENV, os.environ)


class Setup(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        for name, text in (("new", b"x HOD_SOFT_PAD y"), ("old", b"an older build")):
            os.makedirs(os.path.join(self.td.name, name))
            for f, b in (("harmonyrecomp.exe", text), ("openhod.json", b"{}")):
                with open(os.path.join(self.td.name, name, f), "wb") as h:
                    h.write(b)
        was = hs_setup.CFG.get("games_dir")
        hs_setup.CFG["games_dir"] = self.td.name
        self.addCleanup(lambda: hs_setup.CFG.pop("games_dir") if was is None else hs_setup.CFG.update(games_dir=was))
        env = os.environ.pop(softpad.ENV, None)
        self.addCleanup(lambda: os.environ.pop(softpad.ENV, None) if env is None else os.environ.update({softpad.ENV: env}))

    def test_kind(self):
        for s, want in (({"source": "new"}, "soft"), ({"source": "old"}, "vigem"), ({"source": "gone"}, None),
                        ({"source": "new", "pad": "vigem"}, "vigem"), ({"source": "new", "pad": "none"}, "none"),
                        ({"source": "old", "pad": "soft"}, "soft"), ({"source": "new", "toml": {"hid": {"drivers": "sdl3"}}}, "vigem"),
                        ({"source": "new", "env": {"HOD_PAD": "2"}}, "vigem"), ({"source": "new", "env": {"HOD_PAD": "2"}, "pad": "soft"}, "soft"), ({"source": "new", "instances": {"n": 2}}, "vigem")):
            self.assertEqual(hs_setup.pad_kind(s), want, s)
        self.assertEqual(hs_setup.pad_errs({}), [])
        for s in ({"pad": "x"}, {"pad": None}, {"pad": "soft", "instances": {}, "source": "new"}):
            self.assertEqual(len(hs_setup.pad_errs(s)), int(s.get("pad") != "soft" or bool(s.get("instances"))), s)

    def test_admission(self):
        def need(**s):
            kit = {"kit": "t", "_path": "t.json", "launches": [{"id": "L1", "setup": {}, "cases": []}]}
            return hs_slots.kit_need(kit, [s], kit["launches"], self.td.name)
        a = need(source="new")
        self.assertEqual((a["pads"], a["games"], a["alone"]), (0, 1, ""))
        a = need(source="new", ml_pads=3, launch_by="modloader")
        self.assertEqual((a["pads"], a["games"]), (0, 3))
        a = need(source="old", ml_pads=3, launch_by="modloader")
        self.assertEqual((a["pads"], a["games"]), (3, 3))
        self.assertEqual(need(source="gone")["pads"], 1)
        busy = [{"slot": 1, "pads": 4, "alone": "", "kit": "k", "pid": 1}]
        self.assertIsNone(hs_slots.refusal(need(source="new"), busy, 2, foreign=1))
        self.assertIn("pads", hs_slots.refusal(need(source="old"), busy, 2))

    def make(self, name, **s):
        said = []
        su = hs_setup.Setup(dict({"copy": "t", "source": name}, **s), os.path.join(self.td.name, "run"), said.append)
        os.makedirs(os.path.join(self.td.name, "run"), exist_ok=True)
        su.copy = os.path.join(self.td.name, name)
        return su, said

    def test_pads(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        was, hs_setup.pad_port = hs_setup.pad_port, lambda: port
        self.addCleanup(lambda: setattr(hs_setup, "pad_port", was))
        su, said = self.make("new", pad="none")
        su.pads()
        try:
            self.assertEqual(os.environ[softpad.ENV], su.feed)
            self.assertEqual(ask(port, "pads"), ["pads"])
            pid = su.padd.pid
            su.s = dict(su.s, pad="soft")   # (a reuse launch with a pad, after one without)
            su.pads()
            self.assertEqual((su.padd.pid, ask(port, "pads")), (pid, ["pads 1"]))
            ask(port, "unplug 1", "plug 4")
            su.pads(quiet=True)             # (before a case: what the kit did stays)
            self.assertEqual(ask(port, "pads"), ["pads 4"])
            su.pads()                       # (the next launch starts over)
            self.assertEqual(ask(port, "pads"), ["pads 1"])
            su.padd.kill()
            su.padd.wait()
            end = time.monotonic() + 10   # (a venv's python.exe only starts the real one, which goes a moment after it)
            while hs_setup.pad_probe(("127.0.0.1", port)) != "down" and time.monotonic() < end:
                time.sleep(0.05)
            su.pads(quiet=True)   # (before each case: gone, so started again where the game looks for it)
            self.assertEqual(hs_setup.soft_feed_of(("127.0.0.1", port)), su.feed)
            self.assertEqual(su.slot_env(), {})
            other, _ = self.make("new")   # (left up by another run: its games' address)
            other.pads()
            self.assertEqual((other.feed, other.padd), (su.feed, None))
            old, _ = self.make("old")
            with self.assertRaisesRegex(RuntimeError, "needs the other kind"):   # (never software pads for a game that reads ViGEm)
                old.pads()
            self.assertNotIn(softpad.ENV, os.environ)
        finally:
            su.stop()
        self.assertIsNone(su.padd)
        with self.assertRaisesRegex(RuntimeError, "no software pads"):
            self.make("old", pad="soft")[0].pads()

    def test_reuse_with_the_other_kind(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        fake = os.path.join(self.td.name, "fake_vigem.py")   # (a daemon that knows paddaemon.py's lines only)
        with open(fake, "w") as f:
            f.write("import socket,sys\ns=socket.create_server(('127.0.0.1',int(sys.argv[2])))\nwhile 1:\n c,_=s.accept(); f=c.makefile('rw')\n"
                    " for ln in f:\n  if ln=='quit\\n': sys.exit()\n  f.write('slot 2\\n' if ln=='xinput\\n' else 'ok\\n'); f.flush()\n")
        for name, new in (("pad_port", lambda: port), ("PADD_CMD", [sys.executable, "-I", fake])):
            self.addCleanup(setattr, hs_setup, name, getattr(hs_setup, name))
            setattr(hs_setup, name, new)
        su, said = self.make("new")
        su.s = dict(su.s, env={"HOD_PAD": "1"})
        try:
            su.pads()
            self.assertEqual((hs_setup.soft_feed_of(("127.0.0.1", port)), su.pad_slot), (None, 2))
            self.assertNotIn(softpad.ENV, os.environ)
            be = hs_run.LiveBackend(0, {}, 1, "127.0.0.1:%d" % port, None)
            self.assertIn("no software pads", be.pad_line("unplug 1"))   # (never a PASS that did nothing)
            su.s = dict(su.s, env={})
            su.pads()
            self.assertEqual((hs_setup.soft_feed_of(("127.0.0.1", port)), su.pad_slot), (os.environ[softpad.ENV], None))
            self.assertEqual((be.pad_line("unplug 1"), be.pad_line("pads"), su.pads_said()), ("ok", "pads", "software pads"))
            su.s = dict(su.s, ml_pads=2)   # (from one game to two: another server)
            su.pads()
            self.assertEqual((su.padd, su.mlpads.n), (None, 2))
            su.s = dict(su.s, pad="vigem")
            su.s.pop("ml_pads")
            su.pads()
            self.assertIsNone(hs_setup.soft_feed_of(("127.0.0.1", port)))
            self.assertNotIn(softpad.ENV, os.environ)
        finally:
            su.stop()

    def test_kit_check(self):
        def errs(step, **s):
            return [e for e in hs_run.validate({"kit": "t", "setup": dict({"copy": "t"}, **s), "launches": [
                {"id": "L1", "cases": [{"id": "C1", "steps": [step], "expect": []}]}]}) if "pad" in e]
        self.assertEqual(errs({"pad_line": "unplug 1"}), [])
        self.assertEqual(len(errs({"pad_line": "unplug"})), 1)
        self.assertEqual(len(errs({"pad_line": "unplug 1"}, pad="vigem")), 1)
        self.assertEqual(len(errs({"pad_line": "unplug 1"}, source="old")), 1)   # (it falls back to ViGEm by itself)
        self.assertEqual(errs({"pad_line": "unplug 1"}, source="new"), [])
        self.assertEqual(len(errs({"press": "A"}, pad="usb")), 1)
        ml = {"launch_by": "modloader", "source": "new"}
        for step in ({"inst_pad": "A:50", "inst": 4, "with_inst_hs": {"5": "status", "6": "status"}},   # (each has its own)
                     {"watch": "ctrl", "inst": 1, "seconds": 1, "as": "w", "with_inst_pad": {"4": "R:50", "5": "L:50", "6": "A:50"}}):
            self.assertEqual(errs(step, ml_pads=6, **ml), [])
        self.assertEqual(errs({"press": "A"}, ml_pads=6, **ml), [])
        self.assertEqual(len(errs({"press": "A"}, ml_pads=7, **ml)), 1)
        self.assertEqual(len(errs({"press": "A"}, ml_pads=6, **dict(ml, source="old"))), 1)


if __name__ == "__main__":
    unittest.main()
