"""Tests of the wait for a running stage after a direct play start (hs_scene.wait_playable, Runner.await_stage): a
synthetic game whose stage loads slowly, hangs, closes or shows no map yet, with a virtual clock."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hodsense as hs   # noqa: E402
import hs_gone          # noqa: E402
import hs_menu          # noqa: E402
import hs_run           # noqa: E402
import hs_scene         # noqa: E402

MG = 0x52000000


class Game:
    """A stage that loads until `load` s, stands still until `clock` s (an intro), and then runs; its map header is there
    from `header` s on. files: while it loads, one more file is there every 10 s."""

    def __init__(self, load=2.0, clock=2.0, header=0.0, files=True, serve=0.0):
        self.m, _ = hs.synth()
        self.m.blocks[hs.GAME_STATE] = bytes(0x2000)
        hs_menu.SimMenu(self.m)
        self.m.blocks[MG] = bytes(0x110)
        self.m.put(hs_scene.STAGE_MGR, ">I", MG)
        self.m.put(hs.GAME_STATE + 0x1013, ">B", 4)
        self.st = self.m.u32(hs.STAGE) if hasattr(self.m, "u32") else hs.Sense(self.m).mem.u32(hs.STAGE)
        self.hd = hs.Sense(self.m).mem.u32(self.st + 16)
        self.load, self.clock, self.header, self.files, self.serve = load, clock, header, files, serve
        self.t = self.reads = 0
        self.sleep(0)

    def sleep(self, d):
        self.t += d
        loading = self.t < self.load
        self.m.put(MG + 4, ">I", 1 if loading else 3)
        self.m.put(MG + 0x48, ">I", int(self.t // 10) if self.files else 0)
        self.m.put(MG + 0x50, ">f", max(0.0, self.t - self.clock) if not loading else 0.0)
        self.m.put(self.st + 16, ">I", self.hd if self.t >= self.header else 0)

    def now(self):
        return self.t

    def sense(self):
        self.reads += 1
        if self.t < self.serve:
            raise ConnectionError("no pipe yet")
        return hs.Sense(self.m)

    def wait(self, **kw):
        return hs_scene.wait_playable(self.sense, sleep=self.sleep, now=self.now, **kw)


class Watch:
    """hs_gone.ACTIVE's watch of a game that closes normally at `at` s."""
    _next, crash = 0.0, None

    def __init__(self, game, at):
        self.g, self.at = game, at

    def crashed(self):
        return None

    def ended(self):
        return self.g.t >= self.at


class Wait(unittest.TestCase):
    def tearDown(self):
        hs_gone.ACTIVE[0] = None

    def test_waits_for_the_clock_and_the_map(self):
        for kw, at in (({}, 2.0), ({"clock": 9.0}, 9.0), ({"header": 7.0}, 7.0), ({"serve": 5.0}, 5.0)):
            g = Game(**kw)
            s, secs = g.wait()
            self.assertTrue(at <= g.t < at + 0.5, (kw, g.t))
            self.assertTrue(s["running"])
            self.assertAlmostEqual(secs, g.t)

    def test_a_slow_load_does_not_count(self):
        g = Game(load=2000.0, clock=2050.0)
        g.wait()
        self.assertTrue(2050 <= g.t < 2051, g.t)

    def test_limits(self):
        g = Game(load=1e9, files=False)   # (a load that hangs)
        with self.assertRaisesRegex(RuntimeError, "nothing new for 600 s"):
            g.wait()
        self.assertTrue(600 <= g.t < 601, g.t)
        g = Game(clock=1e9)               # (a stage whose clock never moves)
        with self.assertRaisesRegex(RuntimeError, r"no running stage after 18\d s: stage .*clock 0.00.*FROZEN"):
            g.wait()
        g = Game(header=1e9)
        with self.assertRaisesRegex(RuntimeError, "map header not readable"):
            g.wait()
        g = Game(serve=1e9)
        with self.assertRaisesRegex(RuntimeError, "no pipe yet"):
            g.wait(limit=20)
        self.assertTrue(20 <= g.t < 21, g.t)

    def test_a_closed_game_ends_it(self):
        g = Game(load=1e9)
        hs_gone.ACTIVE[0] = Watch(g, 4.0)
        with self.assertRaisesRegex(RuntimeError, "the game closed before its stage ran"):
            g.wait()
        self.assertTrue(4 <= g.t < 5, g.t)

    def test_the_api_route(self):
        from hs_api import ApiGap

        class Api:
            api = True

            def __init__(self, answer):
                self.answer = answer

            def _need18(self, name, args):
                if isinstance(self.answer, Exception):
                    raise self.answer
                return self.answer
        for answer, want in (({"w": 80, "h": 45, "runs": []}, True), (None, False), (ApiGap("needs 18"), True),
                             (RuntimeError("stage.cells: unavailable: map header"), False)):
            self.assertIs(hs_scene.map_header(Api(answer)), want, answer)


class Backend:
    def __init__(self, game):
        self.sense, self.sleep, self.now = game.sense, game.sleep, game.now


class Await(unittest.TestCase):
    def runner(self, game, due=True, api=0):
        self.lines = []
        r = hs_run.Runner({"launches": []}, Backend(game), self.lines.append)
        r.stage_due, r.build_api = due, api
        return r

    def test_the_first_case_that_needs_the_stage(self):
        g = Game(load=30.0, clock=30.0)
        r = self.runner(g, api=20)
        for c in ({"needs": "user", "steps": [{"press": "A"}]}, {"steps": [{"run": ["x"]}]},
                  {"needs_api": 26, "steps": [{"press": "A"}]}):
            r.await_stage(dict(c, id="x"))
            self.assertTrue(r.stage_due and g.reads == 0, c)
        r.await_stage({"id": "EN3", "steps": [{"sleep": 1}, {"shot": "x"}]})
        self.assertFalse(r.stage_due)
        self.assertTrue(30 <= g.t < 31, g.t)
        self.assertIn("the stage runs after 30.", self.lines[0])
        n = g.reads
        r.await_stage({"id": "EN4", "steps": [{"shot": "x"}]})   # (once a launch)
        self.assertEqual(g.reads, n)

    def test_cases_that_wait_themselves_and_other_starts(self):
        for c, due in (({"steps": [{"wait": "stage"}, {"shot": "x"}]}, True),
                       ({"steps": [{"wait": "menu"}]}, True),     # (a direct play the kit expects to end in a menu)
                       ({"steps": [{"run": ["x"]}, {"mark": "m"}, {"hs": "wait expr:True"}]}, True),
                       ({"steps": [{"watch": "start", "as": "a"}]}, True),
                       ({"steps": [{"shot": "x"}]}, False)):      # (a menu start, a fast start, two instances)
            g = Game()
            r = self.runner(g, due)
            r.await_stage(dict(c, id="x"))
            self.assertEqual((g.reads, r.stage_due, self.lines), (0, False, []), c)

    def test_a_case_that_starts_another_game(self):
        g = Game()
        r = self.runner(g)
        r.await_stage({"id": "MA1", "steps": [{"ml": "/api/launch"}, {"hs": "goto main"}]})
        r.await_stage({"id": "MA2", "steps": [{"api": "stage.play"}]})
        self.assertEqual((g.reads, r.stage_due), (0, False))

    def test_every_start_forgets_the_last_one(self):
        import hs_setup
        s = hs_setup.Setup.__new__(hs_setup.Setup)
        s.direct_up, s.s = True, None   # (no settings: the start breaks at once, whatever way it would have gone)
        with self.assertRaises(Exception):
            s.start()
        self.assertFalse(s.direct_up)

    def test_a_hidden_stage_is_an_error_not_a_fail(self):
        with self.assertRaises(RuntimeError):
            self.runner(Game(load=1e9, files=False)).await_stage({"id": "x", "steps": [{"shot": "x"}]})


if __name__ == "__main__":
    unittest.main()
