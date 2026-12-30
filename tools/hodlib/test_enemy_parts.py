"""Enemies built of parts as raw data (hodlib/enemy_parts.py), with the player's own Harmony of Dissonance (as test_hodis_enemies.py finds
it). Nothing of the game stands here."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import castle_room, dumps, enemy_parts as ep, hodis_enemies as he  # noqa: E402
from hodlib.test_hodis_enemies import ROMS, digest  # noqa: E402

RAW = "0e9bafa0c8652d001ac0693721397e79f82a0561ac133e71a6bdc7813c715f37"


@unittest.skipUnless(ROMS, "no Harmony of Dissonance ROM here")
class LivingArmor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = dumps.open_dump(ROMS[0], "gba-rom")
        try:
            cls.rom = he.Rom(d)
        finally:
            d.close()
        cls.raw = ep.record(he, cls.rom, "hodis:living_armor", scenes=((60, 0, 0, 1, False, False, 500),))

    def test_what_is_recorded(self):
        raw = self.raw
        json.dumps(raw)
        self.assertEqual([r["state"] for r in raw["runs"]], [1, 2], "it gets up, then it walks")
        self.assertEqual([sum(s[0] for r in raw["runs"] for s in r["steps"])], [499], "every tick is there but the first, before its parts are in their places")
        self.assertTrue(raw["runs"][-1]["cut"] and "cut" not in raw["runs"][0])
        walk = [raw["poses"][s[1]] for s in raw["runs"][1]["steps"]]
        self.assertEqual({len(p["parts"]) for p in walk}, {14})
        self.assertTrue(all(p["parts"] == sorted(p["parts"], key=lambda q: q["depth"]) for p in walk), "the front one first")
        self.assertGreater(len({q["turn"] for p in walk for q in p["parts"]}), 50, "its limbs are turned")
        self.assertTrue(all(any(b["hittable"] for b in p["boxes"]) for p in walk))
        self.assertEqual(digest(raw), RAW)

    def test_bake(self):
        b = ep.bake(self.raw, self.rom)
        self.assertEqual([(a["number"], a["loop"]) for a in b["anims"]], [(1, False), (2, True)], "it gets up once and walks on")
        self.assertEqual(sum(t for _, t in b["anims"][0]["keys"]), 179)
        self.assertTrue(all(len(f["rom"]["parts"]) == 14 and f["body"] for a in b["anims"][1:] for n, _ in a["keys"] for f in [b["frames"][n]]))
        self.assertTrue(all(abs(f["body"][3]) < 30 for a in b["anims"][1:] for n, _ in a["keys"] for f in [b["frames"][n]]), "its point is at its soles")
        self.assertTrue(all(p["turn"] % 512 == 0 for f in b["frames"] for p in f["rom"]["parts"]))
        self.assertEqual(len({repr(f) for f in b["frames"]}), len(b["frames"]), "no frame twice")

    def test_both_ways(self):
        """With the player behind it, it turns round and walks to him: forward again, and drawn looking left as always."""
        raw = ep.record(he, self.rom, "hodis:living_armor", scenes=((60, 0, 1.0, 6, False, False, 720),))
        self.assertEqual({r["looks"] for r in raw["runs"]}, {1, -1})
        last = [r for r in raw["runs"] if r["state"] == 2 and r["looks"] < 0][-1]
        self.assertLess(last["steps"][-1][2][0], -20)
        self.assertTrue(all(abs(b[2][0] - a[2][0]) < 6 for r in raw["runs"] for a, b in zip(r["steps"], r["steps"][1:])), "it never jumps")

    def test_a_flash(self):
        """It is hit while it swings: it goes on being drawn."""
        raw = ep.record(he, self.rom, "hodis:living_armor", scenes=((60, 0, 0, 8, True, True, 600),))
        self.assertTrue(all(len(raw["poses"][s[1]]["parts"]) == 14 for r in raw["runs"][1:] for s in r["steps"][1:]))

    def test_a_long_one(self):
        """700 ticks, each with a pose and a step of its own: fewer poses, not more than an animation may have, and still as long."""
        walk = [s[1] for r in self.raw["runs"][1:] for s in r["steps"]]
        raw = dict(self.raw, runs=[{"state": 7, "scene": 0, "looks": 1, "steps": [[1, walk[k % len(walk)], [-k, 0], k] for k in range(700)]}])
        a, = ep.bake(raw, self.rom)["anims"]
        self.assertTrue(200 < len(a["keys"]) <= ep.MAX_KEYS, len(a["keys"]))
        self.assertEqual((sum(t for _, t in a["keys"]), a["path"][-1], len(a["path"])), (700, [-699, 0], len(a["keys"]) + 1))

    def test_all_eight(self):
        """Every big armour's parts are drawn from the sheets the picture table names."""
        for key in ("gate_guarder", "guardian_armor", "boomerang_armor", "bronze_guarder", "hammer_hammer", "talos", "pike_master"):
            raw = ep.record(he, self.rom, "hodis:" + key, scenes=((60, 0, 0, 1, False, False, 240),))
            listed = castle_room.entries("hodis")[key]["sources"]
            self.assertEqual({ep.source(n): s["sprite"] for n, s in enumerate(raw["sheets"])}, {k: int(s["sprite"], 16) for k, s in listed.items()}, key)

    def test_whole(self):
        """What the making half gets: the sword hurts while it is swung, all states are there."""
        d = he.read(self.rom, "hodis:living_armor")
        json.dumps(d)
        self.assertEqual([a["number"] for a in d["anims"]], [1, 2, 3, 4, 5])
        self.assertEqual(d["rom"], {"table": "hodis", "enemy": "living_armor"})
        swings = [a["number"] for a in d["anims"] if any(d["frames"][n]["attack"] for n, _ in a["keys"])]
        self.assertTrue(set(swings) & {4, 5}, swings)
        self.assertEqual((d["flies"], d["stands"][3], d["touch"]), (False, 0, True))
        self.assertTrue(all(abs(f["body"][0] + f["body"][2]) < 40 for f in d["frames"] if f["body"]), "its point goes with its body")
        walk = d["anims"][1]
        self.assertEqual(len(walk["path"]), len(walk["keys"]) + 1)
        self.assertLess(walk["path"][-1][0], -20, "it walks to where it looks")


if __name__ == "__main__":
    unittest.main()
