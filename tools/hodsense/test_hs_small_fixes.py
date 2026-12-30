"""Tests of small Game-sense fixes: a LOOK needs its picture (Runner.look_at), a `wait` waits for a game the kit's Mod
Loader still builds (LiveBackend.hs), a shot's record names the shot as source (hs_hits), and the route planner reads
gimmick places past 32767 px (hs_nav, hs_ride, hs_stage.as_level_json), `goto` finds its way out of Settings (hs_menu),
and `record` films the games the kit's Mod Loader starts (hs_run.LoaderFilms)."""
import json
import math
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hodsense as hs   # noqa: E402
import hs_hits          # noqa: E402
import hs_menu          # noqa: E402
import hs_nav           # noqa: E402
import hs_record        # noqa: E402
import hs_ride          # noqa: E402
import hs_run           # noqa: E402
import hs_stage         # noqa: E402


class LookPicture(unittest.TestCase):
    """An `eyes` check whose picture is not in the run's shots folder fails."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run = self.tmp.name
        self.shots = os.path.join(self.run, "shots")

    def save(self, name):
        os.makedirs(self.shots, exist_ok=True)
        with open(os.path.join(self.shots, name + ".png"), "ab") as f:
            f.write(b"x")

    def judge(self, cited, steps, saves=(), before=(), late=()):
        """One case's result. saves: the pictures its steps leave; before: those of an earlier case; late: those a
        background burst leaves while the runner waits for it."""
        test = self

        class Back(hs_run.SimBackend):
            shots_dir = None

            def shot(self, name, run_dir, scale=1.0, plain=False):
                for n in saves:
                    test.save(n)
                return "shot"

            def hs(self, argv):
                for n in saves:
                    test.save(n)
                return 0, ["ok"]

            box_hs = hs

        for n in before:
            self.save(n)
        with tempfile.TemporaryDirectory() as t:
            be = Back(t)
            be.hs_mod = type("Mod", (), {"burst_wait": staticmethod(lambda: [test.save(n) for n in late])})
            case = {"id": "A", "title": "a", "steps": steps, "expect": [{"eyes": "look", "shot": cited}]}
            if cited is None:
                del case["expect"][0]["shot"]
            kit = {"kit": "t", "title": "t", "launches": [{"id": "L", "cases": [case]}]}
            r = hs_run.Runner(kit, be, lambda s: None)
            return r.run_case(case, {}, self.run)

    def test_picture_there(self):
        self.assertEqual(self.judge("a", [{"shot": "a"}], saves=["a"])[0], "LOOK")

    def test_no_picture(self):
        res, ev = self.judge("a", [{"shot": "a"}])
        self.assertEqual(res, "FAIL")
        self.assertTrue([x for x in ev if x.startswith("FAIL") and "a.png" in x], ev)

    def test_hook_that_never_ran(self):   # (fork_mods2_k2: the picture hung on the play's first kill, there was none)
        steps = [{"hs": 'play --until clear --at "kill=overlay a"'}]
        self.assertEqual(self.judge("a", steps)[0], "FAIL")
        self.assertEqual(self.judge("a", steps, saves=["a"])[0], "LOOK")

    def test_old_picture(self):   # (an earlier case of the launch took one under the same name)
        res, ev = self.judge("a", [{"shot": "a"}], before=["a"])
        self.assertEqual(res, "FAIL")
        self.assertTrue([x for x in ev if "earlier case" in x], ev)
        self.assertEqual(self.judge("a", [{"shot": "a"}], before=["a"], saves=["a"])[0], "LOOK")

    def test_picture_of_an_earlier_case(self):   # (cited on purpose: this case takes none under that name)
        self.assertEqual(self.judge("b", [{"shot": "c"}], before=["b"], saves=["c"])[0], "LOOK")

    def test_bursts(self):
        steps = [{"hs": "burst b --n 3 --bg"}]
        self.assertEqual(self.judge("b_01_02", steps, saves=["b_01_02"])[0], "LOOK")
        self.assertEqual(self.judge("b_01_02", steps, saves=["b_01_01"])[0], "FAIL")
        self.assertEqual(self.judge("b", steps, saves=["b_01_00"])[0], "LOOK")    # (the burst as a whole)
        self.assertEqual(self.judge("b", steps, saves=["bb_01_00"])[0], "FAIL")
        self.assertEqual(self.judge("z", [{"hs": "burst z --n 3 --bg"}], late=["z_01_00"])[0], "LOOK")

    def test_box_picture(self):   # (it stays in the box: the runner can't see it, and says so)
        res, ev = self.judge("a", [{"box_hs": "overlay a"}])
        self.assertEqual(res, "LOOK")
        self.assertTrue([x for x in ev if "in the box" in x], ev)

    def test_no_name(self):
        self.assertEqual(self.judge(None, [{"shot": "a"}])[0], "LOOK")


class LateGame(unittest.TestCase):
    """setup.launch_by modloader: the game shows only after the Mod Loader has built its mods."""

    def setUp(self):
        self.t = 0.0
        self.seen = []
        self.be = be = hs_run.LiveBackend(0, {})
        be.hs_mod = type("Mod", (), {"main": staticmethod(lambda argv: self.seen.append(argv) or 0),
                                     "api_argv": staticmethod(lambda argv: False)})
        keep = hs_run.open_waiting
        self.addCleanup(setattr, hs_run, "open_waiting", keep)
        hs_run.open_waiting = lambda f, argv: keep(f, argv, now=lambda: self.t, sleep=self.sleep)

    def sleep(self, s):
        self.t += s

    def test_wait_finds_a_late_game(self):
        self.be.find_pid = lambda: 77 if self.t >= 40 else None
        self.assertEqual(self.be.hs(["wait", "title", "--timeout", "90"])[0], 0)
        self.assertEqual(self.seen[0][:2], ["--pid", "77"])
        self.assertLess(self.t, 45)

    def test_wait_gives_up_at_its_timeout(self):
        self.be.find_pid = lambda: None
        with self.assertRaisesRegex(RuntimeError, "no game yet"):
            self.be.hs(["wait", "title", "--timeout", "90"])
        self.assertTrue(90 <= self.t < 95, self.t)

    def test_other_steps_fail_at_once(self):
        self.be.find_pid = lambda: None
        with self.assertRaisesRegex(RuntimeError, "no game yet"):
            self.be.hs(["status"])
        self.assertEqual(self.t, 0.0)

    def test_the_games_api_shares_the_timeout(self):   # (the pipe comes up some time after the process)
        self.be.find_pid = lambda: 77 if self.t >= 40 else None
        self.be.hs_mod.api_argv = staticmethod(lambda argv: True)
        self.be.api_access = os.path.join(tempfile.gettempdir(), "no_such_access.json")

        def sense():
            raise ConnectionError("no pipe yet")
        self.be.sense = sense
        rc, lines = self.be.hs(["wait", "title", "--timeout", "90"])
        self.assertEqual(rc, 1)
        self.assertIn("the game API is not there", lines[0])
        self.assertTrue(90 <= self.t < 95, self.t)


class ShotKind(unittest.TestCase):
    """sub_82484180 files a projectile's box with the projectile as source and its firer as owner."""
    ENEMY, SHOT = 0x00070009, 0x000B000B

    def memory_hit(self, src, own, shot_type=0x30000):
        m, a = hs.synth()
        mg, shot, rec = 0x52000000, 0x41004000, 0x45006000
        m.blocks[mg], m.blocks[shot] = bytes(0x110), bytes(0x100)
        m.put(hs_hits.STAGE_MGR, ">I", mg)
        m.put(shot + 16, ">I", shot_type)
        m.put(0x40100000 + 11 * 16, ">II", self.SHOT, shot)
        m.put(rec + 0x200 + 16, ">II", src, own)
        tl = hs_hits.Timeline(hs.Sense(m))
        tl.sample()
        m.put(a["P"] + 0x8D4, ">f", 720.0)
        m.put(rec + 0x40 + 8, ">4f", 716.0, 696.0, 724.0, 735.0)
        m.put(a["PB"] + 4, ">f", 290.0)
        return [d for k, _, d in tl.sample()[1] if k == "hit"][0]

    def test_memory(self):
        hit = self.memory_hit(self.SHOT, self.ENEMY)
        self.assertEqual((hit["by"], hit["shot"], hit["shot_kind"]), ("E9", "E9", "object"))
        self.assertEqual(self.memory_hit(self.SHOT, self.ENEMY, 0x10000)["shot_kind"], "record")
        self.assertEqual(self.memory_hit(self.ENEMY, self.SHOT)["shot_kind"], "record")
        self.assertNotIn("shot", self.memory_hit(self.ENEMY, self.ENEMY))

    def test_api(self):
        import hs_api

        def boxes(source, owner):
            recs = hs_api.ApiSense._records({"records": [
                {"list": 0, "role": "attack", "area": 1, "id": 6, "flags": 2, "source": source, "owner": owner,
                 "owner_type": 0x20000, "kind": 1, "p": [1.0, 2.0, 3.0, 4.0, 0, 0, 0, 0]}]})
            e = dict(tag="E9", name="z", kind="E", hp=1.0, dead=False, state=0, handle=self.ENEMY, boxes=recs, x=0.0,
                     y=0.0)
            d = hs_hits._snap_api(dict(t=0.0, entities=[e]))["ents"][self.ENEMY]
            return len(d["shot"]), len(d["shot_obj"])
        self.assertEqual(boxes("a:11:11", "e:9:7"), (1, 1))   # (a projectile)
        self.assertEqual(boxes("e:9:7", "a:11:11"), (1, 0))   # (an enemy's own box under another owner)
        self.assertEqual(boxes("e:9:7", "e:9:7"), (0, 0))     # (its body or swing)
        self.assertEqual(boxes("e:9:7", None), (1, 0))        # (an enemy's body part or `hitbox` [code 822575F8])
        self.assertEqual(boxes(None, "e:9:7"), (1, 0))        # (no source known)


class WidePlaces(unittest.TestCase):
    """Past 32767 px a level file keeps a gimmick's place as an extended word (hodlib.stage.g_word)."""
    X, Y = 40000, 33008

    def setUp(self):
        from hodlib import stage
        self.hst = stage
        fd, self.path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        self.addCleanup(os.remove, self.path)

    def write(self, level):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(level, f)

    def level(self):
        g = self.hst.g_word
        at = dict(x=g(self.X), y=g(self.Y))
        return {"normal": {"gimmicks": [
            dict(at, name="warpMirror", params="%08x%08x%08x%08x" % (41000, 33024, 1, 0)),
            dict(at, name="attackBreakWall", params="0" * 24), dict(at, name="eraseWall", params="0" * 16),
            dict(at, name="furiko", params="0000000000000000420c00004060000000000000")]}}

    def check_walls(self, walls):
        self.assertEqual([w["spot"] for w in walls], [(self.X, self.Y), (self.X, self.Y)])
        self.assertEqual(walls[0]["box"][:2], (float(self.X), float(self.Y)))

    def test_level_file(self):
        self.write(self.level())
        w = hs_nav.warps_from_level(self.path)
        self.assertEqual((w[0]["a"], w[0]["b"]), ((float(self.X), float(self.Y)), (41000.0, 33024.0)))
        self.check_walls(hs_nav.walls_from_level(self.path))
        f = hs_ride.movers_from_level(self.path)[0]
        self.assertAlmostEqual((f["a"][0] + f["b"][0]) / 2, self.X, places=3)
        self.assertAlmostEqual(f["a"][1], self.Y + 96 * math.cos(math.radians(35)) + hs_ride.FURIKO_TOP, places=3)

    def test_through_stage_files(self):   # (hs_play: the stage's files, whose places are pixels, as a level JSON)
        self.write(self.level())
        files = hs_stage.level_files(self.path)
        self.write(hs_stage.as_level_json(files))
        self.check_walls(hs_nav.walls_from_level(self.path))

    def test_small_and_above_the_level(self):
        self.write({"normal": {"gimmicks": [dict(name="eraseWall", x=48, y=self.hst.g_word(-32), params="0" * 16)]}})
        self.assertEqual(hs_nav.walls_from_level(self.path)[0]["spot"], (48, -32))
        self.write(hs_stage.as_level_json(hs_stage.level_files(self.path)))
        self.assertEqual(hs_nav.walls_from_level(self.path)[0]["spot"], (48, -32))


class SelectArguments(unittest.TestCase):
    """`run --check` refuses a `select` the command itself would refuse (weapon_pages 2026-12-23: --move with a name)."""

    def errs(self, verb, line):
        k = {"base": ".", "kit": "t", "title": "t", "launches": [{"id": "L1", "cases": [{"id": "A", "title": "t", "steps": [
            dict({verb: line}, **({"inst": 2} if verb == "inst_hs" else {}))], "expect": [{"expr": "1 == 1"}]}]}]}
        return [e for e in hs_run.validate(k) if "select" in e]

    def test_refused(self):
        for line, why in (('select "Offensive Gear" --move', "--move needs --row"), ("select", "needs NAME"), ("select --row x", "invalid int"), ("select Gear --mvoe", "unrecognized"),
                          ("select --row 0 --move --colour 2", "without --move"), ('--api-access a.json select "Gear" --move', "--move needs --row")):
            for verb in ("hs", "inst_hs"):
                got = self.errs(verb, line)
                self.assertTrue(len(got) == 1 and why in got[0] and "L1/A" in got[0], (verb, line, got))

    def test_taken(self):
        for line in ("select --row 0 --move", 'select "Offensive Gear" --retry', "select --char-id 1", "select --char-id 1 --move", "select --uuid 0-0 --colour 3", "select --row $r --move"):
            self.assertEqual(self.errs("hs", line), [], line)

    def test_command_itself(self):   # (the same words, before the pad is opened)
        with self.assertRaises(SystemExit) as e:
            hs.main(["select", "Offensive Gear", "--move"])
        self.assertIn("--move needs --row N", str(e.exception))


class Book:
    """The menus around Settings by the game's own rules, as hs_menu.Driver's game API, pad and clock. B: 56 -> 52, 52 ->
    39 (in a stage: the menu ends); 21 to 25, 57, 58 -> the page that opened them."""
    OPENS = {39: {0: 40, 1: 2, 5: 52}, 40: {2: 17}, 17: {5: 23}, 52: {0: 53, 2: 56, 3: 25}, 56: {0: 23, 1: 21, 2: 22, 3: 57, 4: 58, 6: 66}}
    ROWS, UP = {39: 9, 40: 5, 17: 10, 52: 5, 56: 7, 2: 2}, {2: 39, 40: 39, 17: 40, 52: 39, 53: 52, 56: 52, 66: 56}

    def __init__(self, page, by=None, stage=False):
        self.t, self.page, self.row, self.by, self.stage = 0.0, page, 0, by, stage

    def press(self, b):
        self.t += 1.0
        to = None
        if b == "A":
            to = self.OPENS.get(self.page, {}).get(self.row)
        elif b == "B":
            to = self.UP.get(self.page, self.by)
            if self.stage and self.page == 52:
                self.page = None
                return
        elif b in ("U", "D"):
            self.row = (self.row + (1 if b == "D" else -1)) % self.ROWS.get(self.page, 12)
        if to:
            self.row, self.by, self.page = next((r for r, p in self.OPENS.get(to, {}).items() if p == self.page), 0), self.page, to

    def batch(self, calls):
        page = {"type": self.page, "cursor": self.row if self.page in self.ROWS else None, "state": 0} if self.page else None
        return [{"presence": 4 if self.stage else 2, "msgbox": False, "book": "open" if page else "closed", "page": page}
                if name == "menu.screen" else None for name, _ in calls]

    def sleep(self, s):
        self.t += s


class GotoFromSettings(unittest.TestCase):
    """B-sense-goto-from-settings: `goto` out of Settings, Help & Options and the pages they open."""

    def go(self, target, *at, **kw):
        k = Book(*at, **kw)
        d = hs_menu.Driver(None, k.press, sleep=k.sleep, now=lambda: k.t, log=lambda *_: None, sense=k)
        ok, said = d.goto(target)
        self.assertTrue(ok, said)
        return k.page

    def test_to_main(self):
        for at in ((56,), (52,), (66,), (23, 56), (57, 56), (25, 52), (23, 17)):
            self.assertEqual(self.go("main", *at), 39, at)

    def test_to_multiplayer(self):
        self.assertEqual(self.go(2, 56), 2)

    def test_back_to_the_stage(self):
        for at in ((52,), (56,), (23, 56)):
            self.assertIsNone(self.go("stage", *at, stage=True), at)


class LoaderVideos(unittest.TestCase):
    """B-sense-record-loader-games: `"record": true` films the games the kit's own Mod Loader starts."""

    def setUp(self):
        self.wins, self.made, self.said, self.asked = [], [], [], 0
        test = self

        class Rec:
            def __init__(self, hwnd, pid, out):
                self.hwnd, self.pid, self.out, self.stats = hwnd, pid, out, None

            def start(self):
                test.made.append((self.pid, self.hwnd, os.path.basename(self.out)))
                return self

            def stop(self):
                self.stats = {"ok": False, "out": self.out, "error": "made up"}
                return self.stats
        for name, v in (("Recorder", Rec), ("windows", lambda: list(self.wins)), ("set_client_size", lambda h, w, t: (w, t))):
            self.addCleanup(setattr, hs_record, name, getattr(hs_record, name))
            setattr(hs_record, name, v)
        self.args = type("Args", (), {"video": False, "record": None})()

    def film(self, be, su, during=lambda: None):
        case = {"id": "A"}
        t = time.monotonic()
        recs = hs_run.case_videos({"record": True}, {"id": "L1"}, case, self.args, 0, None, "R", self.said.append,
                                  hs_run.loader_games(be, su))
        self.assertLess(time.monotonic() - t, 3)   # (no wait for a game that a step starts)
        self.assertIsInstance(recs, hs_run.LoaderFilms)
        during()
        results = [(case, "PASS", [])]
        hs_run.case_videos_stop(recs, results, case, self.said.append)
        self.assertFalse(recs.thread.is_alive())
        return results[0][2]

    def until(self, n):
        end = time.monotonic() + 10
        while len(self.made) < n and time.monotonic() < end:
            time.sleep(0.02)

    def test_two_instances(self):
        games = {1: 71, 2: 72}
        be = hs_run.LiveBackend(0, {})
        be.find_pid, be.mi = lambda: 71, type("Pads", (), {"watched": staticmethod(lambda: dict(games))})()
        self.wins = [(5, 9, "other", 10), (6, 71, "small", 10), (7, 71, "game", 900), (8, 72, "game", 900)]

        def again():
            games[2] = 73
            self.wins[3:] = [(9, 73, "game", 900)]
            self.until(3)
        ev = self.film(be, None, again)
        self.assertEqual(self.made, [(71, 7, "L1_A_i1.mp4"), (72, 8, "L1_A_i2.mp4"), (73, 9, "L1_A_i2_2.mp4")])
        self.assertEqual(len(ev), 3)

    def test_one_game_started_by_a_step(self):
        def games():
            self.asked += 1
            return [77] if len(self.wins) > 1 else []
        be, su = hs_run.LiveBackend(0, {}), type("Su", (), {"ml_game_pids": staticmethod(games)})()
        be.find_pid = lambda: 77
        self.wins = [(5, 9, "other", 10)]

        def step():
            time.sleep(1.2)
            self.assertEqual(self.asked, 1)   # (no new window, no process list)
            self.wins.append((7, 77, "game", 900))
            self.until(1)
        self.film(be, su, step)
        self.assertEqual(self.made, [(77, 7, "L1_A.mp4")])

    def test_no_game(self):
        be, su = hs_run.LiveBackend(0, {}), type("Su", (), {"ml_game_pids": staticmethod(lambda: [])})()
        be.find_pid = lambda: None
        self.assertEqual(self.film(be, su), [])
        self.assertIn("no window of a game", self.said[-1])

    def test_the_runners_own_game(self):
        self.assertIsNone(hs_run.loader_games(hs_run.LiveBackend(5, {}), None))


if __name__ == "__main__":
    unittest.main()
