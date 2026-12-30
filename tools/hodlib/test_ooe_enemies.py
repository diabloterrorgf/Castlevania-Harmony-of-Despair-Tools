"""Order of Ecclesia's enemies as data (hodlib/ooe_enemies.py), with the player's own ROM (HOD_OOE_ROM or the .zip beside the checkout), by number
and hash. Nothing of the game stands here."""
import glob
import hashlib
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import castle_room, dumps, ooe_enemies as oe, resrecipes, romart  # noqa: E402
from hodlib.scratch import ownedit, ownrom  # noqa: E402


def find_rom():
    if os.environ.get("HOD_OOE_ROM"):
        return os.environ["HOD_OOE_ROM"]
    d = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for up in (d, os.path.dirname(os.path.dirname(os.path.dirname(d)))):
        got = glob.glob(os.path.join(glob.escape(up), "Castlevania - Order of Ecclesia (USA)*.zip"))
        if got:
            return got[0]
    return None


ROM = find_rom()


def digest(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()


@unittest.skipUnless(ROM, "no Order of Ecclesia ROM here")
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dump = dumps.open_dump(ROM, "nds-rom")
        cls.rom, cls.kept = oe.Rom(cls.dump), {}

    @classmethod
    def tearDownClass(cls):
        cls.dump.close()

    def read(self, key):
        if key not in self.kept:
            self.kept[key] = oe.read(self.rom, key)
        return self.kept[key]

    def test_the_list(self):
        c = oe.catalogue(self.rom)
        self.assertEqual((len(c), c[1]["key"], c[61]["key"], c[10]["key"], c[47]["key"]), (121, "ooe:zombie", "ooe:werewolf", "ooe:merman", "ooe:merman_2"))
        self.assertEqual(digest(c), LIST)

    def test_read_whole(self):
        for key, want in READ.items():
            d = self.read(key)
            for a in d["anims"]:
                self.assertTrue(all(0 <= f < len(d["frames"]) and n > 0 for f, n in a["keys"]), key)
            self.assertEqual(d["rom"], {"table": "ooe", "enemy": key[4:]})
            self.assertEqual(digest(d), want, key)

    def test_the_same_twice(self):
        self.assertEqual(digest(oe.read(self.rom, "ooe:bone_scimitar")), READ["ooe:bone_scimitar"])

    def test_who_stands(self):
        """Their points are not at their feet: the game sets them on the floor itself, and `stands` ends there."""
        for key, flies in (("ooe:zombie", False), ("ooe:werewolf", False), ("ooe:bone_archer", False), ("ooe:gargoyle", True)):
            self.assertIs(self.read(key)["flies"], flies, key)
        self.assertEqual([self.read(k)["stands"][3] for k in ("ooe:zombie", "ooe:werewolf", "ooe:bone_archer")], [1, 27, 16])

    def test_the_werewolfs_fists(self):
        """Where it strikes, a box of its own lies in front of the body, whichever way it looks."""
        d = self.read("ooe:werewolf")
        punch = next(a for a in d["anims"] if a["number"] == 2)
        hits = [d["frames"][f] for f, _ in punch["keys"] if d["frames"][f]["attack"]]
        self.assertEqual(len(hits), 7)
        self.assertTrue(all(f["attack"][0] < f["body"][0] and f["attack"][2] <= f["body"][2] for f in hits))

    def test_pictures_in_all_their_colours(self):
        """The parts of a picture have palettes of their own: they are drawn so, and their pivot is the reader's."""
        with open(os.path.join(os.path.dirname(os.path.abspath(oe.__file__)), "rom_enemies", "ooe.json"), encoding="utf-8") as f:
            table = {e["id"]: e for e in json.load(f)["enemies"]}
        files = resrecipes.RomFiles(self.dump)
        for name, colours in (("werewolf", True), ("zombie", False)):
            src = table[name]["sources"]["body"]
            self.assertEqual("part_palettes" in src, colours, name)
            srcs = romart._open_sources({"body": romart._source("body", src, "YR9E", False)}, files, {}, "YR9E")
            d = self.read("ooe:" + name)
            for f in d["frames"]:
                self.assertEqual(list(ownrom.draw(srcs, f["rom"], f["palette"])[1]), f["pivot"])
            many = [ownrom.runs(srcs, f["rom"], 0) for f in d["frames"]]
            self.assertEqual(any(r and len(r) > 1 for r in many), colours)

    def test_only_pictures_that_can_be_drawn(self):
        """What the reader calls drawable is what the picture table holds, for every enemy in it."""
        with open(os.path.join(os.path.dirname(os.path.abspath(oe.__file__)), "rom_enemies", "ooe.json"), encoding="utf-8") as f:
            table = json.load(f)["enemies"]
        self.assertEqual(len(table), 86)
        for e in table:
            sprite, _ = oe.pictures(self.rom, oe.place_of(e["sources"]["body"]))
            self.assertEqual([n for n, f in enumerate(sprite.frames) if f], [f["frame"] for f in e["frames"]], e["id"])

    def test_code_of_their_own(self):
        """Owl, Owl Knight, Draculina, Spectral Sword and Jiang Shi have an overlay beside the usual ones; it is found, and they can be made."""
        found = {i: self.rom.own_overlay(i) for i in range(108)}
        own = {i: o for i, o in found.items() if o}
        with mock.patch.object(oe.GAME_, "own", None):                     # (what stands there is what looking for it finds)
            self.assertEqual({i: self.rom.own_overlay(i) for i in range(108)}, found)
        self.assertEqual(sorted(own), [22, 60, 65, 78, 94, 103])
        self.assertTrue(all(len(o) == 1 for o in own.values()), own)
        for i in own:
            st = oe.Stage(self.rom, i, player=130)
            for _ in range(30):
                st.tick()
            self.assertTrue(st.look(), i)

    def test_where_a_blade_hurts(self):
        """The Bone Scimitar's code sets the box of its blade while it holds its own point 19 pixels lower: the box lies where the blade is drawn."""
        d = self.read("ooe:bone_scimitar")
        self.assertEqual({tuple(f["attack"]) for f in d["frames"] if f["attack"]}, {(-39, -4, -12, 4)})

    def test_names_a_script_can_use(self):
        """Each picture held by the code is an animation with a name of its own."""
        names = [a["name"] for a in self.read("ooe:werewolf")["anims"] if a["name"]]
        self.assertTrue({"held_23", "held_24", "held_9", "held_10"} <= set(names), names)
        self.assertEqual(len(names), len(set(names)))

    def test_with_the_files_of_the_table_alone(self):
        """On a player's PC only the files the picture table names are kept: a reading asks for no other."""
        with open(os.path.join(os.path.dirname(os.path.abspath(oe.__file__)), "rom_enemies", "ooe.json"), encoding="utf-8") as f:
            table = json.load(f)
        whole, named = resrecipes.RomFiles(self.dump), set()
        for block in [table["code"], table["shared"], table["sounds"]] + table["enemies"]:
            named |= {f["get"]["path"] if "path" in f["get"] else romart.range_key(f["get"]["offset"], f["get"]["size"]) for f in block["files"]}

        class Kept:
            def sha256(self, key):
                return whole.sha256(key)

            def read_file(self, key):
                if key not in named:
                    raise AssertionError("the table does not name %s" % key)
                return whole.read_file(key)
        rom = oe.Rom(Kept())
        for key in KEPT:
            self.assertEqual(digest(oe.read(rom, "ooe:" + key)), digest(self.read("ooe:" + key)), key)

    def test_a_sprite_in_the_code(self):
        """Skeleton Hero's wave: its sparks stand in an overlay, not in a file, and are drawn with his own page and colours."""
        got = self.read("ooe:skeleton_hero")
        shot = next(s for s in got["shots"] if s["name"] == "wave")
        keys = next(a for a in got["anims"] if a["number"] == shot["anim"])["keys"]
        frames = [got["frames"][k] for k, _ in keys]
        self.assertEqual([f["rom"] for f in frames], [{"src": "part1", "frame": n} for n in (1, 0, 1, 2, 3, 2)])
        self.assertEqual((shot["attack"], [t for _, t in keys], frames[0]["body"]), (32, [2, 3, 2, 2, 2, 2], [0, -6, 16, 2]))
        self.assertFalse([m for m in got["missing"] if "table" in m])

    def test_what_a_glyph_casts(self):
        """A Fomor's spell has pictures and power, and the animations that go with it come up; an enemy that dies leaves no glyph behind."""
        got = self.read("ooe:black_fomor")
        shot = next(s for s in got["shots"] if s["name"] == "darkness")
        keys = next(a for a in got["anims"] if a["number"] == shot["anim"])["keys"]
        self.assertEqual((shot["attack"], shot["element"], {got["frames"][k]["rom"]["parts"][0]["src"] for k, _ in keys}), (34, "dark", {"part1"}))
        self.assertLess({3, 4, 5}, {a["number"] for a in got["anims"]})
        self.assertNotIn("SAR_PL_G_START", [s["name"] for s in self.read("ooe:bone_scimitar")["sounds"]])

    def test_a_spell_looks_where_its_caster_looks(self):
        """What a glyph casts is drawn looking right: turned here, its box too (Nova Skeleton's beam: 104 ahead, 16 behind)."""
        got = self.read("ooe:nova_skeleton")
        shot = next(s for s in got["shots"] if s["name"] == "beam")
        f = got["frames"][next(a for a in got["anims"] if a["number"] == shot["anim"])["keys"][0][0]]
        self.assertEqual((f["body"], f["rom"]["parts"][0]["flip"]), ([-104, -8, 16, 8], [True, False]))

    def test_a_body_drawn_off_its_point(self):
        """Tin Man is drawn 33 above his point, around the spot his arm turns by; his boxes lie on the picture."""
        got = self.read("ooe:tin_man")
        first = got["frames"][next(a for a in got["anims"] if a["number"] == 0)["keys"][0][0]]
        self.assertEqual((first["body"], first["pivot"]), ([-2, -39, 18, -6], [11, 51]))
        self.assertIn("held_4", [a["name"] for a in got["anims"]])

    def test_a_scream_of_several_pictures(self):
        """The Banshee's scream: four pictures at once, sized and see-through, that come again after 48 ticks."""
        got = self.read("ooe:banshee")
        a = next(a for a in got["anims"] if a["name"] == "scream")
        parts = got["frames"][a["keys"][0][0]]["rom"]["parts"]
        self.assertEqual((a["loop"], sum(t for _, t in a["keys"]), [p["frame"] for p in parts], [p["alpha"] for p in parts]), (True, 48, [81, 81, 74, 75], [15, 7, 16, 8]))

    def test_a_breath_of_fire(self):
        """Jersey Devil's fire: a stream of small flames, each of which hurts at one point, read as one shot."""
        got = self.read("ooe:jersey_devil")
        shot = next(s for s in got["shots"] if s["name"] == "fire")
        keys = next(a for a in got["anims"] if a["number"] == shot["anim"])["keys"]
        boxes = [got["frames"][k]["body"] for k, _ in keys]
        self.assertEqual((shot["attack"], shot["element"], shot["at"], shot["life"]), (46, "fire", [-26, -28], 84))
        self.assertTrue(80 <= sum(t for _, t in keys) <= 84 and max(len(got["frames"][k]["rom"]["parts"]) for k, _ in keys) > 12)
        self.assertLess(min(b[0] for b in boxes if b), -70)

    def test_attacks_drawn_from_the_shared_sheet_alone(self):
        """White Dragon's breath and his balls of fire have no picture of his own: the reading says that they are there, and how strong."""
        got = self.read("ooe:white_dragon")
        self.assertIn("shots: 2 kinds of attack hurt the player without a picture of their own (power 38, 76)", got["missing"])

    def test_beaten_in_the_colours_of_her_sister(self):
        """Gorgon Head's code turns her into the Medusa Head's colours for the one tick she is beaten: the game does so, it is no fault of the reading."""
        first, ticks = self.read("ooe:gorgon_head")["death"]["keys"][0]
        self.assertEqual(([(p["src"], p["palette"]) for p in first], ticks, castle_room.entries("ooe")["gorgon_head"]["palette"]), ([("body", 0)], 1, 2))

    def test_a_tongue(self):
        got = self.read("ooe:evil_force")
        self.assertIn("held_31", [a["name"] for a in got["anims"]])

    def test_an_axe_is_no_limb(self):
        got = self.read("ooe:axe_knight")
        self.assertEqual([(s["name"], s["attack"]) for s in got["shots"]], [("axe", 15)])

    def test_a_blow_lands(self):
        """The player's weapon needs a number of its own, else what is hit takes it for one that has just hit it."""
        for row in (5, 12, 61, 74):
            st = oe.Stage(self.rom, row, player=100)
            for _ in range(60):
                st.tick()
            hp = st.hp(st.root)
            st.strike(1)
            st.tick()
            self.assertLess(st.hp(st.root), hp, row)

    def test_deaths(self):
        """What is seen after the last hit: its own pictures, its pieces, the shared fire and dust. All of it can be drawn."""
        files, table = resrecipes.RomFiles(self.dump), castle_room.entries("ooe")
        for name, (ticks, own, shared, piece) in DEATHS.items():
            d = self.read("ooe:" + name)["death"]
            parts = [p for ps, _ in d["keys"] for p in ps]
            self.assertEqual((sum(n for _, n in d["keys"]), d["ends"]), (ticks, ticks), name)
            self.assertEqual((any(p["src"] == "body" for p in parts), any(p["src"] in d["sources"] for p in parts), any("piece" in p for p in parts)),
                             (own, shared, piece), name)
            srcs = {k: romart._source(k, v, "YR9E", False) for k, v in dict(table[name]["sources"], **d["sources"]).items()}
            srcs, kept = romart._open_sources(srcs, files, {}, "YR9E"), {}
            self.assertTrue(all(ps for ps, _ in d["keys"]), name)          # (an enemy of ours can't have an empty picture)
            for ps, _ in d["keys"][::9]:
                ownedit._parts(ps, srcs, name)
                ownrom.join(ownrom.draw_parts(srcs, {"parts": ps}, kept))

    def test_joints_are_refused(self):
        with self.assertRaisesRegex(oe.OoeEnemyError, "joints"):
            oe.read(self.rom, "ooe:gurkha_master")


# (one of the usual code, two with an overlay of their own, one that brings another enemy)
KEPT = ("bone_scimitar", "owl", "jiang_shi", "altair")
# {id: (ticks, does it show pictures of its own, shared ones, single parts of a picture)}
DEATHS = {"zombie": (100, True, True, False),
          "werewolf": (237, True, True, False),
          "bone_archer": (60, True, True, True),
          "gargoyle": (140, True, True, True),
          "bone_scimitar": (83, True, True, False),
          "sea_stinger": (84, True, False, False),               # (in water: its bones; in a dry room it would bleed, in shared pictures)
          "winged_guard": (75, True, True, False)}
LIST = "056d72d0c8a83dfb02627d13ce0152de9cd36028b63961612a291697527a989b"
READ = {"ooe:werewolf": "3660cf01e02c4a01f02925d87427c02043ff0c0bca904c202a0cdcba9b85d4ff",
        "ooe:zombie": "88443c7dddcfcfe7e74c6b7719fafdedaa3e59abc285c81242e9b4b804635254",
        "ooe:bone_scimitar": "d3fb7fb11a5e3c32718b1140435fe74d3186286f96eb1fb19a48e07b6bbd2693",
        "ooe:bone_archer": "2ad694540581defe3a653153c1c196e7a0a75d906c929a3ab073c1a3b147813c",
        "ooe:gargoyle": "83ccaa16538fc2287a3fc592ee5aaaeb3464449c403c92456c1c8d389ba9ffcf"}

if __name__ == "__main__":
    unittest.main()
