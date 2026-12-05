"""Selftest of the GBA m4a renderer (hodlib/gba_m4a.py): engine scan, track commands, voices, envelopes, PSG, bounds.

  .venv/Scripts/python.exe -I tools/hodlib/test_gba_m4a.py [--wav-dir DIR]

Synthetic ROMs are built here (the m4aSongNumStart code, a player table, a song table, songs, voices, samples) and
checked against known answers. If the player's own "Castlevania - Circle of the Moon (USA).zip" is in the repo root,
the ROM is read in memory (never copied), its song table is found and the sound effects CVHDmods' Nathan tools name
are rendered, plus a few seconds of one BGM; with --wav-dir the renders are written there as WAVs for listening.
"""
import hashlib
import os
import struct
import sys
import time
import zipfile
from array import array

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import gba_m4a as M  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, exc, what):
    try:
        fn()
    except exc as e:
        check(True, "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s (wrong error %s: %s)" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


# ------------------------------------------------------------------------------------------------ synthetic ROMs

B = M.ROM_BASE
SIG_AT = 0x200
MODE = 0x0094F400            # DAC 8 bits, 13379 Hz (224 samples a frame), master 15, 4 DirectSound channels, no reverb

# track commands
FINE, GOTO, PATT, PEND, REPT, MEMACC, PRIO, TEMPO, KEYSH = 0xB1, 0xB2, 0xB3, 0xB4, 0xB5, 0xB9, 0xBA, 0xBB, 0xBC
VOICE, VOL, PAN, BEND, BENDR, LFOS, LFODL, MOD, MODT, TUNE = 0xBD, 0xBE, 0xBF, 0xC0, 0xC1, 0xC2, 0xC3, 0xC4, 0xC5, 0xC8
XCMD, EOT, TIE = 0xCD, 0xCE, 0xCF


def W(n):
    return 0x80 + M.CLOCK_TABLE.index(n)


def N(n):
    return 0xCF + M.CLOCK_TABLE.index(n)


class Rom:
    """A tiny m4a ROM: the signature code at 0x200, players at 0x300, songs at 0x400, data from 0x1000."""

    def __init__(self, mode=MODE, players=2):
        self.data = bytearray(0x1000)
        self.mode = mode
        self.players = players
        self.songs = []

    def add(self, blob, align=4):
        while len(self.data) % align:
            self.data.append(0)
        addr = B + len(self.data)
        self.data += bytes(blob)
        return addr

    def sample(self, values, freq_hz=None, loop_start=None, freq_raw=None, status=None):
        freq = freq_raw if freq_raw is not None else int(freq_hz * 1024)
        if status is None:
            status = 0x4000 if loop_start is not None else 0
        head = struct.pack("<HHIII", 0, status, freq, loop_start or 0, len(values))
        return self.add(head + array("b", values).tobytes() + b"\0")

    def group(self, voices):
        return self.add(b"".join(voices))

    def track(self, parts):
        """parts: ints (bytes), ("label", name) or ("ref", name) (4-byte pointer to that label)."""
        base = len(self.data) + (-len(self.data)) % 4
        labels, pos = {}, 0
        for p in parts:
            if isinstance(p, tuple):
                if p[0] == "label":
                    labels[p[1]] = B + base + pos
                else:
                    pos += 4
            else:
                pos += 1
        out = bytearray()
        for p in parts:
            if isinstance(p, tuple):
                if p[0] == "ref":
                    out += struct.pack("<I", labels[p[1]] if isinstance(p[1], str) else p[1])
            else:
                out.append(p)
        return self.add(out)

    def song(self, group, tracks, priority=0, reverb=0, player=0):
        head = struct.pack("<BBBBI", len(tracks), 0, priority, reverb, group) + struct.pack("<%dI" % len(tracks),
                                                                                           *tracks)
        self.songs.append((self.add(head), player))
        return len(self.songs) - 1

    def build(self):
        d = bytearray(self.data)
        struct.pack_into("<I", d, SIG_AT - 16, self.mode)
        code = M.SONGNUMSTART_SIG + bytes.fromhex("00F000F8" "01BC0047")
        d[SIG_AT:SIG_AT + len(code)] = code
        struct.pack_into("<II", d, SIG_AT + 36, B + 0x300, B + 0x400)
        for i in range(self.players):
            struct.pack_into("<IIBBH", d, 0x300 + 12 * i, 0x03001000 + 0x40 * i, 0x02001000 + 0x400 * i, 16, 0, 0)
        for i, (h, pl) in enumerate(self.songs):
            struct.pack_into("<IHH", d, 0x400 + 8 * i, h, pl, pl)
        return bytes(d)


def ds_voice(sample, attack=255, decay=0, sustain=255, release=0, typ=0x08, key=60, pan=0):
    return struct.pack("<BBBBIBBBB", typ, key, 0, pan, sample, attack, decay, sustain, release)


def cgb_voice(kind, wav, attack=0, decay=0, sustain=15, release=0, length=0, sweep=0, key=60):
    return struct.pack("<BBBBIBBBB", kind, key, length, sweep, wav, attack, decay, sustain, release)


def split_voice(typ, group, table=0):
    return struct.pack("<BBBBII", typ, 60, 0, 0, group, table)


def simple(rom, voice_bytes, body, priority=0, reverb=0, extra_voices=()):
    g = rom.group([voice_bytes] + list(extra_voices))
    t = rom.track([VOICE, 0, VOL, 127, PAN, 64] + body)
    return rom.song(g, [t], priority, reverb)


def render(rom_bytes, sid, secs=4, **kw):
    return M.render_song(rom_bytes, sid, secs, **kw)


def chans(pcm):
    a = array("h")
    a.frombytes(pcm)
    if sys.byteorder == "big":
        a.byteswap()
    return a[0::2], a[1::2]


SPF = 224
RATE = (M.VBLANK_RATE_X10000 * SPF + 5000) // 10000


def mid(k):
    """The output sample in the middle of frame k (both neighbouring engine samples belong to the frame)."""
    return (k * SPF + SPF // 2) * M.OUT_RATE // RATE


def frame_range(k):
    j0 = -(-(k * SPF * M.OUT_RATE) // RATE)
    j1 = -(-((k + 1) * SPF * M.OUT_RATE) // RATE)
    return j0, j1


def crossings_hz(x, j0, j1):
    """Frequency from rising zero crossings between output samples j0 and j1."""
    ups = [j for j in range(j0 + 1, j1) if x[j - 1] < 0 <= x[j]]
    if len(ups) < 2:
        return 0.0
    return (len(ups) - 1) * M.OUT_RATE / (ups[-1] - ups[0])


# ------------------------------------------------------------------------------------------------ tests

def test_tables():
    check(len(M.SONGNUMSTART_SIG) == 28 and M.SONGNUMSTART_SIG[:4] == bytes.fromhex("00B50004"),
          "m4aSongNumStart signature is the 28 code bytes before the BL")
    check(M.FREQ_TABLE[0] == 1 << 31 and M.FREQ_TABLE[9] == 3611622603, "gFreqTable = 2^31 * 2^(n/12)")
    check(M.midi_key_to_freq(13379 * 1024, 60) == 13379, "key 60 plays a sample at its own rate")
    check(M.midi_key_to_freq(13379 * 1024, 72) == 26758 and M.midi_key_to_freq(13379 * 1024, 48) == 6689,
          "an octave doubles / halves the rate (integer like the engine)")
    f61 = M.midi_key_to_freq(10000 * 1024, 61)
    check(abs(f61 - 10000 * 2 ** (1 / 12)) <= 1, "a semitone up: x 2^(1/12) (%d)" % f61)
    fh = M.midi_key_to_freq(10000 * 1024, 60, 128)
    check(10000 < fh < f61 and abs(fh - (10000 + f61) / 2) <= 1, "fine 128 lies half way between the keys (%d)" % fh)
    check(M.midi_key_to_freq(1024, 200) == M.midi_key_to_freq(1024, 178, 255), "keys above 178 clamp")
    check(M.cgb_freq(1, 36) == 44 and M.cgb_freq(1, 69) == 2048 - 298, "CGB register: key 36 -> 44, key 69 -> 1750")
    check(abs(131072 / (2048 - M.cgb_freq(1, 69)) - 440) < 1, "CGB key 69 is A4 (440 Hz) on the square channels")
    check(M.cgb_freq(1, 10) == 44 and M.cgb_freq(2, 200) == M.cgb_freq(2, 166, 255), "CGB keys clamp (36, 166)")
    check(M.cgb_freq(4, 10) == 0xD7 and M.cgb_freq(4, 80) == 0x00 and M.cgb_freq(4, 99) == 0x00,
          "noise table: key <= 20 -> 0xD7, key 80+ -> 0x00")
    check(len(M.NOISE_TABLE) == 60 and M.NOISE_TABLE[4] == 0xC7, "noise table: 60 NR43 values")


def test_engine_scan():
    r = Rom()
    smp = r.sample([50] * 64, 13379, 0)
    simple(r, ds_voice(smp), [N(24), 60, 127, W(24), FINE])
    simple(r, ds_voice(smp), [N(12), 60, 100, W(12), FINE], priority=7)
    rom = r.build()
    e = M.find_engine(rom)
    check(e.signature_offset == SIG_AT and e.song_table == B + 0x400 and e.player_table == B + 0x300,
          "signature found, both literal pointers decoded")
    check(e.songs == 2 and len(e.players) == 2, "2 songs (row 2 is empty), 2 players")
    check(e.mode_found and e.mode == MODE, "sound mode word found before the signature")
    check((e.engine_rate, e.samples_per_frame, e.max_channels, e.master_volume, e.dac_bits, e.reverb)
          == (13379, 224, 4, 15, 8, 0), "sound mode decoded: 13379 Hz, 224/frame, 4 channels, master 15, 8 bits")
    check(e.reverb_frames == 7, "reverb ring delay 1584 // 224 = 7 frames")
    songs = M.list_songs(rom)
    check([s["priority"] for s in songs] == [0, 7] and songs[0]["tracks"] == 1, "list_songs: rows and priorities")
    # a decoy copy of the code at an odd offset (not Thumb-aligned) in front is skipped
    rom2 = bytearray(rom)
    rom2[0x101:0x101 + 28] = M.SONGNUMSTART_SIG
    check(M.find_engine(bytes(rom2)).signature_offset == SIG_AT, "a copy at an odd offset is skipped")
    # the Advance Collection's ROMs: no signature, the cartridge's tables by game code (KNOWN_TABLES), checked
    gone = bytearray(rom)
    gone[SIG_AT:SIG_AT + len(M.SONGNUMSTART_SIG)] = bytes(len(M.SONGNUMSTART_SIG))
    gone[0xAC:0xB0] = b"ZZTE"
    raises(lambda: M.find_engine(bytes(gone)), M.M4AError, "no signature, a code not in KNOWN_TABLES -> M4AError")
    M.KNOWN_TABLES["ZZTE"] = (B + 0x400, B + 0x300, MODE, 2)
    try:
        k = M.find_engine(bytes(gone))
        check(k.signature_offset is None and (k.song_table, k.player_table, k.songs, k.mode) ==
              (B + 0x400, B + 0x300, 2, MODE) and len(k.players) == 2, "no signature: the known tables, checked")
        check(M.render_song(bytes(gone), 0, 1.0)[0] == M.render_song(rom, 0, 1.0)[0],
              "a song renders the same from the known tables")
        M.KNOWN_TABLES["ZZTE"] = (B + 0x400, B + 0x300, MODE, 3)
        raises(lambda: M.find_engine(bytes(gone)), M.M4AError, "a song count the ROM does not have -> M4AError")
        M.KNOWN_TABLES["ZZTE"] = (B + 0x400, B + 0x300, MODE, 1)
        raises(lambda: M.find_engine(bytes(gone)), M.M4AError, "more songs than the known count -> M4AError")
        M.KNOWN_TABLES["ZZTE"] = (B + 0x404, B + 0x300, MODE, 2)
        raises(lambda: M.find_engine(bytes(gone)), M.M4AError, "a song table where the ROM has none -> M4AError")
    finally:
        del M.KNOWN_TABLES["ZZTE"]
    raises(lambda: M.find_engine(bytes(4096)), M.M4AError, "no signature -> M4AError")
    raises(lambda: M.find_engine(bytes(os.urandom(0)) + b"\0" * 64), M.M4AError, "tiny ROM -> M4AError")
    bad = bytearray(rom)
    struct.pack_into("<I", bad, SIG_AT + 40, 0x09F00000)
    raises(lambda: M.find_engine(bytes(bad)), M.M4AError, "song table pointer outside the ROM -> not accepted")
    bad = bytearray(rom)
    struct.pack_into("<I", bad, SIG_AT - 16, 0)
    check(not M.find_engine(bytes(bad)).mode_found, "no sound mode word -> defaults, reported")
    raises(lambda: M.find_engine("rom"), M.M4AError, "a str ROM -> M4AError")
    raises(lambda: M.render_song(rom, 2), M.M4AError, "song id past the table -> M4AError")
    raises(lambda: M.render_song(rom, 0, 0), M.M4AError, "max_seconds 0 -> M4AError")
    raises(lambda: M.render_song(rom, 0, 1e9), M.M4AError, "max_seconds too large -> M4AError")
    raises(lambda: M.render_song(rom, 0.5), M.M4AError, "fractional song id -> M4AError")


def test_timing():
    r = Rom()
    smp = r.sample([50] * 64, 13379, 0)
    g = r.group([ds_voice(smp)])
    a = r.song(g, [r.track([VOICE, 0, VOL, 127, N(24), 60, 127, W(24), N(12), 62, W(12), FINE])])
    b = r.song(g, [r.track([TEMPO, 150, VOICE, 0, VOL, 127, N(24), 60, 127, W(24), FINE])])
    c = r.song(g, [r.track([VOICE, 0, VOL, 127, N(24), 60, 127, 3, W(48), FINE])])
    d = r.song(g, [r.track([VOICE, 0, VOL, 127, TIE, 60, 127, W(96), EOT, W(1), FINE])])
    # running status: 0xE7 then bare key bytes repeat the note; VOL then a bare byte repeats VOL
    e = r.song(g, [r.track([VOICE, 0, VOL, 127, N(6), 60, 127, W(6), 62, W(6), 64, 90, W(6), N(6), W(6), FINE])])
    rom = r.build()

    def ev(sid, kinds=("note", "off", "fine")):
        return [x for x in render(rom, sid, trace=True)[1]["trace"] if x[1] in kinds]
    t = ev(a)
    check([x[:3] for x in t] == [(0, "note", 0), (24, "off", 0), (24, "note", 0), (36, "off", 0), (36, "fine", 0)],
          "N24 + W24 then N12 + W12 + FINE: notes and gate offs on the right ticks")
    check(t[2][3] == 62 and t[0][4] == 127 and t[2][4] == 127, "key changes, velocity carries over")
    t = ev(b)
    check([x[0] for x in t] == [0, 12, 12], "TEMPO 150 (300 bpm): 2 ticks a frame, 24 ticks = 12 frames")
    _, rep = render(rom, b, trace=True)
    check(any(x[1] == "tempo" and x[3] == 300 for x in rep["trace"]), "TEMPO arg * 2 = tempoD")
    t = ev(c)
    check(t[0][5] == 27 and t[1][0] == 27, "note gate extension byte: N24 + 3 = 27 ticks")
    t = ev(d)
    check(t[0][5] == 0 and t[1][:2] == (96, "off"), "TIE has no gate; EOT releases it at tick 96")
    t = ev(e, ("note",))
    check([(x[0], x[3], x[4]) for x in t] == [(0, 60, 127), (6, 62, 127), (12, 64, 90), (18, 64, 90)],
          "running status: bare key / key+velocity / no args repeat the last note command")


def test_flow():
    r = Rom()
    smp = r.sample([50] * 64, 13379, 0)
    g = r.group([ds_voice(smp)])
    patt = r.song(g, [r.track([VOICE, 0, VOL, 127, PATT, ("ref", "p"), PATT, ("ref", "p"), FINE,
                               ("label", "p"), N(2), 60, 127, W(2), N(2), 61, W(2), PEND])])
    nest = r.song(g, [r.track([VOICE, 0, VOL, 127, PATT, ("ref", "a"), FINE,
                               ("label", "a"), PATT, ("ref", "b"), PATT, ("ref", "b"), PEND,
                               ("label", "b"), N(2), 70, 127, W(2), PEND])])
    rept = r.song(g, [r.track([VOICE, 0, VOL, 127, ("label", "l"), N(2), 60, 127, W(2), REPT, 3, ("ref", "l"),
                               N(2), 72, W(2), FINE])])
    loop = r.song(g, [r.track([VOICE, 0, VOL, 127, ("label", "l"), N(4), 60, 127, W(4), GOTO, ("ref", "l")])])
    mem = r.song(g, [r.track([VOICE, 0, VOL, 127, MEMACC, 0, 5, 9, MEMACC, 6, 5, 9, ("ref", "yes"),
                              N(2), 40, 127, W(2), FINE, ("label", "yes"), N(2), 80, 127, W(2), FINE])])
    endless = r.song(g, [r.track([("label", "l"), VOL, 100, GOTO, ("ref", "l")])])
    rom = r.build()

    def keys(sid, secs=4):
        p, rep = render(rom, sid, secs, trace=True)
        return [x[3] for x in rep["trace"] if x[1] == "note"], rep
    k, rep = keys(patt)
    check(k == [60, 61, 60, 61] and rep["ended"], "PATT/PEND: the pattern plays twice, then FINE")
    k, _ = keys(nest)
    check(k == [70, 70], "nested PATT (2 levels)")
    k, _ = keys(rept)
    check(k == [60, 60, 60, 72], "REPT 3: the block plays 3 times, then falls through")
    k, rep = keys(loop, 1)
    check(rep["truncated"] and not rep["ended"] and rep["loops"] >= 10 and len(k) >= 10,
          "GOTO loops until max_seconds (%d loops, truncated)" % rep["loops"])
    check(abs(rep["seconds"] - 1.0) < 0.02, "max_seconds caps the render length (%.3f s)" % rep["seconds"])
    k, rep = keys(mem)
    check(k == [80] and any("MEMACC" in w for w in rep["warnings"]), "MEMACC: set then jump-if-equal")
    raises(lambda: render(rom, endless), M.M4AError, "a track that never waits -> M4AError")


def test_ds_levels_envelopes():
    r = Rom()
    dc = r.sample([100] * 64, 13379, 0)
    body = [N(48), 60, 127, W(48), FINE]
    s_steady = simple(r, ds_voice(dc), body)
    s_attack = simple(r, ds_voice(dc, attack=0x20), body)
    s_decay = simple(r, ds_voice(dc, decay=0xC0, sustain=0x40), body)
    s_release = simple(r, ds_voice(dc, release=0xC0), [N(12), 60, 127, W(48), FINE])
    s_echo = simple(r, ds_voice(dc, release=0x80), [XCMD, 8, 40, XCMD, 9, 5, N(12), 60, 127, W(48), FINE])
    s_left = r.song(r.group([ds_voice(dc)]), [r.track([VOICE, 0, VOL, 127, PAN, 0, N(24), 60, 127, W(24), FINE])])
    s_half = r.song(r.group([ds_voice(dc)]), [r.track([VOICE, 0, VOL, 64, PAN, 64, N(24), 60, 127, W(24), FINE])])
    rom = r.build()
    L, R = chans(render(rom, s_steady)[0])
    # vel 127, vol 127, centre: volMR 127 / volML 126 -> right 126 / left 124 -> * env 255 >> 8: 125 / 123
    check(R[mid(5)] == 12500 and L[mid(5)] == 12300, "steady level: (100 << 8) * 125 >> 8 = 12500 right, 12300 left"
          " (got %d / %d)" % (R[mid(5)], L[mid(5)]))
    L, R = chans(render(rom, s_attack)[0])
    want = []
    for k in range(9):
        env = min(255, 32 * (k + 1))
        want.append(((100 << 8) * ((126 * ((16 * env) >> 4)) >> 8)) >> 8)
    got = [R[mid(k)] for k in range(9)]
    check(got == want, "attack 0x20: +32 per frame up to 255 (%s)" % got)
    L, R = chans(render(rom, s_decay)[0])
    envs, env = [255], 255
    for _ in range(8):
        env = max(0x40, (env * 0xC0) >> 8)
        envs.append(env)
    want = [((100 << 8) * ((126 * ((16 * e) >> 4)) >> 8)) >> 8 for e in envs]
    got = [R[mid(k)] for k in range(9)]
    check(got == want, "decay 0xC0 to sustain 0x40, multiplied per frame (%s)" % got)
    p, rep = render(rom, s_release)
    L, R = chans(p)
    envs, env = [], 255
    for _ in range(5):
        env = (env * 0xC0) >> 8
        envs.append(env)
    want = [((100 << 8) * ((126 * ((16 * e) >> 4)) >> 8)) >> 8 for e in envs]
    got = [R[mid(12 + k)] for k in range(5)]
    check(got == want, "release 0xC0 after the gate (tick 12): x 0.75 per frame (%s)" % got)
    check(rep["ended"] and rep["frames"] == 49, "the song ends at its FINE (frame 48, %d frames)" % rep["frames"])
    L, R = chans(render(rom, s_echo)[0])
    lvl = ((100 << 8) * ((126 * ((16 * 40) >> 4)) >> 8)) >> 8
    seq = [R[mid(12 + k)] for k in range(12)]
    check(seq[2:7] == [lvl] * 5 and seq[8] == 0, "xIECV 40 / xIECL 5: release stops at 40 for 5 frames (%s)" % seq)
    L, R = chans(render(rom, s_left)[0])
    check(R[mid(5)] == 0 and L[mid(5)] > 24000, "PAN 0: hard left (%d / %d)" % (L[mid(5)], R[mid(5)]))
    L, R = chans(render(rom, s_half)[0])
    check(abs(R[mid(5)] - 6200) < 150, "VOL 64: about half of VOL 127 (%d)" % R[mid(5)])


def test_ds_samples():
    r = Rom()
    two = r.sample([30] * 300 + [90] * 100, 13379, 300)          # loops over the 90s
    once = r.sample([70] * 448, 13379)                           # 2 frames, no loop
    ramp = r.sample(list(range(-64, 64)), 13379 / 2, 0)          # interpolation check: half rate
    sq = r.sample([100] * 32 + [-100] * 32, 64 * 220.0, 0)       # a 220 Hz square at key 60
    rev = r.sample([10] * 200 + [90] * 400, 13379)               # reversed: the 90s first
    s_loop = simple(r, ds_voice(two), [N(24), 60, 127, W(24), FINE])
    s_once = simple(r, ds_voice(once), [N(24), 60, 127, W(24), FINE])
    s_interp = simple(r, ds_voice(ramp, typ=0x00), [N(24), 60, 127, W(24), FINE])
    s_pitch = simple(r, ds_voice(sq, typ=0x00), [N(48), 60, 127, W(48), KEYSH, 12, N(48), 60, W(48), KEYSH, 0,
                                                 BENDR, 12, BEND, 64 + 32, N(48), 60, W(48), BEND, 64,
                                                 TUNE, 0, N(48), 60, W(48), FINE])
    s_rev = simple(r, ds_voice(rev, typ=0x18), [N(24), 60, 127, W(24), FINE])
    rom = r.build()
    L, R = chans(render(rom, s_loop)[0])
    check(R[mid(0)] == 30 * 125 and R[mid(5)] == 90 * 125, "looping sample: the loop part repeats (%d, %d)"
          % (R[mid(0)], R[mid(5)]))
    L, R = chans(render(rom, s_once)[0])
    check(R[mid(1)] == 70 * 125 and R[mid(4)] == 0, "one-shot sample stops at its end")
    L, R = chans(render(rom, s_interp)[0])
    e0 = 200 * M.OUT_RATE // RATE
    seg = R[e0:e0 + 40]
    check(all(b >= a for a, b in zip(seg, seg[1:])) and len(set(seg)) > 30,
          "half-rate ramp: interpolated values rise smoothly (no steps)")
    L, R = chans(render(rom, s_pitch, 8)[0])
    hz = [crossings_hz(R, mid(48 * i + 8), mid(48 * i + 44)) for i in range(4)]
    check(abs(hz[0] - 220) < 2, "key 60 plays the sample's 220 Hz (%.1f)" % hz[0])
    check(abs(hz[1] - 440) < 4, "KEYSH +12: an octave up (%.1f)" % hz[1])
    check(abs(hz[2] - 220 * 2 ** 0.5) < 3, "BENDR 12, BEND +32: +6 semitones (%.1f)" % hz[2])
    check(abs(hz[3] - 220 * 2 ** (-64 * 4 / 256 / 12)) < 2, "TUNE -64: -1 semitone (%.1f)" % hz[3])
    L, R = chans(render(rom, s_rev)[0])
    check(R[mid(0)] == 90 * 125 and R[mid(1)] == 90 * 125 and R[mid(2)] == 10 * 125,
          "reverse voice (0x10) plays the sample backwards")


def test_split_rhythm_lfo_prio():
    r = Rom()
    low = r.sample([30] * 64, 13379, 0)
    high = r.sample([90] * 64, 13379, 0)
    sub = r.group([ds_voice(low), ds_voice(high)])
    table = r.add(bytes([0] * 60 + [1] * 68))
    drums = r.group([ds_voice(low, key=60)] * 40 + [ds_voice(high, key=72, pan=0x80 | 0x00)])
    g = r.group([split_voice(0x40, sub, table), split_voice(0x80, drums)])
    s_split = r.song(g, [r.track([VOICE, 0, VOL, 127, PAN, 64, N(12), 50, 127, W(12), N(12), 70, W(12), FINE])])
    s_drum = r.song(g, [r.track([VOICE, 1, VOL, 127, PAN, 64, N(12), 40, 127, W(12), FINE])])
    dc = r.sample([100] * 64, 13379, 0)
    gd = r.group([ds_voice(dc)])
    s_lfo = r.song(gd, [r.track([VOICE, 0, VOL, 127, PAN, 64, MODT, 1, LFOS, 40, MOD, 64, N(96), 60, 127, W(96),
                                 FINE])])
    s_delay = r.song(gd, [r.track([VOICE, 0, VOL, 127, PAN, 64, MODT, 1, LFOS, 40, LFODL, 20, MOD, 64, N(96), 60,
                                   127, W(96), FINE])])
    tracks = [r.track([VOICE, 0, VOL, 127, PRIO, p, N(24), 60 + i, 127, W(24), FINE]) for i, p in
              enumerate([5, 5, 5, 5, 9])]
    s_prio = r.song(gd, tracks)
    rom = r.build()
    L, R = chans(render(rom, s_split)[0])
    check(R[mid(5)] == 30 * 125 and R[mid(17)] == 90 * 125, "keysplit 0x40: key 50 -> sub 0, key 70 -> sub 1")
    p, rep = render(rom, s_drum, trace=True)
    L, R = chans(p)
    note = [x for x in rep["trace"] if x[1] == "note"][0]
    check(R[mid(5)] == 0 and L[mid(5)] > 20000, "rhythm 0x80: sub voice 40's pan (0x80 = hard left) applies")
    check(note[3] == 40 and note[7] == 72, "rhythm 0x80: the sub voice's own key (72) is played")
    L, R = chans(render(rom, s_lfo, 3)[0])
    vals = [R[mid(k)] for k in range(2, 90)]
    check(max(vals) > 12500 * 1.3 and min(vals) < 12500 * 0.7, "MODT 1 + MOD: tremolo (%d..%d)"
          % (min(vals), max(vals)))
    L, R = chans(render(rom, s_delay, 3)[0])
    vals = [R[mid(k)] for k in range(1, 20)]
    check(len(set(vals)) == 1, "LFODL 20: no modulation for the first 20 ticks")
    p = M._Player(rom, M.find_engine(rom), M._song_row(rom, B + 0x400, s_prio)[0], s_prio, False, False)
    p.seq_frame()
    on = sorted(c.key for c in p.ds if c.on)
    check(on == [60, 61, 62, 64],
          "4 DirectSound channels: the PRIO 9 note steals the lowest-priority / later-track one (%s)" % on)


def test_psg():
    r = Rom()
    wave = r.add(bytes([0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xEF, 0xFE, 0xDC, 0xBA, 0x98, 0x76, 0x54, 0x32, 0x10]))
    body = [N(48), 69, 127, W(48), FINE]
    s_sq = simple(r, cgb_voice(2, 2), body)
    s_duty = simple(r, cgb_voice(1, 0), body)
    s_wave = simple(r, cgb_voice(3, wave), body)
    s_noise15 = simple(r, cgb_voice(4, 0), [N(24), 60, 127, W(24), FINE])
    s_noise7 = simple(r, cgb_voice(4, 1), [N(24), 60, 127, W(24), FINE])
    s_att = simple(r, cgb_voice(2, 2, attack=1, sustain=15), body)
    s_dec = simple(r, cgb_voice(2, 2, decay=2, sustain=8, release=1), [N(24), 69, 127, W(48), FINE])
    s_len = simple(r, cgb_voice(2, 2, length=48), body)
    s_sweep = simple(r, cgb_voice(1, 2, sweep=0x1E), body)        # time 1, decrease, shift 6
    s_pan = r.song(r.group([cgb_voice(2, 2)]), [r.track([VOICE, 0, VOL, 127, PAN, 0, N(24), 69, 127, W(24),
                                                         FINE])])
    rom = r.build()
    L, R = chans(render(rom, s_sq)[0])
    j0, j1 = frame_range(10)[0], frame_range(40)[0]
    hz = crossings_hz(R, j0, j1)
    check(abs(hz - 131072 / 298) < 3, "square 2, key 69: 439.8 Hz (%.1f)" % hz)
    check(M.PSG_UNIT == 1024, "PSG step = 16 DAC units (mGBA's scale) = 1024")
    check(max(R[j0:j1]) == 7680 and min(R[j0:j1]) == -7680, "square 50%%, envelope 15: +-15*1024/2 = 7680 (%d..%d)"
          % (min(R[j0:j1]), max(R[j0:j1])))
    check(L[j0:j1] == R[j0:j1], "centre pan: CGB on both sides")
    L, R = chans(render(rom, s_duty)[0])
    check(max(R[j0:j1]) == 13440 and min(R[j0:j1]) == -1920, "duty 12.5%%: DC removed, +13440 / -1920 (%d / %d)"
          % (max(R[j0:j1]), min(R[j0:j1])))
    L, R = chans(render(rom, s_wave)[0])
    hz = crossings_hz(R, j0, j1)
    check(abs(hz - 65536 / 298) < 2, "wave channel, key 69: an octave below the squares, 219.9 Hz (%.1f)" % hz)
    check(max(R[j0:j1]) <= 7680 and max(R[j0:j1]) > 6600, "wave: 15 nibble steps at 100%% volume (%d)"
          % max(R[j0:j1]))
    a15 = chans(render(rom, s_noise15)[0])[1]
    a7 = chans(render(rom, s_noise7)[0])[1]
    k0, k1 = frame_range(3)[0], frame_range(20)[0]
    check(max(a15[k0:k1]) > 1000 and min(a15[k0:k1]) < -1000 and a15[k0:k1] != a7[k0:k1],
          "noise: 15-bit and 7-bit LFSRs differ, both sound")
    check(abs(sum(a15[k0:k1]) / (k1 - k0)) < 1200, "noise: DC removed")
    L, R = chans(render(rom, s_att)[0])
    U = M.PSG_UNIT
    pp = []
    for k in (1, 3, 5, 10, 12, 13, 14, 20):
        a, b = frame_range(k)
        pp.append((max(R[a:b]) - min(R[a:b])) // U)
    # CgbSound's c15: every 15th frame (frame 13 from the song start) the envelope runs a second pass
    check(pp == [1, 3, 5, 10, 12, 14, 15, 15], "CGB attack 1: one step a frame up to 15, two at frame 13 (c15) (%s)"
          % pp)
    L, R = chans(render(rom, s_dec)[0])
    pp = []
    for k in (0, 2, 4, 30, 33, 40):
        a, b = frame_range(k)
        pp.append(max(R[a:b]) - min(R[a:b]))
    # goal 15, sustain goal (15*8+15)>>4 = 8; decay 2: 14 at frame 2, 13 at frame 4 ... 8; gate ends at tick 24
    check(pp[:3] == [15 * U, 14 * U, 13 * U] and pp[3] < 8 * U and pp[5] == 0,
          "CGB decay 2 frames/step to sustain 8, release 1 frame/step (%s)" % pp)
    L, R = chans(render(rom, s_len)[0])
    stop = (64 - 48) * M.OUT_RATE // 256
    check(any(R[stop - 300:stop - 10]) and not any(R[stop + 10:stop + 3000]),
          "CGB length 48: silent after (64-48)/256 s")
    L, R = chans(render(rom, s_sweep)[0])
    h0 = crossings_hz(R, frame_range(1)[0], frame_range(4)[0])
    h1 = crossings_hz(R, frame_range(30)[0], frame_range(40)[0])
    check(h1 < h0 * 0.8, "square 1 sweep (decrease): the pitch falls (%.0f -> %.0f Hz)" % (h0, h1))
    L, R = chans(render(rom, s_pan)[0])
    check(not any(R[j0:j0 + 2000]) and any(L[j0:j0 + 2000]), "CGB pan 0: left only (CgbPan)")


def test_reverb_and_dac():
    r = Rom()
    dc = r.sample([100] * 64, 13379, 0)
    s_rev = simple(r, ds_voice(dc), [N(10), 60, 127, W(10), FINE], reverb=0x80 | 64)
    s_dry = simple(r, ds_voice(dc), [N(10), 60, 127, W(10), FINE])
    rom = r.build()
    p, rep = render(rom, s_rev)
    L, R = chans(p)
    check(R[mid(8)] > 12500 and R[mid(12)] > 0, "song reverb 64: the ring echo adds to the note and rings after it")
    check(rep["reverb"] == 64 and rep["ended"] and rep["frames"] > 11, "reverb tail rendered until it dies away")
    pd, repd = render(rom, s_dry)
    check(repd["frames"] == 11 and R[mid(1)] == chans(pd)[1][mid(1)],
          "dry song ends one frame after FINE; the first 7 frames carry no echo yet")
    L, R = chans(render(rom, s_dry, dac_8bit=True)[0])
    check(R[mid(3)] == 12288, "dac_8bit truncates like the GBA's 8-bit buffer (12500 -> 12288)")


def test_bounds_determinism():
    r = Rom()
    dc = r.sample([100] * 64, 13379, 0)
    bad_smp = struct.pack("<BBBBIBBBB", 0, 60, 0, 0, 0x09000000, 255, 0, 255, 0)
    s_badvoice = r.song(r.group([ds_voice(dc)]), [r.track([VOICE, 200, N(4), 60, 127, W(4), FINE])])
    s_badsmp = r.song(r.group([bad_smp]), [r.track([VOICE, 0, VOL, 100, N(4), 60, 127, W(4), FINE])])
    s_badgoto = r.song(r.group([ds_voice(dc)]), [r.track([VOICE, 0, N(4), 60, 127, W(4), GOTO, ("ref", 0x0A000000)])])
    s_data = r.song(r.group([ds_voice(dc)]), [r.track([5, 6, FINE])])
    big = r.add(struct.pack("<HHIII", 0, 0, 1024, 0, 0x7FFFFFF0))
    s_big = r.song(r.group([ds_voice(big)]), [r.track([VOICE, 0, VOL, 100, N(4), 60, 127, W(4), FINE])])
    cmp = r.add(struct.pack("<HHIII", 1, 0, 1024, 0, 4) + bytes(4))
    s_cmp = r.song(r.group([ds_voice(cmp)]), [r.track([VOICE, 0, VOL, 100, N(4), 60, 127, W(4), FINE])])
    s_good = simple(r, ds_voice(dc), [N(24), 60, 127, W(24), FINE])
    s_xcmd = simple(r, ds_voice(dc), [XCMD, 0x40, 0, FINE])
    rom = r.build()
    raises(lambda: render(rom, s_badvoice), M.M4AError, "voice index far past the ROM end -> M4AError")
    raises(lambda: render(rom, s_badsmp), M.M4AError, "sample pointer outside the ROM -> M4AError")
    raises(lambda: render(rom, s_badgoto), M.M4AError, "GOTO target outside the ROM -> M4AError")
    raises(lambda: render(rom, s_data), M.M4AError, "data byte with no running command -> M4AError")
    raises(lambda: render(rom, s_big), M.M4AError, "sample size past the ROM end -> M4AError")
    raises(lambda: render(rom, s_cmp), M.M4AError, "compressed sample type -> M4AError")
    raises(lambda: render(rom, s_xcmd), M.M4AError, "unknown XCMD -> M4AError")
    raises(lambda: M.render_song(rom[:len(rom) - 6], s_xcmd), M.M4AError,
           "truncated ROM (the last song header cut) -> M4AError")
    a = render(rom, s_good)[0]
    b = render(rom, s_good)[0]
    check(a == b and len(a) > 0, "render is deterministic (sha256 %s)" % hashlib.sha256(a).hexdigest()[:16])
    wav = M.wav_bytes(a)
    check(wav[:4] == b"RIFF" and wav[22] == 2 and struct.unpack_from("<I", wav, 24)[0] == 44100,
          "wav_bytes: stereo 44.1 kHz")


def player(rom, sid):
    return M._Player(rom, M.find_engine(rom), M._song_row(rom, B + 0x400, sid)[0], sid, False, False)


def frames(p, n, cgb=True):
    """Run n sequencer frames (plus the CGB envelope when cgb) on a bare _Player; no mixing."""
    for _ in range(n):
        p.seq_frame()
        if cgb:
            if p.c15:
                p.c15 -= 1
            else:
                p.c15 = 14
            for ch in p.cgb:
                if ch.on:
                    p.cgb_env(ch, p.c15 == 0)
        p.frame += 1


def test_limits():
    import tracemalloc
    # 64 overlapping sample headers 16 bytes apart, each claiming 1 MiB: a copying cache would hold 64 MiB
    r = Rom()
    while len(r.data) % 4:
        r.data.append(0)
    first = B + len(r.data)
    blob = bytearray(16 * 64 + (1 << 20))
    for k in range(64):
        struct.pack_into("<HHIII", blob, 16 * k, 0, 0x4000, 13379 * 1024, 0, 1 << 20)
    r.add(blob)
    g = r.group([ds_voice(first + 16 * k) for k in range(64)])
    body = [VOL, 127]
    for k in range(64):
        body += [VOICE, k, N(1), 60, 127, W(1)]
    s_many = r.song(g, [r.track(body + [FINE])])
    dc = r.sample([100] * 64, 13379, 0)
    s_loop = r.song(r.group([ds_voice(dc)]), [r.track([VOICE, 0, ("label", "l"), VOL, 100, W(1), GOTO, ("ref", "l")])])
    rom = r.build()
    tracemalloc.start()
    p, rep = render(rom, s_many, 3)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    check(rep["notes"] == 64 and peak < 16 << 20,
          "64 voices on 64 different 1 MiB samples: samples read in place (peak %.1f MiB traced)" % (peak / 1048576))
    smp = M.Sample(rom, first)
    check(isinstance(smp.data, memoryview) and smp.data.format == "b" and smp.data.nbytes == 1 << 20,
          "Sample.data is a signed-byte memoryview of the ROM (no copy)")
    old = M.MAX_COMMANDS_PER_SONG
    M.MAX_COMMANDS_PER_SONG = 500
    try:
        raises(lambda: render(rom, s_loop, 10), M.M4AError, "more than MAX_COMMANDS_PER_SONG commands -> M4AError")
    finally:
        M.MAX_COMMANDS_PER_SONG = old
    _, rep = render(rom, s_loop, 2)
    check(rep["commands"] == 3 * rep["frames"], "report counts the commands run (%d)" % rep["commands"])
    pl = player(rom, s_loop)
    out = pl.run(10)
    check(all(isinstance(x, array) for x in out[:4]) and out[2].typecode == "f" and out[0].typecode == "i",
          "long buffers are typed arrays (engine-rate 'i', PSG 'f')")
    check(M.MAX_SECONDS <= 300, "MAX_SECONDS is %g s" % M.MAX_SECONDS)
    raises(lambda: M.render_song(rom, 0, M.MAX_SECONDS + 1), M.M4AError, "max_seconds past MAX_SECONDS -> M4AError")


def test_engine_match():
    U = M.PSG_UNIT
    r = Rom()
    dc = r.sample([100] * 64, 13379, 0)
    one = r.sample([100] * SPF, 13379)                           # exactly one engine frame, no loop
    hi = r.sample([100] * 64, 13379, status=0x8000)              # loop flag in bit 15 only
    gd = r.group([ds_voice(dc)])
    s_tail = simple(r, ds_voice(one), [N(1), 60, 127, W(1), FINE], reverb=0x80 | 64)
    s_hiloop = simple(r, ds_voice(hi), [N(24), 60, 127, W(24), FINE])
    s_lfo = r.song(gd, [r.track([MODT, 0, LFOS, 10, MOD, 20, W(24), FINE])])
    s_wrap = r.song(gd, [r.track([LFOS, 64, MOD, 255, W(24), FINE])])
    s_eot = r.song(gd, [r.track([VOICE, 0, VOL, 127, TIE, 60, 127, W(2), TIE, 60, W(2), EOT, 60, W(2), FINE])])
    s_x0 = simple(r, ds_voice(dc), [XCMD, 0x00, N(4), 60, 127, W(4), FINE])
    s_x3 = simple(r, ds_voice(dc), [XCMD, 0x03, N(4), 60, 127, W(4), FINE])
    s_patt4 = r.song(gd, [r.track([VOICE, 0, VOL, 127, PATT, ("ref", "a"), N(2), 50, 127, W(2), FINE,
                                   ("label", "a"), PATT, ("ref", "b"), PEND,
                                   ("label", "b"), PATT, ("ref", "c"), PEND,
                                   ("label", "c"), N(2), 61, 127, W(2), PATT, ("ref", "d"), PEND,
                                   ("label", "d"), N(2), 62, 127, W(2), PEND])])
    s_sus0 = simple(r, cgb_voice(2, 2, attack=0, decay=1, sustain=0),
                    [XCMD, 8, 128, XCMD, 9, 5, N(96), 69, 127, W(96), FINE])
    s_sus0off = simple(r, cgb_voice(2, 2, attack=0, decay=1, sustain=0), [N(96), 69, 127, W(96), FINE])
    s_nosweep = simple(r, cgb_voice(1, 2, sweep=0x80 | 0x1E), [N(48), 69, 127, W(48), FINE])
    s_len = simple(r, cgb_voice(2, 2, length=48, sustain=15), [N(48), 69, 127, W(48), FINE])
    s_keywrap = simple(r, ds_voice(dc, typ=0x00), [KEYSH, 0x100 - 70, N(4), 60, 127, W(4), FINE])
    rom = r.build()

    # end of song: the reverb ring still holds the loud note frame while the current frames are silent
    p, rep = render(rom, s_tail)
    L, R = chans(p)
    check(R[mid(1)] == 0 and R[mid(7)] > 2000 and rep["ended"] and rep["frames"] > 8,
          "reverb tail: the song runs on while the ring holds a loud frame (echo %d at frame 7, %d frames)"
          % (R[mid(7)], rep["frames"]))
    L, R = chans(render(rom, s_hiloop)[0])
    check(R[mid(5)] == 100 * 125, "a sample loops on status bit 0x8000 too (either bit of 0xC000)")
    for low, want in ((0x05, 5), (0x80, 0), (0x85, 5), (0x00, 0)):
        e = M.EngineInfo(0, B, B, [], 1, MODE | low, True)
        check(e.reverb == want, "m4aSoundMode low byte 0x%02X -> reverb %d" % (low, want))

    # LFO advances with no notes playing; modM is an s8 store
    pl = player(rom, s_lfo)
    frames(pl, 5)
    check(pl.tracks[0].lfo_speed_c == 50 and not pl.tracks[0].chans, "LFO advances with no channel (5 ticks x 10)")
    pl = player(rom, s_wrap)
    frames(pl, 1)
    check(pl.tracks[0].mod_m == -1, "LFO depth 255 * 64 >> 6 = 255 wraps to modM -1 (got %d)" % pl.tracks[0].mod_m)
    tr = M._Track(0, B)
    tr.vol, tr.vol_x, tr.mod_t, tr.mod_m, tr.pan = 255, 64, 1, 127, 0
    tr.update_vol_pit()
    check(tr.vol_mr == ((128 * ((510 * 255) >> 7)) >> 8) & 0xFF == 252, "volMR is a byte store: 508 -> 252 (%d)"
          % tr.vol_mr)
    tr = M._Track(0, B)
    tr.key_shift, tr.key_shift_x = 100, 100
    tr.update_vol_pit()
    check(tr.key_m == -56, "keyM is an s8 store: +200 -> -56 (%d)" % tr.key_m)
    check(M.midi_key_to_freq(1024 * 1000, -2) == M.midi_key_to_freq(1024 * 1000, 178, 255)
          and M.cgb_freq(1, -2) == M.cgb_freq(1, 166, 255) and M.cgb_freq(4, -2) == M.cgb_freq(4, 80),
          "the lookups take u8 arguments: -2 is the byte 254 and clamps high (DirectSound and CGB)")
    pl = player(rom, s_keywrap)
    frames(pl, 1)
    ch = [c for c in pl.ds if c.on][0]
    check(ch.step == M.midi_key_to_freq(13379 * 1024, 0, 0) * pl.engine.div_freq,
          "KEYSH -70 on key 60: key + keyM = -10 clamps to key 0 (adds / bpl / movs #0, as the engine)")

    # EOT releases the newest of two notes on the same key
    pl = player(rom, s_eot)
    frames(pl, 5, cgb=False)
    a, b = pl.tracks[0].chans
    check(not a.stopped and b.stopped, "EOT releases the newest matching channel")
    for sid, x in ((s_x0, 0), (s_x3, 3)):
        _, rep = render(rom, sid)
        check(rep["notes"] == 0 and rep["ended"] and any("FINE" in w for w in rep["warnings"]),
              "XCMD 0x%02X acts as FINE (no note played)" % x)
    _, rep = render(rom, s_patt4, trace=True)
    keys = [x[3] for x in rep["trace"] if x[1] == "note"]
    check(keys == [61], "PATT nests 3 levels; a 4th ends the track (FINE) as ply_patt, nothing resumes (%s)" % keys)

    # CGB sustain 0: the decay ends in the pseudo-echo (or off), not a silent sustain
    L, R = chans(render(rom, s_sus0)[0])
    pp = []
    for k in (12, 13, 14, 16, 18, 19, 22):
        a, b = frame_range(k)
        pp.append((max(R[a:b]) - min(R[a:b])) // U)
    check(pp == [3, 1, 8, 8, 8, 0, 0], "CGB sustain 0: decay 15..0 (c15 at frame 13), echo (15*128+255)>>8 = 8 for "
          "5 frames, off (%s)" % pp)
    pl = player(rom, s_sus0off)
    frames(pl, 20)
    check(not pl.cgb[1].on, "CGB sustain 0 with no echo: the channel is switched off during the held note")
    L, R = chans(render(rom, s_nosweep)[0])
    h0 = crossings_hz(R, frame_range(1)[0], frame_range(4)[0])
    h1 = crossings_hz(R, frame_range(30)[0], frame_range(40)[0])
    check(abs(h1 - h0) < 3, "square 1 sweep byte with bit 7 set: no sweep (%.0f / %.0f Hz)" % (h0, h1))
    pl = player(rom, s_len)
    p, rep = render(rom, s_len)
    pl.run(30)
    check(pl.cgb[1].on and pl.cgb[1].muted and pl.cgb[1] in pl.tracks[0].chans,
          "CGB length expired: hardware silent, channel still allocated by the engine")
    check(rep["frames"] == 49, "the length-expired note keeps the song until its FINE (%d frames)" % rep["frames"])


def test_engine_match_2():
    r = Rom()
    dc = r.sample([100] * 64, 13379, 0)
    neg = r.sample([-100] * SPF, 13379)                         # one engine frame of -100, no loop
    gd = r.group([ds_voice(dc, typ=0x00)])
    drums = r.group([ds_voice(dc, typ=0x00, key=200)])
    s_keyhi = r.song(r.group([split_voice(0x80, drums)]), [r.track([VOICE, 0, VOL, 127, KEYSH, 100, N(4), 0, 127,
                                                                     W(4), FINE])])
    s_keyframe = r.song(gd, [r.track([VOICE, 0, VOL, 127, TIE, 60, 127, W(2), KEYSH, 0x100 - 70, W(4), FINE])])
    s_keycgb = simple(r, cgb_voice(1, 2), [KEYSH, 0x100 - 70, N(4), 60, 127, W(4), FINE])
    s_negrev = simple(r, ds_voice(neg), [N(1), 60, 127, W(1), FINE], reverb=0x80 | 64)
    s_flags = r.song(gd, [r.track([VOICE, 0, VOL, 127, PAN, 64, TIE, 60, 127, W(2), VOL, 30, BEND, 96, TIE, 62,
                                   W(2), VOL, 50, W(2), FINE])])
    s_s8 = r.song(gd, [r.track([PAN, 200, BEND, 255, TUNE, 240, VOL, 127, W(4), PAN, 0, BEND, 0, W(4), FINE])])
    s_eotecho = r.song(r.group([ds_voice(dc, typ=0x00), cgb_voice(2, 2, attack=0, decay=0, sustain=0)]),
                       [r.track([VOICE, 0, VOL, 127, XCMD, 8, 128, XCMD, 9, 50, TIE, 69, 127, W(2), VOICE, 1, TIE, 69,
                                 W(2), EOT, 69, W(2), FINE])])
    s_reuse = r.song(gd, [r.track([VOICE, 0, VOL, 127, TIE, 60, 127, TIE, 61, TIE, 62, TIE, 63, W(1),
                                   EOT, 60, EOT, 61, EOT, 62, EOT, 63, W(1), N(4), 70, W(4), FINE])])
    rom = r.build()
    div = M.find_engine(rom).div_freq

    # 1. keys: key + keyM above 255 wraps as a byte; below 0 clamps to 0 in the per-frame update and for CGB too
    pl = player(rom, s_keyhi)
    frames(pl, 1, cgb=False)
    ch = [c for c in pl.ds if c.on][0]
    check(ch.step == M.midi_key_to_freq(13379 * 1024, 44, 0) * div,
          "rhythm key 200 + KEYSH 100 = 300 wraps to key 44")
    pl = player(rom, s_keyframe)
    frames(pl, 4, cgb=False)
    ch = [c for c in pl.ds if c.on][0]
    check(ch.step == M.midi_key_to_freq(13379 * 1024, 0, 0) * div,
          "per-frame pitch update: held key 60 + KEYSH -70 clamps to key 0")
    pl = player(rom, s_keycgb)
    frames(pl, 1)
    check(pl.cgb[0].x == M.cgb_freq(1, 0) == 44, "CGB: key 60 + KEYSH -70 clamps to key 0 (register 44)")

    # 2. dac_8bit: the reverb rounds a negative echo byte up (+1), so the tail reaches 0 and the song ends
    pl = M._Player(rom, M.find_engine(rom), M._song_row(rom, B + 0x400, s_negrev)[0], s_negrev, False, True)
    left, right, _, _, ended = pl.run(400)
    got = [right[k * SPF] >> 8 for k in (0, 6, 7, 12, 13, 14, 18, 19, 20, 21)]
    # frame 0: -12500 -> -49; frames 6/7 (frame 0 as the newer, then the older ring frame): (-49*2*64) >> 9 = -13
    # -> -12; 12: (-12*2*64) >> 9 = -3 -> -2; 13: (-12*4*64) >> 9 = -6 -> -5; 14: -2; 18: -1 -> 0; 19/20: (-7*2*64)
    # >> 9 = -2 -> -1; then 0
    check(got == [-49, -12, -12, -2, -5, -2, 0, -1, -1, 0] and not any(right[21 * SPF:])
          and not any(left[21 * SPF:]),
          "dac_8bit reverb: tst #0x80 / addne #1 rounding, tail -12, -12, -2, -5, -2, -1, -1, 0 (%s)" % got)
    check(ended and pl.frame == 28, "dac_8bit reverb tail dies to 0: the song ends (%d frames)" % pl.frame)
    _, rep = render(rom, s_negrev, dac_8bit=True)
    check(rep["ended"], "render_song(dac_8bit=True) with reverb ends (%d frames)" % rep["frames"])

    # 4. a new note takes the pending VOL/BEND for itself; the older note keeps its values until a later change
    pl = player(rom, s_flags)
    frames(pl, 3, cgb=False)
    a, b = pl.tracks[0].chans
    f60 = M.midi_key_to_freq(13379 * 1024, 60, 0) * div
    check((a.vol_r, b.vol_r) == (126, 29) and a.step == f60,
          "VOL 30 / BEND +32 in the frame of a new note: new note gets them (vol 29), the older keeps 126 and its pitch"
          " (%d / %d)" % (a.vol_r, b.vol_r))
    frames(pl, 2, cgb=False)
    check((a.vol_r, b.vol_r) == (49, 49) and a.step == f60,
          "a later VOL 50 with no note reaches both notes (49 / 49); no pitch change, the older keeps its pitch")

    # 5. PAN, BEND, TUNE are s8 stores of arg - 64
    pl = player(rom, s_s8)
    frames(pl, 1, cgb=False)
    tr = pl.tracks[0]
    check((tr.pan, tr.bend, tr.tune) == (-120, -65, -80) and tr.vol_mr == 0 and tr.vol_ml == 253,
          "PAN 200 / BEND 255 / TUNE 240 wrap to -120 / -65 / -80 (hard left: volMR 0, volML 253) (%d %d %d, %d/%d)"
          % (tr.pan, tr.bend, tr.tune, tr.vol_mr, tr.vol_ml))
    frames(pl, 4, cgb=False)
    check((tr.pan, tr.bend) == (-64, -64), "PAN 0 / BEND 0: -64 (no wrap)")

    # 6. EOT passes over a CGB note in the sustain-0 echo and releases the older note on the key
    pl = player(rom, s_eotecho)
    frames(pl, 5)
    ds = [c for c in pl.ds if c.on][0]
    cg = pl.cgb[1]
    check(ds.stopped and cg.on and cg.echo and not cg.stopped,
          "EOT skips the CGB note in the sustain-0 echo (flags & 0x83 = 0) and releases the older DirectSound note")
    pl = player(rom, s_reuse)
    frames(pl, 3, cgb=False)
    keys = [c.key for c in pl.ds]
    check(keys == [60, 61, 62, 70], "4 equal stopped channels: the later one is reused (%s)" % keys)


def test_engine_match_3():
    r = Rom()
    dc = r.sample([100] * 64, 13379, 0)
    one = r.sample([100] * SPF, 13379)                           # exactly one engine frame, no loop
    gd = r.group([ds_voice(dc, typ=0x00)])
    s_frame = r.song(gd, [r.track([TEMPO, 150, VOICE, 0, VOL, 127, PAN, 64, TIE, 60, 127, W(1), VOL, 30, W(1),
                                   TIE, 62, 127, W(4), FINE])])
    s_fine = r.song(gd, [r.track([VOICE, 0, VOL, 127, PAN, 64, TIE, 60, 127, W(2), VOL, 10, FINE])])
    s_echo = simple(r, ds_voice(one), [N(1), 60, 127, W(1), FINE], reverb=0x80 | 64)
    rom = r.build()

    # 1. TrkVolPitSet runs once per frame after all its ticks: a VOL on the frame's first tick taken by a note on
    #    its second tick does not reach the older note
    pl = player(rom, s_frame)
    frames(pl, 4, cgb=False)
    a, b = pl.tracks[0].chans
    check((a.vol_r, b.vol_r) == (126, 29),
          "VOL 30 one tick before a new note in the same frame (TEMPO 150): the older note keeps 126 (%d / %d)"
          % (a.vol_r, b.vol_r))

    # 2. a change just before FINE does not reach the released channels (the track is no longer enabled)
    pl = player(rom, s_fine)
    frames(pl, 4, cgb=False)
    ch = [c for c in pl.ds if c.on][0]
    check(ch.stopped and ch.vol_r == 126 and not pl.tracks[0].enabled,
          "VOL 10 then FINE: the note is released at 126 (%d)" % ch.vol_r)

    # 3. reverb: before the ring holds P frames the older frame counts as zeros, so frame 0 echoes at P-1 and P
    P = M.find_engine(rom).reverb_frames
    L, R = chans(render(rom, s_echo)[0])
    echo = ((L[mid(0)] + R[mid(0)]) * 64) >> 9
    got = [R[mid(k)] for k in (P - 2, P - 1, P, P + 1)]
    check(got == [0, echo, echo, 0],
          "reverb 64, one-frame note: echoes %d at frames P-1 and P (P = %d) (%s)" % (echo, P, got))


def test_engine_arg():
    r = Rom()
    dc = r.sample([100] * 64, 13379, 0)
    simple(r, ds_voice(dc), [N(4), 60, 127, W(4), FINE])
    rom = r.build()
    e = M.find_engine(rom)
    raises(lambda: M.render_song(rom, 0, engine="engine"), M.M4AError, "engine of the wrong type -> M4AError")
    raises(lambda: M.list_songs(rom, engine={"songs": 1}), M.M4AError, "list_songs: engine of the wrong type")
    far = M.EngineInfo(e.signature_offset, B + 0x01000000, e.player_table, e.players, 300, e.mode, True)
    raises(lambda: M.render_song(rom, 0, engine=far), M.M4AError, "engine of another (bigger) ROM -> M4AError")
    raises(lambda: M.list_songs(rom, engine=far), M.M4AError, "list_songs: engine of another ROM -> M4AError")
    many = M.EngineInfo(e.signature_offset, e.song_table, e.player_table, e.players, 5000, e.mode, True)
    raises(lambda: M.render_song(rom, 3000, engine=many), M.M4AError, "engine whose song count runs past the ROM")


# ------------------------------------------------------------------------------------------------ the player's ROM

COTM_ZIP = os.path.join(ROOT, "Castlevania - Circle of the Moon (USA).zip")
# The sound ids CVHDmods' Nathan tools render (nathan_audio_assets.py IDS/LABELS)
NATHAN_SOUNDS = {101: "jump", 102: "double jump", 103: "landing", 104: "damage", 105: "dash", 106: "death",
                 107: "whip swing", 108: "whip spin", 120: "slide", 300: "DSS activation",
                 322: "Apollo fire bomb explosion", 349: "Uranus levitation casting", 350: "fire-earth-stone summon",
                 351: "ice summon", 352: "plant-healing summon", 353: "poison-wind summon",
                 354: "lightning-dark summon", 418: "attack grunt 1", 419: "attack grunt 2", 420: "attack grunt 3",
                 421: "knockback grunt 1", 422: "knockback grunt 2"}
BGM = 3


def test_cotm(wav_dir):
    if not os.path.isfile(COTM_ZIP):
        print("skip CotM: %s not present" % os.path.basename(COTM_ZIP))
        return
    with zipfile.ZipFile(COTM_ZIP) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".gba")]
        if not names:
            check(False, "CotM zip holds a .gba")
            return
        rom = z.read(names[0])
    t0 = time.perf_counter()
    e = M.find_engine(rom)
    check(e.songs > 422 and e.engine_rate == 10512 and e.max_channels == 12,
          "CotM: song table 0x%08X, %d songs, engine %d Hz, %d channels (scan %.2f s)"
          % (e.song_table, e.songs, e.engine_rate, e.max_channels, time.perf_counter() - t0))
    r = Rom()
    simple(r, ds_voice(r.sample([100] * 64, 13379, 0)), [N(4), 60, 127, W(4), FINE])
    raises(lambda: M.render_song(r.build(), 0, engine=e), M.M4AError, "CotM's engine on another (small) ROM -> M4AError")
    if wav_dir:
        os.makedirs(wav_dir, exist_ok=True)
    audio = spent = 0.0
    for sid, label in sorted(NATHAN_SOUNDS.items()):
        pcm, rep = M.render_song(rom, sid, 10, engine=e)
        audio += rep["seconds"]
        spent += rep["render_seconds"]
        ok = rep["peak"] > 1000 and rep["clipped_samples"] == 0 and rep["ended"] and 0.2 < rep["seconds"] < 8 \
            and not rep["warnings"]
        check(ok, "CotM sound %d (%s): %.2f s, peak %.1f dBFS, rms %.1f dBFS, %d notes, voices %s"
              % (sid, label, rep["seconds"], rep["peak_dbfs"] or -999, rep["rms_dbfs"] or -999, rep["notes"],
                 ",".join(sorted(set(rep["voices"].values())))))
        if wav_dir:
            fn = os.path.join(wav_dir, "sound_%03d_%s.wav" % (sid, label.replace(" ", "_")))
            with open(fn, "wb") as f:
                f.write(M.wav_bytes(pcm))
    pcm, rep = M.render_song(rom, BGM, 6, engine=e)
    audio += rep["seconds"]
    spent += rep["render_seconds"]
    check(rep["peak"] > 3000 and rep["clipped_samples"] == 0 and rep["notes"] > 20 and abs(rep["seconds"] - 6) < 0.05,
          "CotM BGM %d: 6 s, %d tracks, %d notes, peak %.1f dBFS, rms %.1f dBFS"
          % (BGM, rep["tracks"], rep["notes"], rep["peak_dbfs"], rep["rms_dbfs"]))
    if wav_dir:
        with open(os.path.join(wav_dir, "bgm_%03d_6s.wav" % BGM), "wb") as f:
            f.write(M.wav_bytes(pcm))
    print("speed: %.1f s of audio in %.2f s (%.0fx real time)" % (audio, spent, audio / spent if spent else 0))


def main():
    wav_dir = None
    args = sys.argv[1:]
    if args:
        if args[0] != "--wav-dir" or len(args) != 2 or args[1].startswith("-"):
            print("usage: python -I tools/hodlib/test_gba_m4a.py [--wav-dir DIR]", file=sys.stderr)
            return 2
        wav_dir = args[1]
    t = time.perf_counter()
    test_tables()
    test_engine_scan()
    test_timing()
    test_flow()
    test_ds_levels_envelopes()
    test_ds_samples()
    test_split_rhythm_lfo_prio()
    test_psg()
    test_reverb_and_dac()
    test_bounds_determinism()
    test_limits()
    test_engine_match()
    test_engine_match_2()
    test_engine_match_3()
    test_engine_arg()
    test_cotm(wav_dir)
    print("%d failure(s), %.1f s" % (len(FAILS), time.perf_counter() - t))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
