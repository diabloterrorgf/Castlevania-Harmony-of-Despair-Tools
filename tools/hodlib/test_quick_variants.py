"""Tests of quick enemy variants (T-em-quick-variants): the colour keys they add (tint, palette-row swaps), the stat
and resistance rules (multipliers or exact values, kept within the game's limits), and enemylib.make_variant from a
library variant, base-game copy and clone (a new id, uuid, game name and guest address; the source's AI, sounds and
gravity kept; forked_from names the source). A variant of a DLC base or base-game class straight from the game's
files needs the player's game: the browser suite tests/enemymaker.js covers that.

  python -m unittest hodlib.test_quick_variants     (from the tools folder)
"""
import colorsys
import os
import shutil
import sys
import tempfile
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce, enemylib, identity  # noqa: E402


def bank(rows):
    """A 5-bit palette bank with `rows` rows: colour i of row r is (r, i, 31 - i) as (R, G, B), stored B, G, R, 0."""
    d = bytearray(0x20)
    d[0x1F] = 2
    for r in range(rows):
        for i in range(16):
            d += bytes([31 - i, i, r, 0])
    return bytes(d)


def at(d, row, i):
    o = 0x20 + 4 * (row * 16 + i)
    return tuple(d[o:o + 3])   # (B, G, R)


class Colours(unittest.TestCase):
    def test_clean_art_keys(self):
        a = ce.clean_art("t", {"tint": "FF0000", "tint_amount": 60, "swap": {"0": 2, "1": 1}})
        self.assertEqual(a, {"tint": "#ff0000", "tint_amount": 60.0, "swap": {"0": 2}})   # (a row onto itself: dropped)
        for bad in ({"tint": "red"}, {"tint": "#ff0000", "tint_amount": 101}, {"tint": "#ff0000", "tint_amount": float("nan")},
                    {"swap": {"x": 1}}, {"swap": {"0": "2"}}, {"swap": {"0": True}}, {"swap": {"0": 300}}, {"swap": [1]}):
            with self.assertRaises(ce.CustomEnemyError, msg=bad):
                ce.clean_art("t", bad)

    def test_swap_rows(self):
        data = bank(4)
        got = ce.recolor_col(data, {"swap": {"0": 2}})
        for i in range(1, 16):
            self.assertEqual(at(got, 0, i), at(data, 2, i))
        self.assertEqual(at(got, 0, 0), at(data, 0, 0))   # (colour 0, the transparent one, stays)
        self.assertEqual(at(got, 1, 5), at(data, 1, 5))
        self.assertEqual(ce.recolor_col(data, {"swap": {"0": 2}}, overrides=False), data)   # (the main palette's only)
        self.assertEqual(ce.recolor_col(data, {"swap": {"0": 9}}), data)   # (a row the bank lacks: nothing)
        both = ce.recolor_col(data, {"swap": {"1": 3}}, mirror=(1, 2))   # (a mirrored row: its partner too)
        self.assertEqual(at(both, 1, 4), at(data, 3, 4))
        self.assertEqual(at(both, 2, 4), at(data, 3, 4))
        self.assertEqual(ce.swap_rows({"1": 3, "2": 0}, (1, 2)), [(1, 3), (2, 0)])   # (one set on both: kept)

    def test_swap_before_overrides(self):
        got = ce.recolor_col(bank(3), {"swap": {"0": 2}, "colors": {"0:3": "#ffffff"}})
        self.assertEqual(at(got, 0, 3), (31, 31, 31))

    def test_tint_keeps_shading(self):
        data = bank(2)
        got = ce.recolor_col(data, {"tint": "#ff0000", "tint_amount": 100})
        for i in (2, 8, 14):
            b, g, r = at(got, 1, i)
            b0, g0, r0 = at(data, 1, i)
            self.assertTrue(r >= g and r >= b, (r, g, b))   # (red now)
            l0 = colorsys.rgb_to_hls(r0 / 31, g0 / 31, b0 / 31)[1]
            l1 = colorsys.rgb_to_hls(r / 31, g / 31, b / 31)[1]
            self.assertAlmostEqual(l0, l1, delta=0.05)   # (each colour keeps its lightness)
        half = ce.recolor_col(data, {"tint": "#ff0000"})   # (50 % when no amount is given)
        self.assertNotEqual(half, got)
        self.assertNotEqual(half, data)
        self.assertEqual(ce.recolor_col(data, {"tint": "#ff0000", "tint_amount": 0}), data)

    def test_portrait_tint(self):
        import numpy as np
        img = np.zeros((2, 2, 4), np.uint8)
        img[..., 1] = 200
        img[..., 3] = 255
        out = ce.recolor_rgba(img, {"tint": "#0000ff", "tint_amount": 100})
        self.assertGreater(int(out[0, 0, 2]), int(out[0, 0, 1]))


    def test_portrait_takes_a_tint_alone(self):
        import numpy as np
        from hodlib import dds
        img = np.zeros((4, 4, 4), np.uint8)
        img[..., 1] = 200
        img[..., 3] = 255
        src = os.path.join(tempfile.mkdtemp(), "p.dds")
        try:
            open(src, "wb").write(dds.encode_argb(img, mips=1))
            plain = ce._portrait(src, {}, None)
            tinted = ce._portrait(src, {"tint": "#0000ff", "tint_amount": 100}, None)
            self.assertNotEqual(plain, tinted)
        finally:
            shutil.rmtree(os.path.dirname(src), ignore_errors=True)


class Stats(unittest.TestCase):
    def test_stat(self):
        self.assertEqual(enemylib.variant_stat("hp", 120, {"mul": 2}), 240)
        self.assertEqual(enemylib.variant_stat("hp", 3, {"mul": 0.5}), 2)   # (halves up)
        self.assertEqual(enemylib.variant_stat("hp", 3, {"mul": 0}), 1)   # (HP at least 1)
        self.assertEqual(enemylib.variant_stat("hp", 900000, {"mul": 2}), 999999)
        self.assertEqual(enemylib.variant_stat("attack", 10, {"set": 25.4}), 25)
        self.assertEqual(enemylib.variant_stat("soul_chance", 400, {"mul": 3}), 1000)
        self.assertEqual(enemylib.variant_stat("common", 0, {"set": 0x10003}), 0x10003)
        for k, how in (("common", {"mul": 2}), ("common", {"set": 1.5}), ("hp", {"mul": -1}), ("hp", {"add": 1}),
                       ("hp", {"mul": float("inf")}), ("hp", {"set": True}), ("hp", 5), ("hp", {"mul": 2, "set": 3})):
            with self.assertRaises(enemylib.EnemyLibError, msg=(k, how)):
                enemylib.variant_stat(k, 10, how)

    def test_resist_status_order(self):
        # B-em-resist-status-labels: the game tests curse (0x2000) vs record +0x40, stone (0x8000) vs +0x42, poison vs +0x44
        self.assertEqual(ce.ELEMENTS[8:], ("Curse", "Stone", "Poison"))
        got = enemylib.variant_resist([0] * 11, {"poison": {"set": 100}, "curse": {"set": -50}, "stone": {"set": 25}})
        self.assertEqual(got[8:], [-50, 25, 100])

    def test_resist(self):
        now = [0, 10, -50] + [0] * 8
        got = enemylib.variant_resist(now, {"fire": {"set": -100}, "1": {"add": 95}, "Pierce": {"add": -80}})
        self.assertEqual(got[3], -100)
        self.assertEqual(got[1], 100)
        self.assertEqual(got[2], -100)
        self.assertEqual(now[1], 10)   # (the source's list untouched)
        self.assertEqual(enemylib.variant_resist(now, list(range(11))), list(range(11)))
        for bad in ({"wind": {"set": 1}}, {"11": {"set": 1}}, {"fire": {"mul": 2}}, [1, 2], {"fire": {"set": "x"}}):
            with self.assertRaises(enemylib.EnemyLibError, msg=bad):
                enemylib.variant_resist(now, bad)


class MakeVariant(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = (enemylib.LIB, enemylib.ASSETS)
        enemylib.LIB = os.path.join(self.tmp, "enemies")
        enemylib.ASSETS = os.path.join(self.tmp, "assets")
        os.makedirs(enemylib.LIB)
        os.makedirs(enemylib.ASSETS)

    def tearDown(self):
        enemylib.LIB, enemylib.ASSETS = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def saved(self, **kw):
        e = {"id": "tsrc1", "base": "zombi", "name": "Source", "version": 1, "modified": 1, "hp": 100, "attack": 20,
             "defense": 5, "points": 50, "resist": [0] * 11}
        e.update(kw)
        return enemylib.save(e)

    def test_basegame_copy(self):
        src = self.saved(art={"hue": 30, "colors": {"0:2": "#00ff00"}}, gravity=1.5,
                         ai={"mode": "extend", "level": "script", "script": "wait 1"})
        v = enemylib.make_variant({"id": src["id"]}, {"name": "Red Zombie", "art": {"tint": "#ff0000", "hue": None},
                                  "stats": {"hp": {"mul": 2}, "points": {"set": 999}}, "resist": {"holy": {"add": 30}}},
                                  None)
        self.assertNotEqual(v["id"], src["id"])
        self.assertEqual((v["kind"], v["base"], v["name"], v["version"]), ("basegame", "zombi", "Red Zombie", 1))
        self.assertEqual((v["hp"], v["attack"], v["points"]), (200, 20, 999))
        self.assertEqual(v["resist"][6], 30)
        self.assertEqual(v["art"], {"tint": "#ff0000", "colors": {"0:2": "#00ff00"}})   # (hue removed, the rest kept)
        self.assertEqual(v["gravity"], 1.5)
        self.assertEqual(v["ai"], enemylib.load(src["id"])["ai"])   # (its AI as the source's)
        self.assertNotEqual(v["uuid"], src["uuid"])
        self.assertEqual(v["forked_from"], {"uuid": src["uuid"], "name": "Source"})
        self.assertEqual(enemylib.load(src["id"])["hp"], 100)   # (the source untouched)
        self.assertEqual(len(os.listdir(enemylib.LIB)), 2)

    def test_dry_run_writes_nothing(self):
        src = self.saved()
        v = enemylib.make_variant({"id": src["id"]}, {"name": "Dry", "stats": {"hp": {"mul": 3}}}, None, save_it=False)
        self.assertEqual(v["hp"], 300)
        self.assertEqual(os.listdir(enemylib.LIB), ["tsrc1.json"])

    def test_variant_kind_kept(self):
        src = self.saved(base="DLL_FCskl", kind="variant", art={"hue": 40})
        v = enemylib.make_variant({"id": src["id"]}, {"name": "Strong Skeleton", "art": {"hue": 40},
                                                      "stats": {"hp": {"mul": 2}}}, None)
        self.assertEqual((v["kind"], v["base"]), ("variant", "DLL_FCskl"))
        self.assertEqual(v["art"], {"hue": 40.0})   # (the source's kept: unchanged colours are no change)
        self.assertNotIn("clone", v)

    def test_dlc_variant_colours_refused(self):
        """B-em-dlc-variant-colours (GTC 7 2026-12-12, pair D): a DLC variant draws with the official DLC's sprites, so
        a quick variant that changes its colours must be an own module; base-game copies and clones still may."""
        src = self.saved(base="DLL_FCskl", kind="variant", art={"hue": 40})
        plain = self.saved(id="tpln1", base="DLL_FCskl", kind="variant")
        orig = enemylib.new   # (a game base's fresh enemy, without the player's DLC here)
        enemylib.new = lambda base, kind, content_dir, market=None: dict(enemylib.load(plain["id"]), kind=kind)
        self.addCleanup(setattr, enemylib, "new", orig)
        for source, spec in (({"id": src["id"]}, {"name": "x", "art": {"sat": 150}}),
                             ({"base": "DLL_FCskl"}, {"name": "x", "art": {"tint": "#ff3020", "tint_amount": 70}}),
                             ({"base": "DLL_FCskl"}, {"name": "x", "kind": "variant", "art": {"swap": {"0": 1}}})):
            with self.assertRaises(enemylib.EnemyLibError, msg=(source, spec)) as cm:
                enemylib.make_variant(source, spec, None, save_it=False)
            self.assertIn("own module", str(cm.exception))
        # (the dialog's spec with every colour left alone: nulls over a base without colours change nothing)
        same = {"hue": None, "sat": None, "light": None, "tint": None, "tint_amount": None, "swap": None}
        v = enemylib.make_variant({"base": "DLL_FCskl"}, {"name": "x", "kind": "variant", "art": same}, None, save_it=False)
        self.assertEqual(v["kind"], "variant")
        self.assertNotIn("art", v)

    def test_clone_gets_its_own_module_name_and_address(self):
        cid = "tcln2"
        src = self.saved(id=cid, base="DLL_FCbat", kind="clone", clone={"name": enemylib.clone_name(cid), "image_base": "0x86000000"},
                         gravity=0.5, art={"tint": "#00ff00", "tint_amount": 30})
        v = enemylib.make_variant({"id": cid}, {"name": "Big Bat", "stats": {"attack": {"mul": 1.5}}}, None)
        self.assertEqual(v["kind"], "clone")
        self.assertEqual(v["clone"]["name"], enemylib.clone_name(v["id"]))
        self.assertNotEqual(v["clone"]["image_base"].lower(), src["clone"]["image_base"].lower())
        self.assertEqual((v["attack"], v["gravity"], v["art"]["tint"]), (30, 0.5, "#00ff00"))

    def test_refusals(self):
        src = self.saved()
        for source, spec, msg in (({"id": src["id"]}, {}, "name"), ({}, {"name": "x"}, "pick"),
                                  ({"id": src["id"]}, {"name": "x", "stats": {"luck": {"set": 1}}}, "no stat"),
                                  ({"id": src["id"]}, {"name": "x", "art": {"pages": {}}}, "can't be set"),
                                  ({"id": src["id"]}, {"name": "x", "art": {"tint": "nope"}}, "colour"),
                                  ({"base": "own"}, {"name": "x"}, "no quick variants"),
                                  ({"base": "mod:abc/DLL_Abcde"}, {"name": "x"}, "no quick variants"),
                                  ({"base": "zombi"}, {"name": "x", "kind": "own"}, "variant or a clone")):
            with self.assertRaises(enemylib.EnemyLibError, msg=(source, spec)) as cm:
                enemylib.make_variant(source, spec, None)
            self.assertIn(msg, str(cm.exception))
        self.assertEqual(os.listdir(enemylib.LIB), ["tsrc1.json"])

    def test_dracula_keeps_his_stats(self):
        src = self.saved(id="tdrc1", base="x1dr00")
        with self.assertRaises(enemylib.EnemyLibError) as cm:
            enemylib.make_variant({"id": src["id"]}, {"name": "x", "stats": {"hp": {"mul": 2}}}, None)
        self.assertIn("base's own stats", str(cm.exception))
        v = enemylib.make_variant({"id": src["id"]}, {"name": "Renamed Count"}, None)
        self.assertEqual(v["name"], "Renamed Count")

    def test_own_source_refused(self):
        e = dict(enemylib.load(self.saved()["id"]), kind="own")
        orig = enemylib.load
        enemylib.load = lambda eid: e
        try:
            with self.assertRaises(enemylib.EnemyLibError) as cm:
                enemylib.make_variant({"id": "tsrc1"}, {"name": "x"}, None)
            self.assertIn("from scratch", str(cm.exception))
        finally:
            enemylib.load = orig


if __name__ == "__main__":
    unittest.main()
