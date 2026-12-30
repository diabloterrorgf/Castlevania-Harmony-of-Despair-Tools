"""Offline tests of the game API 24 reads (read dlc, read banks), cases that skip on an older build (needs_api), and a
restarted Mod Loader instance keeping its number (hs_mi.MlPads.launch).  T-sense-openhod-read-gaps

    py -3 -I tools/hodsense/test_hs_api_gaps.py"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import hs_api  # noqa: E402
import hs_api_play  # noqa: E402
import hs_clone  # noqa: E402
import hs_mi  # noqa: E402
import hs_run  # noqa: E402
import hs_setup  # noqa: E402
from hodlib import openhodapi  # noqa: E402
from test_hs_api_play import Client, enemy  # noqa: E402

PUPPET = {"state": 7, "attack": 2, "attack_ready": True, "maiden": "a:4:1", "fight": True, "low_health": False}


class Gaps(Client):
    """Client plus entity.anims and sound.banks in pages of 3."""
    anims = {"sprites": [], "parts": [{"anim": 3, "flip": 2, "visible": True, "done": False}] * 4, "complete": True}

    def one(self, name, args):
        if name == "entity.anims":
            return self.anims if any(e["h"] == args["h"] for e in self.en) else None
        if name == "sound.banks":
            self.names.append(name)
            at, n = args.get("from", 0), 7 if args["kind"] == "sound" else 2
            rows = [{"index": i, "name": "%s%d" % (args["kind"], i)} for i in range(n)]
            return {"loaded": n, "capacity": 64, "banks": rows[at:at + 3], "next": at + 3 if at + 3 < n else None}
        return super().one(name, args)

    def call(self, name, args):
        if (v := self.one(name, args)) is None:
            raise openhodapi.ApiError("unavailable", name)
        return v


def sense(enemies, newest=24):
    c = Gaps(list(enemies), newest=newest)
    return hs_api.ApiSense(c), c


class Reads(unittest.TestCase):
    def setUp(self):
        hs_clone.NAMES = {"cpuppet": "puppet.7"}

    def tearDown(self):
        hs_clone.NAMES = {}

    def test_dlc_sample(self):
        sn, _ = sense([enemy(1), enemy(2, kind_name="puppet.7", facing=1.0, vx=2.0, words=PUPPET)])
        s = hs_clone.read(sn, {"read": "dlc", "name": "@cpuppet", "parts": 2})
        self.assertEqual((s["tag"], s["name"], s["x"], s["face"], s["vx"], s["stand_ok"]), ("E2", "puppet.7", 702.0, 1, 2.0, True))
        self.assertEqual((s["nparts"], s["parts"]), (4, [{"anim": 3, "flip": 2, "vis": True, "done": False}] * 2))
        self.assertEqual(s["words"], PUPPET)
        self.assertIsNone(hs_clone.read(sn, {"read": "dlc", "name": "@nosuch"}))

    def test_dlc_base_enemy(self):
        sn, c = sense([enemy(1)])
        c.anims = {"sprites": [{"anim": 5, "flip": 0, "visible": True, "playing": False}], "parts": None, "complete": True}
        s = hs_clone.read(sn, {"read": "dlc", "tag": "E1"})
        self.assertEqual((s["stand_ok"], s["nparts"], s["words"]), (False, 0, None))
        self.assertEqual(s["sprites"], [{"anim": 5, "flip": 0, "vis": True, "playing": False}])

    def test_series_one_drain_point_a_sample(self):
        sn, c = sense([enemy(i) for i in range(50)] + [enemy(99, kind_name="puppet.7", words=PUPPET)])   # (its 2nd page)
        kept, st = {}, {"name": "@cpuppet"}
        self.assertEqual(hs_clone.dlc(sn, st, kept)["tag"], "E99")
        c.groups, c.names = [], []
        self.assertEqual(hs_clone.dlc(sn, st, kept)["tag"], "E99")
        self.assertEqual((c.groups, c.names), ([1], ["stage.enemies"]))
        del c.en[:20]                                    # (the table moved: found on another page)
        self.assertEqual(hs_clone.dlc(sn, st, kept)["tag"], "E99")
        c.en[-1] = enemy(100, kind_name="puppet.7")      # (gone; another one of that name)
        self.assertEqual(hs_clone.dlc(sn, st, kept)["tag"], "E100")
        del c.en[-1]
        self.assertIsNone(hs_clone.dlc(sn, st, kept))

    def test_series(self):
        sn, _ = sense([enemy(2, kind_name="puppet.7", words=PUPPET)])
        r = hs_clone.read(sn, {"read": "dlc", "name": "@cpuppet", "seconds": 0.05, "every_ms": 10})
        self.assertGreaterEqual(r["samples"], 2)
        self.assertEqual((r["flips"], r["side_values"], r["u104_values"]), ([2], [], []))
        row = r["series"][0]
        self.assertEqual((row["anims"], row["sprites"], row["words"]["maiden"]), ([3, 3, 3], [], "a:4:1"))
        json.dumps(r)                                    # (an inst_hs read prints it)

    def test_older_build_and_raw_offsets(self):
        sn, _ = sense([enemy(1)], newest=23)
        for st in ({"read": "dlc", "tag": "E1"}, {"read": "banks"}):
            with self.assertRaisesRegex(hs_api.ApiGap, "needs game API 24 .this build serves 23"):
                sn.banks() if st["read"] == "banks" else hs_clone.read(sn, st)
        sn, _ = sense([enemy(1)])
        for k in ({"fields": ["st:0xF3A8:u32"]}, {"side": 17612}):
            with self.assertRaisesRegex(hs_api.ApiGap, "raw offsets"):
                hs_clone.read(sn, dict({"read": "dlc", "tag": "E1"}, **k))

    def test_banks(self):
        sn, _ = sense([])
        b = sn.banks()
        self.assertEqual((len(b["sb"]), b["sb"][6], b["wb"], b["sb_cap"], b["wb_cap"]),
                         (7, "sound6", ["wave0", "wave1"], 64, 64))

    def test_banks_that_cannot_be_read_raise(self):
        for cap in (None, "no answer"):
            sn, c = sense([])
            one = c.one
            c.one = lambda n, a, one=one, cap=cap: one(n, a) if n != "sound.banks" else \
                {"loaded": None, "capacity": None, "banks": [], "next": None} if cap is None else None
            with self.assertRaisesRegex(RuntimeError, "sound.banks"):
                sn.banks()

    def test_dlc_failed_animation_read_raises(self):
        sn, c = sense([enemy(1)])
        for bad, why in ((None, "no answer"), (dict(c.anims, complete=False), "not whole")):
            c.anims = bad
            with self.assertRaisesRegex(RuntimeError, why):
                hs_clone.read(sn, {"read": "dlc", "tag": "E1"})

    def test_a_refused_paged_read_is_no_empty_stage(self):
        for error, pages in (("no stage", 0), ("unavailable", 0), ("unavailable", 1)):
            sn, c = sense([])
            first = {"solids": [{"key": "a"}], "next": 1}
            one = c.one
            c.one = lambda n, a, one=one: one(n, a) if n != "stage.solids" else first if pages and not (a or {}).get("from") else None

            def call(name, args, error=error):
                raise openhodapi.ApiError(error, name)
            c.call = call
            if error == "no stage":
                self.assertEqual(sn.paged("stage.solids", "solids"), [])
            else:
                with self.assertRaisesRegex(RuntimeError, "stage.solids"):
                    sn.paged("stage.solids", "solids")

    def test_a_paged_read_refused_once_goes_on(self):
        sn, c = sense([])
        one = c.one
        c.one = lambda n, a: one(n, a) if n != "stage.solids" else None
        c.call = lambda n, a: {"solids": [{"key": "a"}], "next": None}
        self.assertEqual(sn.paged("stage.solids", "solids"), [{"key": "a"}])

    def test_a_paged_read_that_stands_still_raises(self):
        with self.assertRaisesRegex(RuntimeError, "stands still"):
            hs_api_play._next({"next": 3}, 3)
        self.assertEqual([hs_api_play._next(r, 3) for r in ({"next": 4}, {"next": None}, None)], [4, None, None])

    def test_autoplay_learns_no_attack_from_words_without_a_mode(self):
        self.assertEqual(hs_api_play.boss_words({"words": PUPPET}), (None, None))
        self.assertEqual(hs_api_play.boss_words({"words": {"state": 4, "mode": 2}}), ((4, 2), None))

    def test_handle_text(self):
        self.assertEqual(hs_api.handle_text(hs_api.handle_u32("e:5:3")), "e:5:3")


def launch(lid, *needs, reuse=False):
    cs = [dict({"id": "%s%d" % (lid, i), "title": "t"}, **({"needs": "user"} if n == "user" else {"needs_api": n} if n else {}))
          for i, n in enumerate(needs)]
    return {"id": lid, "setup": {"reuse": True} if reuse else {}, "cases": cs}


class OpenWaiting(unittest.TestCase):
    """A wait step right after a start keeps trying until its own --timeout; other commands get one try."""

    def go(self, argv, up_at):
        t, tries = [0.0], []

        def open_api():
            tries.append(t[0])
            if t[0] < up_at:
                raise ConnectionError("no pipe")
            return "a.json"
        try:
            r = hs_run.open_waiting(open_api, argv, lambda: t[0], lambda s: t.__setitem__(0, t[0] + s))
        except ConnectionError:
            r = None
        return r, len(tries)

    def test_waits(self):
        self.assertEqual(self.go(["wait", "title", "--timeout", "240"], 45), ("a.json", 46))
        self.assertEqual(self.go(["wait", "title", "--timeout=10"], 45), (None, 11))
        self.assertEqual(self.go(["wait", "title"], 29)[0], "a.json")
        self.assertEqual(self.go(["status"], 45), (None, 1))
        self.assertEqual(self.go(["status"], 0), ("a.json", 1))


class NeedsApi(unittest.TestCase):
    def dead(self, lns, have=23, cases=None):
        return sorted(hs_run.api_dead_launches(lns, cases, lambda ln: have))

    def test_launches_not_started(self):
        self.assertEqual(self.dead([launch("A", 0, 24), launch("B", 24, "user", reuse=True)]), ["B"])
        self.assertEqual(self.dead([launch("A", 0, 24)], cases={"A1"}), ["A"])
        self.assertEqual(self.dead([launch("A", 24), launch("B", 0, reuse=True)]), [])   # (B runs on A's copy)
        self.assertEqual(self.dead([launch("A", 24), launch("B", 24, reuse=True), launch("C", 0)]), ["A", "B"])
        # B's level and mods stay for C, so B runs too; D starts anew and keeps nothing
        self.assertEqual(self.dead([launch("A", 0), launch("B", 24, reuse=True), launch("C", 0, reuse=True)]), [])
        self.assertEqual(self.dead([launch("A", 0), launch("B", 24, reuse=True), launch("D", 0)]), ["B"])
        for have in (24, 0):                             # (0: no stamp, so the game is asked)
            self.assertEqual(self.dead([launch("A", 24)], have), [])

    def run_case(self, have, game=None, c=None):
        ran = []

        class B:
            api_access = "a.json"

            def sense(self):
                if game is None:
                    raise RuntimeError("no game yet")
                return type("S", (), {"api_newest": lambda s: game})()
        r = hs_run.Runner({"kit": "k", "title": "t", "launches": []}, B(), lambda m: None)
        r.build_api = have
        r.mark = lambda: {}
        r.step = lambda *a: (ran.append(1), (True, "x"))[1]
        return r.run_case(c or {"id": "C", "needs_api": 24, "steps": [{"sleep": 1}]}, {}, "")[0], len(ran)

    def test_case(self):
        self.assertEqual(self.run_case(23), ("SKIP", 0))
        self.assertEqual(self.run_case(24), ("PASS", 1))
        self.assertEqual(self.run_case(0, game=23), ("SKIP", 0))
        self.assertEqual(self.run_case(0, game=24), ("PASS", 1))
        self.assertEqual(self.run_case(0), ("PASS", 1))
        self.assertEqual(self.run_case(23, c={"id": "C", "steps": []}), ("PASS", 0))

    def test_stamp(self):
        keep = hs_setup.CFG.get("games_dir")
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "new"))
            with open(os.path.join(d, "new", "openhod.json"), "w") as f:
                json.dump({"game_api": [1, 24]}, f)
            hs_setup.CFG["games_dir"] = d
            try:
                self.assertEqual([hs_run.stamp_newest({"source": s}) for s in ("new", "none")], [24, 0])
            finally:
                hs_setup.CFG.pop("games_dir")
                if keep is not None:
                    hs_setup.CFG["games_dir"] = keep

    def test_check(self):
        def errs(step, api=True, **case):
            s = {"copy": "x", "start": {"fast": True}}
            if api:
                s["api_access"] = {"file": "a.json"}
            return [e for e in hs_run.validate({"kit": "k", "title": "t", "launches": [{"id": "L", "setup": s, "cases": [
                dict({"id": "C", "title": "t", "steps": [step]}, **case)]}]}) if "needs_api" in e]
        for step in ({"read": "banks", "as": "b"}, {"read": "dlc", "name": "@x", "as": "b"},
                     {"watch": "dlc", "name": "@x", "seconds": 1, "as": "b"}):
            self.assertTrue(errs(step), step)
            self.assertEqual(errs(step, needs_api=24), [])
            self.assertEqual(errs(step, api=False), [])
        self.assertTrue(errs({"sleep": 1}, needs_api="24"))
        self.assertTrue(errs({"sleep": 1}, api=False, needs_api=24))


class Restart(unittest.TestCase):
    """hs_run's `ml /api/launch_instance` step -> MlPads.launch."""

    def setUp(self):
        self.games, self.answer = [11], {"ok": True}
        self.mp = hs_mi.MlPads(3, lambda: list(self.games), ".", lambda m: None)
        self.be = hs_run.LiveBackend(11, {}, 1)
        self.be.ml_url, self.be.mi = "http://x", self.mp
        self.be._ml_post = self.post
        self.next = 20

    def post(self, path, body):
        if path.endswith("launch_instance") and not self.answer.get("error"):
            self.next += 1
            self.games.append(self.next)
        return self.answer

    def start(self, n):
        return self.be.ml(None, "/api/launch_instance", {"n": n})

    def test_restarted_instance_keeps_its_number(self):
        self.start(2), self.start(3)
        self.assertEqual([self.mp.pid_of(n) for n in (1, 2, 3)], [11, 21, 22])
        self.games.remove(21)
        self.assertEqual(self.mp.pid_of(2), 21)          # (ended: its last game, nobody else's)
        self.start(2)
        self.assertEqual([self.mp.pid_of(n) for n in (1, 2, 3)], [11, 23, 22])
        self.mp.forget()
        self.games = [31]
        self.assertEqual(self.mp.pid_of(1), 31)

    def test_the_old_game_still_closing(self):
        self.start(2)
        self.mp.pid_of(2)
        self.start(2)                                    # (21 is still in the process list)
        self.assertEqual((self.mp.pid_of(2), self.mp.pid_of(1)), (22, 11))
        self.start(3)
        self.assertEqual((self.mp.pid_of(3), self.mp.pid_of(2)), (23, 22))

    def test_api_step_on_an_instance(self):
        def errs(inst):
            return [e for e in hs_run.validate({"kit": "k", "title": "t", "launches": [{"id": "L", "setup": {
                "copy": "x", "launch_by": "modloader", "ml_pads": 2, "api_access": {"file": "a.json"}}, "cases": [
                    {"id": "C", "title": "t", "steps": [{"api": "online.seed", "inst": inst, "as": "s"}]}]}]}) if "inst" in e]
        self.assertEqual(errs(2), [])
        self.assertTrue(errs(3))
        self.start(2)
        asked = []
        self.be.api_access = "a.json"
        self.be.api_sense = lambda n: asked.append(n) or type("S", (), {"local_slot": lambda s: None, "_client": lambda s: type(
            "C", (), {"call": lambda c, f, a: {"seed": n}})()})()
        self.mp.api, self.mp.backend = True, self.be
        r = hs_run.Runner({"kit": "k", "title": "t", "launches": []}, self.be, lambda m: None)
        v = {}
        ok, txt = r.step({"api": "online.seed", "inst": 2, "as": "s"}, v, {}, "")
        self.assertTrue(ok, txt)
        self.assertEqual((v["s"], self.be.api_inst), ({"seed": 2}, 1))

    def test_refused_start(self):
        self.start(2)
        self.answer = {"http": 400, "error": "instance 2 is running already"}
        self.start(2)
        self.assertEqual((self.mp.pid_of(2), self.mp.due), (21, []))

    def test_refusal_message(self):
        big = json.dumps({"settings": {"name": "x" * 600}, "error": "the host hasn't allowed downloads"})
        self.assertEqual(hs_run.http_error(400, big), {"http": 400, "error": "the host hasn't allowed downloads"})
        self.assertEqual(hs_run.http_error(403, "no"), {"http": 403, "error": "no"})
        self.assertEqual(hs_run.http_error(500, "[1]"), {"http": 500, "error": "[1]"})
        r = hs_run.Runner({"kit": "k", "title": "t", "launches": []}, self.be, lambda m: None)
        for answer, step, ok in (({"http": 400, "error": "no"}, {}, False), ({"http": 400, "error": "no"}, {"ok_http": [400]}, True),
                                 ({"http": 500, "error": "no"}, {"ok_http": [400]}, False), ({"ok": 1}, {"ok_http": [400]}, False),
                                 ({"ok": 1}, {}, True)):
            self.be.ml = lambda _l, _p, _b, answer=answer: answer
            v = {}
            self.assertEqual((r.step(dict({"ml": "/x", "as": "a"}, **step), v, {}, "")[0], v["a"]), (ok, answer))

    def test_expr_names(self):
        def kit(expr, **e):
            return {"kit": "k", "title": "t", "launches": [{"id": "L1", "cases": [
                {"id": "C1", "steps": [{"read": "status", "as": "a"}], "expect": [dict({"expr": expr}, **e)]}]}]}

        def errs(expr, **e):
            return [x for x in hs_run.validate(kit(expr, **e)) if "uses" in x]
        self.assertEqual(errs("sorted(map(str, a)) == [k for k, v in a.items() if (lambda q: q)(v)] and n('x') == 0"), [])
        self.assertIn("mapp", errs("mapp(str, a)")[0])
        self.assertEqual(errs("True", show="b['x']"), [])   # (a warning of --check)
        self.assertIn("uses b:", hs_run.expr_name_errs(kit("True", show="b['x']"), "show")[0])
        self.assertTrue(eval("list(map(str, [1])) == ['1']", {"__builtins__": {}}, dict(hs_run.EXPR_BUILTINS)))

    def test_expr_names_of_another_launch(self):
        def kit(*second):   # (L1 sets a, and its own later case may use it)
            return {"kit": "k", "title": "t", "launches": [
                {"id": "L1", "cases": [{"id": "C1", "steps": [{"read": "status", "as": "a"}], "expect": [{"expr": "a"}]},
                                       {"id": "C2", "steps": [], "expect": [{"expr": "a"}]}]},
                {"id": "L2", "setup": {"reuse": True}, "cases": [
                    {"id": "C3", "steps": list(second), "expect": [{"expr": "a == 1 and not zz"}]}]}]}

        got = [x for x in hs_run.validate(kit({"read": "status", "as": "zz"})) if "uses" in x]
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].startswith("L2/C3: expr uses a: set only in another launch"), got)
        got = [x for x in hs_run.validate(kit({"read": "status", "as": "a"})) if "uses" in x]
        self.assertEqual((len(got), "uses zz: no helper" in got[0]), (1, True))

    def test_asked_while_it_starts(self):
        keep, seen = self.be._ml_post, []

        def post(path, body):
            try:                                         # (the heal thread, before the process is there)
                self.mp.pid_of(2)
            except RuntimeError as e:
                seen.append(str(e))
            return keep(path, body)
        self.be._ml_post = post
        self.start(2)
        self.assertEqual((len(seen), self.mp.pid_of(2)), (1, 21))


if __name__ == "__main__":
    unittest.main()
