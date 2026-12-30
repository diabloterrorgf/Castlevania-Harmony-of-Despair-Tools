"""Tests of hs_heal (setup.keep_alive {"mem": true}): the memory heal loop for launches without the Lua engine (OpenHoD)."""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hs_heal    # noqa: E402
import hs_mi      # noqa: E402
import hs_run     # noqa: E402
import hs_setup   # noqa: E402
from test_hs_mi import kit   # noqa: E402


class Mem:
    """A writable guest: {address: bytes}; a player's entity E (local flag at +0x930) and body B (HP +4, max +0x10/+0x1C)."""

    def __init__(self, hp, mx, local=1):
        self.b = {}
        self.E, self.B = 0x1000, 0x2000
        self.put(self.E + 0x930, ">i", local)
        self.put(self.B + 4, ">f", hp)
        self.put(self.B + 0x10, ">f", mx - 10)
        self.put(self.B + 0x1C, ">f", 10.0)
        self.fail = False

    def put(self, a, fmt, v):
        for i, c in enumerate(struct.pack(fmt, v)):
            self.b[a + i] = c

    def read(self, a, n):
        return bytes(self.b.get(a + i, 0) for i in range(n))

    def write(self, a, data):
        if self.fail:
            return False
        for i, c in enumerate(data):
            self.b[a + i] = c
        return True

    def players(self):
        return {1: (self.E, 0, self.B)}

    def hp(self):
        return struct.unpack(">f", self.read(self.B + 4, 4))[0]


class HealOnce(unittest.TestCase):
    def test_period_and_guard(self):
        m = Mem(200.0, 300.0)
        last = {}
        self.assertEqual(hs_heal.heal_once(m, m.players(), 100.0, last, 2.0), (1, 0))   # (first pass heals at once)
        self.assertEqual(m.hp(), 300.0)
        m.put(m.B + 4, ">f", 250.0)
        self.assertEqual(hs_heal.heal_once(m, m.players(), 101.0, last, 2.0), (0, 0))   # (period not over)
        self.assertEqual(m.hp(), 250.0)
        m.put(m.B + 4, ">f", 40.0)                                                       # (under 25%: at once)
        self.assertEqual(hs_heal.heal_once(m, m.players(), 101.1, last, 2.0), (1, 1))
        self.assertEqual(m.hp(), 300.0)
        self.assertEqual(hs_heal.heal_once(m, m.players(), 110.0, last, 2.0), (0, 0))   # (full: nothing to write)

    def test_leaves_dead_remote_and_unreadable(self):
        m = Mem(0.0, 300.0)
        self.assertEqual(hs_heal.heal_once(m, m.players(), 1.0, {}, 2.0), (0, 0))        # (dead: no revive)
        self.assertEqual(m.hp(), 0.0)
        r = Mem(100.0, 300.0, local=2)                                                   # (a remote copy: not ours)
        self.assertEqual(hs_heal.heal_once(r, r.players(), 1.0, {}, 2.0), (0, 0))
        self.assertEqual(r.hp(), 100.0)
        n = Mem(float("nan"), 300.0)
        self.assertEqual(hs_heal.heal_once(n, n.players(), 1.0, {}, 2.0), (0, 0))
        w = Mem(100.0, 300.0)
        w.fail = True                                                                    # (write refused: not counted)
        self.assertEqual(hs_heal.heal_once(w, w.players(), 1.0, {}, 2.0), (0, 0))
        self.assertEqual(hs_heal.heal_once(w, {}, 1.0, {}, 2.0), (0, 0))                 # (not in a stage)


class Loop(unittest.TestCase):
    def test_each_instance_its_own_game(self):
        ms = {11: Mem(100.0, 300.0), 22: Mem(10.0, 500.0)}
        now = [0.0]
        logs = []
        lp = hs_heal.HealLoop(3, lambda k: {1: 11, 2: 22}[k], 2.0, logs.append, mem_fn=lambda pid: ms[pid],
                              players_fn=lambda m: m.players(), clock=lambda: now[0])
        lp.tick()
        self.assertEqual((ms[11].hp(), ms[22].hp()), (300.0, 500.0))   # (each game healed to ITS OWN max)
        self.assertEqual((lp.heals[1], lp.heals[2], lp.heals[3]), (1, 1, 0))   # (instance 3: no game yet: skipped)
        self.assertEqual(lp.guards[2], 1)
        lp.start()
        lp.stop()
        rep = "\n".join(logs)
        self.assertIn("keep_alive(mem): on for 3 instance(s)", rep)
        self.assertIn("keep_alive(mem) instance 1: on, 1 heals (0 at once", rep)
        self.assertIn("keep_alive(mem) instance 3: NOT SEEN", rep)

    def test_unreadable_game_counted(self):
        def bad(pid):
            raise OSError("gone")
        lp = hs_heal.HealLoop(1, lambda k: 5, 2.0, lambda s: None, mem_fn=bad, players_fn=lambda m: {})
        lp.tick()
        self.assertEqual(lp.errors[1], 1)

    def test_gone_pid_systemexit_does_not_kill(self):
        def gone(pid):
            raise SystemExit("cannot open process")
        lp = hs_heal.HealLoop(1, lambda k: 5, 2.0, lambda s: None, mem_fn=gone, players_fn=lambda m: {},
                              clock=lambda: 0.0)
        lp.tick()
        self.assertEqual((lp.errors[1], lp.retry[1]), (1, hs_heal.RETRY_S))


class Forms(unittest.TestCase):
    ML = {"launch_by": "modloader", "ml_pads": 2}

    def test_setup_forms(self):
        self.assertEqual(hs_setup.keep_alive_mem_every({"mem": True}), 2.0)
        self.assertEqual(hs_setup.keep_alive_mem_every({"mem": True, "every_s": 0.5}), 0.5)
        for v in (None, True, False, {"every_s": 1}, {"mem": False}):
            self.assertIsNone(hs_setup.keep_alive_mem_every(v), v)
        self.assertIsNone(hs_setup.keep_alive_every({"mem": True}))        # (no Lua mod for the mem form)
        self.assertEqual(hs_setup.keep_alive_every({"every_s": 3}), 3.0)   # (the Lua form unchanged)
        self.assertTrue(hs_setup.keep_alive_errs({"mem": "yes"}))
        self.assertTrue(hs_setup.keep_alive_errs({"mem": True, "every_s": 0}))
        self.assertTrue(hs_setup.keep_alive_errs({"mem": True, "bogus": 1}))

    def test_validate(self):
        steps = [{"inst_hs": "status", "inst": 2}]
        ok = kit(dict(self.ML, keep_alive={"mem": True, "every_s": 2}), steps)
        self.assertEqual(hs_run.validate(ok), [])
        ok2 = kit({"instances": {"n": 2}, "keep_alive": {"mem": True}}, [{"windows": 1}])
        self.assertFalse([e for e in hs_run.validate(ok2) if "keep_alive" in e])
        bad = hs_run.validate(kit({"keep_alive": {"mem": True}}, [{"press": "A"}]))
        self.assertTrue(any("keep_alive.mem" in e and "needs setup.instances or setup.ml_pads" in e for e in bad), bad)
        bad = hs_run.validate(kit(dict(self.ML, keep_alive={"mem": 1}), steps))
        self.assertTrue(any("keep_alive.mem is true or false" in e for e in bad), bad)

    def test_plan_text(self):
        t = hs_mi.plan({"instances": {"n": 2}, "keep_alive": {"mem": True}})
        self.assertTrue(any("keep_alive.mem" in x for x in t), t)
        self.assertFalse(any("Mod Loader's store" in x for x in t), t)


class MlPadsHeal(unittest.TestCase):
    def test_heal_set_and_stop(self):
        logs = []
        mp = hs_mi.MlPads(2, lambda: [], "run", logs.append)
        mp.heal_set(None)
        self.assertIsNone(mp.heal)
        mp.heal_set(2.0)
        first = mp.heal
        self.assertIsNotNone(first)
        mp.heal_set(2.0)
        self.assertIs(mp.heal, first)          # (reused between launches: not restarted)
        mp.heal_set(1.0)
        self.assertIsNot(mp.heal, first)       # (another period: replaced)
        mp.heal_set(None)
        self.assertIsNone(mp.heal)
        self.assertTrue(any("keep_alive(mem) instance 1" in x for x in logs), logs)
        mp.heal_set(2.0)
        mp.stop()
        self.assertIsNone(mp.heal)


if __name__ == "__main__":
    unittest.main()
