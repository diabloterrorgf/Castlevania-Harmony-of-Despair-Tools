"""Per-copy sprite names of base-game copies (customenemies.rename_copy_sprites; docs/research/ENEMY_DLLS.md
"Per-copy sprite sets"). Run from tools/: ..\\.venv\\Scripts\\python.exe -m unittest hodlib.test_copy_sprites
(or .venv/Scripts/python.exe -I tools/hodlib/test_copy_sprites.py from the root)

Uses the player's own game data (library.GAME_DATA) for the stock sprite folders; tests that need it are skipped
without it. Nothing is written outside temporary folders."""
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import customenemies as ce  # noqa: E402
from hodlib import enemyproxy, library  # noqa: E402
from hodlib.sprites import Opd, Sprite  # noqa: E402
from hodlib import gamefiles  # noqa: E402
OLD = gamefiles.use_test_game()   # (OpenHoD's rules; the stock build's with run_all_tests.py --old-build)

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

    def test_places_past_the_10th(self):
        seen = {ce.sprite_code(p, k) for p in range(100) for k in range(ce.MAX_ENEMIES)}
        two, n = {c[0] for c in seen}, len(seen)
        for pkg in range(100):
            for k in range(ce.MAX_ENEMIES, ce.MAX_ENEMIES_OPENHOD):
                c = ce.sprite_code(pkg, k)
                self.assertTrue(len(c) == 3 and c.isalnum() and c == c.lower() and c[0] not in two, c)
                seen.add(c)
                n += 1
        self.assertEqual(len(seen), n)
        for name in ("zombi.190", "zombi.1912", "YA_SK7.9998"):
            base, pkg, k = ce.basegame_parts(name)
            self.assertEqual(ce.basegame_name(base, pkg, k), name)
            self.assertTrue(ce.BASE_GAME_FOLDER_RE.match("data/opd/enemy/" + ce.basegame_folder(name) + "/x.opd"))
        for name in ("zombi.19", "zombi.1901", "zombi.19x"):
            self.assertIsNone(ce.basegame_parts(name))

    def test_bad_slot_refused(self):
        for pkg, k in ((20, ce.MAX_ENEMIES_OPENHOD), (20, -1), (200, ce.MAX_ENEMIES_OPENHOD), (200, -1), (9999, 0)):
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

    def test_300_copies(self):
        """T-recomp-fork-nolimit-base-clones: 300 copies in 4 levels of 75 on an OpenHoD build with FORK_COPIES_FEATURE, each
        with its own colours, AI and UUID: every one has its record, its own sprite names and its own settings lines, and
        nothing is left out. Without the feature the same level is refused."""
        bases, per, pkgs = ("zombi", "axe_am", "nirus"), 75, (20, 19, 21, 99)
        script = "state a:\n    wait %d\n"

        def enemy(p, k):
            e = self._enemy(k, bases[k % 3], (p * per + k) % 359 + 1)
            e["ai"] = {"mode": "extend", "level": "script", "script": script % (p * per + k + 1)}
            return e

        with mock.patch.object(ce, "target_is_openhod", lambda: True), \
                mock.patch.object(ce, "copies_anywhere", lambda: True):
            made = []
            for p, pkg in enumerate(pkgs):
                listed = [enemy(p, k) for k in range(per)]
                self.assertEqual([e["id"] for e in ce.slot_order(ce.check_project({"custom_enemies": listed})[0])],
                                 [e["id"] for e in listed])
                dst, out = self._package("lvl_%d" % pkg, pkg, listed)
                recs = ce.read_records(os.path.join(dst, "data", "enemy", "EnemyParam%02d.dat" % pkg))
                self.assertEqual([ce.record_name(r) for r in recs], [o["game_name"] for o in out])
                self.assertEqual([o["game_name"] for o in out],
                                 ["%s.%02d%d" % (bases[k % 3], pkg, k) for k in range(per)])
                for k, o in enumerate(out):
                    folder = os.path.join(dst, "data", "opd", "enemy", o["sprites"])
                    self.assertEqual(sorted(x for x in os.listdir(folder) if x.lower() == o["opd"]), [o["opd"]])
                    made.append((o, folder, ce.sprite_code(pkg, k)))
                with open(os.path.join(dst, "editor_project.json"), "w", encoding="utf-8") as f:
                    json.dump({"uuid": "11111111-1111-4111-8111-%012d" % pkg, "stage": "stage%02d_00" % pkg, "custom_enemies": [
                        {"id": "e%d" % k, "uuid": "22222222-2222-4222-8222-%012d" % (p * per + k)} for k in range(per)]}, f)
            self.assertEqual(len(made), 300)
            files = [f.lower() for _, folder, _ in made for f in os.listdir(folder)]
            self.assertEqual(len(set(files)), len(files))   # (the game keys sprites by bare file name: no two alike)
            self.assertEqual(len({o["game_name"] for o, _, _ in made}), 300)
            text, notes = enemyproxy.base_clone_settings(self.market, uuids=True, any_number=True)
        self.assertEqual(notes, [])
        lines = text.splitlines()
        self.assertEqual(sum(x.startswith("clone ") for x in lines), 300)
        programs = set()
        for n, (o, _, _) in enumerate(made):
            gn = o["game_name"]
            i = lines.index(next(x for x in lines if x.startswith("clone %s " % gn)))
            w = lines[i].split()
            self.assertEqual(w[2:4], ["1", "1"])
            programs.add(w[4])
            self.assertEqual(lines[i + 1], "uuid %s 22222222-2222-4222-8222-%012d" % (gn, n))
            self.assertEqual(lines[i + 2], "opd %s %s" % (gn, o["opd"]))
        self.assertEqual(len(programs), 300)   # (each its own AI)
        # the same levels for a build without the feature: each one's first 10, the others named in a note
        with mock.patch.object(ce, "target_is_openhod", lambda: True), \
                mock.patch.object(ce, "copies_anywhere", lambda: False):
            text, notes = enemyproxy.base_clone_settings(self.market, uuids=True)
            names = [x.split()[1] for x in text.splitlines() if x.startswith("clone ")]
            self.assertEqual(len(names), 40)   # (each level's first 10)
            self.assertTrue(all(ce.basegame_parts(x)[2] < ce.MAX_ENEMIES for x in names))
            self.assertEqual(len(notes), 4)   # (one note per level, naming the rest)
            self.assertTrue(all(any(o["game_name"] in x for x in notes) for o, _, _ in made if o["game_name"] not in names))
            with self.assertRaises(ce.CustomEnemyError):
                ce.slot_order(ce.check_project({"custom_enemies": [enemy(0, k) for k in range(per)]})[0])
            with self.assertRaises(ce.CustomEnemyError):
                self._package("lvl_old", 22, [enemy(0, k) for k in range(per)])

    def test_uuid_lines_for_openhod(self):
        """T-recomp-fork-uuid-tools: with uuids on, the clone's line group gets "uuid <game name> <uuid>" right after its
        clone line (from the level's editor_project.json); off (the HoD proxy), the file is exactly as before."""
        a, out = self._package("lvl_u", 20, [self._enemy(0, "zombi", 300), self._enemy(1, "zombi", 120)])
        u0 = "22222222-2222-4222-8222-222222222222"
        with open(os.path.join(a, "editor_project.json"), "w", encoding="utf-8") as f:
            json.dump({"uuid": "11111111-1111-4111-8111-111111111111", "stage": "stage20_00", "custom_enemies": [
                {"id": "e0", "uuid": u0}, {"id": "e1"}]}, f)
        plain, _ = enemyproxy.base_clone_settings(self.market)
        withids, _ = enemyproxy.base_clone_settings(self.market, uuids=True)
        self.assertNotIn("uuid ", plain)
        lines = withids.splitlines()
        i = lines.index(next(x for x in lines if x.startswith("clone %s " % out[0]["game_name"])))
        self.assertEqual(lines[i + 1], "uuid %s %s" % (out[0]["game_name"], u0))
        self.assertEqual(sum(x.startswith("uuid ") for x in lines), 1)   # (e1 has none: the fork derives its uuid)
        self.assertEqual([x for x in lines if not x.startswith("uuid ")], plain.splitlines())

    def test_plain_copy_gets_its_uuid(self):
        """B-tools-base-copy-uuid: a copy with nothing of its own gets a clone line for its UUID alone, only with uuids on; it
        never takes a place from a copy that has settings."""
        uid = "33333333-3333-4333-8333-%012d"
        inst = [{"id": "e%d" % i, "basegame": True, "game_name": ce.basegame_name("zombi", 21, i)} for i in range(3)]
        d = os.path.join(self.market, "lvl_p")
        os.makedirs(os.path.join(d, os.path.dirname(ce.RECIPE)))
        with open(os.path.join(d, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
            json.dump({"enemies": [{"id": "e%d" % i, "name": "Plain %d" % i, "base": "zombi", "gravity": 0.5 if i == 2 else None}
                                   for i in range(3)],
                       "installed": {"enemies": [dict(o, gravity=0.5) if o["id"] == "e2" else o for o in inst]}}, f)
        with open(os.path.join(d, "editor_project.json"), "w", encoding="utf-8") as f:
            json.dump({"uuid": "11111111-1111-4111-8111-111111111112", "stage": "stage21_00", "custom_enemies": [
                {"id": "e0", "uuid": uid % 0}, {"id": "e1"}, {"id": "e2", "uuid": uid % 2}]}, f)
        names = [o["game_name"] for o in inst]
        plain, _ = enemyproxy.base_clone_settings(self.market)
        self.assertEqual(plain.splitlines()[2:], ["clone %s 0 0 -" % names[2], "gravity %s 0.50" % names[2]])
        own = ["clone %s 0 0 -" % names[2], "uuid %s %s" % (names[2], uid % 2), "gravity %s 0.50" % names[2]]
        text, notes = enemyproxy.base_clone_settings(self.market, uuids=True)
        self.assertEqual(text.splitlines()[2:], own + ["clone %s 0 0 -" % names[0], "uuid %s %s" % (names[0], uid % 0)])
        self.assertEqual(notes, [])   # (e1 has no UUID of its own: no line)
        with mock.patch.object(enemyproxy, "MAX_BASE_CLONES", 1):
            text, notes = enemyproxy.base_clone_settings(self.market, uuids=True)
        self.assertEqual(text.splitlines()[2:], own)
        self.assertEqual(len(notes), 1)
        self.assertIn(names[0], notes[0])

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


@unittest.skipUnless(_dlc_folders(), "no DLC content")
class DlcVariantNames(unittest.TestCase):
    """B-em-dlc-variant-colours: a recoloured DLC variant's folder also holds its main set under names of its own
    (dlc_sprite_set), and baseclones.txt gets its "dlcopd" line."""

    def test_every_dlc_base(self):
        folders = _dlc_folders()
        done = 0
        with tempfile.TemporaryDirectory() as tmp:
            for i, base in enumerate(sorted(ce.BASES)):
                try:
                    _, dlc = ce.base_record(base, folders)
                except ce.CustomEnemyError:
                    continue
                dll = os.path.join(dlc, "dll", "enemy", base + ".dll")
                folder0 = ce.BASES[base][1][0]
                src = os.path.join(dlc, "data", "enemy", folder0)
                if not os.path.exists(dll) or not os.path.isdir(src):
                    continue
                t = os.path.join(tmp, "p%d" % i, folder0)
                shutil.copytree(src, t)
                before = sorted(os.listdir(t))
                made = {}
                got = ce.dlc_sprite_set(t, dll, folder0, ce.sprite_code(20, i % ce.MAX_ENEMIES), base, made)
                if got is None:   # (no main .opd in the DLL, as Beelzebub's: the stock names only, nothing added)
                    self.assertEqual(sorted(os.listdir(t)), before, base)
                    continue
                main, own = got
                self.assertEqual(len(own), len(main), base)
                self.assertEqual(own, own.lower(), base)
                self.assertNotEqual(own, main.lower(), base)
                self.assertTrue(set(before) <= set(os.listdir(t)), base)   # (the stock-named files stay)
                s = Sprite(os.path.join(t, own))
                self.assertTrue(all(p is not None for p in s.pages), base)
                for _, kind, x in Opd(os.path.join(t, own)).name_fields:   # (its palette and pages: the new names)
                    if kind != "label":
                        self.assertTrue(any(f == x.lower() or f == x.lower() + ".csr" for f in os.listdir(t)), (base, x))
                        self.assertNotIn(x, before, (base, x))
                self.assertIs(ce.dlc_sprite_set(t, dll, folder0, "zz", base, made), got)   # (once per set)
                done += 1
        self.assertGreater(done, 3)

    def test_finalize_and_line(self):
        folders = _dlc_folders()
        try:
            ce.base_record("DLL_FCskl", folders)
        except ce.CustomEnemyError:
            self.skipTest("no Origins pack")
        with tempfile.TemporaryDirectory() as tmp:
            market = os.path.join(tmp, "market")
            dst = os.path.join(market, "lvl")
            os.makedirs(os.path.join(dst, "data", "enemy"))
            stale = os.path.join(dst, "data", "enemy", "DLL_FCskl")
            os.makedirs(stale)
            open(os.path.join(stale, "zzfcskl.opd"), "wb").close()   # (an earlier install's own-named set: goes)
            en = [{"id": "e%d" % k, "base": "DLL_FCskl", "name": "Skel %d" % k, "desc": "", "bestiary": False}
                  for k in range(2)]
            with open(os.path.join(dst, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
                json.dump({"enemies": en, "art": {"DLL_FCskl": {"hue": 120}}}, f)
            out = ce.finalize(dst, 20, library.CONTENT)
            own = ce.copy_sprite_name("p_FCskl.opd", ce.sprite_code(20, 0))
            for o in out:
                self.assertEqual((o["dlc_folder"], o["dlc_main"], o["dlc_opd"]), ("DLL_FCskl", "p_FCskl.opd", own))
            names = os.listdir(stale)
            self.assertIn(own, names)
            self.assertIn("p_FCskl.opd", names)
            self.assertNotIn("zzfcskl.opd", names)
            got = enemyproxy.dlc_sprite_variants(market)
            self.assertEqual(got, [("lvl", o["game_name"], "DLL_FCskl", "p_FCskl.opd", own) for o in out])
            text, notes = enemyproxy.base_clone_settings(market)
            lines = text.splitlines()
            self.assertEqual(lines[1], "engine %d" % enemyproxy.EXE_ENGINE)
            self.assertEqual(lines[2:], ["dlcopd %s DLL_FCskl p_FCskl.opd %s" % (o["game_name"], own) for o in out])
            self.assertEqual(notes, [])
            os.remove(os.path.join(stale, own))   # (its file gone: no line, the stock-named recoloured set as before)
            self.assertEqual(enemyproxy.dlc_sprite_variants(market), [])
            self.assertEqual(enemyproxy.base_clone_settings(market), (None, []))

    def test_no_colours_no_set(self):
        folders = _dlc_folders()
        try:
            ce.base_record("DLL_FCskl", folders)
        except ce.CustomEnemyError:
            self.skipTest("no Origins pack")
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "market", "lvl")
            os.makedirs(os.path.join(dst, "data", "enemy"))
            with open(os.path.join(dst, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
                json.dump({"enemies": [{"id": "e0", "base": "DLL_FCskl", "name": "Skel", "desc": "", "bestiary": False}],
                           "art": {}}, f)
            out = ce.finalize(dst, 20, library.CONTENT)
            self.assertNotIn("dlc_opd", out[0])


_REAL_REUSE = ce.proxy_reuses_dlc_modules   # (before any test patches it)


class StockBesideVariant(unittest.TestCase):
    """B-em-dlc-stock-beside-variant: an official DLC enemy placed beside a plain copy of it is refused (the runtime
    would load the same fixed-address module twice and crash); a clone, another base or the copy alone is fine."""

    def _project(self, enemies, placed, spawners=()):
        d = {"enemies": [{"x": 0, "y": 0, "name": n, "flags": 0, "params": "0" * 16} for n in placed],
             "spawners": [{"name": n} for n in spawners]}
        return {"custom_enemies": enemies, "enemy_art": {}, "normal": d, "hard": {"enemies": [], "spawners": []}}

    V = {"id": "v", "base": "DLL_FCskl", "name": "Red Skeleton", "desc": "", "bestiary": False}

    def setUp(self):   # (a game without dlc-module-reuse, by the tools' proxy or the build's own feature: the guard refuses)
        for name, no in (("proxy_reuses_dlc_modules", lambda proxy=None: False), ("target_is_openhod", lambda: False)):
            p = mock.patch.object(ce, name, no)
            p.start()
            self.addCleanup(p.stop)

    def test_refused(self):
        for placed, spawners in ((["DLL_FCskl", "@v"], ()), (["dll_fcskl", "@v"], ()), (["@v"], ["DLL_FCskl"])):
            with self.assertRaises(ce.CustomEnemyError) as cm:
                ce.check_project(self._project([dict(self.V)], placed, spawners))
            self.assertIn("clone", str(cm.exception))

    def test_allowed(self):
        ce.check_project(self._project([dict(self.V)], ["@v", "DLL_FCzombi"]))   # (another base)
        ce.check_project(self._project([dict(self.V), dict(self.V, id="w")], ["@v", "@w"]))   # (two copies, one package)
        ce.check_project({"custom_enemies": [dict(self.V)], "enemy_art": {}})   # (no placements: the recipe alone)
        ce.check_project(self._project([], ["DLL_FCskl"]))   # (the official enemy alone)

    def test_allowed_with_reuse_proxy(self):
        """A tools' proxy with dlc-module-reuse (hodproxy/dlcreuse.h) lets the stock enemy beside its copy through."""
        with mock.patch.object(ce, "proxy_reuses_dlc_modules", lambda proxy=None: True), \
                mock.patch.object(ce, "target_is_openhod", lambda: False):
            ce.check_project(self._project([dict(self.V)], ["DLL_FCskl", "@v"]))
            ce.check_project(self._project([dict(self.V)], ["@v"], ["DLL_FCskl"]))

    def test_refused_on_openhod(self):
        """An OpenHoD target gets no HoD proxy: a build without the dlc-module-reuse feature is refused even with the
        reuse proxy."""
        with mock.patch.object(ce, "proxy_reuses_dlc_modules", lambda proxy=None: True), \
                mock.patch.object(ce, "target_is_openhod", lambda: True), \
                mock.patch.object(ce, "fork_reuses_dlc_modules", lambda: False):
            with self.assertRaises(ce.CustomEnemyError) as cm:
                ce.check_project(self._project([dict(self.V)], ["DLL_FCskl", "@v"]))
            self.assertIn("OpenHoD", str(cm.exception))
            ce.check_project(self._project([dict(self.V)], ["@v", "DLL_FCzombi"]))   # (another base: fine)

    def test_allowed_on_openhod_with_feature(self):
        """An OpenHoD build whose stamp lists dlc-module-reuse (T-recomp-fork-dlc-module-reuse) shares the module
        itself: allowed with no HoD proxy; the tools' proxy does not count for OpenHoD."""
        with mock.patch.object(ce, "proxy_reuses_dlc_modules", lambda proxy=None: False), \
                mock.patch.object(ce, "target_is_openhod", lambda: True), \
                mock.patch.object(ce, "fork_reuses_dlc_modules", lambda: True):
            ce.check_project(self._project([dict(self.V)], ["DLL_FCskl", "@v"]))
        with mock.patch.object(ce, "proxy_reuses_dlc_modules", lambda proxy=None: True), \
                mock.patch.object(ce, "target_is_openhod", lambda: False), \
                mock.patch.object(ce, "fork_reuses_dlc_modules", lambda: True):
            ce.check_project(self._project([dict(self.V)], ["DLL_FCskl", "@v"]))
        with mock.patch.object(ce, "proxy_reuses_dlc_modules", lambda proxy=None: False), \
                mock.patch.object(ce, "target_is_openhod", lambda: False), \
                mock.patch.object(ce, "fork_reuses_dlc_modules", lambda: True):
            with self.assertRaises(ce.CustomEnemyError):   # (the older PC build: only the proxy counts)
                ce.check_project(self._project([dict(self.V)], ["DLL_FCskl", "@v"]))

    def test_fork_feature_read(self):
        """fork_reuses_dlc_modules asks the target build's stamp for the feature."""
        from hodlib import enemyproxy, toolcaps
        seen = []
        with mock.patch.object(toolcaps, "tool_exe", lambda: "X:/g/harmonyrecomp.exe"), \
                mock.patch.object(enemyproxy, "fork_has_feature",
                                  lambda exe, name: seen.append(name) or name == "dlc-module-reuse"):
            self.assertTrue(ce.fork_reuses_dlc_modules())
        self.assertEqual(seen, ["dlc-module-reuse"])
        with mock.patch.object(toolcaps, "tool_exe", lambda: None):
            self.assertFalse(ce.fork_reuses_dlc_modules())

    def test_reuse_mark(self):
        """proxy_reuses_dlc_modules reads the proxy file: the hub's variable and the feature id with its NUL."""
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "dxgi.dll")
            for body, want in ((b"x HOD_FEATURES\0 dlc-module-reuse\0 y", True), (b"HOD_FEATURES dlc-module-reuse-x", False),
                               (b"dlc-module-reuse\0", False), (b"HOD_FEATURES", False)):
                open(p, "wb").write(body)
                self.assertIs(_REAL_REUSE(p), want, body)
            self.assertFalse(_REAL_REUSE(os.path.join(tmp, "none.dll")))

    @unittest.skipUnless(_dlc_folders(), "no DLC content")
    def test_finalize_refuses_set_file(self):
        from hodlib import stage
        try:
            ce.base_record("DLL_FCskl", _dlc_folders())
        except ce.CustomEnemyError:
            self.skipTest("no Origins pack")
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "lvl")
            os.makedirs(os.path.join(dst, "data", "stage"))
            os.makedirs(os.path.join(dst, "data", "enemy"))
            with open(os.path.join(dst, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
                json.dump({"enemies": [dict(self.V)], "art": {}}, f)
            sf = stage.SetFile(players=[(10, 10)], enemies=[stage.Enemy(5, 5, "DLL_FCskl"), stage.Enemy(9, 5, ce.PLACEHOLDER % 0)])
            p = os.path.join(dst, "data", "stage", "s9_00_set.dat")
            open(p, "wb").write(sf.serialize())
            with self.assertRaises(ce.CustomEnemyError):
                ce.finalize(dst, 20, library.CONTENT)
            sf.enemies = [stage.Enemy(9, 5, ce.PLACEHOLDER % 0)]   # (the copy alone: installed)
            open(p, "wb").write(sf.serialize())
            out = ce.finalize(dst, 20, library.CONTENT)
            self.assertEqual(stage.SetFile.parse(open(p, "rb").read()).enemies[0].name, out[0]["game_name"])
            ce.finalize(dst, 20, library.CONTENT)   # (installed again: its own case flip is not the official name)
            open(os.path.join(dst, "data", "stage", "s9_00_set_hard.dat"), "wb").write(
                stage.SetFile(players=[(10, 10)], enemies=[stage.Enemy(5, 5, "DLL_FCskl")]).serialize())
            ce.finalize(dst, 20, library.CONTENT)   # (the official one in another set file: no clash)


class DlcLines(unittest.TestCase):
    """dlc_sprite_variants keeps only lines the proxy takes (hodproxy/dlcspr.h parse), and they want the proxy only
    as a keep file does (best effort)."""

    def _market(self, tmp, entries, files=()):
        d = os.path.join(tmp, "lvl")
        os.makedirs(os.path.join(d, "data", "enemy", "DLL_FCskl"))
        for f in files:
            open(os.path.join(d, "data", "enemy", "DLL_FCskl", f), "wb").close()
        with open(os.path.join(d, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
            json.dump({"enemies": [], "installed": {"package": 20, "enemies": entries}}, f)
        return tmp

    def test_filter(self):
        good = {"game_name": "DLL_fCSkl", "dlc_folder": "DLL_FCskl", "dlc_main": "p_FCskl.opd", "dlc_opd": "1afcskl.opd"}
        bad = [dict(good, game_name="XLL_fCSkl"), dict(good, dlc_opd="1Afcskl.opd"), dict(good, dlc_opd="1afcskl1.opd"),
               dict(good, dlc_opd="p_fcskl.opd"), dict(good, dlc_opd="1_arckl.opd"), dict(good, basegame=True),
               dict(good, clone=True), dict(good, dlc_folder="DLL_FC skl"), dict(good, game_name="DLL_" + "x" * 13)]
        with tempfile.TemporaryDirectory() as tmp:
            m = self._market(tmp, [dict(b, game_name=b["game_name"]) for b in bad] + [good, dict(good)],
                             ["1afcskl.opd", "1afcskl1.opd", "1Afcskl.opd", "p_fcskl.opd", "1_arckl.opd"])
            self.assertEqual(enemyproxy.dlc_sprite_variants(m),
                             [("lvl", "DLL_fCSkl", "DLL_FCskl", "p_FCskl.opd", "1afcskl.opd")])   # (once)

    def test_best_effort(self):
        p = {"modules": [], "player_modules": [], "base_clones": [], "dlc_sprites": [("lvl", "DLL_fCSkl", "", "", "")]}
        with tempfile.TemporaryDirectory() as hm:
            self.assertTrue(enemyproxy._keep_only(hm, p))
            self.assertFalse(enemyproxy._removal_only(p, ["unproxy"]))
            self.assertFalse(enemyproxy._keep_only(hm, dict(p, dlc_sprites=[])))
            self.assertFalse(enemyproxy._keep_only(hm, dict(p, base_clones=[("lvl", "x", "y")])))


class DlcCopiesWantProxy(unittest.TestCase):
    """Plain copies of official DLC enemies want the HoD proxy, not as best effort (release review: a stock enemy beside
    its plain copy is let through for a proxy with dlc-module-reuse, so Install and the Mod Loader's Start must place
    that proxy, and never take it away, while such a level is installed). Dry runs of the sync on a fake game."""

    COPY = {"id": "v", "name": "Strong Skeleton", "game_name": "DLL_fCSkl", "index": 0, "base": "DLL_FCskl", "clone": False}

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="dlccopies_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        g = os.path.join(self.tmp, "game")
        os.makedirs(g)
        self.exe = os.path.join(g, "harmonyrecomp.exe")
        open(self.exe, "wb").write(b"MZ fake exe importing rexruntime.dll")
        b = bytearray(0x400)   # (enough of a PE for enemyproxy.stamp)
        b[0:2] = b"MZ"
        struct.pack_into("<I", b, 0x3C, 0x80)
        struct.pack_into("<I", b, 0x88, 0x6AF3B5DA)
        struct.pack_into("<I", b, 0x80 + 24 + 56, 0x00D40000)
        open(os.path.join(g, "rexruntime.dll"), "wb").write(bytes(b))
        self.dxgi = os.path.join(g, "dxgi.dll")
        self.market = os.path.join(self.tmp, "market")
        os.makedirs(self.market)
        proxy = os.path.join(self.tmp, "proxy", "dxgi.dll")
        os.makedirs(os.path.dirname(proxy))
        open(proxy, "wb").write(enemyproxy.PROXY_MARK + b"\0 HOD_FEATURES dlc-module-reuse\0")
        for name, value in (("PROXY", proxy), ("_game_running", lambda exe: False),
                            ("package_modules", lambda market, prof: []),
                            ("package_player_modules", lambda market, prof: [])):
            p = mock.patch.object(enemyproxy, name, value)
            p.start()
            self.addCleanup(p.stop)
        enemyproxy._SHA.clear()
        self.addCleanup(enemyproxy._SHA.clear)

    def _install(self, *entries):
        d = os.path.join(self.market, "lvl")
        os.makedirs(os.path.join(d, *ce.RECIPE.split("/")[:-1]), exist_ok=True)
        with open(os.path.join(d, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
            json.dump({"enemies": [], "installed": {"package": 20, "enemies": list(entries)}}, f)

    def _todo(self):
        p, todo = enemyproxy._sync(self.exe, self.market, dry=True)
        return p, [t if isinstance(t, str) else t[0] for t in todo]

    def test_plain_copy_wants_proxy(self):
        self._install(dict(self.COPY))
        p, todo = self._todo()
        self.assertEqual(p["dlc_copies"], [("lvl", "DLL_fCSkl", "Strong Skeleton")])
        self.assertIn("proxy", todo)   # (placed by the sync)
        self.assertNotIn("unproxy", todo)
        with tempfile.TemporaryDirectory() as hm:
            self.assertFalse(enemyproxy._keep_only(hm, p))   # (needed, not best effort)
        self.assertFalse(enemyproxy._removal_only(p, ["unproxy"]))
        open(self.dxgi, "wb").write(open(enemyproxy.PROXY, "rb").read())   # (ours already there: it stays)
        _, todo = self._todo()
        self.assertNotIn("unproxy", todo)
        self.assertNotIn("proxy", todo)
        os.remove(enemyproxy.PROXY)   # (no proxy built: said, never skipped quietly as for a keep file)
        with self.assertRaises(enemyproxy.SyncError):
            self._todo()

    def test_nothing_no_proxy(self):
        _, todo = self._todo()
        self.assertEqual(todo, [])
        open(self.dxgi, "wb").write(open(enemyproxy.PROXY, "rb").read())
        _, todo = self._todo()
        self.assertEqual(todo, ["unproxy"])   # (no such level installed: the proxy goes)

    def test_not_plain_copies(self):
        """Clones (own module), mod-kit copies, base-game copies and unknown bases don't count."""
        self._install(dict(self.COPY, clone=True), dict(self.COPY, base="mod:kit/DLL_Abcde", clone=True),
                      dict(self.COPY, base="zombi", basegame=True, game_name="zombi_20_0"),
                      dict(self.COPY, base="DLL_Nothing"), dict(self.COPY, base=None), "x")
        self.assertEqual(enemyproxy.dlc_plain_copies(self.market), [])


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


class WallTurns(unittest.TestCase):
    """Enlarged copies of DLC enemies get a "wallturn" line for an OpenHoD build that reads it (B-fork-size-wall-probe)."""

    def level(self, market, name, enemies, **installed):
        d = os.path.join(market, name)
        os.makedirs(os.path.join(d, "data", "enemy"))
        inst = [dict({"id": e["id"], "base": e["base"], "name": e["id"], "game_name": "DLL_" + e["id"], "clone": True}, **installed)
                for e in enemies]
        with open(os.path.join(d, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
            json.dump({"enemies": enemies, "installed": {"package": 20, "enemies": inst}}, f)

    def test_lines(self):
        def e(i, base, scale=None):
            return {"id": i, "base": base, "art": {} if scale is None else {"scale": scale}}
        with tempfile.TemporaryDirectory() as market:
            self.level(market, "a", [e("zom2x", "DLL_FCzombi", 2.0), e("zomhf", "DLL_FCzombi", 0.5), e("zom1x", "DLL_FCzombi", 1.0),
                                     e("zomno", "DLL_FCzombi"), e("kyo2x", "DLL_FuKyokotsu", 2.0), e("red3x", "DLL_FCredskl", 3.0),
                                     {"id": "zbad1", "base": "DLL_FCzombi", "art": {"scale": True}},
                                     {"id": "zbad2", "base": "DLL_FCzombi", "art": {"scale": "2"}},
                                     {"id": "zbad3", "base": "DLL_FCzombi", "art": None}])
            self.level(market, "b.old", [e("old2x", "DLL_FCzombi", 2.0)])
            self.level(market, "c", [e("var2x", "DLL_FCzombi", 2.0)], clone=False)
            self.level(market, "d", [e("zom2x", "DLL_FCzombi", 2.0)])   # (the same clone in another level: one line)
            os.makedirs(os.path.join(market, "e"))
            self.assertEqual(enemyproxy.wall_turn_copies(market), [("a", "DLL_zom2x"), ("a", "DLL_red3x")])
            self.assertEqual(enemyproxy.base_clone_settings(market), (None, []))
            text, notes = enemyproxy.base_clone_settings(market, wall_turns=True)
            self.assertEqual(text.splitlines()[1:], ["engine %d" % enemyproxy.EXE_ENGINE, "wallturn DLL_zom2x", "wallturn DLL_red3x"])
            self.assertEqual(notes, [])

    def test_bases(self):
        for b in enemyproxy.WALL_TURN_BASES:
            self.assertIn(b, ce.BASES)
            self.assertNotIn(b, ce.SCALE_REFUSED)
        self.assertNotIn("DLL_FuKyokotsu", enemyproxy.WALL_TURN_BASES)


if __name__ == "__main__":
    unittest.main()
