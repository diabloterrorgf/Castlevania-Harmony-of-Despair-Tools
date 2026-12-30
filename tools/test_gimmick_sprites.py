"""extract_gimmick_sprites.py: the candles' looks come from the player's own default.xex.
  python tools/test_gimmick_sprites.py      (a made-up program; with a game at hand its own table, too)"""
import contextlib
import hashlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract_gimmick_sprites as g  # noqa: E402

ROWS = bytes([0, 255, 34, 255, 0, 1, 30, 0]) + bytes([2, 9, 253, 3, 2, 0, 0, 2]) * 50   # (made up, but for the first)


class Candles(unittest.TestCase):
    def looks(self, image=None, error=None):
        with mock.patch.object(g.enemyclone, "unpack", side_effect=error, return_value=image), contextlib.redirect_stdout(io.StringIO()):
            return g.candle_looks("nowhere")

    def test_table(self):
        with mock.patch.object(g, "CANDLE_SUM", hashlib.sha256(ROWS).hexdigest()):
            got = self.looks(bytes(g.CANDLE_AT) + ROWS + bytes(100))
        self.assertEqual((len(got), got["0,0"]["path"], got["0,0"]["anim"], got["0,0"]["glow"]), (51, "/opd/common/p_com00.opd", 34, (1, 30)))
        self.assertEqual((got["2,49"]["path"], got["2,49"]["frame"], got["2,49"]["mirror"]), ("candle/dest09/p_dest09.opd", 2, True))

    def test_without_it(self):
        for case in ({"image": bytes(g.CANDLE_AT + 5000)}, {"image": b""}, {"error": OSError("gone")}, {"error": g.enemyclone.CloneError("no")}):
            self.assertEqual(self.looks(**case), {"0,0": g.COMMON_CANDLE})

    def test_the_game(self):
        p = os.path.join(g.library.GAME_DATA, "default.xex")
        if not os.path.isfile(p) or not os.path.isfile(g.enemyclone.HODXEX):
            self.skipTest("no default.xex at hand, or hodxex isn't built")
        self.assertEqual(len(g.candle_looks()), 51)


if __name__ == "__main__":
    unittest.main()
