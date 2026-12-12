"""Offline tests of hs_setup's edit_at_start (no game, temp files only).  py -3.12 -I tools/hodsense/test_hs_setup.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hs_setup  # noqa: E402

EDIT = {"file": "hodmods/baseclones.txt", "re": r"^(clone imp\.\d{3} 1 [01] )[0-9a-f]{2}", "to": r"\1zz"}
TEXT = b"engine 3\r\nclone imp.001 1 0 abcdef0123456789abcdef01\r\n"


class EditAtStart(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.tmp.name, "hodmods"))
        self.file = os.path.join(self.tmp.name, "hodmods", "baseclones.txt")
        self.write(TEXT)
        self.log = []

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, b):
        with open(self.file, "wb") as f:
            f.write(b)

    def read(self):
        with open(self.file, "rb") as f:
            return f.read()

    def test_one_change_line_endings_kept(self):
        hs_setup.edit_file(self.tmp.name, EDIT)
        self.assertEqual(self.read(), TEXT.replace(b" abcd", b" zzcd"))

    def test_nothing_to_change_or_outside_the_copy_is_an_error(self):
        for e in (dict(EDIT, re="no such line", to="x"), dict(EDIT, file="../x"), dict(EDIT, file="C:/x")):
            with self.assertRaises(RuntimeError):
                hs_setup.edit_file(self.tmp.name, e)
        self.assertEqual(self.read(), TEXT)

    def test_each_new_game_gets_the_edit(self):
        pids = []
        w = hs_setup.EditAtStart([EDIT], self.tmp.name, lambda: list(pids), self.log.append, every=60)
        pids.append(11)
        w.look()
        self.write(TEXT)          # (a retried start's sync wrote the file anew)
        pids[:] = [12]
        w.finish(12)
        self.assertIn(b" zzcd", self.read())
        self.assertEqual(w.done, {11, 12})

    def test_a_failed_or_missed_edit_fails_the_start(self):
        w = hs_setup.EditAtStart([dict(EDIT, re="no such line")], self.tmp.name, lambda: [11], self.log.append, every=60)
        with self.assertRaises(RuntimeError):
            w.finish(11)
        w = hs_setup.EditAtStart([EDIT], self.tmp.name, lambda: [], self.log.append, every=60)
        with self.assertRaises(RuntimeError):
            w.finish(13)


class ForgetKit(unittest.TestCase):
    def test_a_launch_drops_the_earlier_kits_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            kits = []
            for n in ("one", "two"):
                os.makedirs(os.path.join(tmp, n, "tools", "hs_fk"))
                with open(os.path.join(tmp, n, "tools", "hs_fk", "__init__.py"), "w") as f:
                    f.write("NAME = %r" % n)
                kits.append(os.path.join(tmp, n))
            sys.path.insert(0, os.path.join(kits[0], "tools"))
            import hs_fk
            self.assertEqual(hs_fk.NAME, "one")
            hs_setup.forget_kit(kits[0])
            self.assertNotIn("hs_fk", sys.modules)
            self.assertNotIn(os.path.join(kits[0], "tools"), sys.path)
            sys.path.insert(0, os.path.join(kits[1], "tools"))
            import hs_fk
            self.assertEqual(hs_fk.NAME, "two")
            hs_setup.forget_kit(kits[1])


class ExtraChapters(unittest.TestCase):
    LV = {"json": "lv.json", "chapter": 33, "extra_chapters": [35, 34, 12, 99]}

    def test_sorted_and_planned(self):
        self.assertEqual(hs_setup.extra_chapters(self.LV), [12, 34, 35, 99])
        self.assertEqual(hs_setup.extra_chapters({"json": "x"}), [])
        lines = hs_setup.plan({"copy": "game_x", "level": self.LV})
        self.assertIn("level lv.json -> chapter 33", lines)
        self.assertTrue(any(x.startswith("level lv.json again as up to 4 more chapter(s) (12, 34-35, 99, highest first")
                            for x in lines), lines)

    def test_bad_lists_refused(self):
        for xs in ([11], [100], [34, 34], [33], ["34"], [True], 34):
            with self.assertRaises(ValueError, msg=repr(xs)):
                hs_setup.extra_chapters(dict(self.LV, extra_chapters=xs))
        with self.assertRaises(ValueError):
            hs_setup.extra_chapters({"json": "x", "play": True, "extra_chapters": [40]})

    def fill(self, extra, held, size=99, packages=99, fail=None):
        st = {"slots": [{"entries": [1] if c in held else []} for c in range(1, 100)], "stage_count": 6 + len(held)}
        got = []

        def install(n):
            if n == fail:
                raise RuntimeError("level is broken")
            if len(got) >= packages:
                raise RuntimeError("no free content package number is left (1-99)")
            got.append(n)
            st["slots"][n - 1]["entries"] = [1]
            st["stage_count"] += 1
        return hs_setup.fill_chapters(extra, lambda: st, lambda: size, install), got

    def test_fill_skips_taken_highest_first(self):
        (done, taken, left), got = self.fill([12, 13, 14, 98, 99], {13})
        self.assertEqual((done, taken, left, got), ([12, 14, 98, 99], [13], [], [99, 98, 14, 12]))

    def test_fill_ends_at_full_list_or_packages(self):
        (done, taken, left), _ = self.fill([12, 13, 14, 98, 99], {13}, size=9)
        self.assertEqual((done, taken, left), ([98, 99], [], [12, 13, 14]))
        (done, taken, left), _ = self.fill([12, 14, 98, 99], set(), packages=3)
        self.assertEqual((done, left), ([14, 98, 99], [12]))
        with self.assertRaises(RuntimeError):   # (any other install error still stops the set-up)
            self.fill([12, 14], set(), fail=14)

    def test_copies_own_identity(self):
        p = {"id": "zzch33", "name": "zz_ch33", "title": "Ch 33", "rooms": [{"a": 1}]}
        a, b = hs_setup.extra_level(p, 34), hs_setup.extra_level(p, 35)
        self.assertEqual((a["id"], a["name"], a["title"]), ("zzch33c34", "zz_ch33_c34", "Ch 33 34"))
        self.assertNotEqual(a["uuid"], b["uuid"])
        self.assertEqual(a["uuid"], hs_setup.extra_level(p, 34)["uuid"])   # (stable between runs)
        self.assertNotIn("uuid", p)
        a["rooms"][0]["a"] = 2
        self.assertEqual(p["rooms"][0]["a"], 1)   # (a deep copy)
        u = "12345678-1234-5678-1234-567812345678"
        self.assertNotEqual(hs_setup.extra_level(dict(p, uuid=u), 34)["uuid"], a["uuid"])


class NetplayWhen(unittest.TestCase):
    """setup.netplay "when": "make" (default) / "after_start" on a temp copy's harmonyrecomp.toml."""
    TOML = b"netplay_enabled = true\r\nnetplay_name = \"old\"\r\n[video]\r\nfullscreen = false\r\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if tools not in sys.path:
            sys.path.insert(0, tools)   # (hodlib.netplay_toml: the kit's own in a real run, _kit_path)
        self.copy = os.path.join(self.tmp.name, "copy")
        os.makedirs(self.copy)
        self.toml = os.path.join(self.copy, "harmonyrecomp.toml")
        with open(self.toml, "wb") as f:
            f.write(self.TOML)
        self.log = []

    def tearDown(self):
        self.tmp.cleanup()

    def setup(self, np):
        su = hs_setup.Setup.__new__(hs_setup.Setup)
        su.s, su.copy, su.src, su.log = {"netplay": np}, self.copy, os.path.join(self.tmp.name, "src"), self.log.append
        su._kit_path = lambda: None
        return su

    def read(self):
        return open(self.toml, "rb").read()

    def test_after_start(self):
        su = self.setup({"enabled": True, "name": "hs", "when": "after_start"})
        su.netplay()                       # (make: off, so the Mod Loader's Start passes with a chapter above 32)
        self.assertIn(b"netplay_enabled = false\r\n", self.read())
        self.assertIn(b'netplay_name = "old"', self.read())
        su.netplay("after_start")          # (_start: right before the game process)
        self.assertIn(b"netplay_enabled = true\r\n", self.read())
        self.assertIn(b'netplay_name = "hs"', self.read())
        self.assertTrue(self.read().endswith(b"[video]\r\nfullscreen = false\r\n"))
        su.netplay("make")                 # (mods() before the next launch's start_setup: off again)
        self.assertIn(b"netplay_enabled = false\r\n", self.read())

    def test_make_default(self):
        su = self.setup({"enabled": False, "name": "hs"})
        su.netplay("after_start")          # (nothing at the start: "make" only)
        self.assertEqual(self.read(), self.TOML)
        su.netplay()
        self.assertIn(b"netplay_enabled = false\r\n", self.read())
        self.assertIn(b'netplay_name = "hs"', self.read())
        self.setup(None).netplay("after_start")   # (no netplay: nothing)

    def test_refusals_and_errs(self):
        with self.assertRaises(RuntimeError):
            self.setup({"when": "later"}).netplay()
        su = self.setup({"when": "after_start"})
        su.src = self.copy
        with self.assertRaises(RuntimeError):   # (never the source install's settings)
            su.netplay("after_start")
        self.assertEqual(self.read(), self.TOML)
        self.assertEqual(hs_setup.netplay_errs("L1", None), [])
        self.assertEqual(hs_setup.netplay_errs("L1", {"enabled": True, "name": "a", "server": "", "when": "after_start"}), [])
        for np, want in (({"when": "x"}, "netplay.when"), ({"enabled": 1}, "netplay.enabled"),
                         ({"name": 3}, "netplay.name"), ({"port": 1}, "unknown key"), ([], "setup.netplay is")):
            errs = hs_setup.netplay_errs("L1", np)
            self.assertTrue(any(want in e for e in errs), (np, errs))

    def test_start_writes_after_start_before_the_game(self):
        import inspect
        src = inspect.getsource(hs_setup.Setup._start)
        self.assertLess(src.index('self.netplay("after_start")'), src.index("play_chapter.py"))
        src = inspect.getsource(hs_setup.Setup.mods)
        self.assertLess(src.index('self.netplay("make")'), src.index("ml.start_setup(cfg)"))

    def test_plan(self):
        txt = "\n".join(hs_setup.plan({"copy": "game_t", "netplay": {"when": "after_start"}}))
        self.assertIn("off for the Mod Loader's start", txt)


class KeepAlive(unittest.TestCase):
    """setup "keep_alive": the test-only Lua mod in data/keep_alive (its own offline tests: hodtools test)."""

    def test_values(self):
        self.assertEqual(hs_setup.keep_alive_every(True), 2.0)
        self.assertEqual(hs_setup.keep_alive_every({"every_s": 0.5}), 0.5)
        self.assertEqual(hs_setup.keep_alive_every({}), 2.0)
        for off in (None, False):
            self.assertIsNone(hs_setup.keep_alive_every(off))
            self.assertEqual(hs_setup.keep_alive_errs(off), [])
        for bad, want in ((3, "true or"), ("yes", "true or"), ({"every_s": 0}, "every_s"), ({"every_s": 61}, "every_s"),
                          ({"every_s": True}, "every_s"), ({"every": 2}, "unknown key")):
            errs = hs_setup.keep_alive_errs(bad)
            self.assertTrue(any(want in e for e in errs), (bad, errs))
        with self.assertRaises(ValueError):
            hs_setup.keep_alive_every({"every_s": 0})

    def test_mod_folder_gets_its_seconds(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = hs_setup.keep_alive_mod(tmp, 0.5)
            lua = open(os.path.join(out, "main.lua"), encoding="utf-8").read()
            self.assertIn("local EVERY_S = 0.5   --", lua)
            self.assertEqual(lua.count("local EVERY_S = "), 1)
            import json
            m = json.load(open(os.path.join(out, "hodmod.json"), encoding="utf-8"))
            self.assertEqual(m["id"], hs_setup.KEEP_ALIVE_ID)
            # (packed as the Mod Loader gets it: the manifest's script path from the folder's top-level main.lua)
            self.assertTrue(hs_setup.pack_folder(out))

    def test_plan_and_count(self):
        txt = "\n".join(hs_setup.plan({"copy": "game_t", "keep_alive": {"every_s": 3}}))
        self.assertIn("mod %s (keep_alive" % hs_setup.KEEP_ALIVE_ID, txt)
        self.assertIn("every 3 s", txt)
        self.assertNotIn("keep_alive", "\n".join(hs_setup.plan({"copy": "game_t"})))
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "hodproxy.log")
            with open(p, "w", encoding="utf-8") as f:
                f.write("[info] 0.0 - - main:13: keep_alive on: heal every 120 ticks\n"
                        "[info] 3.1 t=1 - tick main:25: keep_alive heal +40 (160 of 200)\n"
                        "[info] 5.2 t=2 - tick main:25: keep_alive heal +12 (188 of 200)\n"
                        "[info] 6.0 t=3 - hurt main:37: keep_alive saved: hit 300 cut to 187 (hp 188)\n"
                        "other line\n")
            self.assertEqual(hs_setup.keep_alive_count([p, os.path.join(tmp, "missing.log")]),
                             {"on": 1, "heal": 2, "saved": 1})

    def test_kit_check(self):
        import hs_run
        kit = {"kit": "k", "title": "t", "setup": {"copy": "game_t", "keep_alive": {"every_s": 2}},
               "launches": [{"id": "L1", "cases": [{"id": "C1", "steps": [
                   {"hs": "play --no-fight --until room:3"}], "expect": [{"expr": "True"}]}]}]}
        errs = hs_run.validate(kit)
        self.assertFalse([e for e in errs if "keep_alive" in e or "no-fight" in e], errs)
        kit["launches"][0]["setup"] = {"keep_alive": {"every_s": 0}}
        kit["launches"][0]["cases"][0]["steps"] = [{"hs": "play --no-fight"}, {"hs": "play --until=boss_dead --no-fight"}]
        errs = hs_run.validate(kit)
        self.assertTrue(any("keep_alive.every_s" in e for e in errs), errs)
        self.assertEqual(len([e for e in errs if "--no-fight" in e]), 2, errs)
        kit["launches"][0]["setup"] = {"instances": {"n": 2}}   # (since 2026-12-12: keep_alive per instance, hs_mi)
        kit["launches"][0]["cases"][0]["steps"] = [{"hs": "play --no-fight --until room:3"}]
        errs = hs_run.validate(kit)
        self.assertFalse([e for e in errs if "keep_alive" in e], errs)


if __name__ == "__main__":
    unittest.main()
