"""The stand-in router (stand_in_router.py): its answers byte by byte.

  py -3 -I tools/recompfork/test_stand_in_router.py"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stand_in_router as S  # noqa: E402

NONCE = bytes(range(12))


def pcp(inside=47661, want=47661, lease=3600):
    return struct.pack(">BBHI", 2, 1, 0, lease) + bytes(10) + b"\xff\xff\x7f\0\0\1" + NONCE + struct.pack(">B3xHH", 17, inside, want) + bytes(16)


class Tests(unittest.TestCase):
    def setUp(self):
        self.t, self.rows = 100.0, []
        self.r = S.Router(lambda: self.t, self.rows.append)

    def opened(self):
        return next((x["open"] for x in reversed(self.rows) if "open" in x), {})

    def test_pcp(self):
        self.r.orders({"shift": 5, "lease": 60})
        a = self.r.answer(pcp())
        self.assertEqual((len(a), a[0], a[1], a[3]), (60, 2, 0x81, 0))
        self.assertEqual(struct.unpack(">II", a[4:12]), (60, 5000))
        self.assertEqual((a[24:36], struct.unpack(">HH", a[40:44]), a[-4:]), (NONCE, (47661, 47666), bytes((203, 0, 113, 7))))
        self.assertEqual(self.opened(), {"47661": 47666})
        self.r.answer(pcp(want=0, lease=0))
        self.assertEqual(self.opened(), {})

    def test_shift_once(self):
        self.r.orders({"shift": 5})
        self.r.answer(pcp())
        for restarts in (0, 0, 1):   # (asked again, also after a restart: the same port)
            self.r.orders({"restarts": restarts})
            self.r.answer(pcp(want=47666))
            self.assertEqual(self.opened(), {"47661": 47666})
        self.r.orders({"shift": 7})
        self.r.answer(pcp(want=47666))
        self.assertEqual(self.opened(), {"47661": 47673})
        self.r.orders({"shift": 0})
        self.r.answer(pcp(want=47673))
        self.assertEqual(self.opened(), {"47661": 47673})
        self.r.orders({"shift": 5})   # (a new game: from its own port)
        self.r.answer(pcp())
        self.assertEqual(self.opened(), {"47661": 47666})

    def test_natpmp(self):
        self.assertEqual(self.r.answer(b"\0\0"), struct.pack(">BBHI4B", 0, 128, 0, 5000, 203, 0, 113, 7))
        self.assertEqual(self.r.answer(struct.pack(">BBHHHI", 0, 1, 0, 47661, 47661, 99)), struct.pack(">BBHIHHI", 0, 129, 0, 5000, 47661, 47661, 99))
        self.assertEqual(self.opened(), {"47661": 47661})
        self.t += 100   # (the lease ends)
        self.r.answer(b"\0\0")
        self.assertEqual(self.opened(), {})

    def test_orders(self):
        self.r.answer(pcp())
        self.r.orders({"restarts": 1})
        self.assertEqual((self.opened(), struct.unpack(">I", self.r.answer(b"\0\0")[4:8])[0]), ({}, 0))
        self.r.orders({"ways": "pcp"})
        self.assertEqual(self.r.answer(b"\0\0")[:4], b"\2\x80\0\1")
        self.r.orders({"ways": "natpmp"})
        self.assertEqual(self.r.answer(pcp())[:4], b"\0\x81\0\1")
        self.r.orders({"ways": "pcp,natpmp", "result": 2})
        self.assertEqual((self.r.answer(pcp())[3], self.opened()), (2, {}))
        self.r.orders({"silent": "true"})
        self.assertIsNone(self.r.answer(b"\0\0"))
        for bad in ({"x": 1}, {"outside": "here"}, {"ways": "upnp"}):
            self.assertRaises(ValueError, self.r.orders, bad)

    def test_never_all_ports(self):
        self.r.answer(pcp())
        self.r.answer(pcp(inside=0, lease=0))
        self.assertEqual(self.rows[-1]["error"], "all ports")
        self.assertEqual(list(self.r.open), [47661])

    def test_rubbish(self):
        for q in (b"", b"\0", b"\2\1", pcp()[:59], b"\0\1\0\0", b"\0\x80", b"\2\x81" + bytes(58)):
            self.assertIsNone(self.r.answer(q), q)


if __name__ == "__main__":
    unittest.main()
