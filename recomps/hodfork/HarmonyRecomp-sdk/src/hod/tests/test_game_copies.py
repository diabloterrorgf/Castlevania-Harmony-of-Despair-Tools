"""scripts/game_copies.py: the game's lines go out of a tree and come back the same. Made-up code, no game files.
  python src/hod/tests/test_game_copies.py"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import game_copies as gc  # noqa: E402


def body(seed, n):
    out = ["\tREX_FUNC_PROLOGUE();"]
    for i in range(n):
        out += [f"\t// addi r{i % 12},r{(i + seed) % 12},{seed + i}", f"\tctx.r{i % 12}.s64 = ctx.r{(i + seed) % 12}.s64 + {seed + i};"]
    return out + ["\t// blr ", "\treturn;"]


def function(name, lines):
    return "\n".join([f"DEFINE_REX_FUNC({name}) {{"] + lines + ["}", "", ""])


A, B, C, SAME = body(100, 40), body(500, 30), body(900, 25), body(7, 20)


class Copies(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.top, self.tree, self.gen = Path(d.name), Path(d.name) / "tree", Path(d.name) / "generated"
        self.write(self.gen / "default" / "x_recomp.0.cpp", '#include "x.h"\n\n' + function("sub_82000000", A) + function("sub_82000100", B))
        self.write(self.gen / "dllone" / "x_recomp.0.cpp", function("sub_83000000", SAME))
        self.write(self.gen / "dll_dlc" / "x_recomp.0.cpp", function("sub_84000000", SAME) + function("sub_84000100", C))
        self.files = {
            "src/hod/port.inc": "// ours\n" + "\n".join(A[:31] + ["\tctx.r1.s64 = Ours(base);  // openhod: ours"] + A[33:]) + "\n",
            "src/hod/two.cpp": "void F() {\n" + "\n".join(B) + "\n}\nvoid G() {\n" + "\n".join(C) + "\n}\n",
            "src/hod/one.cpp": "// dllone\n" + "\n".join(SAME) + "\n",
            "src/hod/like.cpp": "void L() {\n  // game-like: default sub_82000100 {\n" + "\n".join(
                "  " + x.strip().replace("ctx.r", "Reg(") for x in B) + "\n  // } game-like\n}\n",
            "src/hod/ours.cpp": "int main() {\n  return 0;\n}\n",
        }
        for n, t in self.files.items():
            self.write(self.tree / n, t)

    @staticmethod
    def write(path, text, crlf=False):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode())

    def now(self):
        return {n: (self.tree / n).read_bytes().decode() for n in self.files}

    def test_out_and_back(self):
        self.assertTrue(gc.left(self.tree))
        taken = gc.strip(self.tree, self.gen)
        self.assertEqual(sorted(taken), ["src/hod/like.cpp", "src/hod/one.cpp", "src/hod/port.inc", "src/hod/two.cpp"])
        out = self.now()
        self.assertEqual(gc.left(self.tree, 1), [])
        self.assertIn("Ours(base)", out["src/hod/port.inc"])
        self.assertNotIn("addi", "".join(out.values()))
        self.assertNotIn("Reg(", "".join(out.values()))
        self.assertIn("//@game-like ", out["src/hod/like.cpp"])
        self.assertIn("//@game default sub_82000000 1 31\n", out["src/hod/port.inc"])
        self.assertEqual(out["src/hod/ours.cpp"], self.files["src/hod/ours.cpp"])
        self.assertEqual(gc.fill(self.tree, self.gen), (4, []))
        self.assertEqual(self.now(), self.files)
        self.assertEqual(gc.fill(self.tree, self.gen), (0, []))   # (nothing left to do)

    def test_whole_files(self):
        """Files of the list are locked whole, also Python ones and those of other endings; without the game nothing is written."""
        more = {"src/hod/gen_x.py": '"""ours"""\nQUOTED = %r\n' % A[2], "src/hod/words.inc": "constexpr int kWord[] = {0x3860001A};\n",
                "src/hod/no_end.txt": "ours, and no line end"}
        for n, t in more.items():
            self.write(self.tree / n, t)
        self.write(self.tree / gc.LOCKED, "# comment\n\n" + "".join("%s default sub_82000000   why\n" % n for n in more))
        taken = gc.strip(self.tree, self.gen)
        self.assertLessEqual(set(more), set(taken))
        out = {n: (self.tree / n).read_text() for n in more}
        for n, t in out.items():
            self.assertNotIn("ours", t, n)
            self.assertNotIn("3860001A", t)
            self.assertNotIn("addi", t)
        self.assertTrue(all(x.startswith("#") for x in out["src/hod/gen_x.py"].splitlines()))
        with self.assertRaises(SystemExit):   # (never twice)
            gc.strip(self.tree, self.gen)
        p = self.gen / "default" / "x_recomp.0.cpp"
        real = p.read_text()
        p.write_text(real.replace("s64 + 120;", "s64 + 121;"))
        with self.assertRaises(SystemExit):
            gc.fill(self.tree, self.gen)
        self.assertEqual({n: (self.tree / n).read_text() for n in more}, out)
        p.write_text(real)
        self.assertEqual(gc.fill(self.tree, self.gen), (7, []))
        self.assertEqual({n: (self.tree / n).read_bytes().decode() for n in more}, more)
        self.assertEqual(self.now(), self.files)
        self.write(self.tree / gc.LOCKED, "src/hod/gone.h default sub_82000000\n")
        with self.assertRaises(SystemExit):
            gc.stripped_files(self.tree)

    def test_quoted_lines(self):
        """A comment of our edits that quotes the line replaced names it instead."""
        old = A[32].strip()
        text = "// ours\n" + "\n".join(A[:32] + ["\tctx.r1.s64 = Ours();  // openhod: wide: " + old] + A[33:40] +
                                       ["\tctx.r2.s64 = Ours();  // openhod: lit not a line of the game"] + A[41:]) + "\n"
        self.write(self.tree / "src/hod/port.inc", text)
        gc.strip(self.tree, self.gen)
        out = self.now()["src/hod/port.inc"]
        self.assertNotIn(old, out)
        self.assertIn("Ours();  // openhod: wide: //@game-line default sub_82000000 33\n", out)
        self.assertIn("// openhod: lit not a line of the game\n", out)
        self.assertEqual(gc.fill(self.tree, self.gen), (4, []))
        self.assertEqual(self.now()["src/hod/port.inc"], text)

    def test_windows_line_ends(self):
        """git on Windows gives the marks Windows line ends: the files come back with them, and the sum still fits."""
        gc.strip(self.tree, self.gen)
        for n, t in self.now().items():
            self.write(self.tree / n, t, crlf=True)
        self.assertEqual(gc.fill(self.tree, self.gen)[0], 4)
        self.assertEqual(self.now(), {n: t.replace("\n", "\r\n") for n, t in self.files.items()})

    def test_locked_without_the_game(self):
        words = ["\t// words of ours, words of ours, words of ours"] * 3
        body = gc.pack(words, A)
        self.assertEqual(gc.unpack(body[1:], A), words)
        for guess in ([], A[:-1]):
            try:
                self.assertNotIn("words", "".join(gc.unpack(body[1:], guess)))
            except SystemExit:
                pass

    def test_two_kinds_of_line_ends_are_refused(self):
        p = self.tree / "src/hod/like.cpp"
        p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n", 3))
        with self.assertRaises(SystemExit):
            gc.strip(self.tree, self.gen)

    def test_without_the_dlc(self):
        gc.strip(self.tree, self.gen)
        (self.gen / "dll_dlc").rename(self.top / "away")
        self.assertEqual(gc.fill(self.tree, self.gen), (3, ["src/hod/two.cpp: dll_dlc"]))
        now = self.now()["src/hod/two.cpp"]
        self.assertIn("\n".join(B), now)
        self.assertIn("//@game dll_dlc sub_84000100 ", now)
        (self.top / "away").rename(self.gen / "dll_dlc")
        self.assertEqual(gc.fill(self.tree, self.gen), (1, []))
        self.assertEqual(self.now(), self.files)

    def test_another_game_changes_nothing(self):
        gc.strip(self.tree, self.gen)
        before = self.now()
        p = self.gen / "default" / "x_recomp.0.cpp"
        p.write_text(p.read_text().replace("s64 + 120;", "s64 + 121;"))
        with self.assertRaises(SystemExit):
            gc.fill(self.tree, self.gen)
        self.assertEqual(self.now(), before)

    def test_never_a_checkout(self):
        (self.tree / ".git").mkdir()
        with self.assertRaises(SystemExit):
            gc.main(["strip", str(self.tree), str(self.gen)])
        (self.tree / ".git").rmdir()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gc.main(["check", str(self.tree)]), 1)
            self.assertEqual(gc.main(["strip", str(self.tree), str(self.gen)]), 0)
            self.assertEqual(gc.main(["check", str(self.tree)]), 0)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    print("test_game_copies: %d checks, %d failed" % (r.testsRun, len(r.failures) + len(r.errors)))
    sys.exit(0 if r.wasSuccessful() else 1)
