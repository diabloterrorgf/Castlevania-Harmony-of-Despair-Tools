"""Offline tests: the items in the stage and the chests on OpenHoD (T-sense-fork-field-items, game API 18): `drops`,
`pickup`, `act chests` and `act open` on a simulated stage answered through the API only (sn.mem / sn.m raise ApiGap).

    py -3 -I tools/hodsense/test_hs_api_loot.py
"""
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

import hodsense as hs  # noqa: E402
import hs_act  # noqa: E402
import hs_api  # noqa: E402
import hs_status  # noqa: E402

W, H, FLOOR = 60, 20, 16          # cells: walls around, the floor's top at y 256
MOD, MOD_UUID = 0x01000207, "aa2f503c-15a3-518d-a2db-b026171d46dc"
PH = "p:5:3"


class World:
    """A flat stage: the pad walks the player; a touched drop and an opened chest give through items.gives."""

    def __init__(self, newest=18):
        self.t, self.x, self.y, self.btn, self.newest = 0.0, 300.0, 256.0, [], newest
        self.drops, self.chests, self.gives, self.rt, self.vanish = [], [], [], False, False
        self.closed, self.asked = False, []

    # -- the clock and the pad
    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s
        self.x += (("R" in self.btn) - ("L" in self.btn)) * 120.0 * s
        for d in list(self.drops):
            if d["y"] < d["floor"]:
                d["y"] = min(d["floor"], d["y"] + 300.0 * s)
            elif abs(d["x"] - self.x) < 10 and abs(d["y"] - self.y) < 20:
                self.drops.remove(d)
                if not self.vanish:
                    self.give(d["h"], d["item"], False)
        for c in self.chests:
            if c["opened"] and not c.get("told") and self.t - c["at"] > 2.0:
                c["told"] = True
                if not self.vanish:
                    self.give(c["h"], MOD, True)

    def hold(self, btns):
        if "RT" in btns and "RT" not in self.btn:
            for c in self.chests:
                if abs(c["x"] - self.x) <= 16 and not c["opened"]:
                    c.update(opened=True, opener=PH, at=self.t)
        self.btn = list(btns)

    def give(self, h, item, chest):
        self.gives.append({"seq": len(self.gives) + 1, "from": h, "chest": chest, "to": PH, "item": item,
                           "uuid": MOD_UUID if item == MOD else None, "instant": False})

    # -- the API
    def cells(self, y):
        runs, rows = [], 7   # (in pieces, as the game's line cap makes it)
        for cy in range(y, min(H, y + rows)):
            for cx in range(W):
                v = 256 + (3 if cy >= FLOOR or cy == 0 or cx in (0, W - 1) else 0)
                if runs and runs[-2] == v:
                    runs[-1] += 1
                else:
                    runs += [v, 1]
        end = min(H, y + rows)
        return {"w": W, "h": H, "y": y, "rows": end - y, "runs": runs, "next": end if end < H else None}

    def answer(self, name, a):
        a = a or {}
        self.asked.append(name)
        if self.newest < 18 and (name.startswith("items.") or name == "stage.cells"):
            return None
        if name == "items.field_items":
            return [{k: d[k] for k in ("h", "item", "uuid", "type", "index", "x", "y")} |
                    {"armed": d["y"] >= d["floor"], "done": False} for d in self.drops]
        if name == "items.chests":
            return [{"h": c["h"], "x": c["x"], "y": c.get("y", 255.0), "style": c["style"], "boss": c["style"] == 4,
                     "state": c.get("state", 5),
                     "shown": c["shown"], "opened": c["opened"], "opener": c.get("opener"),
                     "gave": next(({k: g[k] for k in ("seq", "item", "uuid", "to")} for g in self.gives
                                   if g["from"] == c["h"]), None)} for c in self.chests]
        return {"players": [{"h": PH, "seat": 0, "local": True, "number": 0}],
                "player.get": {"x": self.x, "y": self.y, "state": 0, "facing_left": False, "hp": 80.0, "mp": 20.0,
                               "hit_lock": 0, "hurt": [-8.0, -40.0, 8.0, -1.0], "hurt_kind": 0},
                "enemies": [], "stage.records": {"records": []},
                "stage.manager": {"state": 11, "elapsed": self.t},
                "items.gives": {"seq": len(self.gives), "gives": [g for g in self.gives if g["seq"] > a.get("since", 0)]},
                "stage.cells": self.cells(a.get("y", 0)), "game.version": {"game_api": [1, self.newest]},
                "save.gold": 0, "save.inventory": [0] * 8331, "save.equipment": [0] * 15,
                "save.characters": {"local_character": 0x125, "selected_character": 1}}.get(name)

    def batch(self, calls):
        vs = [self.answer(n, a) for n, a in calls]
        return [{"error": "unknown"} if v is None else {"ok": v, "frame": 1} for v in vs]


def drop(i, x, item=MOD, y=256.0, fall=0.0):
    return dict(h="a:%d:1" % i, item=item, uuid=MOD_UUID if item == MOD else None, type=3, index=0x207, x=x,
                y=y - fall, floor=y)


def chest(i, x, style=0, shown=False):
    return dict(h="a:%d:2" % i, x=x, style=style, shown=shown, opened=False)


class LootTest(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.sn = hs_api.ApiSense(self.w)
        self.act = None

    def actor(self):
        self.act = hs.Actor(self.sn, self.w, self.sn.grid(), 1, sleep=self.w.sleep, now=self.w.now,
                            log=lambda *a: None)
        return self.act

    def test_grid(self):
        g = self.sn.grid()
        self.assertEqual((g.w, g.h, g.code(5, 5), g.code(5, FLOOR), g.room(5, 5)), (W, H, 0, 3, 1))
        self.assertEqual(self.w.asked.count("stage.cells"), 3)

    def test_old_build_says_so(self):
        self.w.newest = 17
        for fn in (self.sn.drops, self.sn.chests, self.sn.gives, self.sn.grid):
            with self.assertRaisesRegex(hs_api.ApiGap, "needs game API 18"):
                fn()

    def test_a_refused_read_is_not_an_empty_stage(self):
        from hodlib import openhodapi as oa
        err, answer = ["no stage"], self.w.answer

        def call(name, args):
            raise oa.ApiError(err[0], name)
        self.w.answer = lambda n, a: answer(n, a) if n == "game.version" else None
        self.w.call = call
        self.assertEqual(self.sn.chests(), [])
        err[0] = "unavailable"
        with self.assertRaisesRegex(RuntimeError, "items.chests.*unavailable"):
            self.sn.chests()

    def test_drops_text_and_pick(self):
        self.w.drops = [drop(11, 420.0), drop(12, 200.0, item=0x33)]
        ds = hs_status.drops(self.sn)
        self.assertEqual([d["tag"] for d in ds], ["D11", "D12"])
        self.assertIn(MOD_UUID, hs_status.fmt_drop(ds[0]) + ds[0]["name"])
        self.assertEqual(hs_status.pick(ds, MOD_UUID)["tag"], "D11")
        self.assertEqual(hs_status.pick(ds, "nearest", {"x": 210.0, "y": 256.0})["tag"], "D12")

    def test_pickup(self):
        self.w.drops = [drop(11, 420.0, fall=100.0)]
        ok, why = hs_status.pickup(self.actor(), self.sn, MOD_UUID)
        self.assertTrue(ok, why)
        self.assertIn("gave item %d" % MOD, why)

    def test_pickup_under_the_player(self):
        self.w.drops = [drop(11, 302.0, fall=60.0)]
        ok, why = hs_status.pickup(self.actor(), self.sn, "nearest")
        self.assertTrue(ok, why)

    def test_a_drop_that_only_disappears_fails(self):
        self.w.drops, self.w.vanish = [drop(11, 420.0)], True
        ok, why = hs_status.pickup(self.actor(), self.sn, "nearest")
        self.assertFalse(ok)
        self.assertIn("gave this player nothing", why)

    def test_no_drop(self):
        ok, why = hs_status.pickup(self.actor(), self.sn, "nearest")
        self.assertFalse(ok)
        self.assertIn("no drop", why)

    def test_open_chest(self):
        self.w.chests = [chest(7, 500.0), chest(8, 700.0, style=4)]
        args = types.SimpleNamespace(no_react=True)
        act = self.actor()
        ok, why = hs_act.open_chest(act, self.sn, act.grid, args, "nearest")
        self.assertTrue(ok, why)
        self.assertIn(MOD_UUID, why)
        cs = hs_act.chests(self.sn)
        who = {p["handle"]: "P%d" % p["slot"] for p in hs_act.players(self.sn)}
        self.assertIn("OPENED by P1, gave item %d" % MOD, hs_act.fmt_chest(cs[0], who))
        self.assertIn("BOSS chest (not shown yet)", hs_act.fmt_chest(cs[1], who))
        ok, why = hs_act.open_chest(act, self.sn, act.grid, args, "C8")
        self.assertFalse(ok)
        self.assertIn("has not appeared yet", why)

    def test_open_boss_chest_waits_for_it(self):
        self.w.chests = [chest(7, 320.0), chest(8, 500.0, style=4)]
        act, t0, read = self.actor(), self.w.now(), self.sn.chests

        def later():   # (the chest shows 3 s from now)
            self.w.chests[1]["shown"] = self.w.now() - t0 >= 3.0
            return read()
        self.sn.chests = later
        ok, why = hs_act.open_chest(act, self.sn, act.grid, types.SimpleNamespace(no_react=True), "boss")
        self.assertTrue(ok, why)
        self.assertIn("C8 opened", why)

    def test_open_boss_chest_waits_until_it_stands(self):
        """Shown at once, but in the air: it fades in for 2 s, then falls 84 px to the floor (as in stage 00-01)."""
        self.w.chests = [chest(8, 500.0, style=4, shown=True)]
        act, t0, read = self.actor(), self.w.now(), self.sn.chests

        def falling():
            t = self.w.now() - t0
            y = min(255.0, 171.0 + 100.0 * max(0.0, t - 2.0) ** 2)
            self.w.chests[0].update(y=y, state=3 if t < 2.0 else 4 if y < 255.0 else 5)
            return read()
        self.sn.chests = falling
        ok, why = hs_act.open_chest(act, self.sn, act.grid, types.SimpleNamespace(no_react=True), "boss")
        self.assertTrue(ok, why)
        self.assertIn("C8 opened", why)

    def test_open_boss_chest_that_never_shows_fails(self):
        self.w.chests = [chest(8, 500.0, style=4)]
        act = self.actor()
        ok, why = hs_act.open_chest(act, self.sn, act.grid, types.SimpleNamespace(no_react=True), "boss")
        self.assertFalse(ok)
        self.assertIn("has not appeared yet", why)

    def test_open_chest_that_gives_nothing_fails(self):
        self.w.chests, self.w.vanish = [chest(7, 420.0)], True
        act = self.actor()
        ok, why = hs_act.open_chest(act, self.sn, act.grid, types.SimpleNamespace(no_react=True), "nearest")
        self.assertFalse(ok)
        self.assertIn("gave this player nothing", why)

    def test_routing(self):
        for argv, want in ((["drops"], True), (["pickup", "nearest"], True), (["act", "chests"], True),
                           (["act", "open", "C7"], True), (["act", "cast", "x"], True), (["press", "A"], False),
                           (["play", "--at", "kill=pickup"], True)):
            self.assertEqual(hs.api_argv(argv), want, argv)


if __name__ == "__main__":
    unittest.main()
