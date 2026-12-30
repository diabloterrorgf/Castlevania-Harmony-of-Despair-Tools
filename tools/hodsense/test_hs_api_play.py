"""Offline tests: autoplay's reads over the OpenHoD game API (hs_api_play, game API 19) give hs_nav, hs_play, hs_act and
hs_stage the shapes their memory twins give, and touch no memory.

    py -3 -I tools/hodsense/test_hs_api_play.py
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
import hs_nav  # noqa: E402
import hs_play  # noqa: E402
import hs_ride  # noqa: E402
import hs_stage  # noqa: E402

PH = "p:5:3"
PU = 3 << 16 | 5


def enemy(i, **over):
    return dict({"h": "e:%d:1" % i, "x": 700.0 + i, "y": 736.0, "vx": 0.0, "vy": 0.0, "facing": -1.0, "hp": 10.0,
                 "hp_max": 12.0, "dead": False, "dying": False, "kind_name": "zombi", "net_id": i, "pending_damage": 0.0,
                 "boss": False}, **over)


class Client:
    """Canned answers, stage.enemies in pages of 40; notes the groups sent together."""

    closed = False

    def __init__(self, enemies, newest=19, **answers):
        self.en, self.groups, self.names = enemies, [], []
        self.a = dict({
            "game.version": {"game_api": [1, newest]},
            "stage.players": [{"h": PH, "seat": 0, "local": True, "number": 0, "x": 300.0, "y": 736.0, "state": 4,
                               "facing_left": True, "hp": 80.0, "hp_max": 100.0, "mp": 20.0, "mp_max": 60.0,
                               "body_x": 301.0, "character": 3, "item": 8, "item_count": 5, "item_lock": 0,
                               "item_message": False, "guardian_out": True, "skill_cost": 25, "held": False,
                               "use_prompt": False, "hit_lock": 0, "hurt": [-8.0, -40.0, 8.0, -1.0], "hurt_kind": 0}],
            "stage.manager": {"state": 3, "stage_index": 1, "elapsed": 12.5},
            "stage.list": [{"chapter": 1, "stage": "stage00_00"}, {"chapter": 2, "stage": "stage01_00"}],
            "stage.records": {"consistent": True, "records": []},
            "game.scene": {"difficulty": 1},
            "player.loadout": {"slots": [1, 0, None] + [0] * 11 + [8], "guardian": None},
            "save.inventory": [0x30] * 16,
        }, **answers)

    def one(self, name, args):
        self.names.append(name)
        if name == "stage.enemies":
            at = (args or {}).get("from", 0)
            ids = lambda e: {"record": e.get("record", 60), "uuid": e.get("uuid", "u-%s" % e["h"])}  # noqa: E731
            rows = [dict({k: v for k, v in e.items() if k not in ("record", "uuid")},   # (no ids: no such keys)
                         **(ids(e) if (args or {}).get("ids") else {})) for e in self.en[at:at + 40]]
            return {"enemies": rows, "next": at + 40 if at + 40 < len(self.en) else None}
        return self.a.get(name)

    def batch(self, calls):
        self.groups.append(1)
        return [{"error": "x"} if (v := self.one(n, a)) is None else {"ok": v} for n, a in calls]

    def batches(self, groups):
        out = [self.batch(g) for g in groups]
        self.groups = self.groups[:-len(groups)] + [len(groups)]
        return out


def sense(enemies=(), **kw):
    c = Client(list(enemies), **kw)
    return hs_api.ApiSense(c), c


class T(unittest.TestCase):
    def test_frame_in_one_go(self):
        sn, c = sense([enemy(1)])
        sn.frame()   # (the first asks the version and the new enemy's uuid too)
        del c.groups[:], c.names[:]
        fr = sn.frame()
        self.assertEqual(c.groups, [2])   # (two lines sent together: one drain point)
        p, e = fr["entities"]
        self.assertEqual((p["tag"], p["handle"], p["x_body"], p["mpmax"]), ("P1", PU, 301.0, 60.0))
        self.assertEqual((e["tag"], e["name"], e["uuid"], e["record"]), ("E1", "zombi", "u-e:1:1", 60))
        self.assertEqual(fr["gt"], 12.5)

    def test_same_handle_next_stage(self):   # (the handle table starts over with each stage)
        sn, c = sense([enemy(1)])
        sn.frame()
        c.en[:] = [enemy(1, kind_name="skele", record=61, uuid="u-skele")]
        e = sn.frame()["entities"][1]
        self.assertEqual((e["name"], e["uuid"], e["record"]), ("skele", "u-skele", 61))
        c.names.clear()
        sn.frame()
        self.assertEqual(c.names.count("stage.enemies"), 1)   # (known again: no second read)

    def test_more_than_64_enemies(self):
        sn, _ = sense([enemy(i) for i in range(1, 151)])
        tags = [e["tag"] for e in sn.frame()["entities"] if e["kind"] == "E"]
        self.assertEqual(tags, ["E%d" % i for i in range(1, 151)])

    def test_old_build_says_so(self):
        sn, _ = sense(newest=18)
        for f in (sn.solids, sn.warps, sn.walls, sn.maidens, sn.difficulty, lambda: sn.player_row(1)):
            with self.assertRaisesRegex(hs_api.ApiGap, "needs game API 19 .this build serves 18"):
                f()

    def test_solids(self):
        rows = [{"key": 900, "id": 7, "flags": 3, "area": 0, "kind": 1, "p": [40.0, 30.0, 10.0, 20.0]},
                {"key": 901, "id": 8, "flags": 1, "area": 0, "kind": 2, "p": [100.0, 50.0, 8.0]},
                {"key": 902, "id": 9, "flags": 0x80000008, "area": 1, "kind": 3, "p": [0, 1, 4, 1, 4, 9, 0, 9]},
                {"key": 903, "id": 1, "flags": 1, "area": 1, "kind": None, "p": []}]
        sn, _ = sense(**{"stage.solids": {"consistent": True, "solids": rows, "next": None}})
        s = hs_nav.live_solids(sn)
        self.assertEqual([v["box"] for v in s], [(10.0, 20.0, 40.0, 30.0), (92.0, 42.0, 108.0, 58.0), (0.0, 1.0, 4.0, 9.0),
                                                 None])
        self.assertEqual([(v["on"], v["floor"], v["solid"], v["oneway"], v["water"]) for v in s[:3]],
                         [(True, True, True, False, False), (True, True, False, True, False),
                          (False, False, False, False, True)])
        nav = types.SimpleNamespace(a=types.SimpleNamespace(sn=sn))
        self.assertEqual(hs_ride.RideNav.mover_box(nav, {"obj": 901}), (92.0, 42.0, 108.0, 58.0))
        self.assertIsNone(hs_ride.RideNav.mover_box(nav, {"obj": 5}))

    def gimmicks(self, **maiden):
        return {"stage.gimmicks": {"next": None, "gimmicks": [
            {"h": "a:1:1", "kind": "break_wall", "state": 2, "x": 320, "y": 480, "w_px": 16, "h_px": 64, "hits": 3,
             "broken": False},
            {"h": "a:2:1", "kind": "warp_mirror", "state": 2, "mode": 2, "a": [100, 200], "b": [900, 208],
             "player_end": -1, "warping": 0},
            {"h": "a:3:1", "kind": "erase_wall", "state": 3, "x": 64, "y": 32, "triggered": True},
            dict({"h": "a:4:1", "kind": "iron_maiden", "state": 4, "x": 500.0, "y": 400.0, "trap": True,
                  "box": [492.0, 368.0, 508.0, 400.0], "holds": PH, "fired": True}, **maiden)]}}

    def test_gimmicks(self):
        sn, _ = sense(**self.gimmicks())
        w, = hs_nav.live_warps(sn)
        self.assertEqual((w["a"], w["b"], w["mode"], w["end"]), ((100.0, 200.0), (900.0, 208.0), 2, -1))
        b, h = hs_nav.live_walls(sn)
        self.assertEqual((b["kind"], b["box"], b["hits"], b["broken"]), ("break", (320.0, 480.0, 336.0, 544.0), 3, False))
        self.assertEqual((h["kind"], h["spot"], h["broken"], h["trigger"]), ("hidden", (64, 32), True, True))
        self.assertEqual(sense(**self.gimmicks(trap=False))[0].maidens(), [])

    def test_sync_traps(self):
        sn, c = sense(**self.gimmicks())
        c.a["stage.players"][0]["held"] = True
        got = []
        nm = types.SimpleNamespace(set_traps=lambda b: got.append(b), trap_hurt=[])
        b = types.SimpleNamespace(nm=nm, sn=sn, a=types.SimpleNamespace(player=1), now=lambda: 5.0, log=print,
                                  TRAP_POLL_S=0.4)
        b._sync_traps_api = lambda *x: hs_play.LiveBody._sync_traps_api(b, *x)
        b._plan_traps = lambda *x: hs_play.LiveBody._plan_traps(b, *x)
        sn.frame()
        self.assertEqual(hs_play.LiveBody.sync_traps(b), 1)
        self.assertEqual(got[0], hs_nav.traps_hurt([(492.0, 368.0, 508.0, 400.0)]))
        st = b._traps["stats"]
        self.assertEqual((st["ticks"], st["trapped"], st["trapped_boss"], st["grabs_boss"]), (1, 1, 1, 1))

    def test_player_items(self):
        sn, _ = sense()
        p = hs_act.player(sn, 1)
        self.assertEqual((p["char"], p["hpmax"], p["mpmax"], p["local"], p["handle"]), (3, 100.0, 60.0, 1, PU))
        self.assertEqual(hs_act.equipment(sn, p), ([1, 0, 0] + [0] * 11 + [8], 5))
        self.assertEqual(hs_act.live_count(sn, 1, 8), 5)
        self.assertIsNone(hs_act.live_count(sn, 1, 9))   # (another item in the slot: not a use)
        self.assertEqual(hs_act.save_copies(sn, 8), 3)
        self.assertTrue(hs_act.guardian_out(sn, p))
        _, rows = hs_act.attacks(sn, 1)
        self.assertEqual(next(r["cost"] for r in rows if r["slot"] == "RB"), 25)
        self.assertIsNone(hs_act.player(sn, 2))

    def test_stage_facts(self):
        sn, _ = sense([enemy(1), enemy(2, boss=True, kind_name="FAFNI")])
        self.assertEqual(hs_stage.stage_name(sn), "stage01_00")
        self.assertEqual(hs_stage.layer_of(sn), "hard")
        self.assertEqual([b[0] for b in hs_stage.live_bosses(sn)], ["FAFNI"])

    def test_snap(self):
        w = {"state": 7, "mode": 3, "target_x": 2090.2, "target_y": 816.0, "intro_done": 1, "intro_step": 5,
             "default_target": 1, "on_floor": 0, "on_ledge": 1}
        sn, _ = sense([enemy(1), enemy(2, boss=True, kind_name="last", words=w)])
        body = types.SimpleNamespace(sn=sn, rules=None, a=types.SimpleNamespace(player=1),
                                     g=types.SimpleNamespace(room=lambda x, y: 4))
        z, boss = hs_play.LiveBody.snap_of(body, sn.frame())["enemies"]
        self.assertFalse(z["boss"] or "ai" in z or "extra" in z)
        self.assertTrue(boss["boss"])
        self.assertEqual(boss["ai"], (7, 3))
        self.assertEqual(boss["extra"], dict(intro=1, step=5, state=7, tx=2090.2, ty=816.0, deft=1, floor=0, ledge=1,
                                             pick=3))

    def test_no_memory_with_access(self):
        with self.assertRaisesRegex(SystemExit, "no game API route yet"):
            hs.open_reader(types.SimpleNamespace(api_access="x.json", cmd="census", snapshot=None, pid=1))


if __name__ == "__main__":
    unittest.main()
