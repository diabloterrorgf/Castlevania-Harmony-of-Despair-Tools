"""Portrait of Ruin's enemies as data (hodlib/por_enemies.py), with the player's own ROM (HOD_POR_ROM or the .zip beside the checkout), by number
and hash. Nothing of the game stands here."""
import glob
import hashlib
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import dumps, por_enemies as pe, resrecipes, romart  # noqa: E402
from hodlib.scratch import ownrom  # noqa: E402


def find_rom():
    if os.environ.get("HOD_POR_ROM"):
        return os.environ["HOD_POR_ROM"]
    d = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for up in (d, os.path.dirname(os.path.dirname(os.path.dirname(d)))):
        got = glob.glob(os.path.join(glob.escape(up), "Castlevania - Portrait of Ruin (USA)*.zip"))
        if got:
            return got[0]
    return None


ROM = find_rom()


def digest(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()


@unittest.skipUnless(ROM, "no Portrait of Ruin ROM here")
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dump = dumps.open_dump(ROM, "nds-rom")
        cls.rom, cls.kept = pe.Rom(cls.dump), {}

    @classmethod
    def tearDownClass(cls):
        cls.dump.close()

    def read(self, key):
        if key not in self.kept:
            self.kept[key] = pe.read(self.rom, key)
        return self.kept[key]

    def test_the_list(self):
        c = pe.catalogue(self.rom)
        self.assertEqual((len(c), c[9]["key"], c[35]["key"], c[100]["key"]), (155, "por:mud_man", "por:slime", "por:alura_une"))
        self.assertEqual(digest(c), LIST)

    def test_read_whole(self):
        for key, want in READ.items():
            d = self.read(key)
            self.assertTrue(d["anims"] and d["frames"], key)
            self.assertEqual(d["rom"], {"table": "por", "enemy": key[4:]})
            self.assertEqual(digest(d), want, key)

    def test_the_same_twice(self):
        self.assertEqual(digest(pe.read(self.rom, "por:frog")), READ["por:frog"])

    def test_put_together(self):
        """The Golem's legs and torso are two actors: one picture has both, and his fist hurts far in front of him."""
        d = self.read("por:golem")
        self.assertEqual(digest(d), GOLEM)
        self.assertEqual({len(f["rom"]["parts"]) for f in d["frames"]}, {2})
        self.assertLess(min(f["attack"][0] for f in d["frames"] if f["attack"]), min(f["body"][0] for f in d["frames"]) - 20)
        self.assertTrue(d["sounds"])

    def test_their_code_is_found(self):
        """Several overlays lie at the same address: the Gorgon's is the one that names its sprite, most need none."""
        self.assertEqual([self.rom.own_overlay(i) for i in (92, 9, 35)], [(48,), (), ()])

    def test_pictures(self):
        """The table's palettes are the ones an enemy is drawn with, and the pivots the reader's."""
        with open(os.path.join(os.path.dirname(os.path.abspath(pe.__file__)), "rom_enemies", "por.json"), encoding="utf-8") as f:
            table = {e["id"]: e for e in json.load(f)["enemies"]}
        files = resrecipes.RomFiles(self.dump)
        for key in READ:
            src = table[key[4:]]["sources"]["body"]
            srcs = romart._open_sources({"body": romart._source("body", src, "ACBE", False)}, files, {}, "ACBE")
            for f in self.read(key)["frames"]:
                self.assertEqual(list(ownrom.draw(srcs, f["rom"], f["palette"])[1]), f["pivot"], key)


GOLEM = "a3db917c7344f83bf5337cb6dd6e4bb10ca998dddc862d4afe5c19237058bdf3"
LIST = "d92f76f408d4cdedaa8f58aed8a1470c5ff1049dd6c7927038ab347de9c22f29"
READ = {"por:mud_man": "40795a435797f2748129e49fd3575e52bc4471e09143e0ff9c3d47614f349b6d",
        "por:slime": "8891324f04e418c802f9c696d81093756a690cec930b66ea0cdbdfb39c647950",
        "por:frog": "963a6bf9964544a069f60c29b5f3f4850f305725bf9268b7c0821eefb9473641"}

if __name__ == "__main__":
    unittest.main()
