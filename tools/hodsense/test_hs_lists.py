"""The game's own lists are read at the size the game gives them, with no count or id cap (GTC 18, 2026-12-16: mod
characters have ids from 0x120 on OpenHoD, and a cap of 64 made every fast start fail with "the game's character list
can't be read yet"). Synthetic memory, no game.

    py -3 -I tools/hodsense/test_hs_lists.py
"""
import os
import struct
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import dev_unlock_lib as du   # noqa: E402
import hodsense as hs         # noqa: E402
import hs_menu                # noqa: E402
import hs_spawners            # noqa: E402

BLOCK = 0x41000000


class Image:
    """Guest memory as {page: bytearray}; a page never written is unreadable."""

    def __init__(self):
        self.pages = {}

    def put(self, a, data):
        for i, v in enumerate(data):
            self.pages.setdefault((a + i) >> 12, bytearray(4096))[(a + i) & 4095] = v

    def u32(self, a, *v):
        self.put(a, struct.pack(">%dI" % len(v), *v))

    def read(self, a, n):
        out = bytearray()
        while n > 0:
            p = self.pages.get(a >> 12)
            if p is None:
                return None
            k = min(n, 4096 - (a & 4095))
            out += p[a & 4095:(a & 4095) + k]
            a, n = a + k, n - k
        return bytes(out)


def characters(ids):
    m = Image()
    m.u32(du.CHARACTER_TABLE, BLOCK)
    b = BLOCK + 0x100
    m.u32(BLOCK + 4, b, b + 808 * len(ids))
    for i, cid in enumerate(ids):
        m.put(b + 808 * i, struct.pack(">I", cid).ljust(808, b"\x01"))
    return m


def stages(n):
    m = Image()
    m.u32(du.STAGE_MANAGER, BLOCK)
    b = BLOCK + 0x1000
    m.u32(BLOCK + 0xCC, b, b + 4 * n)
    for i in range(n):
        e = BLOCK + 0x10000 + 0x40 * i
        m.u32(b + 4 * i, e)
        m.u32(e, i + 1)
        m.u32(e + 0x10, e + 0x20)
        m.put(e + 0x20, b"stage%02d_00\0" % i)
    return m


class Lists(unittest.TestCase):
    def setUp(self):
        self.keep = {k: getattr(du, k) for k in ("open_process", "find_pid", "read_guest", "write_guest")}
        self.wrote = []

    def tearDown(self):
        for k, v in self.keep.items():
            setattr(du, k, v)

    def game(self, m):
        du.find_pid = lambda name=None: 1
        du.open_process = lambda pid: (types.SimpleNamespace(CloseHandle=lambda h: None), 0)
        du.read_guest = lambda k, h, a, n: m.read(a, n) or bytes(n)   # (dump_guest: unreadable reads as zeros)
        du.write_guest = lambda a, d: self.wrote.append((a, bytes(d)))
        return hs.Mem(m)

    def test_characters(self):
        for ids in (list(range(1, 12)), list(range(1, 12)) + [0x120 + i for i in range(20)],
                    list(range(1, 12)) + [0x120 + i for i in range(300)]):
            mem = self.game(characters(ids))
            self.assertEqual(du.character_ids(), ids)
            self.assertEqual([c for _, c in hs_menu.char_rows(mem)], ids)
            self.wrote.clear()
            du.set_character(1)
            self.assertEqual(self.wrote, [(du.CHARACTER, b"\x01\x02"), (du.PLAYER_CHARACTER, b"\x02")])

    def test_characters_not_built(self):
        mem = self.game(characters([]))
        self.assertIsNone(du.character_ids())
        self.assertEqual(hs_menu.char_rows(mem), [])
        for ids in ([1, 2, 0, 4], [1, 2, 2]):   # (a record not filled in yet; the same one twice)
            mem = self.game(characters(ids))
            self.assertIsNone(du.character_ids())
            self.assertEqual(hs_menu.char_rows(mem), [])
        self.game(Image())
        self.assertIsNone(du.character_ids())
        m = characters([1, 2])
        m.u32(BLOCK + 8, 0xFFFE0000 - (0xFFFE0000 - BLOCK - 0x100) % 808)   # (an end far past the memory there is)
        mem = self.game(m)
        self.assertIsNone(du.character_ids())
        self.assertEqual(hs_menu.char_rows(mem), [])

    def test_character_past_a_byte(self):
        self.game(characters([0x120 + i for i in range(260)] + [2]))
        with self.assertRaises(du.CharacterMissing):
            du.set_character(1)
        self.assertEqual(self.wrote, [])

    def test_stages(self):
        for n in (30, 200, 700):
            mem = self.game(stages(n))
            self.assertEqual(len(du.stage_list()), n)
            self.assertEqual(du.stage_list()[-1], (n, "stage%02d_00" % (n - 1)))
            self.assertEqual(len(hs_menu.stage_rows(mem)), n)
        self.game(Image())
        self.assertEqual(du.stage_list(), [])
        self.game(stages(300))
        self.assertEqual(du.select_stage(chapter=200), (199, 200))
        with self.assertRaises(SystemExit):
            du.select_stage(chapter=300)   # (the list position is one byte of the lobby)

    def test_spawners(self):
        m = Image()
        m.u32(BLOCK, BLOCK + 0x1000, BLOCK + 0x1000 + 4 * 900)
        m.u32(BLOCK + 0x1000, *range(1, 901))
        self.assertEqual(hs_spawners._ptrs(hs.Mem(m), BLOCK), list(range(1, 901)))
        m.u32(BLOCK + 4, 0xFFFE0000)
        self.assertEqual(hs_spawners._ptrs(hs.Mem(m), BLOCK), [])


if __name__ == "__main__":
    unittest.main()
