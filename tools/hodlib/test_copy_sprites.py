"""Per-copy sprite names of base-game copies (customenemies.rename_copy_sprites; docs/research/ENEMY_DLLS.md
"Per-copy sprite sets"). Run from tools/: ..\\.venv\\Scripts\\python.exe -m unittest hodlib.test_copy_sprites

Uses the player's own game data (library.GAME_DATA) for the stock sprite folders; tests that need it are skipped
without it. Nothing is written outside temporary folders."""
import json
import os
import shutil
import struct
import tempfile
import unittest

from hodlib import customenemies as ce
from hodlib import enemyproxy, library
from hodlib.sprites import Opd, Sprite

STOCK = os.path.join(library.GAME_DATA, "data", "opd", "enemy")
HAVE_GAME = os.path.isdir(os.path.join(STOCK, "zombi"))


def _copy(base, tmp, name="x"):
    t = os.path.join(tmp, name)
    shutil.copytree(ce.basegame_art_dir(base), t)
    return t


class Codes(unittest.TestCase):
    def test_unique_per_package_and_slot(self):
        seen = {}
        for pkg in range(100):
            for k in range(ce.MAX_ENEMIES):
                c = ce.sprite_code(pkg, k)
                self.assertEqual(len(c), 2)
                self.assertTrue(c.isalnum() and c == c.lower() and "_" not in c, c)
                self.assertNotIn(c, seen, (pkg, k, seen.get(c)))
                seen[c] = (pkg, k)

    def test_bad_slot_refused(self):
        for pkg, k in ((20, 10), (20, -1), (200, 0)):
            with self.assertRaises(ce.CustomEnemyError):
                ce.sprite_code(pkg, k)

    def test_name_rule(self):
        self.assertEqual(ce.copy_sprite_name("P_AXE_AM.OPD", "k0"), "k0axe_am.opd")
        self.assertEqual(ce.copy_sprite_name("c_zombi.col", "50"), "50zombi.col")
        with self.assertRaises(ce.CustomEnemyError):   # (would contain "_arc", which sub_823D2280 treats apart)
            ce.copy_sprite_name("p__arcx.opd", "ab")
        with self.assertRaises(ce.CustomEnemyError):
            ce.copy_sprite_name("ab", "cd")

    def test_main_opd_differs_across_copies(self):
        names = {ce.copy_main_opd(b, ce.sprite_code(p, k)) for b in ce.BASE_GAME_SPRITES for p in ce.SAFE_PACKAGES
                 for k in range(ce.MAX_ENEMIES)}
        self.assertEqual(len(names), len(ce.BASE_GAME_SPRITES) * len(ce.SAFE_PACKAGES) * ce.MAX_ENEMIES
                         - (ce.MAX_ENEMIES * len(ce.SAFE_PACKAGES)))   # (syoku and fu_he share the folder fu_he)


@unittest.skipUnless(HAVE_GAME, "no game data")
class Rename(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_class_round_trip(self):
        stock_names = {f.lower() for d in os.listdir(STOCK) if os.path.isdir(os.path.join(STOCK, d))
                       for f in os.listdir(os.path.join(STOCK, d))}
        for i, base in enumerate(sorted(ce.BASE_GAME_SPRITES)):
            code = ce.sprite_code(ce.SAFE_PACKAGES[i % len(ce.SAFE_PACKAGES)], i % ce.MAX_ENEMIES)
            t = _copy(base, self.tmp, base)
            before = {f: open(os.path.join(t, f), "rb").read() for f in os.listdir(t)}
            old = Opd(os.path.join(t, ce.basegame_main_opd(base)) if os.path.exists(os.path.join(t, ce.basegame_main_opd(base)))
                      else os.path.join(t, next(f for f in before if f.lower() == ce.basegame_main_opd(base).lower())))
            main = ce.rename_copy_sprites(t, base, code)
            self.assertEqual(main, ce.copy_main_opd(base, code), base)
            after = sorted(os.listdir(t))
            self.assertEqual(len(after), len(before), base)
            new = Opd(os.path.join(t, main))   # (the reader still reads it)
            self.assertEqual(len(new.frames), len(old.frames), base)
            self.assertEqual(len(new.anims), len(old.anims), base)
            olds = {(a, k): x for a, k, x in old.name_fields}
            news = {(a, k): x for a, k, x in new.name_fields}
            self.assertEqual(set(olds), set(news), base)
            for key, x in olds.items():
                y = news[key]
                self.assertEqual(len(x), len(y), (base, x, y))
                if key[1] != "label" or x.lower() == os.path.splitext(old.path)[0].rsplit(os.sep, 1)[1].lower():
                    self.assertEqual(y, ce.copy_sprite_name(x, code), base)
                else:
                    self.assertEqual(y, x, base)   # (a label naming something else: untouched)
            # the bytes outside the name fields are the same, the size too
            ob = next(v for f, v in before.items() if f.lower() == ce.basegame_main_opd(base).lower())
            nb = open(os.path.join(t, main), "rb").read()
            self.assertEqual(len(ob), len(nb))
            spans = {a + 1 + j for a, _, x in old.name_fields for j in range(len(x))}
            self.assertEqual([j for j in range(len(ob)) if ob[j] != nb[j] and j not in spans], [], base)
            # every name it holds is a file of the folder (as the game loads it: lower-case, .csr added)
            files = {f.lower() for f in after}
            for _, kind, x in new.name_fields:
                if kind != "label":
                    self.assertTrue(x.lower() in files or x.lower() + ".csr" in files, (base, x))
            renamed = [f for f in after if f not in before]
            for f in renamed:
                self.assertEqual(f, f.lower(), base)
                self.assertNotIn("_arc", f)
                self.assertTrue(f.startswith(code), (base, f))
                self.assertNotIn(f, stock_names, (base, f))   # (no stock file anywhere has this name)
            stem = main[:-4]
            for ext in ("_idx.dds", "_uv.uvb"):   # (loaded as <opd stem>_idx.dds when the class has them)
                if any(f.lower().endswith(ext) for f in before):
                    self.assertIn(stem + ext, after, base)
            # the sprite still draws (its palette and pages found by the names inside)
            s = Sprite(os.path.join(t, main))
            self.assertIsNotNone(s.col, base)
            self.assertTrue(all(p is not None for p in s.pages), base)

    def test_missing_page_refused(self):
        t = _copy("zombi", self.tmp)
        os.remove(os.path.join(t, "f_zombi.csr"))
        with self.assertRaises(ce.CustomEnemyError):
            ce.rename_copy_sprites(t, "zombi", "ab")


def _recipe(enemies):
    return {"enemies": enemies, "art": {}}


@unittest.skipUnless(HAVE_GAME, "no game data")
class Install(unittest.TestCase):
    """finalize (what Play / Install / the Mod Loader run) and the proxy's settings it leads to."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.market = os.path.join(self.tmp, "market")
        self.content = os.path.join(self.tmp, "content")
        os.makedirs(self.content)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _package(self, name, pkg, enemies):
        dst = os.path.join(self.market, name)
        os.makedirs(os.path.join(dst, "data", "enemy"))
        with open(os.path.join(dst, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
            json.dump(_recipe(enemies), f)
        return dst, ce.finalize(dst, pkg, self.content)

    @staticmethod
    def _enemy(i, base, hue):
        return {"id": "e%d" % i, "base": base, "name": "Copy %d" % i, "desc": "", "bestiary": False, "art": {"hue": hue}}

    def test_finalize_and_settings(self):
        a, out_a = self._package("lvl_a", 20, [self._enemy(0, "zombi", 300), self._enemy(1, "zombi", 120),
                                               self._enemy(2, "axe_am", 60)])
        b, out_b = self._package("lvl_b", 19, [self._enemy(0, "zombi", 200)])
        opds = []
        for dst, out, pkg in ((a, out_a, 20), (b, out_b, 19)):
            for k, o in enumerate(out):
                folder = os.path.join(dst, "data", "opd", "enemy", o["sprites"])
                self.assertEqual(o["opd"], ce.copy_main_opd(o["base"], ce.sprite_code(pkg, k)))
                self.assertTrue(os.path.isfile(os.path.join(folder, o["opd"])))
                self.assertFalse(ce.basegame_has_main_opd(folder, o["base"]))   # (no stock-named main .opd left)
                Opd(os.path.join(folder, o["opd"]))
                opds.append(o["opd"])
            inst = json.load(open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8"))["installed"]["enemies"]
            self.assertEqual([o["opd"] for o in inst], [o["opd"] for o in out])
        self.assertEqual(len(set(opds)), len(opds))   # (unique across packages and slots)
        text, notes = enemyproxy.base_clone_settings(self.market)
        lines = text.splitlines()
        for gn, opd in ((o["game_name"], o["opd"]) for o in out_a + out_b):
            i = lines.index(next(x for x in lines if x.startswith("clone %s " % gn)))
            self.assertEqual(lines[i].split()[3], "1")
            self.assertEqual(lines[i + 1], "opd %s %s" % (gn, opd))   # (right after its clone line)
        self.assertEqual(notes, [])

    def test_installed_before_gets_a_note(self):
        a, out = self._package("lvl_old", 20, [self._enemy(0, "zombi", 300)])
        # as a package installed before the renaming: stock names in its folder, no "opd" in its installed recipe
        folder = os.path.join(a, "data", "opd", "enemy", out[0]["sprites"])
        shutil.rmtree(folder)
        shutil.copytree(ce.basegame_art_dir("zombi"), folder)
        p = os.path.join(a, *ce.RECIPE.split("/"))
        r = json.load(open(p, encoding="utf-8"))
        for o in r["installed"]["enemies"]:
            o.pop("opd")
        json.dump(r, open(p, "w", encoding="utf-8"))
        text, notes = enemyproxy.base_clone_settings(self.market)
        self.assertIn("clone %s 0 1 -" % out[0]["game_name"], text)
        self.assertNotIn("opd ", text)
        self.assertEqual(len(notes), 1)
        self.assertIn("install its level again so it keeps its own look beside stock enemies", notes[0])

    def test_wrong_opd_name_not_written(self):
        a, out = self._package("lvl_bad", 20, [self._enemy(0, "zombi", 300)])
        p = os.path.join(a, *ce.RECIPE.split("/"))
        r = json.load(open(p, encoding="utf-8"))
        r["installed"]["enemies"][0]["opd"] = "../../x.opd"
        json.dump(r, open(p, "w", encoding="utf-8"))
        text, notes = enemyproxy.base_clone_settings(self.market)
        self.assertIsNone(text)   # (nothing else of its own: no line at all)
        self.assertEqual(len(notes), 1)

    def test_boss_settings_poke_lines(self):
        """Boss settings (customenemies.BASE_GAME_BOSSES): "poke" lines after a clone line with nothing else."""
        ens = [{"id": "g0", "base": "fafni", "name": "Gergoth (mini-boss)", "boss": False, "floor_break": False},
               {"id": "d1", "base": "dula00", "name": "Dullahan boss", "boss": True},
               {"id": "p2", "base": "puppet", "name": "Puppet", "boss": True},   # (as its base: nothing)
               {"id": "z3", "base": "zombi", "name": "Zombie", "boss": False},   # (as its base: nothing)
               {"id": "z4", "base": "zombi", "name": "Zombie boss", "boss": True}]   # (kept, but not on bossbyte.ALLOW:
        _, out = self._package("lvl_boss", 20, ens)                                  # no poke, normal HP)
        inst = json.load(open(os.path.join(self.market, "lvl_boss", *ce.RECIPE.split("/")), encoding="utf-8"))["installed"]["enemies"]
        self.assertEqual([(o.get("boss"), o.get("floor_break")) for o in inst],
                         [(False, False), (True, None), (None, None), (None, None), (True, None)])
        text, notes = enemyproxy.base_clone_settings(self.market)
        lines = text.splitlines()
        g, d = out[0]["game_name"], out[1]["game_name"]
        i = lines.index("clone %s 0 0 -" % g)
        self.assertEqual(lines[i + 1:i + 3], ["poke %s EC 00" % g, "poke %s F3C1 01" % g])
        i = lines.index("clone %s 0 0 -" % d)
        self.assertEqual(lines[i + 1], "poke %s EC 01" % d)
        self.assertFalse(any(out[k]["game_name"] in ln for k in (2, 3, 4) for ln in lines))
        self.assertEqual(notes, [])
        with self.assertRaises(ce.CustomEnemyError):   # (data only)
            ce.check_project({"custom_enemies": [{"id": "x", "base": "death", "gravity": 2}]})

    def test_room_boss_copies_always_get_a_line(self):
        """A plain Gergoth, Menace or Brauner copy (no setting of its own) gets a bare clone line: the proxy's factory
        runs its RoomScope (enemyproxy.ALWAYS_LINE_BASES; B-tools-baseclones-filter: the pre-filter let only Dracula
        through, so these got no line). A plain Puppet Master copy still gets none."""
        ens = [{"id": "f0", "base": "fafni", "name": "Gergoth copy"}, {"id": "l1", "base": "last", "name": "Menace copy"},
               {"id": "b2", "base": "brau", "name": "Brauner copy"}, {"id": "p3", "base": "puppet", "name": "Puppet copy"}]
        _, out = self._package("lvl_rooms", 20, ens)
        text, notes = enemyproxy.base_clone_settings(self.market)
        lines = text.splitlines()
        for o in out[:3]:
            self.assertIn("clone %s 0 0 -" % o["game_name"], lines)
            self.assertFalse(any(ln.split()[1:2] == [o["game_name"]] for ln in lines if not ln.startswith("clone ")))
        self.assertFalse(any(out[3]["game_name"] in ln for ln in lines))
        self.assertEqual(notes, [])

    def test_astarte_needs_pyramid(self):
        """Astarte's record is the Pyramid Map Pack's (customenemies.BASE_GAME_DLC): without it, a clear error."""
        self.assertEqual(ce.missing_dlc(["asyu", "zombi"], self.content), ["Pyramid Map Pack"])
        with self.assertRaises(ce.CustomEnemyError) as cm:
            self._package("lvl_asyu0", 20, [{"id": "a0", "base": "asyu", "name": "Astarte", "bestiary": False}])
        self.assertIn("Pyramid", str(cm.exception))

    @unittest.skipUnless(1 in ce.package_folders(library.CONTENT), "no Pyramid Map Pack")
    def test_astarte_and_dracula_copies(self):
        """Astarte: her own values from the DLC record; Dracula: base values (BASE_GAME_BASE_STATS), no bestiary entry,
        and always a clone line (the proxy's net-id block); mini-bosses get the EC 00 poke."""
        self.content = library.CONTENT
        ens = [{"id": "a0", "base": "asyu", "name": "Astarte copy", "hp": 1234, "bestiary": False},
               {"id": "a1", "base": "asyu", "name": "Astarte (mini-boss)", "boss": False, "bestiary": False},
               {"id": "x2", "base": "x1dr00", "name": "Dracula copy", "hp": 1234, "attack": 99, "bestiary": True},
               {"id": "x3", "base": "x1dr00", "name": "Dracula (mini-boss)", "boss": False, "bestiary": False}]
        dst, out = self._package("lvl_ad", 20, ens)
        recs = ce.read_records(os.path.join(dst, "data", "enemy", "EnemyParam20.dat"))
        base_a, _ = ce.basegame_record("asyu", folders=ce.package_folders(library.CONTENT))
        base_x, _ = ce.basegame_record("x1dr00")
        v = [ce.record_values(r) for r in recs]
        self.assertEqual(v[0]["hp"], 1234)
        self.assertEqual(v[1]["hp"], ce.record_values(base_a)["hp"])
        for k in (2, 3):
            self.assertEqual({s: v[k][s] for s in ce.FIELDS}, {s: ce.record_values(base_x)[s] for s in ce.FIELDS})
            self.assertFalse(v[k]["bestiary"])
        text, notes = enemyproxy.base_clone_settings(self.market)
        lines = text.splitlines()
        a0, a1, x2, x3 = (o["game_name"] for o in out)
        self.assertFalse(any(a0 in ln for ln in lines))   # (as its base: nothing)
        i = lines.index("clone %s 0 0 -" % a1)
        self.assertEqual(lines[i + 1], "poke %s EC 00" % a1)
        self.assertIn("clone %s 0 0 -" % x2, lines)
        self.assertFalse(any(ln.startswith("poke %s " % x2) for ln in lines))
        i = lines.index("clone %s 0 0 -" % x3)
        self.assertEqual(lines[i + 1], "poke %s EC 00" % x3)
        self.assertEqual(notes, [])


class MirrorRows(unittest.TestCase):
    """The Ectoplasm's blob alternates between palette rows 7 and 8: a colour set on one is set on the other."""

    def test_mirror_rows(self):
        got = ce.mirror_rows({"7:3": "#ff0000", "8:4": "#00ff00", "7:5": "#111111", "8:5": "#222222", "2:1": "#333333"}, (7, 8))
        self.assertEqual(got, {"7:3": "#ff0000", "8:3": "#ff0000", "8:4": "#00ff00", "7:4": "#00ff00", "7:5": "#111111",
                               "8:5": "#222222", "2:1": "#333333"})   # (both set: kept; other rows: left alone)
        self.assertEqual(ce.mirror_rows(None, (7, 8)), {})

    def test_recolor_col_mirrors(self):
        data = bytes(0x20) + bytes([0x1F, 0, 0, 0]) * 0 + bytes([0]) * (4 * 16 * 10)
        data = bytearray(data)
        data[0x1F] = 2   # (5-bit bank)
        art = {"colors": {"7:3": "#ff0000"}}
        plain = ce.recolor_col(bytes(data), art)
        both = ce.recolor_col(bytes(data), art, mirror=ce.BASE_GAME_PAL_MIRROR["fu_he"])
        at = lambda d, row, i: tuple(d[0x20 + 4 * (row * 16 + i):0x20 + 4 * (row * 16 + i) + 3])
        self.assertEqual(at(plain, 7, 3), (0, 0, 31))   # (B, G, R)
        self.assertEqual(at(plain, 8, 3), (0, 0, 0))
        self.assertEqual(at(both, 7, 3), at(both, 8, 3))
        self.assertEqual(at(both, 8, 3), (0, 0, 31))
        self.assertEqual(ce.recolor_col(bytes(data), art, overrides=False, mirror=(7, 8)), ce.recolor_col(bytes(data), art, overrides=False))

    def test_classes(self):
        self.assertEqual(ce.BASE_GAME_PAL_MIRROR["fu_he"], (7, 8))
        self.assertEqual(ce.BASE_GAME_PAL_MIRROR["syoku"], (7, 8))   # (it draws with the Ectoplasm's sprites)


class CloneNames(unittest.TestCase):
    """A clone's own sprite names (clone_sprite_name; C-em-quick-variants, 2026-12-12: a recoloured clone placed after
    its plain source drew with the source's palette, the game keying sprite files by bare name)."""

    def test_name_rule(self):
        self.assertEqual(ce.clone_sprite_name("p_FCskl.opd", "DLL_XFXQ9"), "pxfxq9l.opd")
        self.assertEqual(ce.clone_sprite_name("c_FCarmor.col", "DLL_aNTV5"), "cantv5mor.col")
        self.assertEqual(ce.clone_sprite_name("f_FCskl", "DLL_XFXQ9"), "fxfxq9l")   # (a page named without .csr)
        self.assertEqual(ce.clone_sprite_name("p_abcd.opd", "DLL_XFXQ9"), "pxfxq9.opd")   # (a six-character stem)
        for name in ("p_abc.opd", "ab", "_abcdefg.opd"):
            self.assertIsNone(ce.clone_sprite_name(name, "DLL_XFXQ9"), name)
        self.assertIsNone(ce.clone_sprite_name("p_FCskl.opd", "DLL_FCskl!"))
        self.assertIsNone(ce.clone_sprite_name("p_FCab_arc.opd", "DLL_XFXQ9"))   # (would hold "_arc")
        # the same in every package (a clone's game name only flips the case of its letters), never a '_' second
        # character (stock names are "x_..."), and two clones never share one
        self.assertEqual(ce.clone_sprite_name("p_FCskl.opd", "DLL_xfXq9"), "pxfxq9l.opd")
        self.assertNotEqual(ce.clone_sprite_name("p_FCskl.opd", "DLL_ANTV5"), ce.clone_sprite_name("p_FCskl.opd", "DLL_XFXQ9"))

    def test_main_opd_found(self):
        img = b"\0" * 8 + b"data/enemy/DLL_FCarmor/p_FCarmor.opd\0data/enemy/DLL_FCcommon/p_FCcommon.opd\0"
        self.assertEqual(ce.clone_main_opd(img, "DLL_FCarmor"), "p_FCarmor.opd")
        self.assertIsNone(ce.clone_main_opd(img, "DLL_FCskl"))

    def test_rename_folder(self):
        """A synthetic folder: the .opd's palette and page names patched, files renamed, nothing else touched."""
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            class FakeOpd:   # (sprites.Opd's name_fields: (offset of the length byte, kind, text))
                def __init__(self, path):
                    data = open(path, "rb").read()
                    self.name_fields = [(data.index(b"c_FCskl.col") - 1, "palette", "c_FCskl.col"),
                                        (data.index(b"p_FCskl\0") - 1, "label", "p_FCskl"),
                                        (data.index(b"f_FCskl.csr") - 1, "page", "f_FCskl.csr")]
                    calls.append(path)

            blob = b"HEAD\x0bc_FCskl.col\0\x07p_FCskl\0\x0bf_FCskl.csr\0TAIL"
            for f, b in (("p_FCskl.opd", blob), ("c_FCskl.col", b"COL"), ("f_FCskl.csr", b"CSR"), ("x.col", b"X")):
                open(os.path.join(tmp, f), "wb").write(b)
            import hodlib.sprites as sp
            orig = sp.Opd
            sp.Opd = FakeOpd
            try:
                self.assertEqual(ce.rename_clone_sprites(tmp, "DLL_XFXQ9", "p_FCskl.opd"), "pxfxq9l.opd")
            finally:
                sp.Opd = orig
            self.assertEqual(sorted(os.listdir(tmp)), ["cxfxq9l.col", "fxfxq9l.csr", "pxfxq9l.opd", "x.col"])
            self.assertEqual(open(os.path.join(tmp, "pxfxq9l.opd"), "rb").read(),
                             b"HEAD\x0bcxfxq9l.col\0\x07pxfxq9l\0\x0bfxfxq9l.csr\0TAIL")
            self.assertEqual(open(os.path.join(tmp, "cxfxq9l.col"), "rb").read(), b"COL")
            # a name too short to rename: the set keeps the stock names, the DLL's path too (clone_image)
            self.assertIsNone(ce.rename_clone_sprites(tmp, "DLL_XFXQ9", "p_ab.opd"))


def _dlc_folders():
    try:
        return ce.package_folders(library.CONTENT)
    except Exception:  # noqa: BLE001  (no content folder on this PC)
        return {}


@unittest.skipUnless(_dlc_folders(), "no DLC content")
class CloneDlc(unittest.TestCase):
    """Every DLC base the player owns: the clone's DLL names its own .opd, and its folder renamed to match draws."""

    def test_every_dlc_base(self):
        from hodlib import enemyclone
        folders = _dlc_folders()
        done, unnamed = 0, []
        with tempfile.TemporaryDirectory() as tmp:
            for base in sorted(ce.BASES):
                try:
                    _, dlc = ce.base_record(base, folders)
                except ce.CustomEnemyError:
                    continue
                dll = os.path.join(dlc, "dll", "enemy", base + ".dll")
                folder0 = ce.BASES[base][1][0]
                src = os.path.join(dlc, "data", "enemy", folder0)
                if not os.path.exists(dll) or not os.path.isdir(src):
                    continue
                main = ce.clone_main_opd(enemyclone.unpack(dll), folder0)
                if not main:   # (a DLL that builds its path another way, as Beelzebub's: it keeps the stock names)
                    unnamed.append(base)
                    continue
                xex = ce.clone_image(base, "DLL_QZ7XK", 0x86000000, dll, base)
                t = os.path.join(tmp, "x%d" % done)
                p = os.path.join(tmp, "c.dll")
                with open(p, "wb") as f:
                    f.write(xex)
                img = enemyclone.unpack(p)
                new = ce.clone_sprite_name(main, "DLL_QZ7XK")
                self.assertEqual(ce.clone_main_opd(img, "DLL_QZ7XK"), new or main, base)   # (the DLL's path)
                shutil.copytree(src, t)
                got = ce.rename_clone_sprites(t, "DLL_QZ7XK", main)
                self.assertEqual(got, new, base)
                if new:
                    s = Sprite(os.path.join(t, new))
                    self.assertIsNotNone(s.col, base)
                    self.assertTrue(all(p is not None for p in s.pages), base)
                    for _, kind, x in Opd(os.path.join(t, new)).name_fields:   # (its palette and pages renamed too)
                        if kind != "label":
                            self.assertEqual(x, ce.clone_sprite_name(x, "DLL_QZ7XK") or x, (base, x))
                            self.assertNotEqual(x[1:2], "_", (base, x))
                    self.assertFalse(any(f.lower() == main.lower() for f in os.listdir(t)), base)
                done += 1
        self.assertGreater(done, 3 * len(unnamed), unnamed)


class GameFolderForArt(unittest.TestCase):
    """The from-scratch art lookup uses the game folder it is given (the Mod Loader's), not only this PC's editor game."""

    def test_art_folder_uses_given_game(self):
        from hodlib.scratch import ownedit, ownkind
        with tempfile.TemporaryDirectory() as tmp:
            self.assertRaises(ownedit.OwnEditError, ownedit.art_folder, "zombi", None, tmp)   # (no folder there)
            want = os.path.join(tmp, "data", "opd", "enemy", ce.BASE_GAME_SPRITES["zombi"])
            os.makedirs(want)
            self.assertEqual(ownedit.art_folder("zombi", None, tmp), want)
            ownkind.need_game_here("zombi", "x", None, tmp)   # (found: no error)
            with self.assertRaises(ce.CustomEnemyError):
                ownkind.need_game_here("zombi", "x", None, os.path.join(tmp, "elsewhere"))


if __name__ == "__main__":
    unittest.main()
