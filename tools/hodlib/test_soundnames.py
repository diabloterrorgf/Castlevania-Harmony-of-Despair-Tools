"""hodlib/soundnames.py: the game's sound names come from the player's own sound banks, by their marks.
  python tools/hodlib/test_soundnames.py      (made-up banks; with a game at hand its whole table, too)"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import enemyai, gamesounds, library, soundnames as sn, xact  # noqa: E402

KNOWN = {"SE_PL_JUMP1": 0, "VX_PROS_ATK": 417}   # (two names our guides use anyway)


def bank(folder, file, names):
    sounds = [xact.Sound(0, 0, 0, 0, 0) for _ in names]
    data = xact.write_soundbank(xact.SoundBank("made up", ["wave"], sounds, [xact.Cue(n, i, simple=True) for i, n in enumerate(names)]))
    with open(os.path.join(folder, file), "wb") as f:
        f.write(data)


class SoundNames(unittest.TestCase):
    def test_marks(self):
        with open(sn.MARKS_FILE, encoding="ascii") as f:
            rows = [x.strip() for x in f if not x.startswith("#")]
        self.assertEqual((len(rows), len(set(rows))), (sn.COUNT, sn.COUNT))
        self.assertTrue(all(len(x) == 8 and set(x) <= set("0123456789abcdef") for x in rows))
        for name, n in KNOWN.items():
            self.assertEqual((sn.number(name), enemyai.sound_table_id(name)), (n, n))
        for wrong in ("", "SE_PL_JUMP", "se_pl_jump1", "?0", None, 5, "\ud800"):
            self.assertIsNone(sn.number(wrong), repr(wrong))

    def test_from_banks(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(sn.names(tmp), [""] * sn.COUNT)   # (no game)
            folder = os.path.join(tmp, "data", "sound")
            os.makedirs(folder)
            bank(folder, "SE.xsb", ["SE_PL_JUMP1", "A_MODS_OWN_CUE"])
            with open(os.path.join(folder, "broken.xsb"), "wb") as f:
                f.write(b"SDBK" + bytes(40))
            got = sn.names(tmp)
            self.assertEqual((len(got), got[0], got[417], [n for n in got if n]), (sn.COUNT, "SE_PL_JUMP1", "", ["SE_PL_JUMP1"]))
            bank(folder, "VX.xsb", ["VX_PROS_ATK"])
            self.assertEqual(sn.names(tmp)[417], "VX_PROS_ATK", "a bank more is read")
            old, library.GAME_DATA = library.GAME_DATA, tmp
            try:
                k = sn.known()
                self.assertEqual(set(iter(k)), set(KNOWN))
                self.assertEqual((gamesounds.name_of(0), gamesounds.name_of(1), gamesounds.name_of(sn.COUNT)), ("SE_PL_JUMP1", "", ""))
                with open(sn.names_file(tmp), encoding="ascii") as f:
                    rows = f.read().split("\n")
                self.assertEqual((rows[2], rows[3], rows[2 + 417], rows[-1], len(rows)), ("SE_PL_JUMP1", "?1", "VX_PROS_ATK", "", sn.COUNT + 3))
                library.GAME_DATA = os.path.join(tmp, "nothing")
                k = sn.known()
                self.assertTrue("VX_PROS_ATK" in k and "VX_NOBODY" not in k and not list(k), "right without the game's files, too")
            finally:
                library.GAME_DATA = old

    def test_the_game(self):
        got = sn.names()
        if not any(got):
            self.skipTest("no game's sound files at hand")
        self.assertEqual([n for n, x in enumerate(got) if not x], [], "every name of the table stands in the game's banks")


if __name__ == "__main__":
    unittest.main()
