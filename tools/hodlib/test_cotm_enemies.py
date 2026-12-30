"""Circle of the Moon's enemies as data (hodlib/cotm_enemies.py): made-up bytes for the tables; with the player's own ROM
(HOD_COTM_ROM, work/cotm_rom/*.gba or the .zip beside the checkout) the real ones, checked by number and hash. Nothing of
the game stands here."""
import glob
import hashlib
import json
import math
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import cotm_enemies as ce, cotm_gfx as cg, dumps, enemy_watch as ew  # noqa: E402


def find_rom():
    p = os.environ.get("HOD_COTM_ROM")
    if p:
        return p
    d = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for up in (d, os.path.dirname(os.path.dirname(os.path.dirname(d)))):
        for q in (os.path.join("work", "cotm_rom", "*.gba"), "Castlevania - Circle of the Moon (USA).zip"):
            got = glob.glob(os.path.join(glob.escape(up), q))
            if got:
                return got[0]
    return None


ROM = find_rom()


def digest(v):
    if isinstance(v, dict) and "death" in v:             # (its death has a test of its own: test_how_it_dies)
        v = dict({k: x for k, x in v.items() if k != "death"}, missing=[m for m in v["missing"] if not m.startswith("death: ")])
    return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()


class Lists(unittest.TestCase):
    def test_names_and_actors(self):
        self.assertEqual(len(ce.NAMES), ce.ROWS)
        self.assertEqual(len(ce.KEYS), ce.ROWS, "two enemies with one key")
        self.assertEqual(sorted(ce.ACTORS), list(range(ce.ROWS - 1)))
        self.assertEqual(len(set(ce.ACTORS.values())), len(ce.ACTORS))
        for k in ("cotm:skeleton", "cotm:skeleton_soldier", "cotm:will_o_the_wisp"):
            self.assertIn(k, ce.KEYS)
        self.assertEqual((ce.COPY_OF[114], ce.COPY_OF[137], ce.COPY_OF[140]), (6, 80, 75))

    def test_unknown_enemy_and_wrong_rom(self):
        for bad in ("cotm:nobody", -1, ce.ROWS, None, True):
            with self.assertRaises(ce.CotmEnemyError):
                ce._row(bad)
        with self.assertRaises(ce.CotmEnemyError):
            ce.Rom(bytes(8 << 20))


class MadeUp(unittest.TestCase):
    """The tables, over a made-up ROM."""

    def rom(self):
        b = bytearray(8 << 20)
        struct.pack_into("<HhhhIHHHH", b, ce.STATS + 20 * 6, 0x12, 5, 6, 7, 70000, 3, 250, 0, 9)
        struct.pack_into("<20h", b, ce.ATTACKS + 40 * 6, 0, 1, 0x21, 40, *([0x12, 30] * 7), 0, 0)
        for r in range(ce.ROOM_COUNT):
            struct.pack_into("<I", b, ce.ROOMS + 28 * r, cg.BASE + 0x200000)
        struct.pack_into("<hhHHHH", b, 0x200000, 0, 0, 0, 0, 0, 0x8000)
        struct.pack_into("<I", b, ce.ROOMS + 28 * 3, cg.BASE + 0x200100)
        for k, rec in enumerate(((16, 32, 0xC3, 4, 0, 0x2100), (9, 9, 0x55, 0, 0, 0x1000), (0, 0, 0, 0, 0, 0x8000))):
            struct.pack_into("<hhHHHH", b, 0x200100 + 12 * k, *rec)
        struct.pack_into("<H", b, ce.ROOMS + 28 * 5 + 0x14, 0xB8)
        r = ce.Rom.__new__(ce.Rom)
        r.data, r.release = bytes(b), "AAME"
        return r

    def test_entry(self):
        e = ce.catalogue(self.rom())[6]
        self.assertEqual((e["key"], e["stats"]["hp"], e["stats"]["attack"], e["stats"]["defence"], e["stats"]["exp"]),
                         ("cotm:skeleton", 5, 6, 7, 70000))
        self.assertEqual(e["stats"]["element"], "ice")
        self.assertEqual([(a["element"], a["power"]) for a in e["attacks"]], [("fire", 40), ("ice", 30)])
        self.assertEqual(e["drops"], [{"item": 3, "chance": 0.025}])

    def test_places(self):
        self.assertEqual(ce.places(self.rom()), {0xC3: [{"room": 3, "x": 16, "y": 32, "variant": 4}],
                                                 0xB8: [{"room": 5, "x": None, "y": None, "variant": 0}]})

    def test_fall(self):
        path = [(0, 0.25 * k * (k - 1) / 2 - 3 * k) for k in range(30)]
        self.assertEqual(ew.fall([{"path": path}]), 0.25)
        self.assertEqual(ew.fall([{"path": [(2 * k, 0) for k in range(30)]}]), 0)
        self.assertIsNone(ew.fall([]))
        self.assertIsNone(ew.fall([{"path": [(k, 8 * math.sin(k / 3)) for k in range(60)]}]), "a wave is no fall")
        self.assertIsNone(ew.fall([{"path": path}, {"path": [(k, 0) for k in range(30)]}]), "two that do not agree")
        self.assertIsNone(ew.fall([{"path": [(4 * k - 0.05 * k * k, -k) for k in range(30)]}]), "one that slows down")
        self.assertIsNone(ew.fall([{"path": [(k, -0.02 * k * k) for k in range(30)]}]), "one that rises faster and faster")
        flat = [(3 * k, 5) for k in range(20)]
        self.assertEqual(ew.fall([{"path": flat + [flat[-1]] * 20}]), 0, "a straight one that stops")
        self.assertEqual(ew.fall([{"path": [flat[0]] * 12 + flat}]), 0, "one that waits first")
        self.assertIsNone(ew.fall([{"path": flat + [(57 + 6 * k, 5) for k in range(1, 20)]}]), "one that speeds up on its way")
        stopped = path + [path[-1]] * 40
        self.assertEqual(ew.fall([{"path": stopped}]), 0.25, "its end does not count")


class Shots(unittest.TestCase):
    """What a shot does when it meets somebody, and how long it lives, in a made-up test room: one shot from tick 20 on, that the original's edge takes away."""
    KIND = 7

    class Room:
        """fly: (speed to the left, how much faster it falls each tick); life: its own time; touch, blow: what these do ("end", "pass", or "breaks": it stands
        there for ten more ticks and still hurts); soft: a weapon can hit it."""
        fly, life, touch, blow, soft, margin = (3, 0), 1000, "pass", "pass", False, 65

        def __init__(self, x=160, player=60, floor=160, player_y=0, seed=1):
            self.x, self.y, self.player, self.floor, self.body, self.t, self.actors, self.age, self.fast, self.left, self.met, self.cage, self.open, self.power = \
                float(x), floor - 20.0, player, floor, False, 0, [], 0, 0.0, None, [], None, False, 0

        def stand_in(self, body):
            self.body = body

        def strike(self, power):
            self.power = power

        def kind_of(self, p):
            return Shots.KIND

        def hit_by(self, kind):
            return self.met.pop() if self.met else None

        def tick(self):
            self.t += 1
            if self.t == 20:
                self.actors = [1]
            if not self.actors:
                return
            self.age += 1
            did = self.blow if self.power and self.soft else None
            self.power = 0
            if self.left is None:
                self.fast += self.fly[1]
                self.x, self.y = self.x - self.fly[0], self.y + self.fast
                if self.body and abs(self.x - self.player) < 6:
                    self.met, did = [1], self.touch
            else:
                self.left -= 1
            if did in ("end", "breaks"):
                self.left = 1 if did == "end" else 10
            wall = self.cage and max(abs(self.x - self.cage[0]), abs(self.y - self.cage[1])) > self.cage[2]
            if self.left == 0 or self.age > self.life or wall or self.x < -self.margin or self.y > 160 + self.margin:
                self.actors = []

        def look(self):
            return [{"at": 1, "actor": Shots.KIND, "x": self.x, "y": self.y, "boxes": [{"hits": True, "hittable": self.soft}]}] if self.actors else []

    def ask(self, **k):
        room = type("Room_", (self.Room,), k)
        return ew.shot_ends(room, self.KIND), ew.shot_struck(room, self.KIND), ew.shot_lives(room, self.KIND)

    def test_one_that_is_over_by_itself(self):
        """A spark stands for 20 ticks and hurts: that it is gone soon after it touched him is not his doing."""
        self.assertEqual(self.ask(fly=(4, 0), life=20)[:2], ("pass", "pass"))
        self.assertEqual(self.ask(fly=(4, 0), life=20, touch="end")[0], "end")
        self.assertEqual(self.ask(fly=(4, 0), life=40, touch="breaks")[0], "end")             # (a rock that still hurts while it breaks)

    def test_a_weapon(self):
        self.assertEqual(self.ask(touch="end")[:2], ("end", "pass"))                          # (it ends at him, but nothing can strike it)
        self.assertEqual(self.ask(soft=True, blow="end")[:2], ("pass", "end"))
        self.assertEqual(self.ask(soft=True)[1], "pass")                                      # (hit, it goes on all the same)

    def test_the_screens_edge_is_no_end(self):
        """The original takes a shot away 65 pixels outside its small screen; here it lives until it has left HoD's."""
        life, walls, leaves = self.ask()[2]
        self.assertEqual((walls, leaves), ("end", True))
        self.assertLessEqual(abs(life - 385 / 3), 2)
        self.assertEqual(self.ask(life=30)[2], (30, "end", False))
        self.assertEqual(self.ask(life=66)[2][0::2], (66, False))                             # (over by itself, where it happens to be outside)
        life, _, leaves = self.ask(fly=(0.5, 0.1))[2]                                         # (one that falls out below: 245 pixels, faster and faster)
        self.assertTrue(leaves)
        self.assertLessEqual(abs(life - (2 * 245 / 0.1) ** 0.5), 2)


@unittest.skipUnless(ROM, "no Circle of the Moon ROM here")
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = dumps.open_dump(ROM, "gba-rom")
        try:
            cls.rom = ce.Rom(d)
        finally:
            d.close()

    # (each enemy is read once for all the tests that look at it; test_the_same_twice reads anew)
    def read(self, key):
        return self.kept(ce.read, key)

    def enemy(self, key):
        return self.kept(ce.enemy, key)

    def kept(self, what, key):
        if (what, key) not in KEPT:
            KEPT[what, key] = what(self.rom, key)
        return KEPT[what, key]

    def test_every_number(self):
        self.assertEqual(digest(ce.catalogue(self.rom)), CATALOGUE)
        self.assertEqual(digest(sorted(ce.places(self.rom).items())), PLACES)

    def test_the_three_of_the_first_proof(self):
        for key, want in READ.items():
            d = self.read(key)
            json.dumps(d)
            for f in ("stands", "flies", "touch", "rom"):
                self.assertIsNotNone(d[f], (key, f))
            for a in d["anims"]:
                self.assertTrue(all(0 <= f < len(d["frames"]) and n > 0 for f, n in a["keys"]), key)
            self.assertEqual(digest(d), want, key)

    def test_walls_and_floors(self):
        """What a shot does there is tried out: the Skeleton's bone falls through, the Bomber's bomb ends."""
        for key, want in (("cotm:skeleton", "pass"), ("cotm:skeleton_bomber", "end")):
            row = ce.KEYS[key]
            shot = {"cotm:skeleton": 0xC5, "cotm:skeleton_bomber": 0xC8}[key]
            self.assertEqual(ew.shot_lives(lambda **k: ce.Stage(self.rom, ce.ACTORS[row], row, **k), shot)[1], want, key)

    def test_what_ends_a_shot(self):
        """At him, by a weapon, and whether only the screen's edge ends it: the shots of the enemies players can import."""
        for key, shot, want in (("cotm:skeleton", "bone", ("end", "end", True)), ("cotm:skeleton_spear", "spear", ("pass", "pass", True)), ("cotm:electric_skeleton", "bolt", ("pass", "pass", False)),
                                ("cotm:wind_armor", "wind", ("pass", "pass", False)), ("cotm:earth_armor", "rock", ("pass", "pass", False)), ("cotm:ice_armor", "ice", ("end", "end", True)),
                                ("cotm:stone_armor", "rock", ("end", "end", True)), ("cotm:dark_armor", "dark", ("end", "pass", False)), ("cotm:flame_armor", "fire", ("pass", "pass", False)), ("cotm:holy_armor", "holy", ("pass", "pass", False)),
                                ("cotm:were_horse", "stone", ("end", "end", None)), ("cotm:hyena", "bullet", ("pass", "pass", None)), ("cotm:fox_archer", "shot281", ("end", "end", True)),
                                ("cotm:fox_hunter", "shot281", ("end", "end", True))):
            s = next(s for s in self.read(key)["shots"] if s["name"] == shot)
            self.assertEqual((s["hit"], s["struck"]), want[:2], key)
            if want[2] is not None:
                self.assertEqual(s.get("leaves", False), want[2], key)
        self.assertEqual(*(next(s["life"] for s in self.read(k)["shots"] if s["name"] == "shot281") for k in ("cotm:fox_archer", "cotm:fox_hunter")))     # (the same arrow)

    def test_who_flies(self):
        """The enemy's own body counts, never what it throws; and one that only stands does not fly."""
        for key, want in (("cotm:fleaman", False), ("cotm:axe_armor", False), ("cotm:fox_archer", False), ("cotm:bat", True), ("cotm:harpy", True)):
            self.assertIs(self.read(key)["flies"], want, key)

    def test_weapons(self):
        """A sword of several boxes gives one box around them, also where an actor of its own carries it."""
        for key in ("cotm:wind_armor", "cotm:dark_armor"):
            e, d = self.enemy(key), self.read(key)
            blades = [[b for b in bs or () if b["hits"] and not b["hittable"]] for a in e["anims"] for bs in a["boxes"]]
            self.assertTrue(any(blades), key)
            for bs in blades:
                if bs:
                    box = [min(b["x"] for b in bs), min(b["y"] for b in bs), max(b["x"] + b["w"] for b in bs), max(b["y"] + b["h"] for b in bs)]
                    self.assertIn(box, [f["attack"] for f in d["frames"]], key)

    def test_a_shots_animation_hurts(self):
        """The Dark Armor's and the Wind Demon's shots begin with a part that does not."""
        for key in ("cotm:dark_armor", "cotm:wind_demon", "cotm:skeleton"):
            d = self.read(key)
            for s in d["shots"]:
                a = next(a for a in d["anims"] if a["number"] == s["anim"])
                self.assertEqual(a["name"], s["name"], key)
                self.assertTrue(any(d["frames"][f]["body"] for f, _ in a["keys"]), key)

    def test_where_shots_start(self):
        """Not where the game keeps them before they are thrown: near the enemy, or not known."""
        for key in ("cotm:skeleton_boomerang", "cotm:flame_armor", "cotm:skeleton"):
            for s in self.read(key)["shots"]:
                self.assertTrue(s["at"] is None or max(map(abs, s["at"])) < 80, (key, s["at"]))
                self.assertEqual(s["at"] is None, any(m.startswith("shot %s: at" % s["name"]) for m in self.read(key)["missing"]), key)

    def test_a_sword_beside_the_body(self):
        """The Dark Armor's sword is an actor of its own: it is drawn into the frames it swings in, and those only."""
        from hodlib import resrecipes, romart
        from hodlib.scratch import ownrom
        frames = self.read("cotm:dark_armor")["frames"]
        held = {f["rom"]["frame"]: [(q["frame"], q["at"]) for q in f["rom"]["with"]] for f in frames if "with" in f["rom"]}
        self.assertEqual(held, {6: [(9, [0, 0])], 7: [(10, [0, 0])], 8: [(11, [0, 0])]})
        d = dumps.open_dump(ROM, "gba-rom")
        try:
            srcs = romart._open_sources({"body": romart._source("body", {"format": "cotm-enemy", "enemy": 33}, "AAME", False)},
                                        resrecipes.RomFiles(d), {}, "AAME")
            for f in frames:
                self.assertEqual(list(ownrom.draw(srcs, f["rom"], 0)[1]), f["pivot"], "the pivot is the whole picture's")
        finally:
            d.close()

    def test_a_warning_before_a_spell(self):
        """The Thunder Demon's cloud hurts nobody, but a script needs to show it: its animations are given, without boxes."""
        d = self.read("cotm:thunder_demon")
        shown = {a["number"]: a for a in d["anims"] if a["name"] and a["name"].startswith("charge")}
        self.assertEqual({n: a["name"] for n, a in shown.items()}, {11: "charge", 45: "charge_1"})
        self.assertTrue(all(d["frames"][f]["body"] is None for a in shown.values() for f, _ in a["keys"]))
        self.assertFalse([m for m in d["missing"] if m.startswith(("frames:", "effect"))])

    def test_what_comes_beside_a_strike(self):
        """The Were-horse's cloud on the floor and the Hyena's flash and shell hurt nobody: animations and places for a script."""
        for key, want in (("cotm:were_horse", {"ground": [-32, 0]}), ("cotm:hyena", {"flash": [-18, -14], "shell": [-8, -9]})):
            d = self.read(key)
            self.assertEqual({q["name"]: [round(v) for v in q["at"]] for q in d["effects"]}, want, key)
            self.assertFalse([m for m in d["missing"] if not m.startswith("places:")], key)
        self.assertGreater(next(q for q in d["effects"] if q["name"] == "shell")["gravity"], 0.05)

    def test_standing(self):
        """The Hyena's box ends a pixel over its point and it never walks; the Brain Float hangs in the air as still."""
        self.assertEqual((self.read("cotm:hyena")["stands"][3], self.read("cotm:hyena")["flies"]), (0, False))
        self.assertIs(self.read("cotm:brain_float")["flies"], True)

    def test_a_step_never_seen(self):
        """The Were-wolf leaps before its run is through: the last steps get the box all the others have."""
        d, run = self.read("cotm:were_wolf"), self.enemy("cotm:were_wolf")["anims"][1]
        self.assertIn(None, run["boxes"])
        a = next(a for a in d["anims"] if a["number"] == int(run["name"][4:]))
        self.assertEqual(len({tuple(d["frames"][f]["body"]) for f, _ in a["keys"]}), 1)

    def test_a_sword_that_turns(self):
        """The Bloody Sword's code turns its one picture: a frame for each step of the angle, its pivot as the frame is drawn; its pieces."""
        from hodlib import resrecipes, romart
        from hodlib.scratch import ownrom
        d = self.read("cotm:bloody_sword")
        a = {a["name"]: a for a in d["anims"] if a["name"]}
        self.assertEqual([len(a[k]["keys"]) for k in ("turned", "piece", "piece_1", "piece_2", "piece_3")], [ce.TURNS, 1, 1, 1, 1])
        frames = [d["frames"][f] for f, _ in a["turned"]["keys"]]
        self.assertEqual([f["rom"]["parts"][0]["turn"] for f in frames[:3]], [0, 512, 1024])
        self.assertFalse([m for m in d["missing"] if not m.startswith(("places:", "death:"))])
        dump = dumps.open_dump(ROM, "gba-rom")
        try:
            srcs = romart._open_sources({"body": romart._source("body", {"format": "cotm-enemy", "enemy": 35}, "AAME", False)},
                                        resrecipes.RomFiles(dump), {}, "AAME")
            for f in frames[::9]:
                self.assertEqual(list(ownrom.draw(srcs, f["rom"], 0)[1]), f["pivot"])
        finally:
            dump.close()

    def test_a_picture_at_rest(self):
        """The Poltergeist is a table that stands still until it wakes."""
        d = self.read("cotm:poltergeist")
        self.assertEqual([a["number"] for a in d["anims"] if a["name"] == "rest"], [ce.OWN_ANIMS])
        self.assertFalse([m for m in d["missing"] if m.startswith("anims:")])

    def test_a_death_is_only_a_death(self):
        """An animation that also plays while the enemy lives is never called its death."""
        for key, want in (("cotm:devil_tower", []), ("cotm:dark_armor", []), ("cotm:skeleton_soldier", ["anim9"])):
            e = self.enemy(key)
            self.assertEqual([a["name"] for a in e["anims"] if a["death"]], want, key)

    def test_how_it_dies(self):
        """From the last hit until nothing of it is left: (ticks, ticks its own body is seen, the most pictures at once), and only whole pictures."""
        for key, want in (("cotm:skeleton_soldier", (58, 33, 5)), ("cotm:will_o_the_wisp", (25, 25, 1)), ("cotm:were_bear", (92, 60, 7)),
                          ("cotm:forest_armor", (65, 29, 15)), ("cotm:were_panther", (36, 0, 1)), ("cotm:were_wolf", (40, 0, 1)), ("cotm:were_horse", (119, 59, 16))):
            d = self.read(key)["death"]
            mine = sum(n for parts, n in d["keys"] if any(p["src"] == "body" for p in parts))
            self.assertEqual((sum(n for _, n in d["keys"]), mine, max(len(parts) for parts, _ in d["keys"])), want, key)
            self.assertEqual(set(d["sources"]) | {"body"}, {p["src"] for parts, _ in d["keys"] for p in parts} | {"body"}, key)
            self.assertTrue(all(abs(p["at"][0]) < 64 and abs(p["at"][1]) < 64 for parts, _ in d["keys"] for p in parts), key)
            self.assertEqual(d, json.loads(json.dumps(d)))
            shots = {f for a in self.read(key)["anims"] if a["name"] in SHOT_PICTURES for f, _ in a["keys"]}       # (it is struck while its stones still fly)
            stones = {self.read(key)["frames"][f]["rom"]["frame"] for f in shots}
            self.assertFalse(stones & {p["frame"] for parts, _ in d["keys"] for p in parts if p["src"] == "body"}, key)

    def test_the_same_twice(self):
        self.assertEqual(digest(ce.read(self.rom, "cotm:skeleton")), READ["cotm:skeleton"])

    def test_agrees_with_what_was_read_by_hand(self):
        """The Skeleton Bomber's body, bomb and blast boxes and its sound, noted by hand for the older port
        (cotm_bomber_art, cotm_enemy_audio), come out of its own code the same."""
        from hodlib import cotm_enemy_audio
        e = self.enemy("cotm:skeleton_bomber")
        body = e["anims"][0]["boxes"][0][0]
        self.assertEqual((body["w"], body["h"], body["hits"], body["hittable"]), (8, 28, True, True))
        shot = e["shots"][0]
        self.assertEqual({(b["w"], b["h"]) for a in shot["anims"] for bs in a["boxes"] for b in bs or ()},
                         {(6, 6), (16, 16), (24, 24)})
        blast = cotm_enemy_audio.VOICE_BANKS["skeleton_bomber"]["cues"][0][1]
        self.assertIn(blast, [s["number"] for s in e["sounds"]])


SHOT_PICTURES = {"stone", "stone_1", "stone_2", "stone_3", "ground"}
KEPT = {}
CATALOGUE = "5344f0cae89a49026f61a8456b4cf3b18c96c1ae1d81e27928baa18d7106b53f"
PLACES = "1977004cc7def6058ef2ae05b851d5020b63c8d465bcc30d05decde76daa6ae9"
READ = {
    "cotm:skeleton": "2b084b37e7544f9ccb1bf93d8ee24757be6ae63f6ebc95b0d1cd36e7dabf8fe7",
    "cotm:skeleton_soldier": "094b6657ba98da3b404bda52ec38dd91ede1ebeb0fc74bb5ac0aac667c8b5f64",
    "cotm:will_o_the_wisp": "bcd50c3d1014aa54fc3eda22cc29257ef1e7f0ba3e15e8cfd9d60adc3b7d217e",
}

if __name__ == "__main__":
    unittest.main()
