"""Every sound of Order of Ecclesia's enemies as it is written for HoD: none silent, none cut at 16 bits by us, none louder than HoD's loudest, the middle at HoD's.

  python -m unittest hodlib.test_ooe_loudness            (needs the ROM; about 15 s)"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import dumps, loudness, nds_sseq, resrecipes, romsound  # noqa: E402
from hodlib.scratch import ownrom  # noqa: E402
from hodlib.test_ooe_enemies import ROM  # noqa: E402


class Gains(unittest.TestCase):
    def test_what_is_too_loud_gets_its_own(self):
        top = loudness.HOD["voice"]["loudest"] - loudness.HOD["voice"]["middle"]
        got = loudness.gains({"voice": {"a": -20, "b": -10, "c": -10, "d": -10, "e": -10 + top + 2}, "effect": {}})
        self.assertAlmostEqual(-10 + got["voice"] + loudness.BANK_DB, loudness.HOD["voice"]["middle"], 1)
        self.assertEqual(list(got["more"]), ["e"])
        self.assertAlmostEqual(got["more"]["e"], -2, 0)

    def test_a_source_carries_its_gain(self):
        table = {"game": "YR9E", "sounds": {"format": "sdat-strm", "sdat": "x", "strm": ["STRM_EN_A", "STRM_EN_B"], "files": [], "ssar": {"name": "S", "count": 9},
                                            "gain_db": {"voice": -9.8, "effect": -9.3, "more": {"STRM_EN_B": -2, "3": -1.5}}}}
        self.assertEqual([ownrom.sound_spec(table, k).get("gain_db") for k in ("STRM_EN_A", "STRM_EN_B", 0x11000002, 0x11000003)], [-9.8, -11.8, -9.3, -10.8])
        del table["sounds"]["gain_db"]
        self.assertNotIn("gain_db", ownrom.sound_spec(table, "STRM_EN_A"))

    def test_a_gain_that_is_none(self):
        spec = {"format": "sdat-strm", "sdat": "a.sdat", "strm": "A", "gain_db": -99}
        with self.assertRaises(romsound.RomSoundError):
            romsound.parse(ownrom.sound_params("YR9E", [spec]))


@unittest.skipUnless(ROM, "no Order of Ecclesia ROM here")
class Real(unittest.TestCase):
    def test_every_enemys_sound(self):
        table, files = ownrom.table("ooe"), resrecipes.RomFiles(dumps.open_dump(ROM, "nds-rom"))
        seqs = nds_sseq.Sdat(files.read_file(table["sounds"]["sdat"]))
        effects = [0x11000000 | i for i in range(table["sounds"]["ssar"]["count"]) if (seqs.effect_name(0, i) or "").startswith("SAR_EN_")]
        for kind, picks in (("voice", table["sounds"]["strm"]), ("effect", effects)):
            levels = []
            for n in range(0, len(picks), 40):
                part, specs = picks[n:n + 40], []
                specs = [ownrom.sound_spec(table, k) for k in part]
                try:
                    clips = ownrom.sound_clips({"game": "YR9E"}, specs, files)
                except ownrom.RomError:                       # (one of them plays no note: one by one)
                    clips = []
                    for s in specs:
                        try:
                            clips += ownrom.sound_clips({"game": "YR9E"}, [s], files)
                        except ownrom.RomError:
                            clips.append(None)
                for k, c in zip(part, clips):
                    if c is None:
                        self.assertNotEqual(kind, "voice", k)
                        continue
                    a = struct.unpack("<%dh" % c[1], c[0])
                    at = loudness.level(a)
                    self.assertIsNotNone(at, "%s is silent" % k)
                    self.assertLess(max(map(abs, a)), 32767, "%s is cut" % k)
                    self.assertLess(at + loudness.BANK_DB, loudness.HOD[kind]["loudest"] + 0.3, "%s is louder than HoD's loudest" % k)
                    levels.append(at + loudness.BANK_DB)
            self.assertGreater(len(levels), .95 * len(picks))
            self.assertAlmostEqual(sorted(levels)[len(levels) // 2], loudness.HOD[kind]["middle"], delta=.5)


if __name__ == "__main__":
    unittest.main()
