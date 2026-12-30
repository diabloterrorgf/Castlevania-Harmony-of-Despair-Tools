"""Offline tests: hs_api.ApiSense (Game-sense over the OpenHoD game API) gives hs_scene.state, hs_save.snapshot,
hodsense.Sense.frame and hs_hits.snap the same shapes as the memory route, and never reads memory.

    py -3 -I tools/hodsense/test_hs_api.py
"""
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [HERE, TOOLS]

import hs_api  # noqa: E402
import hs_hits  # noqa: E402
import hs_run  # noqa: E402
import hs_save  # noqa: E402
import hs_scene  # noqa: E402

PH, EH, SH = "p:5:3", "e:9:2", "a:12:1"


class FakeClient:
    """openhodapi.Client's batch() over canned answers: {name: value or callable(args) -> value}; None = an error."""

    def __init__(self, answers):
        self.answers, self.calls, self.closed = answers, [], False

    def batch(self, calls):
        self.batches = getattr(self, "batches", []) + [[n for n, _ in calls]]
        if self.answers.get("_refuse"):
            from hodlib import openhodapi as oa
            raise oa.ApiError("too long", "the reply is 70000 bytes")
        out = []
        for name, args in calls:
            self.calls.append((name, args))
            a = self.answers.get(name)
            v = a(args) if callable(a) else a
            out.append({"error": "no stage"} if v is None else {"ok": v, "frame": 7})
        return out


def stage_answers(**over):
    a = {
        "game.scene": {"name": "stage", "in_stage": True, "presence": 4, "book": {"state": 3, "page_type": None},
                       "msgbox": 0},
        "stage.manager": {"state": 3, "stage_index": 2, "result": -1, "elapsed": 12.5, "penalty": 0.0, "limit": 1800.0},
        "camera.get": {"zoom": 1.0},
        "players": [{"h": PH, "seat": 0, "local": True, "number": 0}],
        "player.get": {"x": 300.0, "y": 736.0, "state": 4, "facing_left": True, "hp": 80.0, "hp_max": 100.0, "mp": 20.0,
                       "hit_lock": 1, "hurt": [-8.0, -40.0, 8.0, -1.0], "hurt_kind": 2},
        "enemies": [{"h": EH, "kind_name": "Zombie", "x": 744.0, "y": 736.0, "hp": 10.0, "dead": False}],
        "entity.get": {"x": 744.0, "y": 736.0, "vx": -1.0, "vy": 0.0, "facing": -1.0, "hp": 10.0, "hp_max": 12.0,
                       "dead": False, "dying": True, "kind_name": "Zombie", "net_id": 0x0102, "pending_damage": 3.0},
        "stage.records": {"consistent": True, "records": [
            {"list": 0, "role": "attack", "area": 1, "id": 4, "flags": 0x2, "source": PH, "owner": PH, "owner_type": 1,
             "kind": 1, "p": [290.0, 700.0, 320.0, 730.0, 0, 0, 0, 0]},
            {"list": 0, "role": "body", "area": 1, "id": 5, "flags": 0x8, "source": EH, "owner": EH, "owner_type": 4,
             "kind": 2, "p": [10.0, 0, 744.0, 720.0, 0, 0, 0, 0]},
            {"list": 0, "role": "attack", "area": 1, "id": 6, "flags": 0x2, "source": SH, "owner": PH,
             "owner_type": 1, "kind": 1, "p": [700.0, 700.0, 720.0, 720.0, 0, 0, 0, 0]},
            {"list": 0, "role": "attack", "area": 1, "id": 7, "flags": 0x2, "source": PH, "owner": PH, "owner_type": 1,
             "kind": 9, "p": [0] * 8}]},
        "stage.room_at": {"room": 3, "cx": 18, "cy": 45},
        "save.gold": 1234,
        "save.characters": {"local_character": 2, "selected_character": 2},
        "save.inventory": [0] * 5 + [0x31] + [0] * 8325,
        "save.equipment": lambda a: [7] + [0] * 14 if a["character"] == 2 else [0] * 15,
    }
    a.update(over)
    return a


class ApiSenseTest(unittest.TestCase):
    def sense(self, **over):
        self.c = FakeClient(stage_answers(**over))
        return hs_api.ApiSense(self.c)

    def test_handles(self):
        self.assertEqual(hs_api.handle_u32("p:5:3"), 0x00030005)
        self.assertIsNone(hs_api.handle_u32(None))
        self.assertEqual([hs_api.slot_of(n) for n in (0, 3, 32, 39, 16, 65, None, -1)], [1, 4, 9, 16, 17, 66, None, None])
        keys = [hs_api.slot_of(n) for n in range(5000)]   # (an online member's number grows with each rejoin: no last one,
        self.assertEqual(len(set(keys)), 5000)            #  and never two players on one key)
        self.assertGreater(min(keys), 0)

    def test_no_memory(self):
        sn = self.sense()
        with self.assertRaises(hs_api.ApiGap):
            sn.mem.u32(0x82000000)
        with self.assertRaises(hs_api.ApiGap):
            sn.m.read(0x82000000, 4)
        with self.assertRaises(hs_api.ApiGap):
            sn.table()

    def test_scene_stage(self):
        sn = self.sense()
        s = hs_scene.state(sn, grid=True)
        self.assertEqual(s["kind"], "stage")
        self.assertEqual((s["presence"], s["where"], s["book"], s["page"], s["msgbox"]), (4, "stage", "closed", None,
                                                                                            False))
        self.assertEqual((s["mgr_state"], s["stage_index"], s["result"], s["elapsed"], s["limit"], s["penalty"]),
                         (3, 2, -1, 12.5, 1800.0, 0.0))
        self.assertEqual((s["players"], s["px"], s["py"], s["room"], s["zoom"]), (1, 300.0, 736.0, 3, 1.0))
        self.assertIn(("stage.room_at", {"x": 300.0, "y": 735.0}), self.c.calls)
        s2 = hs_scene.state(sn)   # (no grid: no room, as the memory route)
        self.assertIsNone(s2["room"])

    def test_scene_lobby_after_stage(self):
        sn = self.sense(**{"game.scene": {"name": "menu", "in_stage": False, "presence": 7, "book": None,
                                          "msgbox": None},
                           "stage.manager": {"state": 0, "stage_index": 2, "result": -1, "elapsed": 40.0,
                                             "penalty": 0.0, "limit": 1800.0},
                           "players": []})
        s = hs_scene.state(sn)
        self.assertEqual((s["kind"], s["where"], s["mgr_state"], s["elapsed"]), ("menu", "lobby", 0, 40.0))
        self.assertTrue(hs_scene.lobby_after_stage(s))

    def test_scene_menu_result_title_unreadable(self):
        s = hs_scene.state(self.sense(**{"players": [], "game.scene": {"presence": 3, "book": {"state": 5, "page_type": 37},
                                                        "msgbox": -2}}))
        self.assertEqual((s["kind"], s["book"], s["page"], s["msgbox"]), ("result", "open", 37, True))
        s = hs_scene.state(self.sense(**{"game.scene": {"presence": 0, "book": {"state": 3, "page_type": None},
                                                        "msgbox": None}, "stage.manager": {"state": None},
                                         "players": []}))
        self.assertEqual(s["kind"], "title")
        self.assertNotIn("penalty", s)   # (no manager: the key is absent, as the memory route)
        s = hs_scene.state(self.sense(**{"game.scene": None}))
        self.assertEqual(s["kind"], "unreadable")
        s = hs_scene.state(self.sense(**{"game.scene": {"presence": 4, "book": None, "msgbox": None}, "players": []}))
        self.assertEqual(s["kind"], "loading")

    def test_save(self):
        sn = self.sense()
        s = hs_save.snapshot(sn.mem)
        self.assertEqual((s["gold"], s["char"], s["selected"]), (1234, 2, 2))
        self.assertEqual(s["equipped"], {2: [7] + [0] * 14})
        self.assertEqual(s["owned"], {5: (3, 1)})
        self.assertNotIn("mastery", s)   # (an older build answers no mastery words: unknown, never 0)
        self.assertNotIn("mastery", hs_save.from_json(hs_save.to_json(s)))
        self.assertIsNone(hs_run.mastery(s, 2, 5))
        for words, want in (([0] * 5 + [40] + [0] * 44, 40), ([0] * 50, 0), ([None] * 50, None)):
            s = hs_save.snapshot(self.sense(**{"save.mastery": lambda a, w=words: w}).mem, chars=[2])
            self.assertEqual(hs_run.mastery(s, 2, 5), want)
        s = hs_save.snapshot(sn.mem, chars=[1])
        self.assertEqual(s["equipped"], {1: [0] * 15})
        self.assertEqual(hs_save.to_json(s)["owned"], {"5": [3, 1]})
        with self.assertRaises(SystemExit):
            hs_save.snapshot(self.sense(**{"save.inventory": None}).mem)

    def test_frame(self):
        fr = self.sense().frame(tries=1)
        p, e = fr["entities"]
        self.assertEqual((p["tag"], p["kind"], p["handle"], p["slot"], p["face"], p["hp"], p["state"]),
                         ("P1", "P", 0x00030005, 1, -1, 80.0, 4))
        self.assertEqual(p["default_hurt"], (292.0, 696.0, 308.0, 735.0))
        self.assertEqual((e["tag"], e["name"], e["face"], e["hpmax"], e["dead"], e["net"]),
                         ("E9", "Zombie", -1, 12.0, 2, b"\x01\x02"))
        self.assertEqual(len(fr["records"]), 3)   # (kind 9: no shape, dropped as read_shape does)
        r0 = fr["records"][0]
        self.assertEqual((r0["side"], r0["role"], r0["box"], r0["who"]), (0x80000000, "attack", (290.0, 700.0, 320.0,
                                                                                                  730.0), "P1"))
        r1 = fr["records"][1]
        self.assertEqual((r1["shape"], r1["box"], r1["role"], r1["who"]), (2, (734.0, 710.0, 754.0, 730.0), "hurt", "E9"))
        self.assertEqual(fr["records"][2]["who"], "P1")   # (a shot: filed under its owner, the firer)
        self.assertEqual(fr["gt"], 12.5)

    def test_hits_snap(self):
        sn = self.sense()
        cur = hs_hits.snap(sn, sn.frame(tries=1))
        p = cur["ents"][0x00030005]
        self.assertEqual((p["mp"], p["lock"], p["hurt_kind"]), (20.0, 1, 2))
        self.assertEqual(len(p["atk"]), 2)   # (its swing and its shot, both filed under it: as the memory route)
        self.assertEqual((len(p["shot"]), len(p["shot_obj"])), (1, 1))
        e = cur["ents"][0x00020009]
        self.assertEqual((e["pending"], e["net"]), (3.0, b"\x01\x02"))
        self.assertEqual(cur["gt"], 12.5)
        tl = hs_hits.Timeline(sn)
        tl.sample()
        _, evs = tl.sample()
        self.assertEqual(evs, [])

    def test_records_batched_alone(self):
        sn = self.sense()
        sn.frame(tries=1)
        self.assertIn(["stage.records"], self.c.batches)
        self.assertFalse(any("stage.records" in b and len(b) > 1 for b in self.c.batches))

    def test_refused_batch(self):
        with self.assertRaises(RuntimeError):
            self.sense(_refuse=True).frame(tries=1)

    def test_everything_is_a_gap(self):
        with self.assertRaises(hs_api.ApiGap):
            self.sense().entities(everything=True)

    def test_ids_by_uuid(self):   # (game API 6: enemy record + uuid, ids.lookup / ids.uuid, save.kills, save.mastery)
        U = "4f1c2a9e-0000-4000-8000-00000000abcd"
        sn = self.sense(**{
            "enemies": [{"h": EH, "kind_name": "Zombie", "x": 744.0, "y": 736.0, "hp": 10.0, "dead": False,
                         "record": 1046, "uuid": U}],
            "ids.lookup": lambda a: 1046 if (a["kind"], a["uuid"]) == ("enemy", U) else None,
            "ids.uuid": lambda a: U if (a["kind"], a["index"]) == ("enemy", 1046) else None,
            "save.kills": lambda a: 3 if a["enemy"] in (U, 1046) else 0,
            "save.bestiary": [{"uuid": U, "record": 1046, "name": "Zombie", "kills": 3, "seen": True, "hard": False,
                               "first_kill_time": 0, "dormant": False}],
            "save.mastery": lambda a: 12 if (a["character"], a["item"]) == (5, 0x10000) else 0})
        e = [x for x in sn.entities() if x["kind"] == "E"][0]
        self.assertEqual((e["record"], e["uuid"]), (1046, U))
        self.assertEqual((sn.lookup("enemy", U), sn.lookup("item", U), sn.uuid_of("enemy", 1046)), (1046, None, U))
        self.assertEqual((sn.kills(U), sn.kills(1046), sn.kills(7)), (3, 3, 0))
        self.assertEqual(sn.bestiary()[0]["uuid"], U)
        self.assertEqual(sn.mastery(5, 0x10000), 12)
        cl = self.sense(**{"save.cleared": lambda a: {(): [[1, 0]] * 32, ("chapter",): [1, 0],
                                                      ("chapter", "difficulty"): 1}[tuple(sorted(a or {}))]})
        self.assertEqual((cl.cleared(6, 0), cl.cleared(6), len(cl.cleared())), (1, [1, 0], 32))   # (API 16)
        self.assertIsNone(self.sense(**{"save.cleared": None}).cleared(1, 0))
        self.assertIsNone(self.sense(**{"save.kills": None}).kills(U))   # (an error answer: None)
        old = self.sense()   # (a build before API 6: no record / uuid on enemies)
        e = [x for x in old.entities() if x["kind"] == "E"][0]
        self.assertEqual((e["record"], e["uuid"]), (None, None))

    def test_ctrl_through_api(self):   # (read / watch ctrl on OpenHoD: player.get, never memory; GTC 17 fork_cankick)
        import hs_run
        sn = self.sense()
        self.assertEqual(sn.ctrl(["state", "y", "facing", "number"], 1),
                         {"state": 4, "y": 736.0, "facing": 1, "number": 0})   # (facing as ctrlmem's 1 / 0; number: the list)
        self.assertIn(("player.get", {"h": PH, "fields": ["state", "y", "facing_left"]}), self.c.calls)
        self.assertEqual(sn.ctrl(["box_l", "box_b", "box_t"], 1), {"box_l": -8.0, "box_b": -1.0, "box_t": -40.0})
        self.assertIn(("player.get", {"h": PH, "fields": ["hurt"]}), self.c.calls)   # (the box: one "hurt" key)
        self.assertIsNone(sn.ctrl(["state"], 9))                    # (no player 9 offline)
        self.assertEqual(sn.ctrl([], 1), {})                          # (no fields: the player is there)
        for f in ("local", "ctrl+600:i", "entity+0x1E4:u"):   # (player.get has no key for them: named, nothing asked)
            n = len(self.c.calls)
            with self.assertRaises(hs_api.ApiGap):
                sn.ctrl(["state", f], 1)
            self.assertEqual(len(self.c.calls), n)
        for f in ("gravity", "next", "motion", "equip0", "equip+4:u", "ctrl+584:i", "ctrl+608:i"):   # (game API 31's keys: an older
            with self.assertRaises(hs_api.ApiGap) as e:                               #  build says it needs 31)
                sn.ctrl(["state", f], 1)
            self.assertIn("needs game API 31", str(e.exception))
        self.assertEqual(hs_run.Runner.read_sense(sn, {"read": "ctrl", "fields": ["state", "y"]}, 1),
                         {"state": 4, "y": 736.0})
        self.assertEqual(hs_run.Runner.read_sense(sn, {"read": "ctrl", "fields": ["state"]}, "all"),
                         {1: {"state": 4, "entity": None, "local": 1}})
        cur = ["p:5:3"]                     # (the game made the player again: the kept handle fails, looked up once more)
        sn2 = self.sense(players=lambda a: [{"h": cur[0], "number": 0}],
                         **{"player.get": lambda a: {"state": 7} if a["h"] == cur[0] else None})
        self.assertEqual(sn2.ctrl(["state"], 1), {"state": 7})
        cur[0] = "p:5:4"
        self.assertEqual(sn2.ctrl(["state"], 1), {"state": 7})

    def test_ctrl_api_31(self):   # (game API 31: motion, gravity, ma_*, body velocity and the equipment slots by name,
        g = dict(stage_answers()["player.get"], next_state=5, motion=12, gravity=580.0, body_g=-3.5, vx=1.5,  # and a raw
                 equipment=[7, 9] + [0] * 13)                                                              # spec at their offsets)
        sn = self.sense(**{"game.version": {"game_api": [1, 31]}, "player.get": g})
        self.assertEqual(sn.ctrl(["next", "motion", "ctrl+708:f", "body+348:f", "vx", "equip0", "equip+4:u", "equip+56:u"], 1),
                         {"next": 5, "motion": 12, "ctrl+708:f": 580.0, "body+348:f": -3.5, "vx": 1.5, "equip0": 7,
                          "equip+4:u": 9, "equip+56:u": 0})
        self.assertIn(("player.get", {"h": PH, "fields": ["next_state", "motion", "gravity", "body_g", "vx", "equipment"]}),
                      self.c.calls)
        self.assertIsNone(hs_api.ctrl_field("equip+60:u"))   # (past slot 14)
        with self.assertRaises(hs_api.ApiGap):
            sn.ctrl(["ctrl+600:i"], 1)
        g.update(attack_kind=6, can_act=0x01000000, guard_slot=-1, guardian_out=True)
        self.assertEqual(sn.ctrl(["ctrl+608:i", "ctrl+596:u", "entity+0xA64:i", "entity+0xA80:x", "hp_max"], 1),
                         {"ctrl+608:i": 6, "ctrl+596:u": 0x01000000, "entity+0xA64:i": -1, "entity+0xA80:x": 1,
                          "hp_max": 100.0})

    def test_api_31_reads(self):   # (game API 31: sound.cues, the voice flag by name, stage.objects for read shots)
        import hs_clone
        import hs_run
        cues = {"counter": 7, "count": 64, "voice_jp": False, "next": None, "slots": [
            {"index": 0, "state": -1, "start": 7, "name": "VX_PROS_ATKK"}, {"index": 1, "state": 0, "start": 3,
                                                                            "name": "SE_HIT"}]}
        shots = []
        sn = self.sense(**{"game.version": {"game_api": [1, 31]}, "sound.cues": cues,
                           "stage.objects": lambda a: {"objects": list(shots), "next": None}})
        self.assertEqual(sn.cues(["VX_PROS", "VX_PROS_ATK"]), {"gen": 7, "last": "VX_PROS_ATKK", "active": ["VX_PROS_ATKK"],
                                                               "slots": 64, "hits": [[7, -1, "VX_PROS_ATK"]]})
        self.assertEqual(hs_run.Runner.read_sense(sn, {"read": "cues", "name": "SE_"}, 1)["hits"], [[3, 0, "SE_"]])
        self.assertEqual(hs_run.Runner.read_sense(sn, {"read": "mem", "addr": "0x8291cb84"}, 1), 0)
        self.assertIsNone(hs_run._mem_by_name({"read": "mem", "addr": "0x8291cb84", "type": "u8"}))
        with self.assertRaises(hs_api.ApiGap):   # (any other address: still no route)
            hs_run.Runner.read_sense(sn, {"read": "mem", "addr": "0x8291cb88"}, 1)
        shots[:] = [{"h": SH, "kind": 0x18, "type_word": 0x30000, "vtable": 0x821EA188, "owner": EH, "x": 754.0,
                     "y": 700.0, "module": 0x40001000, "module_vtable": 0x89000010},
                    {"h": "a:13:1", "kind": 0x18, "type_word": 0x30000, "owner": PH, "x": 1.0, "y": 1.0}]
        self.assertEqual([o["owner"] for o in sn.objects(0x30000)], [hs_api.handle_u32(EH), hs_api.handle_u32(PH)])
        calls = iter(range(100))
        def grow(a):   # (poll 1 notes the one flying; a second shot is born at poll 2)
            n = next(calls)
            extra = [{"h": "a:14:1", "kind": 0x18, "type_word": 0x30000, "vtable": 0x821EA188, "owner": EH, "x": 760.0,
                      "y": 690.0, "module_vtable": 0x89000010}] if n >= 1 else []
            return {"objects": shots + extra, "next": None}
        self.c.answers["stage.objects"] = grow
        sn.entities = lambda everything=False: [dict(tag="E9", kind="E", handle=hs_api.handle_u32(EH), name="Zombie",
                                                     x=744.0, y=736.0)]   # (stage.players / enemies: test_hs_api_play)
        r = hs_clone.read(sn, {"read": "shots", "name": "Zombie", "seconds": 0.05, "every_ms": 20})
        self.assertEqual((r["owner"], r["total"], r["modules"], r["offsets"]), ("E9", 1, {"89000010": 1}, [(16.0, -46.0)]))

    def test_api_31_check(self):   # (--check: cues / shots / the voice flag need needs_api 31 on an OpenHoD run)
        import hs_run
        self.assertNotIn("cues", hs_run.API_GAP_READS)
        self.assertEqual(hs_run.API_READ_SINCE["mem_by_name"], 31)
        self.assertEqual(hs_run._mem_by_name({"addr": 0x8291CB84}), "voice_jp")
        self.assertIsNone(hs_run._mem_by_name({"addr": ["0x8291cb84", 4]}))

    def test_watch_ctrl_snapshot(self):   # (one player.get snapshot a frame; a failed frame is skipped)
        import time as _t
        import hs_run

        def snap(f, ok):
            return {"snapshot": 1, "frame": f, "data": {"player.get": {"ok": ok, "frame": f} if ok else {"error": "x"}}}
        sn = self.sense()
        c = self.c
        lines = [snap(100, {"state": 1, "y": 736.0}), snap(101, {"state": 12, "y": 700.0}), snap(102, None),
                 snap(103, {"state": 12, "y": 690.0}), snap(104, {"state": 22, "y": 720.0})]
        got = {}

        def next_snapshot(sid, timeout=None):
            if lines:
                return lines.pop(0)
            _t.sleep(0.01)
            return None
        c.snapshot = lambda want, every=1: got.update(want=want, every=every) or 1
        c.next_snapshot, c.unsnapshot = next_snapshot, lambda sid: got.update(unsnapped=sid)
        clk = [0.0]

        def clock():
            clk[0] += 0.01
            return clk[0]
        w = sn.watch_ctrl(1, ["state", "y"], 0.3, 16, clock=clock)
        self.assertEqual([(s["state"], s["frame"]) for s in w], [(1, 100), (12, 101), (12, 103), (22, 104)])
        self.assertEqual((got["want"], got["every"], got["unsnapped"]),
                         ([("player.get", {"h": PH, "fields": ["state", "y"]})], 1, 1))
        self.assertEqual(sn.watch_ctrl(9, ["state"], 0.1, 16, clock=clock), [])   # (no such player: no snapshot)
        with self.assertRaises(hs_api.ApiGap):
            sn.watch_ctrl(1, ["motion"], 0.1)

        class Be:   # (the runner's watch step on an api_access launch takes this route, not the polled one)
            api_access, t = "ck_access.json", 0.0

            def sense(self):
                return sn

            def now(self):
                return self.t

            def sleep(self, s):
                self.t += s

            def pad_seq(self, seq):
                pass
            box_pad = pad_seq

            def hs(self, argv):
                return 0, []
            box_hs = hs
        lines[:] = [snap(7, {"state": 12}), snap(8, {"state": 22})]
        r = hs_run.Runner({"kit": "t", "title": "t", "launches": []}, Be(), out=lambda *_: None)
        ws = r.watch({"watch": "ctrl", "fields": ["state"], "seconds": 0.2, "every_ms": 50, "with_pad": "A:10"})
        self.assertEqual([s["state"] for s in ws], [12, 22])
        self.assertEqual(got["every"], 3)   # (every_ms 50: every 3rd frame)

    def test_api_33(self):   # (game API 33: motion_anim, sound_queue; watch foes: enemies and named shots of each game frame)
        import hs_run
        g = dict(stage_answers()["player.get"], motion=46, motion_anim=54, sound_queue=[317, 8])
        old = self.sense(**{"game.version": {"game_api": [1, 32]}, "player.get": g})
        for f in ("motion_anim", "sound_queue"):
            with self.assertRaisesRegex(hs_api.ApiGap, "needs game API 33"):
                old.ctrl([f, "motion"], 1)
        with self.assertRaisesRegex(hs_api.ApiGap, "needs game API 33"):
            old.watch_foes(["harpy"], 0.1)
        sn = self.sense(**{"game.version": {"game_api": [1, 33]}, "player.get": g})
        self.assertEqual(sn.ctrl(["motion", "motion_anim", "sound_queue"], 1),
                         {"motion": 46, "motion_anim": 54, "sound_queue": [317, 8]})
        self.assertEqual([hs_api.ctrl_api_of(x) for x in (["hp"], ["motion"], ["motion", "sound_queue"])], [0, 31, 33])

        harpy = {"h": EH, "kind_name": "harpy.fs", "x": 1.0, "y": 2.0, "vx": 30.0, "vy": 4.0, "hp": 9,
                 "words": {"state": 3, "sub_state": 3, "timer": 0.5, "windup_speed": 0.0, "carries": False}}
        curse = {"h": SH, "name": "brauner_curse", "x": 5.0, "y": 6.0, "vx": 7.0, "vy": 8.0, "words": {"state": 3, "timer": None}}

        def snap(f, en, ob, more=None):
            return {"snapshot": 1, "frame": f, "data": {
                "stage.enemies": {"ok": {"enemies": en, "next": more}} if en is not None else {"error": "x"},
                "stage.objects": {"ok": {"objects": ob, "next": None}}, "stage.manager": {"ok": {"elapsed": f / 60}}}}
        lines, got, clk = [], {}, [0.0]
        c = self.c
        c.snapshot = lambda want, every=1: got.update(want=want, every=every) or 1
        c.next_snapshot = lambda sid, timeout=None: lines.pop(0) if lines else None
        c.unsnapshot = lambda sid: got.update(unsnapped=sid)

        def clock():
            clk[0] += 0.01
            return clk[0]
        zombie, plain = dict(harpy, kind_name="zombi", words=None), dict(curse, name=None)
        lines[:] = [snap(60, [harpy, zombie], [curse, plain]), snap(61, None, []), snap(62, [], [], 7)]
        w = sn.watch_foes(["Harpy", "brauner"], 0.3, 16, clock=clock)
        self.assertEqual([(r["frame"], r["clock"], r["cut"], [(f["name"], f["shot"]) for f in r["foes"]]) for r in w],
                         [(60, 1.0, False, [("harpy.fs", False), ("brauner_curse", True)]), (62, 62 / 60, True, [])])
        self.assertEqual(w[0]["foes"][0]["words"]["sub_state"], 3)
        self.assertEqual((w[0]["foes"][1]["vy"], w[0]["foes"][1]["h"]), (8.0, SH))
        self.assertEqual((got["every"], got["unsnapped"], got["want"][1]), (1, 1, ("stage.objects", {"type_word": 0x30000})))
        lines[:] = [snap(60, [harpy, zombie], [curse, plain])]
        self.assertEqual([f["name"] for f in sn.watch_foes(None, 0.2, 16, clock=clock)[0]["foes"]],
                         ["harpy.fs", "zombi", "brauner_curse"])
        # Menace's bomb has no record: kind_name None, the API's own name for it; the mummy has no name at all
        bomb = dict(harpy, kind_name=None, name="LastBomb", dead=False, words={"state": 4, "timer": 1.5})
        mum = dict(harpy, kind_name=None, words=None)
        lines[:] = [snap(60, [bomb, mum], [plain])]
        f = sn.watch_foes("lastbomb", 0.2, 16, clock=clock)[0]["foes"]
        self.assertEqual([(x["name"], x["words"]["state"], x["hp"], x["dead"]) for x in f], [("LastBomb", 4, 9, False)])
        lines[:] = [snap(60, [bomb, mum], [plain])]
        self.assertEqual([x["name"] for x in sn.watch_foes(None, 0.2, 16, clock=clock)[0]["foes"]], ["LastBomb", None])

        def errs(step, api, access=True):
            setup = {"copy": "x", "start": {"fast": True}}
            if access:
                setup["api_access"] = {"file": "a.json", "grants": ["read"], "levels": ["read"]}
            case = {"id": "C", "steps": [dict(step, seconds=1)]}
            kit = {"id": "k", "launches": [{"id": "L", "setup": setup, "cases": [dict(case, needs_api=api) if api else case]}]}
            return [e for e in hs_run.validate(kit) if "needs_api" in e or "watch" in e]
        foes, queue = {"watch": "foes", "name": "harpy", "as": "f"}, {"watch": "ctrl", "fields": ["motion", "sound_queue"], "as": "q"}
        for step in (foes, queue):
            self.assertIn('"needs_api": 33', " ".join(errs(step, 31)))
            self.assertEqual(errs(step, 33), [])
        self.assertIn("game API only", " ".join(errs(foes, 0, access=False)))
        self.assertIn("game API only", " ".join(errs(foes, 33, access=False)))

    def test_shape_box(self):
        self.assertIsNone(hs_api.shape_box(2, [0] * 8))
        self.assertEqual(hs_api.shape_box(1, [1, 2, 3, 4, None, None, None, None])[1:5], (1.0, 2.0, 3.0, 4.0))
        self.assertEqual(hs_api.shape_box(2, [2, None, 10, 10, None, None, None, None])[1:5], (8.0, 8.0, 12.0, 12.0))
        self.assertIsNone(hs_api.shape_box(3, [0, 0, 4, 0, 4, 2, 0, None]))
        self.assertIsNone(hs_api.shape_box(1, [0, 0, 5000, 1, 0, 0, 0, 0]))
        self.assertEqual(hs_api.shape_box(3, [0, 0, 4, 0, 4, 2, 0, 2])[1:5], (0.0, 0.0, 4.0, 2.0))
        self.assertTrue(math.isnan(hs_api._num(None)))


if __name__ == "__main__":
    unittest.main()
