"""Tests of hs_spawners (read spawners, its respawn watch) and poison_kill's pick, on a small synthetic guest."""
import json
import os
import re
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hodsense as hs    # noqa: E402
import hs_run            # noqa: E402
import hs_spawners as sp   # noqa: E402

MGR, SPAWNER, SLOTS, SLOT, CHILD = 0x1000, 0x2000, 0x3000, 0x3100, 0x4000


class M:
    def __init__(self):
        self.b = {}

    def put(self, a, fmt, *v):
        self.write(a, struct.pack(fmt, *v))

    def write(self, a, data):
        for i, c in enumerate(data):
            self.b[a + i] = c

    def read(self, a, n):
        return bytes(self.b.get(a + i, 0) for i in range(n))


class Sn:
    """What hs_spawners and poison_kill use of a Sense: mem, m, table, entities."""

    def __init__(self, kids=2):
        self.m = M()
        self.mem = hs.Mem(self.m)
        p = self.m.put
        p(sp.ENEMY_MANAGER, ">I", MGR)
        p(MGR + 668, ">II", 0x900, 0x908)
        p(0x900, ">II", 0x50007, 0x60008)   # (the second handle is stale: not in the table)
        p(SPAWNER + 196, ">4f", 840, 6623, 910, 6623)
        p(SPAWNER + 212, ">II", 1, 9)
        p(SPAWNER + 240, ">II", SLOTS, SLOTS + 4 * kids)
        p(SPAWNER + 252, ">I", 3)
        self.kids = kids
        for i in range(kids):
            p(SLOTS + 4 * i, ">I", SLOT + 32 * i)
            p(SLOT + 32 * i, ">I", 0x10020 + i)
            p(SLOT + 32 * i + 8, ">3f", 0.0, 850.0 + i, 6624.0)
            p(CHILD + 0x1000 * i + 0x98, ">f", 9.0)
            p(CHILD + 0x1000 * i + hs_run.ENEMY_NET_ID, ">H", (5, 2)[i % 2])

    def table(self):
        return [(0x50007, SPAWNER)] + [(0x10020 + i, CHILD + 0x1000 * i) for i in range(self.kids)]

    def entities(self):
        return [dict(tag="E%d" % i, kind="E", handle=0x10020 + i, obj=CHILD + 0x1000 * i, name="zombi", x=850.0 + i,
                     y=6625.0, hp=9.0, dead=0) for i in range(self.kids)]


class Spawners(unittest.TestCase):
    def test_read(self):
        v = hs_run.read_state(Sn(), {"read": "spawners"}, 1)
        self.assertEqual(len(v), 1)
        s = v[0]
        self.assertEqual((s["id"], s["respawns"], s["total"], s["box"]), (3, 1, 9, [840, 6623, 910, 6623]))
        self.assertEqual([(x["idx"], x["waiting"], x["x"], x["child"]["name"]) for x in s["slots"]],
                         [(0, 0, 850.0, "zombi"), (1, 0, 851.0, "zombi")])
        json.dumps(v)

    def test_no_stage(self):
        sn = Sn()
        sn.m.put(sp.ENEMY_MANAGER, ">I", 0)
        self.assertIsNone(sp.spawners(sn))
        self.assertIsNone(sp.read(sn, {"seconds": 0.01, "every_ms": 1}))

    def test_watch(self):
        sn, t = Sn(), [0.0]

        def sleep(s):
            t[0] += 1.0
            if t[0] == 2:
                sn.m.put(SLOT + 32 + 4, ">B", 1)
                sn.m.put(SLOT + 32 + 12, ">f", 877.25)
            if t[0] == 5:
                sn.m.put(SLOT + 32 + 4, ">B", 0)
        sn.entities = lambda: [dict(e, x=e['x'] + (100 if t[0] > 5 else 0)) for e in Sn.entities(sn)]
        v = sp.watch(sn, 15, clock=lambda: t[0], sleep=sleep)
        self.assertEqual([(r["t"], r["spawner"], r["idx"], r["x"]) for r in v["respawns"]], [(5.0, 3, 1, 877.25)])
        self.assertEqual(v["respawns"][0]["child"]["x"], 951.0)   # (from the read after the respawn)
        self.assertEqual(sp.watch(Sn(), 3, clock=lambda: t[0], sleep=sleep)["respawns"], [])

    def test_wired(self):
        f32 = lambda v: struct.unpack(">f", struct.pack(">f", v))[0]
        tenth = f32(0.1)
        for n in range(65536, 81919, 3):
            self.assertTrue(sp.wired(f32(f32(n) * tenth)), n)
        self.assertFalse(sp.wired(f32(7312.437)))

    def test_pick(self):
        sn = Sn()
        dies = lambda s: sn.m.put(CHILD + hs_run.ENEMY_DYING, ">B", 1)
        ok, txt = hs_run.poison_kill(sn, "zombi", wait=0.0)
        self.assertFalse(ok)
        self.assertIn("2 live enemies", txt)
        ok, txt = hs_run.poison_kill(sn, "zombi", wait=5, sleep=dies, pick="last")
        self.assertTrue(ok, txt)   # (net id 5: the first child here)
        self.assertEqual(sn.mem.u8(CHILD + hs_run.ENEMY_POISON), 1)
        self.assertEqual(sn.mem.u8(CHILD + 0x1000 + hs_run.ENEMY_POISON), 0)
        self.assertFalse(hs_run.poison_kill(sn, "skeleton", wait=0.0, pick="last")[0])

    def test_pick_all(self):
        sn, log = Sn(3), []
        write = sn.m.write
        sn.m.write = lambda a, d: (log.append(a), write(a, d))

        def dies(s):
            for i in range(3):
                write(CHILD + 0x1000 * i + hs_run.ENEMY_DYING, b"\x01")
        ok, txt = hs_run.poison_kill(sn, "zombi", wait=5, sleep=dies, pick="all")
        self.assertTrue(ok, txt)
        self.assertEqual(log[-3:], [CHILD + 0x1000 * i + hs_run.ENEMY_POISON for i in range(3)])   # (last, together)
        for i in range(3):
            self.assertEqual(sn.mem.f32(CHILD + 0x1000 * i + hs_run.ENEMY_HP), 1.0)
        ok, txt = hs_run.poison_kill(Sn(3), "zombi", wait=0.0, pick="all")
        self.assertFalse(ok)
        self.assertIn("0 of 3", txt)
        self.assertFalse(hs_run.poison_kill(Sn(3), "skeleton", wait=0.0, pick="all")[0])

    def test_validate(self):
        def errs(step):
            return hs_run.validate({"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [
                {"id": "C", "title": "t", "steps": [step]}]}]})
        self.assertEqual(errs({"poison_kill": "zombi", "pick": "last"}), [])
        self.assertEqual(errs({"poison_kill": "zombi", "pick": "all"}), [])
        self.assertTrue(errs({"poison_kill": "zombi", "pick": "first"}))
        self.assertTrue(errs({"remove_enemy": "zombi", "pick": "last"}))
        self.assertEqual(errs({"read": "spawners", "seconds": 5, "as": "s"}), [])


if __name__ == "__main__":
    unittest.main()
