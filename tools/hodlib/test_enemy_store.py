"""The store for enemies read from other games (hodlib/enemy_store.py), with a made-up reader."""
import json
import os
import shutil
import sys
import tempfile
import threading
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import cotm_enemies, enemy_store as es  # noqa: E402
from hodlib.scratch import ownrom  # noqa: E402


class Rom:
    release = "AAME"

    def __init__(self, data):
        self.data = data


class Store(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="hod-store-")
        self.keep = ownrom.DATA_DIR, cotm_enemies.Rom, cotm_enemies.read
        ownrom.DATA_DIR = self.dir
        cotm_enemies.Rom = Rom
        cotm_enemies.read = self.reader
        self.times, self.fail, self.wait = 0, None, None

    def tearDown(self):
        ownrom.DATA_DIR, cotm_enemies.Rom, cotm_enemies.read = self.keep
        es._marks.clear()
        shutil.rmtree(self.dir, ignore_errors=True)

    def reader(self, rom, key, progress=None):
        self.times += 1
        if self.wait:
            self.wait.wait(5)
        if progress:
            progress(50, 100)
        if self.fail:
            raise self.fail
        return {"key": key, "n": self.times, "box": (1, 2), "size": len(rom.data)}

    def files(self):
        return sorted(os.path.relpath(os.path.join(d, f), self.dir) for d, _, fs in os.walk(self.dir) for f in fs)

    def test_read_once(self):
        rom, seen = Rom(b"rom one"), []
        self.assertFalse(es.has(rom, "cotm:skeleton"))
        a = es.read(rom, "cotm:skeleton", lambda done, of: seen.append((done, of)))
        self.assertEqual((a["n"], a["box"], seen), (1, [1, 2], [(50, 100)]))
        self.assertTrue(es.has(rom, "cotm:skeleton"))
        self.assertEqual(es.read(rom, "cotm:skeleton"), a)
        self.assertEqual(es.read(b"rom one", "cotm:skeleton"), a)
        self.assertEqual(self.times, 1)
        self.assertEqual(len(self.files()), 1)
        self.assertTrue(self.files()[0].startswith(es.FOLDER))

    def test_another_rom_or_enemy(self):
        es.read(Rom(b"rom one"), "cotm:skeleton")
        es.read(Rom(b"rom two"), "cotm:skeleton")
        es.read(Rom(b"rom one"), "cotm:bat")
        self.assertEqual((self.times, len(self.files())), (3, 3))

    def test_a_changed_reader_reads_anew(self):
        rom = Rom(b"rom")
        es.read(rom, "cotm:skeleton")
        es._marks["cotm"] = "another reader"
        self.assertFalse(es.has(rom, "cotm:skeleton"))
        self.assertEqual(es.read(rom, "cotm:skeleton")["n"], 2)
        self.assertEqual(len(self.files()), 1, "the old one is replaced")

    def test_the_mark_follows_the_code_not_the_place(self):
        def mark(text, name):
            h = es.hashlib.sha256()
            es._feed(h, compile(text, name, "exec"))
            return h.hexdigest()
        a = "def f(x):\n    return x in {'a', 'b', 'c'} and x + 1\n"
        self.assertEqual(mark(a, "C:/one.py"), mark("# a comment\n\n" + a, "D:/two.py"))
        self.assertNotEqual(mark(a, "one"), mark(a.replace("+ 1", "+ 2"), "one"))
        self.assertNotEqual(mark(a, "one"), mark(a.replace("+", "-"), "one"))
        self.assertEqual(es.reader_mark("cotm"), es.reader_mark("cotm"))
        self.assertTrue(all(isinstance(__import__("hodlib." + m, fromlist=["x"]), types.ModuleType) for m in es.READERS["cotm"][1]))

    def test_in_the_packaged_program(self):
        """Nuitka's loader has no get_code: the mark is the build's then, and every enemy can still be read."""
        from unittest import mock
        spec = types.SimpleNamespace(loader=types.SimpleNamespace())
        self.addCleanup(es._marks.clear)
        marks = []
        for build in ("one", "one", "two"):
            es._marks.clear()
            with open(os.path.join(self.dir, "built_from.json"), "w", encoding="utf-8") as f:
                json.dump({"version": "1.0.0", "sources": build}, f)
            with mock.patch("importlib.util.find_spec", return_value=spec), mock.patch("hodlib.apprun.program", return_value=os.path.join(self.dir, "hodtools.exe")):
                marks.append(es.reader_mark("cotm"))
        self.assertEqual(marks[0], marks[1])
        self.assertNotEqual(marks[0], marks[2])
        with mock.patch("importlib.util.find_spec", return_value=spec):      # (no stamp beside it: the program file itself)
            es._marks.clear()
            self.assertTrue(es.reader_mark("cotm"))

    def test_damaged_files(self):
        rom = Rom(b"rom")
        for n, damage in enumerate((b"", b"{", b"[]", b"\xff\xfe", None), 1):
            es.read(rom, "cotm:skeleton")
            p = os.path.join(self.dir, self.files()[0])
            if damage is None:                              # (a number changed by hand)
                with open(p, encoding="utf-8") as f:
                    j = json.load(f)
                j["data"]["n"] = 99
                damage = json.dumps(j).encode()
            with open(p, "wb") as f:
                f.write(damage)
            self.assertEqual(es.read(rom, "cotm:skeleton")["n"], n + 1)

    def test_a_reading_that_ends_early_keeps_nothing(self):
        self.fail = RuntimeError("stopped by the user")
        with self.assertRaises(RuntimeError):
            es.read(Rom(b"rom"), "cotm:skeleton")
        self.assertEqual(self.files(), [])

    def test_a_folder_that_can_not_be_written(self):
        with open(os.path.join(self.dir, es.FOLDER), "w") as f:
            f.write("a file where the folder goes")
        self.assertEqual(es.read(Rom(b"rom"), "cotm:skeleton")["n"], 1)

    def test_two_at_once_read_once(self):
        self.wait, got = threading.Event(), []
        ts = [threading.Thread(target=lambda: got.append(es.read(Rom(b"rom"), "cotm:skeleton")["n"])) for _ in range(3)]
        for t in ts:
            t.start()
        self.wait.set()
        for t in ts:
            t.join()
        self.assertEqual((got, self.times), ([1, 1, 1], 1))

    def test_bad_keys(self):
        for k in ("cotm:../../x", "cotm:", "skeleton", "other:skeleton", None, "cotm:Skeleton", "cotm:a\n"):
            with self.assertRaises(es.StoreError):
                es.read(Rom(b"rom"), k)
        self.assertEqual(self.files(), [])

    def test_never_packed(self):
        from hodlib import library
        self.assertTrue(ownrom.data_dir().startswith(self.dir))
        ownrom.DATA_DIR = None
        self.assertEqual(os.path.relpath(es.root(), library.ROOT).replace("\\", "/"), "tools/modloader/loader_data/" + es.FOLDER)
        import make_package
        self.assertIn("loader_data", make_package.TOOL_DIRS["modloader"])


if __name__ == "__main__":
    unittest.main()
