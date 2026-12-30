"""Offline tests of hs_testcmd (player_hp, read stats / shop, shop_buy: OpenHoD game API 31) with a fake game API client.

    py -3.12 -I -B tools/hodsense/test_hs_testcmd.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

import hs_api  # noqa: E402
import hs_run  # noqa: E402
import hs_testcmd as tc  # noqa: E402
from hodlib import openhodapi as oa  # noqa: E402

PH = "p:5:3"
UUID = "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"


class Game:
    """A fake client: one local player with DEF (a hit takes amount - df, never below 1 HP) and a shop page."""

    closed = False

    def __init__(self, api=31, hp=100.0, df=0.0, refuse=(), hurt_error=None, local=True, shop=True, drop=0,
                 count_start=1):
        self.api, self.hp, self.df, self.refuse, self.hurt_error = api, hp, df, list(refuse), hurt_error
        self.local, self.drop, self.count_start, self.calls = local, drop, count_start, []
        rows = [dict(row=0, item=1, item_uuid=None, price=50, owned=0, buyable=True),
                dict(row=1, item=2, item_uuid=None, price=80, owned=9, buyable=False),
                dict(row=2, item=2061, item_uuid=UUID, price=1000, owned=2, buyable=True),
                dict(row=3, item=3, item_uuid=None, price=5000, owned=0, buyable=False)]
        self.shop = dict(type=60, mode="buy", tab=0, cursor=0, top=0, count=4, dialog="list", filter_open=False,
                         gold=2600, rows=rows) if shop else None

    def answer(self, name, a):
        a = a or {}
        if name == "game.version":
            return {"game_api": [1, self.api]}
        if name == "players":
            return [{"h": PH, "seat": 0, "local": self.local, "number": 0}]
        if name == "player.get":
            return {"hp": self.hp, "hp_max": 100.0}
        if name == "player.stats":
            return {"str": 25, "int": 30, "lck": 12, "def": 18, "atk": 47, "weapon": 256, "weapon_uuid": None}
        if name == "menu.shop":
            return None if self.shop is None else dict(self.shop, rows=[dict(r) for r in self.shop["rows"]])
        if name == "ids.lookup":
            return 2061 if a.get("uuid") == UUID else None
        return None

    def call(self, name, args=None):
        self.calls.append((name, args))
        if name == "player.hurt":
            if self.refuse:
                raise oa.ApiError(self.refuse.pop(0), "another self-hurt running")
            if self.hurt_error:
                raise oa.ApiError(self.hurt_error, "")
            dealt = max(0.0, args["amount"] - self.df)
            if self.hp > 1:
                self.hp = max(1.0, self.hp - dealt)
            return {"answer": 0, "hp": self.hp}
        raise oa.ApiError("unknown", name)

    def batch(self, calls):
        out = []
        for n, a in calls:
            if self.api < 31 and n in ("player.stats", "menu.shop"):
                out.append({"error": "unknown"})
            else:
                out.append({"ok": self.answer(n, a)})
        return out

    def batches(self, groups):
        return [self.batch(g) for g in groups]

    # (the pad: what the shop page does with D / U / A)
    def press(self, btn):
        self.calls.append(("press", btn))
        if self.drop:
            self.drop -= 1
            return
        s = self.shop
        if s is None:
            return
        if s["dialog"] == "list":
            if btn == "D":
                s["cursor"] = min(s["count"] - 1, s["cursor"] + 1)
            elif btn == "U":
                s["cursor"] = max(0, s["cursor"] - 1)
            elif btn == "A" and s["rows"][s["cursor"]]["buyable"]:
                s["dialog"] = "count"
        elif s["dialog"] == "count" and btn == "A":
            r, n = s["rows"][s["cursor"]], self.count_start
            r["owned"] += n
            s["gold"] -= r["price"] * n
            s["dialog"] = "list"


def sense(g):
    return hs_api.ApiSense(g)


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


class PlayerHp(unittest.TestCase):
    def run_hp(self, g, n, **kw):
        return tc.player_hp(sense(g), n, sleep=lambda s: None, **kw)

    def test_reaches_n(self):
        g = Game(hp=100.0)
        ok, txt, hp = self.run_hp(g, 40)
        self.assertTrue(ok, txt)
        self.assertEqual(hp, 40.0)
        self.assertEqual([a for n, a in g.calls if n == "player.hurt"], [{"h": PH, "amount": 60}])

    def test_def_takes_part(self):
        g = Game(hp=100.0, df=10.0)
        ok, txt, hp = self.run_hp(g, 40)
        self.assertTrue(ok, txt)
        self.assertLessEqual(hp, 40.0)
        self.assertGreaterEqual(hp, 1.0)

    def test_def_eats_small_hits_then_more_is_asked(self):
        g = Game(hp=100.0, df=30.0)
        ok, txt, hp = self.run_hp(g, 95)
        self.assertTrue(ok, txt)
        self.assertLessEqual(hp, 95.0)

    def test_already_there(self):
        g = Game(hp=30.0)
        ok, txt, hp = self.run_hp(g, 40)
        self.assertTrue(ok, txt)
        self.assertIn("no hit", txt)
        self.assertFalse([c for c in g.calls if c[0] == "player.hurt"])

    def test_floor_one(self):
        ok, txt, hp = self.run_hp(Game(hp=100.0), 1)
        self.assertTrue(ok, txt)
        self.assertEqual(hp, 1.0)

    def test_refuses_below_one(self):
        for n in (0, 0.5, -3, True, "5", None):
            g = Game()
            ok, txt, hp = self.run_hp(g, n)
            self.assertFalse(ok, n)
            self.assertIn("N >= 1", txt)
            self.assertFalse(g.calls)

    def test_hp_does_not_move(self):
        g = Game(hp=100.0, df=1e9)
        ok, txt, hp = self.run_hp(g, 40)
        self.assertFalse(ok)
        self.assertIn("HP stays 100", txt)

    def test_transient_refusal_retried(self):
        g = Game(hp=100.0, refuse=["refused"])
        ok, txt, hp = self.run_hp(g, 40)
        self.assertTrue(ok, txt)
        self.assertEqual(hp, 40.0)

    def test_hard_error(self):
        ok, txt, hp = self.run_hp(Game(hurt_error="unavailable"), 40)
        self.assertFalse(ok)
        self.assertIn("unavailable", txt)

    def test_max_hits(self):
        g = Game(hp=100.0, df=1e9)
        ok, txt, hp = self.run_hp(g, 40, max_hits=2)
        self.assertFalse(ok)
        self.assertIn("after 2 hits", txt)

    def test_not_local(self):
        ok, txt, hp = self.run_hp(Game(local=False), 40)
        self.assertFalse(ok)
        self.assertIn("no live player of this PC", txt)
        ok, txt, hp = self.run_hp(Game(local=False), 40, slot=1)
        self.assertIn("not this PC's own player", txt)
        ok, txt, hp = self.run_hp(Game(), 40, slot=2)
        self.assertIn("no player 2", txt)

    def test_older_build(self):
        g = Game(api=30)
        ok, txt, hp = self.run_hp(g, 40)
        self.assertFalse(ok)
        self.assertIn("needs game API 31", txt)
        self.assertFalse([c for c in g.calls if c[0] == "player.hurt"])

    def test_memory_route(self):
        ok, txt, hp = tc.player_hp(object(), 40)
        self.assertFalse(ok)
        self.assertIn("no memory route", txt)


class Reads(unittest.TestCase):
    def test_stats(self):
        v = tc.read(sense(Game()), "stats", 1)
        self.assertEqual(v["atk"], 47)
        self.assertEqual(tc.read(sense(Game()), "stats", "all")[1]["def"], 18)
        self.assertIsNone(tc.read(sense(Game()), "stats", 2))

    def test_shop(self):
        self.assertEqual(tc.read(sense(Game()), "shop", 1)["gold"], 2600)
        self.assertIsNone(tc.read(sense(Game(shop=False)), "shop", 1))

    def test_older_build(self):
        for kind in ("stats", "shop"):
            with self.assertRaises(hs_api.ApiGap):
                tc.read(sense(Game(api=30)), kind, 1)

    def test_through_runner_read_sense(self):
        v = hs_run.Runner.read_sense(sense(Game()), {"read": "stats"}, 1)
        self.assertEqual(v["str"], 25)


class ShopBuy(unittest.TestCase):
    def buy(self, g, item):
        c = Clock()
        return tc.shop_buy(sense(g), item, g.press, sleep=c.sleep, now=c.now)

    def test_buy_by_number_name_uuid(self):
        for item in (2061, UUID, 1):
            g = Game()
            ok, txt, val = self.buy(g, item)
            self.assertTrue(ok, txt)
            self.assertEqual(val["owned_after"], val["owned_before"] + 1)
            self.assertEqual(val["gold_after"], val["gold_before"] - val["price"])
        g = Game()
        ok, txt, val = self.buy(g, 2061)
        self.assertEqual([b for n, b in g.calls if n == "press"], ["D", "D", "A", "A"])

    def test_cursor_moves_up(self):
        g = Game()
        g.shop["cursor"] = 3
        ok, txt, val = self.buy(g, 1)
        self.assertTrue(ok, txt)
        self.assertEqual([b for n, b in g.calls if n == "press"], ["U", "U", "U", "A", "A"])

    def test_dropped_press(self):
        g = Game(drop=1)
        ok, txt, val = self.buy(g, 2061)
        self.assertTrue(ok, txt)
        g = Game(drop=3)
        ok, txt, val = self.buy(g, 2061)
        self.assertFalse(ok)
        self.assertIn("3 presses of D dropped", txt)

    def test_by_name(self):
        import hs_save
        orig = hs_save.find_item
        hs_save.find_item = lambda n: 2061 if n == "Ruby" else (_ for _ in ()).throw(SystemExit("item %r: no match" % n))
        try:
            ok, txt, val = self.buy(Game(), "Ruby")
            self.assertTrue(ok, txt)
            ok, txt, val = self.buy(Game(), "Nothing")
            self.assertFalse(ok)
            self.assertIn("no match", txt)
        finally:
            hs_save.find_item = orig

    def test_failures(self):
        for g, item, why in ((Game(shop=False), 1, "not on a shop page"),
                             (Game(), 999, "not listed on shop tab 0"),
                             (Game(), 2, "not buyable"),
                             (Game(), 3, "not buyable"),
                             (Game(api=30), 1, "needs game API 31")):
            ok, txt, val = self.buy(g, item)
            self.assertFalse(ok, item)
            self.assertIn(why, txt)
            self.assertFalse([c for c in g.calls if c[0] == "press"], txt)
        g = Game()
        g.shop.update(mode="sell", type=61)
        ok, txt, val = self.buy(g, 1)
        self.assertIn("sell page", txt)
        g = Game()
        g.shop["dialog"] = "count"
        ok, txt, val = self.buy(g, 1)
        self.assertIn("not in front", txt)
        ok, txt, val = tc.shop_buy(object(), 1, None)
        self.assertIn("no memory route", txt)

    def test_count_not_one(self):
        ok, txt, val = self.buy(Game(count_start=2), 1)
        self.assertFalse(ok)
        self.assertIn("not one bought", txt)

    def test_a_ignored(self):
        g = Game()
        g.shop["rows"][0]["buyable"] = True
        orig = g.press

        def press(btn):   # (the game refuses the row: A does nothing)
            if btn != "A":
                orig(btn)
        c = Clock()
        ok, txt, val = tc.shop_buy(sense(g), 1, press, sleep=c.sleep, now=c.now)
        self.assertFalse(ok)
        self.assertIn("did not open the count prompt", txt)


class Runner(unittest.TestCase):
    class B:
        def __init__(self, g):
            self.g = g

        def sense(self):
            return sense(self.g)

        def press(self, btn, ms=100):
            self.g.press(btn)

    def runner(self, g):
        r = hs_run.Runner.__new__(hs_run.Runner)
        r.b, r.player = self.B(g), 1
        return r

    def test_steps(self):
        vs = {}
        ok, txt = self.runner(Game()).step({"player_hp": 40, "as": "hp"}, vs, {}, None)
        self.assertTrue(ok, txt)
        self.assertEqual(vs["hp"], 40.0)
        g = Game()
        ok, txt = self.runner(g).step({"read": "stats", "as": "st"}, vs, {}, None)
        self.assertTrue(ok, txt)
        self.assertEqual(vs["st"]["lck"], 12)
        orig = tc.time.sleep
        tc.time.sleep = lambda s: None
        try:
            ok, txt = self.runner(Game()).step({"shop_buy": 2061, "as": "b"}, vs, {}, None)
        finally:
            tc.time.sleep = orig
        self.assertTrue(ok, txt)
        self.assertEqual(vs["b"]["owned_after"], 3)

    def test_kit_check(self):
        def errs(step, levels=("read", "control"), needs=31, access=True):
            setup = {"copy": "x", "start": {"fast": True}}
            if access:
                setup["api_access"] = {"file": "a.json", "grants": list(levels), "levels": list(levels)}
            case = {"id": "C", "title": "t", "steps": [step]}
            if needs:
                case["needs_api"] = needs
            kit = {"id": "k", "launches": [{"id": "L", "setup": setup, "cases": [case]}]}
            return [e for e in hs_run.validate(kit) if "C:" in e or "C/" in e or "/C" in e]
        for st in ({"player_hp": 40, "as": "hp"}, {"player_hp": 1, "player": 1, "max_hits": 10},
                   {"read": "stats", "as": "s"}, {"read": "shop", "as": "s"}, {"shop_buy": "Potion"},
                   {"shop_buy": 2061}, {"shop_buy": UUID}):
            self.assertEqual(errs(st), [], st)
        for st, kw, why in (({"player_hp": 0}, {}, "N >= 1"), ({"player_hp": True}, {}, "N >= 1"),
                            ({"player_hp": 40}, {"levels": ["read"]}, "\"control\""),
                            ({"player_hp": 40}, {"needs": 30}, "\"needs_api\": 31"),
                            ({"read": "shop"}, {"needs": None}, "\"needs_api\": 31"),
                            ({"read": "stats"}, {"access": False, "needs": None}, "setup.api_access"),
                            ({"player_hp": 40, "max_hits": 0}, {}, "max_hits is 1-200"),
                            ({"press": "A", "max_hits": 3}, {}, "max_hits goes only"),
                            ({"shop_buy": ""}, {}, "item number"), ({"shop_buy": True}, {}, "item number"),
                            ({"read": "shop", "on": "box"}, {}, "no \"on\"")):
            got = errs(st, **kw)
            self.assertTrue(any(why in e for e in got), (st, got))


if __name__ == "__main__":
    unittest.main()
