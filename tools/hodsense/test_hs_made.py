"""Offline test of hs_made.py: py -3 -I tools/hodsense/test_hs_made.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hs_made as hm  # noqa: E402
import hs_run  # noqa: E402

W = {"model": "opus 5.5", "effort": "medium", "date": "2026-12-20", "what": "written"}
X = {"model": "sonnet 5.5", "effort": "high", "date": "2026-12-21", "what": "fix: waits"}


def section(kit, *res):
    k = dict(kit, title="a (b)", _path="C:/x/kit_one.json")
    cases = [({"id": "A%d" % i, "title": "t"}, r, ["e"]) for i, r in enumerate(res)]
    return hs_run.results_section(k, cases, 0, 60, "info")[1]


class Made(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(hm.errors({}), [])
        self.assertEqual(hm.errors({"made_by": [W, X]}), [])
        for bad in ([], {}, "opus", [1], [dict(W, model="Opus 5.5")], [dict(W, model=5)], [dict(W, effort="hi")],
                    [dict(W, date="20.12.")], [dict(W, what=" ")], [dict(W, who="me")], [{}]):
            self.assertTrue(hm.errors({"made_by": bad}), bad)

    def test_check_uses_it(self):
        base = {"kit": "k", "title": "t", "launches": []}
        self.assertFalse([e for e in hs_run.validate(dict(base, made_by=[W])) if "made_by" in e])
        self.assertTrue([e for e in hs_run.validate(dict(base, made_by=[dict(W, effort="?")])) if "made_by" in e])
        self.assertIn("made_by", hm.warning(base))
        self.assertIsNone(hm.warning({"made_by": [W]}))

    def test_results_line(self):
        self.assertIn("Made by: opus 5.5 medium (2026-12-20); last changed by: sonnet 5.5 high (2026-12-21)",
                      section({"made_by": [W, X]}, "PASS"))
        self.assertIn("Made by: opus 5.5 medium (2026-12-20)", section({"made_by": [W]}, "PASS"))
        self.assertIn(hm.NOT_SAID, section({}, "PASS"))

    def test_stats(self):
        ln = hm.cause_line("C:/x/kit_one.json", "r1", "A0", "unknown", "opus 5.5 medium", None, "look\nagain")
        ln2 = hm.cause_line("kit_one.json", "r1", "A0", "kit", "opus 5.5 max", "opus 5.5 medium", "too fast")
        self.assertNotIn("\n", ln)
        t = "\n".join(["## old - hodsense run: x (o.json)", "| A | **FAIL** | e |"]
                      + section({"made_by": [W, X]}, "PASS", "FAIL", "FAIL") + section({"made_by": [X]}, "PASS")
                      + section({}, "FAIL") + ["## d - FAIL cause: kit_one.json", "", ln, "## e", ln2])
        st = hm.stats(t)
        self.assertEqual(st["runs"], {"opus 5.5 medium": [1, 1], "sonnet 5.5 high": [1, 0], "not recorded": [1, 1]})
        self.assertEqual((dict(st["fault"]), dict(st["found"]), dict(st["fixed"])),
                         ({"kit": 1}, {"opus 5.5 max": 1}, {"opus 5.5 medium": 1}))
        for bad in (("me", None), ("opus 5.5", None), ("opus 5.5 max", "someone")):
            self.assertRaises(ValueError, hm.cause_line, "k.json", "r", "A", "kit", bad[0], bad[1], "n")
        self.assertRaises(ValueError, hm.cause_line, "k.json", "r", "A", "pc", "opus 5.5 max", None, "n")

    def test_cause_command_appends(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.md")
            with open(p, "wb") as f:
                f.write(b"# R\r\n\r\nold\r\n")
            hm.main(["cause", "k.json", "--run", "r1", "--case", "A", "--fault", "tool", "--found", "opus 5.5 max",
                     "--note", "n", "--results", p])
            b = open(p, "rb").read()
            self.assertTrue(b.startswith(b"# R\r\n\r\nold\r\n"))
            self.assertEqual(b.count(b"\n"), b.count(b"\r\n"))
            self.assertEqual(hm.stats(b.decode())["fault"]["tool"], 1)


if __name__ == "__main__":
    unittest.main()
