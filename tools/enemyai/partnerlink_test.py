"""enemyclone.PARTNER_LINK (hodai_engine.cpp partner_link: R. Hunchback clones in Igor mode find The Creature's clones):
the defines only its base gets, and, from this PC's DLC modules (skipped without them), the facts the engine relies on:
the Hunchback's state 7 lookup (the name "DLL_FCfranc", the point y + 24, its fields), The Creature's name address and
think signature in the stock image, and the same in a clone of it (renamed, moved to a clone slot), and not in a clone
of another base.

  python tools/enemyai/partnerlink_test.py
"""
import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import customenemies, enemyclone, enemymodule, library  # noqa: E402


def code_sig(img, at, n):   # (hodai_engine.cpp code_sig: FNV-1a over the words, each lis/addis immediate masked)
    h = 0xCBF29CE484222325
    for i in range(n):
        w = struct.unpack_from(">I", img, at + 4 * i)[0]
        if (w >> 26) == 15:
            w &= 0xFFFF0000
        for b in (24, 16, 8, 0):
            h = ((h ^ ((w >> b) & 0xFF)) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def clone_slot(s):   # (hodai_engine.cpp clone_slot)
    return not (s & 0xFFFFF) and (0x86000000 <= s <= 0x87F00000 or 0x89F00000 <= s <= 0x8BE00000)


def d_form(op, rd, ra, imm):
    return (op << 26) | (rd << 21) | (ra << 16) | (imm & 0xFFFF)


def stock(base):
    """(dll path, image base, flat image) of a DLC base on this PC, or None."""
    try:
        _, dlc = customenemies.base_record(base, customenemies.package_folders(library.CONTENT))
    except customenemies.CustomEnemyError:
        return None
    dll = os.path.join(dlc, "dll", "enemy", base + ".dll")
    if not os.path.exists(dll):
        return None
    with open(dll, "rb") as f:
        ib = enemyclone.image_base(f.read())
    return dll, ib, enemyclone.unpack(dll)


def clone_img(base, dll, slot, name="DLL_QZ7XK"):
    xex = customenemies.clone_image(base, name, slot, dll, base)
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "c.dll")
        with open(p, "wb") as f:
            f.write(xex)
        return enemyclone.unpack(p)


class Defines(unittest.TestCase):
    def test_only_the_hunchback(self):
        for base in sorted(enemyclone.THINK):
            out = enemymodule.own_function_defines(base, 0, 0, None, None, has=lambda a: True)
            self.assertEqual("-DHODAI_PARTNER=" in out, base == "DLL_FCnomi", base)
        out = enemymodule.own_function_defines("DLL_FCnomi", 0x88880000, 0x86100000, None, None, has=lambda a: True)
        for d in ("-DHODAI_PARTNER=0 ", "-DHODAI_PARTNER_IMAGE=0x88A00000u", "-DHODAI_PARTNER_NAME=0x88A01D88u",
                  "-DHODAI_PARTNER_THINK=0x88A11B60u", "-DHODAI_PARTNER_N=38 ", "-DHODAI_PARTNER_SIG=0x2F2D7871F0800573ull"):
            self.assertIn(d, out + " ")

    def test_table(self):
        for base, (kind, partner, image, name, think, n, sig) in enemyclone.PARTNER_LINK.items():
            self.assertIn(base, enemyclone.THINK)
            self.assertEqual(enemyclone.THINK[partner], think)   # (the partner's think, as the clone engine knows it)
            self.assertTrue(image <= name < image + 0x10000 and image < think < image + 0x80000)
            self.assertFalse(image & 0xFFFF)


class Images(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nomi, cls.franc, cls.zombi = stock("DLL_FCnomi"), stock("DLL_FCfranc"), stock("DLL_FCzombi")
        if not (cls.nomi and cls.franc and cls.zombi):
            raise unittest.SkipTest("no DLC modules on this PC")

    def test_hunchback_lookup(self):
        _, ib, img = self.nomi
        self.assertEqual(ib, 0x88880000)
        at = lambda a: a - ib
        self.assertEqual(img[at(0x88881DE4):at(0x88881DE4) + 12], b"DLL_FCfranc\0")   # (the name it asks for)
        self.assertEqual(struct.unpack_from(">f", img, at(0x88881D04))[0], 24.0)       # (the point's y + 24)
        words = [struct.unpack_from(">I", img, at(0x88892C98) + 4 * i)[0] for i in range((0x88892DF0 - 0x88892C98) // 4)]
        want = [d_form(14, 28, 11, 7388),     # addi r28,r11,7388
                d_form(48, 0, 28, 40),        # lfs f0,40(r28)  (24.0)
                d_form(32, 11, 31, 17524),    # lwz r11,17524(r31)  (findNamedAt)
                d_form(32, 5, 31, 17404),     # lwz r5,17404(r31)  (itself left out)
                d_form(14, 6, 31, 17692),     # addi r6,r31,17692  (the handle it writes)
                d_form(14, 3, 10, 7652),      # addi r3,r10,7652  ("DLL_FCfranc")
                d_form(32, 4, 31, 17692),     # lwz r4,17692(r31)
                d_form(38, 30, 31, 17616)]    # stb r30,17616(r31)  (the latch)
        pos = 0
        for w in want:   # (in this order in sub_88892C98)
            self.assertIn(w, words[pos:], hex(w))
            pos = words.index(w, pos) + 1

    def test_state_7_runs_the_lookup(self):
        _, ib, img = self.nomi
        # sub_88892A50: cmpwi cr6,r11,7 / beq cr6,0x88892c74 (-> bl 0x88892c98)
        a = 0x88892B70 - ib
        self.assertEqual(struct.unpack_from(">I", img, a)[0], (11 << 26) | (6 << 23) | (11 << 16) | 7)
        self.assertEqual(struct.unpack_from(">I", img, 0x88892B64 - ib)[0], d_form(32, 11, 31, 17600))   # (its state)
        w = struct.unpack_from(">I", img, 0x88892C78 - ib)[0]   # (mr r3,r31; bl 0x88892c98)
        self.assertEqual(w & 0xFC000003, 18 << 26 | 1)
        self.assertEqual((0x88892C78 + ((w & 0x03FFFFFC) ^ 0x02000000) - 0x02000000) & 0xFFFFFFFF, 0x88892C98)

    def test_creature_stock(self):
        kind, partner, image, name, think, n, sig = enemyclone.PARTNER_LINK["DLL_FCnomi"]
        _, ib, img = self.franc
        self.assertEqual((partner, ib), ("DLL_FCfranc", image))
        self.assertEqual(img[name - ib:name - ib + 12], b"DLL_FCfranc\0")
        self.assertEqual(code_sig(img, think - ib, n), sig)

    def test_creature_clone(self):
        kind, partner, image, name, think, n, sig = enemyclone.PARTNER_LINK["DLL_FCnomi"]
        dll = self.franc[0]
        for slot in (0x86000000, 0x8A300000):
            self.assertTrue(clone_slot(slot))
            img = clone_img("DLL_FCfranc", dll, slot)
            self.assertEqual(img[name - image:name - image + 10], b"DLL_QZ7XK\0")   # (renamed in place)
            self.assertEqual(code_sig(img, think - image, n), sig, hex(slot))
            self.assertNotIn(b"DLL_FCfranc\0", img)   # (so the stock name never finds it)

    def test_other_clone_not_taken(self):
        kind, partner, image, name, think, n, sig = enemyclone.PARTNER_LINK["DLL_FCnomi"]
        for base, got in (("DLL_FCzombi", self.zombi), ("DLL_FCnomi", self.nomi)):
            img = clone_img(base, got[0], 0x86000000)
            ok = think - image + 4 * n <= len(img) and code_sig(img, think - image, n) == sig
            self.assertFalse(ok, base)

    def test_stock_image_not_a_slot(self):
        self.assertFalse(clone_slot(enemyclone.PARTNER_LINK["DLL_FCnomi"][2]))   # (the stock one keeps its own lookup)


if __name__ == "__main__":
    unittest.main()
