"""Tests of a custom enemy's own sounds (hodlib/enemysounds.py and what uses it). No ffmpeg, game or kit needed: WAVs
are made with the wave module in a temp folder.

  python -m unittest hodlib.test_enemysounds     (from the tools folder)
"""
import io
import os
import shutil
import sys
import tempfile
import unittest
import wave

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import cotm_enemy_audio as cea, customenemies, enemyai, enemyclone, enemylib, enemysounds as es, xact  # noqa: E402


def wav_bytes(seconds=0.1, rate=es.RATE, channels=1, width=2, value=1000):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        n = int(seconds * rate)
        w.writeframes((value.to_bytes(2, "little", signed=True) * channels) * n if width == 2 else b"\x80" * n * channels)
    return b.getvalue()


def clip(seconds=0.1):
    return es.read_wav_bytes(wav_bytes(seconds)) if hasattr(es, "read_wav_bytes") else (
        (1000).to_bytes(2, "little", signed=True) * int(seconds * es.RATE), int(seconds * es.RATE))


class CleanSounds(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(es.clean_sounds("X", None), [])
        self.assertEqual(es.clean_sounds("X", []), [])

    def test_good(self):
        out = es.clean_sounds("X", [{"name": "Roar", "file": "a_1.wav", "extra": 1}, {"name": "Hit 2", "file": "b-2.wav"}])
        self.assertEqual(out, [{"name": "Roar", "file": "a_1.wav"}, {"name": "Hit 2", "file": "b-2.wav"}])
        self.assertEqual(es.names(out), ["Roar", "Hit 2"])

    def test_errors(self):
        bad = [
            "text", [1], [{"name": "", "file": "a.wav"}], [{"name": "x" * 25, "file": "a.wav"}],
            [{"name": "bad!", "file": "a.wav"}], [{"name": " lead", "file": "a.wav"}],
            [{"name": "A", "file": "a.wav"}, {"name": "a", "file": "b.wav"}],      # (ignoring case)
            [{"name": "A", "file": "../a.wav"}], [{"name": "A", "file": "a.mp3"}], [{"name": "A"}],
            [{"name": "S%d" % i, "file": "f%d.wav" % i} for i in range(es.MAX_SOUNDS + 1)],
        ]
        for b in bad:
            with self.assertRaises(es.SoundError, msg=repr(b)[:60]):
                es.clean_sounds("X", b)
        self.assertEqual(len(es.clean_sounds("X", [{"name": "S%d" % i, "file": "f%d.wav" % i} for i in range(es.MAX_SOUNDS)])),
                         es.MAX_SOUNDS)


class Names(unittest.TestCase):
    def test_tags(self):
        self.assertEqual(es.clone_tag("DLL_AB12C"), "C_AB12C")
        self.assertEqual(es.copy_tag("zombi.190"), "B_zombi_190")
        for f, a in ((es.clone_tag, "DLL_AB12"), (es.clone_tag, "AB12C"), (es.copy_tag, "zombi190"), (es.copy_tag, "zombi.19")):
            with self.assertRaises(es.SoundError):
                f(a)

    def test_bank_and_cue_names(self):
        self.assertEqual(es.bank_name("C_AB12C"), "VX_ENEMY_C_AB12C")
        self.assertEqual(es.bank_name("C_AB12C", True), "VXJ_ENEMY_C_AB12C")
        self.assertEqual(es.cue_name("C_AB12C", 3), "VX_C_AB12C_S03")
        self.assertEqual(es.cue_name("C_AB12C", 15, True), "VXJ_C_AB12C_S15")
        with self.assertRaises(es.SoundError):
            es.cue_name("C_AB12C", 16)


class Bank(unittest.TestCase):
    def test_build_bank_both_languages(self):
        files = es.build_bank("C_AB12C", [clip(0.1), clip(0.2)])
        self.assertEqual(sorted(files), ["VXJ_ENEMY_C_AB12C.xsb", "VXJ_ENEMY_C_AB12C.xwb",
                                         "VX_ENEMY_C_AB12C.xsb", "VX_ENEMY_C_AB12C.xwb"])
        self.assertIn(b"VX_C_AB12C_S01", files["VX_ENEMY_C_AB12C.xsb"])
        self.assertIn(b"VXJ_C_AB12C_S01", files["VXJ_ENEMY_C_AB12C.xsb"])
        self.assertNotIn(b"VXJ_C_AB12C_S00", files["VX_ENEMY_C_AB12C.xsb"])
        real = len(files["VX_ENEMY_C_AB12C.xsb"]) + len(files["VX_ENEMY_C_AB12C.xwb"])
        self.assertLess(abs(es.bank_bytes([clip(0.1), clip(0.2)]) - real), 200)   # (an estimate: shorter placeholder names)

    def test_heard(self):
        got = es.clean_sounds("x", [{"name": "Hit", "file": "a.wav"}, {"name": "Bell", "file": "b.wav", "heard": "everywhere"},
                                    {"name": "Low", "file": "c.wav", "heard": "near"}])
        self.assertEqual(got, [{"name": "Hit", "file": "a.wav"}, {"name": "Bell", "file": "b.wav", "heard": "everywhere"},
                               {"name": "Low", "file": "c.wav"}])
        self.assertEqual(es.nears(got), [True, False, True])
        with self.assertRaises(es.SoundError):
            es.clean_sounds("x", [{"name": "Hit", "file": "a.wav", "heard": "far"}])
        files = es.build_bank("C_AB12C", [clip(0.1)] * 3, es.nears(got))
        for pre in ("VX", "VXJ"):   # (the game's distance block on all but the one heard everywhere, as loud close by)
            sb = xact.read_soundbank(files[pre + "_ENEMY_C_AB12C.xsb"], check_crc=False)
            self.assertEqual([(s.flags, s.volume, s.rpc) for s in sb.sounds],
                             [(2, 140, cea.DISTANCE_RPC), (0, 110, b""), (2, 140, cea.DISTANCE_RPC)])

    def test_limits(self):
        with self.assertRaises(es.SoundError):
            es.build_bank("C_AB12C", [])
        with self.assertRaises(es.SoundError):
            es.build_bank("C_AB12C", [clip(0.01)] * (es.MAX_SOUNDS + 1))
        with self.assertRaises(es.SoundError):   # (too long together: 2 x 10 s is over 1.5 MB of PCM16 at 22050 Hz)
            es.build_bank("C_AB12C", [clip(10)] * 4)
        with self.assertRaises(es.SoundError):
            es.build_bank("bad tag!", [clip(0.1)])

    def test_read_wav(self):
        d = tempfile.mkdtemp()
        try:
            def put(name, blob):
                p = os.path.join(d, name)
                with open(p, "wb") as f:
                    f.write(blob)
                return p
            data, n = es.read_wav(put("ok.wav", wav_bytes(0.1)))
            self.assertEqual(n, int(0.1 * es.RATE))
            self.assertEqual(len(data), n * 2)
            for blob in (wav_bytes(0.1, rate=44100), wav_bytes(0.1, channels=2), wav_bytes(11), b"junk"):
                with self.assertRaises(es.SoundError):
                    es.read_wav(put("bad.wav", blob))
            with self.assertRaises(es.SoundError):
                es.read_wav(os.path.join(d, "missing.wav"))
        finally:
            shutil.rmtree(d, ignore_errors=True)


SCRIPT = 'state a:\n    sound "%s"\n    wait 5\n'


class ScriptSounds(unittest.TestCase):
    def compile(self, name, sounds):
        return enemyai.compile_script(SCRIPT % name, sounds=sounds)

    def test_name_to_place_case_insensitive(self):
        a = self.compile("Roar", ["Hit", "Roar"])[0]
        b = self.compile("rOAR", ["Hit", "Roar"])[0]
        c = self.compile("Hit", ["Hit", "Roar"])[0]
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_unknown_name(self):
        with self.assertRaises(enemyai.ScriptError) as cm:
            self.compile("Nope", ["Roar"])
        self.assertIn("Nope", str(cm.exception))
        self.assertIn("Roar", str(cm.exception))

    def test_no_sounds(self):
        for sounds in (None, []):
            with self.assertRaises(enemyai.ScriptError) as cm:
                self.compile("Roar", sounds)
            self.assertIn("no sounds", str(cm.exception))


class CheckProject(unittest.TestCase):
    SND = [{"name": "Roar", "file": "a_1.wav"}]

    def run_check(self, **kw):
        e = {"id": "tsnd1", "base": "zombi", "name": "Z"}
        e.update(kw)
        return customenemies.check_project({"custom_enemies": [e]})[0][0]

    def test_basegame_copy_accepted(self):
        c = self.run_check(sounds=self.SND)
        self.assertEqual(c["sounds"], self.SND)
        self.assertNotIn("sounds", self.run_check())
        self.assertNotIn("sounds", self.run_check(sounds=[]))

    def test_variant_refused(self):
        with self.assertRaises(customenemies.CustomEnemyError):
            self.run_check(base="DLL_FCzombi", sounds=self.SND)

    def test_boss_copy_refused(self):
        with self.assertRaises(customenemies.CustomEnemyError):
            self.run_check(base="fafni", sounds=self.SND)

    def test_bad_list_refused(self):
        with self.assertRaises(customenemies.CustomEnemyError):
            self.run_check(sounds=[{"name": "Roar", "file": "../x.wav"}])

    def test_ai_names_the_sounds(self):
        ai = {"mode": "extend", "level": "script", "script": SCRIPT % "Roar"}
        self.assertEqual(self.run_check(sounds=self.SND, ai=ai)["ai"]["script"], SCRIPT % "Roar")
        with self.assertRaises(customenemies.CustomEnemyError):
            self.run_check(ai=ai)


class WriteSounds(unittest.TestCase):
    def xex(self):
        at = 0x1000   # (a header with its image offset 0x1000, as _be32(x, 8) reads it)
        x = bytearray(at + enemyclone.AI_OFFSET + enemyclone.AI_SIZE)
        x[0:4] = b"XEX2"
        x[8:12] = at.to_bytes(4, "big")
        return bytes(x), at + enemyclone.AI_OFFSET + enemyclone.SOUNDS_AT

    def test_record(self):
        x, at = self.xex()
        y = enemyclone.write_sounds(x, "C_AB12C", 3)
        self.assertEqual(len(y), len(x))
        self.assertEqual(y[at:at + 8], b"HAIS\x03\0\0\0")
        self.assertEqual(y[at + 8:at + enemyclone.SOUNDS_SIZE], b"C_AB12C".ljust(32, b"\0"))
        self.assertEqual(y[:at], x[:at])
        self.assertEqual(y[at + enemyclone.SOUNDS_SIZE:], x[at + enemyclone.SOUNDS_SIZE:])

    def test_cleared_and_refused(self):
        x, at = self.xex()
        y = enemyclone.write_sounds(x, "C_AB12C", 3)
        self.assertEqual(enemyclone.write_sounds(y, None, 0), x)
        for tag, n in (("bad tag", 1), ("C_AB12C", 17)):
            with self.assertRaises(enemyclone.CloneError):
                enemyclone.write_sounds(x, tag, n)
        with self.assertRaises(enemyclone.CloneError):
            enemyclone.write_sounds(b"XEX2" + bytes(8), "C_AB12C", 1)


class LibraryPack(unittest.TestCase):
    """The library keeps sounds on a base-game copy and its .hodenemy carries the WAV files."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = (enemylib.LIB, enemylib.ASSETS, enemylib.EXPORTS if hasattr(enemylib, "EXPORTS") else None)
        enemylib.LIB = os.path.join(self.tmp, "enemies")
        enemylib.ASSETS = os.path.join(self.tmp, "assets")
        os.makedirs(enemylib.LIB)
        os.makedirs(enemylib.ASSETS)
        with open(os.path.join(enemylib.ASSETS, "a_1.wav"), "wb") as f:
            f.write(wav_bytes(0.1))

    def tearDown(self):
        enemylib.LIB, enemylib.ASSETS = self.old[0], self.old[1]
        shutil.rmtree(self.tmp, ignore_errors=True)

    def entry(self):
        return {"id": "tsnd2", "base": "zombi", "name": "Z", "version": 1, "modified": 1, "sounds": [{"name": "Roar", "file": "a_1.wav"}],
                "ai": {"mode": "extend", "level": "script", "script": SCRIPT % "Roar"}}

    def test_validate_keeps_sounds_and_compiles_ai(self):
        e = enemylib.validate(self.entry())
        self.assertEqual(e["sounds"], [{"name": "Roar", "file": "a_1.wav"}])
        self.assertNotIn("ai_error", e)

    def test_export_import_roundtrip(self):
        enemylib.save(self.entry())
        out = enemylib.export_pack("tsnd2", os.path.join(self.tmp, "out"))
        import zipfile
        with zipfile.ZipFile(out) as z:
            self.assertIn("sounds/a_1.wav", z.namelist())
            data = open(out, "rb").read()
        # a clash: the same name holding other bytes here -> the import renames it
        enemylib.delete("tsnd2")
        with open(os.path.join(enemylib.ASSETS, "a_1.wav"), "wb") as f:
            f.write(wav_bytes(0.2))
        r = enemylib.import_pack(data)
        e = enemylib.load(r["id"])
        self.assertEqual(e["sounds"], [{"name": "Roar", "file": "a_1_2.wav"}])
        self.assertEqual(open(os.path.join(enemylib.ASSETS, "a_1_2.wav"), "rb").read(), wav_bytes(0.1))

    def test_import_drops_missing_sound(self):
        enemylib.save(self.entry())
        out = enemylib.export_pack("tsnd2", os.path.join(self.tmp, "out"))
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(out) as zi, zipfile.ZipFile(buf, "w") as zo:
            for n in zi.namelist():
                if not n.startswith("sounds/"):
                    zo.writestr(n, zi.read(n))
        enemylib.delete("tsnd2")
        r = enemylib.import_pack(buf.getvalue())
        self.assertNotIn("sounds", enemylib.load(r["id"]))
        self.assertTrue(any("sound" in n for n in r["notes"]))


if __name__ == "__main__":
    unittest.main()
