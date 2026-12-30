"""Enemy Import, the making half (hodlib/enemyimport.py): made-up data; with the player's CotM ROM (HOD_COTM_ROM or work/cotm_rom) its
places too: the ROM's part checks kinds, order and that the scripts run their checks."""
import contextlib
import glob
import hashlib
import json
import math
import os
import re
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import cotm_gfx, enemychecks, enemyimport as ei, enemylib, enemylua, luaenemy  # noqa: E402
from hodlib.scratch import ownrom  # noqa: E402


def rom_path():
    p = os.environ.get("HOD_COTM_ROM")
    if p:
        return p
    d = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for up in (d, os.path.dirname(os.path.dirname(os.path.dirname(d)))):
        got = glob.glob(os.path.join(up, "work", "cotm_rom", "*.gba"))
        if got:
            return got[0]
    return None


def ds_path():
    p = os.environ.get("HOD_OOE_ROM")
    if p:
        return p
    d = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for up in (d, os.path.dirname(os.path.dirname(os.path.dirname(d)))):
        got = glob.glob(os.path.join(up, "Castlevania - Order of Ecclesia (USA)*.zip"))
        if got:
            return got[0]
    return None


class Places(unittest.TestCase):
    ROM = struct.pack("<8H", 0x207A, 0x0100, 0x21C0, 0x0349, 0x4A00, 0, 0x8000, 0xFFFF) + struct.pack("<h", -7)

    def at(self, at, kind, **k):
        return ei.place(self.ROM, dict({"at": hex(at), "kind": kind}, **k))

    def test_kinds(self):
        self.assertEqual(self.at(0, "imm"), 0x7A)
        self.assertEqual(self.at(4, "imm<<"), 0xC0 << 13)
        self.assertEqual(self.at(4, "imm<<", fixed=True), 24)
        self.assertEqual(self.at(8, "word", fixed=True), -0.5)
        self.assertEqual(self.at(16, "s16"), -7)
        self.assertEqual(self.at(6, "1<<"), 1 << 13)

    def test_a_ds_game(self):
        """ARM code, at addresses of the game's memory (mov r0,#0x4000; cmp r0,#0x3c; sub r1,r4,#0x70; ldr; mov r0,r5; mvn r0,#0x2f; 0.9)."""
        class Reader:
            code = struct.pack("<6If", 0xE3A00901, 0xE350003C, 0xE2441070, 0xE5951074, 0xE1A00005, 0xE3E0002F, 0.9)

            def __init__(self):
                self.base = 0x02243000
                whole, self.code = self.code, lambda at, n: whole[at - self.base:][:n] if at >= self.base else self.none(at)

            def none(self, at):
                raise ValueError("0x%08X is in no code read" % at)
        rom, at = Reader(), lambda n, **k: dict({"at": hex(0x02243000 + n), "kind": "arm"}, **k)
        self.assertEqual([ei.place(rom, at(0)), ei.place(rom, at(0, fixed=12)), ei.place(rom, at(4)), ei.place(rom, at(8, times=-1))], [0x4000, 4, 0x3C, -0x70])
        self.assertEqual(ei.place(rom, at(20)), -0x30)
        self.assertAlmostEqual(ei.place(rom, at(24, kind="f32")), 0.9, 6)
        for wrong in (at(12), at(16), at(28), at(-0x1000), at(0, kind="imm"), at(16, kind="f32")):
            with self.assertRaises(ei.ImportProblem, msg=wrong):
                ei.place(rom, wrong)

    def test_something_else_there(self):
        for at, kind in ((2, "imm"), (0, "word"), (4 - 2, "imm<<"), (17, "s16"), (0x100, "imm"), (0, "1<<"), (4, "1<<"), (0, "?")):
            with self.assertRaises(ei.ImportProblem, msg=(at, kind)):
                self.at(at, kind)


class Numbers(unittest.TestCase):
    def test_sum_over_times_and_anim(self):
        e = {"numbers": {"A": {"unit": "ticks", "sum": [{"at": "0x0", "kind": "imm"}, -2]}, "B": {"unit": "px", "sum": [3], "over": {"at": "0x0", "kind": "imm"}, "times": -1},
                         "C": {"unit": "ticks", "anim": "hit", "steps": 2}}}
        got = ei.numbers(struct.pack("<H", 0x200C), e, {"hit": [[0, 5], [1, 6], [2, 7]]})
        self.assertEqual(got, {"A": 10, "B": -0.25, "C": 11})
        with self.assertRaises(ei.ImportProblem):
            ei.numbers(struct.pack("<H", 0x200C), e, {"hit": [[0, 5]]})

    def test_units_and_options(self):
        e = {"numbers": {"V": {"unit": "px/tick"}, "S": {"unit": "sight"}, "T": {"unit": "ticks"}}}
        t = ei.script("-- x", e, {"V": 0.5, "S": 100, "T": 90}, {"speed": 2, "sight": 1.5})
        self.assertRegex(t, r"local V = 60 +-- pixels a second\n")
        self.assertRegex(t, r"local S = 150 ")
        self.assertRegex(t, r"local T = 1.5 +-- seconds\n")

    def test_strength(self):
        c = {"curves": {"ordinary": {"hp": [2, 0.5], "attack": [1, 1]}, "boss": {"hp": [100, 0.5], "attack": [1, 1]}}, "takes": {"weak": -50, "resist": 50}}
        plain = {"defense": 0, "resist": [0] * 11}
        self.assertEqual(ei.strength(c, False, {"hp": 100, "attack": 7}), dict(plain, hp=20, attack=7))
        self.assertEqual(ei.strength(c, True, {"hp": 100, "attack": 7})["hp"], 1000)
        self.assertEqual(ei.strength(c, False, {"hp": 100, "attack": 7}, "own"), dict(plain, hp=100, attack=7))
        with self.assertRaises(ei.ImportProblem):
            ei.strength(c, False, {"hp": None, "attack": 1})

    def test_defences(self):
        """Values of the review that set the rule (28 Dec 2026): [HP, attack, defence, points] and the 11 resistances."""
        def stats(hp, attack, defence, exp=0, magic=0, weak="", resist=""):
            return {"hp": hp, "attack": attack, "defence": defence, "magic_defence": magic, "exp": exp, "weak": weak.split(), "resist": resist.split()}

        def got(game, s, how="hod"):
            g = ei.strength(ei.behaviours(game), False, s, how)
            return [g["hp"], g["attack"], g["defense"]], g["resist"]
        for name, s, main, resist in (
                ("Automaton ZX27", stats(256, 80, 200, 0, 0, "lightning", "slash strike"), [35, 16, 5], [90, 90, 90, 0, 0, -70, 0, 0, 0, 0, 0]),
                ("Decarabia", stats(96, 40, 64, 0, 0, "fire lightning holy dark", "slash strike holy"), [19, 13, 5], [90, 90, 90, -80, 0, -80, 55, -80, 0, 0, 0]),      # (weak to holy and resists it: both count)
                ("Lorelai", stats(88, 34, 0, 0, 30, "slash lightning curse stone", "ice"), [19, 12, 0], [-50, 0, -50, 70, 90, -50, 70, 70, -100, -100, 0]),
                ("Banshee", stats(3, 7, 0, 0, 0, "holy", "slash strike dark"), [3, 7, 0], [75, 75, 75, 0, 0, 0, -50, 75, 0, 0, 0]),
                ("Merman", stats(17, 16, 0, 0, 0, "slash lightning curse poison stun", "strike ice"), [7, 9, 0], [-50, 75, -50, 0, 75, -50, 0, 0, -100, 0, -100])):
            self.assertEqual(got("ooe", s), (main, resist), name)
        self.assertEqual(got("ooe", stats(256, 80, 200, 0, 0, "lightning", "slash strike"), "own"), ([256, 80, 5], [90, 90, 90, 0, 0, -70, 0, 0, 0, 0, 0]))
        for name, s, main, resist in (("Stone Armor", stats(90, 220, 320, resist="stone"), [22, 12, 5], [0] * 11), ("Grizzly", stats(600, 380, 200, resist="dark"), [48, 14, 0], [0] * 7 + [50, 0, 0, 0]),
                                      ("Ice Armor", stats(240, 470, 520, resist="ice"), [39, 16, 4], [0] * 4 + [50] + [0] * 6)):
            self.assertEqual(got("cotm", s), (main, resist), name)
        for game, exp, points in (("ooe", 0, 0), ("cotm", 0, 0)):
            self.assertEqual(ei.strength(ei.behaviours(game), False, stats(9, 6, 9, exp))["points"], points)
        self.assertEqual(ei.strength(ei.behaviours("ooe"), False, stats(9, 6, 0, 10))["points"], 100)      # (38.8 x 10 ^ 0.416 = 101)
        for lost in ("defence", "magic_defence"):
            with self.assertRaisesRegex(ei.ImportProblem, "defence is not known"):
                ei.strength(ei.behaviours("ooe"), False, dict(stats(9, 6, 0), **{lost: None}))
        with self.assertRaisesRegex(ei.ImportProblem, "absorbs"):
            ei.strength(ei.behaviours("ooe"), False, dict(stats(9, 6, 0), absorb=["fire"]))

    def test_kinds(self):
        """The elements of an attack: the book's own word first, then what the reader found, by the game's table of the names HoD lacks."""
        book = {"elements": {"plant": ["strike"], "dark": None}}
        self.assertEqual(ei.kinds(book, {}, "leaf", ["plant"]), ["strike"])
        self.assertEqual(ei.kinds(book, {}, "leaf", ["poison", "slash"]), ["slash", "poison"])      # (in HoD's order)
        self.assertEqual(ei.kinds(book, {}, "leaf", None), [])
        self.assertEqual(ei.kinds(book, {"elements": {"leaf": []}}, "leaf", ["fire"]), [])
        self.assertEqual(ei.kinds(book, {"elements": {"touch": ["stone"]}}, "touch"), ["stone"])
        self.assertEqual(ei.kinds(book, {"elements": {"touch": ["stone"]}}, "stroke"), ["stone"])       # (as its body)
        self.assertEqual(ei.kinds(book, {"elements": {"touch": ["stone"], "stroke": []}}, "stroke"), [])
        for what, entry in ((["dark"], {}), (["fire"], {"elements": {"leaf": ["wind"]}})):
            with self.assertRaises(ei.ImportProblem):
                ei.kinds(book, entry, "leaf", what)


class Parts(unittest.TestCase):
    def test_a_book_in_parts(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ei, "FOLDER", tmp):
            os.makedirs(os.path.join(tmp, "x"))
            for name, enemies in (("behaviours.json", {"x:a": {"numbers": {"N": 1}}}), ("behaviours_sea.json", {"x:b": {"like": "x:a"}})):
                with open(os.path.join(tmp, "x", name), "w", encoding="utf-8") as f:
                    json.dump({"enemies": enemies}, f)
            self.assertEqual(ei.behaviours("x")["enemies"]["x:b"]["numbers"], {"N": 1})
            with open(os.path.join(tmp, "x", "behaviours_sky.json"), "w", encoding="utf-8") as f:
                json.dump({"enemies": {"x:a": {}}}, f)
            with self.assertRaisesRegex(ei.ImportProblem, "behaviours_sky.json: x:a"):
                ei.behaviours("x")


class Sounds(unittest.TestCase):
    """The shared part that plays the sounds of an animation (enemy_import/shared)."""
    def heard(self, again, seconds, leaves=None):
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        first, last = (open(os.path.join(ei.FOLDER, "shared", n), encoding="utf-8") for n in ("sounds_first.lua", "sounds_last.lua"))
        with first, last:
            lua = 'local SOUNDS = {fly = {%s{0, "wing"}, {0.3, "cry"}}}\nlocal enemy = hod.enemy("enemy")\n%s\nenemy.values = {}\nenemy.first = "fly"\n' % ("again = %s, " % again if again else "", first.read())
            lua += 'enemy.states.fly = {on_enter = function(me) show(me, "fly") end, each_frame = function(me) %s end}\n' % ("if me:time_in_state() >= %s then return \"fly\" end" % leaves if leaves else "") + last.read()
        host, got = enemyai.SimHost(), {}
        with enemyrun.Session(enemyrun.Script(lua, "enemy", ["fly"], ["wing", "cry"])) as s:
            for _ in range(round(seconds * 60)):
                self.assertNotEqual(s.step(host), "DEAD", s.log[-3:])
                for ev in host.events:
                    if ev[0] == "own_sound":
                        got[ev[1]] = got.get(ev[1], 0) + 1
                host.events = []
        return got

    def test_each_round_has_its_sounds(self):
        self.assertEqual(self.heard(None, 5), {0: 1, 1: 1})
        for ticks in (24, 30, 32, 40, 48, 60):       # (one at the very beginning is heard in every round, not only in the first)
            self.assertEqual(self.heard(repr(ticks / 60), (ticks * 10 - 1) / 60), {0: 10, 1: 10}, ticks)

    def test_a_state_that_ends_with_its_animation(self):
        for ticks in (24, 48, 60):                   # (each time it is shown the first sound comes once, not again at the end)
            got = self.heard(repr(ticks / 60), ticks * 10 / 60, repr(ticks / 60))
            self.assertIn(got[0], (9, 10), ticks)
            self.assertLessEqual(abs(got[0] - got[1]), 1, ticks)


    def test_how_often(self):
        anims = [{"name": "fly", "keys": [[0, 10], [1, 20]], "loop": True}]
        data = {"anims": [{"name": None, "number": 0}], "sounds": [
            {"name": "wing", "by": None, "when": None, "at": [[0, 1], [0, 0]], "often": [0.98, 0.02]},
            {"name": "cry", "by": None, "when": None, "at": [[0, 0]], "often": [0.5]}, {"name": "saw", "by": None, "when": None, "at": [[0, 1]], "often": [2.1]}]}
        got = ei.noises(data, {"anims": {"fly": 0}}, anims)
        self.assertEqual(sorted(got["fly"][1]), [[0, "cry", 50], [10, "saw", 100], [10, "wing", 100], [20, "saw", 100]])
        data["sounds"][2]["often"] = [1.5]           # (once, and every other time once more)
        self.assertEqual([r for r in ei.noises(data, {"anims": {"fly": 0}}, anims)["fly"][1] if r[1] == "saw"], [[10, "saw", 100], [20, "saw", 50]])
        del data["sounds"][0]["often"]               # (a reading from before: each time)
        self.assertIn([0, "wing", 100], ei.noises(data, {"anims": {"fly": 0}}, anims)["fly"][1])
        # one with a thing in its hand, put together by our book, sounds like the one without
        held = ei.noises(data, {"anims": {"fly": 0, "fly_sh": 1000}, "pictures": {"1000": {"of_number": 0}}}, anims + [dict(anims[0], name="fly_sh")])
        self.assertTrue(held["fly"][1])
        self.assertEqual(held["fly_sh"], held["fly"])

        # and one whose steps are cut in two by what moves beside it says each once a lap, where that step begins
        split = dict(data, anims=[dict(data["anims"][0], steps=[0, None, 1, None, None, 2])])
        rows = ei.noises(split, {"anims": {"fly": 0}}, [dict(anims[0], keys=[[0, 4], [0, 6], [1, 6], [1, 6], [1, 8], [2, 30]])])["fly"][1]
        self.assertEqual([r for r in rows if r[1] == "saw"], [r for r in ei.noises(data, {"anims": {"fly": 0}}, anims)["fly"][1] if r[1] == "saw"])

    def test_many_at_once(self):
        """OpenHoD drops an enemy's third sound of a frame, unless its data allow more: as many as one moment of its animations has."""
        anims = [{"name": "cut", "keys": [[0, 10], [1, 20]], "loop": False}]
        data = {"anims": [{"name": None, "number": 0}], "sounds": [{"name": n, "by": None, "when": None, "at": [[0, 1]], "often": [o]} for n, o in (("saw", 0.4), ("swing", 1), ("voice", 0.1))]}
        entry = {"anims": {"cut": 0}, "limits": {"shots_a_second": 24}}
        self.assertEqual(ei._limits(data, entry, anims), {"shots_a_second": 24, "sounds_a_frame": 3})
        self.assertEqual(ei._limits(data, dict(entry, sounds=["cry"], limits={"sounds_a_frame": 9}), anims), {"sounds_a_frame": 9})
        self.assertEqual(ei._limits(data, {"anims": {"cut": 0}, "sounds": ["cry"]}, [{"name": "cut", "keys": [[0, 5], [1, 5]], "loop": True}]), {"sounds_a_frame": 4, "sounds_a_second": 18})
        self.assertEqual(ei._limits(dict(data, sounds=data["sounds"][:2]), {"anims": {"cut": 0}}, anims), {})

    def test_one_on_the_last_moment(self):
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        first, last = (open(os.path.join(ei.FOLDER, "shared", n), encoding="utf-8") for n in ("sounds_first.lua", "sounds_last.lua"))
        with first, last:
            lua = 'local SOUNDS = {low = {{%r, "cry"}}}\nlocal enemy = hod.enemy("enemy")\n%s\nenemy.values = {}\nenemy.first = "low"\n' % (5 / 60, first.read())
            lua += 'enemy.states.low = {on_enter = function(me) show(me, "low") end, each_frame = function(me) if me:time_in_state() >= 4.9 / 60 then return "off" end end}\n'
            lua += 'enemy.states.off = {on_enter = function(me) show(me, "off") end, each_frame = function(me) end}\n' + last.read()
        host, n = enemyai.SimHost(), 0
        with enemyrun.Session(enemyrun.Script(lua, "enemy", ["low", "off"], ["cry"])) as s:
            for _ in range(60):
                self.assertNotEqual(s.step(host), "DEAD", s.log[-3:])
                n += sum(ev[0] == "own_sound" for ev in host.events)
                host.events = []
        self.assertEqual(n, 1)


class Books(unittest.TestCase):
    """Our scripts against the checks the Enemy Maker has, with numbers of one."""
    def test_scripts_pass_the_checks(self):
        for game in ("cotm", "ooe"):
            for key, e in ei.behaviours(game)["enemies"].items():
                lua = ei.script(ei.script_text(game, e), e, {n: 1 for n in e["numbers"]})
                kind = luaenemy.Kind("enemy", list(e["anims"]) + e["shots"] + list(e.get("made", {})) + list(e.get("holds", {})) + ["waits"] * bool(e.get("waits")), e["sounds"], [ei.shot_name(s) for s in e["shots"]], set(enemylua.game_sounds()), [])
                self.assertEqual([(p.line, p.text) for p in enemychecks.check(lua, kind) if p.level == "error"], [], key)


class Make(unittest.TestCase):
    """A made-up enemy, as a reader gives it, up to a library enemy the Enemy Maker takes."""
    def data(self, **k):
        frame = {"rom": {"src": "body", "frame": 0}, "palette": 0, "pivot": [10, 40], "body": [-8, -36, 8, 0], "attack": None}
        d = {"v": 1, "game": "cotm", "key": "cotm:skeleton_soldier", "name": "Soldier", "boss": False, "stats": {"hp": 100, "attack": 100, "defence": 100}, "faces": "left",
             "rom": {"table": "cotm", "enemy": "skeleton"}, "stands": [-6, -36, 6, 0], "touch": True, "flies": False, "sounds": [], "shots": [], "missing": [],
             "frames": [frame, dict(frame, attack=[-30, -20, -8, -12])],
             "anims": [{"number": 5, "name": None, "keys": [[1, 9]], "loop": False}, {"number": 0, "name": None, "keys": [[0, 15]], "loop": True}]}
        d.update(k)
        return d

    def make(self, **k):
        return self.make_with(None, **k)

    def make_with(self, options, **k):
        real, ei.numbers = ei.numbers, lambda rom, entry, anims: {n: 1 for n in entry["numbers"]}
        try:
            return ei.make(self.data(**k), b"", options)
        finally:
            ei.numbers = real

    def level_takes(self, e, name):
        """As the library saves it, and as a level then carries it (with a made-up id and version)."""
        from hodlib import enemylib, scriptenemies, toolcaps
        eid, real = "abcde", toolcaps.has_feature
        toolcaps.has_feature = lambda name, exe=None: name in ("script-enemies", "enemy-shot-fall", "enemy-death-anim", "enemy-lets-go")
        self.addCleanup(setattr, toolcaps, "has_feature", real)
        kept = enemylib.validate(dict({k: v for k, v in e.items() if k != "left_out"}, id=eid, version=1, kind="own", base="own", name=name,
                                      own=dict(e["own"], name=enemylib.clone_name(eid), stem=eid)))
        self.assertEqual(kept.get("ai_error"), None)
        d = scriptenemies.describe(kept)
        self.assertEqual(d["lua"], e["ai"]["lua"])
        return d

    def test_make(self):
        from hodlib.scratch import ownedit
        e = self.make()
        self.assertEqual([a["name"] for a in e["own"]["anims"]], ["walk", "strike", "waits"])
        self.assertEqual([f["boxes"] for f in e["own"]["frames"]], [[[2, 4, 18, 40]], [[2, 4, 18, 40], [-20, 20, 2, 28]]])
        self.assertTrue(e["own"]["attack_box"])
        own = ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde"), "Soldier")
        self.assertEqual(len(own["frames"]), 2)
        self.assertNotIn("nil", e["ai"]["lua"].splitlines()[1])
        self.level_takes(e, "Soldier")

    def test_the_sea_stinger_splashes_twice(self):
        """Once where it leaves the water, once where it is back in, at any frame rate; never without water."""
        entry = ei.behaviours("ooe")["enemies"]["ooe:sea_stinger"]
        numbers = {k: 0.3 if k.endswith("_FOR") else 60 for k in entry["numbers"]}
        numbers.update(LOST=600, SLOWS=0.95, STEEP=30, LEAPS_BEFORE=40, LEAPS_PAST=40, FAR_PAST=400, WAVE=2, WAVE_FOR=1, SURFACE=18, LEAP_AHEAD=90, LEAP_UP=240, FALLS=400, PULLS_UP=200, SWIM_SPEED=90, SWIM_VARIES=1)
        for rate in (30, 60, 120):
            for wet in (True, False):
                h = self.host(x=900.0, player_x=860.0)
                h.y, h.player, h.wet = -40.0, [860.0, -20.0], wet
                heard, was, leaps = [], [None], []

                def each(t, h, s):
                    heard.extend((t, s.state) for e in h.events if e[0] == "own_sound")
                    if s.state == "leap" != was[0]:
                        leaps.append(t)
                    was[0] = s.state
                    h.wet = wet and h.y > -58
                self.running("ooe:sea_stinger", h, numbers, 8, rate, each)
                self.assertTrue(leaps)
                if not wet:
                    self.assertEqual(heard, [])
                    continue
                for a, b in zip(leaps, leaps[1:]):
                    self.assertEqual([st for t, st in heard if a <= t < b], ["leap", "dive"], (rate, heard, leaps))

    def test_the_evil_forces_shimmer(self):
        """Three faint copies circle closely around its head, look the way it looks, show what it shows, and never the tongue."""
        entry = ei.behaviours("ooe")["enemies"]["ooe:evil_force"]
        names = list(entry["anims"])
        self.assertEqual({n for n in names if n != "tongue" and not n.endswith("_r")}, {n[:-2] for n in names if n.endswith("_r")})
        for n in names:
            if n.endswith("_r"):
                self.assertEqual(entry["pictures"][str(entry["anims"][n])], {"flipped": entry["anims"][n[:-2]]})
        numbers = {k: 0.2 if k.endswith("_FOR") or k.endswith("AFTER") else 100 for k in entry["numbers"]}
        numbers.update(SHIMMER_FAR=4.5, SHIMMER_LAP=64 / 60, REST_LEAST=0.3, REST_MOST=0.5, LASH_FROM=-300, REACHES=300, COME_FOR=1, AIM_FOR=1, LASH_FOR=1, ROUND=8, BITES_X=1, BITES_Y=1)
        for rate in (30, 60, 120):
            h = self.host(x=900.0, player_x=860.0)
            h.y, h.player = -60.0, [860.0, -20.0]
            shows, seen, sides, way = {}, set(), set(), []

            def each(t, h, s):
                own = [names[e[1]] for e in h.events if e[0] == "anim" and e[1] < len(names)]
                shows.update({e[1]: names[e[2]] for e in h.events if e[0] == "part_anim"})
                shows.update(own=own[-1]) if own else None
                parts = h.part_state()
                if t < 3:
                    return
                self.assertEqual([(p["shown"], round(p["opacity"])) for p in parts], [(True, 32)] * 3)
                self.assertTrue(all(abs(math.hypot(p["x"], p["y"]) - 4.5) < 0.01 for p in parts))
                self.assertLess(abs(sum(p["x"] for p in parts)) + abs(sum(p["y"] for p in parts)), 0.05)
                way.append((parts[0]["x"], parts[0]["y"]))
                name = "pant" if shows["own"] == "tongue" else shows["own"]
                self.assertEqual({shows[n] for n in range(3)}, {name + ("_r" if h.face_dir > 0 else "")}, (rate, t, s.state))
                seen.add(shows["own"])
                sides.add(h.face_dir > 0)
                if t == 4 * rate:                    # (you run to its other side)
                    h.player = [h.x + 60 * (1 if h.player[0] < h.x else -1), -20.0]
            self.running("ooe:evil_force", h, numbers, 12, rate, each)
            self.assertTrue({"closed", "turn", "pant"} <= seen, seen)
            self.assertEqual(sides, {True, False})
            lap = round(rate * 64 / 60)
            self.assertLess(math.dist(way[0], way[lap]), 0.6)

    def host(self, **k):
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")

        class Host(enemyai.SimHost):
            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)
        return Host(width=1900.0, anim_lengths={i: 60 for i in range(40)}, flyer=True, **k)

    def running(self, key, host, numbers, seconds, rate, each, anims=None):
        """Our script of an enemy of Ecclesia, run in the preview's room at this frame rate (numbers: in seconds and pixels); each(t, host, session) behind every frame."""
        from hodlib import enemyrun
        entry = ei.behaviours("ooe")["enemies"][key]
        lua = "\n".join(["local SOUNDS = {}"] + ["local %s = %s" % kv for kv in numbers.items()] + ['local %s = "%s"' % kv for kv in entry.get("words", {}).items()] + [ei.script_text("ooe", entry)])
        rows = [dict({"name": n, "count": p["count"], "anim": 0, "hp": 1}, **{k: p[k] for k in ("hurts", "hittable") if k in p}) for n, p in entry.get("parts", {}).items()]
        with enemyrun.Session(enemyrun.Script(lua, "enemy", list(entry["anims"]) + ["waits"], entry["sounds"], [], limits=entry.get("limits"), parts=rows)) as s:
            host.rate, host.part_rows = rate, rows
            for t in range(int(seconds * rate)):
                self.assertEqual(s.step(host, 1, 1 / rate), "RAN", s.log[-9:])
                each(t, host, s)
                host.events = []
                host.physics()

    def test_the_mimics_poses(self):
        """Two poses its sheet gives an odd palette come in without the hidden strip that has it; each tick keeps the box it had, and the steps are as long as before in all. A picture of two
        palettes is given piece by piece: as one picture it would have to do with 15 colours."""
        of = ei.behaviours("ooe")["enemies"]["ooe:mimic"]["pictures"]
        low, back, high, up = [-11, -24, 15, 0], [-8, -24, 18, 0], [-5, -27, 19, 0], [-5, -27, 17, 0]
        self.assertEqual([box for t, _, box in of["2"]["steps"] for _ in range(t)], [low] * 12 + [back] * 6 + [high] * 8 + [low] * 3 + [up] * 6 + [high] * 3 + [back] * 3)
        self.assertEqual((sum(t for t, *_ in of["1"]["steps"]), of["1"]["once"], {box is None for *_, box in of["1"]["steps"]}), (77, True, {True}))
        shown = lambda n: list(dict.fromkeys(parts[0]["frame"] for _, parts, _ in of[n]["steps"]))  # noqa: E731
        self.assertEqual((shown("1"), shown("2")), (list(range(15)), list(range(15, 22))))
        for n, odd, hidden, pieces in (("1", 10, 8, 10), ("2", 18, 7, 8)):
            for _, parts, _ in of[n]["steps"]:
                self.assertEqual([p.get("piece") for p in parts], [k for k in range(pieces) if k != hidden] if parts[0]["frame"] == odd else list(range(len(parts))) if parts[0]["frame"] > 1 else [None])

    def test_what_grows_and_fades_beside_them(self):
        """The Skeleton Hero's sparks wind round each other and leave a trail as long as they fly, and hurt where they did; the copies of the Curse Diva and the Banshee grow while they scream, and they hurt and are hit as before."""
        book = ei.behaviours("ooe")["enemies"]
        of = book["ooe:skeleton_hero"]["pictures"]["2"]
        last, times = of["again"]
        self.assertGreaterEqual(sum(t for t, _ in of["steps"]) + times * sum(t for t, _ in of["steps"][-last:]), 181)      # (its shot's life)
        self.assertEqual(sum(t for t, _ in of["steps"][-last:]), 26)
        self.assertEqual(of["box"], [0, -6, 16, 2])
        for i, (_, parts) in enumerate(of["steps"]):
            self.assertTrue(all("alpha" not in p for p in parts[:3]) and all(1 <= p["alpha"] <= 30 and 0 <= p["at"][0] <= 4 * i for p in parts[3:]), i)      # (nothing lies behind where it began)
        for who, hurts in (("curse_diva", [-16, -15, 18, -8]), ("banshee", [-48, -80, 48, 16])):
            cry = book["ooe:" + who]["pictures"]["9"]["steps"]
            self.assertEqual(sum(t for t, *_ in cry), 24)
            for i, (_, parts, body, attack) in enumerate(cry):
                self.assertEqual((parts[0], body, attack), ({"frame": 74 + i % 2}, [-8, -32, 12, 18], hurts))
                self.assertEqual([p["frame"] for p in parts[1:]], [74, 75])
        entry = dict(ei.behaviours("cotm")["enemies"]["cotm:skeleton_soldier"], pictures={"5": {"steps": [[9, [{"frame": 0}], [-8, -36, 8, 0], [-30, -20, -8, -12]], [9, [{"frame": 0}], [-8, -36, 8, 0]]]}})
        with mock.patch("hodlib.scratch.ownrom.open_sources", lambda *a: {}), mock.patch("hodlib.scratch.ownrom.draw", lambda *a: (None, [10, 40])):
            got = ei.pictured(self.data(), entry, mock.Mock(files=None))
        self.assertEqual([(got["frames"][k[0]]["body"], got["frames"][k[0]]["attack"]) for k in next(a for a in got["anims"] if a["number"] == 5)["keys"]],
                         [([-8, -36, 8, 0], [-30, -20, -8, -12]), ([-8, -36, 8, 0], None)])

    def test_death(self):
        """The original's death: one more animation, or the reader's "die" made whole; the shared pictures' source comes with it."""
        from hodlib.scratch import ownedit, scriptkind
        from hodlib import cotm_enemies

        def part(src, n, x):
            return {"src": src, "frame": n, "palette": 0, "at": [x, -3], "flip": [False, False], "turn": 0}
        death = {"sources": {"effect": dict(cotm_enemies.EFFECT_SOURCE)}, "keys": [[[part("effect", 0, 2), part("body", 1, 0)], 4], [[part("effect", 1, 2)], 6], [[part("effect", 0, 2), part("body", 1, 0)], 5]]}
        for more in ([], [{"number": 9, "name": "die", "keys": [[0, 8]], "loop": True}]):
            e = self.make(death=death, anims=self.data()["anims"][:1] + more + self.data()["anims"][1:])
            own = ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde"), "Soldier")
            names = [a["name"] for a in own["anims"]]
            self.assertEqual((sorted(names), names[0], names[own["death_anim"]]), (["die", "strike", "waits", "walk"], "walk", "die"))
            a = own["anims"][own["death_anim"]]
            self.assertEqual((a["loop"], a["keys"]), (False, [[2, 4], [3, 6], [2, 5]]))
            self.assertEqual([f["rom"] for f in own["frames"][2:]], [{"parts": k[0]} for k in death["keys"][:2]])
            self.assertEqual([f["boxes"] for f in own["frames"][2:]], [[], []])
            self.assertEqual(sorted(own["rom"]["sources"]), ["body", "effect"])
            self.assertEqual(scriptkind.entry(own, "u", "soldier", None, "p")["death_anim"], "die")
            self.level_takes(e, "Soldier")
        self.assertNotIn("death_anim", self.make(death=None)["own"])
        self.assertNotIn("death_anim", self.make(death=death, boss=True)["own"])
        self.assertIn("how it dies", self.make(missing=["death: a picture that is no whole frame"])["left_out"])
        for bad in (0, 4, -1, True, "die"):
            with self.assertRaises(ownedit.OwnEditError, msg=bad):
                ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde", death_anim=bad), "Soldier")

    def test_a_casters_sign(self):
        """The sign of all who cast one: it lies over their own animation, whose boxes, pictures and times stay; the glyph comes after a while, everything is gone at the
        end, one that stays goes round without a jump, and nothing outgrows what can be saved."""
        from unittest import mock
        from hodlib import enemyimport_sign as sign
        from hodlib.scratch import ownedit, ownrom
        book = {k: e["sign"] for k, e in ei.behaviours("ooe")["enemies"].items() if "sign" in e}
        self.assertEqual(sorted(k[4:] for k in book), ["black_fomor", "jiang_shi", "necromancer", "nova_skeleton", "white_fomor"])
        shared = {"sources": {"effect_one": {"pages": []}}, "files": []}
        rom, own = mock.Mock(spec=["files"]), [[0, 4], [1, 6]]
        plain = {"src": "body", "frame": 0, "palette": 0, "at": [0, 0], "flip": [False, False], "turn": 0}
        with mock.patch.multiple(ownrom, table=lambda t: {"shared": shared, "code": {"files": [{"name": n} for n in ("raw/rom/range_0x0_512", "raw/rom/ftc/arm9.bin")]}}, table_enemy=lambda t, e: {}, enemy_rom=lambda *a: {"resources": {"files": []}, "sources": {}},
                                 open_sources=lambda *a: {}, draw=lambda *a: (None, (10, 40))), mock.patch.object(sign, "sources", lambda *a: ({}, set())):
            for key, of in book.items():
                loop = not all(ticks for _, ticks, *_ in of["in"].values())
                anims = [{"number": int(n), "name": "a%s" % n, "keys": own, "loop": True} for n in of["in"]]
                got = ei.pictured(self.data(anims=anims), {"sign": of}, rom)
                for a in got["anims"]:
                    begins, ticks, *until = of["in"][str(a["number"])]
                    until, t = (until or [of.get("until")])[0], 0
                    self.assertEqual((a["loop"], sum(k[1] for k in a["keys"]) % (ticks or sign.LAP)), (not ticks, 0), key)
                    self.assertLessEqual(len(a["keys"]), ownedit.MAX_KEYS, key)
                    for frame, n in a["keys"]:
                        f = got["frames"][frame]
                        was = got["frames"][0 if t % 10 < 4 else 1]
                        self.assertEqual((f["body"], f["attack"]), (was["body"], was["attack"]), (key, t))
                        parts = f["rom"].get("parts") or [plain]
                        self.assertLessEqual(len(parts), 40, key)
                        self.assertEqual([p["src"] for p in parts].count("body"), 1, key)
                        glyph, age = [i for i, p in enumerate(parts) if p["src"] == "sign_white"], begins + t
                        self.assertEqual(bool(glyph), age >= sign.GATHERS - sign.STEP and (until is None or age < until + 16) if abs(age - sign.GATHERS) > 8 and (until is None or abs(age - until - 16) > 4) else bool(glyph), (key, t))
                        self.assertTrue(all(i < [p["src"] for p in parts].index("body") for i in glyph), key)          # (never behind the enemy)
                        if until is not None and age >= until + sign.GOES or age < 0 and age + n <= 0:
                            self.assertEqual(len(parts), 1, (key, t))
                        t += n
                self.assertEqual(loop, "until" not in of)
            once = ei.pictured(self.data(anims=[{"number": 1, "name": "a", "keys": own, "loop": False}]), {"sign": dict(book["ooe:jiang_shi"], **{"in": {"1": [0, 4]}})}, rom)
            self.assertEqual(sum(k[1] for k in once["anims"][0]["keys"]), 10)       # (one that plays once is never cut short)
        of = book["ooe:necromancer"]
        self.assertEqual(sign.look(of, 300), sign.look(of, 300 + sign.LAP))

    def test_equal_pictures_of_steps_are_one(self):
        from unittest import mock
        from hodlib.scratch import ownedit, ownrom
        steps = [[6, [{"frame": 3, "size": [0.5, 0.5]}]], [4, [{"frame": 3}]], [5, [{"frame": 4}]]]
        rom, had = mock.Mock(spec=["files"]), self.data()
        with mock.patch.multiple(ownrom, table=lambda t: {}, table_enemy=lambda t, e: {}, enemy_rom=lambda *a: {}, open_sources=lambda *a: {}, draw=lambda *a: (None, (8, 8))):
            got = ei.pictured(self.data(), {"pictures": {"12": {"steps": steps, "again": [2, 126], "box": [-8, -8, 8, 8]}}}, rom)
            for bad, why in (([2, 127], "257 steps"), ([4, 1], "the last 4 of 3"), ([0, 5], "the last 0 of 3")):      # (more could not be saved in the library)
                with self.assertRaisesRegex(ei.ImportProblem, why):
                    ei.pictured(self.data(), {"pictures": {"12": {"steps": steps, "again": bad, "box": [-8, -8, 8, 8]}}}, rom)
            once = ei.pictured(self.data(), {"pictures": {"12": {"steps": steps + [[5, [{"frame": 4}], [-4, -4, 4, 4]]], "box": [-8, -8, 8, 8]}}}, rom)
        keys, first = next(a["keys"] for a in got["anims"] if a["number"] == 12), len(had["frames"])
        self.assertEqual((len(keys), len(got["frames"]) - first), (ownedit.MAX_KEYS, 3))
        self.assertEqual(keys[:5], [[first, 6], [first + 1, 4], [first + 2, 5], [first + 1, 4], [first + 2, 5]])
        self.assertEqual(len({id(k) for k in keys}), len(keys))                       # (each step its own list: one that is changed changes no other)
        self.assertEqual((len(once["anims"][-1]["keys"]), len(once["frames"]) - first), (4, 4))      # (another box is another picture)

    def test_a_death_without_some_pictures(self):
        """"death_without": what our enemy doesn't carry about (a coffin in the room) is not in its death."""
        def part(src, n):
            return {"src": src, "frame": n, "palette": 0, "at": [0, 0], "flip": [False, False], "turn": 0}
        body, coffin, puff, same = part("body", 1), part("body", 65), part("effect", 65), part("body", 2)
        keys = [[[coffin], 3], [[body, coffin], 4], [[coffin], 5], [[puff, coffin], 6], [[body, coffin], 2], [[coffin], 7]]
        far = dict(body, at=[-113, 71])                               # (a feather it lost on its way: not a piece of its death)
        frames = []
        ei.dies({"boss": False, "death": {"sources": {}, "keys": [[[body, far], 3], [[far], 4], [[puff], 5]]}}, [{"name": "walk"}], frames, within=100)
        self.assertEqual([f["rom"]["parts"] for f in frames], [[body], [puff]])
        data, frames, anims = {"boss": False, "death": {"sources": {}, "keys": keys}}, [], [{"name": "walk"}]
        self.assertEqual(ei.dies(data, anims, frames, without=[65]), 1)
        self.assertEqual([f["rom"]["parts"] for f in frames], [[body], [puff]])      # (the shared sheet's picture 65 is another one)
        self.assertEqual(anims[1]["keys"], [[0, 9], [1, 6], [0, 2]])
        self.assertIsNone(ei.dies({"boss": False, "death": {"sources": {}, "keys": [[[coffin], 3]]}}, [{"name": "walk"}], [], without=[65]))
        frames, anims = [], [{"name": "walk"}]
        ei.dies({"boss": False, "death": {"sources": {}, "keys": [[[same], 3], [[], 5]]}}, anims, frames)
        self.assertEqual(anims[1]["keys"], [[0, 3], [1, 5]])                         # (without the key nothing changes)

    def test_its_death_when_its_animations_change(self):
        """"Start from..." and "From a ROM..." replace or renumber its animations: its death follows its own, or goes with it."""
        from editor import enemymaker
        from hodlib.scratch import ownstart
        own = {"frames": [{}] * 5, "anims": [{"keys": [[0, 5]]}, {"keys": [[4, 5]]}, {"keys": [[2, 5]]}], "death_anim": 2}
        for frames, want in ((5, 2), (4, 1), (2, None)):
            o = dict(own, frames=[{}] * frames)
            ownstart._clamp_anims(o)
            self.assertEqual(o.get("death_anim"), want, frames)
        first = {"frames": [{}] * 3, "anims": [{"keys": [[4, 5]]}, {"keys": [[2, 5]]}], "death_anim": 1}
        ownstart._clamp_anims(first)
        self.assertNotIn("death_anim", first)                      # (it would be its first now)
        e = self.make(death={"sources": {}, "keys": [[[{"src": "body", "frame": 1, "palette": 0, "at": [0, 0], "flip": [False, False], "turn": 0}], 4]]})
        mine = dict(e["own"], name="DLL_ABCDE", stem="abcde")
        got = enemymaker.own_rom_use({"table": "cotm", "id": "zombie", "enemy": {"name": "Soldier", "own": mine}})
        self.assertTrue(mine["death_anim"] and "death_anim" not in got["own"])

    def test_a_shot_that_falls(self):
        from hodlib.scratch import ownedit
        bone = {"name": "bone", "anim": 9, "attack": 50, "element": None, "gravity": 0.1, "life": 120, "at": [-14, -24], "walls": "pass", "hit": "end"}
        anims = [{"number": n, "name": None, "keys": [[0, 5]] * 3, "loop": True} for n in (0, 5, 9)]
        e = self.make(key="cotm:skeleton", shots=[bone], anims=anims)
        own = ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde"), "Skeleton")
        s = own["shots"][0]
        self.assertEqual(s["at"], [14, -24])   # (ahead, where its picture looks left)
        self.assertEqual((s["name"], s["gravity"], s["life"], own["anims"][s["anim"]]["name"]), ("bone", 360, 2, "bone"))
        self.assertEqual(e["own"]["shots"][0]["element"], ["strike"])       # (a bone, by the book)
        self.assertAlmostEqual(s["power"], 0.774, 3)     # (0.5 to the power of the attack's curve)
        self.assertEqual(own["v"], ownedit.V_FALL)       # (older tools refuse it: they would drop both without a word)
        self.assertTrue(ownedit.shots_fall(own))
        self.assertEqual(self.level_takes(e, "Skeleton")["own"]["shots"][0]["gravity"], 360)
        with self.assertRaisesRegex(ownedit.OwnEditError, "only a newer OpenHoD"):   # (the old way, that builds: it would fly straight)
            ownedit.prepare(own, e["ai"])
        plain = ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde", shots=[{k: v for k, v in dict(s, gravity=0, power=1).items() if k != "element"}]), "Skeleton")
        self.assertEqual((plain["v"], ownedit.shots_fall(plain), "power" in plain["shots"][0]), (2, False, False))
        for bad in ({"gravity": "down"}, {"power": -1}, {"gravity": 1e9}):
            with self.assertRaises(ownedit.OwnEditError, msg=bad):
                ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde", shots=[dict(s, **bad)]), "Skeleton")
        with self.assertRaises(ei.ImportProblem):
            self.make(key="cotm:skeleton", shots=[dict(bone, gravity=None)], anims=anims)

    def test_a_shot_that_flies_off_the_screen(self):
        """It lives until it has left HoD's screen: as long as the reader says, longer when it is slower, and a beam our book tells about by the speed of its script."""
        bone = {"name": "bone", "anim": 9, "attack": 50, "element": None, "gravity": 0, "life": 120, "at": [0, 0], "walls": "pass", "hit": "end", "struck": "pass", "leaves": True}
        anims = [{"number": n, "name": None, "keys": [[0, 5]] * 3, "loop": True} for n in (0, 5, 9)]
        make = lambda bone, **o: self.make_with(o, key="cotm:skeleton", shots=[bone], anims=anims)["own"]["shots"][0]       # noqa: E731
        self.assertEqual([make(bone)["life"], make(bone, speed=0.5)["life"], make(dict(bone, leaves=False), speed=0.5)["life"]], [2, 4, 2])
        self.assertEqual((make(bone)["hit"], make(bone)["struck"]), ("end", "pass"))
        book = ei.behaviours("cotm")
        book["enemies"]["cotm:skeleton"]["leaves"] = {"bone": "WALK_SPEED"}        # (1 pixel a tick, as all numbers here)
        with mock.patch.object(ei, "behaviours", lambda game: book):
            self.assertAlmostEqual(make(bone)["life"], 385 / 60, 2)
        holy = ei.behaviours("cotm")["enemies"]["cotm:holy_armor"]                 # (its three beams vanished after 128 and 192 pixels)
        self.assertEqual({n: "BEAM_FAST" in v and v in holy["numbers"] for n, v in holy["leaves"].items()}, {"holy_3": True, "holy_4": True, "holy_5": True})

    def test_what_our_book_knows(self):
        spear = {"name": "spear", "anim": 9, "attack": 50, "element": None, "gravity": 0, "life": 60, "at": [0, 0], "walls": "pass", "hit": None}
        anims = [{"number": n, "name": None, "keys": [[0, 5]] * 3, "loop": True} for n in (0, 5, 9)]
        self.assertEqual(self.make(key="cotm:skeleton_spear", shots=[spear], anims=anims)["own"]["shots"][0]["hit"], "pass")
        with self.assertRaisesRegex(ei.ImportProblem, "in our book"):     # (the two halves disagree: said, never chosen)
            self.make(key="cotm:skeleton_spear", shots=[dict(spear, hit="end")], anims=anims)

    def test_a_shot_of_its_own_pictures(self):
        piece = {"of": 9, "shown": {"unit": "ticks", "sum": [152]}, "attack": {"unit": "one", "sum": [35]}}
        entry = {"anims": {"swim": 0}, "drawn": {"piece": piece}}
        data = self.data(anims=[{"number": n, "name": None, "keys": [[0, 5]], "loop": True} for n in (0, 9)])
        real, ei.numbers = ei.numbers, lambda rom, e, anims: {k: v["sum"][0] for k, v in e["numbers"].items()}
        self.addCleanup(setattr, ei, "numbers", real)
        got = ei.complete(data, entry, b"")
        self.assertEqual(data["shots"], [])              # (what the reader gave stays as it is)
        self.assertEqual([(s["name"], s["anim"], s["life"], s["attack"], s["gravity"], s["walls"], s["hit"]) for s in got["shots"]], [("piece", 9, 152, 35, 0, "pass", "pass")])
        self.assertEqual((len(got["frames"]), len(got["anims"])), (len(data["frames"]), len(data["anims"])))
        self.assertEqual(len(ei.complete(got, entry, b"")["shots"]), 1)      # (completed once)
        bare = dict(data["frames"][0], body=None)
        for what, d, e in (("doesn't have", data, {"drawn": {"piece": dict(piece, of=7)}}), ("of its own", data, {"anims": {"swim": 9}}), ("without a box", dict(data, frames=[bare]), {})):
            with self.assertRaisesRegex(ei.ImportProblem, what):
                ei.complete(d, dict(entry, **e), b"")

    def test_a_shot_that_lies_many_ways(self):
        still = {"steps": [[5, [{"frame": 4}]], [3, [{"frame": 7}], [-1, -1, 1, 1]]], "box": [-8, -8, 8, 8]}
        entry = {"shots": ["piece", "other"], "pictures": {"90": still}, "drawn": {"piece": {"of": 90, "ways": 4, "attack": 1}}, "known": {"piece": {"ends_with_enemy": True}}, "elements": {"touch": ["slash"], "piece": ["poison"]}}
        before, got = json.dumps(entry), ei.all_ways(entry)
        self.assertEqual(json.dumps(entry), before)
        self.assertEqual(got["shots"], ["piece", "other", "piece_1", "piece_2", "piece_3"])
        self.assertEqual([(n, d["of"], d["attack"], "ways" in d) for n, d in got["drawn"].items()], [("piece", 90, 1, False), ("piece_1", 91, 1, False), ("piece_2", 92, 1, False), ("piece_3", 93, 1, False)])
        self.assertEqual(got["pictures"]["90"], still)
        for i, turn in ((1, 49152), (2, 32768), (3, 16384)):      # (a quarter down on the screen is a quarter up in a picture that looks to the left)
            self.assertEqual(got["pictures"][str(90 + i)], {"steps": [[5, [{"frame": 4, "turn": turn}]], [3, [{"frame": 7, "turn": turn}], [-1, -1, 1, 1]]], "box": [-8, -8, 8, 8]})
            self.assertEqual((got["known"]["piece_%d" % i], got["elements"]["piece_%d" % i]), ({"ends_with_enemy": True}, ["poison"]))

    def test_a_shot_of_the_reader_that_points_many_ways(self):
        entry = {"shots": ["flame"], "anims": {"fly": 4}, "ways": {"flame": {"n": 4, "from": 100, "steps": [[2, 37], [2, 38]], "box": [-6, -6, 6, 6]}}, "known": {"flame": {"struck": "end"}}, "elements": {"flame": ["fire"]}, "look": {"flame": "a flame"}}
        before, got = json.dumps(entry), ei.all_ways(entry)
        self.assertEqual((json.dumps(entry), "ways" in got), (before, False))
        self.assertEqual((got["shots"], got["anims"]), (["flame", "flame_1", "flame_2", "flame_3"], {"fly": 4, "flame_1": 101, "flame_2": 102, "flame_3": 103}))
        self.assertEqual(got["known"]["flame_1"], {"struck": "end", "of": "flame", "as": "flame_1"})
        self.assertEqual((got["elements"]["flame_3"], got["look"]["flame_3"]), (["fire"], "a flame"))
        self.assertEqual({k: v["steps"][1] for k, v in got["pictures"].items()}, {"101": [2, [{"frame": 38, "turn": 49152}]], "102": [2, [{"frame": 38, "turn": 32768}]], "103": [2, [{"frame": 38, "turn": 16384}]]})
        devil = ei.behaviours("ooe")["enemies"]["ooe:devil"]
        with open(os.path.join(ei.FOLDER, "ooe", "devil.lua"), encoding="utf-8") as f:
            self.assertIn("local WAYS = %d " % sum(n.startswith("shot23d1e8") for n in devil["shots"]), f.read())

    def test_the_body_of_edimmu(self):
        """Each piece lies where the head was, turned as the head was there, at any frame rate; the head is drawn over the body, the tail under it."""
        from hodlib import enemyai, enemyrun
        entry = ei.behaviours("ooe")["enemies"]["ooe:edimmu"]
        rows = [dict(p, name=n, hp=1) for n, p in entry["parts"].items()]      # (the game draws a later part over an earlier one)
        self.assertEqual([(r["name"], r["count"]) for r in rows], [("tail", 1)] + [("piece_%d" % k, 3) for k in range(6, 0, -1)] + [("head", 1)])
        self.assertEqual([(r["hittable"], r.get("hurts", True)) for r in rows], [(False, True)] * 7 + [(False, False)])
        steps = {n: entry["pictures"][str(r["picture"])]["steps"] for n, r in entry["parts"].items()}
        self.assertTrue(all(p["flip"] for s in steps.values() for _, parts in s for p in parts))      # (parts aren't mirrored with the enemy, which looks right)
        self.assertEqual([[t, parts[0]["frame"]] for t, parts in steps["head"]], [[t, parts[0]["frame"]] for t, parts in entry["pictures"]["45"]["steps"]])
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        every, back = 6, list(range(19, 0, -1))
        numbers = {"DART_LEAST": 1.0, "DART_LEAST_HARD": 1.5, "DART_MOST": 3.0, "ASIDE": 32, "ABOVE": 24, "WINDS": 0.0625, "PIECE_EVERY": every}
        lua = ei.script("local SOUNDS = {}\n" + ei.script_text("ooe", entry).replace("\nlocal WAITS = ", "\nlocal FLIES = true\nlocal WAITS = ", 1), entry, numbers, ei.OPTIONS)

        class Host(enemyai.SimHost):
            rate = 60

            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)
        for rate in (30, 60, 120):
            with enemyrun.Session(enemyrun.Script(lua, "enemy", ["swim"], parts=rows)) as s:
                hosts, most = [], 0
                for n in (1, 2):                      # (two of them: each has a trail of its own)
                    h = Host(width=1900.0, x=300.0 * n, player_x=300.0 * n + 80, anim_lengths={0: 60}, flyer=True)
                    h.rate, h.seed, h.part_rows, h.was = rate, 7919 * n, rows, []
                    hosts.append(h)
                for t in range(12 * rate):
                    for n, h in enumerate(hosts, 1):
                        self.assertEqual(s.step(h, n, 1 / rate), "RAN", s.log[-3:])
                        most = max(most, s.steps)
                        parts, turn = h.part_state(), -h.pic.get("rotate", 0)
                        h.was.append((h.x, h.y, turn))
                        self.assertEqual((h.pic["opacity"], parts[-1]["x"], parts[-1]["y"], all(p["shown"] for p in parts)), (0, 0, 0, True))
                        self.assertAlmostEqual((parts[-1]["turn"] - turn + 180) % 360, 180, delta=0.05)
                        for p, i in zip(parts, back):
                            x, y, turn = h.was[max(0, t - i * every * rate // 60)]
                            self.assertLess(math.hypot(h.x + p["x"] - x, h.y + p["y"] - y), 0.5, (rate, t, i))
                            self.assertLess(abs((p["turn"] - turn + 180) % 360 - 180), 1.5, (rate, t, i))
                        h.x, h.y = h.x + h.vel[0] * 60 / rate, h.y + h.vel[1] * 60 / rate
                h = hosts[0]
                before = [(p["x"], p["y"]) for p in h.part_state()]
                h.x += 50                             # (another PC has it there: the whole body goes along)
                s.step(h, 1, 1 / rate)
                self.assertLess(max(math.hypot(p["x"] - x, p["y"] - y) for p, (x, y) in zip(h.part_state(), before)), 8)
                h.pic["opacity"] = 100                # (a word of another PC, from before its body was there: it is there again as the next dart begins)
                for p in h._parts:
                    p["shown"] = False
                for t in range(3 * rate):
                    s.step(h, 1, 1 / rate)
                self.assertEqual((h.pic["opacity"], all(p["shown"] for p in h.part_state())), (0, True))
                self.assertLess(most, 20000)          # (of the 200,000 steps a think may take)
            line = "    me.way = me.way + math.max(-most, math.min(most, off))\n"
            self.assertEqual(lua.count(line), 1)      # (another PC says all at once that it swims 84 degrees another way: seen in the game, a corner in its body)
            with enemyrun.Session(enemyrun.Script(lua.replace(line, line + "    me.told = (me.told or 0) + 1\n    if me.told == %d then me.way = me.way + 84 end\n" % (2 * rate)), "enemy", ["swim"], parts=rows)) as s:
                h, seen = Host(width=1900.0, x=300.0, player_x=380.0, anim_lengths={0: 60}, flyer=True), []
                h.rate, h.part_rows = rate, rows
                for t in range(4 * rate):
                    self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                    seen.append([p["turn"] for p in h.part_state()])
                    h.x, h.y = h.x + h.vel[0] * 60 / rate, h.y + h.vel[1] * 60 / rate
                self.assertLess(max(abs((b - a + 180) % 360 - 180) for old, new in zip(seen[5:], seen[6:]) for a, b in zip(old, new)), 240 / rate + 0.5)
                self.assertGreater(max(abs((b[-1] - a[-1] + 180) % 360 - 180) for a, b in zip(seen[5:], seen[6:])), 200 / rate)

    def test_the_black_fomors_flame(self):
        """His flame's band lies where its head was, whatever he does meanwhile and at any frame rate; one box hurts, at its head; it is gone after its time."""
        from hodlib import enemyai, enemyrun
        entry = ei.behaviours("ooe")["enemies"]["ooe:black_fomor"]
        rows = [dict(p, name=n, hp=1) for n, p in entry["parts"].items()]
        self.assertEqual([(r["name"], r["count"], r["hurts"], r["hittable"]) for r in rows], [("flame", 40, False, False), ("puff", 3, False, False)])      # (so many pieces never hurt more than once)
        self.assertEqual((entry["shots"], entry["elements"]), ([], {"stroke": ["dark"]}))
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        numbers = {"AROUND": 84, "ABOVE": 34, "ABOVE_MORE": 45, "NEAR": 15, "PULL_FAR": 0.025, "PULL_NEAR": 0.0125, "TOP_SPEED": 1.6, "THERE": 1, "GIVES_UP": 120, "CASTS_AT": 64, "CASTS_ABOVE": 32, "SLOWS": 20,
                   "RAISES_FOR": 30, "SIGN_FOR": 160, "SENDS_FOR": 30, "LOWERS_FOR": 25, "THROWN": 0.5, "HURT_FOR": 20, "STAGGERS_FOR": 30, "FADE_FOR": 15, "GONE_FOR": 30, "SIDE_LEAST": 50, "SIDE_MOST": 90, "OVER_MOST": 75,
                   "OVER_LEAST": 30, "APPEAR_FOR": 15, "FLAME_SPEED": 3.1, "FLAME_BRAKES": 0.96, "FLAME_HURRIES": 1.08, "FLAME_TOP": 5, "FLAME_STEADIES": 0.98, "FLAME_OVER": 128, "FLAME_AHEAD": 160, "FLAME_THICK": 8,
                   "FLAME_FOR": 154, "FLAME_FADES": 24}
        self.assertEqual(set(numbers), set(entry["numbers"]))
        lua = ei.script("local SOUNDS = {}\n" + ei.script_text("ooe", entry).replace("\nlocal WAITS = ", "\nlocal FLIES = true\nlocal WAITS = ", 1), entry, numbers, ei.OPTIONS)
        anims = ["glide", "hurt", "raise", "draw", "send", "lower", "fade", "appear"] + ["flame_%d" % n for n in range(1, 41)] + ["puff_%d" % n for n in range(1, 6)]

        def goes(tick):                               # (how fast its head is after so many ticks, and how far it can turn in that one: as the script tells it, by the numbers above)
            return 3.1 * 0.96 ** tick if tick <= 44 else min(5 * 1.0747, 3.1 * 0.1652 * 1.08 ** (tick - 44))

        def bends(tick):
            learnt = 360 / 4096 * (tick if tick < 44 else tick - 44 + 3.69)
            return learnt if learnt <= 7.53 else 7.53 * 0.98 ** ((learnt - 7.53) * 4096 / 360)

        def sees(x, y):                               # (a hair too level or too upright: so it is no matter of chance to which side it falls off once it is past)
            way = math.degrees(math.atan2(y, x))
            straight = round(way / 90) * 90
            return straight + math.copysign(abs(way - straight) // 0.35 * 0.35, way - straight)

        def path(x, y, side, first, then):
            fine = lambda v: math.floor(v * 4096 + 0.5) / 4096       # (every PC rounds as this: a hair decides when it sees its aim a step further)
            way, out = 0 if side > 0 else 180, [(x, y)]
            for n in range(1, 179):
                to = first if n < 44 else then
                off = (sees(to[0] - x, to[1] - y) - way + 180) % 360 - 180
                way = fine(way + max(-bends(n), min(bends(n), off)))
                x, y = fine(x + goes(n) * math.cos(math.radians(way))), fine(y + goes(n) * math.sin(math.radians(way)))
                out.append((x, y))
            return out

        class Host(enemyai.SimHost):
            rate, boxes = 60, 0

            def ext(self, i, a):
                self.boxes += i == enemyai.EXT["hitbox"][0]
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)
        # (online the PC that looks on goes on with a state when no word comes for the next one it chose: here the glide goes on each time he chooses to cast again while his flame is out)
        no_word = """
local goes = enemy.states.glide.each_frame
enemy.states.glide.each_frame = function(me)
  local to = goes(me)
  if to ~= "cast" or not me.burns then return to end
end
"""
        for rate, side, alone in ((30, 1, True), (60, 1, True), (60, -1, True), (120, -1, True), (60, 1, False), (30, -1, False)):
            with self.subTest(rate=rate, side=side, alone=alone), enemyrun.Session(enemyrun.Script(lua + no_word * (not alone), "enemy", anims, ["SAR_PL_G_YAMI2"], parts=rows)) as s:
                h = Host(width=1900.0, x=800.0, player_x=800.0 + 12 * side, anim_lengths={}, flyer=True)
                h.rate, h.seed, h.part_rows, h.player, h.hitbox = rate, 5, rows, [800.0 + 12 * side, -21.0], None
                seen, heads, puffs, most, start, blown, t = [], [], [], 0, None, False, 0
                first, then = (h.player[0], -1.0 - 128), None
                while t < 20 * rate and (not seen or seen[-1]):
                    age = (len(seen) + 1) * 60 / rate
                    if seen and then is None and age >= 43:     # (you walk on: it comes for the place where you are now)
                        h.player[0] += 30 * side
                        then = (h.player[0], -1.0)
                    if not alone and s.state == "glide" and seen:
                        h.player = [h.x + side, h.y + 40]    # (near enough below him that he wants to cast)
                    h.struck = alone and s.state == "glide" and len(seen) * 60 / rate > 90 and not blown      # (a blow while his flame is out: he staggers off, fades and comes back elsewhere)
                    blown = blown or h.struck
                    was, before, h.boxes = s.state, (h.x, h.y), 0
                    self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-9:])
                    most, t, shown = max(most, s.steps), t + 1, [p for p in h.part_state()[:40] if p["shown"]]
                    puffs.append([math.dist((h.x + p["x"], h.y + p["y"]), start or before) if p["shown"] else None for p in h.part_state()[40:]])
                    if was == "cast" and s.state == "sends" or (not seen and shown):
                        start = start or before
                    if shown or seen:
                        seen.append(len(shown))
                    self.assertIn(len(shown), (0, 40))
                    self.assertEqual(h.boxes, 1 if shown else 0, s.state)
                    if shown:
                        age = len(seen) * 60 / rate
                        for n, p in enumerate(h.part_state()[:40], 1):        # (a piece still where he sent it from isn't seen: forty of them on one spot are a square; it is there once it has come half its length)
                            come = max(0, age - 1.5 * (40 - n + 0.5))
                            come = sum(goes(i) for i in range(1, int(come) + 1)) + (come % 1) * goes(int(come) + 1)
                            self.assertAlmostEqual(p["opacity"], 100 * min(1, come / 6) * min(1, (178 - age) / 24), delta=1.5, msg=(age, n, s.state))
                        told = lambda place: [math.floor((v - o) * 8 + 0.5) / 8 for v, o in zip(place, h.home)]        # (as every PC is told it: from his home, in eighths)
                        way = [(x + h.home[0], y + h.home[1]) for x, y in path(*told(start), side, told(first), told(then or first))]
                        at = lambda a: [p + (q - p) * (a - math.floor(a)) for p, q in zip(way[math.floor(max(a, 0))], way[min(178, math.floor(max(a, 0)) + 1)])]
                        kind, (l, up, r, low) = h.hitbox
                        self.assertEqual((kind, round(r - l), round(low - up)), ("hitbox", 16, 16))
                        heads.append((age, h.x + h.face_dir * (l + r) / 2, h.y + (up + low) / 2))
                        self.assertLess(math.dist(heads[-1][1:], at(age)), 1, (age, s.state))
                        for n in (1, 13, 27, 40):
                            p = h.part_state()[n - 1]
                            ago = max(0, age - 1.5 * (40 - n + 0.5))
                            near = min(math.dist((h.x + p["x"], h.y + p["y"]), at_[1:]) for at_ in [(0, *start)] + heads if abs(at_[0] - ago) <= 60 / rate)
                            self.assertLess(near, 5.4 * 60 / rate / 2 + 0.5, (age, n, s.state))
                    else:
                        self.assertIsNone(h.hitbox)
                    h.hitbox, h.events = None, []
                    h.x, h.y = h.x + h.vel[0] * 60 / rate, h.y + h.vel[1] * 60 / rate
                self.assertAlmostEqual((len(seen) - 1) * 60 / rate, 178, delta=60 / rate)
                self.assertLess(most, 20000)          # (of the 200,000 steps a think may take)
                for n, far in enumerate(zip(*puffs)):       # (three dark puffs fly off from where he sent it, one after the other, straight on, each for a second)
                    far = [v for v in far if v is not None]
                    self.assertAlmostEqual(len(far) * 60 / rate, 61, delta=120 / rate)
                    self.assertTrue(31 <= far[0] < 35 and far == sorted(far) and 135 < far[-1] < 150, (n, far[0], far[-1]))
                self.assertEqual(puffs[-1], [None] * 3)

    def test_the_specters_lantern(self):
        """It hangs behind him and swings, its light trails where its flame was, at any frame rate; it stays where it is when he changes sides or another PC moves him a little."""
        from hodlib import enemyai, enemyrun
        entry = ei.behaviours("ooe")["enemies"]["ooe:specter"]
        rows = [dict(p, name=n, hp=1) for n, p in entry["parts"].items()]
        self.assertEqual([(r["name"], r["count"], r["hurts"], r["hittable"]) for r in rows], [("trail", 10, False, False), ("lamp", 1, False, False), ("hand", 1, False, False), ("glow", 1, False, False)])
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        numbers = {"WANDERS": 60, "FLY_SPEED": 1, "PULL_X": 0.03, "PULL_Y": 0.02, "GLOW_LAP": 128, "WAVE": 16, "WAVE_LAP": 256, "SEES": 70, "NEAR": 64, "HIGHER": 32, "SAME_HEIGHT": 48, "FADE_SLOWS": 32,
                   "COMES_BACK": 24, "LAMP_BEHIND": 12, "LAMP_BELOW": 6, "SWING_LAP": 85, "TRAIL_FOR": 29}
        self.assertEqual(set(numbers), set(entry["numbers"]))
        lua = ei.script("local SOUNDS = {}\n" + ei.script_text("ooe", entry).replace("\nlocal WAITS = ", "\nlocal FLIES = true\nlocal WAITS = ", 1), entry, numbers, ei.OPTIONS)
        anims = ["float", "lamp_left", "lamp_right", "hand_left", "hand_right"]

        class Host(enemyai.SimHost):
            rate = 60

            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)
        hop = "    me:teleport(me.side * COMES_BACK, 0)\n"
        self.assertEqual(lua.count(hop), 1)
        for rate, moved, hops in ((30, 0, True), (60, 0, True), (120, 0, True), (60, 50, True), (30, 0, False), (60, 0, False)):      # (online he may turn on the PC that looks on without the hop to his other side)
            with self.subTest(rate=rate, moved=moved, hops=hops), enemyrun.Session(enemyrun.Script(lua if hops else lua.replace(hop, ""), "enemy", anims, ["STRM_EN_SPKTR_V01"], parts=rows)) as s:
                h = Host(width=1900.0, x=800.0, player_x=880.0, anim_lengths={}, flyer=True)
                h.rate, h.seed, h.part_rows, h.player = rate, 7, rows, [880.0, -21.0]
                flames, hooks, sides, dark, swung, most, on, shown, lost = [], [], [], [], [], 0, 0, {}, -1
                for t in range(9 * rate):
                    if t == 2 * rate:                 # (another PC's word from before the lantern was lit: right again as soon as a state begins)
                        for p in h.part_state():
                            p["shown"], p["opacity"] = False, 100
                        shown, lost, state = {}, t, s.state
                    if t == 5 * rate:                 # (you go round him: he fades and comes back on his other side)
                        h.player[0] = h.x - 90
                    self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-9:])
                    most, parts = max(most, s.steps), h.part_state()
                    trail, (lamp, hand, glow) = parts[:10], parts[10:]
                    shown.update((e[1], anims[e[2]]) for e in h.events if e[0] == "part_anim")
                    if lost >= 0 and s.state != state:
                        lost, state = (-1, s.state) if state is None else (lost, None)      # (its first frame comes after the one that says so)
                    if lost < 0:
                        self.assertTrue(all(p["shown"] for p in parts[:12]))
                        self.assertEqual([shown[10], shown[11]], [n + ("right" if h.face_dir > 0 else "left") for n in ("lamp_", "hand_")])
                        self.assertEqual((hand["x"], hand["y"], glow["opacity"]), (0, 0, 53))
                    turn = (lamp["turn"] + 180) % 360 - 180
                    flame = (h.x + lamp["x"] - 8 * math.sin(math.radians(turn)), h.y + lamp["y"] + 8 * math.cos(math.radians(turn)))
                    flames.append(flame)
                    hooks.append(h.x + lamp["x"])
                    if hops:
                        self.assertAlmostEqual(lamp["x"], -12 * h.face_dir, 2)
                    self.assertLess(math.dist((h.x + glow["x"], h.y + glow["y"]), flame), 0.1)
                    self.assertAlmostEqual(hand["opacity"], h.pic.get("opacity", 100), delta=1)
                    self.assertEqual(lamp["opacity"], 100)
                    sides.append(h.face_dir)
                    dark.append(h.pic.get("opacity", 100))
                    swung.append(turn)
                    on += glow["shown"]
                    for k in range(10):
                        ago = 29 / 9 * k * rate / 60
                        a, b = flames[max(0, t - math.floor(ago))], flames[max(0, t - math.ceil(ago))]
                        want = [v + (w - v) * (ago - math.floor(ago)) for v, w in zip(a, b)]
                        p = trail[9 - k]
                        self.assertLess(math.dist((h.x + p["x"], h.y + p["y"]), want), 0.6, (t, k))
                    for k, p in enumerate(trail):     # (each as bright as it alone should be, together with what lies under it)
                        through = 1 - p["opacity"] / 100
                        for q in trail[:k]:
                            through *= 1 - q["opacity"] / 100 * max(0, 1 - math.dist((p["x"], p["y"]), (q["x"], q["y"])) / 17) ** 0.5
                        self.assertAlmostEqual(1 - through, 0.04 + 0.46 * k / 9, delta=0.01)
                    if moved and t == 3 * rate:       # (another PC has him there: the lights go along, none is left behind)
                        h.x += moved
                        flames = [(x + moved, y) for x, y in flames]
                    h.events = []
                    h.x, h.y = h.x + h.vel[0] * 60 / rate, h.y + h.vel[1] * 60 / rate
                self.assertEqual(set(sides), {-1, 1})
                self.assertLess(min(dark), 5)
                self.assertTrue(43 < max(swung) <= 45.1 and -45.1 <= min(swung) < -43, (min(swung), max(swung)))
                turned = [t for t in range(1, len(sides)) if sides[t] != sides[t - 1]]
                self.assertTrue(turned and all(abs(hooks[t] - hooks[t - 1]) < 3 for t in turned))
                self.assertLess(max(abs(b - a) for t, (a, b) in enumerate(zip(hooks, hooks[1:])) if not moved or t != 3 * rate), 3.2 * 60 / rate)
                self.assertAlmostEqual(lamp["x"], -12 * h.face_dir, delta=0.5)      # (and in the end it is in that hand)
                self.assertAlmostEqual(on / len(sides), 0.5, delta=0.06)
                self.assertLess(most, 20000)          # (of the 200,000 steps a think may take)

    def test_a_thing_that_points_along_its_fall(self):
        got = ei.arc(0, 8, 0.25, 120)                                # (the Grave Digger's shovel)
        self.assertEqual(sum(t for t, _ in got), 120)
        ticks = [turn for t, turn in got for _ in range(t)]
        for t in (1, 9, 17, 60, 120):                                # (looking left its point goes down against the clock)
            self.assertLess(abs((-ticks[t - 1]) % 65536 * 360 / 65536 - math.degrees(math.atan2(0.25 * t, 8))), 1.5)
        up = [turn for t, turn in ei.arc(45, 8, 0.125, 60) for _ in range(t)]
        self.assertTrue(30 < up[0] * 360 / 65536 < 46 and up[-1] < 8192)      # (thrown up: its point is up)

    def test_a_shot_thrown_at_many_heights_and_one_with_other_pictures(self):
        entry = {"shots": ["spear"], "anims": {"hurl": 5}, "pictures": {"90": {"part": {"frame": 45}, "box": [-3, -1, 3, 1]}}, "known": {"spear": {"struck": "end"}}, "flies": {"spear": {"gravity": 1}},
                 "drawn": {"spear": {"of": 90, "arcs": {"up": 2, "down": 1, "each": 5, "ahead": 8, "falls": 0.125, "lasts": 60}, "shown": 1, "attack": 2}}}
        before, got = json.dumps(entry), ei.all_ways(entry)
        self.assertEqual(json.dumps(entry), before)
        self.assertEqual(sorted(got["shots"]), ["spear", "spear_down_1", "spear_up_1", "spear_up_2"])
        self.assertEqual({n: got["pictures"][str(of["of"])]["arc"]["up"] for n, of in got["drawn"].items()}, {"spear": 0, "spear_up_1": 5, "spear_up_2": 10, "spear_down_1": -5})
        self.assertEqual((got["known"]["spear_up_2"], got["flies"]["spear_down_1"]), ({"struck": "end"}, {"gravity": 1}))
        got = ei.all_ways({"shots": ["flame"], "anims": {"fly": 4}, "ways": {"flame": {"from": 100, "others": {"back": {"flipped": 7}}}}})
        self.assertEqual((got["shots"], got["anims"]["flame_back"], got["pictures"]["101"], got["known"]["flame_back"]), (["flame", "flame_back"], 101, {"flipped": 7}, {"of": "flame", "as": "flame_back"}))
        spear = ei.behaviours("ooe")["enemies"]["ooe:spear_guard"]
        with open(os.path.join(ei.FOLDER, "ooe", "spear_guard.lua"), encoding="utf-8") as f:
            self.assertIn("local EACH, MOST = 5.625, %d " % sum(n.startswith("spear_up") for n in spear["shots"]), f.read())

    def test_fading_copies_of_itself(self):
        """shared/copies.lua: each copy lies where the enemy was, turned and with the picture it showed then, at any frame rate; it is seen itself in front of them; online they
        go along when another PC has it elsewhere; nothing of them stays when the state is over or they have faded, also on a PC that got them with another one's word. And who uses it has all it needs in the book."""
        from hodlib import enemyai, enemyrun
        with open(os.path.join(ei.FOLDER, "shared", "copies.lua"), encoding="utf-8") as f:
            shared = f.read()
        users = {k: e for k, e in ei.behaviours("ooe")["enemies"].items() if "../shared/copies.lua" in e.get("script", ())}
        self.assertLessEqual({"ooe:werewolf", "ooe:ladycat", "ooe:black_panther", "ooe:ghost"}, set(users))
        for key, e in users.items():
            with self.subTest(key):
                lua = ei.script_text("ooe", e)
                said = lua[lua.index("local COPIES = {"):]
                names = set(e["anims"]) | set(e.get("made", {})) | set(e.get("holds", {}))
                shown = re.findall(r"(\w+) = ", said.split("pictures = {")[1].split("}")[0])
                states = re.findall(r"(\w+) = \d", said[said.index("states = {"):].split("}")[0])
                self.assertTrue(shown and states)
                shown += re.findall(r'= "(\w+)"', said.split("pictures = {")[1].split("}")[0])
                self.assertLessEqual({n + s for n in shown for s in ("", "_r")}, names)
                for n in states:
                    self.assertRegex(lua, r"enemy\.states\.%s\b" % n)
                self.assertEqual({k: e["parts"]["copy"].get(k) for k in ("count", "hurts", "hittable")}, {"count": 8, "hurts": False, "hittable": False})
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        lua = """
local enemy = hod.enemy("enemy")
enemy.values = {picture = "", n = 0}
enemy.first = "stand"
local function show(me, name) me.picture = name me:play(name) end
enemy.states.stand = {
  on_enter = function(me)
    if WORD then me.copies = nil end                 -- (a PC that never laid them: the enemy's looks and values came with a word, a table never does)
    me.side = SIDE
    me:gravity(false) me:walls(false) me:velocity(0, 0) show(me, "stand")
  end,
  each_frame = function(me) if me:time_in_state() > 0.2 then return "rise" end end,
}
enemy.states.rise = {
  on_enter = function(me) me:face("player") show(me, "spin") end,
  each_frame = function(me)
    me.tilt = me:time_in_state() * 300
    me:velocity(WAY * 300, -200)
    if me:time_in_state() > 0.5 then return "fall" end
  end,
}
enemy.states.fall = {
  on_enter = function(me) me.tilt = 0 show(me, "drop") end,
  each_frame = function(me)
    me:velocity(0, 330)
    if WORD and FADES and me.n == 0 and me:time_in_state() > 0.3 then      -- (faded here, and a word from a PC where they aren't yet)
      me.n, me.copying = 1, true
      me:opacity(0)
      for n = 1, 8 do me:part_show("copy", n, true) end
    end
    if me:time_in_state() > 0.4 then return "stand" end
  end,
}
local COPIES = {states = {rise = 2, fall = 2}, pictures = {spin = true, drop = "smoke"}, solid = 80, weak = 20, fades = FADES}
""" + shared
        names = ["stand", "spin", "drop", "smoke", "spin_r", "drop_r", "smoke_r"]
        rows = [{"name": "copy", "count": 8, "anim": 1, "hp": 1, "hurts": False, "hittable": False}]

        class Host(enemyai.SimHost):
            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)
        for rate, way, fades, word, alone in ((30, 1, None, 0, 0), (60, 1, None, 0, 0), (60, -1, None, 0, 0), (120, -1, None, 0, 0), (60, 1, 0.7, 0, 0), (120, -1, 0.7, 0, 0),
                                             (60, 1, None, 1, 0), (30, -1, 0.7, 1, 0), (60, 1, 0.7, 1, 0), (60, 1, None, 0, 1), (60, -1, None, 0, 1)):
            said = "local WAY, FADES, WORD, SIDE = %d, %s, %s, %s\n" % (way, fades or "nil", "true" if word else "nil", way if alone else "nil")      # (alone: no player to go by)
            with self.subTest(rate=rate, way=way, fades=fades, word=word, alone=alone), enemyrun.Session(enemyrun.Script(said + lua, "enemy", names, parts=rows)) as s:
                h = Host(width=9000.0, x=4000.0, player_x=4000.0 + 900 * way, anim_lengths={i: 60 for i in range(7)}, flyer=True)
                h.rate, h.part_rows, been, plays, began, seen, most, ever = rate, rows, [], {}, None, 0, 0, set()
                for t in range(3 * rate):
                    if t == rate // 2:                  # (another PC's word, in its flight)
                        h.x, h.y, been = h.x + 60, h.y - 40, [(x + 60, y - 40, *more) for x, y, *more in been]
                    was = s.state
                    if alone:
                        h.player = (h.x, h.player[1])
                    self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-4:])
                    most = max(most, s.steps)
                    plays.update((e[1], names[e[2]]) for e in h.events if e[0] == "part_anim")
                    h.events = []
                    ever |= set(plays.values())
                    out = h.part_state()
                    here = (h.x, h.y, out[7]["turn"], plays.get(7))
                    flies = out[7]["shown"]
                    began = (began if began is not None else t) if flies else None
                    self.assertEqual(h.pic.get("opacity", 100), 0 if flies else 100, (t, s.state))
                    if not flies:
                        self.assertFalse(any(p["shown"] for p in out), (t, was))      # (none stays)
                    else:
                        seen += 1
                        self.assertEqual((out[7]["x"], out[7]["y"], out[7]["opacity"]), (0, 0, 100))
                        for n in range(8):
                            p, ago = out[7 - n], n * 2 / 60 * rate
                            self.assertEqual(p["shown"], t - began >= ago - 0.01, (t, n))
                            if not p["shown"]:
                                continue
                            at = len(been) - ago          # (`been` lacks this frame yet)
                            a = been[int(at)] if at < len(been) else here
                            b = been[int(at) + 1] if at + 1 < len(been) else here
                            want = [i + (j - i) * (at - int(at)) for i, j in zip(a[:2], b[:2])]
                            self.assertLess(math.dist((h.x + p["x"], h.y + p["y"]), want), 0.6, (t, n))
                            self.assertEqual(plays[7 - n], a[3].replace("drop", "smoke") if n else a[3], (t, n))
                            if a[3] == b[3]:
                                self.assertLess(abs((p["turn"] - a[2] - ((b[2] - a[2] + 180) % 360 - 180) * (at - int(at)) + 180) % 360 - 180), 0.6, (t, n))
                            if n:
                                self.assertLess(p["opacity"], 81)
                        self.assertEqual(plays[7], {"rise": "spin", "fall": "drop"}[was if was in ("rise", "fall") else s.state] + ("_r" if way > 0 else ""), (t, was, s.state))
                    been.append(here)
                    h.x, h.y = h.x + h.vel[0] * 60 / rate, h.y + h.vel[1] * 60 / rate
                self.assertGreater(seen, rate)
                self.assertEqual({v.removesuffix("_r") for v in ever}, {"spin", "drop", "smoke"})
                self.assertLess(most, 20000)

    def test_the_feathers_of_both_owls(self):
        """Four of them at a blow, whatever the frame rate; they hurt nobody, soon stop going aside and sink evenly, 30 to 65 pixels until they are gone."""
        from hodlib import enemyai, enemyrun
        for key in ("owl", "owl_knight_owl"):
            with self.subTest(key):
                entry = ei.behaviours("ooe")["enemies"]["ooe:" + key]
                for name in ("feather_1", "feather_2"):
                    flies, life = entry["flies"][name], entry["drawn"][name]["shown"]["sum"][0]
                    self.assertGreater(flies["harmless"]["sum"][0], life)
                    self.assertFalse({"gravity", "slower", "chase"} & set(flies))
                    self.assertEqual(sum(t for t, _ in entry["pictures"][str(entry["drawn"][name]["of"])]["steps"]), life)
                if not enemyrun.available():
                    continue
                with open(os.path.join(ei.FOLDER, "ooe", key + ".lua"), encoding="utf-8") as f:
                    lua = f.read()
                shed = lua[lua.index("if me.lost < 4 then"):lua.index("coasts(me, HOVER_SLOWS)", lua.index("if me.lost < 4 then"))]
                lua = 'local THROWN = 120\nlocal enemy = hod.enemy("enemy")\nenemy.values = {lost = 0}\nenemy.first = "a"\nenemy.states.a = {each_frame = function(me)\n' + shed + "end}\n"
                for rate in (30, 60, 120):
                    with enemyrun.Session(enemyrun.Script(lua, "enemy", ["x"], [], ["feather 1", "feather 2"])) as s:
                        h, sent = enemyai.SimHost(width=1900.0, x=800.0, player_x=700.0, anim_lengths={0: 60}, flyer=True), []
                        for _ in range(rate):
                            self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                            sent += [ev for ev in h.events if ev[0] == "shoot"]
                            h.events = []
                    self.assertEqual(len(sent), 4)
                    for _, _name, speed, angle, _at in sent:                 # (speed: pixels a tick)
                        self.assertTrue(30 < -speed * math.sin(math.radians(angle)) * life < 65, (speed, angle))

    def test_the_werewolfs_dust_and_bursts(self):
        """The dust of his slide and the bursts of his landing are over before he goes on, see-through at the end, and his fading copies don't show them again."""
        wolf = ei.behaviours("ooe")["enemies"]["ooe:werewolf"]
        slide, land = (wolf["pictures"][str(wolf["anims"][n])] for n in ("slide", "land"))
        for of, first, last, most, lasts in ((slide, 12, 52, 7, 58), (land, 10, 47, 10, 61)):
            self.assertTrue(of["front"])
            self.assertIsNone(of["beside"][0][1])                # (nothing at first: when he starts to slide goes by the first two pictures)
            self.assertGreaterEqual(of["beside"][0][0], first)
            self.assertIsNone(of["beside"][-1][1])
            self.assertLessEqual(sum(ticks for ticks, _ in of["beside"][:-1]), last)
            seen = [t for t, (_, _, parts) in zip(range(lasts), ei.together([[1, None]] * lasts, of["beside"], lasts)) if parts]
            self.assertLess(seen[-1], last)                      # (a list that is shorter than its animation begins again: no bursts once more before he stands up)
            self.assertLessEqual(max(len(parts or ()) for _, parts in of["beside"]), most)
            self.assertLess(max(p["alpha"] for p in of["beside"][-2][1]), 12)
        order = list(wolf["pictures"])                           # (as the copies lie behind him he is seen as a part himself: he needs the bursts to both sides, they need none)
        at = {name: order.index(str(wolf["anims"][name])) for name in ("land", "land_r", "down", "down_r")}
        self.assertLess(max(at["down"], at["down_r"]), at["land"])
        self.assertLess(at["land"], at["land_r"])
        with open(os.path.join(ei.FOLDER, "ooe", "werewolf.lua"), encoding="utf-8") as f:
            self.assertIn('land = "down"', f.read())

    def test_numbers_count_the_steps_an_animation_had(self):
        """What lies beside an animation cuts its steps in more, and may take several rounds; a script's "first step of the run" and "a round of it" stay as long as they were."""
        data = {"anims": [{"number": 1, "name": None, "steps": [0, None, 1, None, None, 2, 0, None, 1, 2]}, {"number": 3, "name": "walk"}]}
        run = [[i, ticks] for i, ticks in enumerate((4, 5, 2, 3, 3, 7, 6, 3, 8, 7))]
        got = ei.uncut(data, {"anims": {"run": 1}}, [{"name": "run", "keys": run}, {"name": "walk", "keys": [[0, 6], [1, 6]]}])
        self.assertEqual([k[1] for k in got["run"]], [9, 8, 7])
        self.assertEqual(got["walk"], [[0, 6], [1, 6]])
        self.assertEqual(run[0], [0, 4])                         # (the animation itself stays cut)

    def test_the_butchers_blade_and_the_tin_mans_arm(self):
        """What goes with a stroke is there as long as the stroke, in front of him and see-through; Tin Man's glow grows in his first round, from the second on it is there all around."""
        from hodlib import enemyai, enemyrun
        book = ei.behaviours("ooe")["enemies"]
        for key in ("ooe:mad_butcher", "ooe:mad_snatcher"):
            strike = book[key]["pictures"]["5"]
            self.assertTrue(strike["front"])
            seen, t = {}, 0
            for ticks, parts in strike["beside"]:
                for p in parts or ():
                    if p["frame"] in (38, 39, 40, 41):          # (the sweep: down, then up)
                        seen.setdefault(p["frame"], []).extend(range(t, t + ticks))
                        self.assertLess(p["alpha"], 16)
                t += ticks
            self.assertEqual({k: (v[0], len(v)) for k, v in seen.items()}, {38: (8, 3), 39: (11, 3), 40: (26, 3), 41: (29, 3)})
            self.assertLessEqual(t, 38)                         # (no longer than the stroke itself: that decides when he runs on)
        tin = book["ooe:tin_man"]
        first, later = (tin["pictures"][str(tin["anims"][n])]["steps"] for n in ("wheel_on", "wheel"))
        bare = [[[ticks, [p for p in parts if "plain" not in p]] for ticks, parts in steps] for steps in (first, later)]
        self.assertEqual(bare[0], bare[1])
        self.assertEqual(tin["numbers"]["ARM"]["sum"], tin["numbers"]["SHOULDER"]["sum"])      # (the blade is 33 pixels from the shoulder, which is 33 over the floor: measured)
        glow = [[sum("plain" in p for p in parts) for _, parts in steps] for steps in (first, later)]
        self.assertEqual((glow[0], set(glow[1])), (sorted(glow[0]), {15}))
        self.assertLess(glow[0][0], 4)
        self.assertTrue(all("plain" in p for _, parts in later for p in parts[:15]))          # (in front of him)
        smoke = tin["pictures"][str(tin["anims"]["turn"])]      # (from his wheels as he turns: see-through, and almost gone when he rolls on)
        self.assertTrue(smoke["front"])
        self.assertTrue(all(p["alpha"] <= 16 for _, parts in smoke["beside"] for p in parts or ()))
        self.assertLess(max((p["alpha"] for p in smoke["beside"][-1][1] or ()), default=0), 4)
        self.assertLessEqual(sum(ticks for ticks, _ in smoke["beside"]), 46)      # (no longer than the turn itself)
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        numbers = {n: {"ROLL_SPEED": 0.1, "ARM_ROUND": 0.4, "SHOULDER": 33, "ARM": 33, "BADLY_HURT": 10, "STEAM_EACH": 1, "NEAR": 80}.get(n, 1) for n in tin["numbers"]}
        lua = "local function show(me, name) me:play(name) end\nlocal function way_on(me) return true end\n" + "".join("local %s = %s\n" % kv for kv in numbers.items())
        with open(os.path.join(ei.FOLDER, "ooe", "tin_man.lua"), encoding="utf-8") as f:
            lua += f.read().replace("me:sound(", "print(")
        names = ["roll", "turn", "open", "spikes", "wheel", "wheel_on", "gun"]

        class Host(enemyai.SimHost):
            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)

        for rate in (30, 60, 120):
            with enemyrun.Session(enemyrun.Script(lua, "enemy", names)) as s:
                h = Host(width=9000.0, x=4000.0, player_x=4060.0, anim_lengths={i: 24 for i in range(len(names))})
                h.rate, shown = rate, []
                for t in range(4 * rate):
                    h.player = (4060.0 if t < 2 * rate or t > 3 * rate else 4300.0, h.y)
                    self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                    shown += [names[e[1]] for e in h.events if e[0] == "anim" and (not shown or shown[-1] != names[e[1]])]
                    h.events = []
                self.assertEqual([n for n in shown if n != "turn"][-5:], ["wheel_on", "wheel", "roll", "wheel_on", "wheel"], (rate, shown))

    def test_the_nova_skeletons_light(self):
        """The triangle and its clouds lie behind it, the wisps and the ring before it, all see-through and gone before the beam ends; the bright spots run outwards in the beam, never past where they fade."""
        nova = ei.behaviours("ooe")["enemies"]["ooe:nova_skeleton"]
        gather, cast, beam = (nova["pictures"][n] for n in ("1", "102", "486580"))
        for of in (gather, cast):
            for ticks, parts in of["beside"]:
                for p in parts or ():
                    self.assertEqual((p.get("behind", False), p["alpha"] < 31), ((p["src"], p["frame"]) not in (("effect_one", 34), ("part1", 2)), True), p)
                    self.assertLessEqual(max(map(abs, p["m"])), 0x8000)
        self.assertEqual(sum(cast["ticks"]), 82)            # (as long as the beam of the script)
        self.assertIsNone(cast["beside"][-1][1])
        self.assertGreater(cast["beside"][-1][0], 30)       # (the light is gone, the beam still stands)
        t, last = 0, {}
        for ticks, parts, _ in beam["steps"]:
            self.assertEqual([(p["frame"], p.get("alpha", 31) < 31) for p in parts], [(1, True)] + [(0, False)] * (len(parts) - 1))      # (the spots solid, under the see-through beam)
            at = sorted((p["at"][0] for p in parts[1:]), reverse=True)
            self.assertTrue(all(-128 < x < 0 for x in at), at)
            self.assertEqual({b - a for a, b in zip(at, at[1:])} | {-32}, {-32})
            if at and last:
                self.assertEqual((last[0] - at[0]) % 32, 8 * (t - last[1]) % 32, t)          # (8 pixels a tick)
            last = (at[0], t) if at else {}
            t += ticks
        self.assertEqual(t, 64)                             # (one life of the beam)
        boxes = [box for _, _, box in beam["steps"]]        # (it hurts as far as it has come, and no longer when it thins away)
        self.assertEqual([b is not None for b in boxes], [True] * 48 + [False] * 16)
        long = [b[2] - b[0] for b in boxes[:48]]
        self.assertEqual((long[0], long[15:], long), (8, [120] * 33, sorted(long)))

    def test_two_rows_at_the_same_time(self):
        self.assertEqual(ei.together([[2, "a"], [3, "b"]], [[4, 1], [4, None]]), [[2, "a", 1], [2, "b", 1], [1, "b", None], [3, None, None]])
        round_ = ei.together([[2, "a"], [4, "b"]], [[4, 1], [4, 2]], 24)
        self.assertEqual(sum(k[0] for k in round_), 24)
        self.assertEqual([k for k in round_[:4]], [[2, "a", 1], [2, "b", 1], [2, "b", 2], [2, "a", 2]])

    def test_the_pieces_that_go_with_an_animation(self):
        """The octopus's head, the slit Miss Murder leans out of, the Gargoyle's pedestal, the Lizardmen's sweeps: the book as it stands. One piece for each step, or one with a
        beat of its own; none is hidden by the wrong order, none has a box, and nothing of the reader's changes."""
        book = {k: e for x in ("ooe",) for k, e in ei.behaviours(x)["enemies"].items()}
        head = book["ooe:dark_octopus"]["pictures"]
        for left, right in (("0", "1000"), ("1001", "1002")):          # (its head looks to one side always: the same picture, the other way round)
            self.assertEqual([dict(p, flip=True) for _, p in head[left]["beside"]], [p for _, p in head[right]["beside"]])
            self.assertEqual([head[left][k] for k in ("at",)] + [head[left].get("ticks")], [head[right]["at"], head[right].get("ticks")])
        sweep = book["ooe:lizardman"]["pictures"]["10"]
        self.assertTrue(sweep["front"])
        self.assertEqual({p["alpha"] for p in sweep["part"] if p}, {24})
        self.assertFalse(any(p.get("front") for p in book["ooe:lizardman_blade"]["pictures"].values()))
        stone = book["ooe:gargoyle"]
        self.assertEqual(stone["stands"][3], stone["pictures"]["0"]["at"][1])               # (it stands on the foot of its pedestal)
        self.assertIsNone(stone["pictures"]["1003"]["beside"][-1][1])                       # (all pieces are gone before its wings have beaten once)

    def test_the_devils_frost(self):
        """One box in each of its pictures, the first crescent in front; what follows it lies behind it, ever smaller and lower; and its pictures go on without a jump until the shot is over."""
        frost = ei.behaviours("ooe")["enemies"]["ooe:devil"]["pictures"]["2346440"]
        steps, (last, times) = frost["steps"], frost["again"]
        self.assertTrue(frost["once"] and all(len(s) == 2 for s in steps))       # (no step has a box of its own)
        self.assertGreaterEqual(sum(t for t, _ in steps) + times * sum(t for t, _ in steps[-last:]), 98)
        self.assertEqual(steps[-1 - last][1], steps[-1][1])                      # (so the first of the round follows its last one)
        for _, parts in steps:
            self.assertNotIn("at", parts[0])
            places = [(q["at"][0], q["at"][1], -q["size"][0]) for q in parts[1:]]
            self.assertTrue(places and places == sorted(places) and places[0][0] >= 0)

    def test_the_cave_trolls_tongue(self):
        """As it whirls its tongue hurts where it is seen, all along its curve, at every frame rate, on Hard as well: the script works out the same curve as the pictures.
        Also where another PC decides: there the state is older than the picture (late: ticks)."""
        from hodlib import enemyai, enemyimport_dragon as dragon, enemyrun
        entry = ei.behaviours("ooe")["enemies"]["ooe:cave_troll"]
        steps = dragon.steps("tongue", entry["pictures"]["910"])
        self.assertEqual((len(steps), {s[0] for s in steps}), (dragon.TONGUE, {1}))
        long = [sum(math.dist(a, b) for a, b in zip(ends, ends[1:])) for ends in map(dragon.tongue, range(dragon.TONGUE))]
        self.assertEqual((long[:17], long[16:]), (sorted(long[:17]), sorted(long[16:], reverse=True)))      # (it comes out and goes back)
        self.assertTrue(long[0] < 10 and 88 < long[16] < 92, long)
        for k, (_, parts, _box) in enumerate(steps):                 # (front part first: the tongue, its haze, then the body)
            seen = ["body" if q["frame"] == 19 else "haze" if "alpha" in q else "tongue" for q in parts]
            self.assertEqual((seen.count("tongue"), seen[-1], seen == sorted(seen, key=["tongue", "haze", "body"].index)), (len(dragon.tongue(k)) - 1, "body", True))
            self.assertEqual("haze" in seen, k > 0)
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        with open(os.path.join(ei.FOLDER, "ooe", "cave_troll.lua"), encoding="utf-8") as f:
            lua = f.read()
        curls = lua[lua.index("local ROOT"):lua.index("local function by_mode")]
        script = """local enemy = hod.enemy("enemy")
enemy.values = {spin = 0}
enemy.first = "a"
local THICK, LICKS_FOR, SPINS = 4, %r, 22.5 * 60
%s
enemy.states.a = {each_frame = function(me)
  if me:time_in_state() < LATE then return end
  me.spin = me.spin + SPINS * me:frame_time()
  curls(me)
  if me.spin / SPINS >= LICKS_FOR then return "b" end
end}
enemy.states.b = {each_frame = function(me) end}
""" % (dragon.TONGUE / 60, curls)

        class Boxes(enemyai.SimHost):                                # (the preview's room keeps only the last box of a frame)
            hitbox = property(lambda self: None, lambda self, box: self.boxes.append(box[1]) if box else None)
            boxes, dt = [], 0

            def ext(self, i, a):
                return self.dt if enemyai.EXT_NAMES.get(int(i)) == "frame_time" else super().ext(i, a)

        for rate, late in ((30, 0), (60, 0), (120, 0), (60, 9)):
            with enemyrun.Session(enemyrun.Script("local LATE = %r\n" % (late / 60 + 0.001) + script, "enemy", ["x"], [], [])) as s:
                h, frames = Boxes(width=1900.0, x=800.0, player_x=700.0, anim_lengths={0: 60}, flyer=True), 0
                boxes, h.dt = h.boxes, 1 / rate
                del boxes[:]
                for t in range(1, rate):
                    del boxes[:]
                    self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                    if not boxes:
                        continue
                    frames += 1
                    self.assertLessEqual(len(boxes), 8)              # (more the game doesn't take)
                    turn, near = math.radians(22.5 * 60 * frames / rate), []
                    for k in {max(0, min(dragon.TONGUE - 1, frames * 60 // rate + d)) for d in (-2, -1, 0, 1)}:
                        curve = [(-x * math.cos(turn) - y * math.sin(turn), -x * math.sin(turn) + y * math.cos(turn)) for x, y in dragon.tongue(k)]
                        near.append((sum(any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in boxes) for x, y in curve) / len(curve),
                                     max(min(math.hypot((b[0] + b[2]) / 2 - x, (b[1] + b[3]) / 2 - y) for x, y in curve) for b in boxes)))
                    self.assertTrue(any(in_ == 1 and off < 6 for in_, off in near), (rate, t, near))
                    self.assertLess(max(max(b[2] - b[0], b[3] - b[1]) for b in boxes), 21)
            self.assertAlmostEqual(frames, dragon.TONGUE * rate / 60, delta=2)

    def test_the_curse_divas_flames_light_up_harmless(self):
        """As long as they hang where they light up they hurt nobody, on both sides of her."""
        entry = ei.behaviours("ooe")["enemies"]["ooe:curse_diva"]
        self.assertEqual({n: f["harmless"] for n, f in entry["flies"].items()}, {n: entry["numbers"]["FLAME_AFTER"] for n in ("shot2832a0", "shot2832a0_back")})
        self.assertIn("shot2832a0_back", entry["shots"])
        self.assertEqual({n: f["gravity"]["sum"] for n, f in entry["flies"].items()}, dict.fromkeys(entry["flies"], [0.0313]))      # (a shot in "flies" has only the gravity said there: they rise and fall)

    def _boxes(self, key, stubs, numbers, steps, player=(700.0, None)):
        """[(state's boxes, the host)] of each step of a script of the book, run alone. numbers: those that matter, the rest 1."""
        from hodlib import enemyai, enemyrun
        entry = ei.behaviours("ooe")["enemies"][key]
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        with open(os.path.join(ei.FOLDER, "ooe", entry["script"][0]), encoding="utf-8") as f:
            lua = stubs + "".join("local %s = %r\n" % (n, numbers.get(n, 1)) for n in entry["numbers"]) + f.read()

        class Boxes(enemyai.SimHost):                                # (the preview's room keeps only the last box of a frame)
            hitbox = property(lambda self: None, lambda self, box: self.boxes.append(tuple(box[1])) if box else None)
            boxes, dt = [], 0

            def ext(self, i, a):
                return self.dt if enemyai.EXT_NAMES.get(int(i)) == "frame_time" else super().ext(i, a)

        sounds = sorted(set(re.findall(r'"(S[A-Z]{2}_[A-Z0-9_]+)"', lua)))
        shots = [ei.shot_name(n) for n in entry["shots"]]
        for rate in (30, 60, 120):
            with enemyrun.Session(enemyrun.Script(lua, "enemy", list(entry["anims"]) + list(entry.get("made", {})), sounds, shots)) as s:
                h = Boxes(width=1900.0, x=800.0, player_x=player[0], anim_lengths={i: 60 for i in range(20)}, flyer=False)
                h.dt, had = 1 / rate, False
                for t in range(int(steps * rate)):
                    del h.boxes[:]
                    self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                    h.physics()
                    self.assertTrue(h.boxes or had or not t, t)      # (a state's first frame only enters it: one without boxes, never two)
                    had = bool(h.boxes)
                    if had:
                        yield t / rate, list(h.boxes), h
                    h.events = []

    def test_where_the_lorelai_hurts(self):
        """The front of the great fish and its low tail, never the empty water over the tail; while she sits, and the fish isn't to be seen, only she."""
        self.assertIs(ei.behaviours("ooe")["enemies"]["ooe:lorelai"]["touch"], False)      # (its body can be hit as before, but doesn't hurt by itself)
        seen = set()
        for t, boxes, h in self._boxes("ooe:lorelai", "local function show(me, name) me:play(name) end\n", {"WAKES": 40, "SLOWS": 0.9, "WAKE_FOR": 0.5}, 4, (770.0, None)):
            seen.add(tuple(boxes))
            self.assertEqual(boxes, [(8, -44, 36, 12)] if t < 0.4 else boxes)
        self.assertEqual(seen, {((8, -44, 36, 12),), ((-20, -44, 36, 12), (-50, -22, -18, 2))})

    def test_where_the_decarabia_hurts(self):
        """Its middle and the ends of its five arms, turning as its picture does, both ways round."""
        self.assertIs(ei.behaviours("ooe")["enemies"]["ooe:decarabia"]["touch"], False)
        for x in (700.0, 900.0):
            turned = set()
            for t, boxes, h in self._boxes("ooe:decarabia", "local function show(me, name) me:play(name) end\nlocal function turned(me, d) me:rotate(-d) end\n",
                                           {"TIPS": 200, "ARM": 36, "RESTS": 0.2, "RESTS_HARD": 0.2, "LOST": 600}, 4, (x, None)):
                self.assertEqual((len(boxes), boxes[0]), (6, (-20, -20, 20, 20)))
                way, side = -h.pic.get("rotate", 0), h.face_dir      # (clockwise on the screen; the boxes count ahead)
                turned.add(round(way))
                ends = [(side * 36 * math.sin(math.radians(way + 72 * k)), -36 * math.cos(math.radians(way + 72 * k))) for k in range(5)]
                for l, top, r, b in boxes[1:]:
                    self.assertEqual((round(r - l), round(b - top)), (14, 14))
                    self.assertLess(min(math.hypot((l + r) / 2 - u, (top + b) / 2 - v) for u, v in ends), 2.5, (t, way))
            self.assertGreater(len(turned), 10)
        with open(os.path.join(ei.FOLDER, "ooe", "decarabia.lua"), encoding="utf-8") as f:
            self.assertNotIn("time_in_state", f.read())              # (it goes by times of its own: where another PC decides, a state is older than what is seen of it, and who is through too soon waits for that PC's word and hurts nobody meanwhile)

    def test_every_box_of_a_shots_picture(self):
        """Where the book asks for it a shot's pictures get all their boxes; every other enemy's data stay the very same."""
        from hodlib import enemy_watch as ew
        hit = [{"x": -5, "y": -4, "w": 3, "h": 2, "hits": h} for h in (True, False, True)]
        self.assertEqual((ew.more_hits(hit), ew.more_hits(hit[:2]), ew.more_hits(None)), ([[-5, -4, -2, -2]], [], []))
        data = {"name": "X", "shots": [{"name": "wind", "anim": 3}], "frames": [{"body": [0, 0, 1, 1], "attack": None}, {"body": None, "attack": None}],
                "anims": [{"number": 1, "keys": [[0, 5]]}, {"number": 3, "keys": [[0, 2], [1, 1], [0, 4]]}], "more_boxes": {3: [[[5, 5, 6, 6]], [], []]}}
        self.assertIs(ei.every_box(data, {}), data)
        got = ei.every_box(data, {"every_box": ["wind"]})
        self.assertEqual((got["frames"][:2], got["frames"][2]), (data["frames"], dict(data["frames"][0], more=[[5, 5, 6, 6]])))
        self.assertEqual([a["keys"] for a in got["anims"]], [[[0, 5]], [[2, 2], [1, 1], [0, 4]]])
        self.assertEqual((len(data["frames"]), data["anims"][1]["keys"][0]), (2, [0, 2]))
        self.assertEqual(ei.every_box(json.loads(json.dumps(data)), {"every_box": ["wind"]})["frames"], got["frames"])           # (as a player's PC keeps a reading: enemy_store)
        for bad in ({"every_box": ["rain"]}, {"every_box": ["wind"]}):
            with self.assertRaises(ei.ImportProblem):
                ei.every_box(dict(data, more_boxes={}), bad)
        self.assertEqual({k for game in ("ooe", "cotm") for k, e in ei.behaviours(game)["enemies"].items() if "every_box" in e}, {"ooe:lorelai", "cotm:wind_armor"})

    def test_the_cave_trolls_straight_licks(self):
        """Its two straight tongues hurt as far as their pictures show them and as long, on Normal and on Hard; also where another PC decides, where the state is older than
        the picture (late: ticks the word took)."""
        from hodlib import enemyai, enemyrun
        entry = ei.behaviours("ooe")["enemies"]["ooe:cave_troll"]
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        with open(os.path.join(ei.FOLDER, "ooe", "cave_troll.lua"), encoding="utf-8") as f:
            lua = f.read()
        lasts = sum(t for t, *_ in entry["pictures"]["908"]["steps"])
        lua = "local function show(me, name) end\nlocal function turned(me, d) end\n" + "".join(
            "local %s = %r\n" % (n, lasts / 60 if n in ("LICKS_FOR", "HANGS_FOR") else entry["numbers"][n]["sum"][0] if n in ("SHORT", "LONG", "THICK") else 1) for n in entry["numbers"]) + lua

        class Boxes(enemyai.SimHost):                                # (the preview's room keeps only the last box of a frame)
            hitbox = property(lambda self: None, lambda self, box: self.boxes.append(box[1]) if box else None)
            boxes, dt, hard = [], 0, False

            def ext(self, i, a):
                name = enemyai.EXT_NAMES.get(int(i))
                return self.dt if name == "frame_time" else float(self.hard) if name == "hard_mode" else super().ext(i, a)

        for state, normal, hard in (("licks", "908", "911"), ("spring_lick", "909", "912")):
            for picture, is_hard in ((normal, False), (hard, True)):
                shown = [-min(q["at"][0] for q in parts if q["frame"] == 35) for t, parts, *_ in entry["pictures"][picture]["steps"] for _ in range(t)]
                for rate, late in ((30, 0), (60, 0), (120, 0), (60, 9)):
                    # (late: its beginning is as ever, then the state's clock runs ahead)
                    led = """
enemy.first = "led"
enemy.values.down = 0
local clock = 0
enemy.states.led = {on_enter = function(me) enemy.states.%s.on_enter(me) end, each_frame = function(me)
  clock = clock + me:frame_time()
  local ahead = setmetatable({time_in_state = function() return clock + %r end}, {__index = function(_, k)
    local v = me[k]
    return type(v) == "function" and function(_, ...) return v(me, ...) end or v
  end, __newindex = function(_, k, v) me[k] = v end})
  if enemy.states.%s.each_frame(ahead) then return "over" end
end}
enemy.states.over = {each_frame = function(me) end}
""" % (state, late / 60, state)
                    with enemyrun.Session(enemyrun.Script(lua + led, "enemy", list(entry["anims"]), entry["sounds"], entry["shots"])) as s:
                        h, frames = Boxes(width=1900.0, x=800.0, player_x=700.0, anim_lengths={i: 60 for i in range(len(entry["anims"]))}, flyer=True), 0
                        h.dt, h.hard = 1 / rate, is_hard
                        boxes = h.boxes
                        for t in range(rate):
                            del boxes[:]
                            self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                            if not boxes:
                                continue
                            frames += 1
                            reach = max(max(abs(b[0]), abs(b[2])) for b in boxes)
                            near = [shown[max(0, min(lasts - 1, frames * 60 // rate + d))] for d in (-3, -2, -1, 0, 1)] + [0] * (not 2 * rate < frames * 60 < (lasts - 1) * rate)      # (it is in as it begins and ends)
                            self.assertTrue(min(near) - 6 <= reach <= max(near) + 12, (state, is_hard, rate, late, frames, reach, near))
                    self.assertAlmostEqual(frames, lasts * rate / 60, delta=2)

    def test_saint_elmo_and_his_tail_along_his_flight(self):
        """His body points the way he flies, up and down to your height too, and comes round to it no faster than 360 degrees a second; each piece of his tail lies where
        he was, whatever the frame rate, also when the game puts him elsewhere (online)."""
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        entry = ei.behaviours("ooe")["enemies"]["ooe:saint_elmo"]
        numbers = {"DRIFT_SPEED": 22.5, "SWELLS": 90, "SWELL_LAP": 2.1333, "SWAY_LAP": 1.4222, "SWAYS": 84.375, "NEAR_X": 96, "NEAR_Y": 80, "AIM_FOR": 1, "AIM_SLOWS": 0.98, "AIM_TURNS": 42.188,
                   "BODY": 40, "RUSH_SPEED": 180, "RUSH_FASTER": 112.5, "FAR_PAST": 200, "BACK_SPEED": 150}
        self.assertEqual(set(numbers), set(entry["numbers"]))
        lua = "local function show(me, name) end\nlocal function turned(me, d) me:rotate(-d) end\n" + "".join("local %s = %s\n" % kv for kv in numbers.items())
        with open(os.path.join(ei.FOLDER, "ooe", "saint_elmo.lua"), encoding="utf-8") as f:
            lua += f.read()
        bands = {p["name"]: p for p in entry["pictures"].values()}
        names = ["burn", "aim"] + ["%s_%d" % (n, i + 1) for n, p in bands.items() for i in range(p["band"])]
        count = entry["parts"]["tail"]["count"]
        self.assertEqual({p["band"] for p in bands.values()}, {count})
        self.assertLessEqual(len(names), 63)                    # (64 is the most an enemy has; one is how it dies)
        self.assertEqual((entry["parts"]["tail"]["hurts"], entry["parts"]["tail"]["hittable"]), (False, False))
        rows = [{"name": "tail", "count": count, "anim": 2, "hp": 1, "hurts": False, "hittable": False}]

        class Host(enemyai.SimHost):
            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)

        for side in (-1, 1):
            for rate in (30, 60, 120):
                with enemyrun.Session(enemyrun.Script(lua, "enemy", names, parts=rows)) as s:
                    h = Host(width=9000.0, x=4000.0, player_x=4000.0 + 150 * side, anim_lengths={i: 60 for i in range(len(names))}, flyer=True)
                    h.rate, h.part_rows, h.player = rate, rows, (4000.0 + 150 * side, 90.0)
                    been, shown, tilts, states, solid, long = [], {}, [], [], {}, 0
                    for t in range(12 * rate):
                        if t == 2 * rate:                       # (another PC's word: he is a little elsewhere, and so is all of his tail)
                            h.x, h.y, been = h.x + 9, h.y - 5, [(x + 9, y - 5) for x, y in been]
                            for p in h._parts:                  # (and the word is from before his tail was there)
                                p["shown"] = False
                        been.append((h.x, h.y))
                        self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                        states.append(s.state)
                        vx, vy = h.vel
                        tilt, want = -h.pic["rotate"], math.degrees(math.atan2(vy, vx)) + (0 if h.face_dir > 0 else 180)      # (a picture that looks to the left is not turned round, only tilted)
                        tilts.append((tilt, (want + 180) % 360 - 180, h.face_dir))
                        shown.update((e[1], names[e[2]]) for e in h.events if e[0] == "part_anim")
                        h.events = []

                        def was(ago):                           # (how many frames ago)
                            at = max(0.0, len(been) - 1 - ago)
                            a, b = been[int(at)], been[min(int(at) + 1, len(been) - 1)]
                            return [p + (q - p) * (at - int(at)) for p, q in zip(a, b)]
                        for n in range(count):                  # (piece n from his body; the last part is the one at it)
                            p, one = h.part_state()[count - 1 - n], 88 / 60 / count * rate
                            a, b = was(n * one), was((n + 1) * one)
                            self.assertTrue(p["shown"])
                            self.assertLess(math.dist((h.x + p["x"], h.y + p["y"]), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)), 2, (side, rate, t, n))
                            if math.dist(a, b) < 1:
                                continue
                            name = shown[count - 1 - n]
                            self.assertEqual(int(name.rsplit("_", 1)[1]), n + 1)
                            if abs(b[0] - a[0]) > 2:            # (its upper edge is the upper one: never turned further than upright)
                                self.assertEqual(name.rsplit("_", 1)[0] in [k for k, v in bands.items() if v.get("mirrored")], b[0] < a[0], (side, rate, t, n))
                            self.assertLessEqual(abs((p["turn"] + 180) % 360 - 180), 90.01)
                            solid.setdefault(n, []).append(p["opacity"])
                            if math.dist(a, b) > 3:             # (it lies along his way there, in pictures long enough)
                                along = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) + (180 if "_r_" in name else 0)
                                self.assertLess(abs((p["turn"] - along + 180) % 360 - 180), 15, (side, rate, t, n))
                                self.assertLess(math.dist(a, b), bands[name.rsplit("_", 1)[0]]["long"] / count + 2, (side, rate, t, n))
                            long = max(long, math.dist(a, b))
                            self.assertLess(math.dist(a, b), max(v["long"] for v in bands.values()) / count + 2)       # (no gap between two pieces)
                        h.x, h.y = h.x + vx * 60 / rate, h.y + vy * 60 / rate
                    turns = [i for i in range(1, len(tilts)) if tilts[i][2] != tilts[i - 1][2]]
                    self.assertTrue(turns and {"drift", "aim", "rush"} <= set(states))
                    jumps = turns + [i for i in range(1, len(tilts)) if abs((tilts[i][1] - tilts[i - 1][1] + 180) % 360 - 180) > 360 / rate]      # (he is at your height: level at once)
                    for i in range(1, len(tilts)):
                        (was_at, _, _), (tilt, want, _) = tilts[i - 1], tilts[i]
                        if i not in turns and states[i] == states[i - 1]:
                            self.assertLess(abs((tilt - was_at + 180) % 360 - 180), 360 / rate + 0.1, (side, rate, i))
                        if all(i - k > rate * 0.6 for k in jumps if k <= i) and i > 2:
                            self.assertLess(abs((tilt - want + 180) % 360 - 180), 8, (side, rate, i, states[i]))
                    self.assertGreater(max(abs(v[1]) for v in tilts), 15)
                    self.assertGreater(long, 12)                # (he did rush)
                    most = [max(solid[n]) for n in range(count)]                               # (weaker and weaker, from almost as solid as he is)
                    self.assertTrue(80 < most[0] <= 100 and 5 < most[-1] < 20 and all(p > q for p, q in zip(most, most[1:])), most)

    def test_a_halo_goes_behind_every_picture(self):
        entry = {"looks_right": [0], "halo": {"frames": [22, 23, 24], "every": 4, "at": [3, -13], "alpha": 14, "grows": 0.07, "turns": 1.4, "thins": 1, "shrinks": 0.05, "holds": {"2": 24}, "in": {"0": "stays", "2": "stays", "7": "goes", "8": "comes"}}}
        box = [-18, -28, 17, 30]
        data = {"name": "x", "frames": [{"rom": {"src": "body", "frame": i}, "palette": 0, "pivot": [0, 0], "body": box, "attack": None} for i in range(4)],
                "anims": [{"number": 0, "keys": [[0, 22], [1, 22]], "loop": True}, {"number": 2, "keys": [[2, 1]], "loop": False}, {"number": 7, "keys": [[3, 16]], "loop": False}, {"number": 8, "keys": [[3, 16]], "loop": False}],
                "death": {"keys": [[[{"src": "body", "frame": 9}], 30]], "sources": {}}, "sounds": [{"name": "a", "at": [[0, 1], [7, 0], [None, 3]]}]}
        frames = list(data["frames"])

        def add(parts, body, attack):
            frames.append({"parts": parts, "body": body})
            return len(frames) - 1
        ei.with_halo(data, entry["halo"], lambda p, **more: dict(p, **more), add, lambda f: [f["rom"]])
        ticks = {a["number"]: [f for f, n in a["keys"] for _ in range(n)] for a in data["anims"]}
        at = data["sounds"][0]["at"]                          # (a sound comes at the same moment as before)
        self.assertEqual((sum(n for _, n in data["anims"][0]["keys"][:at[0][1]]), at[1:]), (22, [[7, 0], [None, 3]]))
        self.assertEqual({n: len(v) for n, v in ticks.items()}, {0: 132, 2: 24, 7: 16, 8: 16})
        for t, f in enumerate(ticks[0]):                       # (its body as before, over and over; its halo in turn)
            self.assertEqual((frames[f]["parts"][0]["frame"], frames[f]["parts"][1]["frame"], frames[f]["body"]), (t // 22 % 2, 22 + t // 4 % 3, box))
        for number, order in ((7, 1), (8, -1)):
            shown = [frames[f] for f in ticks[number][::order]]
            self.assertEqual([f["parts"][1]["alpha"] if "parts" in f else 0 for f in shown], list(range(14, 0, -1)) + [0, 0])
            sizes = [math.hypot(*f["parts"][1]["m"][::2]) / 4096 for f in shown[1:14]]
            self.assertTrue(all(abs(v - 1 - 0.07 * (i + 1)) < 0.001 for i, v in enumerate(sizes)))
        dying = [parts for parts, n in data["death"]["keys"] for _ in range(n)]
        self.assertEqual([len(p) for p in dying], [2] * 20 + [1] * 10)
        self.assertEqual(data["anims"][0]["loop"], True)

    def test_a_body_its_game_draws_see_through(self):
        """Only the animations named are weaker; boxes, times and the death don't change. Saint Elmo's two are."""
        data = dict(self.data(), death={"keys": [[[{"src": "body", "frame": 1}], 4]]})
        first = data["anims"][0]["number"]
        with mock.patch("hodlib.scratch.ownrom.open_sources", lambda *a: {}), mock.patch("hodlib.scratch.ownrom.draw", lambda *a: (None, [10, 40])):
            got = ei.pictured(data, {"see_through": {str(first): 20}}, mock.Mock(files=None))
        for was, now in zip(data["anims"], got["anims"]):
            self.assertEqual([k[1] for k in was["keys"]], [k[1] for k in now["keys"]])
            for (a, _), (b, _) in zip(was["keys"], now["keys"]):
                a, b = data["frames"][a], got["frames"][b]
                self.assertEqual((a["body"], a["attack"]), (b["body"], b["attack"]))
                if was["number"] == first:
                    self.assertEqual({p["alpha"] for p in b["rom"]["parts"]}, {20})
                else:
                    self.assertEqual(a, b)
        self.assertEqual(got["death"], data["death"])
        elmo = ei.behaviours("ooe")["enemies"]["ooe:saint_elmo"]
        self.assertEqual(set(elmo["see_through"]), {str(elmo["anims"][n]) for n in ("burn", "aim")})

    def test_the_black_fomors_flash_is_over_before_he_lowers_his_arms(self):
        """It begins with the sending, lies in front of him, and nothing of it is in the picture that is held: that one may stay for long."""
        entry = ei.behaviours("ooe")["enemies"]["ooe:black_fomor"]
        of = entry["pictures"][str(entry["anims"]["send"])]
        self.assertEqual((of["of_number"], of["front"]), (entry["anims"]["send"], True))
        self.assertIsNotNone(of["beside"][0][1])
        self.assertIsNone(of["beside"][-1][1])
        lasts = sum(of["ticks"])
        self.assertEqual(sum(n for n, _ in of["beside"]), lasts)
        self.assertEqual(lasts, entry["sign"]["in"][str(entry["anims"]["send"])][1])                 # (as long as with the sign alone: no picture is held longer or shorter)
        self.assertGreaterEqual(lasts, entry["halo"]["holds"][str(entry["anims"]["send"])])
        self.assertTrue(all(q["flip"] for _, q in of["beside"] if q))                                # (his pictures are turned round, so it is too)

    def test_nominons_feelers_hang_down_while_it_chews(self):
        """Behind the head on every tick, picture after picture, at a beat of their own; the chewing itself stays as it was."""
        of = ei.behaviours("ooe")["enemies"]["ooe:nominon"]["pictures"]["8"]
        self.assertEqual((of["of_number"], of.get("front", False)), (8, False))
        self.assertTrue(all(q for _, q in of["beside"]))
        frames = [q["frame"] for _, q in of["beside"]]
        self.assertEqual(frames, list(range(frames[0], frames[0] + len(frames))))
        data = self.data()
        old = next(a for a in data["anims"] if a["loop"])
        with mock.patch("hodlib.scratch.ownrom.open_sources", lambda *a: {}), mock.patch("hodlib.scratch.ownrom.draw", lambda *a: (None, [10, 40])):
            got = ei.pictured(data, {"pictures": {str(old["number"]): dict(of, of_number=old["number"])}}, mock.Mock(files=None))
        new = next(a for a in got["anims"] if a["number"] == old["number"])
        was, now = ([d["frames"][f] for f, n in a["keys"] for _ in range(n)] for d, a in ((data, old), (got, new)))
        beat = [q["frame"] for n, q in of["beside"] for _ in range(n)]
        self.assertEqual((len(now) % len(was), len(now) % len(beat)), (0, 0))
        for t, f in enumerate(now):
            self.assertEqual((f["body"], f["attack"]), (was[t % len(was)]["body"], was[t % len(was)]["attack"]))
            self.assertEqual(f["rom"]["parts"][-1]["frame"], beat[t % len(beat)])

    def test_the_fan_behind_the_blades_sword(self):
        """Flat see-through pieces, as long as his sword is in the air, one set for each picture of his death; what is weaker lies further back. Nobody else's death has any."""
        rows = ei.behaviours("ooe")["enemies"]["ooe:lizardman_blade"]["dies_with"]
        self.assertEqual({n for n, _ in rows}, {3})                    # (so no picture of his death is cut in two)
        self.assertEqual(sum(n for n, _ in rows), 111)
        for _, parts in rows:
            self.assertTrue(1 <= len(parts) <= 6)
            self.assertEqual([p["alpha"] for p in parts], sorted((p["alpha"] for p in parts), reverse=True))
            for p in parts:
                self.assertTrue(1 <= p["alpha"] <= 12 and 3 <= len(p["plain"]["corners"]) <= 8, p)
        self.assertNotIn("dies_with", ei.behaviours("ooe")["enemies"]["ooe:lizardman"])

    def test_what_is_seen_behind_a_death(self):
        """One part a step, several, or none; anything else is refused in words."""
        from hodlib.scratch import ownrom
        data = {"name": "x", "rom": {"table": "ooe", "enemy": "x"}, "frames": [], "anims": [{"number": 99, "keys": []}], "death": {"keys": [[[{"src": "body", "frame": 1}], 9]], "sources": {}}}

        def dies(rows):
            with mock.patch.object(ownrom, "table", lambda name: {}), mock.patch.object(ownrom, "open_sources", lambda *a: {}), mock.patch.object(ei, "rom_block", lambda *a: {}):
                return ei.pictured(data, {"pictures": {}, "see_through": {"99": 20}, "dies_with": rows}, mock.Mock(files=None))["death"]["keys"]
        got = dies([[3, {"frame": 5}], [3, [{"frame": 6}, {"frame": 7}]], [3, None]])
        self.assertEqual([([p["frame"] for p in parts], n) for parts, n in got], [([1, 5], 3), ([1, 6, 7], 3), ([1], 3)])
        for wrong in (5, "5", [5], [{"frame": 5}, None]):
            with self.assertRaisesRegex(ei.ImportProblem, 'x: step 1 of "dies_with"'):
                dies([[3, {"frame": 5}], [3, wrong]])

    def test_arms_curl_up_behind_a_death(self):
        """Joint on joint from its body, the same on both sides, shorter and shorter, and gone after a second; the death itself stays as it was."""
        import numpy as np
        from hodlib.scratch import ownedit, ownrom
        arms = dict(ei.behaviours("ooe")["enemies"]["ooe:nominon"]["dying_arms"], **{"from": [-6, 6, 2]})
        old = [[[{"src": "body", "frame": n}], 7] for n in range(12)]
        data = {"death": {"keys": [[list(p), n] for p, n in old], "sources": {}}}
        ei.with_dying_arms(data, arms, lambda p, **more: dict({"src": "body", "flip": [False, False], "turn": 0}, **p, **more), [(16, 40, 8, 20)] * 5)
        ticks = [parts for parts, n in data["death"]["keys"] for _ in range(n)]
        self.assertEqual([p[0]["frame"] for p in ticks], [n for n in range(12) for _ in range(7)])
        self.assertEqual([len(p) for p in ticks], [21] * 60 + [1] * 24)

        def middle(p):                                         # (where the middle of that slice comes to lie)
            a, b, c, d = [v / 4096 for v in p["m"]]
            y = (min(p["rows"][0] + 1 if p["rows"][0] else 0, 36) + 2) - 20
            return p["at"][0] + b * y, p["at"][1] + d * y      # (its middle column is its point's)
        reach = []
        for t in range(0, 60, 4):
            laid = ticks[t][:0:-1]
            left, right = laid[:10], laid[10:]
            for p, q in zip(left, right):
                self.assertLessEqual(math.dist(middle(p), (-middle(q)[0], middle(q)[1])), 1.5, t)
            for p, q in zip(left, left[1:]):
                self.assertLess(math.dist(middle(p), middle(q)), 4 - t // 15 + 1.5, t)
            reach.append(max(math.dist(middle(p), (-6, 2)) for p in left))
        self.assertTrue(37 < reach[0] < 39 and reach[-1] < 5, reach)
        ownedit._parts(ticks[8][1:], {"body": {}}, "x")
        with self.assertRaises(ownedit.OwnEditError):
            ownedit._parts([dict(ticks[8][1], rows=[4, 4])], {"body": {}}, "x")
        # (only those rows are drawn, where they were)
        img = np.zeros((40, 16, 4), np.uint8)
        img[:, :, 0], img[..., 3] = np.arange(40)[:, None], 255
        draw, ownrom.draw = ownrom.draw, lambda srcs, ref, palette: (img, (8, 20))
        try:
            whole = {"src": "body", "frame": 0, "palette": 0, "at": [3, 5], "flip": [False, False], "turn": 0}
            (got, x, y), = ownrom.draw_parts({}, {"parts": [dict(whole, rows=[8, 14])]})
            self.assertEqual((got.shape, x, y, got[0, 0, 0], got[-1, 0, 0]), ((6, 16, 4), -5, -7, 8, 13))
            with self.assertRaises(ownrom.RomError):
                ownrom.draw_parts({}, {"parts": [dict(whole, rows=[40, 44])]})
        finally:
            ownrom.draw = draw

    def test_smoke_and_tail_hurt_nobody_and_fit_their_limits(self):
        """Pieces that are shots of ours: harmless longer than they live, and so many allowed that no fire and no ball of light is left out for them."""
        book = ei.behaviours("ooe")["enemies"]
        p, w = book["ooe:polkir"], book["ooe:white_fomor"]
        for n in ("smoke_1", "smoke_2"):
            of = p["drawn"][n]
            self.assertEqual(of["attack"]["sum"], [0])
            self.assertEqual(sum(k[0] for k in p["pictures"][str(of["of"])]["steps"]), of["shown"]["sum"][0])      # (a shot shows its pictures over and over)
            self.assertGreater(p["flies"][n]["harmless"]["sum"][0], of["shown"]["sum"][0])
        self.assertGreaterEqual(p["limits"]["shots_a_second"], 3 * 13 + 1)
        for side in ("right", "left"):
            for n in range(1, 6):
                tail = w["flies"]["tail_%d_%s" % (n, side)]
                self.assertEqual(tail["chase"], w["flies"]["spell_" + side]["chase"])                               # (the same way as the ball)
                self.assertGreater(tail["harmless"]["sum"][0], w["known"]["spell_" + side]["life"] + 15)
                self.assertEqual((w["drawn"]["tail_%d_%s" % (n, side)]["shown"]["sum"], w["drawn"]["tail_%d_%s" % (n, side)]["attack"]["sum"]), ([w["known"]["spell_" + side]["life"]], [0]))
        self.assertGreaterEqual(w["limits"]["shots_a_frame"], 6)

    def test_nominon_and_polkir_have_two_arms(self):
        """Their arms hang on them in every frame of every state, joint on joint, the same on both sides, whatever the frame rate; they hurt nobody."""
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        numbers = {"ABOVE": 50, "RING_X": 70, "RING_Y": 30, "RING_LAP": 9, "PULL": 200, "SLOWEST": 28, "PULSE": 33, "PULSE_LAP": 1.2, "FIRST": 7, "BLINKS": 0.001, "BLINK_FOR": 0.7, "TURN_FOR": 0.4,
                   "BITES_AT": 400, "BITES_AT_HARD": 400, "BITES": 2, "BITES_HARD": 2, "SLOWS": 0.93, "STILL": 5, "OPEN_LEAST": 0.3, "WINDS_UP": 0.3, "HEAD": 26, "JUMP_FOR": 0.8, "JUMP_UP": 30, "CATCHES": 18,
                   "SEIZE_FOR": 0.15, "HOLDS_FOR": 0.5, "CHEW_X": 14, "CHEW_Y": 7, "CHEW_LAP": 4, "CHEW_FOR": 2, "LETS_GO": 22, "LEAVES_EACH": 1.2, "CHEWS_EACH": 0.3,
                   "HOP": 30, "HOP_FOR": 0.7, "AIMS": 38, "SEES": 400, "FIRES": 50, "OPENS_FOR": 1, "AIM_FOR": 0.8, "GATHERS_FOR": 0.9, "RAYS": 9, "RAY_EACH": 0.04, "SWINGS": 60, "RAY_FOR": 0.25, "LANDS": 0.6, "SMOKE_AFTER": 0.2,
                   "BURNS_FOR": 0.3, "RESTS": 0.5}

        class Host(enemyai.SimHost):
            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)

        for key, all_states in (("ooe:nominon", {"circle", "open", "jump", "chew"}), ("ooe:polkir", {"hop", "wind_up", "burn"})):
            entry = ei.behaviours("ooe")["enemies"][key]
            self.assertLessEqual(set(entry["numbers"]), set(numbers))
            lua = "local FLIES, SOUNDS = true, {}\n" + "".join("local %s = %s\n" % (n, numbers[n]) for n in entry["numbers"]) + ei.script_text("ooe", entry)
            names = [n for n in entry["anims"] if n != "arm_2"] + ["%s_%d" % (p["name"], n) for p in entry["pictures"].values() if "band" in p for n in range(p["slices"][0], p["slices"][1] + 1)]
            self.assertLessEqual(len(names) + len(entry["shots"]) + 2, 64)
            arm = entry["parts"]["arm"]
            self.assertEqual((arm["count"], arm["hurts"], arm["hittable"]), (18, False, False))
            rows = [{"name": "arm", "count": 18, "anim": names.index("arm_2"), "hp": 1, "hurts": False, "hittable": False}]
            for rate in (30, 60, 120):
                with enemyrun.Session(enemyrun.Script(lua, "enemy", names, entry.get("sounds", []), [ei.shot_name(n) for n in entry["shots"]], parts=rows, limits=entry.get("limits"))) as s:
                    h = Host(width=9000.0, x=4000.0, player_x=3930.0, anim_lengths={i: 60 for i in range(len(names))}, flyer=True)
                    h.rate, h.part_rows, h.y, h.player = rate, rows, -100.0, (3930.0, -20.0)
                    states, laid, shown, hands, most, before, since = set(), False, {}, set(), 0, None, 0
                    for t in range(30 * rate):
                        if t == 25 * rate:                      # (you are far away: it hangs still, its arms go on)
                            h.player = (900.0, -20.0)
                        self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                        shown.update((e[1], names[e[2]]) for e in h.events if e[0] == "part_anim")
                        h.events = []
                        h.x, h.y = h.x + h.vel[0] * 60 / rate, h.y + h.vel[1] * 60 / rate
                        ps = [dict(p) for p in h.part_state()]
                        if not laid and not ps[0]["shown"]:
                            self.assertLess(t, 4)
                            continue
                        laid = True
                        states.add(s.state)
                        self.assertTrue(all(p["shown"] for p in ps))
                        x, y = 6, 6                             # (where its first joint ends, which its body hides)
                        for n in range(2, 11):
                            left, right = ps[n - 2], ps[n + 7]
                            self.assertAlmostEqual(left["x"], -right["x"], places=2)
                            self.assertAlmostEqual(left["y"], right["y"], places=2)
                            self.assertAlmostEqual((left["turn"] + right["turn"] + 180) % 360 - 180, 0, places=2)
                            turn = math.radians(right["turn"])
                            self.assertLess(math.dist((right["x"] - 2 * math.cos(turn), right["y"] - 2 * math.sin(turn)), (x, y)), 0.05, (key, rate, t, n))
                            x, y = right["x"] + 2 * math.cos(turn), right["y"] + 2 * math.sin(turn)
                            stem, side = ("arm", "arm") if n < 8 else (shown[n + 7][:5], shown[n + 7][:5])
                            self.assertEqual((shown[n - 2], shown[n + 7]), ("%s_l_%d" % (side, n), "%s_%d" % (stem, n)))
                        hands.add(shown[17][:5])
                        since = since + 1 if before and before[1] == s.state else 0
                        if since > 2:                           # (a hand jumps only where another state begins, as in its own game)
                            most = max(most, math.dist((x, y), before[0]) * rate / 60)
                        before = (x, y), s.state
                self.assertLessEqual(all_states, states, (key, rate))
                self.assertEqual(hands, {"hand%d" % i for i in range(1, 6)})
                self.assertLess(most, 30, (key, rate))              # (pixels a tick)

    def test_forneus_and_its_two_tentacles(self):
        """Two tentacles of four pieces each hang behind it without a gap, a ball at the end of each and its light with it; a turn runs down them slowly, they open and
        close, and all of it is the same at every frame rate, also when the game puts it elsewhere (online)."""
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        entry = ei.behaviours("ooe")["enemies"]["ooe:forneus"]
        numbers = {"BESIDE": 50, "ABOVE": 40, "ABOVE_VARIES": 30, "FIRST_MOST": 1.5, "PUSHES_AT": 0.6, "AIMS_AT": 0.9, "LAP": 1.3, "PUSH_SPEED": 110, "SLOWS": 0.9, "TURNS": 110}   # (made up)
        self.assertEqual(set(numbers), set(entry["numbers"]))
        lua = "local function show(me, name) end\nlocal function turned(me, d) me:rotate(-d) end\n" + "".join("local %s = %s\n" % kv for kv in numbers.items())
        with open(os.path.join(ei.FOLDER, "ooe", "forneus.lua"), encoding="utf-8") as f:
            lua += f.read()
        names, rows = list(entry["anims"]), []
        for name, of in entry["parts"].items():
            self.assertEqual((of["hurts"], of["hittable"]), (False, False))
            rows.append({"name": name, "count": of["count"], "anim": list(entry["anims"].values()).index(of["picture"]), "hp": 1, "hurts": False, "hittable": False})
        self.assertEqual([(r["name"], r["count"]) for r in rows], [("light", 4), ("tentacle", 8), ("drops", 3)])          # (few: several of it are in a room)
        self.assertEqual([ticks for ticks, *_ in entry["pictures"]["0"]["steps"]], [5, 6, 7, 7, 7, 6, 5, 5, 6, 7, 7, 7, 7])      # (its strokes go by these)

        class Host(enemyai.SimHost):
            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)

        seen = {}
        for rate in (30, 60, 120):
            with enemyrun.Session(enemyrun.Script(lua, "enemy", names, parts=rows)) as s:
                h = Host(width=9000.0, x=4000.0, player_x=4130.0, anim_lengths={i: 60 for i in range(len(names))}, flyer=True)
                h.rate, h.part_rows, h.player, h.seed = rate, rows, [4130.0, -21.0], 5
                shown, balls, apart, before, lost, glows = {}, [], [], None, -9, {}
                for t in range(14 * rate):
                    if t == 6 * rate:
                        h.player = [h.x - 200, h.y + 60]
                    if t == 3 * rate:                               # (another PC's word from before they were there: right again within a second and a half)
                        for p in h.part_state():
                            p["shown"], p["opacity"] = False, 100
                        shown, lost = {}, t
                    if t == 9 * rate:                               # (another PC's word: all of it is a little elsewhere)
                        h.x, h.y = h.x + 30, h.y - 20
                    self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                    shown.update((e[1], names[e[2]]) for e in h.events if e[0] == "part_anim")
                    for e in h.events:
                        if e[0] == "part_anim" and names[e[2]][-1] in "4t":
                            glows.setdefault(e[1], []).append(t * 60 / rate)
                    h.events = []
                    parts, up = h.part_state()[:12], math.radians(-h.pic["rotate"])
                    self.assertFalse(any(p["shown"] for p in h.part_state()[12:]))         # (no blow, no drops)
                    if not lost <= t < lost + 1.4 * rate:
                        self.assertTrue(all(p["shown"] for p in parts))
                        self.assertEqual(shown, dict(enumerate(["light"] * 4 + [side + str(n) for side in ("left_", "right_") for n in range(1, 5)])))
                        self.assertEqual([p["opacity"] for p in parts], [54] * 4 + [78, 78, 78, 100] * 2)
                    ends = []
                    for side in (0, 1):
                        arm = [(p["x"], p["y"], math.radians(p["turn"])) for p in parts[4 + 4 * side:8 + 4 * side]]
                        edge = lambda q, far: (q[0] + far * math.cos(q[2]), q[1] + far * math.sin(q[2]))
                        aside, below = (8 if side else -8), 22      # (where its fringe lets go of it, in its own picture)
                        root = (aside * math.cos(up) - below * math.sin(up), aside * math.sin(up) + below * math.cos(up))
                        self.assertLess(math.dist(edge(arm[0], -9), root), 4, (rate, t, side))
                        for one, two in zip(arm, arm[1:]):
                            self.assertLess(math.dist(edge(one, 9), edge(two, -9)), 2, (rate, t, side))
                            self.assertLess(abs((one[2] - two[2] + math.pi) % (2 * math.pi) - math.pi), math.radians(75))
                        ends.append(edge(arm[3], 9))
                        for k in (0, 2):                            # (its light: at the ball, or where that was a moment ago)
                            light = parts[k + side]
                            self.assertLess(math.dist((light["x"], light["y"]), ends[-1]), 24, (rate, t, side))
                    if before:
                        self.assertLess(max(math.dist(p, q) for p, q in zip(ends, before)), 150 / rate, (rate, t))       # (nothing jumps, not when it is put elsewhere either)
                    before = ends
                    apart.append(math.dist(*ends))
                    if (t + 1) % (rate // 2) == 0:
                        balls.append(ends + [math.degrees(up)])
                    h.x, h.y = h.x + h.vel[0] * 60 / rate, h.y + h.vel[1] * 60 / rate
                self.assertEqual(len(glows), 6)                     # (a ball and its lights start together, once in 64 ticks: never cut short)
                for at in glows.values():
                    self.assertEqual(at, glows[7])
                    self.assertTrue(all(60 <= b - a <= 68 for a, b in zip(at, at[1:])), at)
                self.assertTrue(min(apart) < 14 and max(apart) > 22, (min(apart), max(apart)))
                seen[rate] = balls
        for rate in (30, 120):
            for i, (one, two) in enumerate(zip(seen[rate][:12], seen[60])):      # (then you are on its other side, and it sees that a stroke sooner or later)
                self.assertLess(max(math.dist(one[k], two[k]) for k in (0, 1)), 5, (rate, i))
        turned = [abs(b[2] - a[2]) for a, b in zip(seen[60], seen[60][1:])]
        self.assertGreater(sum(turned), 30)                         # (it did turn)

        # It waits where it was put, turned to where you were, and wakes with you on its other side: the tentacles hang behind it at once, never across it. And a turn has
        # run down to the balls after 4 seconds: they are straight behind it again.
        waits = '''
enemy.first = "waits"
enemy.states.waits = {on_enter = enemy.states.arrive.on_enter, each_frame = function(me) hangs(me) if me:time_in_state() >= 1 then return "arrive" end end}
'''
        led = '''
enemy.first = "led"
enemy.states.led = {on_enter = function(me) me.way = 0 shows(me) hangs(me) end,
  each_frame = function(me) me.way = math.min(80, math.max(0, me:time_in_state() - 1) * 160) hangs(me) end}
'''
        for rate in (30, 60, 120):
            for what in (waits, led):
                with enemyrun.Session(enemyrun.Script(lua + what, "enemy", names, parts=rows)) as s:
                    h = Host(width=9000.0, x=4000.0, player_x=4200.0, anim_lengths={i: 60 for i in range(len(names))}, flyer=True)
                    h.rate, h.part_rows, h.player = rate, rows, [4200.0, -20.0]
                    for t in range(int(5.6 * rate) if what is led else 2 * rate):
                        if what is waits and t == rate // 2:
                            h.player = [3800.0, 20.0]
                        self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                        h.events = []
                        parts = h.part_state()[:12]
                        if what is waits:
                            up = math.radians(-h.pic["rotate"])
                            for p in parts[4:]:                     # (behind it: on the side its fringe is on)
                                self.assertGreater(p["y"] * math.cos(up) - p["x"] * math.sin(up), 10, (rate, t))
                    if what is led:
                        both = [math.radians(parts[n]["turn"]) for n in (7, 11)]            # (they swing apart to both sides alike: their middle counts)
                        middle = math.degrees(math.atan2(sum(map(math.sin, both)), sum(map(math.cos, both))))
                        self.assertLess(abs((middle - 80) % 180 - 180 * ((middle - 80) % 180 > 90)), 2, (rate, middle))

    def test_forneus_drips_at_every_blow(self):
        """At each blow one spray of drops, once, near its middle; it stays where it was struck while the jellyfish swims on, goes through its pictures in half a second and is
        gone; a word of another PC that hides it or shows it again does no harm."""
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        entry = ei.behaviours("ooe")["enemies"]["ooe:forneus"]
        names = list(entry["anims"])
        numbers = {"BESIDE": 50, "ABOVE": 40, "ABOVE_VARIES": 30, "FIRST_MOST": 1.5, "PUSHES_AT": 0.6, "AIMS_AT": 0.9, "LAP": 1.3, "PUSH_SPEED": 110, "SLOWS": 0.9, "TURNS": 110}   # (made up)
        lua = "local function show(me, name) end\nlocal function turned(me, d) me:rotate(-d) end\n" + "".join("local %s = %s\n" % kv for kv in numbers.items())
        with open(os.path.join(ei.FOLDER, "ooe", "forneus.lua"), encoding="utf-8") as f:
            lua += f.read()
        rows = [{"name": n, "count": of["count"], "anim": names.index(next(k for k, v in entry["anims"].items() if v == of["picture"])), "hp": 1, "hurts": False, "hittable": False} for n, of in entry["parts"].items()]

        class Host(enemyai.SimHost):
            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else self.blow if i == enemyai.EXT["hit"][0] else super().ext(i, a)
        ways = {}
        for rate in (30, 60, 120):
            for blows in ((), (2.0, 2.3, 5.0, 5.2, 5.4, 5.6, 8.0)):
                with enemyrun.Session(enemyrun.Script(lua, "enemy", names, parts=rows)) as s:
                    h = Host(width=9000.0, x=4000.0, player_x=4130.0, anim_lengths={i: 60 for i in range(len(names))}, flyer=True)
                    h.rate, h.part_rows, h.player, h.seed = rate, rows, [4130.0, -21.0], 5
                    at, began, stood, played, way = [round(b * rate) for b in blows], 0, {}, {}, []
                    for t in range(10 * rate):
                        h.blow = 1.0 if t in at else 0.0
                        self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                        way.append((h.x, h.y))
                        drops = h.part_state()[12:]
                        for e in h.events:
                            if e[0] == "part_anim" and e[1] >= 12:
                                played.setdefault(e[1] - 12, []).append(names[e[2]])
                        h.events = []
                        due = [b for b in at if b <= t < b + 30 * rate / 60 - 0.01]
                        self.assertEqual(sum(p["shown"] for p in drops), min(3, len(due)), (rate, t))
                        for n, p in enumerate(drops):
                            if not p["shown"]:
                                stood.pop(n, None)
                                continue
                            self.assertEqual(p["opacity"], 100)
                            here = h.x + p["x"], h.y + p["y"]
                            if n not in stood:
                                began += 1
                                stood[n] = here
                                self.assertLess(math.hypot(p["x"], p["y"]), 14)
                            self.assertLess(math.dist(stood[n], here), 4 * 60 / rate, (rate, t))
                        if t % 7 == 3:                              # (a late word: it says the opposite of all of them)
                            for p in drops:
                                p["shown"], p["opacity"] = not p["shown"], 30
                        h.x, h.y = h.x + h.vel[0] * 60 / rate, h.y + h.vel[1] * 60 / rate
                    self.assertEqual(began, len(blows), rate)
                    for each in played.values():
                        self.assertEqual({p for p in each}, {"drops_%d" % n for n in range(1, 9)})
                    ways.setdefault(rate, []).append(way)
            self.assertEqual(*ways[rate])                           # (it swims the same whether it drips or not)

    def test_the_spectral_swords_stars_and_flames(self):
        """A row of stars stands in the air where a sword drops and is gone after it, at any frame rate; each small sword that is knocked off leaves flames that keep to its way."""
        from hodlib import enemyai, enemyrun
        entry = ei.behaviours("ooe")["enemies"]["ooe:spectral_sword"]
        rows = [dict({"name": n, "count": p["count"], "anim": 1 + i, "hp": 1}, **{k: p[k] for k in ("hurts", "hittable") if k in p}) for i, (n, p) in enumerate(entry["parts"].items())]
        self.assertEqual([r["name"] for r in rows if (r.get("hurts"), r.get("hittable")) == (False, False)], ["stars"])
        for n in ("9610", "9611"):                    # (as long as the sword is seen, no more solid than it is)
            steps = entry["pictures"][n]["steps"]
            self.assertEqual(sum(t for t, _ in steps), 60)
            self.assertTrue(all(0 < p["alpha"] <= 8 for _, parts in steps for p in parts) and all(parts for _, parts in steps))
        self.assertTrue(all(parts for _, parts in entry["pictures"]["9600"]["steps"]))
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        numbers = {k: 0.1 if "FOLLOW" in k or k.endswith("AS_FAST") else 10 for k in entry["numbers"]}
        numbers.update(SEES=900, WHEELS=0, STABS=0, HOVERS_FOR=60, STARTS_AT=60, FEW=2, LINE_FOR=32, DROP_EVERY=8, DROP_SPEED=8, FALLS_FOR=27, DROP_RESTS=16, HOVER_SPEED=60, LINE_NEXT=32, SHIELDS_AT=5)
        lua = ei.script(ei.script_text("ooe", entry), entry, numbers, ei.OPTIONS)
        shots = [n.replace("_", " ") for n in entry["shots"]]
        kinds = [r["name"] for r in rows for _ in range(r["count"])]
        first = {n: kinds.index(n) for n in ("inner", "stars", "shield")}

        class Host(enemyai.SimHost):
            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)
        for rate in (30, 60, 120):
            with enemyrun.Session(enemyrun.Script(lua, "enemy", ["hangs"] + ["p%d" % i for i in range(len(rows))] + ["stars_1", "stars_2"], entry["sounds"], shots, limits=entry["limits"], parts=rows)) as s:
                h = Host(width=1900.0, x=900.0, player_x=860.0, anim_lengths={i: 60 for i in range(8)}, flyer=True)
                h.rate, h.part_rows, h.y, h.player = rate, rows, -150.0, [860.0, -20.0]
                began, stood, seen, struck, fell = {}, {}, 0, None, 0
                for t in range(11 * rate):
                    self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                    parts = h.part_state()
                    stars = parts[first["stars"]:first["stars"] + 4]
                    for e in h.events:
                        if e[0] == "part_anim":
                            began[e[1] - first["stars"]] = t
                            stood.pop(e[1] - first["stars"], None)
                            fell += 1
                            struck = -1 if fell > 6 else struck
                    h.events = []
                    for n, p in enumerate(stars):
                        if p["shown"]:
                            seen = max(seen, sum(q["shown"] for q in stars))
                            at = stood.setdefault(n, (h.x + p["x"], h.y + p["y"]))
                            self.assertLess(math.dist(at, (h.x + p["x"], h.y + p["y"])), 1.5 * 60 / rate, (rate, t, n))      # (it stays where it is, also when she flies on)
                            self.assertLessEqual(t - began[n], (27 + 24) * rate / 60 + 1)
                            if n == struck:
                                self.assertLess(t - cut, 9 * rate / 60 + 2)
                    if struck is None and fell == 3 and t - began[2] == rate // 10:           # (struck while it falls: the rest of its row must not come)
                        struck, cut = 2, t
                        h.strike_part(first["inner"] + 2, 1000)
                    h.physics()
                self.assertGreaterEqual(fell, 7)
                self.assertLessEqual(seen, 4)
                h.events = []
                left = [i for i, k in enumerate(kinds) if k in ("outer", "inner") and h.part_state()[i]["hp"] > 0]
                for i in left + [first["shield"]]:
                    h.strike_part(i, 1000)
                s.step(h, 1, 1 / rate)
                fired = [e for e in h.events if e[0] == "shoot"]
                names = [e[1].split(":")[-1] for e in fired]
                self.assertEqual((names.count("flames"), names.count("small flames"), names.count("shield off")), (8, len(left) - 8, 1))
                self.assertEqual(len(fired), 2 * len(left) + 1)
                for a, b in zip(fired, fired[1:]):    # (behind each sword its flames, from the same place)
                    if "flames" in b[1]:
                        self.assertEqual(a[4], b[4])
                        self.assertLess(b[2], 1)
                h.events = []
                s.step(h, 1, 1 / rate)
                self.assertFalse([e for e in h.events if e[0] == "shoot"])

    def test_the_necromancers_light(self):
        """The light around him grows, then goes round in a loop without a jump, and fades when a blow breaks his spell; it lies behind him and leaves his box as it is."""
        from hodlib import enemyai, enemyrun
        entry = ei.behaviours("ooe")["enemies"]["ooe:necromancer"]
        begins, goes, ends = (entry["pictures"][n] for n in ("2", "9600", "9601"))
        self.assertEqual([bool(p.get("once")) for p in (begins, goes, ends)], [True, False, True])
        self.assertEqual(len({tuple(p["box"]) for p in (begins, goes, ends)}), 1)
        self.assertEqual([p["steps"][0][1][0]["frame"] for p in (begins, goes, ends)], [5, 5, 0])              # (he is the front one)
        lights = [[(q["frame"], q.get("alpha")) for q in parts[1:]] for _, parts in begins["steps"] + goes["steps"] + goes["steps"][:1]]
        self.assertEqual(len(lights[0]), 0)
        for old, new in zip(lights, lights[1:]):      # (from step to step nothing but the faintest goes, and nothing comes that isn't new: no jump, at the seam neither)
            self.assertLessEqual(abs(len(new) - len(old)), 2)
        self.assertEqual(goes["steps"][-1][0], 2)
        fades = [sum(q["alpha"] for q in parts[1:]) for _, parts in ends["steps"]]
        self.assertTrue(all(a >= b for a, b in zip(fades, fades[1:])) and fades[-1] < fades[0] / 4, fades)
        lit = sum(t for t, _ in begins["steps"])
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        numbers = {k: 1 for k in entry["numbers"]}
        numbers.update(SEES=200, SEES_UP=200, AT_ONCE=0, FIRST_AFTER=60, NEXT_LEAST=60, NEXT_MOST=90, LEAVES_AFTER=30, GOES_FOR=8, AWAY_FOR=60, READY_FOR=60, BESIDE=128, EDGE=16, NOT_ON_YOU=48, CALLS_BESIDE=128)
        lua = "local SOUNDS = {}\n" + ei.script(ei.script_text("ooe", entry).replace("\nlocal WAITS = ", "\nlocal FLIES = false\nlocal WAITS = ", 1), entry, numbers, ei.OPTIONS)
        names = list(entry["anims"])

        class Host(enemyai.SimHost):
            def ext(self, i, a):
                return 1 / self.rate if i == enemyai.EXT["frame_time"][0] else super().ext(i, a)
        for rate in (30, 60, 120):
            for blow, after in ((4.0, "breaks"), (0.2, "stand")):
                with enemyrun.Session(enemyrun.Script(lua, "enemy", names, entry["sounds"], lets_go=["zombie"])) as s:
                    h = Host(width=1900.0, x=900.0, player_x=860.0, anim_lengths={i: 60 for i in range(8)})
                    h.rate, shown, was, began = rate, [], None, None
                    for t in range(8 * rate):
                        h.struck = began is not None and t == began + int(blow * rate)
                        self.assertEqual(s.step(h, 1, 1 / rate), "RAN", s.log[-3:])
                        if h.cur_anim != was:
                            was = h.cur_anim
                            shown.append((t, names[was]))
                            began = t if names[was] == "cast" and began is None else began
                        h.physics()
                    k = [n for _, n in shown].index("cast")
                    after_cast = [n for _, n in shown[k + 1:k + 3]]
                    self.assertEqual(after_cast[:2] if blow > 1 else after_cast[:1], ["casting", "breaks"] if blow > 1 else ["stand"], (rate, shown))
                    if blow > 1:
                        self.assertAlmostEqual((shown[k + 1][0] - shown[k][0]) / rate, lit / 60, delta=1.5 / rate + 0.001)

    def test_the_bugbears_ball_comes_alike_on_two_pcs(self):
        """A stroke that comes a moment later on one PC lets a ball more out there: all after it come at the same moments on both, one ball after the other without a gap."""
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        entry = ei.behaviours("ooe")["enemies"]["ooe:bugbear"]
        numbers = {n: {"PULL": 0.01, "FLY_SPEED": 1, "SLOW": 0.4, "FAST": 0.9, "PUSHED": 1.5, "LIGHTNING_EACH": 0.4, "LIGHTNING_AT": 80, "OPEN_FOR": 0.5, "HURT_FOR": 1, "LAST_BLINK": 0.1, "BLINKS": 2, "BLINK_FOR": 0.3, "TRIES_FOR": 2, "WAKES_X": 900, "WAKES_Y": 900}.get(n, 40) for n in entry["numbers"]}
        lua = "local function show(me, name) end\nlocal LIGHTNING = \"ball\"\n" + "".join("local %s = %s\n" % kv for kv in numbers.items())
        with open(os.path.join(ei.FOLDER, "ooe", "floating_eye.lua"), encoding="utf-8") as f:
            lua += f.read()
        sent = []
        for blow in (150, 165):                                      # (a ball is due between the two)
            with enemyrun.Session(enemyrun.Script(lua, "enemy", ["x"], [], ["ball"])) as s:
                h, got = enemyai.SimHost(width=1900.0, x=800.0, player_x=810.0, anim_lengths={0: 60}, flyer=True), []
                for t in range(600):
                    h.struck = t == blow
                    self.assertEqual(s.step(h, 1, 1 / 60), "RAN", s.log[-3:])
                    got += [(t, ev[1].split(":")[-1]) for ev in h.events if ev[0] == "shoot"]
                    h.events = []
            sent.append(got)
        few, many = sorted(sent, key=len)
        self.assertEqual(len(many), len(few) + 1, sent)
        self.assertEqual([q for q in many if q not in few], [q for q in many if 150 <= q[0] <= 165])
        self.assertEqual({n for _t, n in many}, {"ball"})
        self.assertEqual({round((b - a) / 24) for (a, _), (b, _) in zip(few, few[1:]) if b < 150 or a > 165}, {1}, sent)
        self.assertLess(24, entry["known"]["shot240bb0"]["life"])    # (seen until the next one is there)
        self.assertEqual(sum(q[0] for q in entry["pictures"]["5"]["steps"]), entry["known"]["shot240bb0"]["life"])
        self.assertEqual(sum(q[0] for q in entry["pictures"]["5"]["steps"] if q[2]), 24)      # (and never two that hurt)

    def test_the_bugbears_side_balls_come_and_go(self):
        """The two small balls at its sides: there while you are near, gone at once when it is struck or you are far away."""
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        entry = ei.behaviours("ooe")["enemies"]["ooe:bugbear"]
        self.assertEqual(ei.behaviours("ooe")["enemies"]["ooe:peeping_eye"]["script"], ["floating_eye.lua"])      # (it has none)
        numbers = {n: {"PULL": 0.01, "FLY_SPEED": 1, "SLOW": 0.4, "FAST": 0.9, "PUSHED": 1.5, "LIGHTNING_EACH": 0.4, "LIGHTNING_AT": 80, "OPEN_FOR": 0.5, "HURT_FOR": 1, "LAST_BLINK": 0.1, "BLINKS": 2, "BLINK_FOR": 0.3, "TRIES_FOR": 2, "WAKES_X": 900, "WAKES_Y": 900, "SPIKE_X": 28, "SPIKE_UP": 8}.get(n, 40) for n in entry["numbers"]}
        lua = "local function show(me, name) end\nlocal LIGHTNING = \"ball\"\n" + "".join("local %s = %s\n" % kv for kv in numbers.items())
        for file in entry["script"]:
            with open(os.path.join(ei.FOLDER, "ooe", file), encoding="utf-8") as f:
                lua += f.read() + "\n"
        parts = [dict(p, name=n, hp=1) for n, p in entry["parts"].items()]
        with enemyrun.Session(enemyrun.Script(lua, "enemy", ["x", "spark"], [], ["ball"], parts=parts)) as s:
            h, seen = enemyai.SimHost(width=1900.0, x=800.0, player_x=810.0, anim_lengths={0: 60}, flyer=True), []
            h.part_rows = parts
            for t in range(500):
                h.struck = t == 200
                if t == 400:
                    h.player[0] = h.x + 300
                self.assertEqual(s.step(h, 1, 1 / 60), "RAN", s.log[-3:])
                seen.append([p["shown"] for p in h.part_state()])
        self.assertEqual([seen[t] for t in (10, 150, 202, 250, 300, 402, 499)], [[False] * 2, [True] * 2, [False] * 2, [False] * 2, [True] * 2, [False] * 2, [False] * 2])
        self.assertEqual([(p["x"], p["y"]) for p in h.part_state()], [(-28, -8), (28, -8)])

    def test_the_blades_copies_lie_where_it_was(self):
        """The fading copies behind the Lizardman Blade and the Lizardman as they slide: each where its own way put it so many ticks before; none is left at the end,
        where the last picture stays."""
        e = ei.behaviours("ooe")["enemies"]["ooe:lizardman_blade"]
        x = [0.0]
        for n in range(30):
            x.append(x[-1] + 4.5 * (1 - math.sin(math.pi / 2 * n / 30)))
        for slide in (e["pictures"]["1204"], ei.behaviours("ooe")["enemies"]["ooe:lizardman"]["pictures"]["1010"]):
            tick = 0
            for ticks, parts in slide["beside"][:9]:
                self.assertEqual(sorted(p.get("at", [0, 0])[0] for p in parts or ()), sorted(round(x[tick] - x[tick - j]) for j in range(1, min(8, tick) + 1)), tick)
                tick += ticks
            self.assertEqual((slide["beside"][-1][1], sum(ticks for ticks, _ in slide["beside"])), (None, sum(slide["ticks"])))
        self.assertEqual(sum(k[2] for k in e["made"]["flicker"]), 60)

    def test_the_ways_their_pictures_point(self):
        """What no other test sees: the Devil's flame by the angle he throws it at, the way the bone rolls, the order of the dragon's bones, a darker part."""
        from hodlib import enemyimport_dragon as dragon, enemyrun
        from hodlib.scratch import ownrom
        import numpy as np
        ways = ei.all_ways({"shots": ["f"], "anims": {}, "ways": {"f": {"n": 32, "from": 0, "steps": [[1, 0]], "box": [0, 0, 1, 1]}}})["pictures"]
        self.assertEqual((ways["4"]["steps"][0][1][0]["turn"], ways["28"]["steps"][0][1][0]["turn"]), (57344, 8192))      # (45 down: its picture, which looks to the left, turned 45 against the clock)
        with open(os.path.join(ei.FOLDER, "ooe", "devil.lua"), encoding="utf-8") as f:
            lua = f.read()
        flame = lua[lua.index("local WAYS"):lua.index("local MOVES")] + lua[lua.index("local function flame"):lua.index("local function fly(me)")]
        bone = [parts[0]["turn"] for _, parts in ei.behaviours("ooe")["enemies"]["ooe:skeleton"]["pictures"]["2378396"]["steps"]]
        self.assertEqual({(b - a) % 65536 // 4 for a, b in zip(bone, bone[1:] + bone[:1])}, {61167 // 4})      # (a little against the clock each time, all the way round: it rolls forward)
        name = next(iter(dragon.ANIMS))
        parts = dragon.steps(name, {"link": 7, "box": [0, 0, 1, 1]})[0][1]
        now = dragon.ANIMS[name][0](dragon.ANIMS[name][2] // 2 if dragon.ANIMS[name][2] > 2 else 0)
        self.assertEqual([p["at"] for p in parts[1:]], [[round(-a), round(b)] for a, b in (dragon.place(now, n) for n in range(dragon.LINKS))])      # (the head, then from the root on)
        grey = np.full((2, 2, 4), 200, np.uint8)
        part = {"src": "a", "frame": 0, "palette": 0, "at": [0, 0], "flip": [False, False], "turn": 0}
        with mock.patch.object(ownrom, "draw", lambda *a: (grey, (0, 0))):
            got = [ownrom.draw_parts({}, {"parts": [dict(part, **more)]})[0][0][0, 0].tolist() for more in ({}, {"light": 15})]
        self.assertEqual(got, [[200] * 4, [96, 96, 96, 200]])
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        from hodlib import enemyai
        script = 'local enemy = hod.enemy("enemy")\nenemy.first = "a"\n' + flame + 'enemy.states.a = {each_frame = function(me)\n  for _, up in ipairs({45, 0, -45, -90}) do me:shoot(flame(up), {speed = 60, angle = up}) end\n  return "b"\nend}\nenemy.states.b = {each_frame = function(me) end}\n'
        with enemyrun.Session(enemyrun.Script(script, "enemy", ["x"], [], ["shot23d1e8"] + ["shot23d1e8 %d" % i for i in range(1, 32)], limits={"shots_a_second": 60})) as s:
            h, sent = enemyai.SimHost(width=1900.0, x=300.0, player_x=400.0, anim_lengths={0: 60}, flyer=True), []
            for t in range(90):
                self.assertEqual(s.step(h, 1, 1 / 60), "RAN", s.log[-3:])
                sent += [ev[1].split(":")[-1] for ev in h.events if ev[0] == "shoot"]
                h.events = []
        self.assertEqual(sent[:3], ["shot23d1e8 28", "shot23d1e8", "shot23d1e8 4"])

    def test_sounds_and_what_is_left_out(self):
        from hodlib.scratch import ownedit
        e = self.make(sounds=[{"number": 7, "name": None, "when": "death"}, {"number": 9, "name": "swing", "when": None}],
                      stats={"hp": 100, "attack": 100, "defence": 100, "weak": ["fire"], "resist": ["dark", "wind", "stone"], "exp": 5}, missing=["its name is a guess"])
        self.assertEqual([s["name"] for s in e["sounds"]], ["death", "swing"])
        self.assertEqual(e["own"]["sound_on"], {"death": "death"})
        self.assertEqual(e["left_out"][:3], ["how it takes wind, which HoD doesn't have", "that stone hurts it less: in HoD that is a state, not a kind of damage", "its name is a guess"])
        own = ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde"), "Soldier")
        ownedit.check_rom_sounds(own, e["sounds"], "Soldier")
        self.assertEqual(e["resist"], [0, 0, 0, -50, 0, 0, 0, 50, 0, 0, 0])
        self.assertEqual(e["points"], 70)                    # (43.3 x 5 ^ 0.287)
        self.assertNotIn("sounds", self.make())
        self.assertEqual(self.make(sounds=[{"number": 9, "name": "SAR_EN_X_DM", "when": None}])["own"].get("sound_on"), {"hurt": "SAR_EN_X_DM"})
        e = self.make(sounds=[{"number": 9, "name": "cry", "when": None}, {"number": 9, "name": "cry", "when": "death"}])      # (one sound for both)
        self.assertEqual(([s["name"] for s in e["sounds"]], e["own"]["sound_on"]), (["cry"], {"death": "cry"}))

    def test_all_that_is_heard_as_it_dies(self):
        """HoD plays one sound at a death: where the original plays more, they are made one, each at its tick; who has one sound keeps it."""
        from hodlib.scratch import ownedit
        sounds = [{"number": 7, "name": "crash", "when": "death"}, {"number": 9, "name": "bone", "when": None}, {"number": 8, "name": "SAR_EN_HIT_X", "when": None}]
        dies = lambda *heard, **k: self.make(sounds=sounds, death={"sources": {}, "keys": [], "sounds": [list(x) for x in heard]}, **k)
        was = self.make(sounds=sounds)
        for heard in ((), ((0, 7),), ((5, 7),), ((0, 8), (0, 7)), ((0, 9),)):
            self.assertEqual(dies(*heard), was, heard)
        e = dies((0, 8), (1, 7), (20, 9), (24, 9))
        self.assertEqual(e["own"]["sound_on"], {"death": "dies"})
        of = next(s["rom"] for s in e["sounds"] if s["name"] == "dies")
        self.assertEqual((of["format"], [(x["song"], x["at"]) for x in of["of"]]), ("mix", [(7, [1]), (9, [20, 24])]))
        ownedit.check_rom_sounds(ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde"), "Soldier"), e["sounds"], "Soldier")
        self.assertEqual({k: v for k, v in e.items() if k not in ("sounds", "own")}, {k: v for k, v in was.items() if k not in ("sounds", "own")})
        self.assertEqual(next(s["rom"]["of"] for s in dies((0, 9), (0, 9))["sounds"] if s["name"] == "dies")[0]["at"], [0, 0])      # (one sound, twice)
        sounds[0]["when"] = None                             # (none so far: the one it has in the original)
        e = dies((3, 7))
        self.assertEqual((e["own"]["sound_on"], e["sounds"][-1]["rom"]), ({"death": "dies"}, e["sounds"][0]["rom"]))

    def test_a_shot_that_comes_after_the_player(self):
        from hodlib.scratch import ownedit
        cloud = {"name": "poison", "anim": 18, "attack": 100, "element": None, "gravity": -0.03, "life": 276, "at": [-44, -31], "walls": "pass", "hit": None}
        anims = [{"number": n, "name": None, "keys": [[0, 5]] * 8, "loop": True} for n in (0, 9, 18)]
        e = self.make(key="cotm:poison_armor", shots=[cloud], anims=anims, missing=["shot poison: hit", "something else"])
        self.assertIn("something else", e["left_out"])
        self.assertNotIn("shot poison: hit", e["left_out"])      # (our book knows it)
        self.assertIn('local CHASER = "poison"', e["ai"]["lua"])
        own = ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde"), "Armor")
        s = own["shots"][0]
        self.assertNotIn("gravity", s)
        self.assertEqual((s["slower"], s["harmless"], own["v"]), (3600, 0.017, ownedit.V_FALL))
        self.assertEqual(s["chase"], {"after": 0.034, "speed": 60, "faster": 3600, "turn": 21600})
        d = self.level_takes(e, "Armor")
        self.assertEqual(d["own"]["shots"][0]["chase"], s["chase"])
        for bad in ({"chase": 1}, {"chase": {}}, {"chase": {"speed": 700}}, {"chase": {"speed": 60, "fast": 1}}, {"gravity": 5}, {"slower": -1}, {"harmless": "no"}):
            with self.assertRaises(ownedit.OwnEditError, msg=bad):
                ownedit.validate(dict(e["own"], name="DLL_ABCDE", stem="abcde", shots=[dict(s, **bad)]), "Armor")

    def test_a_moment_without_a_body(self):
        f = self.data()["frames"]
        bare = dict(f[1], body=None)
        def anims(*order):
            return [{"number": 5, "name": None, "keys": [[i, 4] for i in order], "loop": False}, {"number": 0, "name": None, "keys": [[0, 15]], "loop": True}]
        e = self.make(frames=[f[0], bare], anims=anims(0, 1, 0))
        self.assertEqual(e["own"]["frames"][1]["boxes"], [[2, 4, 18, 40], [-20, 20, 2, 28]])
        self.assertTrue(any("can't be hit" in t for t in e["left_out"]))
        for frames, order in (([f[0], bare], (0, 1)), ([f[0], bare], (1, 1)), ([f[0], bare, dict(f[0], body=[-8, -30, 8, 0])], (0, 1, 2))):
            with self.assertRaises(ei.ImportProblem, msg=order):         # (longer than a moment, or not the same before and after)
                self.make(frames=frames, anims=anims(*order))

    def test_whom_it_lets_go(self):
        from hodlib.scratch import ownedit
        entry = {"lets_go": {"owl": {"enemy": "ooe:owl", "at": [0, -32], "at_once": 1, "actor": "0x022B7844"}, "flea": {"enemy": "game:enemy/fleaman", "at_once": 2}}}
        got = ei.lets_go(entry, {"ooe:owl": "7d444840-9dc0-41d1-b245-5ffdce74fad2"})
        self.assertEqual(got, [{"name": "owl", "enemy": "7d444840-9dc0-41d1-b245-5ffdce74fad2", "at": [0, -32], "at_once": 1}, {"name": "flea", "enemy": "game:enemy/fleaman", "at_once": 2}])
        self.assertEqual(ownedit.lets_go(ei.lets_go(entry))[0]["enemy"], ei.lets_go(entry)[0]["enemy"])          # (without a library: always the same, and one the check takes)

    def test_refused(self):
        for k in ({"faces": "right"}, {"stands": None}, {"key": "cotm:nobody"}, {"anims": []}, {"stats": {"hp": None, "attack": 1}}):
            with self.assertRaises(ei.ImportProblem, msg=k):
                self.make(**k)


class Compare(unittest.TestCase):
    """What enemyimport_compare measures, on made-up runs."""
    def trace(self, speed=0.5, stretch=40, every=200, shot=(1.0, 2.0), blip=False, start=(14, -24), late=10, gravity=0.1, away=0.0):
        from hodlib import enemyimport_compare as c
        t, x, way = c.Trace(100), 160.0, 1
        for i in range(3000):
            hits = i % every < 30 and i >= every
            t.anims.append("hit" if hits else "walk")
            if not hits:
                x += speed * way
                if i % stretch == stretch - 1:
                    way = -way
                elif blip and i % stretch == 20:
                    x -= 2 * speed * way
            t.x.append(x)
            t.y.append(0.0)
            face = 1 if x < t.player else -1
            t.faces.append(-face if i % 100 < 100 * away else face)
            if i >= every and i % every == late:
                fast, angle = math.hypot(*shot), math.degrees(math.atan2(shot[1], shot[0]))
                t.shots.append((i, c._flight(fast, angle, start, {"gravity": gravity * 3600}, (0, 0)), (0, 0)))
        return t

    def measured(self, **k):
        from hodlib import enemyimport_compare as c
        return c.measure([self.trace(**k)] * 2, "walk", "hit")

    def test_measures(self):
        m = self.measured()
        self.assertAlmostEqual(m["walking speed"], 0.5)
        self.assertEqual((m["keeps a direction (half of them)"], m["from attack to attack (least)"], m["attacks in a run"]), (40, 200, 14))
        for what, v in (("shot leaves after", 10), ("shot starts ahead", 15), ("shot starts up", 26), ("shot ahead", 1), ("shot falls", 0.1),
                        ("looks at the player, walking", 1), ("looks at the player, attacking", 1)):
            self.assertAlmostEqual(m[what], v, 6, what)

    def test_what_it_lets_go(self):
        from hodlib import enemyimport_compare as c, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        lua = 'local enemy = hod.enemy("enemy")\nenemy.values = {}\nenemy.first = "wait"\nenemy.states.wait = {each_frame = function(me)\n  me:stop()\n  if me:every(0.5) then %s end\nend}\n'
        got = c.ours(lua % 'me:let_go("owl")', ["stand"], {}, "near", 1, ticks=300, lengths={0: 30}, lets_go={"owl": 3})
        self.assertEqual(len(got.let), 3)
        self.assertEqual(c.measure([got], "stand")["lets others go in a run"], 3)
        self.assertIsNone(c.ours(lua % "me:turn()", ["stand"], {}, "near", 1, ticks=60, lengths={0: 30}).let)

    def test_the_player_stands_a_bit_elsewhere_each_run(self):
        from hodlib import enemyimport_compare as c
        for name, (left, up) in c.SCENES.items():
            at = [c._places(name, s)[1:] for s in range(1, c.SEEDS + 1)]
            self.assertEqual(len(set(at)), c.SEEDS)
            self.assertTrue(all(abs(c.HOME - left - x) <= 8 and y == up for x, y in at))
            for s in range(1, c.SEEDS + 1):                              # (from the other side: the same, seen in a mirror)
                (home, x, y), (home_2, x_2, y_2) = c._places(name, s), c._places(name + ", right", s)
                self.assertEqual((home_2 - x_2, y_2, home_2), (x - home, y, c.SCREEN - home))

    def test_a_chasing_shot_flies_as_the_game_flies_it(self):
        """The numbers of OpenHoD's own test (test_scriptenemy_shotgame.cpp, "cloud")."""
        from hodlib import enemyimport_compare as c
        shot = {"slower": 600, "chase": {"after": 0.5, "speed": 60, "faster": 120, "turn": 90}}
        path = c._flight(3, 0, (0, 0), shot, (0, -500), path_of=c.LATER[-1] + 1)
        self.assertEqual(len(path), c.LATER[-1] + 1)
        self.assertAlmostEqual(path[29][0], path[25][0], 6)                            # (it stands)
        self.assertGreater(path[29][1], path[45][1])                                   # (then it goes down to him)
        self.assertAlmostEqual(math.dist(path[100], path[101]), 1, 3)
        dart = c._flight(1, 0, (0, 0), {"chase": {"speed": 60}}, (0, 500), path_of=30)
        self.assertAlmostEqual(dart[20][1] - dart[19][1], 1, 3)

    def test_a_cast_shot_is_found(self):
        """The reader numbers what is cast from its actor on (0x74B94: the White Fomor's light); in the room it shows animation 0."""
        from hodlib.enemyimport_compare import called
        light = {"actor": 0x74B94, "anim": (0, 3)}
        self.assertEqual(called(light, {0x74B95}), 0x74B95)
        self.assertEqual(called(dict(light, anim=(1, 0)), {0x74B95}), 1)             # (another animation of it: what it shows first, before it hurts)
        self.assertEqual(called({"actor": 0x204FE0, "anim": (12, 0)}, {12}), 12)     # (thrown, not cast: an animation of its own sheet)
        self.assertEqual((called({"actor": 0x242FBC, "anim": None}, {0x242FBC}), called({"actor": 5, "anim": None}, {12})), (0x242FBC, None))

    def test_a_cast_shot_is_followed(self):
        """Through a whole run: what is cast is drawn from another sheet than the enemy's. It counts from its first picture that hurts; a glow beside it doesn't."""
        from types import SimpleNamespace
        from unittest import mock
        from hodlib import enemyimport_compare as c

        class Room:
            root, floor = 1, 160
            def __init__(self, rom, actor, row, x, player, player_y, seed):
                self.t, self.x, self.actors = -1, x, {1, 2, 3}

            def tick(self):
                self.t += 1

            def look(self):
                def thing(at, actor, anim, x, sheet, hurts):
                    return {"at": at, "actor": actor, "anim": (anim, True, 0), "x": x, "y": 100.0, "sheet": sheet, "mirrored": False, "hidden": False, "boxes": [{"hits": True}] if hurts else []}
                t = self.t
                return [thing(1, 69, 4 if t >= 5 else 0, self.x, True, False)] + ([thing(3, 0x6D6B0, 0, 50, False, False)] if t >= 3 else []) + \
                    ([thing(2, 0x74B94, 1 if t < 10 else 0, self.x - 2 * max(0, t - 10), False, t >= 10)] if t >= 6 else [])
        game = SimpleNamespace(Stage=Room, ACTORS={0: 69}, KEYS={"x:fomor": 0})
        with mock.patch.object(c, "reader", lambda key: game):
            run = c.original(None, "x:fomor", "glide", "near", 8, {0: "glide", 4: "send"}, 30, {0x74B95}, 12)
        self.assertEqual([(t, len(path), path[0], path[5]) for t, path, _ in run.shots], [(10, 12, (0, 0), (10, 0))])

    def test_a_shot_near_the_end_of_a_run(self):
        from hodlib import enemyimport_compare as c
        self.assertEqual([c.seen_for(151, left, 30, 2) for left in (900, 151, 73, 0)], [151, 151, 73, 0])
        self.assertEqual((c.seen_for(151, 900, 0.5, 0), c.seen_for(151, 900, 0.5, 1), c.seen_for(10, 900, 30, 0)), (30, 90, 10))
        full = self.trace(shot=(1.0, 0.0))
        cut = self.trace(shot=(1.0, 0.0))
        cut.shots = [(t, path[:c.seen_for(len(path), 4, 30, 0)], him) for t, path, him in cut.shots]
        self.assertIn("shot ahead", c.measure([full], "walk", "hit"))
        self.assertNotIn("shot ahead", c.measure([cut], "walk", "hit"))              # (one that is seen for four ticks isn't measured)

    def test_a_shot_from_off_the_screen(self):
        out = self.measured(start=(400, 0))
        self.assertNotIn("shot starts ahead", out)

    def test_differences(self):
        from hodlib import enemyimport_compare as c
        same = self.measured()
        self.assertTrue(all(row[3] for row in c.differences(same, self.measured(blip=True))))   # (one tick back is not a turn)
        for what, other in (("walking speed", {"speed": 0.6}), ("keeps a direction (mean)", {"stretch": 80}), ("from attack to attack (mean)", {"every": 300}),
                            ("shot ahead", {"shot": (1.4, 2.0)}), ("shot up", {"shot": (1.0, 2.3)}), ("shot falls", {"gravity": 0}),
                            ("shot ahead", {"shot": (-1.0, 2.0)}), ("shot starts up", {"start": (14, 24)}), ("shot starts ahead", {"start": (-14, -24)}),
                            ("shot leaves after", {"late": 5}), ("looks at the player, walking", {"away": 0.3})):   # (a review's: each once passed)
            self.assertIn(what, [m for m, _, _, ok in c.differences(same, self.measured(**other)) if not ok])
        seldom, never = dict(same, turns=0.5), {k: v for k, v in dict(same, turns=0.2).items() if not k.startswith("keeps")}
        self.assertTrue(all(row[3] for row in c.differences(seldom, never)))                   # (less than one turn a run on both sides)
        self.assertFalse(all(row[3] for row in c.differences(same, never)))
        self.assertIn(("shot up", same["shot up"], None, False), c.differences(same, {k: v for k, v in same.items() if k != "shot up"}))


class Runs(unittest.TestCase):
    """The scripts in the preview's room, in the game's own Lua (where the runner is)."""
    def run_wisp(self, x):
        from hodlib import enemyrun
        e = ei.behaviours("cotm")["enemies"]["cotm:will_o_the_wisp"]
        text = ei.script_text("cotm", dict(e, at_once=True))      # (the player is far off)
        text = text.replace("local function pick(me)", 'local function pick(me)\n  me:say("next")')
        v = {"ROAM": 30, "ARRIVED": 6, "TURN_SPEED": 1 / 500, "TOP_SPEED": 0.25, "SPEED_UP": 1 / 500}   # (made up, but as tight a turn)
        return enemyrun.simulate(enemyrun.Script(ei.script(text, e, v), "enemy", ["drift"]), seconds=120, every=1, x=x, player_x=x - 100)   # (it waits until a player is near)

    def test_the_wisp_gets_there(self):
        from hodlib import enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        for x in (600.0, 601.0, 602.0):
            r = self.run_wisp(x)
            picks = [row[0] for row in r["rows"] if any(ev[0] == "say" for ev in row[4])]
            self.assertGreater(len(picks), 12, picks)
            self.assertLess(max(b - a for a, b in zip(picks, picks[1:] + [120])), 20, picks)
            self.assertLess(max(max(abs(row[1] - x), abs(row[2])) for row in r["rows"]), 60)

    def test_a_blow_while_it_waits(self):
        """Struck from afar a flier begins its first state whole, also when that goes on to another one at once: else its gravity stayed on and it sank out of the stage."""
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        mine = """local enemy = hod.enemy("enemy")
enemy.first = "sleep"
enemy.states.sleep = {
  on_enter = function(me) me:gravity(false) end,
  each_frame = function(me) if me:was_hit() then return "up" end end,
}
enemy.states.up = {each_frame = function(me) me:velocity(0, 0) end}
"""
        with open(os.path.join(ei.FOLDER, "shared", "begins.lua"), encoding="utf-8") as f:
            lua = mine + "local FLIES, WAITS = true, nil\n" + f.read()
        host = enemyai.SimHost(width=6000.0, x=3000.0, player_x=2000.0, anim_lengths={0: 20}, flyer=False)
        host.y -= 200
        at = host.y
        with enemyrun.Session(enemyrun.Script(lua, "enemy", ["fly"], (), ())) as s:
            for t in range(600):
                host.struck = t == 100
                self.assertNotEqual(s.step(host), "DEAD", s.log[-3:])
                host.physics()
        self.assertLess(abs(host.y - at), 2)

    def test_it_looks_at_you_from_the_start(self):
        """Whichever way it was placed to look: while it waits for you, as you come from the other side, and when a blow from behind wakes it. Without that piece it stays as placed."""
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        mine = """local enemy = hod.enemy("enemy")
enemy.first = "stroll"
enemy.states.stroll = {each_frame = function(me) me:walk_forward(60) end}
"""
        with open(os.path.join(ei.FOLDER, "shared", "begins.lua"), encoding="utf-8") as f:
            waits = f.read()
        with open(os.path.join(ei.FOLDER, "shared", "looks_at_you.lua"), encoding="utf-8") as f:
            looks = f.read()
        for placed in (-1, 1):
            for side in (-1, 1):
                for struck in (False, True):
                    for as_placed in (False, True):
                        lua = mine + "local FLIES, WAITS = false, nil\n" + waits + ("" if as_placed else looks)
                        host = enemyai.SimHost(width=6000.0, x=3000.0, player_x=3000.0 - side * 2000, anim_lengths={0: 20}, flyer=False)
                        host.face_dir = placed
                        with enemyrun.Session(enemyrun.Script(lua, "enemy", ["walk"], (), ())) as s:
                            for t in range(200):
                                if t == 50:                              # (he comes from the other side after all)
                                    self.assertEqual((host.face_dir, host.x), (placed if as_placed else -side, 3000.0))
                                    host.player = (3000.0 + side * (2000 if struck else 100), host.player[1])
                                host.struck = struck and t == 100
                                self.assertNotEqual(s.step(host), "DEAD", s.log[-3:])
                                host.physics()
                        self.assertGreater((host.x - 3000) * (placed if as_placed else side), 60)

    def test_who_turns_to_you(self):
        """The book's word brings that piece, and what the player is told about it; nobody else's script has it."""
        got = set()
        for game in ("cotm", "ooe"):
            for key, e in ei.behaviours(game)["enemies"].items():
                if "script" in e and "It looks at you from the start" in ei.script_text(game, e):
                    self.assertTrue(e.get("turns_to_you"), key)
                    got.add(key)
                elif e.get("turns_to_you"):
                    self.assertTrue(e.get("companion") or e.get("at_once"), key)              # (the Owl Knight and his owl: in their own scripts)
        self.assertEqual(got, {"ooe:" + k for k in ("blood_skeleton", "werewolf", "ladycat", "black_panther", "nova_skeleton", "mad_butcher", "mad_snatcher", "spear_guard",
                                                    "tin_man", "grave_digger", "invisible_man")})

    def test_a_leap_over_the_player_goes_on(self):
        """Exactly over him "does it look at him" says nothing about left and right: the wolf hung there and jumped back."""
        from hodlib import enemyai, enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        n = dict(SEES=96, RUN_SPEED=180, LEAP_FROM=48, LOSES_YOU=112, CROUCH_FOR=0.3, LEAP_SPEED=420, LEAP_RISE=60, FALL=320, REST_FOR=0.5)
        lua = "\n".join("local %s = %s" % kv for kv in n.items()) + "\n" + ei.script_text("cotm", {"script": ["runs_in_and_leaps.lua"]})
        for start, side in ((21, -1), (-21, 1), (14, -1), (20, -1)):          # (21 and 14 are whole leaps' steps of 7 pixels: there it hits him exactly)
            host = enemyai.SimHost(width=1900.0, x=900.0 + start, player_x=900.0, anim_lengths={i: 20 for i in range(4)}, flyer=False)
            with enemyrun.Session(enemyrun.Script(lua, "enemy", ["run", "leap", "stand", "crouch"], (), ())) as s:
                for _ in range(70):
                    self.assertNotEqual(s.step(host), "DEAD", s.log[-3:])
                    host.physics()
            self.assertGreater((host.x - 900 - start) * side, 140, start)


class Ground(unittest.TestCase):
    """Circle of the Moon's scripts where the floor ends, at walls and on one block, in a made-up room with the game's rules for both (numbers made up)."""
    C, FLOOR = 16, 30                                            # (a cell; the row of the floor)
    MARCH = dict(WALK_SPEED=30, MARCH_STEPS=3, MARCH_FIRST=0.3, MARCH_STAND=0.4, MARCH_GO=0.4)

    def setUp(self):
        from hodlib import enemyrun
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")

    def room(self, high=0, left=0, right=100, wall=None):
        """A floor all along; high: a platform of so many cells from column left to right. wall: solid up to this column."""
        rows = [[3 if r >= self.FLOOR or r >= self.FLOOR - high and left <= c < right or wall is not None and c < wall else 0 for c in range(100)] for r in range(40)]
        return {"cells": rows, "enemy": {"x": 0, "floor": (self.FLOOR - high) * self.C}, "player": {"x": 0, "floor": self.FLOOR * self.C}}

    def play(self, files, n, anims, room, x, player, seconds, shots=(), sees=True, lengths=None, begins=True):
        """player: (x, how far his feet are above the floor of the room), or that at each tick. -> [(x, y, state, which way it looks)], [(second, shot, x)], turns"""
        from hodlib import enemyai, enemyrun
        lua = "\n".join("local %s = %s" % kv for kv in n.items()) + "\n" + ei.script_text("cotm", {"script": files, "at_once": not begins})
        host = enemyai.SimHost(x=float(x), room=room, box=(-8, -40, 8, 0), anim_lengths=lengths or {i: 30 for i in range(len(anims))})
        real = host.ext
        host.ext = lambda i, a: float(sees) if enemyai.EXT_NAMES.get(int(i)) == "sees_player" else real(i, a)
        at = player if callable(player) else lambda t: player
        rows, sent, turns = [], [], 0
        with enemyrun.Session(enemyrun.Script(lua, "enemy", anims, (), shots)) as s:
            for t in range(int(seconds * 60)):
                px, up = at(t)
                host.player = (float(px), self.FLOOR * self.C - up - 20.0)
                before = host.face_dir
                self.assertNotEqual(s.step(host), "DEAD", s.log[-3:])
                host.physics()
                turns += host.face_dir != before
                sent += [(t / 60, ev[1].split(":")[-1], host.x) for ev in host.events if ev[0] == "shoot"]
                began = [anims[ev[1]] for ev in host.events if ev[0] == "anim"]
                host.events = []
                rows.append((host.x, host.y, began[-1] if began else None, host.face_dir))
        return rows, sent, turns

    def test_armours_stay_on_their_platform(self):
        """He stands beyond the edge on the floor below: they march on the spot there, and no dash takes them over it."""
        dash = dict(DASH_SPEED=300, DASH_SLOWER=240, DASH_AFTER=0.05, DASH_FOR=1)
        for files, n, anims, shots in (
                (["marches.lua", "swings.lua"], dict(ATTACK_FOR=0.5), ["walk", "swing"], ()),
                (["marches.lua", "burning_sword.lua"], dict(dash, HOLD=0.2, SWING_FOR=0.2, **{"FIRE_%s%d" % (k, i): 0.1 for k in "XYT" for i in range(1, 7)}), ["walk", "ready", "swing", "dash"], ["fire"] + ["fire %d" % i for i in range(1, 6)]),
                (["marches.lua", "splits_the_ground.lua"], dict(dash, SHOT_AFTER=0.5, ROCK_AHEAD=20, ROCK_GAP=30, ROCK_EVERY=0.1, ATTACK_FOR=1.5), ["walk", "swing"], ["rock", "rock 1"])):
            for side in (-1, 1):
                rows, sent, _ = self.play(files, dict(self.MARCH, **n), anims, self.room(3, 40, 50), 45 * 16, (45 * 16 + side * 150, 0), 25, shots)
                self.assertEqual({round(y) for _, y, _, _ in rows}, {27 * 16}, (files, side))
                self.assertGreater(max(side * (x - 45 * 16) for x, _, _, _ in rows), 55, (files, side))       # (it does come, up to the edge)
                self.assertGreater(sum(a in ("swing", "dash") for _, _, a, _ in rows), 5, (files, side))       # (and strikes there)

    def test_rocks_need_a_floor(self):
        n = dict(self.MARCH, DASH_SPEED=60, DASH_SLOWER=240, DASH_AFTER=0.05, SHOT_AFTER=0.5, ROCK_AHEAD=20, ROCK_GAP=30, ROCK_EVERY=0.1, ATTACK_FOR=1.5)
        play = lambda *a, **k: self.play(["marches.lua", "splits_the_ground.lua"], n, ["walk", "swing"], *a, shots=["rock", "rock 1"], **k)   # noqa: E731
        attacks = lambda rows: sum(a == "swing" for _, _, a, _ in rows)                                                                      # noqa: E731
        rows, sent, _ = play(self.room(), 800, (650, 0), 5)
        self.assertEqual(len(sent), 8 * attacks(rows))                         # (in the open: all of them)
        rows, sent, _ = play(self.room(3, 40, 50), 41 * 16, (500, 0), 5)       # (at the edge)
        self.assertEqual((len(sent), attacks(rows) > 0), (0, True))
        rows, sent, _ = play(self.room(wall=40), 41 * 16, (500, 0), 5)         # (at a wall, he behind it)
        self.assertEqual((len(sent), attacks(rows) > 0), (0, True))
        rows, sent, _ = play(self.room(), 800, (650, 0), 5, sees=False)        # (something stands between them farther off)
        self.assertEqual(len(sent), attacks(rows))

    def test_cats_strike_with_their_back_to_a_wall(self):
        n = dict(STALK_SPEED=30, KEEP_AWAY=72, STEPS=4, STEP_FOR=0.7, TOO_NEAR_X=48, TOO_NEAR_Y=32, CROUCH_FOR=0.25, DASH_SPEED=180, DASH_ENDS=16, DASH_FOR=0.75, SLASH_FOR=0.6,
                 LEAP_SPEED=180, LEAP_RISE=90, FALL=600)
        anims = ["walk", "crouch", "dash", "slash", "leap"]
        for near in (30, 45):
            rows, _, _ = self.play(["stalks_and_dashes.lua"], n, anims, self.room(wall=20), 20 * 16 + 10, (20 * 16 + 10 + near, 0), 60)
            began = [a for _, _, a, _ in rows if a]
            self.assertGreater(began.count("slash"), 8, near)
            self.assertLess(began.count("leap"), 60, near)
        # (in the open it still springs away from who comes too near; and a dash after one who runs off comes to its end)
        rows, _, _ = self.play(["stalks_and_dashes.lua"], n, anims, self.room(), 800, (770, 0), 1)
        self.assertEqual([a for _, _, a, _ in rows if a][0], "leap")
        rows, _, _ = self.play(["stalks_and_dashes.lua"], n, anims, self.room(), 1400, lambda t: (max(20, 1300 - 3 * t), 0), 6)
        first = next(i for i, r in enumerate(rows) if r[2] == "dash")
        self.assertEqual(next(r[2] for r in rows[first + 1:] if r[2]), "slash")
        self.assertAlmostEqual(rows[first][0] - rows[first + 46][0], 0.75 * 180, delta=6)

    def test_no_trembling_on_one_block(self):
        """On a single block, and on a stair one cell deep, there is no way to go: it stands, and doesn't turn round in every frame."""
        soldier = dict(WALK_SPEED=30, FACE_MIN=0.8, FACE_MAX=2, WATCH_MIN=2, WATCH_MAX=3, SEES_X=96, SEES_Y=64, STRIKE_X=24, STRIKE_Y=16, REST=1)
        bear = dict(WALK_SPEED=30, FACE_MIN=2, FACE_MAX=3, WALL_FACE=1, REACH_X=60, REACH_Y=32, LOOK=0.5, LUNGE_FROM=0.2, LUNGE_TO=0.4, LUNGE_SPEED=60, ATTACK_FOR=1)
        stair = self.room()
        for c in range(40, 60):                                              # (it goes up to the right, a cell with each cell)
            for r in range(self.FLOOR - (c - 39), self.FLOOR):
                stair["cells"][r][c] = 3
        stair["enemy"]["floor"] = (self.FLOOR - 6) * 16
        for files, n, anims in ((["skeleton_soldier.lua"], soldier, ["walk", "strike"]), (["plods_and_lunges.lua"], bear, ["walk", "lunge"])):
            for room in (self.room(4, 45, 46), stair):
                for px in (-110, 110):
                    rows, _, turns = self.play(files, n, anims, room, 45 * 16 + 8, (45 * 16 + 8 + px, 0), 20)
                    self.assertLess(turns, 40, (files, px))
                    self.assertLess(max(abs(x - 45 * 16 - 8) for x, _, _, _ in rows), 9, (files, px))
            # (where there is a way it still goes to and fro)
            rows, _, turns = self.play(files, n, anims, self.room(4, 40, 46), 43 * 16, (43 * 16 + 60, 200), 20)
            self.assertGreater(max(r[0] for r in rows) - min(r[0] for r in rows), 40, files)
            self.assertEqual({round(r[1]) for r in rows}, {26 * 16}, files)

    def test_no_shaking_of_those_that_walk_backwards(self):
        """The skeletons that needn't face the way they go: they stand still on one block, and still go to and fro on a platform."""
        walk = dict(WALK_SPEED=30, FACE_MIN=0.8, FACE_MAX=2, STEPS_FIRST=1, LOOK_MIN=0.5, LOOK_MAX=1, LOOK_AGAIN=0.5, SEES_X=10, SEES_Y=10)
        for files, n, anims, shots in ((["keeps_away.lua", "throws_spear.lua"], dict(walk, KEEP_AWAY=64, STEPS_LONG_MIN=1, STEPS_LONG_MAX=2, STEPS_SHORT_MIN=0.5, STEPS_SHORT_MAX=1, THROW_AFTER=0.2, THROW_SPEED=180, HAND_X=0, HAND_Y=0), ["walk", "throw"], ["spear"]),
                                       (["electric_skeleton.lua"], dict(walk, STEPS_MIN=0.5, STEPS_MAX=1, SPARK_AFTER=0.2, CHARGE_FOR=1), ["walk", "charge"], ["bolt"])):
            rows, _, _ = self.play(files, n, anims, self.room(4, 45, 46), 45 * 16 + 8, (45 * 16 + 118, 0), 10, shots)
            self.assertEqual(len({r[0] for r in rows[5:]}), 1, files)
            rows, _, _ = self.play(files, n, anims, self.room(4, 40, 50), 45 * 16, (45 * 16 + 118, 0), 20, shots)
            self.assertGreater(max(r[0] for r in rows) - min(r[0] for r in rows), 20, files)
            self.assertEqual({round(r[1]) for r in rows}, {26 * 16}, files)

    def test_the_hyena_fires_only_at_who_can_see_it(self):
        n = dict(EVERY=3, AIM_FOR=0.5, BULLET_AFTER=0.05, FIRE_FOR=0.5, BULLET_SPEED=480, MOUTH_X=20, MOUTH_Y=-14)

        def where(t):                                                       # (he comes near once, goes far away, up two floors, and comes back)
            return ((700, 0), (300, 0), (700, 260), (700, 0))[min(3, t // 720)]
        _, sent, _ = self.play(["fires_on_a_clock.lua"], n, ["stand", "fire"], self.room(), 800, where, 48, ["bullet"])
        self.assertEqual([sum(a <= t < a + 12 for t, _, _ in sent) > 2 for a in (0, 12, 24, 36)], [True, False, False, True], sent)
        self.assertEqual([t for t, _, _ in sent if 13 < t < 36], [])

    def test_the_wolf_waits_at_an_edge(self):
        """It runs on the spot there; before, it began to run and stopped again sixty times a minute."""
        n = dict(SEES=96, RUN_SPEED=180, LEAP_FROM=48, LOSES_YOU=112, CROUCH_FOR=0.3, LEAP_SPEED=420, LEAP_RISE=60, FALL=320, REST_FOR=0.5)
        rows, _, _ = self.play(["runs_in_and_leaps.lua"], n, ["run", "leap", "stand", "crouch"], self.room(3, 40, 50), 41 * 16, (41 * 16 - 80, 48), 20)
        self.assertLess(sum(a == "run" for _, _, a, _ in rows), 3)
        self.assertEqual({round(y) for _, y, _, _ in rows}, {27 * 16})


ROM = rom_path()
OOE = ds_path()


def part(game):
    """The enemies of a game's book; HOD_PART=2/3: only the second of three parts, to run them side by side."""
    n, of = map(int, os.environ.get("HOD_PART", "1/1").split("/"))
    return list(ei.behaviours(game)["enemies"])[n - 1::of]


def shown(anim, time, fps):
    """The frames an animation shows for so many ticks, as the game counts: the picture first, then the clock; one that goes round starts over a
    tick before its end, one that plays once stays at its last."""
    keys, out, at, whole = anim["keys"], [], 0.0, sum(n for _, n in anim["keys"])
    for _ in range(math.ceil(time * fps / 60)):
        left = min(int(at + 1e-6), whole - 1)
        for frame, n in keys:
            if left < n:
                break
            left -= n
        out.append(frame)
        at += 60 / fps
        if at >= whole - 1 - 1e-6:
            at = 0.0 if anim["loop"] else whole - 1.0
    return out


class PicturesStay(unittest.TestCase):
    """What stays at its last picture in its own game does here too, instead of beginning again."""
    def test_a_shot_is_held_until_it_is_gone(self):
        own = {"anims": [{"name": "stand", "keys": [[0, 9]], "loop": True}, {"name": "flame", "keys": [[1, 17], [2, 34]], "loop": False},
                         {"name": "long", "keys": [[3, 4], [4, 500]], "loop": True}, {"name": "other", "keys": [[1, 5], [2, 5]], "loop": True}],
               "shots": [{"name": "flame", "anim": 1, "life": 1.1}, {"name": "later", "anim": 1, "life": 2.0}, {"name": "long", "anim": 2, "life": 1.0},
                         {"name": "other", "anim": 3, "life": 1.0}]}
        was = json.loads(json.dumps(own))
        new = ei.held(own, [0, 2])
        self.assertEqual([a["keys"] for a in new["anims"]], [[[0, 9]], [[1, 17], [2, 109]], [[3, 4], [4, 500]], [[1, 5], [2, 5]]])   # (as long as the longest shot with it)
        self.assertEqual((own, new["shots"]), (was, was["shots"]))
        for fps in (30, 60, 120):
            seen = shown(dict(new["anims"][1], loop=True), 120 + 2, fps)              # (a shot's always goes round)
            self.assertEqual(seen, sorted(seen), fps)
            self.assertNotEqual(shown(dict(was["anims"][1], loop=True), 66, fps), sorted(shown(dict(was["anims"][1], loop=True), 66, fps)), fps)

    def test_the_books_held_shots(self):
        for game in ("cotm", "ooe"):
            for key, entry in ei.behaviours(game)["enemies"].items():
                self.assertLessEqual(set(entry.get("held", ())), set(entry["shots"]), key)
                self.assertFalse({ei.picture(entry, n) for n in entry.get("held", ())} & set(entry["anims"]), key)   # (its body shows none of them)

    @unittest.skipUnless(OOE, "no Order of Ecclesia ROM here")
    def test_the_werewolfs_flame_stays_upright(self):
        from hodlib import dumps, ooe_enemies
        with contextlib.closing(dumps.open_dump(OOE, "nds-rom")) as d:
            rom = ooe_enemies.Rom(d)
            data = ooe_enemies.read(rom, "ooe:werewolf")
            own = ei.make(data, rom)["own"]
        shot = next(s for s in own["shots"] if s["name"] == "flame")
        anim, last = own["anims"][shot["anim"]], own["anims"][shot["anim"]]["keys"][-1][0]
        read = next(a["keys"] for a in data["anims"] if a["number"] == next(s["anim"] for s in data["shots"] if s["name"] == "flame"))
        self.assertEqual(anim["keys"][:-1], [list(k) for k in read[:-1]])
        for fps in (30, 60, 120):
            seen = shown(dict(anim, loop=True), shot["life"] * 60 + 2, fps)
            self.assertEqual(set(seen[seen.index(last):]), {last}, fps)


class Imports:
    """What both games' tests do with each enemy of a book."""
    def imports(self, key, data, places):
        from hodlib import enemylib, scriptenemies
        e = ei.make(data, places)
        left = e.pop("left_out")
        e = enemylib.validate(dict(e, id="abcde", version=1, kind="own", base="own", own=dict(e["own"], name=enemylib.clone_name("abcde"), stem="abcde")))
        self.assertEqual(e.get("ai_error"), None)
        d = scriptenemies.describe(e)
        self.assertEqual(d["lua"], e["ai"]["lua"])
        if data.get("death"):
            self.assertEqual(d["own"]["anims"][d["own"]["death_anim"]]["name"], "die")
        self.runs(d, e)
        return left

    def knows_shots(self):
        from hodlib import toolcaps
        real = toolcaps.has_feature
        toolcaps.has_feature = lambda name, exe=None: name in ("script-enemies", "enemy-shot-fall", "enemy-death-anim", "enemy-lets-go")
        self.addCleanup(setattr, toolcaps, "has_feature", real)
    def runs(self, d, e):
        """It lives a minute in the preview's room with the names the game knows (the checker can't see a name in a variable)."""
        from hodlib import enemyai, enemyrun
        from hodlib.scratch import scriptkind
        if not enemyrun.available():
            self.skipTest("no script runner (tools/enemyrun/build.cmd)")
        shots, seen = [s["name"] for s in d["own"]["shots"]] if d["own"].get("shots") else [], set()
        ways = {n: b for n in shots for b in shots if n.startswith(b + " ") and sum(x.startswith(b + " ") for x in shots) > 8}      # (one shot that points many ways: one of them is enough)
        with enemyrun.Session(enemyrun.Script(d["lua"], "enemy", scriptkind.anim_names(d["own"]), [s["name"] for s in e.get("sounds") or ()], shots, limits=d["own"].get("limits"), lets_go=[r["name"] for r in d["own"].get("lets_go") or ()], parts=d["own"].get("parts"))) as s:
            for n, (x, up) in enumerate(((60.0, 0), (150.0, 0), (60.0, 90), (150.0, -90)) + ((100.0, 0), (60.0, 0)) * 6):
                if n >= 4 and seen == set(shots) - set(ways):       # (an attack that chance brings seldom: a few more half minutes)
                    break
                host = enemyai.SimHost(width=1900.0, x=160.0, player_x=x, anim_lengths={i: 30 for i in range(40)}, flyer=False)
                host.player = (x, -20.0 - up)
                host.seed = 7919 * (n + 1)
                host.hp = 100 if n < 4 else 40          # (what it does only when it is badly hurt)
                host.hard = n >= 4 and n % 3 == 2       # (and only on Hard: the Axe Knight's bow)
                host.part_rows = d["own"].get("parts") or ()
                for t in range(1800):
                    for i in range(len(host.part_state())):       # (each of its parts is struck now and then)
                        if (t * 7 + i * 131 + n) % 997 == 0:
                            host.strike_part(i, 10 if (t + i) % 2 else 100)
                    host.struck = n % 2 == 1 and t % 397 == 396             # (a blow now and then: the Owl's feathers)
                    self.assertNotEqual(s.step(host), "DEAD", s.log[-6:])
                    host.physics()
                    fired = {ev[1].split(":")[-1] for ev in host.events if ev[0] == "shoot"}
                    self.assertLessEqual(fired, set(shots))
                    seen |= {ways.get(n, n) for n in fired}
                    host.events = []
            for far in ((-3000.0, 0), (3000.0, 0), (0, 3000.0), (0, -3000.0)):   # (a player who runs, falls or is replaced by one far away, at any time)
                host = enemyai.SimHost(width=9000.0, x=4500.0, player_x=4400.0, anim_lengths={i: 30 for i in range(40)}, flyer=False)
                host.part_rows = d["own"].get("parts") or ()
                for t in range(1800):
                    host.player = (4400.0, -20.0) if t // 97 % 2 == 0 else (4400.0 + far[0], -20.0 + far[1])
                    self.assertNotEqual(s.step(host), "DEAD", s.log[-6:])
                    host.physics()
                    host.events = []
        self.assertEqual(seen, set(shots) - set(ways))              # (and it fires each of its shots)


@unittest.skipUnless(OOE, "no Order of Ecclesia ROM here")
class TheDsRom(Imports, unittest.TestCase):
    def test_every_enemy_of_the_book_imports(self):
        from hodlib import dumps, ooe_enemies
        self.knows_shots()
        with contextlib.closing(dumps.open_dump(OOE, "nds-rom")) as d:
            rom = ooe_enemies.Rom(d)
            for key in part("ooe"):
                with self.subTest(key):
                    self.imports(key, ooe_enemies.read(rom, key), rom)

    def test_sounds_the_readers_room_never_hears(self):
        from hodlib import dumps, ooe_enemies
        with contextlib.closing(dumps.open_dump(OOE, "nds-rom")) as d:
            rom = ooe_enemies.Rom(d)
            made = {k: ei.make(ooe_enemies.read(rom, "ooe:" + k), rom) for k in ("grave_digger", "blood_skeleton", "sea_stinger", "invisible_man")}
            data, entry = ooe_enemies.read(rom, "ooe:grave_digger"), ei.behaviours("ooe")["enemies"]["ooe:grave_digger"]
            kick = entry["also_heard"][0]
            hit = next(s for s in data["sounds"] if ei.NOT_ITS_OWN.match(s["name"]))
            for wrong in (dict(kick, name="SAR_EN_UNDTK_NONE"), dict(kick, number=kick["number"] + 1), dict(kick, number=0x11000FFF), {"name": hit["name"], "number": hit["number"]}):
                with self.assertRaisesRegex(ei.ImportProblem, "no sound of its own"):
                    ei.complete(data, dict(entry, also_heard=[wrong]), rom)
        for k, name in (("grave_digger", "KICK"), ("blood_skeleton", "RSCRT_OUT"), ("sea_stinger", "DROP"), ("invisible_man", "FUKU")):
            self.assertEqual(len([s for s in made[k]["sounds"] if s["name"].endswith(name)]), 1, k)
        self.assertTrue(made["blood_skeleton"]["own"]["sound_on"]["death"].endswith("RSCRT_OUT"))
        lua = made["grave_digger"]["ai"]["lua"]
        self.assertEqual([lua.count("  %s = {{0.7, \"SAR_EN_UNDTK_KICK\"}}" % n) for n in ("butt", "butt_sh")], [1, 1])

    def test_the_nova_skeletons_beam_hurts_where_it_is_seen(self):
        """To both sides and at every frame rate: what hurts lies within the beam as it is drawn at that moment and is as long as it, and nothing hurts once it thins away."""
        from hodlib import dumps, ooe_enemies
        with contextlib.closing(dumps.open_dump(OOE, "nds-rom")) as d:
            rom = ooe_enemies.Rom(d)
            own = ei.make(ooe_enemies.read(rom, "ooe:nova_skeleton"), rom)["own"]
            srcs = ownrom.open_sources(own, rom.files)
            shot = next(s for s in own["shots"] if s["name"] == "beam")
            steps = []
            for i, ticks in own["anims"][shot["anim"]]["keys"]:
                f = own["frames"][i]
                img, pivot = ownrom.draw(srcs, {"parts": [p for p in f["rom"]["parts"] if "alpha" in p]}, 0)      # (the beam, without the spots in it)
                rows, columns = (img[..., 3] > 0).any(axis=1).nonzero()[0], (img[..., 3] > 0).any(axis=0).nonzero()[0]
                seen = [columns[0] - pivot[0], rows[0] - pivot[1], columns[-1] + 1 - pivot[0], rows[-1] + 1 - pivot[1]]
                steps += [(seen, [[b[k] - f["pivot"][k % 2] for k in range(4)] for b in f["boxes"]])] * ticks
        self.assertEqual((len(steps), round(shot["life"] * 60)), (64, 64))
        whole, thins = steps[20][0][3] - steps[20][0][1], []
        for rate in (30, 60, 120):
            for n in range(64 * rate // 60):
                seen, boxes = steps[n * 60 // rate]
                thins += [n * 60 // rate] if n > rate // 2 and seen[3] - seen[1] < whole else []
                for side in (1, -1):                         # (it looks left; to the right the game mirrors both)
                    (a, up, b, down), *hurts = [q if side > 0 else [-q[2], q[1], -q[0], q[3]] for q in [seen] + boxes]
                    tip, hands = (a, b) if side > 0 else (b, a)
                    with self.subTest(rate=rate, n=n, side=side):
                        self.assertEqual(len(hurts), n * 60 // rate < 48)
                        for x0, y0, x1, y1 in hurts:
                            far, near = (x0, x1) if side > 0 else (x1, x0)
                            self.assertTrue(0 <= (far - tip) * side <= 3, (seen, hurts))              # (never beyond its tip)
                            self.assertTrue(0 <= (near - hands) * side <= 3, (seen, hurts))           # (at its hands three pixels more, as in the original)
                            self.assertTrue(up <= y0 and y1 <= down, (seen, hurts))
        self.assertIn(min(thins), (49, 50))                  # (at once after the last moment it hurts; every second one is seen at 30)

    def test_the_tin_man_stands_where_he_stood_with_his_smoke(self):
        """What is laid beside a picture moves neither the picture nor its boxes: his turn as the reader has it, and as ours has it with the smoke."""
        from hodlib import dumps, ooe_enemies
        with contextlib.closing(dumps.open_dump(OOE, "nds-rom")) as d:
            rom = ooe_enemies.Rom(d)
            data = ooe_enemies.read(rom, "ooe:tin_man")
            own = ei.make(data, rom)["own"]
            srcs = ownrom.open_sources(own, rom.files)

            def seen(f, parts):                              # (the body alone: its picture and boxes from his point)
                img, pivot = ownrom.draw(srcs, {"parts": parts} if parts else f["rom"], f["palette"])
                at = pivot if parts else f["pivot"]
                return -at[0], -at[1], img.shape
            bare = [(i, t) for i, ticks in next(a for a in data["anims"] if a["number"] == 6)["keys"] for t in range(ticks)]
            ours = [i for i, ticks in next(a for a in own["anims"] if a["name"] == "turn")["keys"] for _ in range(ticks)]
            self.assertEqual(len(bare), len(ours))
            for (i, _), n in zip(bare, ours):
                f, g = data["frames"][i], own["frames"][n]
                self.assertEqual(seen(f, None), seen(g, [p for p in g["rom"]["parts"] if p["src"] == "body"]))
                self.assertEqual([[b[k] - g["pivot"][k % 2] for k in range(4)] for b in g["boxes"]], [list(b) for b in (f["body"], f["attack"]) if b])

    def test_what_turns_and_what_is_carried(self):
        from hodlib import dumps, ooe_enemies
        with contextlib.closing(dumps.open_dump(OOE, "nds-rom")) as d:
            rom = ooe_enemies.Rom(d)
            made = {k: ei.make(ooe_enemies.read(rom, "ooe:" + k), rom)["own"] for k in ("grave_digger", "spear_guard", "curse_diva", "stone_rose", "bugbear", "polkir")}

        def shown(who, name):
            own = made[who]
            a = next(a for a in own["anims"] if a["name"] == name)
            return [(own["frames"][i], ticks) for i, ticks in a["keys"]]

        def of(who, shot):
            return shown(who, made[who]["anims"][next(s["anim"] for s in made[who]["shots"] if s["name"] == shot)]["name"])
        # the Grave Digger's shovel: behind him, and all else of the picture as without it
        for name in [a["name"] for a in made["grave_digger"]["anims"] if a["name"].endswith("_sh")]:
            bare, armed = shown("grave_digger", name[:-3]), shown("grave_digger", name)
            self.assertEqual([t for _, t in bare], [t for _, t in armed], name)
            for (b, _), (f, _) in zip(bare, armed):
                *body, shovel = [p["frame"] for p in f["rom"]["parts"]]
                self.assertEqual((set(body), shovel), ({b["rom"]["frame"]}, 80), name)       # (a body of several palettes stays in its pieces)
                self.assertEqual(len(b["boxes"]), len(f["boxes"]), name)
                for x, y in zip(b["boxes"], f["boxes"]):         # (from its point, the same boxes)
                    self.assertEqual([x[k] - b["pivot"][k % 2] for k in range(4)], [y[k] - f["pivot"][k % 2] for k in range(4)], name)
        self.assertEqual([len(f["rom"]["parts"]) for f, _ in shown("grave_digger", "throw")], [2] * 8 + [1] * 3)
        # each step of these is turned further, and hurts at the same place
        for who, shot, turns in (("grave_digger", "shot272418", 20), ("spear_guard", "spear", 8), ("stone_rose", "stone seed", 14), ("polkir", "star", 17)):
            got = [f for f, _ in of(who, shot)]
            self.assertGreaterEqual(len({f["rom"]["parts"][0]["turn"] for f in got}), turns, (who, shot))
            self.assertEqual(len({tuple(b[k] - f["pivot"][k % 2] for k in range(4)) for f in got for b in f["boxes"]}), 1, (who, shot))
        ball = of("bugbear", "shot240bb0")                        # (the Bugbear's lightning lies still in its claw, and hurts until the next one comes)
        self.assertEqual({f["rom"]["parts"][0]["turn"] for f, _ in ball}, {0})
        self.assertEqual([(ticks, [[b[k] - f["pivot"][k % 2] for k in range(4)] for b in f["boxes"]]) for f, ticks in ball], [(3, [[-9, 5, 9, 23]])] * 8 + [(6, [])])
        self.assertEqual(len(made["bugbear"]["shots"]), 1)
        self.assertEqual({s.get("sound") for s in made["bugbear"]["shots"]}, {"SAR_EN_BBARE_ELEC"})
        self.assertEqual([f["rom"]["parts"][0]["flip"][0] for f, _ in of("curse_diva", "shot2832a0 back")], [True] * 7)
        self.assertEqual([f["rom"]["frame"] for f, _ in of("curse_diva", "shot2832a0")], [f["rom"]["parts"][0]["frame"] for f, _ in of("curse_diva", "shot2832a0 back")])
        for who, own in made.items():                            # (a shot beside another one is the same but for its picture)
            for s in own["shots"]:
                base = next(b for b in own["shots"] if s["name"] == b["name"] or s["name"].startswith(b["name"] + " "))
                self.assertEqual({k: v for k, v in s.items() if k not in ("name", "anim")}, {k: v for k, v in base.items() if k not in ("name", "anim")}, (who, s["name"]))

    def test_by_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = ei.import_to(OOE, ["ooe:skull_spider"], tmp)
            self.assertEqual([(k, os.path.isfile(p)) for k, _, p, _ in got], [("ooe:skull_spider", True)])
            with self.assertRaisesRegex(ei.ImportProblem, "one game at a time"):
                ei.import_to(OOE, ["ooe:owl", "cotm:skeleton"], tmp)

    def test_from_the_window(self):
        """From the files the picture table keeps on the PC, without the ROM: that is all the Enemy Maker's window has."""
        if "code" not in ownrom.table("ooe"):
            self.skipTest("the picture table doesn't name the game's code yet: no import from the window")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(enemylib, "LIB", os.path.join(tmp, "lib")), \
                mock.patch.object(ownrom, "data_dir", lambda: os.path.join(tmp, "data")), mock.patch.dict(os.environ, {"HOD_IMPORT_ALL": "1"}):
            os.makedirs(enemylib.LIB)
            ownrom.take_table(ownrom.table("ooe"), OOE)
            for name in ("skull_spider", "owl"):                    # (the owl's code is in an overlay of its own)
                e, _ = ei.into_library("ooe", name)
                self.assertTrue(e["name"].endswith(" (OoE)"), e["name"])
                self.assertEqual(enemylib.load(e["id"])["own"]["rom"]["enemy"], name)
            # whom it lets go comes along, once; another enemy with the same pictures isn't taken for it
            self.assertEqual(ei.into_library("ooe", "owl")[0]["name"], "Owl (OoE) 2")
            knight, _ = ei.into_library("ooe", "owl_knight")
            owls = {x["name"]: x["uuid"] for x in enemylib.list_all() if x["own"]["rom"]["enemy"] == "owl"}
            self.assertEqual(set(owls), {"Owl (OoE)", "Owl (OoE) 2", "Owl Knight's Owl (OoE)"})
            self.assertEqual([(r["name"], r["enemy"]) for r in knight["own"]["lets_go"]], [("owl", owls["Owl Knight's Owl (OoE)"])])
            again, _ = ei.into_library("ooe", "owl_knight")
            self.assertEqual(again["own"]["lets_go"], knight["own"]["lets_go"])
            self.assertEqual(sum(x["own"]["rom"]["enemy"] == "owl" for x in enemylib.list_all()), 3)
            self.assertNotIn("ooe:owl_knight_owl", ei.ready("ooe").values())       # (it is no enemy to pick: it comes with its knight)


@unittest.skipUnless(ROM, "no Circle of the Moon ROM here")
class TheRom(Imports, unittest.TestCase):
    def test_every_enemy_of_the_book_imports(self):
        from hodlib import cotm_enemies
        self.knows_shots()
        with open(ROM, "rb") as f:
            rom = cotm_enemies.Rom(f.read())
        for key in part("cotm"):
            with self.subTest(key):
                self.assertTrue(self.imports(key, cotm_enemies.read(rom, key), rom.data))

    def test_by_command(self):
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            got = ei.import_to(ROM, ["cotm:skeleton", "cotm:will_o_the_wisp"], tmp)
            self.assertEqual(len({p for _, _, p, _ in got}), 2)
            for _, _, p, _ in got:
                with zipfile.ZipFile(p) as z:                        # (nothing of the game in it: text only, no picture, no sound)
                    self.assertEqual([n for n in z.namelist() if not n.endswith((".json", ".txt"))], [])

    def test_from_the_window(self):
        """Every enemy of the book is one of the picker's; importing one makes a library enemy that can be read again."""
        from hodlib import enemylib
        from hodlib.scratch import ownrom
        with mock.patch.dict(os.environ, {"HOD_IMPORT_ALL": ""}):          # (players: only what was seen in the game)
            self.assertEqual({k for g in ("cotm", "ooe") for k in ei.ready(g).values()}, set(ei.seen()))
            with mock.patch.object(ei, "seen", lambda: {"cotm:grizzly": "a test"}):
                self.assertEqual(ei.ready("cotm"), {"grizzly": "cotm:grizzly"})
        self.assertEqual([k for k in ei.seen() if k not in ei.behaviours(k.split(":")[0])["enemies"]], [])
        self.assertNotIn("test room", " ".join(ei.left_out({"stats": {}, "missing": ["anims: frames 3 of its pictures never showed in the test room"]})))
        self.enterContext(mock.patch.dict(os.environ, {"HOD_IMPORT_ALL": "1"}))
        t, ready = ownrom.table("cotm"), ei.ready("cotm")
        self.assertEqual(set(ready.values()), set(ei.behaviours("cotm")["enemies"]))
        self.assertEqual([i for i in ready if not any(e["id"] == i for e in t["enemies"])], [])
        self.assertEqual(ei.ready("por"), {})                       # (no book: looks only)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(enemylib, "LIB", os.path.join(tmp, "lib")), \
                mock.patch.object(ownrom, "data_dir", lambda: os.path.join(tmp, "data")):
            os.makedirs(enemylib.LIB)
            with self.assertRaises(ownrom.RomNeeded):
                ei.into_library("cotm", "will_o_the_wisp")
            ownrom.take_table(t, ROM)
            seen = []
            e, left = ei.into_library("cotm", "will_o_the_wisp", {"strength": "own"}, lambda done, steps: seen.append((done, steps)))
            self.assertTrue(seen and left)
            two, _ = ei.into_library("cotm", "will_o_the_wisp")
            self.assertEqual((e["name"], two["name"]), ("Will o' the Wisp (CotM)", "Will o' the Wisp (CotM) 2"))
            book = ei.behaviours("cotm")
            book["enemies"]["cotm:will_o_the_wisp"]["also"] = ["sotn"]
            with mock.patch.object(ei, "behaviours", lambda game: book):
                self.assertEqual(ei.tagged("cotm", "cotm:will_o_the_wisp"), "CotM/SotN")     # (the same in two games: one entry, both tags)
            self.assertNotEqual((e["id"], e["uuid"], e["own"]["name"]), (two["id"], two["uuid"], two["own"]["name"]))
            self.assertNotEqual(e["hp"], two["hp"])                 # (as in its own game, and like HoD's)
            again = enemylib.load(e["id"])
            self.assertEqual((again["ai"]["lua"], again["own"]["rom"]["enemy"]), (e["ai"]["lua"], "will_o_the_wisp"))
            with self.assertRaisesRegex(ei.ImportProblem, "isn't written yet"):
                ei.into_library("cotm", "medusa_head")

            def stop(done, steps):
                raise KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                ei.into_library("cotm", "skeleton", None, stop)
            self.assertEqual(len(enemylib.list_all()), 2)           # (stopped: nothing is left behind)

    def test_places(self):
        with open(ROM, "rb") as f:
            rom = f.read()
        self.assertEqual(hashlib.sha1(rom).hexdigest(), cotm_gfx.COTM_SHA1)
        for key, e in ei.behaviours("cotm")["enemies"].items():
            v = ei.numbers(rom, e, {n: [[0, 5]] * 20 for n in [*e["anims"], *e["shots"]]})
            for n in v:
                if isinstance(v[n], list):
                    self.assertTrue(any(v[n]), (key, n))
                    continue
                if n.endswith("_MIN"):
                    self.assertLess(v[n], v[n[:-4] + "_MAX"], (key, n))
                if "_Y" not in n and not n.endswith("_DOWN"):          # (a height may be 0, and how fast a beam goes down)
                    self.assertNotEqual(v[n], 0, (key, n))


if __name__ == "__main__":
    unittest.main()
