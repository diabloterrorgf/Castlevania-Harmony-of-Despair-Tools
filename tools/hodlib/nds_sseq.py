"""NDS sequenced music (SDAT SSEQ + SBNK + SWAR, the NitroSDK sound archive) rendered to PCM in Python + numpy.

The DS Castlevanias (Dawn of Sorrow, Portrait of Ruin, Order of Ecclesia) keep their music as SSEQ sequences played
on SBNK instrument banks whose samples are in SWAR wave archives, all inside an .sdat. The Mod Loader never runs
helper programs, so this renders a sequence from the player's own ROM itself (docs/research/ROM_ART_RECIPES.md 21).
Written from the public descriptions of the formats and of the NitroSDK sequencer (the SDAT format notes of the DS
homebrew community, GBATEK's DS sound chapter, and the behaviour the 2SF players document: the 192 Hz sequencer
update, the 240-unit tempo accumulator, the dB-scaled volume and envelope model), not from any player's source.

  Sdat(data)                       the archive: sequences(), seq(i), bank(i), wave_archive(i), index("seq", name)
  render_effect(sdat, archive, i, rate=32000)   -> (float32 mono array, does it end by itself): sequence i of a sequence archive (SSAR),
                                   the games' sound effects
  render(sdat, seq, rate=32000, max_seconds=300.0, loop_tail=None)   -> (float32 stereo array (n, 2), report)

The report has "seconds", "ended", "notes", "warnings" and, with loop_tail (sequencer updates), "loop_marks":
[(update of the backward jump, track, update its target first ran)] and "update_samples" (output samples per update),
as gba_m4a.render_song's loop marks.

The model (where it is simplified, by ear, as gba_m4a is):
  - The sequencer updates UPDATE_HZ times a second (ARM7 timer 64 * 2728 cycles of 33.513982 MHz); each update adds
    the tempo to a counter and runs one tick per 240 in it. A tick runs every track: its note lengths count down (a
    note ends in its release), then its commands until one waits.
  - A channel's envelope (per update): attack multiplies the level (from -723 dB/10, << 7) by the attack factor / 256
    until it is 0; decay and release subtract their rates; sustain holds Cnv_Sust. Volume in dB/10 is the envelope
    plus the scale of the velocity, the track's volume and expression and the sequence's volume (each 200 * log10(x
    / 127)), at least -723; the amplitude is 10 ** (dB / 200). Pan: the track's plus the instrument's (64 is the
    middle), linear. Pitch: (key - the instrument's base key) semitones + bend * range / 128 + LFO + portamento/sweep.
  - Samples: PCM8, PCM16, IMA-ADPCM, looped as the SWAV says, played with linear interpolation (the DS takes the
    nearest sample). PSG instruments: 8-step duty squares; noise: a 15-bit LFSR.
  - 16 channels; past 16 a released channel (quietest first), else the oldest, is taken.
  - Not modelled: the channel allocation masks and priorities, the player's volume, the hardware's 10-bit output.
"""
import math
import struct

MASTER_CLOCK = 33513982
UPDATE_HZ = MASTER_CLOCK / (64 * 2728)          # 191.955... sequencer updates a second
MAX_SECONDS = 300.0
EFFECT_LONGEST, EFFECT_LOOP, EFFECT_FADE = 20.0, 2.0, 0.1   # (seconds: of a sound effect; of one that never ends; its fade)
MAX_TRACKS = 16
MAX_CHANNELS = 16
MAX_COMMANDS_PER_TICK = 10000
MAX_COMMANDS = 8_000_000
SILENT = -92544                                  # -723 << 7: the envelope's floor
ATTACK_TABLE = (0x00, 0x01, 0x05, 0x0E, 0x1A, 0x26, 0x33, 0x3F, 0x49, 0x54, 0x5C, 0x64, 0x6D, 0x74, 0x7B, 0x7F, 0x84,
                0x89, 0x8F)
TYPES = {"seq": 0, "seqarc": 1, "bank": 2, "wavearc": 3, "player": 4, "group": 5, "player2": 6, "strm": 7}


class SseqError(ValueError):
    """An SDAT, sequence, bank or wave that can't be read (damaged, or not what the recipe names)."""


def _need(cond, what):
    if not cond:
        raise SseqError(what)


def scale(x):
    """Cnv_Scale: 0..127 -> dB/10 (0 is silence)."""
    x = max(0, min(127, int(x)))
    return -32768 if x == 0 else int(round(200 * math.log10(x / 127.0)))


def attack_factor(a):
    a = max(0, min(127, a))
    return ATTACK_TABLE[0x7F - a] if a >= 0x6D else 0xFF - a


def fall_rate(f):
    f = max(0, min(127, f))
    if f == 0x7F:
        return 0xFFFF
    if f == 0x7E:
        return 0x3C00
    if f < 0x32:
        return f * 2 + 1
    return 0x1E00 // (0x7E - f)


def sustain_level(s):
    return 0 if s >= 0x7F else max(SILENT, scale(s) << 7)


# ------------------------------------------------------------------------------------------------ the archive
class Sdat:
    def __init__(self, data):
        self.d = bytes(data)
        _need(self.d[:4] == b"SDAT" and len(self.d) >= 0x40, "not an SDAT sound archive")
        symb, _ss, info, _is, fat, _fs = struct.unpack_from("<6I", self.d, 0x10)
        _need(info and fat and max(info, fat) + 0x28 <= len(self.d), "SDAT without its INFO or FAT block")
        self.symb, self.info, self.fat = symb, info, fat
        self.fat_count = struct.unpack_from("<I", self.d, fat + 8)[0]
        _need(fat + 12 + 16 * self.fat_count <= len(self.d), "damaged SDAT file table")
        self._cache = {}

    def _record(self, base, t):
        off = struct.unpack_from("<I", self.d, base + 8 + 4 * t)[0]
        _need(base + off + 4 <= len(self.d), "damaged SDAT record")
        n = struct.unpack_from("<I", self.d, base + off)[0]
        _need(n <= 65535 and base + off + 4 + 4 * n <= len(self.d), "damaged SDAT record")
        return base + off, n

    def names(self, kind):
        """[name or None] of every entry of a kind ("seq", "bank", "wavearc", "strm")."""
        if not self.symb:
            return [None] * self._record(self.info, TYPES[kind])[1]
        at, n = self._record(self.symb, TYPES[kind])
        out = []
        for i in range(n):
            p = struct.unpack_from("<I", self.d, at + 4 + 4 * i)[0]
            if p and self.symb + p < len(self.d):
                e = self.d.find(b"\0", self.symb + p, self.symb + p + 128)
                out.append(self.d[self.symb + p:e].decode("ascii", "replace") if e > 0 else None)
            else:
                out.append(None)
        return out

    def index(self, kind, name):
        if isinstance(name, int):
            return name
        for i, n in enumerate(self.names(kind)):
            if n == name:
                return i
        raise SseqError("the SDAT has no %s named %s" % (kind, name))

    def _info(self, kind, i, size):
        at, n = self._record(self.info, TYPES[kind])
        _need(0 <= i < n, "the SDAT has no %s %d" % (kind, i))
        e = struct.unpack_from("<I", self.d, at + 4 + 4 * i)[0]
        _need(e and self.info + e + size <= len(self.d), "%s %d has no INFO entry" % (kind, i))
        return self.info + e

    def _file(self, fid, what):
        _need(fid < self.fat_count, "%s: file %d is not in the SDAT" % (what, fid))
        off, size = struct.unpack_from("<II", self.d, self.fat + 12 + 16 * fid)
        _need(off + size <= len(self.d), "%s: its file is outside the SDAT" % what)
        return self.d[off:off + size]

    def archive_names(self):
        """[name or None] of the sequence archives; each has the list of its sequences' names beside its own."""
        return [n for n, _ in self._archives()]

    def _archives(self):
        if not self.symb:
            return [(None, 0)] * self._record(self.info, TYPES["seqarc"])[1]
        off = struct.unpack_from("<I", self.d, self.symb + 8 + 4 * TYPES["seqarc"])[0]
        _need(self.symb + off + 4 <= len(self.d), "damaged SDAT record")
        n = struct.unpack_from("<I", self.d, self.symb + off)[0]
        at = self.symb + off + 4
        _need(n <= 65535 and at + 8 * n <= len(self.d), "damaged SDAT record")
        return [(self._name(p), q) for p, q in (struct.unpack_from("<II", self.d, at + 8 * i) for i in range(n))]

    def _name(self, p):
        e = self.d.find(b"\0", self.symb + p, self.symb + p + 128) if p and self.symb + p < len(self.d) else -1
        return self.d[self.symb + p:e].decode("ascii", "replace") if e > 0 else None

    def effect_name(self, archive, i):
        """The name of sequence i of sequence archive number `archive`, None when it has none."""
        every = self._archives()
        at = self.symb + every[archive][1] if self.symb and 0 <= archive < len(every) and every[archive][1] else 0
        if not at or at + 4 > len(self.d) or not 0 <= i < struct.unpack_from("<I", self.d, at)[0] or at + 8 + 4 * i > len(self.d):
            return None
        return self._name(struct.unpack_from("<I", self.d, at + 4 + 4 * i)[0])

    def archive(self, name):
        """A sequence archive by its name or number: (its bytes, where its sequences' offsets count from, how many it has)."""
        i = name
        if not isinstance(name, int):
            names = self.archive_names()
            _need(name in names, "the SDAT has no sequence archive named %s" % name)
            i = names.index(name)
        raw = self._file(struct.unpack_from("<H", self.d, self._info("seqarc", i, 4))[0], "sequence archive %s" % name)
        _need(raw[:4] == b"SSAR" and len(raw) >= 0x20, "sequence archive %s is no SSAR" % name)
        base, n = struct.unpack_from("<II", raw, 0x18)
        _need(0x20 + 12 * n <= len(raw) and base <= len(raw), "sequence archive %s is damaged" % name)
        return raw, base, n

    def _most(self, kind, player):
        """How many sounds a player plays at once (a sequence's), of the archive's list `kind`."""
        return max(1, self.d[self._info(kind, player, 1)])

    def effect_player(self, archive, i):
        """(its player, how many that one plays at once) of sequence i of a sequence archive: one more ends the oldest."""
        raw, _, n = self.archive(archive)
        _need(0 <= i < n, "sequence archive %s has %d sequences (no number %d)" % (archive, n, i))
        player = raw[0x20 + 12 * i + 9]
        return player, self._most("player", player)

    def stream_player(self, name):
        """The same of a stream: its player plays one."""
        return self.d[self._info("strm", self.index("strm", name), 7) + 6], 1

    def seq_info(self, i):
        at = self._info("seq", i, 10)
        fid, _u, bank, vol, cpr, ppr, ply = struct.unpack_from("<HHHBBBB", self.d, at)
        return {"file": fid, "bank": bank, "volume": vol, "channel_priority": cpr, "player_priority": ppr,
                "player": ply}

    def sequences(self):
        """[{index, name, bank, volume, bytes}] of the sequences that have a file."""
        out = []
        names = self.names("seq")
        for i, n in enumerate(names):
            try:
                inf = self.seq_info(i)
                size = struct.unpack_from("<I", self.d, self.fat + 12 + 16 * inf["file"] + 4)[0] \
                    if inf["file"] < self.fat_count else 0
            except (SseqError, struct.error):
                continue
            out.append({"index": i, "name": n, "bank": inf["bank"], "volume": inf["volume"], "bytes": size})
        return out

    def seq(self, i):
        inf = self.seq_info(i)
        return self._file(inf["file"], "sequence %d" % i), inf

    def bank(self, i):
        key = ("bank", i)
        if key not in self._cache:
            at = self._info("bank", i, 12)
            fid, _u, *wa = struct.unpack_from("<HH4H", self.d, at)
            self._cache[key] = Bank(self._file(fid, "bank %d" % i), [None if w == 0xFFFF else w for w in wa], i)
        return self._cache[key]

    def wave_archive(self, i):
        key = ("wavearc", i)
        if key not in self._cache:
            at = self._info("wavearc", i, 4)
            fid = struct.unpack_from("<I", self.d, at)[0] & 0xFFFFFF
            self._cache[key] = WaveArchive(self._file(fid, "wave archive %d" % i), i)
        return self._cache[key]


def _adpcm(data, at, end):
    import numpy as np
    from .romsound import adpcm
    _need(at + 4 <= end <= len(data), "ADPCM wave outside its archive")
    return np.frombuffer(adpcm(data, at, end, (end - at - 4) * 2).tobytes(), dtype="<i2").astype(np.float32)


class Wave:
    __slots__ = ("data", "rate", "loop", "loop_start", "length")

    def __init__(self, raw, at, what):
        import numpy as np
        _need(at + 12 <= len(raw), "%s outside its archive" % what)
        kind, loop, rate, _timer, loopw, restw = struct.unpack_from("<BBHHHI", raw, at)
        _need(kind in (0, 1, 2) and rate >= 1000, "%s: type %d at %d Hz" % (what, kind, rate))
        end = at + 12 + 4 * (loopw + restw)
        _need(end <= len(raw), "%s outside its archive" % what)
        body = raw[at + 12:end]
        if kind == 0:
            d = np.frombuffer(body, dtype="i1").astype(np.float32) * 256.0
            ls = loopw * 4
        elif kind == 1:
            d = np.frombuffer(body[:len(body) & ~1], dtype="<i2").astype(np.float32)
            ls = loopw * 2
        else:
            d = _adpcm(raw, at + 12, end)
            ls = max(0, (loopw * 4 - 4) * 2)
        _need(len(d) > 0, "%s is empty" % what)
        self.data = np.concatenate([d, d[:1] if not loop else d[min(ls, len(d) - 1):min(ls, len(d) - 1) + 1]])
        self.length = len(d)
        self.rate = rate
        self.loop = bool(loop) and ls < len(d)
        self.loop_start = ls if self.loop else 0


class WaveArchive:
    def __init__(self, raw, idx):
        _need(raw[:4] == b"SWAR" and raw[0x10:0x14] == b"DATA" and len(raw) >= 0x3C, "wave archive %d is no SWAR" % idx)
        self.raw, self.idx = raw, idx
        self.n = struct.unpack_from("<I", raw, 0x38)[0]
        _need(0x3C + 4 * self.n <= len(raw), "wave archive %d is damaged" % idx)
        self.waves = {}

    def wave(self, i):
        _need(0 <= i < self.n, "wave archive %d has no wave %d" % (self.idx, i))
        if i not in self.waves:
            self.waves[i] = Wave(self.raw, struct.unpack_from("<I", self.raw, 0x3C + 4 * i)[0],
                                 "wave %d of archive %d" % (i, self.idx))
        return self.waves[i]


def _region(raw, at, what):
    """One instrument's 10 bytes after its type: (swav, swar, base key, attack, decay, sustain, release, pan)."""
    _need(at + 10 <= len(raw), "%s outside its bank" % what)
    return struct.unpack_from("<HHBBBBBB", raw, at)


class Bank:
    """An SBNK: program -> instrument; instrument(prog, key) -> (type, region) or None."""

    def __init__(self, raw, wave_archives, idx):
        _need(raw[:4] == b"SBNK" and raw[0x10:0x14] == b"DATA" and len(raw) >= 0x3C, "bank %d is no SBNK" % idx)
        self.raw, self.idx, self.wa = raw, idx, wave_archives
        self.n = struct.unpack_from("<I", raw, 0x38)[0]
        _need(0x3C + 4 * self.n <= len(raw), "bank %d is damaged" % idx)

    def instrument(self, prog, key):
        if not 0 <= prog < self.n:
            return None
        typ, off = struct.unpack_from("<BH", self.raw, 0x3C + 4 * prog)
        what = "bank %d program %d" % (self.idx, prog)
        if typ == 0:
            return None
        if typ < 16:
            return typ, _region(self.raw, off, what)
        if typ == 16:                      # drum set: low, high, then 12 bytes per key (u16 type + the region)
            _need(off + 2 <= len(self.raw), what + " outside its bank")
            lo, hi = self.raw[off], self.raw[off + 1]
            if not lo <= key <= hi:
                return None
            at = off + 2 + 12 * (key - lo)
            _need(at + 12 <= len(self.raw), what + " outside its bank")
            return struct.unpack_from("<H", self.raw, at)[0] & 0xFF, _region(self.raw, at + 2, what)
        if typ == 17:                      # key split: 8 upper keys, then 12 bytes per region in use
            _need(off + 8 <= len(self.raw), what + " outside its bank")
            ups = self.raw[off:off + 8]
            for r, up in enumerate(ups):
                if up == 0:
                    break
                if key <= up:
                    at = off + 8 + 12 * r
                    _need(at + 12 <= len(self.raw), what + " outside its bank")
                    return struct.unpack_from("<H", self.raw, at)[0] & 0xFF, _region(self.raw, at + 2, what)
            return None
        return None


# ------------------------------------------------------------------------------------------------ the player
class _Chan:
    __slots__ = ("track", "key", "vel", "wave", "kind", "duty", "base", "pos", "state", "ampl", "attack", "decay",
                 "sustain", "release", "pan", "length", "age", "sweep", "sweep_len", "sweep_c", "on", "lfsr")

    def __init__(self):
        self.on = False


class _Track:
    def __init__(self, index, ptr):
        self.index, self.ptr = index, ptr
        self.enabled = True
        self.wait = 0
        self.prog = 0
        self.vol, self.expr, self.pan, self.transpose = 127, 127, 64, 0
        self.bend, self.bend_range = 0, 2
        self.mod_depth, self.mod_speed, self.mod_type, self.mod_range, self.mod_delay = 0, 16, 0, 1, 0
        self.mod_c, self.mod_delay_c = 0, 0
        self.attack = self.decay = self.sustain = self.release = 0xFF
        self.note_wait, self.tie = True, False
        self.until = None                        # (the channel whose end the track waits for: a sound effect's note without a length)
        self.porta, self.porta_key, self.porta_time = False, 60, 0
        self.sweep = 0
        self.calls, self.loops = [], []
        self.flag = True
        self.chans = []


class _Player:
    def __init__(self, sdat, data, base, info, rate, rnd_seed=1):
        self.sdat, self.d, self.base = sdat, data, base
        self.bank = sdat.bank(info["bank"])
        self.seq_vol = scale(info["volume"])
        self.rate = rate
        self.tracks = [_Track(0, base)]
        self.chans = [_Chan() for _ in range(MAX_CHANNELS)]
        self.tempo, self.tempo_c = 120, 0
        self.master = 127
        self.vars = [0] * 32
        self.rnd = rnd_seed & 0xFFFFFFFF
        self.middle = False                     # (a sound effect: a value by chance is the middle of its range, a note without a length holds its track until it has sounded)
        self.update = 0
        self.notes = self.commands = 0
        self.warnings = []
        self.marks = None
        self.stop_at = None
        self.age = 0

    def warn(self, t):
        if t not in self.warnings and len(self.warnings) < 32:
            self.warnings.append(t)

    # --- reading
    def u8(self, tr):
        _need(0 <= tr.ptr < len(self.d), "track %d runs past the sequence" % tr.index)
        v = self.d[tr.ptr]
        tr.ptr += 1
        return v

    def u16(self, tr):
        return self.u8(tr) | self.u8(tr) << 8

    def u24(self, tr):
        return self.u8(tr) | self.u8(tr) << 8 | self.u8(tr) << 16

    def varlen(self, tr):
        v = 0
        for _ in range(4):
            b = self.u8(tr)
            v = v << 7 | b & 0x7F
            if not b & 0x80:
                return v
        raise SseqError("track %d: a bad variable-length number" % tr.index)

    def random(self):
        self.rnd = (self.rnd * 1664525 + 1013904223) & 0xFFFFFFFF
        return self.rnd >> 16

    def arg(self, tr, kind, mode):
        """The command's last argument: normal, random (0xA0: s16 min, s16 max) or a variable's (0xA1: u8 var)."""
        if mode == "rnd":
            lo, hi = struct.unpack("<hh", bytes(self.u8(tr) for _ in range(4)))
            return (lo + hi) // 2 if self.middle else lo + self.random() % max(1, hi - lo + 1)
        if mode == "var":
            return self.vars[self.u8(tr) & 31]
        if kind == "u8":
            return self.u8(tr)
        if kind == "s8":
            v = self.u8(tr)
            return v - 256 if v > 127 else v
        if kind == "u16":
            return self.u16(tr)
        if kind == "s16":
            v = self.u16(tr)
            return v - 65536 if v > 32767 else v
        return self.varlen(tr)

    def target(self, tr, off):
        _need(0 <= self.base + off < len(self.d), "track %d jumps outside the sequence" % tr.index)
        return self.base + off

    # --- commands
    def command(self, tr):
        if self.marks is not None:
            self.marks["first"].setdefault((tr.index, tr.ptr), self.update)
        cmd = self.u8(tr)
        mode, run = None, True
        if cmd == 0xA2:                          # if: run the next command only when the compare flag is set
            run = tr.flag
            cmd = self.u8(tr)
        if cmd in (0xA0, 0xA1):
            mode = "rnd" if cmd == 0xA0 else "var"
            cmd = self.u8(tr)
        if cmd < 0x80:
            vel = self.u8(tr)
            dur = self.arg(tr, "var", mode)
            if run:
                self.note(tr, cmd + tr.transpose, vel & 0x7F, dur)
                if tr.note_wait:
                    tr.wait = dur
                    if self.middle and not dur:
                        tr.until = next((c for c in reversed(tr.chans) if c.on and c.age == self.age), None)
            return
        if cmd == 0x80:
            v = self.arg(tr, "var", mode)
            if run:
                tr.wait = v
        elif cmd == 0x81:
            v = self.arg(tr, "var", mode)
            if run:
                tr.prog = v & 0xFFFF
        elif cmd == 0x93:                        # open a track
            n, off = self.u8(tr), self.u24(tr)
            if run:
                if n >= MAX_TRACKS or any(t.index == n for t in self.tracks):
                    self.warn("a track opened twice or past 16 was left out")
                else:
                    self.tracks.append(_Track(n, self.target(tr, off)))
                    if self.marks is not None:
                        self.marks["opened"] += 1
        elif cmd == 0x94:                        # jump (a backward one is the song's loop)
            off = self.u24(tr)
            if run:
                t = self.target(tr, off)
                if self.marks is not None and t < tr.ptr:
                    self.mark_jump(tr, t)
                tr.ptr = t
        elif cmd == 0x95:                        # call
            off = self.u24(tr)
            if run:
                _need(len(tr.calls) < 3, "track %d calls deeper than 3" % tr.index)
                tr.calls.append(tr.ptr)
                tr.ptr = self.target(tr, off)
        elif 0xB0 <= cmd <= 0xBD:                # variables
            var = self.u8(tr) & 31
            val = self.arg(tr, "s16", mode)
            if run:
                self.var_op(tr, cmd, var, val)
        elif 0xC0 <= cmd <= 0xD5:
            kind = "s8" if cmd in (0xC3, 0xC4) else "u8"
            v = self.arg(tr, kind, mode)
            if run:
                self.set(tr, cmd, v)
        elif cmd in (0xE0, 0xE1, 0xE3):
            v = self.arg(tr, "s16" if cmd == 0xE3 else "u16", mode)
            if run:
                if cmd == 0xE0:
                    tr.mod_delay = v
                elif cmd == 0xE1:
                    self.tempo = v
                else:
                    tr.sweep = v
        elif cmd == 0xFC:                        # loop end
            if run and tr.loops:
                at, count = tr.loops[-1]
                if count == 0:                   # (endless: the song's loop)
                    if self.marks is not None:
                        self.mark_jump(tr, at)
                    tr.ptr = at
                elif count > 1:
                    tr.loops[-1] = (at, count - 1)
                    tr.ptr = at
                else:
                    tr.loops.pop()
        elif cmd == 0xFD:                        # return
            if run and tr.calls:
                tr.ptr = tr.calls.pop()
        elif cmd == 0xFE:                        # the tracks in use (u16 mask)
            self.u16(tr)
        elif cmd == 0xFF:
            if run:
                tr.enabled = False
                for c in tr.chans:
                    self.release(c)
        elif cmd == 0xD6:                        # print a variable (debug)
            self.u8(tr)
        else:
            raise SseqError("track %d: unknown command 0x%02X at 0x%X" % (tr.index, cmd, tr.ptr - 1))

    def set(self, tr, cmd, v):
        if cmd == 0xC0:
            tr.pan = v & 0x7F
        elif cmd == 0xC1:
            tr.vol = v & 0x7F
        elif cmd == 0xC2:
            self.master = v & 0x7F
        elif cmd == 0xC3:
            tr.transpose = v
        elif cmd == 0xC4:
            tr.bend = v
        elif cmd == 0xC5:
            tr.bend_range = v
        elif cmd == 0xC7:
            tr.note_wait = bool(v)
        elif cmd == 0xC8:
            tr.tie = bool(v)
            for c in tr.chans:
                self.release(c)
        elif cmd == 0xC9:
            tr.porta_key, tr.porta = v + tr.transpose, True
        elif cmd == 0xCA:
            tr.mod_depth = v
        elif cmd == 0xCB:
            tr.mod_speed = v
        elif cmd == 0xCC:
            tr.mod_type = v
        elif cmd == 0xCD:
            tr.mod_range = v
        elif cmd == 0xCE:
            tr.porta = bool(v)
        elif cmd == 0xCF:
            tr.porta_time = v
        elif cmd == 0xD0:
            tr.attack = v
        elif cmd == 0xD1:
            tr.decay = v
        elif cmd == 0xD2:
            tr.sustain = v
        elif cmd == 0xD3:
            tr.release = v
        elif cmd == 0xD4:                        # loop start (count; 0 endless)
            if len(tr.loops) < 3:
                tr.loops.append((tr.ptr, v))
        elif cmd == 0xD5:
            tr.expr = v & 0x7F
        # (0xC6 priority: not modelled)

    def var_op(self, tr, cmd, var, val):
        v = self.vars
        if cmd == 0xB0:
            v[var] = val
        elif cmd == 0xB1:
            v[var] += val
        elif cmd == 0xB2:
            v[var] -= val
        elif cmd == 0xB3:
            v[var] *= val
        elif cmd == 0xB4:
            v[var] = int(v[var] / val) if val else v[var]
        elif cmd == 0xB5:
            v[var] = v[var] << val if val >= 0 else v[var] >> -val
        elif cmd == 0xB6:
            v[var] = self.random() % (abs(val) + 1) * (1 if val >= 0 else -1)
        elif cmd == 0xB8:
            tr.flag = v[var] == val
        elif cmd == 0xB9:
            tr.flag = v[var] >= val
        elif cmd == 0xBA:
            tr.flag = v[var] > val
        elif cmd == 0xBB:
            tr.flag = v[var] <= val
        elif cmd == 0xBC:
            tr.flag = v[var] < val
        elif cmd == 0xBD:
            tr.flag = v[var] != val
        v[var] = max(-32768, min(32767, v[var]))

    def mark_jump(self, tr, target):
        m = self.marks
        m["jumps"].append((self.update, tr.index, m["first"].get((tr.index, target))))
        looped = {t for _u, t, _s in m["jumps"]}
        if self.stop_at is None and all(t.index in looped or not t.enabled for t in self.tracks):
            self.stop_at = self.update + m["tail"]

    # --- notes and channels
    def note(self, tr, key, vel, dur):
        key = max(0, min(127, key))
        self.notes += 1
        if tr.tie:
            live = [c for c in tr.chans if c.on and c.state != "release"]
            if live:
                c = live[-1]
                c.key, c.vel = key, vel
                c.length = dur if dur else -1
                return
        inst = self.bank.instrument(tr.prog, key)
        if inst is None:
            self.warn("program %d has no instrument for key %d" % (tr.prog, key))
            return
        typ, (swav, swar, base, a, d, s, r, ipan) = inst
        c = self.free_channel()
        c.track, c.key, c.vel, c.kind, c.base = tr, key, vel, typ, base
        c.wave, c.duty, c.lfsr = None, 0, 0x7FFF
        if typ == 1:
            wa = self.bank.wa[swar] if swar < 4 else None
            if wa is None:
                self.warn("program %d names wave archive slot %d, which its bank has not" % (tr.prog, swar))
                return
            c.wave = self.sdat.wave_archive(wa).wave(swav)
        elif typ == 2:
            c.duty = swav & 7
        elif typ != 3:
            self.warn("instrument type %d is not played" % typ)
            return
        c.attack = attack_factor(a if tr.attack == 0xFF else tr.attack)
        c.decay = fall_rate(d if tr.decay == 0xFF else tr.decay)
        c.sustain = sustain_level(s if tr.sustain == 0xFF else tr.sustain)
        c.release = fall_rate(r if tr.release == 0xFF else tr.release)
        c.pan = ipan - 64
        c.state, c.ampl, c.pos, c.on = "attack", SILENT, 0.0, True
        c.length = dur if dur else -1
        c.sweep = tr.sweep
        if tr.porta:
            c.sweep += (tr.porta_key - key) * 64
        c.sweep_len = dur if not tr.porta_time else max(1, (tr.porta_time * tr.porta_time * abs(c.sweep)) >> 11)
        c.sweep_c = 0
        tr.porta_key = key
        self.age += 1
        c.age = self.age
        tr.chans = [x for x in tr.chans if x.on and x is not c] + [c]

    def free_channel(self):
        for c in self.chans:
            if not c.on:
                return c
        rel = [c for c in self.chans if c.state == "release"]
        c = min(rel, key=lambda x: x.ampl) if rel else min(self.chans, key=lambda x: x.age)
        if c.track is not None and c in c.track.chans:
            c.track.chans.remove(c)
        c.on = False
        return c

    def release(self, c):
        if c.on and c.state != "release":
            c.state = "release"

    def tick(self):
        for tr in list(self.tracks):
            if not tr.enabled:
                continue
            for c in tr.chans:
                if c.on and c.state != "release" and c.length > 0:
                    c.length -= 1
                    if c.length == 0:
                        self.release(c)
                if c.on and c.sweep_c < c.sweep_len:
                    c.sweep_c += 1
            if tr.until is not None:
                if tr.until.on and tr.until.track is tr:
                    continue
                tr.until = None
            n = 0
            while tr.enabled and tr.wait == 0 and tr.until is None:
                n += 1
                _need(n <= MAX_COMMANDS_PER_TICK, "track %d runs %d commands without waiting (an endless loop)"
                      % (tr.index, MAX_COMMANDS_PER_TICK))
                self.command(tr)
            self.commands += n
            _need(self.commands <= MAX_COMMANDS, "the sequence runs too many commands")
            if tr.enabled and tr.wait > 0:
                tr.wait -= 1

    def envelope(self, c):
        if c.state == "attack":           # (at least one dB/10 step an update, as the sequencer does)
            old, a = c.ampl >> 7, c.ampl
            while True:
                a = int(a * c.attack / 256)
                if a >> 7 != old or a == 0:
                    break
            c.ampl = a
            if c.ampl == 0:
                c.state = "decay"
        elif c.state == "decay":
            c.ampl -= c.decay
            if c.ampl <= c.sustain:
                c.ampl, c.state = c.sustain, "sustain"
        elif c.state == "release":
            c.ampl -= c.release
            if c.ampl <= SILENT:
                c.on = False

    def lfo(self, tr):
        """The track's LFO this update: a sine of -127..127 times depth and range (0 while delayed or off)."""
        if not tr.mod_depth or not tr.mod_range:
            return 0.0
        if tr.mod_delay_c < tr.mod_delay:
            tr.mod_delay_c += 1
            return 0.0
        tr.mod_c = (tr.mod_c + (tr.mod_speed << 6)) & 0x7FFF
        return math.sin(2 * math.pi * tr.mod_c / 0x8000) * 127 * tr.mod_depth * tr.mod_range / 256.0

    def mix(self, out, at, n):
        import numpy as np
        mods = {}
        for tr in self.tracks:
            mods[tr.index] = self.lfo(tr)
        for c in self.chans:
            if not c.on:
                continue
            self.envelope(c)
            if not c.on:
                continue
            tr = c.track
            m = mods.get(tr.index, 0.0)
            db = (c.ampl >> 7) + scale(c.vel) + scale(tr.vol) + scale(tr.expr) + scale(self.master) + self.seq_vol
            if tr.mod_type == 1:
                db += m
            if db <= -723:
                continue
            amp = 10 ** (db / 200.0)
            pan = max(0, min(127, tr.pan + c.pan + (int(m) if tr.mod_type == 2 else 0)))
            gl, gr = amp * (127 - pan) / 127.0, amp * pan / 127.0
            semis = c.key - c.base + tr.bend * tr.bend_range / 128.0
            if tr.mod_type == 0:
                semis += m / 64.0
            if c.sweep and c.sweep_len:
                semis += c.sweep * (1 - min(1.0, c.sweep_c / c.sweep_len)) / 64.0
            ratio = 2.0 ** (semis / 12.0)
            if c.kind == 1:
                w = c.wave
                step = w.rate * ratio / self.rate
                pos = c.pos + step * np.arange(n, dtype=np.float64)
                if w.loop:
                    span = w.length - w.loop_start
                    over = pos >= w.length
                    if over.any():
                        pos[over] = w.loop_start + np.mod(pos[over] - w.loop_start, span)
                    nxt = c.pos + step * n
                    c.pos = nxt if nxt < w.length else w.loop_start + math.fmod(nxt - w.loop_start, span)
                else:
                    keep = pos < w.length - 1
                    if not keep.all():
                        pos = pos[keep]
                        c.on = False
                    c.pos += step * n
                if not len(pos):
                    continue
                i = pos.astype(np.int64)
                f = (pos - i).astype(np.float32)
                j = i + 1
                if w.loop:
                    j[j >= w.length] = w.loop_start
                s = w.data[i] * (1 - f) + w.data[j] * f
            elif c.kind == 2:                    # PSG square: 8 steps, duty (d + 1) / 8 high
                freq = 440.0 * ratio
                ph = (c.pos + freq * 8 / self.rate * np.arange(n)) % 8
                c.pos = (c.pos + freq * 8 / self.rate * n) % 8
                s = np.where(ph < c.duty + 1, 16384.0, -16384.0).astype(np.float32)
            else:                                # noise: the 15-bit LFSR clocked at 8 x the note's frequency
                freq = 440.0 * ratio * 8
                steps = (c.pos + freq / self.rate * np.arange(n)).astype(np.int64)
                c.pos += freq / self.rate * n
                s = np.where(_NOISE[steps % len(_NOISE)], 16384.0, -16384.0).astype(np.float32)
            k = len(s)
            out[at:at + k, 0] += s * gl
            out[at:at + k, 1] += s * gr

    def run(self, max_updates):
        import numpy as np
        total = int(max_updates * self.rate / UPDATE_HZ) + 2
        out = np.zeros((total, 2), dtype=np.float32)
        spu = self.rate / UPDATE_HZ
        ended = False
        while self.update < max_updates and (self.stop_at is None or self.update < self.stop_at):
            self.tempo_c += self.tempo
            while self.tempo_c >= 240:
                self.tempo_c -= 240
                self.tick()
            a = int(round(self.update * spu))
            b = int(round((self.update + 1) * spu))
            self.mix(out, a, b - a)
            self.update += 1
            if not any(t.enabled for t in self.tracks) and not any(c.on for c in self.chans):
                ended = True
                break
        return out[:int(round(self.update * spu))], ended


def _noise_table():
    lfsr, out = 0x7FFF, []
    for _ in range(32767):
        bit = lfsr & 1
        lfsr >>= 1
        if bit:
            lfsr ^= 0x6000
        out.append(bool(bit))
    import numpy as np
    return np.array(out, dtype=bool)


_NOISE = None


def render(sdat, seq, rate=32000, max_seconds=MAX_SECONDS, loop_tail=None):
    """Render a sequence (index or symbol name) to float32 stereo at `rate`. Returns (pcm (n, 2), report)."""
    global _NOISE
    if _NOISE is None:
        _NOISE = _noise_table()
    _need(8000 <= rate <= 48000, "rate 8000 to 48000 Hz")
    _need(0 < max_seconds <= MAX_SECONDS, "seconds: at most %g" % MAX_SECONDS)
    i = sdat.index("seq", seq)
    raw, info = sdat.seq(i)
    _need(raw[:4] == b"SSEQ" and raw[0x10:0x14] == b"DATA" and len(raw) >= 0x1C, "sequence %s is no SSEQ" % seq)
    base = struct.unpack_from("<I", raw, 0x18)[0]
    _need(0x1C <= base <= len(raw), "sequence %s is damaged" % seq)
    p = _Player(sdat, raw, base, info, rate)
    if loop_tail is not None:
        p.marks = {"first": {}, "jumps": [], "tail": max(0, int(loop_tail)), "opened": 0}
    pcm, ended = p.run(int(max_seconds * UPDATE_HZ))
    report = {"seq": i, "name": sdat.names("seq")[i] if i < len(sdat.names("seq")) else None, "bank": info["bank"],
              "tracks": len(p.tracks), "updates": p.update, "seconds": round(len(pcm) / rate, 4), "ended": ended,
              "notes": p.notes, "commands": p.commands, "warnings": p.warnings}
    if p.marks is not None:
        report["loop_marks"] = list(p.marks["jumps"])
        report["update_samples"] = rate / UPDATE_HZ
    return pcm, report


def render_effect(sdat, archive, i, rate=32000):
    """Sequence i of the sequence archive `archive` (its name or number), a sound effect, as float32 mono at `rate` in the scale of 16-bit samples, and whether it ends by itself.
    The same each time: a value by chance is the middle of its range. Left and right are put together (a game pans an effect by where it happens).
    One that never ends (it loops, or a note without an end plays a wave that loops) is cut after EFFECT_LOOP seconds, with a short fade."""
    global _NOISE
    if _NOISE is None:
        _NOISE = _noise_table()
    _need(8000 <= rate <= 48000, "rate 8000 to 48000 Hz")
    raw, base, n = sdat.archive(archive)
    _need(0 <= i < n, "sequence archive %s has %d sequences (no number %d)" % (archive, n, i))
    off, bank, vol = struct.unpack_from("<IHB", raw, 0x20 + 12 * i)
    _need(base + off < len(raw), "sequence %d of %s is damaged" % (i, archive))

    def played(seconds):
        p = _Player(sdat, raw, base, {"bank": bank, "volume": vol}, rate)
        p.tracks, p.middle = [_Track(0, base + off)], True
        return p.run(int(seconds * UPDATE_HZ)) + (p.notes,)
    pcm, ended, notes = played(EFFECT_LOOP)
    if not ended:                                # (longer than that, or without an end?)
        longer, ended, notes = played(EFFECT_LONGEST)
        pcm = longer if ended else pcm
    _need(notes and len(pcm) and abs(pcm).max() >= 1, "sequence %d of %s plays no note" % (i, archive))
    out = pcm.sum(axis=1)
    if not ended:
        k = min(len(out), int(EFFECT_FADE * rate))
        out[len(out) - k:] *= [1 - j / k for j in range(k)]
    return out, ended
