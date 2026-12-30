"""Offline tests: on an OpenHoD run every hodsense command and runner step reads through the game API (--api-access),
opens no process memory, and shares one pipe per game (T-sense-openhod-api).

    py -3 -I tools/hodsense/test_hs_api_route.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

import ctrlmem  # noqa: E402
import hodsense as hs  # noqa: E402
import hs_api  # noqa: E402
import hs_run  # noqa: E402
import hs_status  # noqa: E402
from hodlib import openhodapi as oa  # noqa: E402

PH = "p:5:3"


class Game:
    """A fake client: canned reads, and the test commands acting on its enemies."""

    closed = False

    def __init__(self, refuse=()):
        self.refuse, self.calls = set(refuse), []
        self.en = [dict(h="e:%d:1" % i, x=700.0, y=736.0, vx=0.0, vy=0.0, facing=1.0, hp=10.0, hp_max=12.0, dead=False,
                        dying=False, kind_name=n, net_id=i, pending_damage=0.0, boss=False)
                   for i, n in ((1, "zombi"), (2, "imp"), (3, "imp"))]
        self.en.append(dict(self.en[0], h="e:9:1", kind_name="last", net_id=0xFFFF, hp=200000.0, hp_max=200000.0, boss=True))
        self.mgr = {"state": 3, "stage_index": 1, "result": 0, "elapsed": 12.5, "penalty": 0.0, "limit": 1800.0}

    def close(self):
        self.closed = True

    ticking = False

    def answer(self, name, a):
        a = a or {}
        if name == "stage.manager" and self.ticking:
            self.mgr["elapsed"] += 0.05
        e = next((e for e in self.en if e["h"] == a.get("h")), None)
        if name == "stage.set_time":
            self.mgr.update(a)
            return dict(a)
        if name == "entity.set_hp":
            e["hp"] = a["hp"]
            return {"hp": a["hp"]}
        if name == "entity.kill":
            e.update(hp=0.0, dying=True)
            return {"killed": True}
        if name == "entity.remove":
            self.en.remove(e)
            return {"removed": True}
        row = {"h": PH, "seat": 0, "local": True, "number": 0, "x": 300.0, "y": 736.0, "state": 4, "facing_left": True,
               "hp": 80.0, "hp_max": 100.0, "mp": 20.0, "mp_max": 60.0, "character": 3, "hit_lock": 1, "hurt_kind": 2,
               "invulnerable": 8, "hurt": [-8.0, -40.0, 8.0, -1.0]}
        return {"game.version": {"game_api": [1, 19]}, "stage.players": [row], "player.get": row, "save.gold": 1234,
                "players": [{k: row[k] for k in ("h", "seat", "local", "number")}],
                "stage.enemies": {"enemies": self.en, "next": None}, "stage.manager": self.mgr,
                "stage.records": {"records": []}, "game.scene": {"presence": 4, "book": None, "msgbox": 0},
                "camera.get": {"zoom": 2.0, "scroll_x": 100.0, "scroll_y": 50.0, "back_w": 1280, "back_h": 720},
                "stage.room_at": {"room": 3}}.get(name)

    def call(self, name, args=None):
        self.calls.append((name, args))
        if name in self.refuse:
            raise oa.ApiError("permission", "", "test")
        v = self.answer(name, args)
        if v is None:
            raise oa.ApiError("no stage", name)
        return v

    def batch(self, calls):
        return [{"error": "no stage"} if (v := self.answer(n, a)) is None else {"ok": v} for n, a in calls]

    def batches(self, groups):
        return [self.batch(g) for g in groups]


class RouteTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.file = os.path.join(self.dir.name, "a.json")
        self.launch("L1")
        self.made = []

        def make(path, **kw):
            self.made.append(Game())
            self.made[-1].ticking = True
            return self.made[-1]
        for p in (mock.patch.object(oa.Client, "from_access", side_effect=make),
                  mock.patch.object(ctrlmem, "Live", side_effect=AssertionError("opened the game's memory"))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(hs_api._POOL.clear)

    def launch(self, name):
        with open(self.file, "w") as f:
            json.dump({"instance": 1, "launch_id": name, "tokens": {"read": "t"}}, f)

    def run_main(self, *argv):
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                rc = hs.main(["--pid", "1", "--api-access", self.file] + list(argv))
        except SystemExit as e:
            return 1, buf.getvalue() + str(e.code)
        return rc, buf.getvalue()

    def test_which_commands(self):
        for line, want in (("status", True), ("--player 2 read status", True), ("--player=2 read status", True),
                           ("wait stage", True), ("nav goto --xy 1 2", True), ("overlay x", True), ("hits", True),
                           ("lobby create", True), ("lobby check", False), ("burst a --n 3", False),
                           ("burst a --when-ctrl state>=3", True), ("burst a --when-ctrl=state>=3", True),
                           ("key F7", False), ("close", False), ("pixels --color a=FF0000", False), ("", False)):
            self.assertEqual(hs.api_argv(line.split()), want, line)

    def test_commands(self):
        for argv, text in ((["status"], "P1 hp=80/100 mp=20 st=4 hurt=2 lock=1 inv=8 local"),
                           (["wait", "stage", "--timeout", "1"], "PASS wait stage: stage"), (["scene"], "room 3"),
                           (["read", "status"], '"hpmax": 100.0'), (["sense"], "zombi"),
                           (["hits", "--seconds", "0"], "")):
            rc, out = self.run_main(*argv)
            self.assertEqual(rc, 0, (argv, out))
            self.assertIn(text, out)
        self.assertTrue(all(g.closed for g in self.made))   # (each command alone closed its pipe)

    def test_a_read_without_an_api_route_is_a_fail_line(self):
        for argv in (["read", "banks"], ["read", "dlc"], ["read", "music"], ["windows"], ["scene", "tree"], ["sense", "--all"], ["instances"]):
            rc, out = self.run_main(*argv)
            self.assertEqual(rc, 1, argv)
            self.assertTrue(out.strip().splitlines()[-1].startswith("FAIL"), out)

    def test_no_game(self):
        os.remove(self.file)
        rc, out = self.run_main("status")
        self.assertEqual(rc, 1)
        self.assertIn("FAIL status: the game API is not there", out)

    def test_one_pipe_for_the_process(self):
        a, b = hs_api.open_sense(self.file), hs_api.open_sense(self.file)
        self.assertIs(a.api, b.api)
        self.run_main("status")
        self.assertEqual(len(self.made), 1)
        a.close()
        self.assertFalse(self.made[0].closed)
        b.close()
        self.assertTrue(self.made[0].closed)
        c = hs_api.open_sense(self.file)
        self.launch("L2")   # (a new start of the game: the old pipe is not its)
        self.assertIsNot(hs_api.open_sense(self.file).api, c.api)

    def test_camera(self):
        c = hs.live_camera(hs_api.ApiSense(Game()))
        self.assertEqual(c.to_screen(100.0, 100.0), (100.0, 250.0))
        g = Game()
        g.answer = lambda n, a: None
        self.assertIsNone(hs.live_camera(hs_api.ApiSense(g)))

    @staticmethod
    def zoomed_out(line='{"zoom": 0.5, "scroll_x": -330, "scroll_y": 12, "back_w": 1280, "back_h": 720}'):
        """A game whose camera.get answers this JSON line: the API writes a whole number without a decimal point."""
        g, plain = Game(), Game.answer
        g.answer = lambda n, a: json.loads(line) if n == "camera.get" else plain(g, n, a)
        return g

    def test_camera_with_whole_numbers(self):
        c = hs.live_camera(hs_api.ApiSense(self.zoomed_out()))
        self.assertEqual((c.src, c.to_screen(300.0, 736.0)), ("game API", (480.0, 380.0)))
        one = '{"zoom": 1, "scroll_x": 0, "scroll_y": 0, "back_w": 1280, "back_h": 720}'
        self.assertEqual(hs.live_camera(hs_api.ApiSense(self.zoomed_out(one))).to_screen(5.0, 6.0), (5.0, 6.0))
        none = '{"zoom": null, "scroll_x": 0, "scroll_y": 0, "back_w": 1280, "back_h": 720}'
        self.assertIsNone(hs.live_camera(hs_api.ApiSense(self.zoomed_out(none))))

    def overlay_shot(self, game):
        """The picture `overlay shot` saves for this game, over a grey window capture 1280x720, and what it prints."""
        from PIL import Image
        grey = Image.new("RGB", (1280, 720), (90, 90, 90))
        cells = hs.Grid(100, 60, bytes(3 if y == 46 else 0 for y in range(60) for _ in range(100)), bytes(6000), "test")
        with mock.patch.object(hs, "get_grid", return_value=cells), \
                mock.patch.object(hs, "window_of_pid", return_value=7), mock.patch.object(hs, "mirror_shot"), \
                mock.patch.dict(sys.modules, winshot=types.SimpleNamespace(grab=lambda h: grey)), \
                mock.patch.object(oa.Client, "from_access", side_effect=lambda path, **kw: game):
            rc, out = self.run_main("--shots-dir", self.dir.name, "overlay", "shot", "--scale", "1")
        self.assertEqual(rc, 0, out)
        with Image.open(os.path.join(self.dir.name, "shot.png")) as im:
            return im.convert("RGB"), out

    def test_overlay_follows_a_zoomed_out_camera(self):
        im, out = self.overlay_shot(self.zoomed_out())
        self.assertNotIn("camera unknown", out)
        self.assertNotEqual(im.getpixel((900, 384)), (90, 90, 90))   # (row 46, y 736-752: 380-388 on the screen)
        self.assertEqual(im.getpixel((900, 376)), (90, 90, 90))
        self.assertEqual(im.getpixel((900, 392)), (90, 90, 90))
        self.assertEqual(im.getpixel((480, 380)), (255, 255, 0))     # (the player's cross)

    def test_overlay_without_a_camera_draws_nothing(self):
        g, plain = Game(), Game.answer
        g.answer = lambda n, a: None if n == "camera.get" else plain(g, n, a)
        im, out = self.overlay_shot(g)
        self.assertIn("camera unknown", out)
        self.assertEqual(im.crop((0, 20, 1280, 720)).getcolors(), [(1280 * 700, (90, 90, 90))])
        self.assertGreater(len(im.crop((0, 0, 200, 20)).getcolors()), 1)   # (the words)

    def test_status_dict(self):
        p, = hs_status.players(hs_api.ApiSense(Game()))
        self.assertEqual((p["slot"], p["char"], p["local"], p["dead"], p["invuln"]), (1, 3, 1, False, 8))

    def test_runner_reads(self):
        sn = hs_api.ApiSense(Game())
        en = hs_run.Runner.read_sense(sn, {"read": "enemies", "names": ["imp"]}, 1)
        self.assertEqual(sorted(en), ["2", "3"])
        self.assertEqual(en["2"]["dead"], 0)
        al = hs_run.Runner.read_sense(sn, {"read": "ctrl", "fields": ["state", "x"]}, "all")
        self.assertEqual(al, {1: {"state": 4, "x": 300.0, "entity": None, "local": 1}})

    def write(self, verb, a, g=None, **kw):
        self.g = g or Game()
        return hs_run.api_test_write(hs_api.ApiSense(self.g), verb, a, wait=0.0, sleep=lambda s: None, **kw)

    def test_end_stage(self):
        ok, txt = self.write("end_stage", 5)
        self.assertTrue(ok, txt)
        self.assertEqual(self.g.calls, [("stage.set_time", {"elapsed": 12.5, "limit": 17.5})])
        g = Game()
        g.mgr["state"] = 0
        ok, txt = self.write("end_stage", True, g)
        self.assertFalse(ok or g.calls, txt)

    def test_enemy_writes(self):
        ok, txt = self.write("boss_hp", 500.0)
        self.assertTrue(ok, txt)
        self.assertEqual(self.g.calls, [("entity.set_hp", {"h": "e:9:1", "hp": 500.0})])
        ok, txt = self.write("remove_enemy", "Zombi")
        self.assertTrue(ok, txt)
        self.assertEqual(self.g.calls, [("entity.remove", {"h": "e:1:1"})])
        ok, txt = self.write("poison_kill", "imp", pick="last")
        self.assertTrue(ok, txt)
        self.assertEqual(self.g.calls, [("entity.kill", {"h": "e:3:1"})])

    def test_enemy_writes_refused(self):
        for verb, a, kw, why in (("remove_enemy", "imp", {}, "2 live enemies"), ("remove_enemy", "last", {}, "boss byte"),
                                 ("poison_kill", "bat", {}, "0 live enemies"), ("boss_hp", 300000.0, {}, "would not lower"),
                                 ("poison_kill", "zombi", {"vt": "82001234"}, "vt is a game address")):
            ok, txt = self.write(verb, a, **kw)
            self.assertFalse(ok or self.g.calls, txt)
            self.assertIn(why, txt)
        ok, txt = self.write("poison_kill", "zombi", Game(refuse=["entity.kill"]))
        self.assertFalse(ok)
        self.assertIn("needs the test level", txt)

    def test_kit_check(self):
        def errs(step, levels):
            kit = {"id": "k", "launches": [{"id": "L", "setup": {"copy": "x", "start": {"fast": True}, "api_access": {
                "file": "a.json", "grants": levels, "levels": levels}}, "cases": [{"id": "C", "steps": [step]}]}]}
            return [e for e in hs_run.validate(kit) if "OpenHoD run" in e]
        self.assertTrue(errs({"poison_kill": "zombi"}, ["read"]))
        self.assertFalse(errs({"poison_kill": "zombi"}, ["read", "test"]))
        self.assertTrue(errs({"read": "banks", "as": "b"}, ["read"]))
        self.assertFalse(errs({"read": "status", "as": "b"}, ["read"]))
        for kind in ("cues", "music"):   # (a watch reads the same memory: kit same_name passed the check and failed in the game)
            self.assertTrue(errs({"read": kind, "as": "b"}, ["read"]), kind)
            self.assertTrue(errs({"watch": kind, "name": "VX_A", "seconds": 1, "as": "b"}, ["read"]), kind)
        self.assertFalse(errs({"watch": "ctrl", "fields": ["hp"], "seconds": 1, "as": "b"}, ["read"]))


if __name__ == "__main__":
    unittest.main()
