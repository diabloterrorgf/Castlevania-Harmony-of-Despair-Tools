"""Offline test of hs_private.py and the writers that use it: py -3 -I tools/hodsense/test_hs_private.py
(made-up accounts, put together here so that no whole id stands in this file)"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hs_made  # noqa: E402
import hs_private as hp  # noqa: E402
import hs_run  # noqa: E402

A, B = 1234567890, 987654321   # (account numbers)
DEC_A, DEC_B = str(hp.USER + A), str(hp.USER + B)
HEX_A = "%016x" % (hp.USER + A)
LOB = hp.LOBBY + 1122334455


def encode_code(n):
    """The older Mod Loader's room code of a 64-bit number."""
    s = "".join("0123456789ABCDEFGHJKMNPQRSTVWXYZ"[(n >> (5 * i)) & 31] for i in reversed(range(13)))
    return "%s-%s-%s" % (s[:5], s[5:9], s[9:])


CODE = encode_code(LOB)
WORDS = ["Zorblax", "Zorblax Prime", "\u30be\u30fcQ"]


class Mask(unittest.TestCase):
    def m(self, s, words=()):
        return hp.Masker(words).text(s)

    def test_every_form_of_an_account_is_one_number(self):
        self.assertEqual(len(DEC_A), 17)
        for f in (DEC_A, HEX_A, HEX_A.upper(), "0x" + HEX_A, HEX_A[1:], "[U:1:%d]" % A, "U:1:%d" % A,
                  "STEAM_0:%d:%d" % (A % 2, A // 2)):
            self.assertEqual(self.m("b steam:%s, peer '%s'; %s." % (DEC_B, f, DEC_B)),
                             "b steam:<steam id 1>, peer '<steam id 2>'; <steam id 1>.", f)
        self.assertEqual(self.m("x\\n" + HEX_A), "x\\n<steam id 1>")   # (inside a repr)

    def test_lobbies(self):
        for f in (str(LOB), "%016x" % LOB, "%016X" % LOB, "[L:1:%d]" % (LOB - hp.LOBBY)):
            self.assertEqual(self.m("'lobby': '%s' of %s, %d" % (f, DEC_A, LOB)),
                             "'lobby': '<steam lobby 1>' of <steam id 1>, <steam lobby 1>")
        self.assertEqual(self.m("hodparty:%016X" % LOB), "hodparty:<steam lobby 1>")

    def test_room_codes(self):
        plain = CODE.replace("-", "")
        for f in (CODE, CODE.lower(), plain, CODE.replace("-", " "), CODE.replace("-", "_"), CODE.replace("-", "."),
                  CODE.replace("0", "O").replace("1", "I"), CODE.replace("1", "l")):
            self.assertEqual(self.m("lobby %d, code '%s'." % (LOB, f)), "lobby <steam lobby 1>, code '<steam lobby 1>'.", f)
        self.assertEqual(self.m("%s %s x\\n%s" % (encode_code(LOB + 1), CODE, CODE)),
                         "<steam lobby 1> <steam lobby 2> x\\n<steam lobby 2>")
        for n in (hp.LOBBY, hp.LOBBY + 0xffffffff):   # (the whole range)
            self.assertEqual(self.m(encode_code(n)), "<steam lobby 1>")
        for s in ("A" + plain, plain + "7", plain[:6] + "4" + plain[7:], encode_code(1 << 40), "ABCDE-FGHJ-KMNP"):
            self.assertEqual(self.m(s), s)

    def test_cut_ids(self):
        self.assertEqual(self.m("%s %s %s... %s" % (DEC_B, DEC_A, DEC_A[:13], HEX_A[:12])),
                         "<steam id 1> <steam id 2> <steam id 2>... <steam id 2>")
        self.assertEqual(self.m(DEC_A[:14]), "<steam id 1>")

    def test_names(self):
        self.assertEqual(self.m("zorblax prime, ZORBLAX and \u30be\u30fcq", WORDS),
                         "<steam name 1>, <steam name 2> and <steam name 3>")
        for esc in (json.dumps(WORDS[2]), ascii(WORDS[2]), json.dumps(json.dumps(WORDS[2]))):
            self.assertNotIn("Q", self.m(esc, WORDS), esc)
        self.assertEqual(self.m(DEC_A + " steam", ["steam"]), "<steam id 1> <steam name 1>")   # (marks stay whole)

    def test_later_text_goes_on_counting(self):
        t = self.m(DEC_A + " Zorblax", WORDS)
        self.assertEqual(self.m(t, WORDS), t)
        self.assertEqual(self.m(t + " " + DEC_B), t + " <steam id 2>")
        k = hp.Masker([])
        self.assertEqual([k.text(DEC_A), k.text(DEC_B), k.text(DEC_A)],
                         ["<steam id 1>", "<steam id 2>", "<steam id 1>"])

    def test_ordinary_text_unchanged(self):
        for s in ("frame 7656119, item 288, 1766412345.678, 12345678901234567, 9" + DEC_A, "1" * 16, "0110000100000000",
                  "110000100000001", "01100001-0110-4000-8000-011000012345", "6f1e2d3c-1100-4b5a-9c8d-1100001abcde",
                  "0009a1b2c3d4e5f6", "FE" + "1100001234567890"[:14], "0x829345A0", "cd9c34a6", "menu:1:5 u:1:2", "a|b\r\nc",
                  "d41d8cd98f00b2040110000112345678"):
            self.assertEqual(self.m(s, WORDS), s)

    def test_words_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(hp.private_words(os.path.join(d, "none.txt")), [])
            self.assertEqual(hp.private_words(hp.words_file(d)), [])
            tree = os.path.join(d, "tree")
            for p in ("publish", "tree"):
                os.mkdir(os.path.join(d, p))
            with open(os.path.join(d, "publish", "private_words.txt"), "w", encoding="utf-8-sig") as f:
                f.write("Zorblax\n# note\n\n")
            with open(os.path.join(tree, ".git"), "w") as f:
                f.write("gitdir: %s/.git/worktrees/tree\n" % d.replace("\\", "/"))
            self.assertEqual(hp.private_words(hp.words_file(d)), ["Zorblax"])
            self.assertEqual(hp.private_words(hp.words_file(tree)), ["Zorblax"])   # (a worktree uses the main checkout's)


class Writers(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.res, self.idx = os.path.join(t.name, "r.md"), os.path.join(t.name, "i.md")
        self.words(WORDS)

    def words(self, ws):
        p = mock.patch.object(hp, "private_words", lambda path=None: ws)
        p.start()
        self.addCleanup(p.stop)

    def clean(self, t):
        for x in (DEC_A, DEC_B, HEX_A, DEC_A[:9], "zorblax"):
            self.assertNotIn(x, t.lower())

    def test_record(self):
        old = "| ID | Release | Feature | Status | Evidence | Still not covered |\r\n|---|---|---|---|---|---|\r\n"
        with open(self.idx, "wb") as f:
            f.write((old + "| C-x-1 | 1 | Joins | owed | - | - |\r\n").encode())
        with open(self.res, "wb") as f:
            f.write(b"# R\r\n")
        kit = {"title": "Zorblax joins", "_path": "k.json", "status_rows": {"C-x-1": ["A1", "Zorblax"]}}
        cut = "x" * (900 - 8)   # (the evidence's cut falls inside the id)
        ev = [["member %s, peer %s" % (DEC_A, DEC_B)], [cut + DEC_B], ["peer %s of Zorblax" % HEX_A]]
        out = []
        hs_run.record(kit, [({"id": "A%d" % i, "title": "t"}, "PASS", e) for i, e in enumerate(ev)], 0, 60,
                      "copy " + DEC_B, self.res, self.idx, out.append)
        t = open(self.res, "rb").read().decode()
        self.clean(t + "".join(out))
        self.assertEqual(t.count("\n"), t.count("\r\n"))
        self.assertIn("copy <steam id 1>", t)
        self.assertIn("member <steam id 2>, peer <steam id 1>", t)
        self.assertIn("peer <steam id 2> of <steam name 1>", t)
        i = open(self.idx, "rb").read().decode()
        self.clean(i)
        self.assertTrue(i.startswith(old))
        self.assertIn("<steam name 1> not run |", i)

    def test_cause(self):
        open(self.res, "wb").close()
        with mock.patch("builtins.print"):
            hs_made.main(["cause", "k.json", "--run", "r1", "--case", "A", "--fault", "game", "--found", "opus 5.5 max",
                          "--note", "%s left, %s and Zorblax stayed" % (DEC_A, DEC_B), "--results", self.res])
        t = open(self.res, encoding="utf-8").read()
        self.assertIn("<steam id 1> left, <steam id 2> and <steam name 1> stayed", t)
        self.assertEqual(hs_made.stats(t)["fault"]["game"], 1)

    def test_without_the_words_file(self):
        self.words([])
        open(self.res, "wb").close()
        out = []
        hs_run.record({"title": "t", "_path": "k.json"}, [({"id": "A"}, "PASS", [DEC_A + " Zorblax"])], 0, 60, "i",
                      self.res, None, out.append)
        self.assertIn("<steam id 1> Zorblax", open(self.res, encoding="utf-8").read())
        self.assertIn("private_words.txt", out[0])


if __name__ == "__main__":
    unittest.main()
