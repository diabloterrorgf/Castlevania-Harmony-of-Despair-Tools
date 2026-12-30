"""Tests of the library enemy's UUID (UUID design piece B3): minted at New, kept by save / export / import, a new one
for Duplicate, a random one for a file made before UUIDs, a stable one for an old export pack, twins found.

  python -m unittest hodlib.test_enemylib_uuid     (from the tools folder)
"""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import enemylib, identity  # noqa: E402


def entry(eid="tuid1", **kw):
    e = {"id": eid, "base": "zombi", "name": "Z", "version": 1, "modified": 1}
    e.update(kw)
    return e


class EnemyUuid(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = (enemylib.LIB, enemylib.ASSETS)
        enemylib.LIB = os.path.join(self.tmp, "enemies")
        enemylib.ASSETS = os.path.join(self.tmp, "assets")
        os.makedirs(enemylib.LIB)
        os.makedirs(enemylib.ASSETS)

    def tearDown(self):
        enemylib.LIB, enemylib.ASSETS = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def raw(self, eid):
        with open(enemylib.path(eid), encoding="utf-8") as f:
            return json.load(f)

    def test_validate_keeps_and_checks(self):
        u = identity.mint()
        e = enemylib.validate(entry(uuid=u.upper(), forked_from={"uuid": identity.mint(), "name": "Old"}))
        self.assertEqual(e["uuid"], u)
        self.assertEqual(e["forked_from"]["name"], "Old")
        self.assertNotIn("uuid", enemylib.validate(entry()))
        with self.assertRaises(enemylib.EnemyLibError):
            enemylib.validate(entry(uuid="not-a-uuid"))
        # a damaged forked_from is only a note: dropped
        self.assertNotIn("forked_from", enemylib.validate(entry(forked_from={"name": "x"})))

    def test_save_mints_and_never_changes_it(self):
        e = enemylib.save(entry())
        self.assertTrue(identity.is_uuid(e["uuid"]))
        again = enemylib.save(entry(uuid=identity.mint()))   # (a page's stale or foreign value does not change it)
        self.assertEqual(again["uuid"], e["uuid"])
        self.assertEqual(enemylib.save(entry())["uuid"], e["uuid"])   # (a page copy without one)

    def test_file_without_uuid_gets_a_random_one_written(self):
        with open(enemylib.path("tuid1"), "w", encoding="utf-8") as f:
            json.dump(enemylib.validate(entry()), f)
        self.assertNotIn("uuid", self.raw("tuid1"))
        u = enemylib.load("tuid1")["uuid"]
        self.assertTrue(identity.is_uuid(u))
        self.assertEqual(self.raw("tuid1")["uuid"], u)
        self.assertEqual(enemylib.load("tuid1")["uuid"], u)
        self.assertEqual(enemylib.list_all()[0]["uuid"], u)

    def test_duplicate(self):
        a = enemylib.save(entry())
        b = enemylib.duplicate("tuid1")
        self.assertNotEqual(b["id"], a["id"])
        self.assertNotEqual(b["uuid"], a["uuid"])
        self.assertEqual(b["forked_from"], {"uuid": a["uuid"], "name": "Z"})
        self.assertEqual(b["name"], "Z copy")
        self.assertEqual(enemylib.load("tuid1")["uuid"], a["uuid"])   # (the original is untouched)
        self.assertEqual(self.raw(b["id"])["forked_from"]["uuid"], a["uuid"])

    def test_clone_cannot_be_duplicated(self):
        enemylib.save(entry())
        real = enemylib.load
        enemylib.load = lambda eid: dict(real(eid), kind="clone")   # (a clone needs a DLC base: not available here)
        try:
            with self.assertRaises(enemylib.EnemyLibError):
                enemylib.duplicate("tuid1")
        finally:
            enemylib.load = real
        self.assertEqual(len(os.listdir(enemylib.LIB)), 1)

    def test_export_import_keeps_it(self):
        a = enemylib.save(entry())
        out = enemylib.export_pack("tuid1", os.path.join(self.tmp, "out"))
        with zipfile.ZipFile(out) as z:
            self.assertEqual(json.loads(z.read("enemy.json"))["uuid"], a["uuid"])
            ids = json.loads(z.read("ids.json"))   # (the pair an OpenHoD install copies: hodlib/forkids.py)
            self.assertEqual((ids["version"], ids["enemy"]["uuid"], ids["enemy"]["name"]), (1, a["uuid"], a["name"]))
        data = open(out, "rb").read()
        enemylib.delete("tuid1")
        r = enemylib.import_pack(data)
        self.assertEqual(enemylib.load(r["id"])["uuid"], a["uuid"])
        # imported again while the first is here: a new id, the same uuid, and the page is told (twins)
        r2 = enemylib.import_pack(data)
        self.assertNotEqual(r2["id"], r["id"])
        self.assertTrue(any("same identity" in n for n in r2["notes"]), r2["notes"])
        twins = {e["id"]: e.get("uuid_twins") for e in enemylib.list_all()}
        self.assertEqual(twins[r["id"]], [r2["id"]])
        self.assertEqual(twins[r2["id"]], [r["id"]])

    def test_new_identity_clears_the_twin(self):
        a = enemylib.save(entry())
        out = enemylib.export_pack("tuid1", os.path.join(self.tmp, "out"))
        r = enemylib.import_pack(open(out, "rb").read())
        self.assertEqual(r["id"] != "tuid1", True)
        b = enemylib.new_identity(r["id"])
        self.assertNotEqual(b["uuid"], a["uuid"])
        self.assertEqual(b["forked_from"]["uuid"], a["uuid"])
        self.assertTrue(all("uuid_twins" not in e for e in enemylib.list_all()))
        self.assertEqual(enemylib.load(r["id"])["uuid"], b["uuid"])

    def test_old_pack_gets_the_content_hash_uuid(self):
        old = enemylib.validate(entry())   # (a pack made before UUIDs: no uuid in its enemy.json)
        raw = json.dumps(old, indent=1).encode()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("enemy.json", raw)
        want = identity.migrate_hodenemy(hashlib.sha256(raw).hexdigest())
        r = enemylib.import_pack(buf.getvalue())
        self.assertEqual(enemylib.load(r["id"])["uuid"], want)

    def test_new_mints(self):
        # new() needs the game's content; its entry is built as the others: check the minting line is there
        src = open(os.path.join(TOOLS, "hodlib", "enemylib.py"), encoding="utf-8").read()
        self.assertEqual(src.count('"uuid": identity.mint()'), 2)   # (new and _new_own)


if __name__ == "__main__":
    unittest.main()
