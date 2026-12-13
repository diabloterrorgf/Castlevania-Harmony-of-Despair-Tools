"""Offline tests of `read dlc` finding a custom enemy by its editor id (hs_setup.enemy_names_in + hs_clone._by_name):
base-game copies are named "<class>.<package><k>" in game (zombi.200), so the id alone never matched (GTC 3 batch 1,
em_exe_start_hidden / em_exe_replace_more: 0 samples).  py -3.12 -I tools/hodsense/test_hs_clone.py"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hs_clone  # noqa: E402
import hs_setup  # noqa: E402

# (as hodlib/customenemies._finalize writes the installed package's recipe; package 20, the batch 1 run)
RECIPE = {"enemies": [], "installed": {"package": 20, "enemies": [
    {"id": "eshzombi", "name": "ESH Zombie", "game_name": "zombi.200", "index": 0, "base": "zombi"},
    {"id": "eshimp0", "name": "ESH Imp 0", "game_name": "imp.201", "index": 1, "base": "imp"},
    {"id": "eshimp1", "name": "ESH Imp 1", "game_name": "imp.202", "index": 2, "base": "imp"},
    {"id": "wcopy", "name": "W", "game_name": "wARg00", "index": 3, "base": "warg00"}]}}
# (the batch 1 run's entities, from its play snap; plus a level's own imp and a DLC copy)
ENTS = [{"tag": "E2", "kind": "E", "name": "zombi.200"}, {"tag": "E3", "kind": "E", "name": "imp.201"},
        {"tag": "E4", "kind": "E", "name": "imp.202"}, {"tag": "E5", "kind": "E", "name": "imp"},
        {"tag": "E6", "kind": "E", "name": "wARg00"}]


class FakeSense:
    def entities(self):
        return [dict(e) for e in ENTS]


class Names(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        hs_clone.NAMES = {}

    def tearDown(self):
        self.tmp.cleanup()
        hs_clone.NAMES = {}

    def folder(self, recipe):
        d = os.path.join(self.tmp.name, "data", "enemy")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "custom_enemies.json"), "w", encoding="utf-8") as f:
            f.write(recipe if isinstance(recipe, str) else json.dumps(recipe))
        return self.tmp.name

    def test_map_from_installed_recipe(self):
        m = hs_setup.enemy_names_in(self.folder(RECIPE))
        self.assertEqual(m, {"eshzombi": "zombi.200", "eshimp0": "imp.201", "eshimp1": "imp.202", "wcopy": "wARg00"})

    def test_map_missing_or_damaged(self):
        self.assertEqual(hs_setup.enemy_names_in(os.path.join(self.tmp.name, "none")), {})
        self.assertEqual(hs_setup.enemy_names_in(self.folder("{not json")), {})
        self.assertEqual(hs_setup.enemy_names_in(self.folder({"enemies": []})), {})   # (not installed yet)
        self.assertEqual(hs_setup.enemy_names_in(self.folder([1, 2])), {})

    def test_without_map_the_id_finds_nothing(self):   # (the batch 1 failure)
        for n in ("eshzombi", "@eshzombi", "eshimp0"):
            self.assertIsNone(hs_clone.find(FakeSense(), {"name": n}), n)

    def test_at_id_finds_the_copy(self):
        hs_clone.NAMES = hs_setup.enemy_names_in(self.folder(RECIPE))
        self.assertEqual(hs_clone.find(FakeSense(), {"name": "@eshzombi"})["tag"], "E2")
        self.assertEqual(hs_clone.find(FakeSense(), {"name": "@eshimp0"})["tag"], "E3")
        self.assertEqual(hs_clone.find(FakeSense(), {"name": "@eshimp1"})["tag"], "E4")
        self.assertEqual(hs_clone.find(FakeSense(), {"name": "@wcopy"})["tag"], "E6")   # (exact, case-insensitive)
        self.assertIsNone(hs_clone.find(FakeSense(), {"name": "@nosuch"}))

    def test_at_id_in_another_process_through_env(self):   # (T-sense-inst-hs-at-id: inst_hs runs hodsense as a subprocess)
        hs_clone.NAMES = hs_setup.enemy_names_in(self.folder(RECIPE))
        env = hs_clone.names_env({"X": "1"})
        self.assertEqual(env["X"], "1")
        hs_clone.NAMES = {}
        self.assertIsNone(hs_clone.find(FakeSense(), {"name": "@eshimp1"}))
        old = os.environ.get(hs_clone.NAMES_ENV)
        os.environ[hs_clone.NAMES_ENV] = env[hs_clone.NAMES_ENV]
        try:
            self.assertEqual(hs_clone.find(FakeSense(), {"name": "@eshimp1"})["tag"], "E4")
            os.environ[hs_clone.NAMES_ENV] = "{broken"
            self.assertIsNone(hs_clone.find(FakeSense(), {"name": "@eshimp1"}))
        finally:
            if old is None:
                os.environ.pop(hs_clone.NAMES_ENV, None)
            else:
                os.environ[hs_clone.NAMES_ENV] = old

    def test_plain_id_falls_back_to_map(self):   # (kits written before "@id")
        hs_clone.NAMES = hs_setup.enemy_names_in(self.folder(RECIPE))
        self.assertEqual(hs_clone.find(FakeSense(), {"name": "eshimp1"})["tag"], "E4")

    def test_plain_names_unchanged(self):   # (a substring of the game name wins over the map, as before)
        hs_clone.NAMES = hs_setup.enemy_names_in(self.folder(RECIPE))
        self.assertEqual(hs_clone.find(FakeSense(), {"name": "zombi"})["tag"], "E2")
        self.assertEqual(hs_clone.find(FakeSense(), {"name": "warg"})["tag"], "E6")
        self.assertEqual(hs_clone.find(FakeSense(), {"name": "imp.202"})["tag"], "E4")


if __name__ == "__main__":
    unittest.main()
