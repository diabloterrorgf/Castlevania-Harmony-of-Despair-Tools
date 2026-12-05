"""GBA "m4a" sound engine (MusicPlayer2000 / MP2K, the "Sappy" driver) in pure Python: song table, songs, voices, renderer.

Renders a song of a GBA game that uses Nintendo's m4a driver (Castlevania: Circle of the Moon for Nathan's DSS card
sounds) from the player's own ROM to 44.1 kHz stereo PCM16. It replaces the agbplay run CVHDmods' Nathan tools make
(`agbplay-cli <rom> render <id> <wav> master`): the Mod Loader never runs helper programs. Written from the engine's
public documentation and the data layout every m4a game shares, not from agbplay's source:
  - the m4a/MP2K data formats as the Sappy/mid2agb/GBAMusRiper community documents them: song table rows
    (header, player), song headers, the track command set (0x80..0xFF), voice groups (12-byte voices: DirectSound,
    square 1/2, wave, noise, keysplit 0x40 and rhythm 0x80 instruments), WaveData sample headers;
  - the engine's behaviour as the decompilation projects describe it (pokeemerald `m4a.c` / `m4a_1.s`, the same
    driver every licensed game links): the tempo accumulator, gate times, running status, the DirectSound envelope
    (attack add, decay/sustain/release multiply per frame, the pseudo-echo), the note-to-frequency tables, the CGB
    (PSG) channel volume/pan rule, its frame-stepped envelope and its frequency tables, the reverb of the PCM ring;
  - GBATEK for the hardware: sound mode bits, PSG duty patterns, wave RAM, the noise LFSR and its clock, sweep,
    length counters, the PSG/DMA mixing ratios.

How the song table is found (the standard m4a signature scan, as Sappy and GBAMusRiper do it):
  `m4aSongNumStart` is the same 30 bytes of Thumb code in every m4a game:
      push {lr}; lsl r0,r0,#16; ldr r2,=gMPlayTable; ldr r1,=gSongTable; lsr r0,r0,#13; add r0,r1; ldrh r3,[r0,#4];
      lsl r1,r3,#1; add r1,r3; lsl r1,#2; add r1,r2; ldr r2,[r1]; ldr r1,[r0]; mov r0,r2; bl MPlayStart
  (bytes 00 B5 00 04 07 4A 08 49 40 0B 40 18 83 88 59 00 C9 18 89 00 89 18 0A 68 01 68 10 1C). The two `ldr rX,[pc,#n]`
  are decoded (literal = (address + 4) & ~3 + n*4) to read the gMPlayTable and gSongTable pointers; a candidate counts
  only when both point into ROM, the player table holds valid rows and song 0 is a valid header. The engine's sound
  mode (`m4aSoundMode` argument: reverb, max DirectSound channels, master volume, mixing rate, DAC bits) is the literal
  word of `m4aSoundInit`, which sits just before `m4aSongNumStart`: the 32-bit word in the 256 bytes before the
  signature, nearest to it, whose fields are all in range (DAC 8..11, rate 1..12, channels 1..12, top byte 0). If none
  is found the defaults below are used and the report says so.
  Konami's Castlevania Advance Collection (Steam) replaces m4aSongNumStart and the code around it in its ROMs (it plays
  the music on the PC) but keeps the song table, the player table and every song where the cartridge has them: when the
  signature is missing, a ROM whose game code is in KNOWN_TABLES is tried at its cartridge's addresses, with the same
  checks (players, song headers) and the cartridge's song count required (docs/research/ROM_ART_RECIPES.md section 19).

Mixing (documented choices):
  - DirectSound channels are mixed at the engine's own rate (pcmSamplesPerVBlank per 59.7275 Hz frame: 10512 Hz for
    CotM) with the engine's linear interpolation between adjacent sample points (fixed-frequency voices step one
    sample per output sample, no interpolation), summed like the engine (sample * volume >> 8 per channel) but kept
    with 8 extra bits (16-bit result instead of the hardware's 8-bit buffer; `dac_8bit=True` truncates like the GBA
    and rounds the reverb like the engine); the reverb of the engine's PCM ring is applied. That stream is resampled
    to 44.1 kHz by linear interpolation.
  - PSG (CGB) channels run on the GBA at their own clocks, not at the engine rate; they are rendered directly at
    44.1 kHz from their step sequences (duty pattern, 32 wave nibbles, LFSR bits) with a box filter over each output
    sample (cheap anti-aliasing), DC removed (the GBA's output capacitor).
  - Levels: a DirectSound sample at full scale (s8 +-128 at volume 255) is +-32768 (the GBA mixes DMA sound at 100%
    as s8 * 4 into its 10-bit DAC, so 1 DAC unit = 64 here). One PSG volume step is 16 DAC units = 1024 (PSG_UNIT),
    mGBA's scale for the square/wave/noise channels at full NR50/SOUNDCNT_H volume (GBATEK's ratios read as 8 units a
    step, 6 dB quieter; mGBA's is what players hear in an emulator). Stereo: the engine's linear pan law
    (volMR = (pan+128)*x >> 8, volML = (127-pan)*x >> 8, both bytes); PSG channels are left, right or both, chosen by
    the engine's CgbPan rule.

Known differences from the GBA (and from agbplay, which mixes in float at the output rate; byte-exact output is not a
goal, acceptance is by ear plus length and loudness checks):
  - DirectSound channel stealing follows the engine's order of preference (free, then released with the lowest
    priority, then the lowest priority / later track) but not every tie-break of the assembly.
  - XCMD sub-commands other than xIECV/xIECL (0x08/0x09) and 0x00/0x03 (FINE, as the engine's ply_xxx) are skipped
    with their arguments and listed in the report, as is PORT (0xCC); MEMACC runs on a zeroed 256-byte memory (the
    game could have written it before starting the song).
  - The CGB envelope is the engine's frame-stepped model (CgbSound: a step every attack/decay/release frames, the
    sustain level re-applied every 8 frames, the extra pass every 15 frames that keeps up with the hardware's 64 Hz
    envelope clock; that 15-frame phase starts with the song here, on the GBA it depends on how long the game has
    run). The attack/decay/release nibbles are taken & 7 and sustain & 15 (the hardware's own envelope, which the
    engine also programs, is not run). The wave channel volume uses the engine's table (0/25/50/75/100 %).
  - CGB length counters and square-1 sweep run on the GBA clocks (256 Hz / 128 Hz) at output-sample resolution. An
    expired length (or a sweep overflow) silences the hardware channel while the engine keeps it allocated until its
    envelope ends, as on the GBA; the hardware's length reload when the engine re-triggers a square/noise channel on
    a later volume write is not modelled (the channel stays silent until its next note).
  - The PSG level against DirectSound (PSG_UNIT) is mGBA's; GBATEK's ratios and agbplay are quieter, so a PSG-heavy
    sound may need PSG_UNIT tuned by ear (DirectSound levels follow the engine exactly).
  - The LFO, pitch bend and volume changes take effect at the next frame, as on the GBA; key-off happens at tick
    resolution. Song-level volume fades (MPlay fade) do not exist here (no game code runs).
  - The DirectSound mix and the reverb are clamped to +-32768 (the 8-bit range with 8 extra bits); the engine adds
    into its s8 PCM buffer and wraps there (an overloaded mix crackles on the GBA, it saturates here).

Matching the engine (pokeemerald m4a.c / m4a_1.s) where it is easy to miss: EOT releases the newest matching note of
the track (channels are linked at the head of the track's list); PATT nests 3 levels deep and a 4th PATT ends the
track (FINE), as ply_patt does; EOT skips a channel with neither its start bit nor an envelope phase (the engine's
flags & 0x83 test: a CGB note in the sustain-0 pseudo-echo) and releases an older note on that key instead; a new
note takes the track's pending volume/pitch update for itself and clears it (flags &= 0xF0), so a VOL/PAN/BEND/TUNE
made earlier in the same frame does not reach the track's older, still sounding notes (the update is applied once
per frame, after all of the frame's ticks, to enabled tracks only, as MPlayMain does: a change just before FINE does
not reach the released notes); of two equally good stopped DirectSound channels the later one is reused; the LFO
advances on every tick its speed and depth are set, notes playing or not;
the played key is key + keyM clamped at 0 when negative and wrapped as a byte above 255 (the frequency lookups then
clamp it high); the PAN, BEND and TUNE arguments are stored as the signed byte (arg - 64); volMR/volML are bytes and
modM is a signed byte, so they wrap like the engine's stores; the global reverb is m4aSoundMode's low 7 bits whenever
its low byte is nonzero; a sample loops when either bit of 0xC000 is set in its status; CGB sustain 0 ends the decay
in the pseudo-echo (or switches the channel off); the reverb reads the frames P and P-1 back (P = reverb_frames), a
frame the ring does not hold yet counting as zeros, so frame 0 echoes at frames P-1 and P; the song ends only once
every frame the reverb ring still holds is silent.

Untrusted input (another ROM, a damaged dump): every pointer is checked against the ROM before it is read
(M4AError, a ValueError, with what was being read and where), a track that runs 4096 commands without waiting is an
error and so is a song that runs more than MAX_COMMANDS_PER_SONG commands in all, compressed DirectSound voices (type
bit 0x20) are skipped with a warning, a sample header of another type than 0 (compressed/unknown) is refused, an
`engine` that does not fit this ROM is an M4AError, and renders are capped at `max_seconds` (at most MAX_SECONDS).
Samples are read in place from the ROM (memoryviews, never copied), and the long buffers are typed arrays (engine-rate
int32 DirectSound, float32 PSG at 44.1 kHz, the PCM16 result and its bytes), so memory stays proportional to the
render length: about 50 MB per minute of render at CotM's 10512 Hz, about 65 MB at the highest engine rate (42048 Hz);
the 5-minute cap is about 250-320 MB.

  find_engine(rom, start=0)           the song table, player table and sound mode (EngineInfo)
  list_songs(rom)                     every valid song row: tracks, priority, reverb, voice group, player
  render_song(rom, id, max_seconds)   -> (pcm16 stereo little-endian bytes at 44.1 kHz, report dict)
  wav_bytes(pcm)                      a WAV file for listening
"""
import operator
import struct
import io
import math
import time
import wave
from array import array

OUT_RATE = 44100
ROM_BASE = 0x08000000
ROM_MAX = 0x02000000                  # 32 MiB: 0x08000000..0x09FFFFFF
VBLANK_RATE_X10000 = 597275           # 59.7275 Hz (16.78 MHz / 280896)
MAX_SECONDS = 300.0
MAX_TRACKS = 16
MAX_SONGS = 4096
MAX_PLAYERS = 32
MAX_COMMANDS_PER_TICK = 4096
MAX_COMMANDS_PER_SONG = 1000000       # a busy 5-minute BGM runs well under 100000
PCM_DMA_BUF_SIZE = 1584               # the engine's PCM ring per side; the reverb delay is BUF // samples-per-frame frames
PSG_UNIT = 1024                       # one PSG volume step (16 DAC units, mGBA's scale), peak to peak, in the s16 scale

# m4aSongNumStart, up to (not including) the BL to MPlayStart.
SONGNUMSTART_SIG = bytes.fromhex("00B50004074A0849400B401883885900C91889008918" "0A680168101C")
# The engine's rate table: pcmSamplesPerVBlank for sound-mode frequency index 1..12 (5734 .. 42048 Hz).
SAMPLES_PER_VBLANK = (None, 96, 132, 176, 224, 264, 304, 352, 448, 528, 608, 672, 704)
# gClockTable: waits 0x80..0xB0 and note lengths 0xCF..0xFF (0xCF = TIE: no gate).
CLOCK_TABLE = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24,
               28, 30, 32, 36, 40, 42, 44, 48, 52, 54, 56, 60, 64, 66, 68, 72, 76, 78, 80, 84, 88, 90, 92, 96)
# gFreqTable: 2^31 * 2^(n/12); a key's value is FREQ_TABLE[key % 12] >> (14 - key // 12); key 60 -> 2^31 >> 9.
FREQ_TABLE = tuple(int(round((1 << 31) * 2.0 ** (n / 12.0))) for n in range(12))
# gCgbFreqTable: x - 2048 of the GB frequency register for MIDI keys 36..47 (= -round(131072 / f(key))).
CGB_FREQ_TABLE = (-2004, -1891, -1785, -1685, -1591, -1501, -1417, -1337, -1262, -1192, -1125, -1062)
# gNoiseTable: NR43 values for keys 21..80 (shift 13..1 with ratio 7..4, then shift 0 with ratio 7..0).
NOISE_TABLE = tuple([(s << 4) | r for s in range(13, 0, -1) for r in (7, 6, 5, 4)] + [r for r in range(7, -1, -1)])
# gCgb3Vol: the wave channel's output level for a CGB envelope volume 0..15 (fraction of full scale).
WAVE_VOLUME = (0.0, 0.0, 0.25, 0.25, 0.25, 0.25, 0.5, 0.5, 0.5, 0.5, 0.75, 0.75, 0.75, 0.75, 1.0, 1.0)
DUTY_PATTERNS = ((0, 0, 0, 0, 0, 0, 0, 1), (1, 0, 0, 0, 0, 0, 0, 1), (1, 0, 0, 0, 0, 1, 1, 1), (0, 1, 1, 1, 1, 1, 1, 0))

DEFAULT_MODE = 0x0094F800                    # 13379 Hz, 8 channels, master 15, DAC 8 bits, no reverb (fallback only)
# The Advance Collection's ROMs (no m4aSongNumStart): game code -> the cartridge's (song table, player table, sound
# mode, song count), as find_engine reads them from the cartridge dumps (the collection's copies render the same).
KNOWN_TABLES = {
    "AAME": (0x8106E38, 0x8106DCC, 0x0083FC00, 455), "AAMP": (0x8106E38, 0x8106DCC, 0x0083FC00, 455),
    "ACHE": (0x81A6B5C, 0x81A6B2C, 0x0084E500, 413), "ACHP": (0x81A6B5C, 0x81A6B2C, 0x0084E500, 413),
    "ACHJ": (0x819E1DC, 0x819E1AC, 0x0084E500, 413),
    "A2CE": (0x827CD38, 0x827CCD8, 0x0093F800, 495), "A2CP": (0x827CD4C, 0x827CCEC, 0x0093F800, 495),
    "A2CJ": (0x8248C9C, 0x8248C3C, 0x0093F800, 495),
}

ATTACK, DECAY, SUSTAIN, RELEASE = 3, 2, 1, 0

COMMAND_NAMES = {0xB1: "FINE", 0xB2: "GOTO", 0xB3: "PATT", 0xB4: "PEND", 0xB5: "REPT", 0xB9: "MEMACC", 0xBA: "PRIO",
                 0xBB: "TEMPO", 0xBC: "KEYSH", 0xBD: "VOICE", 0xBE: "VOL", 0xBF: "PAN", 0xC0: "BEND", 0xC1: "BENDR",
                 0xC2: "LFOS", 0xC3: "LFODL", 0xC4: "MOD", 0xC5: "MODT", 0xC8: "TUNE", 0xCC: "PORT", 0xCD: "XCMD",
                 0xCE: "EOT", 0xCF: "TIE"}
# XCMD sub-command argument sizes (the MPlayExtender set); 8 = xIECV and 9 = xIECL are played, 0x00 and 0x03 are the
# engine's ply_xxx (FINE: no arguments read), the rest skipped.
XCMD_ARGS = {0x00: 0, 0x01: 4, 0x02: 1, 0x03: 1, 0x04: 1, 0x05: 1, 0x06: 1, 0x07: 1, 0x08: 1, 0x09: 1, 0x0A: 1,
             0x0B: 1, 0x0C: 2, 0x0D: 4}


class M4AError(ValueError):
    """Bad m4a data, a pointer outside the ROM, or a ROM without the m4a engine."""


def _int(x, what):
    if isinstance(x, float):
        if x.is_integer():
            return int(x)
        raise M4AError("%s must be a whole number (got %r)" % (what, x))
    try:
        return operator.index(x)
    except TypeError:
        raise M4AError("%s must be an integer (got %s)" % (what, type(x).__name__)) from None


def _rom(rom):
    if isinstance(rom, (bytes, bytearray, memoryview)):
        return bytes(rom)
    raise M4AError("the ROM must be bytes (got %s)" % type(rom).__name__)


def _off(rom, ptr, size, what):
    """The ROM offset of GBA address ptr, with size bytes readable; M4AError otherwise."""
    off = ptr - ROM_BASE
    if not (0 <= off < ROM_MAX) or off + size > len(rom) or size < 0:
        raise M4AError("%s pointer 0x%08X is outside the ROM (0x%08X..0x%08X)"
                       % (what, ptr, ROM_BASE, ROM_BASE + len(rom)))
    return off


def _in_rom(rom, ptr, size=1):
    off = ptr - ROM_BASE
    return 0 <= off and off + size <= len(rom) and off < ROM_MAX


def _s8(v):
    v &= 0xFF
    return v - 256 if v >= 128 else v


def _play_key(key, key_m):
    """The key the engine looks up: key + keyM, below 0 clamped to 0 (adds / bpl / movs #0, at the note start and in
    the per-frame pitch update), above 255 wrapped as the byte it is passed as."""
    k = key + key_m
    return 0 if k < 0 else k & 0xFF


# ------------------------------------------------------------------------------------------------ engine discovery

class EngineInfo:
    """Where the m4a tables are and how the engine is set up (sound mode)."""

    def __init__(self, signature_offset, song_table, player_table, players, songs, mode, mode_found):
        self.signature_offset = signature_offset
        self.song_table = song_table
        self.player_table = player_table
        self.players = players            # list of (info ptr, track ptr, max tracks)
        self.songs = songs                # number of valid song rows
        self.mode = mode
        self.mode_found = mode_found
        self.reverb = mode & 0x7F            # m4aSoundMode: reverb = low 7 bits whenever the low byte is nonzero
        self.max_channels = (mode >> 8) & 0xF
        self.master_volume = (mode >> 12) & 0xF
        self.freq_index = (mode >> 16) & 0xF
        self.dac_bits = 17 - ((mode >> 20) & 0xF)
        self.samples_per_frame = SAMPLES_PER_VBLANK[self.freq_index]
        self.engine_rate = (VBLANK_RATE_X10000 * self.samples_per_frame + 5000) // 10000
        self.div_freq = ((1 << 24) // self.engine_rate + 1) >> 1
        self.reverb_frames = max(1, PCM_DMA_BUF_SIZE // self.samples_per_frame)

    def as_dict(self):
        return {"signature_offset": self.signature_offset, "song_table": "0x%08X" % self.song_table,
                "player_table": "0x%08X" % self.player_table, "players": len(self.players), "songs": self.songs,
                "sound_mode": "0x%08X" % self.mode, "sound_mode_found": self.mode_found, "reverb": self.reverb,
                "max_channels": self.max_channels, "master_volume": self.master_volume,
                "engine_rate": self.engine_rate, "samples_per_frame": self.samples_per_frame,
                "dac_bits": self.dac_bits}


def _mode_ok(w):
    return (w >> 24) == 0 and 8 <= ((w >> 20) & 0xF) <= 11 and 1 <= ((w >> 16) & 0xF) <= 12 \
        and 1 <= ((w >> 8) & 0xF) <= 12


def _ram_ptr(p):
    return 0x02000000 <= p < 0x02040000 or 0x03000000 <= p < 0x03008000


def _read_players(rom, table):
    players = []
    for i in range(MAX_PLAYERS):
        ptr = table + 12 * i
        if not _in_rom(rom, ptr, 12):
            break
        info, tracks, maxtracks = struct.unpack_from("<IIB", rom, ptr - ROM_BASE)
        if not (_ram_ptr(info) and _ram_ptr(tracks) and 1 <= maxtracks <= MAX_TRACKS):
            break
        players.append((info, tracks, maxtracks))
    return players


def _header_ok(rom, header, players):
    if not _in_rom(rom, header, 8):
        return False
    n, _blocks, _prio, _rev, group = struct.unpack_from("<BBBBI", rom, header - ROM_BASE)
    if n > MAX_TRACKS or not _in_rom(rom, header, 8 + 4 * n):
        return False
    if n == 0:
        return True
    if not _in_rom(rom, group, 12):
        return False
    return all(_in_rom(rom, p) for p in struct.unpack_from("<%dI" % n, rom, header - ROM_BASE + 8))


def _song_row(rom, table, i):
    ptr = table + 8 * i
    if not _in_rom(rom, ptr, 8):
        return None
    return struct.unpack_from("<IHH", rom, ptr - ROM_BASE)


def _known_engine(rom):
    """The cartridge's tables for a ROM whose m4aSongNumStart was replaced (KNOWN_TABLES), or None."""
    if len(rom) < 0xB0:
        return None
    known = KNOWN_TABLES.get(rom[0xAC:0xB0].decode("latin-1"))
    if known is None:
        return None
    songs_ptr, players_ptr, mode, count = known
    if not (_in_rom(rom, players_ptr, 12) and _in_rom(rom, songs_ptr, 8 * count)):
        return None
    players = _read_players(rom, players_ptr)
    if not players:
        return None
    for i in range(count):
        row = _song_row(rom, songs_ptr, i)
        if row is None or row[1] >= len(players) or not _header_ok(rom, row[0], players):
            return None
    row = _song_row(rom, songs_ptr, count)   # (the row after the last is not a song, as on the cartridge)
    if row is not None and row[1] < len(players) and _header_ok(rom, row[0], players):
        return None
    return EngineInfo(None, songs_ptr, players_ptr, players, count, mode, True)


def find_engine(rom, start=0):
    """Find m4aSongNumStart by its signature, read its two literal pointers and the sound mode (see the module text);
    a ROM without it whose game code is in KNOWN_TABLES: its cartridge's tables, checked (signature_offset None).
    start: the ROM offset the search begins at (the Castlevania Double Pack holds two games, each with its engine)."""
    rom = _rom(rom)
    while True:
        sig = rom.find(SONGNUMSTART_SIG, start)
        if sig < 0:
            known = _known_engine(rom)
            if known is not None:
                return known
            raise M4AError("the m4a song table signature (m4aSongNumStart) is not in this ROM: not an m4a/MP2K game, "
                           "or a non-standard sound engine")
        start = sig + 1
        if sig & 1:
            continue
        lits = []
        for at in (sig + 4, sig + 6):
            ins = rom[at] | (rom[at + 1] << 8)
            lit = ((at + 4) & ~3) + (ins & 0xFF) * 4
            if lit + 4 > len(rom):
                lits = None
                break
            lits.append(struct.unpack_from("<I", rom, lit)[0])
        if not lits:
            continue
        players_ptr, songs_ptr = lits
        if not (_in_rom(rom, players_ptr, 12) and _in_rom(rom, songs_ptr, 8)):
            continue
        players = _read_players(rom, players_ptr)
        if not players:
            continue
        count = 0
        while count < MAX_SONGS:
            row = _song_row(rom, songs_ptr, count)
            if row is None or row[1] >= len(players) or not _header_ok(rom, row[0], players):
                break
            count += 1
        if count == 0:
            continue
        mode, found = DEFAULT_MODE, False
        for at in range((sig - 4) & ~3, max(0, sig - 0x100) - 1, -4):
            w = struct.unpack_from("<I", rom, at)[0]
            if _mode_ok(w):
                mode, found = w, True
                break
        return EngineInfo(sig, songs_ptr, players_ptr, players, count, mode, found)


def _engine(rom, engine):
    """engine as given (checked against this ROM) or found; M4AError when it is not an EngineInfo of this ROM."""
    if engine is None:
        return find_engine(rom)
    if not isinstance(engine, EngineInfo):
        raise M4AError("engine must be an EngineInfo from find_engine (got %s)" % type(engine).__name__)
    if not (_in_rom(rom, engine.song_table, 8 * max(1, engine.songs)) and _in_rom(rom, engine.player_table, 12)):
        raise M4AError("engine (song table 0x%08X, %d songs) does not fit this ROM: found in another ROM?"
                       % (engine.song_table, engine.songs))
    return engine


def _row(rom, engine, song_id):
    row = _song_row(rom, engine.song_table, song_id)
    if row is None:
        raise M4AError("song %d: its song table row is outside the ROM" % song_id)
    return row[0], row[1]


def list_songs(rom, engine=None):
    """Every valid song row: id, header, tracks, priority, reverb, voice group, player."""
    rom = _rom(rom)
    engine = _engine(rom, engine)
    out = []
    for i in range(engine.songs):
        header, player = _row(rom, engine, i)
        n, blocks, prio, rev, group = struct.unpack_from("<BBBBI", rom, _off(rom, header, 8, "song %d header" % i))
        out.append({"id": i, "header": "0x%08X" % header, "tracks": n, "priority": prio,
                    "reverb": (rev & 0x7F) if rev & 0x80 else None, "voice_group": "0x%08X" % group,
                    "player": player})
    return out


# ------------------------------------------------------------------------------------------------ pitch

def midi_key_to_freq(wav_freq, key, fine=0):
    """MidiKeyToFreq: the playback rate in Hz of a sample whose header rate is wav_freq (Hz * 1024 at key 60).

    key and fine are bytes as in the engine (u8 arguments): a negative key wraps to 256 + key, then clamps at 178."""
    key &= 0xFF
    fine &= 0xFF
    if key > 178:
        key, fine = 178, 255

    def val(k):
        return FREQ_TABLE[k % 12] >> (14 - k // 12)
    v1, v2 = val(key), val(key + 1)
    return (wav_freq * (v1 + (((v2 - v1) * (fine << 24)) >> 32))) >> 32


def cgb_freq(kind, key, fine=0):
    """MidiKeyToCgbFreq: the GB frequency register (square/wave, 0..2047) or NR43 (noise, kind 4); u8 key and fine."""
    key &= 0xFF
    fine &= 0xFF
    if kind == 4:
        k = 0 if key <= 20 else min(key - 21, 59)
        return NOISE_TABLE[k]
    if key <= 35:
        key, fine = 0, 0
    else:
        key -= 36
        if key > 130:
            key, fine = 130, 255

    def val(k):
        return CGB_FREQ_TABLE[k % 12] >> (k // 12)
    v1, v2 = val(key), val(key + 1)
    return v1 + ((fine * (v2 - v1)) >> 8) + 2048


# ------------------------------------------------------------------------------------------------ voices and samples

class Voice:
    __slots__ = ("addr", "type", "key", "length", "pan_sweep", "wav", "attack", "decay", "sustain", "release", "table")

    def __init__(self, rom, addr):
        o = _off(rom, addr, 12, "voice")
        (self.type, self.key, self.length, self.pan_sweep, self.wav, self.attack, self.decay, self.sustain,
         self.release) = struct.unpack_from("<BBBBIBBBB", rom, o)
        self.table = struct.unpack_from("<I", rom, o + 8)[0]
        self.addr = addr


class Sample:
    """A WaveData sample read in place: data is a signed-byte memoryview into the ROM (reversed for reverse voices),
    after the point that follows the last one (the loop start, or 0), for the interpolation of the last point."""
    __slots__ = ("addr", "freq", "loop", "loop_start", "size", "data", "after")

    def __init__(self, rom, addr, reverse=False, srom=None):
        o = _off(rom, addr, 16, "sample")
        typ, status, self.freq, self.loop_start, self.size = struct.unpack_from("<HHIII", rom, o)
        self.addr = addr
        if typ != 0:
            raise M4AError("sample at 0x%08X has type %d (compressed samples are not supported)" % (addr, typ))
        self.loop = bool(status & 0xC000) and not reverse
        if o + 16 + self.size > len(rom):
            raise M4AError("sample at 0x%08X: %d bytes of data run past the end of the ROM" % (addr, self.size))
        if self.loop and self.loop_start >= self.size:
            raise M4AError("sample at 0x%08X: loop start %d is not inside its %d bytes"
                           % (addr, self.loop_start, self.size))
        if srom is None:
            srom = memoryview(rom).cast("b")
        a, b = o + 16, o + 16 + self.size
        self.data = srom[b - 1:a - 1:-1] if reverse else srom[a:b]
        self.after = self.data[self.loop_start] if self.loop else 0


# ------------------------------------------------------------------------------------------------ channels

class _Chan:
    def __init__(self):
        self.on = False

    def setup(self, track, tidx, tone, key, prio, rhythm_pan, gate):
        self.on = True
        self.start = True
        self.stopped = False
        self.echo = False
        self.phase = ATTACK
        self.env = 0
        self.track = track
        self.tidx = tidx
        self.tone = tone
        self.key = key
        self.midi_key = track.key
        self.vel = track.vel
        self.prio = prio
        self.rhythm_pan = rhythm_pan
        self.gate = gate
        self.echo_vol = track.echo_vol
        self.echo_len = track.echo_len
        self.vol_l = self.vol_r = 0

    def release(self):
        if self.on:
            self.stopped = True

    def set_volume(self, tr):
        rp = self.rhythm_pan
        self.vol_r = min(255, ((rp + 128) * self.vel * tr.vol_mr) >> 14)
        self.vol_l = min(255, ((127 - rp) * self.vel * tr.vol_ml) >> 14)


class _DsChan(_Chan):
    def setup_ds(self, sample, fixed, engine):
        self.sample = sample
        self.fixed = fixed
        self.pos = 0
        self.step = 1 << 23
        self.engine = engine
        self.env_l = self.env_r = 0

    def set_pitch(self, tr):
        if self.fixed:
            self.step = 1 << 23
        else:
            self.step = midi_key_to_freq(self.sample.freq, _play_key(self.key, tr.key_m), tr.pit_m) \
                * self.engine.div_freq


class _CgbChan(_Chan):
    def __init__(self, kind):
        _Chan.__init__(self)
        self.kind = kind
        self.x = 0
        self.nr43 = 0
        self.t = 0.0
        self.out_l = self.out_r = False
        self.goal = 0
        self.sus_goal = 0
        self.counter = 0
        self.len_left = None
        self.sweep_left = None
        self.muted = False

    def mod_vol(self):
        """CgbModVol + CgbPan: the envelope goal, sustain goal and output sides from the current channel volumes (the
        engine calls it at the note start and on each envelope step, not when the track volume changes)."""
        r, l = self.vol_r, self.vol_l
        self.out_l = self.out_r = True
        if r >= l:
            if r // 2 >= l:
                self.out_l = False
        elif l // 2 >= r:
            self.out_r = False
        self.goal = min(15, (r + l) >> 4)
        self.sus_goal = (self.goal * (self.tone.sustain & 15) + 15) >> 4

    def set_pitch(self, tr):
        v = cgb_freq(self.kind, _play_key(self.key, tr.key_m), tr.pit_m)
        if self.kind == 4:
            self.nr43 = v
        else:
            self.x = max(0, min(2047, v))


class _Seq:
    """A periodic step sequence (duty pattern, wave nibbles, LFSR bits) with box-filtered reads."""

    def __init__(self, values):
        self.values = values
        self.n = len(values)
        pre = [0]
        for v in values:
            pre.append(pre[-1] + v)
        self.pre = pre
        self.total = pre[-1]
        self.mean = self.total / self.n

    def integral(self, t):
        q = math.floor(t / self.n)
        r = t - q * self.n
        i = int(r)
        if i >= self.n:
            i = self.n - 1
        return q * self.total + self.pre[i] + (r - i) * self.values[i]


def _lfsr(width7):
    reg, bits = 0x7FFF, []
    for _ in range(127 if width7 else 32767):
        bits.append(1 - (reg & 1))
        x = (reg ^ (reg >> 1)) & 1
        reg = (reg >> 1) | (x << 14)
        if width7:
            reg = (reg & ~0x40) | (x << 6)
    return _Seq(bits)


_NOISE_SEQ = {}


def _noise_seq(width7):
    if width7 not in _NOISE_SEQ:
        _NOISE_SEQ[width7] = _lfsr(width7)
    return _NOISE_SEQ[width7]


_DUTY_SEQ = tuple(_Seq(p) for p in DUTY_PATTERNS)


# ------------------------------------------------------------------------------------------------ tracks

class _Track:
    def __init__(self, index, ptr):
        self.index = index
        self.ptr = ptr
        self.enabled = True
        self.wait = 0
        self.running = 0
        self.key = 0
        self.vel = 0
        self.gate = 0
        self.prio = 0
        self.vol = 0
        self.vol_x = 64
        self.pan = 0
        self.pan_x = 0
        self.bend = 0
        self.bend_range = 2
        self.tune = 0
        self.key_shift = 0
        self.key_shift_x = 0
        self.pit_x = 0
        self.lfo_speed = 22
        self.lfo_speed_c = 0
        self.lfo_delay = 0
        self.lfo_delay_c = 0
        self.mod = 0
        self.mod_m = 0
        self.mod_t = 0
        self.echo_vol = 0
        self.echo_len = 0
        self.tone = None
        self.patterns = []
        self.rep_n = 0
        self.chans = []
        self.flag_vol = True
        self.flag_pit = True
        self.vol_mr = self.vol_ml = 0
        self.key_m = 0
        self.pit_m = 0

    def update_vol_pit(self):
        self.calc_vol_pit()
        for ch in self.chans:
            if self.flag_vol:
                ch.set_volume(self)
            if self.flag_pit:
                ch.set_pitch(self)
        self.flag_vol = self.flag_pit = False

    def calc_vol_pit(self):
        """TrkVolPitSet: volMR/volML and keyM/pitM from the pending changes (the flags stay set)."""
        if self.flag_vol:
            x = (self.vol * self.vol_x) >> 5
            if self.mod_t == 1:
                x = (x * (self.mod_m + 128)) >> 7
            y = 2 * self.pan + self.pan_x
            if self.mod_t == 2:
                y += self.mod_m
            y = max(-128, min(127, y))
            self.vol_mr = (((y + 128) * x) >> 8) & 0xFF            # u8 stores, as the engine
            self.vol_ml = (((127 - y) * x) >> 8) & 0xFF
        if self.flag_pit:
            x = (self.tune + self.bend * self.bend_range) * 4 + (self.key_shift << 8) + (self.key_shift_x << 8) \
                + self.pit_x
            if self.mod_t == 0:
                x += 16 * self.mod_m
            self.key_m = _s8(x >> 8)                               # s8 keyM, u8 pitM
            self.pit_m = x & 0xFF

    def clear_mod(self):
        self.lfo_speed_c = 0
        self.mod_m = 0
        if self.mod_t == 0:
            self.flag_pit = True
        else:
            self.flag_vol = True


# ------------------------------------------------------------------------------------------------ the player

class _Player:
    def __init__(self, rom, engine, header, song_id, trace, dac_8bit):
        self.rom = rom
        self.engine = engine
        self.song_id = song_id
        self.trace = [] if trace else None
        self.dac_8bit = dac_8bit
        self.warnings = []
        o = _off(rom, header, 8, "song header")
        n, _blocks, self.priority, rev, self.group = struct.unpack_from("<BBBBI", rom, o)
        if n > MAX_TRACKS:
            raise M4AError("song %d: header at 0x%08X names %d tracks (at most %d)" % (song_id, header, n, MAX_TRACKS))
        _off(rom, header, 8 + 4 * n, "song header track list")
        ptrs = struct.unpack_from("<%dI" % n, rom, o + 8)
        self.reverb = (rev & 0x7F) if rev & 0x80 else engine.reverb
        self.header = header
        self.tracks = []
        for i, p in enumerate(ptrs):
            _off(rom, p, 1, "song %d track %d" % (song_id, i))
            self.tracks.append(_Track(i, p))
        self.tempo_d = 150
        self.tempo_i = 150
        self.tempo_c = 0
        self.ds = [_DsChan() for _ in range(max(1, engine.max_channels))]
        self.cgb = [_CgbChan(k) for k in (1, 2, 3, 4)]
        self.memacc = bytearray(256)
        self.srom = memoryview(rom).cast("b")
        self.samples = {}
        self.voices_used = {}
        self.notes = 0
        self.loops = 0
        self.frame = 0
        self.commands = 0
        self.c15 = 14                        # CgbSound's 15-frame counter (MPlayExtender starts it at 14)
        self.marks = None                    # (loop marks, render_song's loop_tail: hodlib/rommusic.py)
        self.stop_at = None

    # --- helpers
    def warn(self, text):
        if text not in self.warnings:
            self.warnings.append(text)

    def event(self, *ev):
        if self.trace is not None:
            self.trace.append((self.frame,) + ev)

    def byte(self, tr):
        o = _off(self.rom, tr.ptr, 1, "song %d track %d command" % (self.song_id, tr.index))
        tr.ptr += 1
        return self.rom[o]

    def peek(self, tr):
        return self.rom[_off(self.rom, tr.ptr, 1, "song %d track %d command" % (self.song_id, tr.index))]

    def word(self, tr):
        o = _off(self.rom, tr.ptr, 4, "song %d track %d pointer" % (self.song_id, tr.index))
        tr.ptr += 4
        return struct.unpack_from("<I", self.rom, o)[0]

    def mark_goto(self, tr, target):
        """A GOTO's loop mark: (frame of the GOTO, track, frame the track first ran its target); once every track
        has looped or ended, the run stops loop_tail frames later."""
        m = self.marks
        m["gotos"].append((self.frame, tr.index, m["first"][tr.index].get(target)))
        looped = {t for _f, t, _s in m["gotos"]}
        if self.stop_at is None and all(t.index in looped or not t.enabled for t in self.tracks):
            self.stop_at = self.frame + m["tail"]

    def jump(self, tr, target, what):
        _off(self.rom, target, 1, "song %d track %d %s target" % (self.song_id, tr.index, what))
        tr.ptr = target

    def sample(self, ptr, reverse):
        k = (ptr, reverse)
        if k not in self.samples:
            self.samples[k] = Sample(self.rom, ptr, reverse, self.srom)
        return self.samples[k]

    # --- sequencer
    def seq_frame(self):
        self.tempo_c += self.tempo_i
        while self.tempo_c >= 150:
            self.tempo_c -= 150
            self.tick()
        # MPlayMain: TrkVolPitSet once per frame, after all of the frame's ticks, for enabled tracks only (a note
        # started by a later tick of the frame has already taken the pending change and cleared the flags; a track
        # ended by FINE leaves its released channels alone).
        for tr in self.tracks:
            if tr.enabled and (tr.flag_vol or tr.flag_pit):
                tr.update_vol_pit()

    def tick(self):
        for tr in self.tracks:
            if not tr.enabled:
                continue
            for ch in list(tr.chans):
                if ch.gate > 0:
                    ch.gate -= 1
                    if ch.gate == 0:
                        ch.release()
                        self.event("off", tr.index, ch.midi_key)
            count = 0
            while tr.enabled and tr.wait == 0:
                count += 1
                if count > MAX_COMMANDS_PER_TICK:
                    raise M4AError("song %d track %d runs %d commands without waiting (an endless loop near 0x%08X)"
                                   % (self.song_id, tr.index, MAX_COMMANDS_PER_TICK, tr.ptr))
                self.command(tr)
            self.commands += count
            if self.commands > MAX_COMMANDS_PER_SONG:
                raise M4AError("song %d runs more than %d commands (a crafted or endless song)"
                               % (self.song_id, MAX_COMMANDS_PER_SONG))
            if tr.enabled:
                tr.wait -= 1
                if tr.lfo_speed and tr.mod:
                    if tr.lfo_delay_c:
                        tr.lfo_delay_c -= 1
                    else:
                        tr.lfo_speed_c = (tr.lfo_speed_c + tr.lfo_speed) & 0xFF
                        c = tr.lfo_speed_c
                        r = _s8(c) if _s8(c - 64) < 0 else 0x80 - c
                        r = _s8((tr.mod * r) >> 6)                 # modM is an s8 store
                        if r != tr.mod_m:
                            tr.mod_m = r
                            if tr.mod_t == 0:
                                tr.flag_pit = True
                            else:
                                tr.flag_vol = True

    def command(self, tr):
        if self.marks is not None:           # (the frame each command address of the track first ran)
            self.marks["first"][tr.index].setdefault(tr.ptr, self.frame)
        b = self.peek(tr)
        if b < 0x80:
            cmd = tr.running
            if cmd < 0xBD:
                raise M4AError("song %d track %d: data byte 0x%02X at 0x%08X with no running command"
                               % (self.song_id, tr.index, b, tr.ptr))
        else:
            tr.ptr += 1
            cmd = b
            if cmd >= 0xBD:
                tr.running = cmd
        if cmd >= 0xCF:
            self.note(tr, cmd)
        elif cmd <= 0xB0:
            tr.wait = CLOCK_TABLE[cmd - 0x80]
        elif cmd == 0xB1:
            self.fine(tr)
        elif cmd == 0xB2:
            target = self.word(tr)
            self.loops += 1
            self.event("goto", tr.index, target)
            if self.marks is not None:
                self.mark_goto(tr, target)
            self.jump(tr, target, "GOTO")
        elif cmd == 0xB3:
            target = self.word(tr)
            if len(tr.patterns) < 3:
                tr.patterns.append(tr.ptr)
                self.jump(tr, target, "PATT")
            else:                                # ply_patt: a 4th level is FINE
                self.warn("PATT nested deeper than 3 levels ends the track (as the engine)")
                self.fine(tr)
        elif cmd == 0xB4:
            if tr.patterns:
                tr.ptr = tr.patterns.pop()
        elif cmd == 0xB5:
            count = self.byte(tr)
            target = self.word(tr)
            if count == 0:
                self.loops += 1
                self.jump(tr, target, "REPT")
            else:
                tr.rep_n += 1
                if tr.rep_n < count:
                    self.jump(tr, target, "REPT")
                else:
                    tr.rep_n = 0
        elif cmd == 0xB9:
            self.memacc_cmd(tr)
        elif cmd == 0xBA:
            tr.prio = self.byte(tr)
        elif cmd == 0xBB:
            self.tempo_d = self.byte(tr) * 2
            self.tempo_i = self.tempo_d
            self.event("tempo", tr.index, self.tempo_d)
        elif cmd == 0xBC:
            tr.key_shift = _s8(self.byte(tr))
            tr.flag_pit = True
        elif cmd == 0xBD:
            idx = self.byte(tr)
            tr.tone = Voice(self.rom, self.group + 12 * idx)
            self.voices_used.setdefault(idx, tr.tone.type)
        elif cmd == 0xBE:
            tr.vol = self.byte(tr)
            tr.flag_vol = True
        elif cmd == 0xBF:
            tr.pan = _s8(self.byte(tr) - 64)                     # PAN, BEND, TUNE: s8 stores of arg - 64
            tr.flag_vol = True
        elif cmd == 0xC0:
            tr.bend = _s8(self.byte(tr) - 64)
            tr.flag_pit = True
        elif cmd == 0xC1:
            tr.bend_range = self.byte(tr)
            tr.flag_pit = True
        elif cmd == 0xC2:
            tr.lfo_speed = self.byte(tr)
            if tr.lfo_speed == 0:
                tr.clear_mod()
        elif cmd == 0xC3:
            tr.lfo_delay = self.byte(tr)
        elif cmd == 0xC4:
            tr.mod = self.byte(tr)
            if tr.mod == 0:
                tr.clear_mod()
        elif cmd == 0xC5:
            v = self.byte(tr)
            if v != tr.mod_t:
                tr.mod_t = v
                tr.flag_vol = tr.flag_pit = True
        elif cmd == 0xC8:
            tr.tune = _s8(self.byte(tr) - 64)
            tr.flag_pit = True
        elif cmd == 0xCC:
            self.byte(tr)
            self.byte(tr)
            self.warn("PORT (0xCC) skipped")
        elif cmd == 0xCD:
            sub = self.byte(tr)
            if sub in (0x00, 0x03):
                self.warn("XCMD 0x%02X ends the track (FINE, as the engine)" % sub)
                self.fine(tr)
                return
            if sub not in XCMD_ARGS:
                raise M4AError("song %d track %d: unknown XCMD 0x%02X at 0x%08X" % (self.song_id, tr.index, sub,
                                                                                  tr.ptr - 1))
            if sub == 0x08:
                tr.echo_vol = self.byte(tr)
            elif sub == 0x09:
                tr.echo_len = self.byte(tr)
            else:
                for _ in range(XCMD_ARGS[sub]):
                    self.byte(tr)
                self.warn("XCMD 0x%02X skipped" % sub)
        elif cmd == 0xCE:
            key = tr.key
            if self.peek(tr) < 0x80:
                key = tr.key = self.byte(tr)
            # newest first: the engine links new channels at the list head; it takes a channel only when
            # flags & 0x83 (start bit or an envelope phase) and not stopped, so a CGB note in the sustain-0
            # pseudo-echo (phase 0, echo bit) is passed over for an older note on the key
            for ch in reversed(tr.chans):
                if not ch.stopped and ch.midi_key == key and (ch.start or ch.phase != RELEASE):
                    ch.release()
                    self.event("off", tr.index, key)
                    break
        else:
            self.warn("unused command 0x%02X ends the track (as FINE)" % cmd)
            self.fine(tr)

    def fine(self, tr):
        for ch in tr.chans:
            ch.release()
        tr.enabled = False
        self.event("fine", tr.index)

    def memacc_cmd(self, tr):
        op = self.byte(tr)
        addr = self.byte(tr)
        data = self.byte(tr)
        m = self.memacc
        if op <= 5:
            v = (data, m[addr] + data, m[addr] - data, m[data], m[addr] + m[data], m[addr] - m[data])[op]
            m[addr] = v & 0xFF
            return
        if op > 17:
            return
        a = m[addr]
        b = data if op <= 11 else m[data]
        cond = (a == b, a != b, a > b, a >= b, a <= b, a < b)[(op - 6) % 6]
        target = self.word(tr)
        if cond:
            self.jump(tr, target, "MEMACC")
        self.warn("MEMACC used (game memory starts zeroed)")

    def note(self, tr, cmd):
        tr.gate = CLOCK_TABLE[cmd - 0xCF]
        if self.peek(tr) < 0x80:
            tr.key = self.byte(tr)
            if self.peek(tr) < 0x80:
                tr.vel = self.byte(tr)
                if self.peek(tr) < 0x80:
                    tr.gate += self.byte(tr)
        tone = tr.tone
        if tone is None:
            self.warn("note before any VOICE skipped")
            return
        key = tr.key
        rhythm_pan = 0
        if tone.type & 0xC0:
            if tone.type & 0x40:
                idx = self.rom[_off(self.rom, tone.table + tr.key, 1, "keysplit table")]
            else:
                idx = tr.key
            sub = Voice(self.rom, tone.wav + 12 * idx)
            if sub.type & 0xC0:
                self.warn("nested keysplit/rhythm voice skipped")
                return
            if tone.type & 0x80:
                if sub.pan_sweep & 0x80:
                    rhythm_pan = _s8(sub.pan_sweep - 0xC0) * 2
                key = sub.key
            tone = sub
        prio = min(255, self.priority + tr.prio)
        kind = tone.type & 7
        if kind:
            if kind > 4:
                self.warn("voice type 0x%02X (CGB kind %d) skipped" % (tone.type, kind))
                return
            ch = self.cgb[kind - 1]
            if ch.on and not ch.stopped and (ch.prio > prio or (ch.prio == prio and ch.tidx < tr.index)):
                return
            self.detach(ch)
            ch.setup(tr, tr.index, tone, key, prio, rhythm_pan, tr.gate)
        else:
            if tone.type & 0x20:
                self.warn("compressed DirectSound voice (type 0x%02X) skipped" % tone.type)
                return
            ch = self.ds_alloc(prio, tr.index)
            if ch is None:
                return
            smp = self.sample(tone.wav, bool(tone.type & 0x10))
            self.detach(ch)
            ch.setup(tr, tr.index, tone, key, prio, rhythm_pan, tr.gate)
            ch.setup_ds(smp, bool(tone.type & 0x08), self.engine)
        tr.lfo_delay_c = tr.lfo_delay
        if tr.lfo_delay:
            tr.clear_mod()
        # The note routine runs TrkVolPitSet for its own channel and then clears the track's update flags
        # (flags &= 0xF0): a change pending from this frame does not reach the track's older channels.
        tr.calc_vol_pit()
        tr.chans.append(ch)
        ch.set_volume(tr)
        ch.set_pitch(tr)
        tr.flag_vol = tr.flag_pit = False
        self.notes += 1
        self.event("note", tr.index, tr.key, tr.vel, tr.gate, tone.type, key)

    def detach(self, ch):
        if ch.on and ch in ch.track.chans:
            ch.track.chans.remove(ch)
        ch.on = False

    def ds_alloc(self, prio, tidx):
        best, best_stopped, best_prio = None, False, prio
        for ch in self.ds:
            if not ch.on:
                return ch
            if ch.stopped:
                if not best_stopped or ch.prio < best.prio or (ch.prio == best.prio and ch.tidx >= best.tidx):
                    best, best_stopped = ch, True
                continue
            if best_stopped:
                continue
            if ch.prio < best_prio or (ch.prio == best_prio and ch.tidx >= (best.tidx if best else tidx)):
                best, best_prio = ch, ch.prio
        return best

    def off(self, ch):
        if ch.on and ch in ch.track.chans:
            ch.track.chans.remove(ch)
        ch.on = False

    # --- DirectSound: envelope per frame, then mix
    def ds_frame(self, left, right, base, n):
        mv1 = self.engine.master_volume + 1
        for ch in self.ds:
            if not ch.on:
                continue
            t = ch.tone
            if ch.start:
                ch.start = False
                if ch.stopped:
                    self.off(ch)
                    continue
                ch.phase = ATTACK
                ch.pos = 0
                ch.env = 0
                env = t.attack
                if env >= 0xFF:
                    env = 0xFF
                    ch.phase = DECAY
            else:
                env = ch.env
                if ch.echo:
                    ch.echo_len -= 1
                    if ch.echo_len <= 0:
                        self.off(ch)
                        continue
                elif ch.stopped:
                    env = (env * t.release) >> 8
                    if env <= ch.echo_vol:
                        if ch.echo_vol == 0:
                            self.off(ch)
                            continue
                        ch.echo = True
                        env = ch.echo_vol
                elif ch.phase == DECAY:
                    env = (env * t.decay) >> 8
                    if env <= t.sustain:
                        env = t.sustain
                        if env == 0:
                            if ch.echo_vol == 0:
                                self.off(ch)
                                continue
                            ch.echo = True
                            env = ch.echo_vol
                        ch.phase = SUSTAIN
                elif ch.phase == ATTACK:
                    env += t.attack
                    if env >= 0xFF:
                        env = 0xFF
                        ch.phase = DECAY
            ch.env = env
            mv = (mv1 * env) >> 4
            vr = (ch.vol_r * mv) >> 8
            vl = (ch.vol_l * mv) >> 8
            self.mix(ch, left, right, base, n, vl, vr)

    def mix(self, ch, left, right, base, n, vl, vr):
        smp = ch.sample
        data = smp.data
        size = smp.size
        last = size - 1
        after = smp.after
        loop = smp.loop
        ls = smp.loop_start
        pos = ch.pos
        step = ch.step
        fixed = ch.fixed
        span = (size - ls) << 23
        end = size << 23
        for i in range(base, base + n):
            if pos >= end:
                if not loop:
                    self.off(ch)
                    break
                pos = (ls << 23) + (pos - end) % span
            p = pos >> 23
            s0 = data[p]
            if fixed:
                s = s0 << 8
            else:
                s1 = data[p + 1] if p < last else after
                s = (s0 << 8) + (((s1 - s0) * (pos & 0x7FFFFF)) >> 15)
            left[i] += (s * vl) >> 8
            right[i] += (s * vr) >> 8
            pos += step
        ch.pos = pos

    # --- CGB: envelope per frame, rendered at the output rate
    def cgb_frame(self, outl, outr, j0, j1):
        if self.c15:
            self.c15 -= 1
        else:
            self.c15 = 14
        twice = self.c15 == 0                # every 15 frames the envelope runs a second pass (CgbSound's prevC15)
        for ch in self.cgb:
            if ch.on and self.cgb_env(ch, twice) and not ch.muted:
                self.cgb_render(ch, outl, outr, j0, j1)

    def cgb_start(self, ch):
        """The hardware side of a CGB note start: phase, length counter, sweep."""
        t = ch.tone
        ch.t = 0.0
        ch.muted = False
        ch.len_left = None
        if t.length:
            steps = (256 - t.length) if ch.kind == 3 else (64 - (t.length & 63))
            ch.len_left = steps * OUT_RATE // 256
        ch.sweep = t.pan_sweep if ch.kind == 1 and not (t.pan_sweep & 0x80) and (t.pan_sweep & 0x70) else 0
        ch.sweep_left = ((ch.sweep >> 4) & 7) * OUT_RATE // 128 if ch.sweep else None

    def cgb_env(self, ch, twice):
        """One frame of CgbSound's envelope for ch (its control flow, label for label). False once the channel is off."""
        t = ch.tone
        atk, dec, rel = t.attack & 7, t.decay & 7, t.release & 7
        if ch.start:
            ch.start = False
            if ch.stopped:
                self.off(ch)
                return False
            self.cgb_start(ch)
            ch.phase = ATTACK
            ch.mod_vol()
            ch.counter = atk
            if atk:
                ch.env = 0
                at = "step_complete"
            else:
                at = "decay_start"
        elif ch.echo:
            ch.echo_len = (ch.echo_len - 1) & 0xFF
            if _s8(ch.echo_len) <= 0:
                self.off(ch)
                return False
            return True
        elif ch.stopped and ch.phase != RELEASE:
            ch.phase = RELEASE
            ch.counter = rel
            at = "step_complete" if rel else "echo_start"
        else:
            at = "repeat"
        while True:
            if at == "repeat":
                at = "step_complete"
                if ch.counter == 0:
                    ch.mod_vol()
                    if ch.phase == RELEASE:
                        ch.env = (ch.env - 1) & 0xFF
                        if _s8(ch.env) <= 0:
                            at = "echo_start"
                        else:
                            ch.counter = rel
                    elif ch.phase == SUSTAIN:
                        at = "sustain"
                    elif ch.phase == DECAY:
                        ch.env = (ch.env - 1) & 0xFF
                        if _s8(ch.env) <= _s8(ch.sus_goal):
                            at = "sustain_start"
                        else:
                            ch.counter = dec
                    else:
                        ch.env = (ch.env + 1) & 0xFF
                        if ch.env >= ch.goal:
                            at = "decay_start"
                        else:
                            ch.counter = atk
            elif at == "decay_start":
                ch.phase = DECAY
                ch.counter = dec
                if dec:
                    ch.env = ch.goal
                    at = "step_complete"
                else:
                    at = "sustain_start"
            elif at == "sustain_start":
                if t.sustain & 15:
                    ch.phase = SUSTAIN
                    at = "sustain"
                else:                        # sustain 0: straight to the pseudo-echo (or off)
                    ch.phase = RELEASE
                    at = "echo_start"
            elif at == "sustain":
                ch.env = ch.sus_goal
                ch.counter = 7
                at = "step_complete"
            elif at == "echo_start":
                ch.env = (ch.goal * ch.echo_vol + 0xFF) >> 8
                if ch.env:
                    ch.echo = True
                    return True
                self.off(ch)
                return False
            else:                            # step_complete
                ch.counter = (ch.counter - 1) & 0xFF
                if twice:
                    twice = False
                    at = "repeat"
                else:
                    return True

    def cgb_render(self, ch, outl, outr, j0, j1):
        env = ch.env & 15
        if ch.kind == 3:
            wv = WAVE_VOLUME[env]
            amp = PSG_UNIT * wv
            seq = self.wave_seq(ch.tone.wav)
            rate = 2097152.0 / (2048 - ch.x) / OUT_RATE
        elif ch.kind == 4:
            amp = PSG_UNIT * env
            seq = _noise_seq(bool(ch.tone.wav & 1))
            s, r = ch.nr43 >> 4, ch.nr43 & 7
            rate = 524288.0 / (r if r else 0.5) / (1 << (s + 1)) / OUT_RATE if s < 14 else 0.0
        else:
            amp = PSG_UNIT * env
            seq = _DUTY_SEQ[ch.tone.wav & 3]
            rate = 1048576.0 / (2048 - ch.x) / OUT_RATE
        al = amp if ch.out_l else 0.0
        ar = amp if ch.out_r else 0.0
        mean = seq.mean
        t = ch.t
        integ = seq.integral
        prev = integ(t)
        for j in range(j0, j1):
            if ch.len_left is not None:
                ch.len_left -= 1
                if ch.len_left < 0:          # the hardware stops; the engine keeps the channel allocated
                    ch.muted = True
                    break
            if ch.sweep_left is not None:
                ch.sweep_left -= 1
                if ch.sweep_left <= 0:
                    ch.sweep_left = ((ch.sweep >> 4) & 7) * OUT_RATE // 128
                    shift = ch.sweep & 7
                    if shift:
                        d = ch.x >> shift
                        nx = ch.x - d if ch.sweep & 8 else ch.x + d
                        if nx > 2047:        # sweep overflow: the hardware stops, as for the length counter
                            ch.muted = True
                            break
                        ch.x = max(0, nx)
                        rate = 1048576.0 / (2048 - ch.x) / OUT_RATE
            if rate > 0:
                t2 = t + rate
                cur = integ(t2)
                v = (cur - prev) / rate - mean
                prev = cur
                t = t2
            else:
                v = 0.0
            if al:
                outl[j] += v * al
            if ar:
                outr[j] += v * ar
        if t > 1e6:
            t = math.fmod(t, seq.n)
        ch.t = t

    def wave_seq(self, ptr):
        k = ("wave", ptr)
        if k not in self.samples:
            o = _off(self.rom, ptr, 16, "wave channel data")
            vals = []
            for b in self.rom[o:o + 16]:
                vals += [b >> 4, b & 15]
            self.samples[k] = _Seq(vals)
        return self.samples[k]

    # --- the whole song
    def run(self, max_frames):
        e = self.engine
        spf = e.samples_per_frame
        left, right = array("i"), array("i")
        outl, outr = array("f"), array("f")              # the PSG streams at 44.1 kHz (float32: half the memory)
        zeros = array("f", bytes(4 * (spf * OUT_RATE // e.engine_rate + 2)))
        ring = []                            # the reverb ring: (left, right, loud) of the last reverb_frames frames
        zring = array("i", bytes(4 * spf))   # a frame the ring does not hold yet (the engine's zeroed buffer)
        ended = False
        while self.frame < max_frames and (self.stop_at is None or self.frame < self.stop_at):
            self.seq_frame()
            base = len(left)
            P = e.reverb_frames
            if self.reverb and ring and len(ring) >= P - 1:
                # the engine reads the frame P back and the one after it; before the ring holds P frames the
                # older one is the zeroed buffer, so frame 0's first echo plays at frame P-1
                if P > 1:
                    al, ar, _ = ring[-P] if len(ring) >= P else (zring, zring, False)
                    bl, br, _ = ring[-P + 1]
                else:
                    (al, ar, _) = (bl, br, _) = ring[-1]
                rv = self.reverb
                if self.dac_8bit:            # on the s8 buffer, with the engine's tst r0,#0x80 / addne r0,#1
                    init = []
                    for i in range(spf):
                        s = (((al[i] + ar[i] + bl[i] + br[i]) >> 8) * rv) >> 9
                        init.append((s + 1 if s & 0x80 else s) << 8)
                else:
                    init = [((al[i] + ar[i] + bl[i] + br[i]) * rv) >> 9 for i in range(spf)]
                left.extend(init)
                right.extend(init)
            else:
                left.extend([0] * spf)
                right.extend([0] * spf)
            self.ds_frame(left, right, base, spf)
            lo, hi = -32768, 32767
            for i in range(base, base + spf):
                a, b = left[i], right[i]
                a = lo if a < lo else hi if a > hi else a
                b = lo if b < lo else hi if b > hi else b
                if self.dac_8bit:
                    a, b = (a >> 8) << 8, (b >> 8) << 8
                left[i], right[i] = a, b
            if self.reverb:
                fl, fr = left[base:base + spf], right[base:base + spf]
                ring.append((fl, fr, max(max(fl), max(fr), -min(fl), -min(fr)) >= 256))
                if len(ring) > e.reverb_frames:
                    ring.pop(0)
            j0 = -(-(self.frame * spf * OUT_RATE) // e.engine_rate)
            j1 = -(-((self.frame + 1) * spf * OUT_RATE) // e.engine_rate)
            outl.extend(zeros[:j1 - j0])
            outr.extend(zeros[:j1 - j0])
            self.cgb_frame(outl, outr, j0, j1)
            self.frame += 1
            if not any(tr.enabled for tr in self.tracks) and not any(c.on for c in self.ds) \
                    and not any(c.on for c in self.cgb):
                # Done once the reverb ring has died away too (its echo keeps feeding itself after the last note):
                # every frame the ring still holds (this one included) below one step of the GBA's 8-bit buffer (256
                # here), so the echoes still to come stay below it. With dac_8bit the engine's rounding (a negative
                # echo byte gets +1) takes the tail to exactly 0, as on the GBA.
                if not self.reverb or not any(loud for _, _, loud in ring):
                    ended = True
                    break
        return left, right, outl, outr, ended


def _resample_mix(left, right, outl, outr, engine_rate):
    """The engine-rate DirectSound stream to 44.1 kHz (linear interpolation) plus the PSG stream; PCM16 LE bytes."""
    n_in = len(left)
    n = len(outl)
    pcm = array("h", bytes(4 * n))
    peak = 0
    clipped = 0
    for j in range(n):
        num = j * engine_rate
        i = num // OUT_RATE
        r = num - i * OUT_RATE
        if i + 1 < n_in:
            a = left[i] + (((left[i + 1] - left[i]) * r) // OUT_RATE)
            b = right[i] + (((right[i + 1] - right[i]) * r) // OUT_RATE)
        elif i < n_in:
            a, b = left[i], right[i]
        else:
            a = b = 0
        a = int(round(a + outl[j]))
        b = int(round(b + outr[j]))
        if a > 32767 or a < -32768:
            clipped += 1
            a = 32767 if a > 0 else -32768
        if b > 32767 or b < -32768:
            clipped += 1
            b = 32767 if b > 0 else -32768
        pcm[2 * j] = a
        pcm[2 * j + 1] = b
        m = max(abs(a), abs(b))
        if m > peak:
            peak = m
    return pcm, peak, clipped


def render_song(rom, song_id, max_seconds=30.0, engine=None, trace=False, dac_8bit=False, loop_tail=None):
    """Render song song_id to 44.1 kHz stereo PCM16 (little-endian bytes). Returns (pcm, report).

    loop_tail (frames): note loop marks (report "loop_marks": [(GOTO frame, track, frame its target first ran)],
    "frame_samples": the output sample where each frame starts is ceil(frame * frame_samples)) and stop loop_tail
    frames after every track has looped or ended (or at max_seconds)."""
    t0 = time.perf_counter()
    rom = _rom(rom)
    song_id = _int(song_id, "song id")
    try:
        max_seconds = float(max_seconds)
    except (TypeError, ValueError):
        raise M4AError("max_seconds must be a number") from None
    if not (0 < max_seconds <= MAX_SECONDS):
        raise M4AError("max_seconds must be in (0, %g]" % MAX_SECONDS)
    engine = _engine(rom, engine)
    if not (0 <= song_id < engine.songs):
        raise M4AError("song %d is not in the song table (0..%d)" % (song_id, engine.songs - 1))
    header, player = _row(rom, engine, song_id)
    p = _Player(rom, engine, header, song_id, trace, dac_8bit)
    if loop_tail is not None:
        p.marks = {"first": {tr.index: {} for tr in p.tracks}, "gotos": [], "tail": max(0, int(loop_tail))}
    maxtracks = engine.players[player][2] if player < len(engine.players) else MAX_TRACKS
    if len(p.tracks) > maxtracks:
        p.warn("song has %d tracks, its player %d plays %d" % (len(p.tracks), player, maxtracks))
        del p.tracks[maxtracks:]
    max_frames = int(max_seconds * VBLANK_RATE_X10000 / 10000)
    left, right, outl, outr, ended = p.run(max_frames)
    pcm, peak, clipped = _resample_mix(left, right, outl, outr, engine.engine_rate)
    n = len(pcm) // 2
    sq = 0
    for v in pcm:
        sq += v * v
    rms = math.sqrt(sq / len(pcm)) if len(pcm) else 0.0
    report = {
        "song": song_id, "header": "0x%08X" % header, "player": player, "tracks": len(p.tracks),
        "priority": p.priority, "reverb": p.reverb, "voice_group": "0x%08X" % p.group,
        "engine_rate": engine.engine_rate, "frames": p.frame, "samples": n, "seconds": round(n / OUT_RATE, 4),
        "ended": ended, "truncated": not ended, "loops": p.loops, "notes": p.notes, "commands": p.commands,
        "voices": {k: "0x%02X" % v for k, v in sorted(p.voices_used.items())},
        "peak": peak, "peak_dbfs": round(20 * math.log10(peak / 32768.0), 2) if peak else None,
        "rms_dbfs": round(20 * math.log10(rms / 32768.0), 2) if rms else None, "clipped_samples": clipped,
        "warnings": p.warnings, "render_seconds": round(time.perf_counter() - t0, 3),
    }
    if trace:
        report["trace"] = p.trace
    if p.marks is not None:
        report["loop_marks"] = list(p.marks["gotos"])
        report["frame_samples"] = engine.samples_per_frame * OUT_RATE / engine.engine_rate
    return pcm.tobytes() if _little_endian() else _swapped(pcm), report


def _little_endian():
    return array("h", [1]).tobytes()[0] == 1


def _swapped(pcm):
    a = array("h", pcm)
    a.byteswap()
    return a.tobytes()


def wav_bytes(pcm, rate=OUT_RATE, channels=2):
    """A 16-bit WAV file of little-endian PCM bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(pcm))
    return buf.getvalue()
