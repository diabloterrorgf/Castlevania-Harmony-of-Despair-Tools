"""Offline tests: where a game's memory is found (ctrlmem.find_base, Live) and a player's feet from their own body box."""
import ctypes
import math
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctrlmem as cm   # noqa: E402
import hodsense as hs   # noqa: E402
import hs_act   # noqa: E402
import hs_api   # noqa: E402
import hs_menu   # noqa: E402
import hs_nav   # noqa: E402
import hs_status   # noqa: E402


def host(*bases, broken=()):
    """read_host of a process with the exe image at each of these bases (broken: only the first constant there)."""
    m = {b + a: v for b in bases for a, v in cm.BASE_SIGN}
    m.update({b + cm.BASE_SIGN[0][0]: cm.BASE_SIGN[0][1] for b in broken})
    return lambda at, n: m.get(at)


class FakeLive(cm.Live):
    """Live without a process: host memory from a dict, its age given."""

    def __init__(self, mem, base=None, age=100.0):
        self.mem, self.given, self.base, self.pid, self._age = mem, base, None, 77, age

    def _host(self, at, n):
        return self.mem(at, n)

    def age(self):
        return self._age


class Base(unittest.TestCase):
    def test_each_base(self):
        for n in (32, 33, 34, 46):
            self.assertEqual(cm.find_base(host(1 << n)), 1 << n)
        self.assertIsNone(cm.find_base(host()))
        self.assertEqual(cm.find_base(host(1 << 34, broken=[1 << 32, 1 << 33])), 1 << 34)

    def test_two_games(self):
        a, b = FakeLive(host(1 << 32)), FakeLive(host(1 << 33))
        at, want = cm.BASE_SIGN[0]
        self.assertEqual((a.read(at, 4), b.read(at, 4)), (want, want))
        self.assertEqual((a.base, b.base), (1 << 32, 1 << 33))

    def test_not_found(self):
        m = FakeLive(host(), age=2.0)   # (still loading: no value yet, and no error)
        self.assertIsNone(m.read(0x8291D968, 4))
        m.mem = host(1 << 33)           # (loaded now: the same reader finds it)
        self.assertEqual(m.read(*[cm.BASE_SIGN[1][0], 4]), cm.BASE_SIGN[1][1])
        self.assertIsNone(FakeLive(host(), age=None).read(0x8291D968, 4))   # (the game has ended)
        with self.assertRaisesRegex(cm.BaseNotFound, "process 77"):
            FakeLive(host()).read(0x8291D968, 4)
        self.assertFalse(FakeLive(host(), age=2.0).write(0x8291D968, b"\0"))

    def test_given_base_is_checked(self):
        self.assertEqual(FakeLive(host(1 << 33), base=1 << 33).find(), 1 << 33)
        with self.assertRaisesRegex(cm.BaseNotFound, "--base 0x100000000"):
            FakeLive(host(1 << 33), base=1 << 32).find()

    def test_own_process(self):
        """The real Windows calls, on this process: no game image in it, and it is young."""
        m = cm.Live(os.getpid())
        self.assertTrue(0 <= m.age() < 3600)
        buf = ctypes.create_string_buffer(b"hello")
        self.assertEqual(m._host(ctypes.addressof(buf), 5), b"hello")
        self.assertIsNone(cm.find_base(m._host))

    def test_memory_search(self):
        """hs_menu's searches walk the process's pages from the base: a fresh reader finds it first."""
        m = cm.Live(os.getpid())   # (no game image in this young process: nothing to search, no error)
        self.assertEqual(hs_menu._spans(m, 0x10000, 0x20000), [])
        buf = ctypes.create_string_buffer(b"hodsense", 64)
        at, real = ctypes.addressof(buf), cm.find_base
        cm.find_base = lambda read, bases=None: at - 0x10000
        try:
            m = cm.Live(os.getpid())
            self.assertEqual(hs_menu._spans(m, 0x10000, 0x10040), [(0x10000, 64)])
            self.assertEqual(m.read(0x10000, 8), b"hodsense")
        finally:
            cm.find_base = real


class Feet(unittest.TestCase):
    BOXES = {"Soma": (736.0, -40.0, -1.0), "Alucard": (711.0, -19.0, 24.0), "Axe Armor": (711.0, -8.0, 24.0),
             "Maria": (714.0, -10.0, 21.0), "Richter": (712.0, -20.0, 23.0), "a mod's": (700.5, -10.0, 34.5)}

    def test_rule(self):
        for who, (y, top, bottom) in self.BOXES.items():
            self.assertEqual(cm.feet_y(y, bottom), 736.0, who)
        for a, b in ((None, 1.0), (1.0, None), (float("nan"), 1.0)):
            self.assertTrue(math.isnan(cm.feet_y(a, b)))

    def test_heights(self):
        """nav's body heights of the characters whose position is above their feet: feet to the box's top."""
        for char, who in ((2, "Alucard"), (5, "Richter"), (9, "Maria"), (16, "Axe Armor")):
            y, top, _ = self.BOXES[who]
            self.assertEqual(hs_nav.Model(char, path=os.devnull).height, 736.0 - (y + top), who)

    def test_memory_route(self):
        m, a = hs.synth()
        for who, (y, top, bottom) in self.BOXES.items():
            m.put(a["P"] + 0x8D8, ">f", y)
            m.put(a["P"] + 0x980, ">4f", -4.0, top, 4.0, bottom)
            sn = hs.Sense(m)
            e = next(e for e in sn.entities() if e["kind"] == "P")
            self.assertEqual((e["y"], e["pos_y"]), (736.0, y), who)
            self.assertEqual(e["default_hurt"][1::2], (y + top, y + bottom), who)
            p = hs_act.player(sn, 1)
            self.assertEqual((p["y"], p["pos_y"]), (736.0, y), who)
            self.assertEqual(hs_status.players(sn)[0]["y"], 736.0, who)

    def test_api_rows(self):
        for who, (y, top, bottom) in self.BOXES.items():
            self.assertEqual(hs_api.feet({"y": y, "hurt": [-4.0, top, 4.0, bottom]}), 736.0, who)
        self.assertTrue(math.isnan(hs_api.feet({"y": 700.0})))
        self.assertTrue(math.isnan(hs_api.feet({"y": None, "hurt": [0, 0, 0, 0]})))

    def test_nav_finds_the_spot(self):
        """The case of the bug: Alucard standing at y 711 on a floor at 736 has a stand spot."""
        g = hs.Grid(20, 20, bytearray(0x3 if r == 16 else 0 for r in range(20) for _ in range(20)), bytearray(400), "t")
        nm = hs_nav.NavMap(g, hs_nav.Model(2, path=os.devnull))
        self.assertIsNone(nm.node_at(168.0, 231.0))
        self.assertIsNotNone(nm.node_at(168.0, cm.feet_y(231.0, 24.0)))


if __name__ == "__main__":
    unittest.main()
