"""Offline test of publish_snapshot's private check: py -3 -I tools/test_publish_snapshot.py
(made-up accounts, put together here so that no whole id stands in this file; nothing is exported or published)"""
import glob
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "publish"), os.path.join(ROOT, "tools", "hodsense")]
import hs_private as hp  # noqa: E402
import gamescan  # noqa: E402
import publish_snapshot as ps  # noqa: E402
sys.path.append(os.path.join(ROOT, "tools"))
from test_hs_private import encode_code  # noqa: E402
import test_names  # noqa: E402

ACC, LOB = hp.USER + 1234567890, hp.LOBBY + 1122334455


class Check(unittest.TestCase):
    def left(self, data, name="a/f.txt", words=()):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
            return ps.private_left(d, words)

    def test_every_form_is_refused(self):
        for x in (str(ACC), "%016x" % ACC, "%016X" % ACC, "0x%x" % ACC, "[U:1:%d]" % 1234567890, "STEAM_0:0:%d" % 617283945,
                  str(LOB), "%016x" % LOB, "[L:1:%d]" % 1122334455,
                  encode_code(LOB), encode_code(LOB).replace("-", "").lower()):
            self.assertEqual(self.left("peer '%s', x" % x), [os.path.join("a", "f.txt")], x)
        self.assertTrue(self.left(b"\0\xff\xfe" + str(ACC).encode() + b"\0\x80"))   # (a binary file)
        self.assertTrue(self.left("x", name="a/%d.log" % ACC))                      # (a file name)

    def test_names(self):
        for t in ("of ZORBLAX.", b"\xffzorblax\0", "\u30be\u30fc", "'\\u30be\\u30fc'"):
            self.assertTrue(self.left(t, words=["Zorblax", "\u30be\u30fc"]), t)
        self.assertEqual(self.left("<steam name 1>", words=["steam"]), [])

    def test_made_up_ids_only_as_listed(self):
        self.assertEqual(self.left(" ".join(sorted(ps.MADE_UP_IDS))), [])
        self.assertLessEqual(len(ps.MADE_UP_IDS), 8)
        for x in ps.MADE_UP_IDS:
            self.assertTrue(self.left("%s %d" % (x, ACC)), x)      # (one beside a real one hides nothing)
        self.assertTrue(self.left("76561190000000001"[:-1] + "2"))   # (its neighbour is refused)

    def test_ordinary_text(self):
        self.assertEqual(self.left("<steam id 1> <steam lobby 1> frame 7656119 01100001-0110-4000-8000-011000012345"), [])

    def test_our_tests_records_stay_here(self):
        """The old AI engine's traces: none is exported, and one that is there all the same is found."""
        for n in ("tools/enemyrun/traces", "tools/enemyrun/traces/converter.xz", "tools\\enemyrun\\traces\\WHY.txt"):
            self.assertTrue(ps.excluded(n), n)
        self.assertFalse(ps.excluded("tools/enemyrun/tape.h"))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", d):
            self.assertEqual(ps.dana_left(ps.TEST_RECORDS), [])
            os.makedirs(os.path.join(d, "tools", "enemyrun", "traces"))
            open(os.path.join(d, "tools", "enemyrun", "traces", "converter.xz"), "wb").close()
            self.assertEqual(ps.dana_left(ps.TEST_RECORDS), [os.path.join("tools", "enemyrun", "traces", "converter.xz")])

    def test_terms_and_licenses_go_along(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", d):
            for n in ("LICENSE", "LICENSE-docs", "NOTICE.md"):
                open(os.path.join(d, n), "wb").close()
            self.assertEqual(ps.missing_texts(), ["TERMS.md", "PRIVACY.md"])
        self.assertFalse([n for n in ("TERMS.md", "PRIVACY.md") if ps.excluded(n)])

    def test_texts_say_what_the_build_does(self):
        for url, there in (("", False), ("https://rooms.example", True)):
            with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", d):
                os.makedirs(os.path.join(d, "tools", "hodlib"))   # (the published tools decide, not the ones that run this)
                with open(os.path.join(ps.ROOT, "tools", "hodlib", "roomserver.py"), encoding="utf-8") as f, open(os.path.join(d, "tools", "hodlib", "roomserver.py"), "w", encoding="utf-8") as g:
                    g.write(re.sub(r'(?m)^URL = "[^"]*"', 'URL = "%s"' % url, f.read()))
                for n in ps.legaltexts.SETTLED:
                    with open(os.path.join(ps.ROOT, n), "rb") as f, open(os.path.join(d, n), "wb") as g:
                        g.write(f.read())
                ps.settle_texts()
                for n in ps.legaltexts.SETTLED:
                    with open(os.path.join(d, n), encoding="utf-8") as f:
                        text = f.read()
                    self.assertEqual("Discord, Cloudflare" in text, there, n)   # (the services; elsewhere the Terms only say who doesn't endorse us)
                    self.assertNotIn("<!--", text)

    def test_keys_are_refused(self):
        key = b"-----BEGIN " + b"PRIVATE KEY-----"
        for name, data in (("a/release.keystore", b"x"), ("x/.dev.vars", b"x"), ("publish/private_words.txt", b"x"), ("a.txt", b"1\n" + key),
                           ("w.toml", b'account_id = "' + b"0a" * 16 + b'"'), ("t.py", b"T = 'gh" + b"p_" + b"a1" * 18 + b"'")):
            self.assertEqual(ps.secrets_left({name: data, "ok.py": b"token = read()"}), [name], name)

    def test_the_games_bytes(self):
        """A stretch of the game in a binary file, an array of bytes and one of words; not a short one, nor plain counting."""
        import random
        r = random.Random(5)
        game = bytes(r.randrange(256) for _ in range(4000)) + bytes(range(256)) + bytes(1000)
        part = game[1003:1103]
        words = " ".join("0x%08X," % int.from_bytes(game[i:i + 4], "big") for i in range(2000, 2120, 4))
        files = {"bin": b"\0\1" + part + b"\0", "bytes.h": ", ".join("0x%02x" % x for x in part).encode(), "tens.h": ",".join(map(str, part)).encode(),
                 "words.h": words.encode(), "text.txt": b"hex " + part.hex().encode(), "short.h": ", ".join("0x%02x" % x for x in part[:60]).encode(),
                 "count.h": ", ".join(map(str, range(256))).encode(), "zero": bytes(500), "ours.py": b"print(1, 2, 3)"}
        self.assertEqual([(n, k) for n, k, _ in gamescan.scan(files, [("other", bytes(99)), ("game", game)])],
                         [("bin", 100), ("bytes.h", 100), ("tens.h", 100), ("text.txt", 100), ("words.h", 120)])
        both = {"bin": b"\0" + game[1000:1300] + b"\0\1\2" + game[2000:3500]}      # (a longer copy behind the one that is known)
        self.assertEqual([k for _, k, _ in gamescan.scan(both, [("game", game)], {"bin": 300})], [1500])

    def test_counting_is_not_the_games(self):
        letters = b"".join(bytes((i, 4)) for i in range(60, 160))   # (a table of letters in two bytes; pictures 60, 61 ... for 4 ticks each)
        self.assertEqual(gamescan.scan({"t.json": str([x for i in range(65, 145) for x in (i, 4)]).encode()}, [("g", letters)]), [])
        other = bytes(x for i in range(100) for x in (i * 37 % 251, 4))   # (a constant between other values still counts)
        self.assertEqual(gamescan.scan({"t.json": str(list(other)).encode()}, [("g", other)]), [("t.json", 200, "g")])

    def test_the_games_code_in_any_text(self):
        """Translated code and disassembly are refused wherever they stand; words, scripts and our own calls are not."""
        cpp = "\n".join("\t// lwz r%d,%d(r3)\n\tctx.r%d.u64 = REX_LOAD_U32(ctx.r3.u32 + %d);" % (i % 9, i * 4, i % 9, i * 4) for i in range(20))
        asm = ["lwz r%d, 0x%x(r3)" % (i % 9, i * 4) for i in range(15)] + ["bctrl", "blr"]
        for name, text in (("patch", "\n".join("+" + x for x in cpp.split("\n"))), ("md", "```\n" + cpp + "\n```"), ("no comments", re.sub(r"\t//.*\n", "", cpp)),
                           ("asm", "\n".join(asm)), ("listing", "\n".join("%08X  %s" % (0x82000000 + 4 * i, x) for i, x in enumerate(asm))),
                           ("words", "\n".join("%08X: 80 63 00 04  %s" % (0x82000000 + 4 * i, x) for i, x in enumerate(asm))),
                           ("tabs", "\n".join("0x%08x:\t%s" % (0x82000000 + 4 * i, x.replace(" ", "\t", 1)) for i, x in enumerate(asm))), ("bare tabs", "\n".join(asm).replace(" ", "\t")),
                           ("ida", "\n".join(".text:%08X    %s" % (0x82000000 + 4 * i, x) for i, x in enumerate(asm))), ("json", ",\n".join('  "%s"' % x for x in asm)), ("python", "\n".join("    '%s'," % x for x in asm))):
            code, low = ps.game_lines(text)
            self.assertTrue(code > ps.IN_A_ROW or low > ps.ASM_IN_A_ROW, (name, code, low))
        with open(os.path.join(ROOT, "publish", "publish_snapshot.py"), encoding="utf-8") as f:
            mine = f.read()
        for text in (mine, "and\nor\nnot\nb\nli\n" * 9, "- li: a list\n- add: more\n" * 9, "ctx.r3.u64 = 1;\nCall();\n" * 30, "<li>a</li>\n" * 30):
            code, low = ps.game_lines(text)
            self.assertTrue(code <= ps.IN_A_ROW and low <= ps.ASM_IN_A_ROW, (text[:40], code, low))

    @unittest.skipIf(not ps.usernames.HASHES, "the published copy: its list is gone already")
    def test_the_account_names_list_stays_here(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", d):
            os.makedirs(os.path.join(d, "tools"))
            p = os.path.join(d, "tools", "usernames.py")
            with open(os.path.join(ROOT, "tools", "usernames.py"), encoding="utf-8") as f, open(p, "w", encoding="utf-8") as g:
                g.write(f.read())
            ps.settle_usernames()
            with open(p, encoding="utf-8") as f:
                text = f.read()
            self.assertFalse(re.search(r'"[0-9a-f]{32}"', text))
            ns = {"__name__": "x"}
            exec(compile(text, p, "exec"), ns)
            self.assertEqual((ns["HASHES"], ns["SHOWN"], ns["held"](b"some words here")), (frozenset(), frozenset(), False))
        self.assertTrue(ps.excluded("tools/test_usernames.py"))

    def test_left_out_files_are_not_named(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", d):
            files = {"a.md": b"see `docs/research/OPENHOD_RELAY_PLAN.md`, tools/roomserver/BAD_USE.md and BAD_USE.md", "b.md": b"x"}
            self.assertEqual(ps.unname(files), ["a.md"])
            with open(os.path.join(d, "a.md"), "rb") as f:
                self.assertEqual(f.read(), b"see `our own notes`, our own notes and our own notes")
            self.assertEqual(files["a.md"][:5], b"see `")
        for n in ("tools/roomserver/BAD_USE.md", "docs/research/OPENHOD_RELAY_PLAN.md", "tools/recompfork/relay_trial.py"):
            self.assertTrue(ps.excluded(n, {n}), n)       # (also when a published file needs it)

    def test_known_bytes_have_a_reason(self):
        for name, n in ps.known_bytes().items():
            self.assertGreaterEqual(n, gamescan.MIN, name)
            self.assertFalse(name.endswith(" "), name)
        self.assertTrue(ps.known_bytes())

    def test_a_trial_can_not_be_pushed(self):
        for argv in (["--fork-ref", "x", "--out", "d", "--push", "--tag", "v1"], ["--fork-ref", "x", "--push"], ["--push", "--tag", "v1"]):
            with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
                ps.arguments(argv)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", os.path.join(d, "t")):
            ps.prepare_repo(trial=True)
            self.assertEqual(ps.git_out(ps.PUB, "remote"), "")
            ps.prepare_repo(trial=True)      # (again: its own folder)
            subprocess.run(["git", "remote", "add", "origin", "x"], cwd=ps.PUB, check=True)
            self.assertRaises(SystemExit, ps.prepare_repo, True)      # (the real snapshot is no trial's folder)
        for git in (False, True):      # (nor is a folder with something else in it, or somebody's repository without a remote)
            with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", d):
                if git:
                    subprocess.run(["git", "init", "-q", d], check=True)
                open(os.path.join(d, "mine.txt"), "wb").close()
                for trial in (True, False):
                    self.assertRaises(SystemExit, ps.prepare_repo, trial)
                self.assertTrue(os.path.isfile(os.path.join(d, "mine.txt")))
        for p in (ps.ROOT, os.path.dirname(ps.ROOT)):
            with mock.patch.object(ps, "PUB", p), mock.patch.object(ps.shutil, "rmtree") as rm, mock.patch.object(ps.os, "remove") as rm2:
                self.assertRaises(SystemExit, ps.prepare_repo, True)
                self.assertFalse(rm.called or rm2.called)

    def test_the_tag(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", os.path.join(d, "t")):
            ps.prepare_repo(trial=True)
            commit = ["git", "commit", "-q", "--allow-empty", "-m", "x"]
            subprocess.run(commit, cwd=ps.PUB, check=True)
            ps.set_tag("v1.0.0")
            ps.set_tag("v1.0.0")      # (made in the first run, pushed in the second)
            subprocess.run(commit, cwd=ps.PUB, check=True)
            self.assertRaises(SystemExit, ps.set_tag, "v1.0.0")

    def test_nothing_about_the_user(self):
        bad = {"a.md": b"x\nDecision (the us" + b"er away): no\n", "b.py": b"# the us" + b"er's birthday\n", "c.txt": b"mail me: some.one" + b"@somewhere.org"}
        good = {"d.md": b"The user decided it. Browsers are away from the user folder. What gives the user folder away.\nthe user name is checked", "e.txt": b"a treasureBox@3.png t@example.invalid",
                ps.SDK_DIR + "/f.md": b"by a.b" + b"@c.org", "g.bin": b"\0a" + b"@bcd.org"}
        self.assertEqual(ps.personal_left({**bad, **good}), ["a.md:2: a remark about the user", "b.py:1: a remark about the user", "c.txt:1: a mail address"])

    def test_the_list_of_what_a_person_wrote_by_hand(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "l.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write("# why\n12 a/b.h   five functions\n3 c.inc   a table\n12 e/b.h   copy of a/b.h\n7 ai/   scripts\n")
            there = {"a/b.h": b"", "c.inc": b"", "d": b"", "e/b.h": b"", "ai/x.json": b""}
            self.assertEqual(ps.hand_written(there, p), {"a/b.h": 12, "c.inc": 3, "e/b.h": 0, "ai/": 7})
            self.assertRaises(SystemExit, ps.hand_written, {"a/b.h": b""}, p)
            yes, total = ps.hand_written_yes(there, p)
            self.assertFalse(yes)
            with open(p, "a", encoding="utf-8") as f:
                f.write("yes 2026-12-28 %s\n" % total)
            self.assertTrue(ps.hand_written_yes(there, p)[0])
            self.assertTrue(ps.hand_written_yes(dict(there, d=b"not listed"), p)[0])
            for changed in ({"a/b.h": b"another line"}, {"ai/x.json": b"{}"}, {"ai/new.json": b""}):   # (the yes was for what was in them)
                self.assertFalse(ps.hand_written_yes(dict(there, **changed), p)[0], changed)
            with open(p, "a", encoding="utf-8") as f:
                f.write("1 one/more.h   a new one\n")
            self.assertFalse(ps.hand_written_yes(there, p)[0])      # (the yes was for the list before)
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertRaises(SystemExit, ps.arguments, ["--fork-ref", "x"])   # (neither a trial nor a release)
        self.assertTrue(ps.hand_written({n: b"" for n in self.hand_names()}))

    @staticmethod
    def hand_names():
        with open(ps.HAND_WRITTEN, encoding="utf-8") as f:
            return [x.split()[1] for x in f if x[:1].isdigit()]

    def test_the_owners_words_stay_here(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", d):
            os.makedirs(os.path.join(d, "publish"))
            p = os.path.join(d, "publish", "hand_written.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write("# why\n12 a/b.h   x\n# 2. more\n7 ai/   scripts\n\n# The user, on a card: \"Yes\".\nyes 2026-12-28 0123456789abcdef\n")
            ps.settle_hand_written()
            with open(p, encoding="utf-8") as f:
                text = f.read()
            self.assertTrue(text.startswith("# why\n12 a/b.h   x\n# 2. more\n7 ai/   scripts\n"))
            self.assertNotIn("user", text)
            self.assertNotIn("yes 2026", text)

    def test_quoted_statements(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "default"))
            line = "ctx.r%d.u64 = REX_LOAD_U32(ctx.r11.u32 + %d);"
            with open(os.path.join(d, "default", "x_recomp.0.cpp"), "w", encoding="utf-8") as f:
                f.write("".join("\t" + line % (i % 9, i) + "\n\tctx.r3.s64 = %d;\n" % i for i in range(40)))
            many = "".join("x;  // was " + line % (i % 9, i) + "\n" for i in range(ps.QUOTES + 1))
            script = "".join("r'\\t" + re.sub(r"([.()+])", r"\\\1", line % (i % 9, i)) + "\\n'\n" for i in range(ps.QUOTES + 1))
            few = "".join(many.splitlines(True)[1:])
            ours = "".join("ctx.r3.s64 = %d;\n" % i for i in range(40)) + "".join(line % (1, 900 + i) + "\n" for i in range(40))
            files = {"a.cpp": many, "b.py": script, "c.cpp": few, "d.cpp": ours}
            self.assertEqual(ps.quotes_left({n: t.encode() for n, t in files.items()}, d),
                             ["%s: %d statements of the game" % (n, ps.QUOTES + 1) for n in ("a.cpp", "b.py")])

    def test_words_of_the_program(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "image.bin")
            words = [0x38600000 + 7 * i for i in range(40)]   # (made up)
            with open(p, "wb") as f:
                f.write(b"".join(w.to_bytes(4, "big") for w in words))
            row = lambda n: "".join("{0x%08X, 0x%08x}, " % (0x82000000 + 4 * i, words[i]) for i in range(n)).encode()  # noqa: E731
            alone = lambda n: ("w = [%s]" % ", ".join("%08X" % w for w in words[:n])).encode()  # noqa: E731
            files = {"a.c": alone(ps.WORDS_OF_CODE + 1).replace(b",", b"u,").replace(b"]", b"ull]"), "a.h": row(ps.WORDS_AT + 1), "b.py": alone(ps.WORDS_OF_CODE + 1), "c.h": row(ps.WORDS_AT), "d.py": alone(ps.WORDS_OF_CODE),
                     "e.h": b"0x82000000, 0x12345678, 0x3F800000", "f.bin": b"\0" + row(20)}
            self.assertEqual([x.split(":")[0] for x in ps.words_left(files, p)], ["a.c", "a.h", "b.py"])

    def test_locked_files_are_there(self):
        """The tools' list of files locked with the game names files that exist and that the snapshot has."""
        with open(os.path.join(ps.ROOT, "scripts", "game_copies_locked.txt"), encoding="utf-8") as f:
            names = [x.split()[0] for x in f if x.strip() and not x.startswith("#")]
        self.assertTrue(names)
        for n in names:
            self.assertTrue(os.path.isfile(os.path.join(ps.ROOT, *n.split("/"))) and not ps.excluded(n), n)

    def test_copies_of_the_games_levels(self):
        """A level file with a piece of a stage in it is refused; one that names the piece, or has its own drawing, is not."""
        import base64
        import json

        import numpy as np
        try:
            from hodlib import gamepieces  # noqa: F401
        except ImportError:
            self.skipTest("hodlib/gamepieces.py isn't in this checkout yet")
        w, h = 40, 30
        stage, own = (np.random.default_rng(i).integers(1, 5000, (h, w), "<u4") for i in (1, 2))
        text = lambda a: base64.b64encode(a.astype("<u4").tobytes()).decode()  # noqa: E731

        def level(fg, **more):
            return json.dumps(dict({"tilesets": ["stage00_00"], "width": w, "height": h, "fg": text(fg), "bg": text(np.zeros((h, w))),
                                    "hit": base64.b64encode(bytes(2 * w * h)).decode()}, **more)).encode()
        with tempfile.TemporaryDirectory() as lib:
            self.assertRaises(SystemExit, ps.level_copies, {}, lib)   # (nothing to compare with is no yes)
            os.makedirs(os.path.join(lib, "stage00_00"))
            with open(os.path.join(lib, "stage00_00", "stage.json"), "w", encoding="utf-8") as f:
                json.dump({"width": w, "height": h}, f)
            with open(os.path.join(lib, "stage00_00", "cells.bin"), "wb") as f:
                f.write(stage.astype("<u4").tobytes() + bytes(4 * w * h) + bytes(2 * w * h))
            copy, mine = level(stage | 1 << 24), level(own | 1 << 24)
            named = json.loads(copy)
            del named["fg"]
            got = ps.level_copies({"a.json": copy, "b.json": mine, "c.json": json.dumps(dict(named, game_pieces=[])).encode(), "d.json": b"{",
                                   "e.json": b"\xef\xbb\xbf\n " + copy, "x.hodlevel!/project.json": copy}, lib)
        self.assertEqual([x.split(":")[0] for x in got], ["a.json", "e.json", "x.hodlevel!/project.json"])

    def test_the_final_copy_still_opens(self):
        """A file changed after it was locked is refused; what lies inside the locked files is looked at like any other."""
        fork = next((p for p in (os.environ.get("HOD_FORK_TREE"), os.path.join(ps.ROOT, "recomps", "hodfork", "HarmonyRecomp-sdk"),
                                 os.path.join(ps.main_checkout(), "recomps", "hodfork", "HarmonyRecomp-sdk"))
                     if p and os.path.isfile(os.path.join(p, "scripts", "game_copies_locked.txt"))), None)
        if not fork:
            self.skipTest("no OpenHoD checkout with scripts/game_copies_locked.txt")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "PUB", os.path.join(d, "pub")):
            game, gen = os.path.join(ps.PUB, *ps.GAME_DIR.split("/")), os.path.join(d, "generated")

            def put(path, text):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
            body = "".join("\t// addi r%d,r1,%d\n\tctx.r%d.s64 = ctx.r1.s64 + %d;\n" % (i % 9, i, i % 9, i) for i in range(30))
            put(os.path.join(gen, "default", "x_recomp.0.cpp"), "DEFINE_REX_FUNC(sub_82000000) {\n" + body + "}\n")
            put(os.path.join(ps.PUB, "tools", "a.h"), "// some.one" + "@somewhere.org\n")
            put(os.path.join(ps.PUB, "scripts", "game_copies_locked.txt"), "tools/a.h default sub_82000000\n")
            put(os.path.join(game, "src", "b.cpp"), "// ours\n" + body)
            put(os.path.join(game, "scripts", "game_copies_locked.txt"), "# none\n")
            with open(os.path.join(fork, "scripts", "game_copies.py"), encoding="utf-8") as f:
                put(os.path.join(game, "scripts", "game_copies.py"), f.read())
            keep = sys.modules.pop("game_copies", None)
            try:
                from pathlib import Path
                with mock.patch("sys.stdout", io.StringIO()):
                    ps.lock_tools(gen)
                ps.game_copies_of_openhod().strip(Path(game), Path(gen))
                got = ps.opened(gen)
                self.assertEqual(sorted(got), [ps.GAME_DIR + "/src/b.cpp", "tools/a.h"])
                self.assertEqual(got[ps.GAME_DIR + "/src/b.cpp"], b"// ours\n" + body.encode())
                self.assertEqual(ps.private_inside(got, [], ["no such word"]), ["tools/a.h:1: a mail address"])
                with open(os.path.join(game, "src", "b.cpp"), "a", encoding="utf-8") as f:
                    f.write("// later\n")
                self.assertRaises(SystemExit, ps.opened, gen)
            finally:
                sys.modules.pop("game_copies", None)
                if keep:
                    sys.modules["game_copies"] = keep

    def test_zips_are_looked_into(self):
        def packed(files):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
                for n, x in files.items():
                    z.writestr(n, x)
            return b.getvalue()
        asm = b"".join(b"  lwz r%d, 8(r3)\n" % i for i in range(20))
        inner = packed({"deep.txt": b"by " + b"zzname" + b"zz"})
        files = {"x.hodmod": packed({"main.lua": asm, "in.zip": inner, "key.pem": b"k", "ok.txt": b"fine"}), "plain.txt": b"y"}
        self.assertEqual(list(ps.insides({"self.exe": b"MZ program" + packed({"a.txt": b"x"}), "no.bin": b"PK\3\4 PK\5\6"})), ["self.exe!/a.txt"])
        inside = ps.insides(files)
        self.assertEqual(sorted(inside), ["x.hodmod!/in.zip", "x.hodmod!/in.zip!/deep.txt", "x.hodmod!/key.pem", "x.hodmod!/main.lua", "x.hodmod!/ok.txt"])
        with mock.patch.object(ps, "game_bytes_left", lambda files, assets, image, least: ["%s: bytes" % n for n in files if n.endswith("ok.txt")]):
            self.assertEqual(sorted(ps.look_inside(inside, "", "", ["zznamezz"], [], True)),
                             ["x.hodmod!/in.zip!/deep.txt: the user name", "x.hodmod!/key.pem: a key or secret", "x.hodmod!/main.lua: the game's code",
                              "x.hodmod!/ok.txt: bytes"])
            self.assertEqual(ps.look_inside({"lib/test.pem": b"k", "lib/a.S": asm}, "", "", ["zznamezz"], [], False), [])   # (a library's own tests)
            self.assertEqual(ps.look_inside({"lib/a.c": b"/* zzNAMEzz */"}, "", "", ["zznamezz"], [], False), ["lib/a.c: the user name"])
        self.assertEqual(ps.closed_left({"a.7z": b"7z\xbc\xaf\x27\x1c..", "b.gz": b"\x1f\x8b\x08..", "c": b"PK\3\4", "d": b"text"}), ["a.7z", "b.gz"])

    def test_code_from_danas_mods_stays_here(self):
        for n in ("tools/hodproxy/nathan.h", ps._PROOF + "nathan-host/dss.lua", ps._PROOF + "refectio-wasm/main.c"):
            self.assertTrue(ps.excluded(n), n)
        for n in ("tools/hodlib/cotm_gfx.py", ps._PROOF + "bench/README.md", ps._PROOF + "wasm-parity/wasm-host/main.c"):
            self.assertFalse(ps.excluded(n), n)
        for base in ("cotm_*.py", "cotmkit.py", "sotn_*.py", "nathan_*.py"):
            for p in glob.glob(os.path.join(ROOT, "tools", "hodlib", base)):
                with open(p, encoding="utf-8") as f:
                    self.assertRegex(f.read(6000), "(?i)dana", p)   # (Dana's name in each file; the MIT text is in NOTICE.md)

    def test_the_published_sdks_changes(self):
        """change_sdk on the files as they are in the pinned SDK (made again here by taking the patch out of ours): fits once, never twice."""
        with open(os.path.join(ps.SDK_CHANGES, "build-from-the-source.patch"), encoding="utf-8") as f:
            patch = f.read()
        before = {}
        for part in patch.split("diff --git ")[1:]:
            name, lines = re.match(r"a/(\S+)", part)[1], []
            for hunk in re.split(r"(?m)^@@ .*$", part)[1:]:
                lines += [x[1:] for x in hunk.split("\n")[1:] if x[:1] in (" ", "-")] + ["(between)"] * 9
            before[name] = "\n".join(lines) + "\n"
        self.assertEqual(len(before), 3)
        old = b"/* somebody's header */\n"
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "OLD_PE_HEADER", ps.hashlib.sha256(old).hexdigest()):
            for n, t in {**before, ps.SDK_STAMP: "abc123\n", "thirdparty/pe/pe_image.h": old.decode()}.items():
                os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True)
                with open(os.path.join(d, n), "w", encoding="utf-8", newline="\n") as f:
                    f.write(t)
            ps.change_sdk(d)

            def now(n):
                with open(os.path.join(d, n), encoding="utf-8") as f:
                    return f.read()
            self.assertIn('if (EXISTS "${PROJECT_SOURCE_DIR}/.gitmodules")', now("cmake/rexglue_third_party.cmake"))
            self.assertNotIn("/.git\"", now("thirdparty/CMakeLists.txt"))
            self.assertIn("Written for OpenHoD", now("thirdparty/pe/pe_image.h"))
            self.assertIn("(commit abc123)", now("PUBLISHED_CHANGES.txt"))
            self.assertRaises(SystemExit, ps.change_sdk, d)      # (the header is another one now)
            with open(os.path.join(d, "thirdparty", "pe", "pe_image.h"), "wb") as f:
                f.write(old)
            self.assertRaises(SystemExit, ps.change_sdk, d)      # (the patch is in there already)

    def test_a_tag_needs_the_release_versions(self):
        tools = 'x = 1\nVERSION = "1.0.0"\n'
        self.assertEqual(ps.wrong_versions("v1.0.0", tools, "1.0.0\n"), [])
        for tag, t, o in (("v1.0.1", tools, "1.0.0"), ("v1.0.0", "", "1.0.0"), ("v1.0.0", tools, "1.0.0-test.24\n"), ("v1.0.0", tools, "")):
            self.assertEqual(len(ps.wrong_versions(tag, t, o)), 1, (tag, t, o))

    def test_our_patches_on_every_kind_of_source(self):
        """build_gns.apply_patches: a clone, a submodule (.git is a file) and a folder of the source zip inside another repository."""
        sys.path.insert(0, os.path.join(ROOT, "tools", "recompfork"))
        import build_gns
        def git(folder, *args):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "protocol.file.allow=always", "-c", "core.autocrlf=false",
                                   "-C", folder, *args], check=True, capture_output=True).stdout
        with tempfile.TemporaryDirectory() as d:
            lib, top, here = (os.path.join(d, x) for x in ("lib", "top", "here"))
            for x in (lib, top, os.path.join(here, "patches")):
                os.makedirs(x)
            f = os.path.join(lib, "a.txt")
            git(lib, "init", "-q"), git(top, "init", "-q")
            with open(f, "w", newline="\n") as h:
                h.write("one\n")
            git(lib, "add", "-A"), git(lib, "commit", "-qm", "x")
            git(top, "submodule", "add", "-q", lib, "sub")
            os.makedirs(os.path.join(top, "zip"))
            with open(os.path.join(top, "zip", "a.txt"), "w", newline="\n") as h:
                h.write("one\n")
            with open(f, "w", newline="\n") as h:
                h.write("two\n")
            with open(os.path.join(here, "patches", "gns-x.patch"), "wb") as h:
                h.write(git(lib, "diff"))
            git(lib, "checkout", "-q", "--", ".")
            with mock.patch.object(build_gns, "HERE", here):
                for x in (lib, os.path.join(top, "sub"), os.path.join(top, "zip")):
                    for _ in range(2):
                        build_gns.apply_patches(dict(os.environ), x)
                        with open(os.path.join(x, "a.txt")) as h:
                            self.assertEqual(h.read(), "two\n", x)

    def test_the_sdks_notice(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "src", "rexglue"))
            p = os.path.join(d, "src", "rexglue", "NOTICE")
            with open(p, "w", encoding="utf-8") as f:
                f.write("GPL 2.0 or later.\nThe corresponding source is the public repository\nhttps://github.com/rexglue/rexglue-sdk at the release tag.\n\nEnd\n")
            page = os.path.join(d, "docs", "site", "pages", "appendix", "third-party.md")
            os.makedirs(os.path.dirname(page))
            with open(page, "w", encoding="utf-8") as f:
                f.write("- One\n- The corresponding source is the public repository [rexglue/rexglue-sdk](https://github.com/rexglue/rexglue-sdk) at the release tag.\n")
            ps.settle_sdk_notice(d)
            with open(page, encoding="utf-8") as f:
                self.assertEqual(f.read().count("changed copy"), 1)
            with open(p, encoding="utf-8") as f:
                text = f.read()
            self.assertIn(ps.SDK_DIR, text)
            self.assertNotIn("rexglue/rexglue-sdk", text)
            self.assertRaises(SystemExit, ps.settle_sdk_notice, d)

    def test_words_file_needed(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "ROOT", d):
            self.assertRaises(SystemExit, ps.private_words)


# Published files that name a file of our own history and do without it: path -> why
DO_WITHOUT = {
    "publish/publish_snapshot.py": "names what stays out",
    "tools/test_publish_snapshot.py": "the same",
    "tools/run_all_tests.py": "lists tests that need a game or the older PC build: one that isn't there isn't run",
    "tools/hodsense/test_hs_net.py": "skips that check",
    "tools/hodsense/hs_mi.py": "says that kits with several games on one PC need our own harness",
}


class WhatGoesAlong(unittest.TestCase):
    """The files a public snapshot of this checkout would have (nothing is exported)."""

    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, check=True)
        cls.names = [n for n in r.stdout.decode("utf-8").split("\0") if n and os.path.isfile(os.path.join(ROOT, n))]
        cls.needed = ps.research_needed(cls.names, cls.read)
        cls.kept = [n for n in cls.names if not ps.excluded(n, cls.needed)]

    @staticmethod
    def read(name):
        with open(os.path.join(ROOT, name), encoding="utf-8", errors="replace") as f:
            return f.read()

    def test_our_history_stays_here(self):
        self.assertFalse([n for n in self.kept if n.startswith(("docs/start_here/", "work/", "tools/guards/"))])
        research = [n for n in self.kept if n.startswith("docs/research/")]
        self.assertEqual(sorted(research), sorted(self.needed))
        for n in ("docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md", "docs/research/behaviour_api/SCRIPT_VALUES.md", "docs/research/enemy_contract.json"):
            self.assertIn(n, research)   # (a mod maker is sent to the first two; the enemy maker reads the third)
        for n in ("README.md", "OPENHOD_SOURCE.md", "tools/recompfork/build_gns.py", "tools/recompfork/patches/gns-relay-only.patch", "tools/hodtools.py", "docs/guide/guide.html"):
            self.assertIn(n, self.kept)

    def test_the_app_carries_none_of_it(self):
        """The Android app's tools (recompfork/phone_tools.py) are published too: nothing in them that stays out of the public source."""
        sys.path.insert(0, os.path.join(ps.ROOT, "tools", "recompfork"))
        import phone_tools
        names = phone_tools.files()
        self.assertGreater(len(names), 900)
        self.assertEqual([n for n in names if ps.excluded(n)], [])

    def test_no_published_link_leads_nowhere(self):
        self.assertEqual(ps.dead_links(self.kept, self.read), [])
        self.assertEqual(ps.dead_links(["docs/a.md"], lambda n: "[x](b.md) [y](https://e.x/b.md) `[z](c.md)`"), [("docs/a.md", "docs/b.md")])

    def test_published_tools_find_their_files(self):
        """Every file of ours that a published tool or test names in its code goes along, or it does without."""
        kept, tree = set(self.kept), set(self.names)
        lack = {}
        for n in self.kept:
            if n.endswith(".py") and n not in DO_WITHOUT:
                for p in ps.code_paths(self.read(n)):
                    if p in tree and p not in kept:
                        lack.setdefault(n, []).append(p)
        self.assertEqual(lack, {})
        self.assertFalse([n for n in DO_WITHOUT if n not in kept])

    def test_the_word_guard_passes(self):
        self.assertEqual(test_names.scan(names=self.kept)[0], [])


if __name__ == "__main__":
    unittest.main()
