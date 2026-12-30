"""Offline tests of hs_setup's edit_at_start (no game, temp files only).  py -3.12 -I tools/hodsense/test_hs_setup.py"""
import inspect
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

    def test_a_new_kit_at_the_same_path_drops_every_module_of_the_old_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = os.path.join(tmp, "tools")
            os.makedirs(os.path.join(tools, "hs_fkhost"))   # (like charhost: not one of KIT_MODULES)
            with open(os.path.join(tools, "hs_fkhost", "__init__.py"), "w") as f:
                f.write("")
            sys.path.insert(0, tools)
            import hs_fkhost  # noqa: F401
            hs_setup.fresh_kit(tmp)
            self.assertNotIn("hs_fkhost", sys.modules)
            self.assertNotIn(tools, sys.path)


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
        for xs in ([11], [1000000], [34, 34], [33], ["34"], [True], 34):
            with self.assertRaises(ValueError, msg=repr(xs)):
                hs_setup.extra_chapters(dict(self.LV, extra_chapters=xs))
        with self.assertRaises(ValueError):
            hs_setup.extra_chapters({"json": "x", "play": True, "extra_chapters": [40]})

    def test_above_99(self):
        self.assertEqual(hs_setup.extra_chapters({"json": "x", "chapter": 300, "extra_chapters": [999999, 100]}), [100, 999999])

    def fill(self, extra, held, size=99, packages=99, fail=None):
        # (as the Mod Loader's state: every chapter to 99, past that only the used ones)
        st = {"slots": [{"chapter": c, "entries": [1] if c in held else []}
                        for c in list(range(1, 100)) + sorted(c for c in held if c > 99)], "stage_count": 6 + len(held)}
        got = []

        def install(n):
            if n == fail:
                raise RuntimeError("level is broken")
            if len(got) >= packages:
                raise RuntimeError("no free content package number is left (1-99)")
            got.append(n)
            at = next((s for s in st["slots"] if s["chapter"] == n), None)
            if at is None:
                at = {"chapter": n, "entries": []}
                st["slots"].append(at)
            at["entries"] = [1]
            st["stage_count"] += 1
        return hs_setup.fill_chapters(extra, lambda: st, lambda: size, install), got

    def test_fill_skips_taken_highest_first(self):
        (done, taken, left), got = self.fill([12, 13, 14, 98, 99], {13})
        self.assertEqual((done, taken, left, got), ([12, 14, 98, 99], [13], [], [99, 98, 14, 12]))

    def test_fill_above_99(self):
        (done, taken, left), got = self.fill([99, 100, 299, 300, 5000], {300}, size=999999)
        self.assertEqual((done, taken, left, got), ([99, 100, 299, 5000], [300], [], [5000, 299, 100, 99]))
        (done, taken, left), _ = self.fill(list(range(100, 250)), set(), size=999999, packages=999999)
        self.assertEqual((len(done), taken, left), (150, [], []))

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

    def test_features_and_kind_files(self):
        self.assertEqual(hs_setup.kind_files_errs("L1", None, None), [])
        self.assertEqual(hs_setup.kind_files_errs("L1", ["boss-rooms"], {"boss_rooms.txt": "work/x.txt"}), [])
        for feats, kinds, want in ((["Boss rooms"], None, "setup.features"), ("boss-rooms", None, "setup.features"),
                                   (None, {"../a.txt": "x"}, "not a kind file"), (None, {"a.txt": 3}, "repo path"),
                                   (None, ["a.txt"], "setup.kind_files is")):
            errs = hs_setup.kind_files_errs("L1", feats, kinds)
            self.assertTrue(any(want in e for e in errs), (feats, kinds, errs))
        self.assertEqual(hs_setup.put_kind_files({}, None), [])
        with self.assertRaises(RuntimeError):
            hs_setup.put_kind_files({}, {"a.txt": "x"})
        src = os.path.join(self.tmp.name, "src_rooms.txt")
        with open(src, "w", encoding="utf-8") as f:
            f.write("kinds 1\n")
        data = os.path.join(self.tmp.name, "feat")
        lines = hs_setup.put_kind_files({"HOD_FEATURE_DATA": data}, {"boss_rooms.txt": src})
        with open(os.path.join(data, "kinds", "boss_rooms.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "kinds 1\n")
        self.assertEqual(len(lines), 1)
        import inspect
        s = inspect.getsource(hs_setup.Setup.mods)
        self.assertLess(s.index("ml.start_setup(cfg)"), s.index("put_kind_files("))
        self.assertLess(s.index('self.s.get("features")'), s.index('env["HOD_FEATURES"] = '))

    def test_reuse_launch_writes_its_own_start(self):
        import hs_run
        for own in ({"mods": []}, {"keep_alive": True}, {"env": {"A": "1"}}, {"features": ["boss-rooms"]},
                    {"kind_files": {"boss_rules.txt": "work/x.txt"}}, {"level": {"json": "work/x.json"}}):
            self.assertTrue(hs_run.reruns_mods(dict(own, reuse=True)), own)
        for own in ({"start": {}}, {"level": None}):   # (no level: nothing new is installed)
            self.assertFalse(hs_run.reruns_mods(dict(own, reuse=True)), own)
        # (a level with a mod's enemy puts the launch's mods in place, none named = all off: B-sense-reuse-mods-off-env)
        import inspect
        src = inspect.getsource(hs_run._run_kit)
        self.assertIn('if reruns_mods(own) or getattr(su, "_extracted", False):', src)
        lv, md = inspect.getsource(hs_setup.Setup.level), inspect.getsource(hs_setup.Setup.mods)
        self.assertLess(lv.index("self._mods_in_place()"), lv.index("self._extracted = True"))
        self.assertIn("self._extracted = False", md)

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

    def test_chapter_name(self):
        import hs_run

        def errs(start, args):
            return [e for e in hs_run.validate({"kit": "k", "title": "t", "setup": {
                "copy": "game_t", "level": {"json": "l.json", "id": "zzt", "name": "zz_t"}, "start": start}, "launches": [{"id": "L1", "cases": [
                    {"id": "C1", "steps": [{"api": "stage.play", "args": args, "as": "sp"}], "expect": [{"expr": "True"}]}]}]})
                    if "level's name" in e or "is a string" in e]
        self.assertEqual(errs({"direct": True}, {"chapter": "12", "character": "6"}), [])
        self.assertEqual(errs({"direct": True, "stage": "stage21_00"}, {"chapter": "stage21_00"}), [])
        self.assertEqual(len(errs({"direct": True, "stage": "zz_t"}, {"chapter": "zz_t", "character": 6})), 3)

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
        for ka, bad in ((True, True), ({"every_s": 1}, True), (False, False), ({"mem": True}, False)):
            kit["launches"][0]["setup"] = {"keep_alive": ka, "proxy": "none"}   # (the Lua form needs the proxy)
            errs = hs_run.validate(kit)
            self.assertEqual(any("keep_alive needs the HoD proxy" in e for e in errs), bad, (ka, errs))


class TomlKeys(unittest.TestCase):
    def _run(self, text, tables):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "h.toml")
            open(p, "wb").write(text.encode("utf-8"))
            done = hs_setup.set_toml_keys(p, tables)
            return open(p, "rb").read().decode("utf-8"), done

    def test_replace_add_and_new_table_keep_crlf(self):
        src = "[kernel]\r\nlicense_mask = 1\r\n\r\n[gpu.xenos]\r\n# present_filter = \"bilinear\"\r\npresent_scaling = \"fit\"\r\n"
        out, done = self._run(src, {"gpu.xenos": {"present_scaling": "integer", "present_filter": "fsr1",
                                                  "present_sharpness": 0.5},
                                    "gpu": {"texture_filter": "nearest", "resolution_scale_x": 2}})
        self.assertNotIn("\n", out.replace("\r\n", ""))
        self.assertIn('[gpu.xenos]\r\n# present_filter = "bilinear"\r\npresent_scaling = "integer"\r\n'
                      'present_filter = "fsr1"\r\npresent_sharpness = 0.5\r\n', out)
        self.assertIn('[gpu]\r\ntexture_filter = "nearest"\r\nresolution_scale_x = 2\r\n', out)
        self.assertTrue(out.startswith("[kernel]\r\nlicense_mask = 1\r\n"))
        self.assertIn("gpu.xenos.present_filter = \"fsr1\"", done)

    def test_key_only_matched_in_its_table(self):
        src = "[a]\nx = 1\n\n[b]\ny = 2\n"
        out, _ = self._run(src, {"b": {"x": True}})
        self.assertEqual(out, "[a]\nx = 1\n\n[b]\ny = 2\nx = true\n")

    def test_bad_value_refused(self):
        for bad in ([1], [None], {"a": None}):
            with self.assertRaises(ValueError):
                self._run("", {"gpu": {"k": bad}})
        with self.assertRaises(ValueError):
            self._run("", {"gpu": None})
        with self.assertRaises(ValueError):
            hs_setup.toml_value(None)

    def test_none_takes_the_line_out(self):
        src = "[a]\r\nk = 1\r\n\r\n[b]\r\n# k = 5\r\nk = 2\r\nkk = 3\r\nx = 4\r\n\r\n[b.c]\r\nk = 6\r\n"
        out, done = self._run(src, {"b": {"k": None, "x": 7}})
        self.assertEqual(out, src.replace("k = 2\r\n", "").replace("x = 4", "x = 7"))
        self.assertEqual(done, ["b.k: no line", "b.x = 7"])
        for tables in ({"b": {"y": None}}, {"no": {"k": None}}):   # (nothing to take out: the file stays as it is)
            self.assertEqual(self._run(src, tables)[0], src)
        plan = hs_setup.plan({"copy": "g", "toml": {"b": {"k": None, "x": 7}}})
        self.assertTrue(any("[b]: k: no line, x = 7" in ln for ln in plan), plan)


class ForkCopyPrecompile(unittest.TestCase):
    """fork_copy turns the shader pre-compile off in every test copy (user 2026-12-13); setup.toml can turn it on."""
    def test_fork_copy_writes_precompile_off(self):
        import types
        with tempfile.TemporaryDirectory() as td:
            copy, src = os.path.join(td, "copy"), os.path.join(td, "src")
            os.makedirs(os.path.join(copy, "user"))
            os.makedirs(os.path.join(src, "user", hs_setup.FORK_PROFILE))
            open(os.path.join(copy, "openhod.json"), "w").write("{}")
            toml = os.path.join(copy, "harmonyrecomp.toml")
            open(toml, "wb").write(b"[gpu]\r\n# precompile_shaders = true\r\n")
            log = []
            stub = types.SimpleNamespace(copy=copy, src=src, log=log.append)
            hs_setup.Setup.fork_copy(stub)
            text = open(toml, "rb").read().decode()
            self.assertIn("[gpu]\r\n# precompile_shaders = true\r\nprecompile_shaders = false\r\n", text)
            self.assertTrue(any("precompile_shaders = false" in line for line in log), log)
            self.assertIn('driver_fallback = ""\r\n', text)   # (a test can't pass on the other graphics driver)
            # The precompile kit's opt-in, written at each start after the copy is made.
            hs_setup.set_toml_keys(toml, {"gpu": {"precompile_shaders": True}})
            self.assertIn("precompile_shaders = true\r\n", open(toml, "rb").read().decode().replace("# precompile_shaders = true", ""))


class DirectPlay(unittest.TestCase):
    def test_args(self):
        self.assertEqual(hs_setup.direct_play_args({"direct": True, "number": 32}), ["--play.chapter=32"])
        self.assertEqual(hs_setup.direct_play_args({"direct": True}, 33), ["--play.chapter=33"])
        self.assertEqual(hs_setup.direct_play_args({"direct": True, "stage": "stage31_99", "number": 5,
                                                    "character_id": 7, "difficulty": "hard"}),
                         ["--play.chapter=stage31_99", "--play.character=7", "--play.difficulty=hard"])
        with self.assertRaises(ValueError):
            hs_setup.direct_play_args({"direct": True})
        with self.assertRaises(ValueError):
            hs_setup.direct_play_args({"direct": True, "number": 1, "difficulty": "easy"})

    def test_plan(self):
        out = hs_setup.plan({"copy": "c", "source": "s", "start": {"direct": True, "number": 32}})
        self.assertTrue(any("direct play (--play.chapter=32)" in line for line in out), out)


class SaveItems(unittest.TestCase):
    U = "720107c8-089b-402a-b53c-8de7863aa85a"

    def test_the_key(self):
        self.assertEqual(hs_setup.save_items_errs({}), [])
        self.assertEqual(hs_setup.save_items_errs({"save_items": [self.U]}), [])
        for bad in (self.U, [1], ["oi-glyph-g"], [self.U + "0"], {"a": 1}):
            self.assertTrue(hs_setup.save_items_errs({"save_items": bad}), bad)

    def test_the_copy_s_save_owns_them(self):
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from hodlib import saveconvert
        with tempfile.TemporaryDirectory() as tmp:
            s = object.__new__(hs_setup.Setup)
            s.s, s.copy, s.log, s._kit_path = {"save_items": [self.U]}, tmp, lambda m: None, lambda: None
            p = os.path.join(tmp, hs_setup.SAVE_REL)
            os.makedirs(os.path.dirname(p))
            with open(p, "wb") as f:
                f.write(bytes(saveconvert.STOCK_SIZE))
            with self.assertRaises(RuntimeError):   # (not an OpenHoD copy)
                s.save_items()
            open(os.path.join(tmp, "openhod.json"), "w").close()
            s.save_items()
            with open(p, "rb") as f:
                stock, chunks = saveconvert.split_save(f.read())
            self.assertEqual(stock, bytes(saveconvert.STOCK_SIZE))
            self.assertEqual([(e["uuid"], e["byte"]) for e in saveconvert.decode_ohit(chunks[0][3])], [(self.U, 0x13)])


class SavePatch(unittest.TestCase):
    """setup.save_patch on an install without a save profile (T-sense-save-patch-new-install)."""

    def setup_(self, tmp, src_save=True):
        s = object.__new__(hs_setup.Setup)
        s.s, s.log = {"save_patch": [{"at": "0x10+1", "hex": "AB"}]}, lambda m: None
        s.copy, s.src = os.path.join(tmp, "copy"), os.path.join(tmp, "src")
        os.makedirs(s.copy)
        open(os.path.join(s.copy, "openhod.json"), "w").close()
        p = os.path.join(s.src, hs_setup.SAVE_REL)
        os.makedirs(os.path.dirname(p))
        if src_save:
            with open(p, "wb") as f:
                f.write(bytes(64))
        return s

    def test_after_the_profile_is_made(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = self.setup_(tmp)
            s.fork_copy()
            s.save_patch("make")
            with open(os.path.join(s.copy, hs_setup.SAVE_REL), "rb") as f:
                self.assertEqual(f.read()[0x11], 0xAB)
        src = inspect.getsource(hs_setup.Setup)
        self.assertLess(src.index("self.fork_copy()"), src.index('self.save_patch("make")'))

    def test_no_save_is_said(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = self.setup_(tmp, src_save=False)
            s.fork_copy()
            with self.assertRaisesRegex(RuntimeError, "no save yet"):
                s.save_patch("make")


class QuietStart(unittest.TestCase):
    """An OpenHoD test game's window opens without taking the focus (hs_setup.Setup.quiet_env), however the set-up starts it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.seen, real = [], hs_setup.subprocess.Popen

        def popen(cmd, **kw):
            if kw.get("env") is None:   # (the look for games that run)
                return real(cmd, **kw)
            self.seen.append(kw["env"])
            raise OSError("not started")
        hs_setup.subprocess.Popen = popen
        self.addCleanup(setattr, hs_setup.subprocess, "Popen", real)

    def setup_(self, env=None, openhod=True, **more):
        s = hs_setup.Setup(dict({"copy": "game_t", "proxy": "none", "env": env or {}}, **more), os.path.join(self.tmp.name, "run"), lambda m: None)
        s.copy, s.src, s.kit = (os.path.join(self.tmp.name, x) for x in ("copy", "src", "kit"))
        for d in (s.copy, s.src, s.run, os.path.join(s.kit, "tools", "modloader")):
            os.makedirs(d, exist_ok=True)
        open(os.path.join(s.kit, "tools", "modloader", "modloader.py"), "w").close()
        stamp = os.path.join(s.src, "openhod.json")   # (setup data none: the copy itself has no stamp)
        if openhod:
            open(stamp, "w").close()
        elif os.path.exists(stamp):
            os.remove(stamp)
        return s

    def test_when(self):
        key = hs_setup.QUIET_ENV
        off = {hs_setup.NO_LAST_START: "1"}   # (no game of a kit takes the mods of the copy's last start by itself)
        net = {"HOD_LISTEN": "127.0.0.1", "HOD_LOG_FULL": "1"}
        self.assertEqual(self.setup_().quiet_env(), {key: "0", **net, **off})
        self.assertEqual(self.setup_(env={key: "1"}).quiet_env(), {**net, **off})   # (the kit says what it wants)
        self.assertEqual(self.setup_(env={"HOD_LAST_START": "1"}).quiet_env(), {key: "0", **net})
        self.assertNotIn("HOD_LOG_FULL", self.setup_(env={"HOD_LOG_FULL": "0"}).quiet_env())
        self.assertEqual(self.setup_(openhod=False).quiet_env(), net)

    def test_exe_alone_and_mod_loader(self):
        key = hs_setup.QUIET_ENV
        for start in ("_start_nodata", "_start_modloader"):
            for env, want in (({}, "0"), ({key: "1"}, "1")):
                with self.assertRaises(OSError):
                    getattr(self.setup_(env=env), start)()
                self.assertEqual((self.seen[-1].get(key), self.seen[-1].get("HOD_LISTEN")), (want, "127.0.0.1"), start)

    def test_the_start_file_has_it(self):   # (the fast start and direct play read the start's env file)
        src = inspect.getsource(hs_setup.Setup._start)
        self.assertLess(src.index("env.update(self.quiet_env()"), src.index("play_chapter.py"))


class SetupModOnce(unittest.TestCase):
    """T-sense-setup-mod-once: level() and _mods_in_place() both add a kit's setup mod; the Mod Loader refuses a second
    add of an update of a mod that comes with the tools ("version N ... is in use already"), so it is added once."""

    def test_second_add_reuses_the_first(self):
        class Mods:
            def __init__(self):
                self.added = []

            def add(self, data, name=""):
                if data in self.added:   # (as hodmods.Mods.add for an update of a shipped mod at the same version)
                    raise RuntimeError("version 8 of X is in use already (this one is version 8)")
                self.added.append(data)
                return {"id": "x-mod", "status": "added"}

        class ML:
            HODMODS = Mods()

        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "x.hodmod")
            with open(f, "wb") as o:
                o.write(b"PK-fake")
            s = object.__new__(hs_setup.Setup)
            r1, again1 = s._add_mod(ML, f)
            r2, again2 = s._add_mod(ML, f)
            self.assertEqual((r1["id"], again1, again2), ("x-mod", False, True))
            self.assertIs(r1, r2)
            self.assertEqual(len(ML.HODMODS.added), 1)
            g = os.path.join(tmp, "y.hodmod")   # (another file is added on its own)
            with open(g, "wb") as o:
                o.write(b"PK-other")
            self.assertFalse(s._add_mod(ML, g)[1])
            self.assertEqual(len(ML.HODMODS.added), 2)
            with open(f, "wb") as o:   # (the same path made again with other bytes, as keep_alive's mod: added again)
                o.write(b"PK-fake-2")
            self.assertFalse(s._add_mod(ML, f)[1])
            self.assertEqual(len(ML.HODMODS.added), 3)


class PartOfOpenHoD(unittest.TestCase):
    """T-modloader-built-in-mods-leave-list: an old kit that names a mod which is part of OpenHoD now, by its id or its file, runs."""

    def test_a_kit_that_names_one(self):
        from hodlib import builtinmods
        applied, adds = [], []

        class Mods:
            store = {"voice-language": True, "hitbox-overlay": False}

            @staticmethod
            def loose_id(path):
                return os.path.splitext(os.path.basename(path))[0]

            def list(self, cfg):
                return [{"id": k, "enabled": v} for k, v in self.store.items()] + \
                    [{"id": k, "enabled": k == "collision-shapes", "built_in": True} for k in builtinmods.IDS]

            def apply(self, cfg, want, order, running=False):
                applied.append((want, order))
                self.store.update({k: v["enabled"] for k, v in want.items()})
                return []

        class ML:
            HODMODS = Mods()
            config = staticmethod(lambda: {"exe": "x"})
        import modloader
        s = object.__new__(hs_setup.Setup)
        s.proxy, s._extracted, s.lines = None, False, []
        s.s = {"mods": [{"id": "sound-heap", "settings": {"size": "64"}}, {"file": "tools/modloader/mods/collision-shapes.hodmod"},
                        {"id": "hitbox-overlay"}]}
        s.log, s._kit_path, s._gamepaths = s.lines.append, lambda: None, lambda: None
        s._add_mod = lambda ml, f: adds.append(f)
        old = (builtinmods.built_in, hs_setup.wait_packages, hs_setup._pefile, sys.modules.get("modloader.modloader"),
               getattr(modloader, "modloader", None))
        builtinmods.built_in = lambda exe: frozenset(builtinmods.IDS.values())
        hs_setup.wait_packages, hs_setup._pefile = lambda ml, cfg: ([], []), lambda: None
        sys.modules["modloader.modloader"] = modloader.modloader = ML
        try:
            on = s._mods_in_place()[3]
        finally:
            builtinmods.built_in, hs_setup.wait_packages, hs_setup._pefile = old[:3]
            for box, k, v in ((sys.modules, "modloader.modloader", old[3]), (modloader.__dict__, "modloader", old[4])):
                if v is None:
                    box.pop(k, None)
                else:
                    box[k] = v
        self.assertEqual(applied, [({"hitbox-overlay": {"enabled": True}, "voice-language": {"enabled": False}},
                                    ["hitbox-overlay", "voice-language"])])
        self.assertEqual((sorted(on), adds), (["collision-shapes", "hitbox-overlay", "sound-heap"], []))
        self.assertTrue(any("part of OpenHoD" in x for x in s.lines))


class MusicPack(unittest.TestCase):
    """T-sense-setup-music-pack: setup.music installs packs through the kit's Mod Loader before the start."""

    def test_errs(self):
        self.assertEqual(hs_setup.music_errs({}), [])
        self.assertEqual(hs_setup.music_errs({"music": [{"file": "p.hodmusic"}, {"file": "q", "package": 3}]}), [])
        for bad in ([], "p.hodmusic", [{}], [{"file": ""}], [{"file": "p", "package": 0}], [{"file": "p", "package": True}],
                    [{"file": "p", "pkg": 2}]):
            self.assertTrue(hs_setup.music_errs({"music": bad}), bad)
        self.assertTrue(hs_setup.music_errs({"music": [{"file": "p"}], "attach": True}))
        self.assertTrue(hs_setup.music_errs({"music": [{"file": "p"}], "data": "none"}))

    def test_plan_and_install_order(self):
        lines = hs_setup.plan({"copy": "game_mp", "music": [{"file": "mp.hodmusic", "package": 4}]})
        self.assertTrue(any("music pack mp.hodmusic" in x and "package 4" in x for x in lines), lines)
        calls = []

        class ML:
            @staticmethod
            def music_add(src, name):
                calls.append(("add", os.path.basename(src), name))
                return {"id": "e1"}

            @staticmethod
            def music_install(entry, package=None):
                calls.append(("install", entry, package))
                return {"package": package or 7, "warnings": []}

        s = object.__new__(hs_setup.Setup)
        s.s, s.log = {"music": [{"file": "a/mp.hodmusic", "package": 4}, {"file": "b.hodmusic"}]}, lambda m: None
        s.music(ML)
        self.assertEqual(calls, [("add", "mp.hodmusic", "mp.hodmusic"), ("install", "e1", 4),
                                 ("add", "b.hodmusic", "b.hodmusic"), ("install", "e1", None)])


class RunLogSource(unittest.TestCase):
    """T-sense-stagefp-log-line: a launch's start summary lines go to its own start.log, which a kit expects as log "start"."""

    def test_the_run_log(self):
        import hs_run
        with tempfile.TemporaryDirectory() as tmp:
            s = object.__new__(hs_setup.Setup)
            s.copy, s.run = os.path.join(tmp, "game"), os.path.join(tmp, "L1")
            self.assertEqual(s.logs()["start"], os.path.join(tmp, "L1", "start.log"))
        k = {"kit": "k", "title": "t", "setup": {"copy": "k"}, "launches": [{"id": "L1", "cases": [
            {"id": "A", "title": "t", "steps": [{"sleep": 0.1}],
             "expect": [{"log": "start", "re": r"^stage_fp\.txt: \d+ chapters, \d+ ms"}]}]}]}
        self.assertFalse([e for e in hs_run.validate(k) if "log source" in e])


if __name__ == "__main__":
    unittest.main()
