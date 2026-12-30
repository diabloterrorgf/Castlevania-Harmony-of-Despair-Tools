"""bodyrows: the fades, their stand-in rows and the linked colors of a palette file (no game files needed)."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import bodyrows  # noqa: E402


def at(r, c):
    return 0x20 + (r * 16 + c) * 4


def plain():
    rng, col = random.Random(5), bytearray(0x20 + 4096 * 4)
    for i in range(4096):
        col[0x20 + i * 4:0x23 + i * 4] = bytes(rng.randrange(32) for _ in range(3))
    return col


def fade(col, b, first, n, target):
    for i in range(1, n + 1):
        for c in range(1, 16):
            for k in range(3):
                col[at(first + i - 1, c) + k] = (col[at(b, c) + k] * (n - i) + target[c * 3 + k] * i) // n


class BodyRows(unittest.TestCase):
    def test_nothing(self):
        self.assertEqual(bodyrows.fades(plain()), [])
        self.assertEqual(bodyrows.linked(plain(), 12), [])
        self.assertEqual(bodyrows.fades(bytearray(0x20 + 4096 * 4)), [])   # (unused rows are no fade)

    def test_cover(self):
        col, rng = plain(), random.Random(9)
        target = [rng.randrange(32) for _ in range(48)]
        fade(col, 0, 20, 20, target)
        fade(col, 96, 116, 20, target)
        for k in range(8):
            col[at(12 + k, 4):at(12 + k, 4) + 3] = col[at(k, 4):at(k, 4) + 3]
        found = bodyrows.fades(col)
        self.assertEqual(found, [(0, 20, 20)])
        self.assertEqual(bodyrows.stand_ins(col, found), [(96, 116, 20)])
        self.assertEqual(bodyrows.linked(col, 12), [4])
        new = bytearray(col)
        for c in range(1, 16):
            new[at(3, c):at(3, c) + 3] = bytes((c, 31 - c, 7))
        before = bytearray(new)
        bodyrows.cover(new, bytes(col), 3, {0, 12})
        self.assertEqual(new[at(96, 0):at(97, 0)], before[at(3, 0):at(4, 0)])
        self.assertEqual(new[at(15, 4):at(15, 4) + 3], before[at(3, 4):at(3, 4) + 3])   # (12 + color 3)
        changed = {r for r in range(256) if new[at(r, 0):at(r, 0) + 64] != before[at(r, 0):at(r, 0) + 64]}
        self.assertEqual(changed, {15, 96} | set(range(20, 39)) | set(range(116, 135)))   # (not the fades' last rows)
        self.assertEqual(new[at(20, 1) + 2], (2 * (7 * 19 + col[at(39, 1) + 2]) + 20) // 40)


if __name__ == "__main__":
    unittest.main()
