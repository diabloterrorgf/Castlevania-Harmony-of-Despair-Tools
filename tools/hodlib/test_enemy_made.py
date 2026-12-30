"""The kept made files of an enemy (hodlib/enemy_made.py): made-up parts; and with the player's Circle of the Moon and Order of Ecclesia ROMs
(HOD_COTM_ROM or work/cotm_rom, HOD_OOE_ROM or the .zip in the main checkout) and an OpenHoD build's stamp, that an install with them is the same
to the byte as one without.

  .venv/Scripts/python.exe -I tools/hodlib/test_enemy_made.py"""
import glob
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOOLS, os.path.join(TOOLS, "modloader")]
os.environ.setdefault("HOD_TEST_GAME_LIBRARY", tempfile.mkdtemp(prefix="hod-made-yg-"))
import test_phone as T  # noqa: E402

MAIN = T.main_checkout()
CIRCLE = os.environ.get("HOD_COTM_ROM") or next(iter(glob.glob(os.path.join(glob.escape(MAIN), "work", "cotm_rom", "*.gba"))), "")
ECCLESIA = os.environ.get("HOD_OOE_ROM") or next(iter(glob.glob(os.path.join(glob.escape(MAIN), "Castlevania - Order of Ecclesia (USA)*.zip"))), "")
STAMP = os.environ.get("HOD_TEST_STAMP") or next(iter(sorted(glob.glob(os.path.join(glob.escape(MAIN), "recomps", "hodfork", "game_train24*", "openhod.json")), reverse=True)), "")
GAME = os.path.join(MAIN, "game", "game-data")
REAL = all(os.path.isfile(p) for p in (CIRCLE, ECCLESIA, STAMP, os.path.join(GAME, "default.xex")))
if REAL:   # (before hodlib is imported: a chapter is only made beside the game its art comes from)
    _dir = tempfile.mkdtemp(prefix="hod-made-paths-")
    os.environ["HOD_PATHS_JSON"] = os.path.join(_dir, "paths.json")
    with open(os.environ["HOD_PATHS_JSON"], "w", encoding="utf-8") as _f:
        json.dump({"exe": os.path.join(os.path.dirname(STAMP), "OpenHoD.exe"), "game_data": GAME, "content_root": os.path.join(MAIN, "recomps", "gamefiles", "user")}, _f)
from hodlib import enemy_made as M  # noqa: E402
from hodlib.scratch import ownrom  # noqa: E402

KEY = "0123456789" * 4
MADE = {"sprite": {"p_x.opd": b"opd", "c_x.col": b""}, "portrait": {"portrait.dds": b"dds" * 99}, "sound": {"VX.xwb": bytes(range(256))},
        "frames": [(1, -2, [(0, 1, 2, 3)]), (0, 0, [])]}


class Store(unittest.TestCase):
    def setUp(self):
        self.dir, self.keep = tempfile.mkdtemp(prefix="hod-made-"), (ownrom.DATA_DIR, M.LIMIT)
        ownrom.DATA_DIR = self.dir

    def tearDown(self):
        ownrom.DATA_DIR, M.LIMIT = self.keep
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, k=KEY):
        return os.path.join(M.root(), k + M.EXT)

    def test_kept(self):
        self.assertIsNone(M.load(KEY))
        M.save(KEY, MADE)
        self.assertEqual(M.load(KEY), MADE)
        self.assertEqual(os.listdir(M.root()), [KEY + M.EXT])

    def test_no_key(self):
        for k in ("", None, "../x", KEY[:-1]):
            M.save(k, MADE)
            self.assertIsNone(M.load(k))
        self.assertFalse(os.path.exists(M.root()))

    def test_damaged(self):
        """Any one byte changed, a piece missing or too much: none, and saved again it is there again."""
        M.save(KEY, MADE)
        with open(self.path(), "rb") as f:
            good = f.read()
        for bad in [good[:i] + bytes([good[i] ^ 1]) + good[i + 1:] for i in range(0, len(good), 7)] + [good[:-1], good + b"x", b"", good[:40]]:
            with open(self.path(), "wb") as f:
                f.write(bad)
            self.assertIsNone(M.load(KEY))
        M.save(KEY, MADE)
        self.assertEqual(M.load(KEY), MADE)

    def test_limit(self):
        """Over the limit the ones not used for the longest go, the one just used stays."""
        keys = [("%d" % i) * 40 for i in range(6)]
        big = dict(MADE, sound={"x": bytes(10000)})
        for i, k in enumerate(keys[:5]):
            M.save(k, big)
            os.utime(self.path(k), (1000 + i, 1000 + i))
        M.load(keys[0])
        M.LIMIT = 45000
        M.save(keys[5], big)
        self.assertEqual([k for k in keys if os.path.exists(self.path(k))], [keys[0], keys[3], keys[4], keys[5]][-4:])
        M.LIMIT = 100
        M.save(KEY, big)                          # (one that is too large by itself)
        self.assertFalse(os.path.exists(self.path()))

    def test_half_written(self):
        os.makedirs(M.root())
        old, new = os.path.join(M.root(), "a.part"), os.path.join(M.root(), "b.part")
        for p in (old, new):
            open(p, "wb").close()
        os.utime(old, (1000, 1000))
        M.save(KEY, MADE)
        self.assertEqual((os.path.exists(old), os.path.exists(new)), (False, True))      # (the new one may be another program's, at work)

    def test_two_at_once(self):
        bad = []

        def work():
            for _ in range(40):
                M.save(KEY, MADE)
                if M.load(KEY) not in (None, MADE):
                    bad.append(1)
        ts = [threading.Thread(target=work) for _ in range(6)]
        [t.start() for t in ts], [t.join() for t in ts]
        self.assertEqual((bad, M.load(KEY)), ([], MADE))

    def test_no_folder(self):
        with open(os.path.join(self.dir, M.FOLDER), "w") as f:
            f.write("a file where the folder should be")
        M.save(KEY, MADE)
        self.assertIsNone(M.load(KEY))

    def test_code_changed_while_running(self):
        """A file of the tools that is newer than this process: nobody knows which code runs, so nothing is kept."""
        self.assertLess(abs(time.time_ns() - M._started()), 3600 * 10 ** 9)
        self.assertLess(M._started(), time.time_ns())
        real, here = list(M._mark), M._HERE
        try:
            M._HERE = os.path.join(self.dir, "hodlib")
            os.makedirs(M._HERE)
            p = os.path.join(M._HERE, "a.py")
            open(p, "w").close()
            M._mark.clear()
            self.assertEqual(M.mark(), "")
            os.utime(p, (1000, 1000))                     # (unpacked with an old date: put there just now all the same)
            M._mark.clear()
            self.assertEqual(M.mark(), "")
            os.remove(p)
            M._mark.clear()
            self.assertTrue(M.mark())
        finally:
            M._HERE, M._mark[:] = here, real

    def test_key(self):
        """Everything the files depend on changes the key."""
        pic, wav = os.path.join(self.dir, "a.png"), os.path.join(self.dir, "a.wav")
        for p in (pic, wav):
            with open(p, "wb") as f:
                f.write(b"one")
        own = {"name": "DLL_AAAAA", "stem": "tag", "frames": [{"src": 0}], "anims": []}
        e = {"sounds": [{"name": "a", "file": "a.wav"}], "bestiary": {"x": 1}}
        k = lambda e=e, own=own, pics=(pic,), wavs=(wav,), portrait=None: M.key(e, own, pics, wavs, portrait)  # noqa: E731
        a = k()
        self.assertRegex(a, M.KEY_RE)
        self.assertEqual(a, k())
        others = [k(own=dict(own, stem="gat")), k(own=dict(own, frames=[{"src": 1}])), k(e=dict(e, sounds=[dict(e["sounds"][0], heard="everywhere")])),
                  k(e=dict(e, bestiary=None)), k(portrait=pic)]
        for p in (pic, wav):
            with open(p, "wb") as f:
                f.write(b"two")
            others.append(k())
        real, M._mark[:] = list(M._mark), ["other tools"]
        try:
            others.append(k())
            M._mark[:] = [""]
            self.assertEqual(k(), "")                 # (nobody knows which code runs: not kept)
        finally:
            M._mark[:] = real
        self.assertEqual(len({a, *others}), 1 + len(others))
        self.assertEqual(k(own=dict(own, **{"from": {"base": "x"}}, frames=[{"game": 0}])), "")      # (the game's own pictures)


class Phone(unittest.TestCase):
    """The Android app's (ownrom.KEPT)."""

    def setUp(self):
        self.dir, self.keep = tempfile.mkdtemp(prefix="hod-made-"), (M.PHONE_LIMIT, M.FREE, list(M._mark))
        ownrom.KEPT = os.path.join(self.dir, "modloader", "roms")

    def tearDown(self):
        ownrom.KEPT = None
        M.PHONE_LIMIT, M.FREE, M._mark[:] = self.keep
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_place(self):
        """Beside the ROMs in the app's own folder, not in the save folder; whole."""
        self.assertEqual(M.root(), os.path.join(self.dir, "modloader", M.FOLDER))
        M.save(KEY, MADE)
        self.assertEqual(M.load(KEY), MADE)
        self.assertEqual(os.listdir(self.dir), ["modloader"])

    def test_mark(self):
        """The app unpacks its tools in the process that then runs them: files younger than it count, and what is in them does."""
        here, M._HERE = M._HERE, os.path.join(self.dir, "code")
        try:
            os.makedirs(M._HERE)
            seen = set()
            for text in ("a = 1", "a = 2"):
                with open(os.path.join(M._HERE, "maker.py"), "w") as f:
                    f.write(text)
                M._mark.clear()
                seen.add(M.mark())
            self.assertEqual(len(seen - {""}), 2)
        finally:
            M._HERE = here

    def test_edition(self):
        """Another ROM, another key; one that can't be read keeps nothing."""
        own = {"name": "DLL_AAAAA", "stem": "tag", "frames": [{"src": 0}], "anims": [], "rom": {"game": "AAME"}}
        real, seen = ownrom.kept_reader, []
        try:
            for sha in ("1" * 64, "2" * 64):
                ownrom.kept_reader = lambda _own, sha=sha: ownrom._KeptFiles(None, {"rom.gba": ({}, sha)})
                seen.append(M.key({}, own, (), (), None))

            def gone(_own):
                raise ownrom.RomNeeded("a ROM", "not taken on this device")
            ownrom.kept_reader = gone
            self.assertEqual(M.key({}, own, (), (), None), "")
        finally:
            ownrom.kept_reader = real
        self.assertEqual([bool(M.KEY_RE.match(k)) for k in seen], [True, True])
        self.assertNotEqual(*seen)

    def fill(self, n=4):
        keys = ["%040x" % i for i in range(n)]
        for i, k in enumerate(keys):
            M.save(k, dict(MADE, sprite={"p.opd": bytes(10000)}))
            os.utime(os.path.join(M.root(), k + M.EXT), (1000 + i, 1000 + i))
        return keys

    def here(self):
        return sorted(f[:-len(M.EXT)] for f in os.listdir(M.root()))

    def test_space(self):
        """The oldest go for what needs the space, and only as many as it needs; all with clear(); none are kept on a disk that is nearly full."""
        keys = self.fill()
        self.assertEqual(M.make_room(0), 0)
        self.assertEqual(M.make_room(-5), 0)
        self.assertEqual(self.here(), keys)
        gone = M.make_room(12000, M.root())
        self.assertGreaterEqual(gone, 12000)
        self.assertEqual(self.here(), keys[2:])
        self.assertEqual(M.make_room(1 << 40), 0)                 # (all of them wouldn't do: they stay)
        self.assertEqual(self.here(), keys[2:])
        self.assertEqual(M.make_room(5, os.path.join(self.dir, "nowhere")), 0)
        self.fill()
        M.clear()
        self.assertEqual(self.here(), [])
        M.FREE = 1 << 60
        M.save(KEY, MADE)
        self.assertEqual(self.here(), [])

    def test_limit(self):
        M.PHONE_LIMIT = 45000
        self.assertEqual(self.fill(9)[-4:], self.here())

    def test_a_level_needs_the_space(self):
        """phone_content._room and the build of the game's program take it from here before they give up."""
        import phone_code
        import phone_content
        keys, free = self.fill(), 1 << 30
        size = os.path.getsize(os.path.join(M.root(), keys[0] + M.EXT))
        real, phone_content.shutil = phone_content.shutil, type("S", (), {"disk_usage": staticmethod(lambda _p: type("U", (), {"free": free}))})
        try:
            phone_content._room(self.dir, free - phone_content.SPARE, "It")
            self.assertEqual(self.here(), keys)
            phone_content._room(self.dir, free - phone_content.SPARE + 5, "It")
            self.assertEqual(self.here(), keys[1:])
            with self.assertRaises(phone_content.ContentError):
                phone_content._room(self.dir, free, "It")
            self.assertEqual(self.here(), keys[1:])
        finally:
            phone_content.shutil = real
        keys = self.fill()
        code = phone_code.Code.__new__(phone_code.Code)
        code.folder, code.needs, code.free = self.dir, lambda: free, lambda: free + phone_code.SPARE - size - 1
        self.assertLessEqual(code.short(), 0)
        self.assertEqual(self.here(), keys[2:])


@unittest.skipUnless(REAL, "the two ROMs, the game's files or an OpenHoD build are not here")
class Installs(unittest.TestCase):
    def test_same_to_the_byte(self):
        import test_phone_content as C
        import test_phone_roms as R
        from hodlib import chapterpack, enemyimport, scriptenemies
        from hodlib.scratch import ownedit
        from hodlib.stage import SetFile
        top, keep, load = tempfile.mkdtemp(prefix="hod-made-"), ownrom.DATA_DIR, M.load
        os.environ["HOD_IMPORT_ALL"] = "1"
        try:
            ownrom.DATA_DIR = os.path.join(top, "data")
            made = os.path.join(top, "made")
            os.makedirs(made)
            with zipfile.ZipFile(ECCLESIA) as z:
                nds = z.extract(next(n for n in z.namelist() if n.lower().endswith(".nds")), top)
            recipes = [R.packed(made, rom, list(enemyimport.behaviours(g)["enemies"])[20:23]) for g, rom in (("cotm", CIRCLE), ("ooe", nds))]
            pack = C.chapter(made, "six.hodchapter", "Six", R.UUIDS[1], set_data=SetFile().serialize(), recipe=dict(recipes[0], enemies=[e for r in recipes for e in r["enemies"]]))
            for n in ownrom.pack_needs(pack):
                ownrom.take(n["own"], CIRCLE if n["kind"] == "gba-rom" else nds)

            def install(name):
                mk, hd = os.path.join(top, name, "mk"), os.path.join(top, name, "hd")
                os.makedirs(mk), os.makedirs(hd)
                t = time.perf_counter()
                chapterpack.install(pack, mk, hd, 21, 12, game_data=GAME)
                t, out = time.perf_counter() - t, {}
                for d, _dirs, files in os.walk(mk):
                    for f in files:
                        with open(os.path.join(d, f), "rb") as fh:
                            out[os.path.relpath(os.path.join(d, f), mk)] = fh.read()
                return out, t
            used, one = set(), scriptenemies._made

            def watched(*a):                          # (which files' code makes an enemy)
                sys.setprofile(lambda frame, *_a: used.add(frame.f_code.co_filename))
                try:
                    return one(*a)
                finally:
                    sys.setprofile(None)
                    scriptenemies._made = one         # (one is enough: it is slow)
            M.load, scriptenemies._made = lambda k: None, watched
            install("watched")
            without, t0 = install("without")
            M.load = load
            ours = {os.path.relpath(p, TOOLS).replace("\\", "/") for p in used if os.path.isabs(p) and os.path.normcase(p).startswith(os.path.normcase(TOOLS))}
            self.assertIn("hodlib/enemysounds.py", ours)
            self.assertEqual([p for p in ours if not p.startswith("hodlib/")], [], "code outside hodlib took part: mark() must cover it")
            real, ownedit.make_art = ownedit.make_art, None           # (it would fail if anything were made)
            try:
                kept, t1 = install("kept")
            finally:
                ownedit.make_art = real
            self.assertGreaterEqual(len(os.listdir(M.root())), 6)
            self.assertGreater(len([p for p in kept if p.endswith(".opd")]), 5)
            self.assertEqual(sorted(kept), sorted(without))
            for p, b in kept.items():
                if os.path.basename(p) == "mod.json":                 # (the time of the install stands in it)
                    a, c = json.loads(b), json.loads(without[p])
                    self.assertEqual(dict(a, installed=""), dict(c, installed=""))
                else:
                    self.assertEqual(b, without[p], p)
            for p in glob.glob(os.path.join(glob.escape(M.root()), "*")):
                with open(p, "r+b") as f:
                    f.seek(-5, 2)
                    f.write(b"spoil")
            again, _t = install("again")
            self.assertEqual({p: b for p, b in again.items() if "enemy" in p}, {p: b for p, b in without.items() if "enemy" in p})
            print("an install of six enemies: %.2f s, with their files kept %.2f s; %.1f MB kept" % (
                t0, t1, sum(os.path.getsize(p) for p in glob.glob(os.path.join(glob.escape(M.root()), "*"))) / 1e6))
        finally:
            M.load, ownrom.DATA_DIR = load, keep
            os.environ.pop("HOD_IMPORT_ALL", None)
            shutil.rmtree(top, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(warnings="ignore")
