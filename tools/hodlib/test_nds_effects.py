"""The sound effects of a Nintendo DS sound archive (hodlib/nds_sseq.py, render_effect), with an archive made up here: a wave, a bank, sequences whose length,
pitch and strength can be worked out by hand. Nothing of a game stands here; with the player's own ROMs the last test plays what their enemies use."""
import contextlib
import glob
import math
import os
import struct
import sys
import unittest
from array import array

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import nds_sseq  # noqa: E402

RATE, LOOP = 32768, nds_sseq.EFFECT_LOOP
PERIOD = 32                                      # (samples of one wave of the test's tone: 1,024 a second at its own key)


def swar(waves):
    """waves: [(samples, does it loop, the loop's first sample)]"""
    out, at = b"", 0x3C + 4 * len(waves)
    offs = []
    for smp, loop, first in waves:
        data = array("h", smp).tobytes()
        offs.append(at + len(out))
        out += struct.pack("<BBHHHI", 1, loop, RATE, 0, first // 2, (len(smp) - first) // 2) + data
    return b"SWAR" + bytes(12) + b"DATA" + bytes(0x38 - 0x14) + struct.pack("<I", len(waves)) + struct.pack("<%dI" % len(offs), *offs) + out


def sbnk(instruments):
    """instruments: [(kind, bytes)]"""
    at, heads, body = 0x3C + 4 * len(instruments), b"", b""
    for kind, d in instruments:
        off = at + len(body)
        heads += struct.pack("<BBBB", kind, off & 255, off >> 8, 0)
        body += d
    return b"SBNK" + bytes(12) + b"DATA" + bytes(0x38 - 0x14) + struct.pack("<I", len(instruments)) + heads + body


def tone(wave, key=60, attack=127, decay=127, sustain=127, release=127, archive=0):
    return struct.pack("<HHBBBBBB", wave, archive, key, attack, decay, sustain, release, 64)


def ssar(seqs, bank=0, volume=127):
    base = 0x20 + 12 * len(seqs)
    heads, body = b"", b""
    for s in seqs:
        heads += struct.pack("<IHBBBBH", len(body), bank, volume, 64, 64, 0, 0)
        body += bytes(s)
    return b"SSAR" + bytes(12) + b"DATA" + bytes(4) + struct.pack("<II", base, len(seqs)) + heads + body


SINE = [round(20000 * math.sin(2 * math.pi * k / PERIOD)) for k in range(PERIOD)]
LONG, LOOPED = SINE * 512, SINE * 4                # (half a second; an eighth of a period of it goes round)
WAVES = swar([(LONG, 0, 0), (LOOPED, 1, 0)])
BANK = sbnk([(1, tone(0)), (1, tone(1)), (1, tone(1, sustain=64, decay=127)), (3, tone(0)), (2, tone(3)),
             (16, bytes([60, 61]) + struct.pack("<H", 1) + tone(0) + struct.pack("<H", 1) + tone(1)),
             (17, bytes([59, 127, 0, 0, 0, 0, 0, 0]) + struct.pack("<H", 1) + tone(0) + struct.pack("<H", 1) + tone(1)), (1, tone(1, release=60))])


class Archive:
    """What render_effect asks of a sound archive."""
    def __init__(self, raw):
        self.raw = raw

    def archive(self, name):
        base, n = struct.unpack_from("<II", self.raw, 0x18)
        return self.raw, base, n

    def bank(self, i):
        return nds_sseq.Bank(BANK, [0, None, None, None], i)

    def wave_archive(self, i):
        return nds_sseq.WaveArchive(WAVES, i)


def play(seq, volume=127):
    x, _ = nds_sseq.render_effect(Archive(ssar([seq], volume=volume)), "A", 0, RATE)
    s = [round(v) for v in x.tolist()]
    while s and abs(s[-1]) < 2:                    # (an envelope ends a step or two after its note)
        s.pop()
    return s


def peak(s):
    return max(map(abs, s))


def crossings(s):
    """How often it goes up through zero: its periods."""
    return sum(a < 0 <= b for a, b in zip(s, s[1:]))


END = [0xFF]


class Made(unittest.TestCase):
    def test_length_and_pitch(self):
        """96 ticks at 120 are a second (tempo x 0.8 ticks a second); an octave up is twice the pitch."""
        s = play([0x81, 1, 60, 127, 48] + END)
        self.assertAlmostEqual(len(s) / RATE, 0.5, delta=0.03)
        self.assertAlmostEqual(crossings(s), 512, delta=12)
        self.assertAlmostEqual(crossings(play([0x81, 1, 72, 127, 48] + END)), 1024, delta=24)
        self.assertAlmostEqual(len(play([0xE1, 240, 0, 0x81, 1, 60, 127, 48] + END)) / RATE, 0.25, delta=0.03)       # (twice the tempo)

    def test_strength(self):
        """Strength, volume, expression and the sequence's own multiply."""
        whole = peak(play([0x81, 1, 60, 127, 48] + END))
        self.assertAlmostEqual(whole, 20000, delta=300)
        for seq in ([0x81, 1, 60, 64, 48], [0x81, 1, 0xC1, 64, 60, 127, 48], [0x81, 1, 0xD5, 64, 60, 127, 48]):
            self.assertAlmostEqual(peak(play(seq + END)) / whole, 64 / 127, delta=0.01)
        self.assertAlmostEqual(peak(play([0x81, 1, 60, 127, 48] + END, volume=64)) / whole, 64 / 127, delta=0.01)

    def test_notes_one_after_the_other(self):
        """A note holds its track up; with C7 0 it doesn't, and rests do it. A track's end is the end of its notes."""
        self.assertAlmostEqual(len(play([0x81, 1, 60, 127, 24, 60, 127, 24] + END)) / RATE, 0.5, delta=0.03)
        self.assertAlmostEqual(len(play([0x81, 1, 0xC7, 0, 60, 127, 24, 64, 127, 24, 0x80, 24] + END)) / RATE, 0.25, delta=0.03)
        self.assertAlmostEqual(len(play([0x81, 1, 0xC7, 0, 60, 127, 24, 0x80, 48, 64, 127, 24, 0x80, 24] + END)) / RATE, 0.75, delta=0.03)

    def test_a_note_without_a_length(self):
        """It sounds until its wave has ended, and its track waits for that. A wave that loops never ends: cut."""
        self.assertAlmostEqual(len(play([0x81, 0, 60, 127, 0] + END)) / RATE, 0.5, delta=0.03)
        self.assertAlmostEqual(len(play([0x81, 0, 60, 127, 0, 60, 127, 0] + END)) / RATE, 1.0, delta=0.04)
        self.assertAlmostEqual(len(play([0x81, 1, 60, 127, 0] + END)) / RATE, LOOP, delta=0.03)

    def test_loops(self):
        self.assertAlmostEqual(len(play([0x81, 1, 0xD4, 3, 60, 127, 24, 0xFC] + END)) / RATE, 0.75, delta=0.03)
        s = play([0x81, 1, 0xD4, 0, 60, 127, 24, 0xFC] + END)                # (for ever)
        self.assertAlmostEqual(len(s) / RATE, LOOP, delta=0.03)
        self.assertLess(peak(s[-200:]), 1500)                                # (and it ends softly)
        self.assertAlmostEqual(len(play([0x81, 1, 60, 127, 24, 0x94, 2, 0, 0])) / RATE, LOOP, delta=0.03)      # (a jump back)

    def test_tracks_calls_questions(self):
        two = [0xFE, 3, 0, 0x93, 1, 14, 0, 0, 0x81, 1, 60, 127, 24, 0xFF, 0x81, 1, 72, 127, 48, 0xFF]
        self.assertAlmostEqual(len(play(two)) / RATE, 0.5, delta=0.03)
        call = [0x81, 1, 0x95, 10, 0, 0, 0x95, 10, 0, 0] + [60, 127, 24, 0xFD]                                        # (twice called, then run into)
        self.assertAlmostEqual(len(play(call + END)) / RATE, 0.75, delta=0.03)
        for asked, notes in ((5, 2), (4, 1)):                                # (is variable 0, set to 5, equal to it? if so one note more)
            s = play([0x81, 1, 0xB0, 0, 5, 0, 0xB8, 0, asked, 0, 0xA2, 60, 127, 24, 60, 127, 24] + END)
            self.assertAlmostEqual(len(s) / RATE, 0.25 * notes, delta=0.03)
        by_chance = play([0x81, 1, 0xA0, 60, 127, 24, 0, 72, 0] + END)       # (a length of 24 to 72: the middle)
        self.assertAlmostEqual(len(by_chance) / RATE, 0.5, delta=0.03)
        self.assertEqual(by_chance, play([0x81, 1, 0xA0, 60, 127, 24, 0, 72, 0] + END))

    def test_shift_and_bend(self):
        self.assertAlmostEqual(crossings(play([0x81, 1, 0xC3, 12, 60, 127, 48] + END)), 1024, delta=24)
        self.assertAlmostEqual(crossings(play([0x81, 1, 0xC3, 244, 60, 127, 48] + END)), 256, delta=8)                 # (-12)
        self.assertAlmostEqual(crossings(play([0x81, 1, 0xC5, 24, 0xC4, 64, 60, 127, 48] + END)), 1024, delta=24)      # (half of 24)

    def test_instruments(self):
        s = play([0x81, 2, 60, 127, 48] + END)                               # (falls to a sustain of 64)
        self.assertAlmostEqual(peak(s[RATE // 4:RATE // 3]) / 20000, 64 / 127, delta=0.03)
        for program in (3, 4, 5, 6):                                         # (noise, square, by key, by ranges)
            self.assertGreater(peak(play([0x81, program, 60, 127, 24] + END)), 5000, program)
        self.assertGreater(len(play([0x81, 7, 60, 127, 24] + END)), len(play([0x81, 1, 60, 127, 24] + END)) + 1000)   # (a slow release)
        slow = play([0x81, 1, 0xD0, 100, 60, 127, 48] + END)                 # (a slow attack set by the track)
        self.assertLess(peak(slow[:200]), peak(slow[-4000:]) / 4)

    def test_damaged(self):
        for seq in ([60, 127], [0x81, 99, 60, 127, 24] + END, [0x81], [0x90], [0x95, 0, 0, 0], [0x94, 0, 0, 0], [0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0],
                    [0x94, 255, 255, 0], END):
            with self.assertRaises(nds_sseq.SseqError, msg=seq):
                play(seq)
        with self.assertRaises(nds_sseq.SseqError):
            nds_sseq.render_effect(Archive(ssar([END])), "A", 3)


class Mine(unittest.TestCase):
    """The three games on this PC: every effect of their first archive plays or says why not."""
    def test_the_archives(self):
        from hodlib import dumps, resrecipes
        up = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        found = 0
        for name, path in (("Order of Ecclesia (USA)", "data/sound_data.sdat"), ("Portrait of Ruin (USA)", "snddat/sound_data.sdat"), ("Dawn of Sorrow (USA)", "sound_data.sdat")):
            for zip_ in glob.glob(os.path.join(glob.escape(up), "Castlevania - %s*.zip" % name))[:1]:
                with contextlib.closing(dumps.open_dump(zip_, "nds-rom")) as d, self.subTest(name):
                    sd = nds_sseq.Sdat(resrecipes.RomFiles(d).read_file(path))
                    name = sd.archive_names()[0]
                    count = sd.archive(name)[2]
                    self.assertTrue(name and any(sd.effect_name(0, i) for i in range(count)))
                    self.assertIsNone(sd.effect_name(0, count))
                    for i in range(1, count, max(1, count // 12)):
                        try:
                            s, _ = nds_sseq.render_effect(sd, name, i, 22050)
                        except nds_sseq.SseqError as e:
                            self.assertRegex(str(e), "plays no note")
                            continue
                        self.assertTrue(0 < len(s) <= nds_sseq.EFFECT_LONGEST * 22050 and abs(s).max() > 0, i)
                    found += 1
        if not found:
            self.skipTest("none of the three ROMs here")


if __name__ == "__main__":
    unittest.main()
