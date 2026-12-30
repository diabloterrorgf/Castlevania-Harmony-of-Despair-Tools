"""PlayStation 1 audio in pure Python: SPU-ADPCM samples, VAB banks (.VH/.VB) and an SPU renderer.

Replaces the native SPU helper CVHDmods runs (their render_sotn_spu.exe, a GPL emulator core) for the game mods' sound
recipes: the Mod Loader never runs helper programs. Written from public documentation, not from emulator source:
  - psx-spx, "Sound Processing Unit (SPU)": ADPCM blocks and flags, the pitch counter, the 4-point Gaussian table,
    ADSR/sweep envelope stepping, voice flags, the noise generator, reverb registers, formula and resampling FIR;
  - psx-spx, "CDROM XA Audio ADPCM Compression": the ADPCM filters and the shift rule (13..15 act as 9);
  - psx-spx, "CDROM File Audio Sample Sets VAB and VH/VB": the VAB header, program and tone attributes.
The SDK's note-to-pitch conversion (note_to_pitch) was read off the player's own SotN executable as data
(SLUS_000.67, 0x8002B13C, and its 192-entry table at 0x80033860); the table is floor(4096 * 2^(i/192)), computed here.

Everything is integer arithmetic where the hardware is integer, so a render is a pure function of its inputs (RAM image
+ register writes) and its hash is stable across machines and Python versions.

  decode_block / decode_sample      SPU-ADPCM, 16-byte blocks of 28 samples (filters 0..4, shift, loop flags)
  parse_vab                         VH (+VB, or a whole .VAB): programs, tones, sample (VAG) slices
  note_to_pitch                     the SDK's note/fine-tune -> pitch register value
  Spu                               24 voices, register writes, key on/off, ADSR, sweep, pitch modulation, noise,
                                    SPU RAM writes, the reverb unit; run(n) -> 44.1 kHz stereo PCM16
  render_stream                     a RAM image + (sample clock, register, value) writes -> PCM16 (the helper's job)
  render_tone                       one VAB tone at a note, held for a time, then key off and release
  vab_event_stream                  sound events (program, tone, note, volume, tick) -> a register stream, laid out
                                    the way CVHDmods' audio builders do (two voices per event, two voice pairs)
  trim_render, wav_bytes, effect_banks   finishing: trim the tail, WAV for previews, XACT banks via hodlib.xact

Known differences from real hardware (and from the PCSX/P.E.Op.S. renderer, so hashes differ from CVHDmods' outputs):
  - Key on/off and register writes act at once (hardware applies key on a few samples late; no 2-sample write delay).
  - Key on also sets the loop (repeat) address to the start address; a loop-start flag in the sample overrides it.
  - A voice whose envelope reached zero in release (or hit an end+mute block) stops being decoded; hardware keeps
    reading blocks silently, which only shows in ENDX/repeat-address reads after that point.
  - The voice mix is summed in a wide accumulator, scaled by the main volume, then clamped to 16 bits (no clamp of the
    raw voice sum before the main volume). Reverb output is added before the main volume.
  - Reverb: left and right are computed in the same 44.1 kHz cycle (hardware alternates); intermediate APF values are
    clamped to 16 bits. The noise generator is clocked only while some voice plays and NON is nonzero.
  - When no voice plays and reverb is off, cycles are skipped wholesale (only the reverb buffer address moves).
  - ADPCM filters 5..7 (undocumented) are treated as filter 4. An envelope phase change (attack -> decay -> sustain,
    release -> off) is checked every cycle after the step, so a decay whose sustain level is 0x8000 ends at once.
  - SPU RAM transfers (TSA/DATA writes, write_ram) land at once; no FIFO, DMA timing, IRQ or capture buffers.
  - Pitch below the SDK table (note + 60 - center + octave carry < 0 and not a multiple of 12) is refused by
    note_to_pitch; the SDK would read memory in front of its table there.

Untrusted input (dump data, recipe parameters): renders are capped (render_stream at MAX_STREAM_FRAMES, render_tone at
MAX_TONE_FRAMES), notes, ticks, clocks and register values must be integers (a float that is a whole number is
taken, anything else refused), parse_vab refuses tones that name a missing sample, and lookups of unknown programs or
samples raise VabError rather than KeyError. Bad input to the host helpers is a ValueError (VabError is one), never a
KeyError or TypeError; where bytes are expected an int is refused (bytes(n) would allocate n bytes).

Tones with VAG 0 are placeholders some banks carry (no sample): parse_vab accepts them (Tone.has_sample is False),
render_tone refuses them with VabError and vab_event_stream skips them.
"""
import operator
import struct
import wave
import io
from array import array
from collections import deque

RATE = 44100
RAM_SIZE = 0x80000
VAB_BASE = 0x1010          # where the SDK loads a VAB's samples (CVHDmods uses the same address)
MAX_STREAM_FRAMES = RATE * 20      # render_stream never renders more (CVHDmods' 20 s cap, see stream_end)
MAX_TONE_FRAMES = RATE * 30        # render_tone never renders more
VOICES = 24


def _int(x, what):
    """x as an int: ints (and int-likes) pass, a float must be a whole number; anything else is a ValueError."""
    if isinstance(x, float):
        if x.is_integer():
            return int(x)
        raise ValueError("%s must be a whole number (got %r)" % (what, x))
    try:
        return operator.index(x)
    except TypeError:
        raise ValueError("%s must be an integer (got %s)" % (what, type(x).__name__)) from None


def _bytes(data, what):
    """data as bytes; an int (bytes(n) would allocate n bytes), a str or anything bytes() refuses is a ValueError."""
    if isinstance(data, (bytes, bytearray, memoryview)):
        return bytes(data)
    if isinstance(data, str) or hasattr(type(data), "__index__"):
        raise ValueError("%s must be bytes, not %s" % (what, type(data).__name__))
    try:
        return bytes(data)
    except (TypeError, ValueError) as e:
        raise ValueError("%s must be bytes (%s)" % (what, e)) from None

# ------------------------------------------------------------------------------------------------ ADPCM

FILTERS = ((0, 0), (60, 0), (115, -52), (98, -55), (122, -60))
FLAG_END, FLAG_REPEAT, FLAG_START = 1, 2, 4


def _clamp16(x):
    return -0x8000 if x < -0x8000 else (0x7FFF if x > 0x7FFF else x)


def block_params(header):
    """Header byte -> (shift, filter): shifts 13..15 act as 9; filters above 4 are taken as 4 (undocumented)."""
    shift = header & 0x0F
    if shift > 12:
        shift = 9
    filt = (header >> 4) & 7
    return shift, (filt if filt <= 4 else 4)


def decode_block(block, old=0, older=0):
    """One 16-byte SPU-ADPCM block -> (28 samples, old, older). old/older: the last two decoded samples before it."""
    if len(block) < 16:
        raise ValueError("an ADPCM block is 16 bytes")
    shift, filt = block_params(block[0])
    f0, f1 = FILTERS[filt]
    out = []
    for byte in block[2:16]:
        for nib in (byte & 0x0F, byte >> 4):
            t = ((nib ^ 8) - 8) << 12          # signed nibble in the top of a 16-bit word
            s = (t >> shift) + ((old * f0 + older * f1 + 32) >> 6)
            s = -0x8000 if s < -0x8000 else (0x7FFF if s > 0x7FFF else s)
            out.append(s)
            older, old = old, s
    return out, old, older


def decode_sample(data, offset=0, size=None, max_blocks=1 << 16):
    """Decode ADPCM from `offset` until a block with the loop-end flag (included) or `size` bytes.

    -> dict(samples, loop_start (sample index of the last loop-start block, or None), repeats (end flag with repeat:
    the hardware jumps back and keeps playing), blocks). History carries across blocks as on the SPU.
    offset: an integer inside the data (0 for empty data); size: None or an integer >= 0.
    """
    offset = _int(offset, "sample offset")
    if offset < 0 or (offset >= len(data) and offset != 0):
        raise ValueError("sample offset %d is outside the data (0x%X bytes)" % (offset, len(data)))
    if size is not None:
        size = _int(size, "sample size")
        if size < 0:
            raise ValueError("sample size must be >= 0 (got %d)" % size)
    max_blocks = _int(max_blocks, "max_blocks")
    end = len(data) if size is None else min(len(data), offset + size)
    samples, old, older, loop, repeats, n = [], 0, 0, None, False, 0
    at = offset
    while at + 16 <= end and n < max_blocks:
        block = data[at:at + 16]
        flags = block[1]
        if flags & FLAG_START:
            loop = len(samples)
        out, old, older = decode_block(block, old, older)
        samples.extend(out)
        n += 1
        at += 16
        if flags & FLAG_END:
            repeats = bool(flags & FLAG_REPEAT)
            break
    return {"samples": samples, "loop_start": loop, "repeats": repeats, "blocks": n}


def encode_block(samples28, shift=0, filt=0, flags=0):
    """Pack 28 nibble values (-8..7) into a block with the given header. For tests and silent/dummy blocks."""
    if len(samples28) != 28:
        raise ValueError("28 nibbles per block")
    out = bytearray([(filt << 4) | shift, flags])
    for i in range(0, 28, 2):
        out.append((samples28[i] & 0x0F) | ((samples28[i + 1] & 0x0F) << 4))
    return bytes(out)


# ------------------------------------------------------------------------------------------------ VAB

class VabError(ValueError):
    pass


class Tone:
    __slots__ = ("index", "program", "slot", "priority", "mode", "volume", "pan", "center", "fine", "min_note",
                 "max_note", "pb_min", "pb_max", "adsr1", "adsr2", "vag")

    @property
    def has_sample(self):
        """False for a placeholder tone (VAG 0): it plays nothing."""
        return self.vag != 0

    def __repr__(self):
        return ("Tone(prog %d slot %d vag %d center %d fine %d keys %d-%d vol %d pan %d adsr %04X/%04X)"
                % (self.program, self.slot, self.vag, self.center, self.fine, self.min_note, self.max_note,
                   self.volume, self.pan, self.adsr1, self.adsr2))


class Program:
    __slots__ = ("index", "volume", "priority", "mode", "pan", "attr", "tones")

    def __repr__(self):
        return "Program(%d, vol %d pan %d, %d tones)" % (self.index, self.volume, self.pan, len(self.tones))


class Vab:
    """A parsed VAB header. programs: {program number: Program}; vags: {vag number: (offset in VB, size)}."""

    def __init__(self):
        self.version = self.vab_id = 0
        self.master_volume = self.master_pan = 0
        self.programs, self.vags, self.body = {}, {}, b""

    def program(self, program):
        """The Program numbered `program`; VabError when the bank has no such program."""
        prog = self.programs.get(program)
        if prog is None:
            raise VabError("the VAB has no program %r (it has %s)" % (program, sorted(self.programs) or "none"))
        return prog

    def slice(self, vag):
        """(offset in VB, size) of sample `vag`; VabError when there is no such sample."""
        s = self.vags.get(vag)
        if s is None:
            raise VabError("the VAB has no sample (VAG) %r" % (vag,))
        return s

    def tones_for(self, program, note):
        """The tones of `program` whose key range holds `note` (what the SDK plays for a key on)."""
        return [t for t in self.program(program).tones if t.min_note <= note <= t.max_note]

    def sample(self, vag):
        off, size = self.slice(vag)
        return self.body[off:off + size]


def parse_vab(vh, vb=None):
    """Parse a VAB header (.VH bytes, or a whole .VAB when `vb` is None) and slice its samples.

    Program attributes are 16 bytes x 128 at 0x20; each program that has tones owns one 0x200-byte block of 16 tone
    slots from 0x820, in program order; then 256 u16 VAG sizes (in 8-byte units). Sample n starts where n-1 ends; the
    first entry (VAG 0) is the size skipped before sample 1 (normally 0).

    A tone with VAG 0 is a placeholder (no sample; Tone.has_sample is False) and is accepted. A tone naming VAG
    1..255 needs that sample with a nonzero size; a VAG above 255 is refused. vh / vb: bytes (an int is refused).
    """
    vh = _bytes(vh, "VAB header")
    if vb is not None:
        vb = _bytes(vb, "VAB body")
    if vh[:4] != b"pBAV":
        raise VabError("not a VAB header (no 'pBAV')")
    if len(vh) < 0x820:
        raise VabError("VAB header too short")
    v = Vab()
    v.version, v.vab_id, total, _res, ps, ts, vs = struct.unpack_from("<IIIHHHH", vh, 4)
    v.master_volume, v.master_pan = vh[0x18], vh[0x19]
    used = [p for p in range(128) if vh[0x20 + p * 16]]
    blocks = ps
    if vb is not None and (len(vh) - 0xA20) % 0x200 == 0 and len(vh) >= 0xA20:
        blocks = (len(vh) - 0xA20) // 0x200          # a .VH file: the size says how many tone blocks it has
    if len(used) > blocks:
        raise VabError("%d programs have tones but the header has %d tone blocks" % (len(used), blocks))
    size_at = 0x820 + blocks * 0x200
    if len(vh) < size_at + 0x200:
        raise VabError("VAB header cut short (needs 0x%X bytes)" % (size_at + 0x200))
    for k, p in enumerate(used):
        a = 0x20 + p * 16
        prog = Program()
        prog.index, prog.volume, prog.priority, prog.mode, prog.pan = p, vh[a + 1], vh[a + 2], vh[a + 3], vh[a + 4]
        prog.attr = struct.unpack_from("<H", vh, a + 6)[0]
        prog.tones = []
        count = vh[a]
        if count > 16:
            raise VabError("program %d has %d tones (max 16)" % (p, count))
        for s in range(count):
            o = 0x820 + k * 0x200 + s * 0x20
            t = Tone()
            t.index, t.program, t.slot = len(prog.tones), p, s
            (t.priority, t.mode, t.volume, t.pan, t.center, t.fine, t.min_note, t.max_note) = vh[o:o + 8]
            t.pb_min, t.pb_max = vh[o + 12], vh[o + 13]
            t.adsr1, t.adsr2, _prog, t.vag = struct.unpack_from("<HHHH", vh, o + 16)
            prog.tones.append(t)
        v.programs[p] = prog
    sizes = struct.unpack_from("<256H", vh, size_at)
    body = vh[size_at + 0x200:] if vb is None else vb
    off = sizes[0] * 8
    for n in range(1, 256):
        size = sizes[n] * 8
        if not size:
            continue
        if off + size > len(body):
            raise VabError("sample %d (0x%X+0x%X) runs past the VB (0x%X bytes)" % (n, off, size, len(body)))
        v.vags[n] = (off, size)
        off += size
    for prog in v.programs.values():
        for t in prog.tones:
            if t.vag != 0 and t.vag not in v.vags:
                raise VabError("program %d tone %d plays sample (VAG) %d, which %s" % (
                    t.program, t.slot, t.vag, "is not a sample number (0..255)" if t.vag > 255
                    else "has size 0 in the VAB"))
    v.body = body
    return v


# ------------------------------------------------------------------------------------------------ pitch

def _pitch_table():
    """floor(4096 * 2^(i/192)) for i in 0..192, exactly (integer 192nd root of 2^(2304+i))."""
    out = []
    for i in range(193):
        target = 1 << (2304 + i)
        x = int(4096 * 2 ** (i / 192))
        while x ** 192 > target:
            x -= 1
        while (x + 1) ** 192 <= target:
            x += 1
        out.append(x)
    return tuple(out)


PITCH_TABLE = _pitch_table()     # the SDK's table at 0x80033860 in SotN USA (same 193 values, last one 0x2000)


def _s16(x):
    x &= 0xFFFF
    return x - 0x10000 if x & 0x8000 else x


def note_to_pitch(center, fine, note, note_fine=0, table=PITCH_TABLE):
    """The PsyQ SDK's note -> pitch register (SotN's 0x8002B13C): 1000h plays the sample at 44.1 kHz.

    A semitone is 16 table steps and eight fine-tune units are one step; the table covers one octave and the octaves
    around it are shifts. Counted from 60 semitones below the center, the center's own octave is the sixth (number 5).
    fine (the tone's 'shift', 0..127) and note_fine are added as 16-bit values. More than 60 semitones below the center
    the C division leaves a remainder of 0 or less, so mostly whole octaves can be reached there: the rest is refused.
    """
    center, fine, note = _int(center, "center"), _int(fine, "fine tune"), _int(note, "note")
    note_fine = _int(note_fine, "note fine tune")
    whole, steps = divmod(((note_fine & 0xFFFF) + (fine & 0xFFFF)) // 8, 16)
    semitones = _s16(note - center + 60 + whole)
    octave, rest = divmod(abs(semitones), 12)
    if semitones < 0:
        octave, rest = -octave, -rest
    if rest * 16 + steps < 0:
        raise ValueError("note %d is too far below center %d for the SDK table" % (note, center))
    value = table[rest * 16 + steps]
    places = abs(octave - 5) & 31                 # (a MIPS shift takes five bits)
    return (value << places if octave > 5 else value >> places) & 0xFFFF


def pitch_to_rate(pitch):
    """Pitch register -> sample rate in Hz (1000h = 44100 Hz; capped at 4000h like the counter)."""
    return min(pitch, 0x4000) * RATE / 4096


# ------------------------------------------------------------------------------------------------ SPU tables

GAUSS = (
    -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 3, 3,
    3, 4, 4, 5, 5, 6, 7, 7, 8, 9, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 24, 25, 27, 28, 30, 32, 33, 35,
    37, 39, 41, 44, 46, 48, 51, 53, 56, 58, 61, 64, 67, 70, 73, 77, 80, 84, 87, 91, 95, 99, 103, 107, 111, 116, 120,
    125, 130, 135, 140, 145, 150, 156, 161, 167, 173, 179, 186, 192, 199, 205, 212, 219, 227, 234, 242, 250, 257,
    266, 274, 283, 291, 300, 309, 319, 328, 338, 348, 358, 369, 379, 390, 401, 412, 424, 436, 448, 460, 473, 485,
    498, 512, 525, 539, 553, 567, 582, 597, 612, 627, 643, 659, 675, 692, 708, 726, 743, 761, 779, 797, 816, 835,
    854, 874, 894, 914, 935, 956, 977, 999, 1020, 1043, 1066, 1089, 1112, 1136, 1160, 1184, 1209, 1234, 1260, 1286,
    1312, 1339, 1366, 1394, 1422, 1450, 1479, 1508, 1537, 1567, 1598, 1628, 1660, 1691, 1723, 1756, 1789, 1822,
    1856, 1890, 1924, 1959, 1995, 2031, 2067, 2104, 2141, 2179, 2217, 2256, 2295, 2334, 2374, 2415, 2456, 2497,
    2539, 2582, 2624, 2668, 2712, 2756, 2801, 2846, 2892, 2938, 2985, 3032, 3079, 3128, 3176, 3225, 3275, 3325,
    3376, 3427, 3479, 3531, 3584, 3637, 3691, 3745, 3799, 3855, 3910, 3967, 4023, 4081, 4138, 4197, 4255, 4315,
    4374, 4435, 4495, 4557, 4619, 4681, 4744, 4807, 4871, 4935, 5000, 5065, 5131, 5197, 5264, 5332, 5399, 5468,
    5536, 5606, 5676, 5746, 5817, 5888, 5959, 6032, 6104, 6177, 6251, 6325, 6400, 6475, 6550, 6626, 6702, 6779,
    6856, 6934, 7012, 7091, 7170, 7249, 7329, 7409, 7490, 7571, 7653, 7735, 7817, 7900, 7983, 8066, 8150, 8234,
    8319, 8404, 8489, 8575, 8661, 8748, 8834, 8922, 9009, 9097, 9185, 9273, 9362, 9451, 9541, 9630, 9720, 9811,
    9901, 9992, 10083, 10174, 10266, 10358, 10450, 10542, 10635, 10727, 10820, 10913, 11007, 11100, 11194, 11288,
    11382, 11476, 11571, 11665, 11760, 11855, 11950, 12045, 12140, 12236, 12331, 12427, 12522, 12618, 12714, 12809,
    12905, 13001, 13097, 13193, 13289, 13385, 13481, 13577, 13673, 13769, 13865, 13961, 14056, 14152, 14248, 14343,
    14439, 14534, 14630, 14725, 14820, 14915, 15010, 15104, 15199, 15293, 15387, 15481, 15575, 15669, 15762, 15855,
    15948, 16041, 16133, 16226, 16317, 16409, 16500, 16592, 16682, 16773, 16863, 16953, 17042, 17131, 17220, 17308,
    17396, 17484, 17571, 17658, 17744, 17830, 17916, 18001, 18086, 18170, 18254, 18337, 18420, 18502, 18584, 18665,
    18746, 18826, 18905, 18985, 19063, 19141, 19219, 19295, 19372, 19447, 19522, 19597, 19671, 19744, 19816, 19888,
    19959, 20030, 20100, 20169, 20238, 20306, 20373, 20439, 20505, 20570, 20634, 20698, 20760, 20822, 20884, 20944,
    21004, 21063, 21121, 21178, 21235, 21290, 21345, 21399, 21452, 21505, 21556, 21607, 21657, 21706, 21754, 21801,
    21848, 21893, 21938, 21982, 22025, 22066, 22107, 22148, 22187, 22225, 22262, 22299, 22334, 22369, 22402, 22435,
    22467, 22498, 22527, 22556, 22584, 22611, 22637, 22662, 22686, 22709, 22731, 22752, 22772, 22791, 22809, 22826,
    22842, 22857, 22872, 22885, 22897, 22908, 22918, 22927, 22935, 22942, 22948, 22953, 22957, 22960, 22962, 22963,
)

REVERB_FIR = (-1, 0, 2, 0, -10, 0, 35, 0, -103, 0, 266, 0, -616, 0, 1332, 0, -2960, 0, 10246, 16384,
              10246, 0, -2960, 0, 1332, 0, -616, 0, 266, 0, -103, 0, 35, 0, -10, 0, 2, 0, -1)

# reverb register order at 1F801DC0h (psx-spx), and the presets psx-spx lists (size in bytes, 32 values)
REVERB_REGS = ("dAPF1", "dAPF2", "vIIR", "vCOMB1", "vCOMB2", "vCOMB3", "vCOMB4", "vWALL", "vAPF1", "vAPF2",
               "mLSAME", "mRSAME", "mLCOMB1", "mRCOMB1", "mLCOMB2", "mRCOMB2", "dLSAME", "dRSAME", "mLDIFF", "mRDIFF",
               "mLCOMB3", "mRCOMB3", "mLCOMB4", "mRCOMB4", "dLDIFF", "dRDIFF", "mLAPF1", "mRAPF1", "mLAPF2", "mRAPF2",
               "vLIN", "vRIN")
REVERB_PRESETS = {
    "room": (0x26C0, (0x007D, 0x005B, 0x6D80, 0x54B8, 0xBED0, 0x0000, 0x0000, 0xBA80,
                      0x5800, 0x5300, 0x04D6, 0x0333, 0x03F0, 0x0227, 0x0374, 0x01EF,
                      0x0334, 0x01B5, 0x0000, 0x0000, 0x0000, 0x0000, 0x0000, 0x0000,
                      0x0000, 0x0000, 0x01B4, 0x0136, 0x00B8, 0x005C, 0x8000, 0x8000)),
    "studio_small": (0x1F40, (0x0033, 0x0025, 0x70F0, 0x4FA8, 0xBCE0, 0x4410, 0xC0F0, 0x9C00,
                              0x5280, 0x4EC0, 0x03E4, 0x031B, 0x03A4, 0x02AF, 0x0372, 0x0266,
                              0x031C, 0x025D, 0x025C, 0x018E, 0x022F, 0x0135, 0x01D2, 0x00B7,
                              0x018F, 0x00B5, 0x00B4, 0x0080, 0x004C, 0x0026, 0x8000, 0x8000)),
    "hall": (0xADE0, (0x01A5, 0x0139, 0x6000, 0x5000, 0x4C00, 0xB800, 0xBC00, 0xC000,
                      0x6000, 0x5C00, 0x15BA, 0x11BB, 0x14C2, 0x10BD, 0x11BC, 0x0DC1,
                      0x11C0, 0x0DC3, 0x0DC0, 0x09C1, 0x0BC4, 0x07C1, 0x0A00, 0x06CD,
                      0x09C2, 0x05C1, 0x05C0, 0x041A, 0x0274, 0x013A, 0x8000, 0x8000)),
}

# registers (offsets from 1F801C00h)
R_MVOLL, R_MVOLR, R_EVOLL, R_EVOLR = 0x180, 0x182, 0x184, 0x186
R_KON0, R_KON1, R_KOF0, R_KOF1 = 0x188, 0x18A, 0x18C, 0x18E
R_PMON0, R_PMON1, R_NON0, R_NON1, R_EON0, R_EON1, R_ENDX0, R_ENDX1 = (0x190, 0x192, 0x194, 0x196, 0x198, 0x19A,
                                                                    0x19C, 0x19E)
R_ESA, R_IRQA, R_TSA, R_DATA, R_ATTR, R_RAMCTRL = 0x1A2, 0x1A4, 0x1A6, 0x1A8, 0x1AA, 0x1AC
V_VOLL, V_VOLR, V_PITCH, V_SSA, V_ADSR1, V_ADSR2, V_ENVX, V_LSAX = 0, 2, 4, 6, 8, 10, 12, 14

OFF, ATTACK, DECAY, SUSTAIN, RELEASE = 0, 1, 2, 3, 4
_BLOCK_STEP = 28 << 12


def env_tick(level, counter, shift, step, exponential, decreasing, negative=False):
    """One 44.1 kHz cycle of the ADSR/sweep generator (psx-spx). -> (level, counter)."""
    s = 7 - step
    if decreasing != negative:
        s = ~s                                   # +7,+6,+5,+4 -> -8,-7,-6,-5
    s <<= max(0, 11 - shift)
    inc = 0x8000 >> max(0, shift - 11)
    if exponential:
        if not decreasing:
            if level > 0x6000:
                if shift < 10:
                    s >>= 2
                elif shift >= 11:
                    inc >>= 2
                else:
                    s >>= 1
                    inc >>= 1
        else:
            s = (s * level) >> 15
    if (step | (shift << 2)) != 0x7F and inc < 1:
        inc = 1
    counter += inc
    if not counter & 0x8000:
        return level, counter
    level += s
    if not decreasing:
        level = -0x8000 if level < -0x8000 else (0x7FFF if level > 0x7FFF else level)
    elif negative:
        level = -0x8000 if level < -0x8000 else (0 if level > 0 else level)
    elif level < 0:
        level = 0
    return level, 0


class _Volume:
    """A VOLL/VOLR/MVOL register: direct (bit15=0) or sweep (bit15=1)."""
    __slots__ = ("reg", "level", "counter")

    def __init__(self):
        self.reg = self.level = self.counter = 0

    def write(self, value):
        self.reg = value & 0xFFFF
        self.counter = 0
        if not self.reg & 0x8000:
            self.level = (((self.reg & 0x7FFF) ^ 0x4000) - 0x4000) * 2

    @property
    def sweeping(self):
        return bool(self.reg & 0x8000)

    def tick(self):
        r = self.reg
        self.level, self.counter = env_tick(self.level, self.counter, (r >> 2) & 0x1F, r & 3, bool(r & 0x4000),
                                            bool(r & 0x2000), bool(r & 0x1000))
        return self.level


class Voice:
    __slots__ = ("n", "vol_l", "vol_r", "pitch", "ssa", "adsr1", "adsr2", "lsax", "addr", "repeat", "flags",
                 "counter", "old", "older", "buf", "level", "env_counter", "phase")

    def __init__(self, n):
        self.n = n
        self.vol_l, self.vol_r = _Volume(), _Volume()
        self.pitch = self.ssa = self.adsr1 = self.adsr2 = self.lsax = 0
        self.addr = self.repeat = self.flags = self.counter = self.old = self.older = 0
        self.buf = [0] * 31
        self.level = self.env_counter = 0
        self.phase = OFF


class Spu:
    """The SPU as seen through its registers. Register offsets are relative to 1F801C00h (absolute addresses work too).

    State starts as after a reset: everything zero, so ATTR (enable/unmute) and the main volume must be written before
    anything is heard, as a game does. run(n) advances n 44.1 kHz cycles and returns interleaved stereo PCM16.
    """

    def __init__(self, ram=None):
        self.ram = bytearray(RAM_SIZE)
        if ram is not None:
            ram = _bytes(ram, "SPU RAM image")
            if len(ram) > RAM_SIZE:
                raise ValueError("SPU RAM is 512 KiB")
            self.ram[:len(ram)] = ram
        self.voices = [Voice(n) for n in range(24)]
        self.mvol_l, self.mvol_r = _Volume(), _Volume()
        self.evol_l = self.evol_r = 0
        self.pmon = self.non = self.eon = self.endx = 0
        self.attr = self.esa = self.irqa = self.tsa = self.transfer = self.ramctrl = 0
        self.rev = [0] * 32
        self.rev_addr = 0
        self.other = {}
        self.noise_level, self.noise_timer = 0, 0
        self.tick = 0
        self._rin_l, self._rin_r = deque([0] * 39, 39), deque([0] * 39, 39)
        self._rout_l, self._rout_r = deque([0] * 39, 39), deque([0] * 39, 39)

    # -------------------------------------------------------------------- RAM

    def write_ram(self, addr, data):
        """Copy bytes into SPU RAM (as a DMA write would), wrapping at 512 KiB (any length; later bytes win)."""
        data = memoryview(_bytes(data, "SPU RAM data"))
        n = len(data)
        addr = _int(addr, "SPU RAM address")
        pos = 0
        if n > RAM_SIZE:                               # only the last 512 KiB survive the wrap-around
            pos = n - RAM_SIZE
        addr = (addr + pos) & (RAM_SIZE - 1)
        while pos < n:
            m = min(n - pos, RAM_SIZE - addr)
            self.ram[addr:addr + m] = data[pos:pos + m]
            pos += m
            addr = 0

    def _block(self, addr):
        addr &= RAM_SIZE - 8
        if addr + 16 <= RAM_SIZE:
            return self.ram[addr:addr + 16]
        return self.ram[addr:] + self.ram[:addr + 16 - RAM_SIZE]

    # -------------------------------------------------------------------- registers

    def write(self, reg, value):
        reg, value = _int(reg, "SPU register"), _int(value, "SPU register value")
        if reg >= 0x1F801C00:
            reg -= 0x1F801C00
        reg &= 0x3FE
        value &= 0xFFFF
        if reg < 0x180:
            v = self.voices[reg >> 4]
            r = reg & 0xF
            if r == V_VOLL:
                v.vol_l.write(value)
            elif r == V_VOLR:
                v.vol_r.write(value)
            elif r == V_PITCH:
                v.pitch = value
            elif r == V_SSA:
                v.ssa = value
            elif r == V_ADSR1:
                v.adsr1 = value
            elif r == V_ADSR2:
                v.adsr2 = value
            elif r == V_ENVX:
                v.level = _s16(value)
            else:
                v.lsax = value
                v.repeat = value * 8
            return
        if reg == R_MVOLL:
            self.mvol_l.write(value)
        elif reg == R_MVOLR:
            self.mvol_r.write(value)
        elif reg == R_EVOLL:
            self.evol_l = _s16(value)
        elif reg == R_EVOLR:
            self.evol_r = _s16(value)
        elif reg in (R_KON0, R_KON1):
            bits = value << (16 if reg == R_KON1 else 0)
            for n in range(24):
                if bits >> n & 1:
                    self._key_on(self.voices[n])
        elif reg in (R_KOF0, R_KOF1):
            bits = value << (16 if reg == R_KOF1 else 0)
            for n in range(24):
                if bits >> n & 1:
                    v = self.voices[n]
                    if v.phase != OFF:
                        v.phase, v.env_counter = RELEASE, 0
        elif reg in (R_PMON0, R_PMON1):
            self.pmon = self._half(self.pmon, reg == R_PMON1, value) & 0xFFFFFE
        elif reg in (R_NON0, R_NON1):
            self.non = self._half(self.non, reg == R_NON1, value)
        elif reg in (R_EON0, R_EON1):
            self.eon = self._half(self.eon, reg == R_EON1, value)
        elif reg in (R_ENDX0, R_ENDX1):
            pass                                       # read-only
        elif reg == R_ESA:
            self.esa = value
            self.rev_addr = value * 8
        elif reg == R_IRQA:
            self.irqa = value
        elif reg == R_TSA:
            self.tsa = value
            self.transfer = value * 8
        elif reg == R_DATA:
            a = self.transfer & (RAM_SIZE - 2)
            self.ram[a], self.ram[a + 1] = value & 0xFF, value >> 8
            self.transfer = (a + 2) & (RAM_SIZE - 1)
        elif reg == R_ATTR:
            self.attr = value
        elif reg == R_RAMCTRL:
            self.ramctrl = value
        elif 0x1C0 <= reg < 0x200:
            self.rev[(reg - 0x1C0) >> 1] = value
        else:
            self.other[reg] = value

    @staticmethod
    def _half(word, high, value):
        if high:
            return (word & 0xFFFF) | ((value & 0xFF) << 16)
        return (word & 0xFF0000) | value

    def read(self, reg):
        reg = _int(reg, "SPU register")
        if reg >= 0x1F801C00:
            reg -= 0x1F801C00
        reg &= 0x3FE
        if reg < 0x180:
            v = self.voices[reg >> 4]
            r = reg & 0xF
            return {V_VOLL: v.vol_l.reg, V_VOLR: v.vol_r.reg, V_PITCH: v.pitch, V_SSA: v.ssa, V_ADSR1: v.adsr1,
                    V_ADSR2: v.adsr2, V_ENVX: v.level & 0xFFFF, V_LSAX: (v.repeat >> 3) & 0xFFFF}[r]
        if reg in (R_ENDX0, R_ENDX1):
            return (self.endx >> (16 if reg == R_ENDX1 else 0)) & 0xFFFF
        if 0x200 <= reg < 0x260:
            v = self.voices[(reg - 0x200) >> 2]
            return (v.vol_r.level if reg & 2 else v.vol_l.level) & 0xFFFF
        simple = {R_MVOLL: self.mvol_l.reg, R_MVOLR: self.mvol_r.reg, R_EVOLL: self.evol_l & 0xFFFF,
                  R_EVOLR: self.evol_r & 0xFFFF, R_PMON0: self.pmon & 0xFFFF, R_PMON1: self.pmon >> 16,
                  R_NON0: self.non & 0xFFFF, R_NON1: self.non >> 16, R_EON0: self.eon & 0xFFFF,
                  R_EON1: self.eon >> 16, R_ESA: self.esa, R_IRQA: self.irqa, R_TSA: self.tsa, R_ATTR: self.attr,
                  R_RAMCTRL: self.ramctrl}
        if reg in simple:
            return simple[reg]
        if 0x1C0 <= reg < 0x200:
            return self.rev[(reg - 0x1C0) >> 1]
        return self.other.get(reg, 0)

    # -------------------------------------------------------------------- voices

    def _decode_next(self, v):
        block = self._block(v.addr)
        v.flags = block[1]
        if v.flags & FLAG_START:
            v.repeat = v.addr
        out, v.old, v.older = decode_block(block, v.old, v.older)
        b = v.buf
        v.buf = b[28:31] + out

    def _key_on(self, v):
        v.addr = v.ssa * 8
        v.repeat = v.addr
        v.counter = 0
        v.old = v.older = 0
        v.buf = [0] * 31
        self._decode_next(v)
        v.level, v.env_counter, v.phase = 0, 0, ATTACK
        self.endx &= ~(1 << v.n)

    def _end_block(self, v):
        """The voice finished its current block: follow its flags, then decode the next block."""
        if v.flags & FLAG_END:
            self.endx |= 1 << v.n
            v.addr = v.repeat
            if not v.flags & FLAG_REPEAT:
                v.level, v.phase = 0, OFF              # forced release with the envelope at zero
                return False
        else:
            v.addr = (v.addr + 16) & (RAM_SIZE - 8)
        self._decode_next(v)
        return True

    def _run_voice(self, v, n, mix_l, mix_r, rev_l, rev_r, mod_in, out, noise):
        bit = 1 << v.n
        eon = rev_l is not None and bool(self.eon & bit)
        pmon = bool(self.pmon & bit)
        use_noise = noise is not None and bool(self.non & bit)
        G = GAUSS
        a1, a2 = v.adsr1, v.adsr2
        a_shift, a_step, a_exp = (a1 >> 10) & 0x1F, (a1 >> 8) & 3, bool(a1 & 0x8000)
        d_shift = (a1 >> 4) & 0xF
        sus = ((a1 & 0xF) + 1) * 0x800
        s_shift, s_step, s_exp, s_dec = (a2 >> 8) & 0x1F, (a2 >> 6) & 3, bool(a2 & 0x8000), bool(a2 & 0x4000)
        r_shift, r_exp = a2 & 0x1F, bool(a2 & 0x20)
        sus_frozen = s_step == 3 and s_shift == 0x1F          # rate 7Fh never steps
        vl, vr = v.vol_l, v.vol_r
        sweep = vl.sweeping or vr.sweeping
        lvol, rvol = vl.level, vr.level
        pitch = v.pitch
        spitch = _s16(pitch)
        counter, level, ecount, phase, buf = v.counter, v.level, v.env_counter, v.phase, v.buf
        for k in range(n):
            if phase == OFF:
                break
            if use_noise:
                s = noise[k]
            else:
                i = counter >> 12
                t = (counter >> 4) & 0xFF
                s = ((G[255 - t] * buf[i]) >> 15) + ((G[511 - t] * buf[i + 1]) >> 15) + \
                    ((G[256 + t] * buf[i + 2]) >> 15) + ((G[t] * buf[i + 3]) >> 15)
            s = (s * level) >> 15
            out[k] = s
            if sweep:
                lvol = vl.tick() if vl.sweeping else vl.level
                rvol = vr.tick() if vr.sweeping else vr.level
            if s:
                left = (s * lvol) >> 15
                right = (s * rvol) >> 15
                mix_l[k] += left
                mix_r[k] += right
                if eon:
                    rev_l[k] += left
                    rev_r[k] += right
            # envelope
            if phase == ATTACK:
                level, ecount = env_tick(level, ecount, a_shift, a_step, a_exp, False)
                if level >= 0x7FFF:
                    phase, ecount = DECAY, 0
            elif phase == DECAY:
                level, ecount = env_tick(level, ecount, d_shift, 0, True, True)
                if level <= sus:
                    phase, ecount = SUSTAIN, 0
            elif phase == SUSTAIN:
                if not sus_frozen:
                    level, ecount = env_tick(level, ecount, s_shift, s_step, s_exp, s_dec)
            else:
                level, ecount = env_tick(level, ecount, r_shift, 0, r_exp, True)
                if level <= 0:
                    level, phase = 0, OFF
            # pitch counter
            if pmon:
                step = ((spitch * (mod_in[k] + 0x8000)) >> 15) & 0xFFFF
            else:
                step = pitch
            counter += step if step <= 0x3FFF else 0x4000
            if counter >= _BLOCK_STEP:
                counter -= _BLOCK_STEP
                v.phase = phase
                if not self._end_block(v):
                    level, phase = 0, OFF
                buf = v.buf
        v.counter, v.level, v.env_counter, v.phase, v.buf = counter, level, ecount, phase, buf

    # -------------------------------------------------------------------- noise and reverb

    def _noise(self, n):
        attr = self.attr
        step = ((attr >> 8) & 3) + 4
        reload = 0x20000 >> ((attr >> 10) & 0xF)
        lvl, timer = self.noise_level, self.noise_timer
        out = [0] * n
        for k in range(n):
            timer -= step
            if timer < 0:
                parity = ((lvl >> 15) ^ (lvl >> 12) ^ (lvl >> 11) ^ (lvl >> 10) ^ 1) & 1
                lvl = ((lvl << 1) | parity) & 0xFFFF
                timer += reload
                if timer < 0:
                    timer += reload
            out[k] = lvl - 0x10000 if lvl & 0x8000 else lvl
        self.noise_level, self.noise_timer = lvl, timer
        return out

    def _reverb_active(self):
        return bool(self.attr & 0x80) or self.evol_l or self.evol_r

    def _rev_skip(self, cycles):
        """Reverb fully off: only the buffer address moves (one step per two cycles)."""
        t0 = self.tick
        steps = (t0 + cycles + 1) // 2 - (t0 + 1) // 2
        if steps:
            base = self.esa * 8
            size = RAM_SIZE - base
            if size > 0:
                self.rev_addr = base + ((max(self.rev_addr, base) - base + 2 * steps) % size)

    def _rev_step(self, in_l, in_r):
        """One 22.05 kHz reverb step (psx-spx formula). in_l/in_r: the decimated input. -> (out_l, out_r)."""
        ram = self.ram
        R = self.rev
        base = self.esa * 8
        size = RAM_SIZE - base
        cur = self.rev_addr
        if size <= 0:
            return 0, 0

        def addr(off):
            return base + ((cur - base + off) % size)

        def rd(off):
            a = addr(off)
            x = ram[a] | (ram[a + 1] << 8)
            return x - 0x10000 if x & 0x8000 else x

        def wr(off, x):
            x = -0x8000 if x < -0x8000 else (0x7FFF if x > 0x7FFF else x)
            a = addr(off)
            ram[a], ram[a + 1] = x & 0xFF, (x >> 8) & 0xFF

        sv = _s16
        dapf1, dapf2 = R[0] * 8, R[1] * 8
        viir, vc1, vc2, vc3, vc4, vwall, vapf1, vapf2 = (sv(R[2]), sv(R[3]), sv(R[4]), sv(R[5]), sv(R[6]), sv(R[7]),
                                                         sv(R[8]), sv(R[9]))
        m = [x * 8 for x in R]
        lin = (sv(R[30]) * in_l) >> 15
        rin = (sv(R[31]) * in_r) >> 15
        if self.attr & 0x80:
            for dst, src, x in ((m[10], m[16], lin), (m[11], m[17], rin), (m[18], m[25], lin), (m[19], m[24], rin)):
                prev = rd(dst - 2)
                wr(dst, ((((x + ((rd(src) * vwall) >> 15) - prev) * viir) >> 15) + prev))
        outs = []
        for comb, apf1, apf2 in (((m[12], m[14], m[20], m[22]), m[26], m[28]),
                                 ((m[13], m[15], m[21], m[23]), m[27], m[29])):
            o = ((vc1 * rd(comb[0])) >> 15) + ((vc2 * rd(comb[1])) >> 15) + \
                ((vc3 * rd(comb[2])) >> 15) + ((vc4 * rd(comb[3])) >> 15)
            for at, d, vol in ((apf1, dapf1, vapf1), (apf2, dapf2, vapf2)):
                old = rd(at - d)
                o = _clamp16(o - ((vol * old) >> 15))
                if self.attr & 0x80:
                    wr(at, o)
                o = _clamp16(((o * vol) >> 15) + old)
            outs.append(o)
        self.rev_addr = base + ((cur - base + 2) % size)
        return (outs[0] * self.evol_l) >> 15, (outs[1] * self.evol_r) >> 15

    # -------------------------------------------------------------------- mixing

    def active_voices(self):
        return [v.n for v in self.voices if v.phase != OFF]

    def run(self, n):
        """Advance n cycles (an integer; 0 or less does nothing); -> array('h') of 2n interleaved L/R samples."""
        n = _int(n, "SPU cycles")
        if n <= 0:
            return array("h")
        out = array("h", bytes(4 * n))
        active = [v for v in self.voices if v.phase != OFF]
        reverb = self._reverb_active()
        mute = (self.attr & 0xC000) != 0xC000
        if not active and not reverb and not self.mvol_l.sweeping and not self.mvol_r.sweeping:
            self._rev_skip(n)
            self.tick += n
            return out
        mix_l, mix_r = [0] * n, [0] * n
        rev_l, rev_r = ([0] * n, [0] * n) if reverb else (mix_l[:0], mix_r[:0])
        noise = self._noise(n) if self.non else None
        zeros = [0] * n
        prev = zeros
        for v in self.voices:
            if v.phase == OFF:
                prev = zeros
                continue
            buf = [0] * n
            self._run_voice(v, n, mix_l, mix_r, rev_l if reverb else None, rev_r if reverb else None, prev, buf,
                            noise)
            prev = buf
        if not reverb:
            self._rev_skip(n)
        ml, mr = self.mvol_l, self.mvol_r
        msweep = ml.sweeping or mr.sweeping
        lv, rv = ml.level, mr.level
        tick = self.tick
        fir = REVERB_FIR
        ril, rir, rol, ror = self._rin_l, self._rin_r, self._rout_l, self._rout_r
        for k in range(n):
            left, right = mix_l[k], mix_r[k]
            if reverb:
                ril.append(rev_l[k])
                rir.append(rev_r[k])
                if not (tick + k) & 1:
                    il = sum(map(int.__mul__, fir, ril)) >> 15
                    ir = sum(map(int.__mul__, fir, rir)) >> 15
                    yl, yr = self._rev_step(_clamp16(il), _clamp16(ir))
                    rol.append(yl)
                    ror.append(yr)
                else:
                    rol.append(0)
                    ror.append(0)
                left += sum(map(int.__mul__, fir, rol)) >> 14
                right += sum(map(int.__mul__, fir, ror)) >> 14
            if msweep:
                lv = ml.tick() if ml.sweeping else ml.level
                rv = mr.tick() if mr.sweeping else mr.level
            if mute:
                continue
            left = (left * lv) >> 15
            right = (right * rv) >> 15
            out[2 * k] = -0x8000 if left < -0x8000 else (0x7FFF if left > 0x7FFF else left)
            out[2 * k + 1] = -0x8000 if right < -0x8000 else (0x7FFF if right > 0x7FFF else right)
        self.tick += n
        return out


# ------------------------------------------------------------------------------------------------ streams

def read_register_stream(data):
    """CVHDmods' .registers layout: little-endian u32 triples (sample clock, register offset, value)."""
    if len(data) % 12:
        raise ValueError("a register stream is a whole number of 12-byte writes")
    return [struct.unpack_from("<III", data, i) for i in range(0, len(data), 12)]


def pack_register_stream(writes):
    return b"".join(struct.pack("<III", *w) for w in writes)


def render_stream(ram, writes, end, chunk=4096):
    """A RAM image and (clock, register, value) writes (clock = 44.1 kHz sample index, stable-sorted) -> PCM16 LE.

    Writes at clock c act before sample c is produced; the output has `end` stereo frames. `end` is capped at
    MAX_STREAM_FRAMES (20 s); writes after `end` are dropped (they could not be heard), so no clock ever makes the
    render longer than `end`. chunk: frames rendered per SPU call (> 0). A negative `end`, or `writes` that is not
    an iterable of writes, is a ValueError.
    """
    end = _int(end, "stream end")
    if end < 0:
        raise ValueError("stream end must be >= 0 frames (got %d)" % end)
    end = min(end, MAX_STREAM_FRAMES)
    chunk = _int(chunk, "chunk")
    if chunk <= 0:
        raise ValueError("chunk must be at least 1 frame (got %d)" % chunk)
    try:
        writes = iter(writes)
    except TypeError:
        raise ValueError("writes must be an iterable of (clock, register, value), not %s"
                         % type(writes).__name__) from None
    clean = []
    for w in writes:
        try:
            c, reg, value = w
        except (TypeError, ValueError):
            raise ValueError("a register write is (clock, register, value), got %r" % (w,)) from None
        c = _int(c, "write clock")
        if c <= end:
            clean.append((c, _int(reg, "SPU register"), _int(value, "SPU register value")))
    spu = Spu(ram)
    pcm = array("h")
    clock = 0
    for c, reg, value in sorted(clean, key=lambda w: w[0]):
        while clock < c:
            m = min(chunk, c - clock)
            pcm.extend(spu.run(m))
            clock += m
        spu.write(reg, value)
    while clock < end:
        m = min(chunk, end - clock)
        pcm.extend(spu.run(m))
        clock += m
    return _le_bytes(pcm)


def _le_bytes(pcm):
    import sys
    if sys.byteorder != "little":
        pcm = array("h", pcm)
        pcm.byteswap()
    return pcm.tobytes()


def voice_volumes(volume, pan):
    """CVHDmods' pan law: volume 0..127, pan 0..127 (64 = centre) -> (VOLL, VOLR) register values (max 3FFFh)."""
    pan = max(0, min(127, pan))
    volume = max(0, min(127, volume))   # (raw VAB volume bytes above 127 would set the register's sweep bit)
    left = (volume * min(64, 127 - pan) * 0x3FFF) // (127 * 64)
    right = (volume * min(64, pan) * 0x3FFF) // (127 * 64)
    return left, right


def tone_volume(event_volume, program, tone):
    """Event volume x program volume x tone volume, each /128 (integer), as CVHDmods combines them."""
    return (((event_volume * program.volume) >> 7) * tone.volume) >> 7


def vab_event_stream(events, vab, pitch=note_to_pitch, base=VAB_BASE, rate=RATE, pairs=2, tones_per_event=2):
    """Sound events -> (register writes, voice report, tail clock), laid out as CVHDmods' audio builders do.

    events: dicts with tick (60 Hz), prog, tone (first tone index), note, volume (0..127, already scaled by the
    sound-table row), in tick order (voice groups are handed out in list order, assuming each event starts no
    earlier than the ones before it). Each event keys up to `tones_per_event` consecutive tones of its program on
    one voice group: group g (0..pairs-1) owns voices g*tones_per_event .. g*tones_per_event + tones_per_event - 1
    (with the default 2 tones, voices 2g and 2g+1: a pair), tone j of the event on voice g*tones_per_event + j. A
    group is reused once its estimated end has passed, else the one ending first.
    Tones with no sample (VAG 0) or zero volume are skipped. pitch(center, fine, note) -> pitch register (clamped
    1..3FFFh). The stream starts with MVOL 1FFFh (half) and ATTR C000h (enable, unmute, reverb off): a dry render.
    pairs >= 1 and tones_per_event >= 1, with pairs x tones_per_event voices at most 24. tick (>= 0), prog, note,
    tone (>= 0) and volume (0..127) must be integers, and a tick may not start past MAX_STREAM_FRAMES; an unknown
    program, or a tone index past the program's tones, raises VabError. base: where the VB sits in SPU RAM
    (a multiple of 8, 0 <= base < 512 KiB).
    """
    pairs = _int(pairs, "pairs")
    tones_per_event = _int(tones_per_event, "tones_per_event")
    rate = _int(rate, "rate")
    base = _check_base(base)
    if pairs < 1 or tones_per_event < 1:
        raise ValueError("pairs and tones_per_event must be at least 1 (got %d, %d)" % (pairs, tones_per_event))
    if pairs * tones_per_event > VOICES:
        raise ValueError("%d voice pairs x %d tones need %d voices; the SPU has %d"
                         % (pairs, tones_per_event, pairs * tones_per_event, VOICES))
    if rate <= 0:
        raise ValueError("rate must be positive")
    writes = [(0, R_MVOLL, 0x1FFF), (0, R_MVOLR, 0x1FFF), (0, R_ATTR, 0xC000)]
    report, pair_ends, tail = [], [0] * pairs, 0
    for k, e in enumerate(events):
        try:
            ev = {f: e[f] for f in ("tick", "prog", "tone", "note", "volume")}
        except (KeyError, TypeError) as x:
            raise ValueError("sound event %d needs tick, prog, tone, note and volume (%s missing)" % (k, x)) from None
        tick, tone_at = _int(ev["tick"], "event tick"), _int(ev["tone"], "event tone")
        note, volume = _int(ev["note"], "event note"), _int(ev["volume"], "event volume")
        if tick < 0 or tone_at < 0 or not 0 <= volume <= 127:
            raise ValueError("sound event %d: tick and tone must be >= 0 and volume 0..127 (got %d, %d, %d)"
                             % (k, tick, tone_at, volume))
        prog = vab.program(_int(ev["prog"], "event program"))
        if tone_at >= len(prog.tones):
            raise VabError("sound event %d: program %d has %d tone(s), no tone %d"
                           % (k, prog.index, len(prog.tones), tone_at))
        start = (tick * rate * 2 + 60) // 120            # tick * rate / 60, rounded half up, in integers
        if start > MAX_STREAM_FRAMES:
            raise ValueError("sound event %d: tick %d starts at frame %d, past the %d-frame stream limit"
                             % (k, tick, start, MAX_STREAM_FRAMES))
        pair = next((i for i, t in enumerate(pair_ends) if t <= start),
                    min(range(pairs), key=lambda i: pair_ends[i]))
        pair_end = start
        for j, t in enumerate(prog.tones[tone_at:tone_at + tones_per_event]):
            if not t.vag or not t.volume:
                continue
            offset, size = vab.slice(t.vag)
            voice = pair * tones_per_event + j
            at = voice * 16
            p = max(1, min(0x3FFF, _int(pitch(t.center, t.fine, note), "pitch")))
            vol = tone_volume(volume, prog, t)
            left, right = voice_volumes(vol, t.pan + prog.pan - 64)
            for reg, value in ((V_VOLL, left), (V_VOLR, right), (V_PITCH, p), (V_SSA, (base + offset) // 8),
                               (V_ADSR1, t.adsr1), (V_ADSR2, t.adsr2)):
                writes.append((start, at + reg, value))
            writes.append((start, R_KON0 if voice < 16 else R_KON1, 1 << (voice & 15)))
            duration = round((size // 16) * 28 * 4096 / p)
            pair_end = max(pair_end, start + duration)
            report.append(dict(event=dict(e), voice=voice, program=prog.index, tone=t.index, vag=t.vag, pitch=p,
                               volume=(left, right), sample_offset=offset, sample_bytes=size, start_frame=start,
                               estimated_frames=duration))
        pair_ends[pair] = pair_end
        tail = max(tail, pair_end)
    writes.sort(key=lambda w: w[0])
    return writes, report, tail


def stream_end(tail, rate=RATE):
    """How long CVHDmods renders a stream: tail + 2 s, at least 3 s, at most 20 s."""
    return min(rate * 20, max(tail + rate * 2, rate * 3))


def _check_base(base):
    """A VB load address in SPU RAM: an integer multiple of 8, 0 <= base < 512 KiB, else ValueError."""
    base = _int(base, "SPU RAM base")
    if not 0 <= base < RAM_SIZE:
        raise ValueError("SPU RAM base must be 0..0x%X (got %d)" % (RAM_SIZE - 1, base))
    if base % 8:   # (SPU addresses are in 8-byte units: an unaligned VB would decode one block off)
        raise ValueError("SPU RAM base must be a multiple of 8 (got 0x%X)" % base)
    return base


def vab_ram(vb, base=VAB_BASE):
    """A 512 KiB SPU RAM image with a VB's samples at `base` (a multiple of 8, 0 <= base < 512 KiB; the VB must fit)."""
    base = _check_base(base)
    vb = _bytes(vb, "VB")
    ram = bytearray(RAM_SIZE)
    if base + len(vb) > RAM_SIZE:
        raise ValueError("VB does not fit in SPU RAM at 0x%X" % base)
    ram[base:base + len(vb)] = vb
    return ram


# ------------------------------------------------------------------------------------------------ one tone

class ToneRender:
    __slots__ = ("pcm", "frames", "peak", "pitch", "key_off", "ended", "voice_left", "voice_right")

    def __repr__(self):
        return "ToneRender(%d frames, peak %d, pitch %04X, key off %s, ended %s)" % (
            self.frames, self.peak, self.pitch, self.key_off, self.ended)


def render_tone(vab, tone, note, hold, volume=127, pan=None, pitch=None, base=VAB_BASE, main_volume=0x3FFF,
                max_frames=RATE * 30, chunk=512):
    """Render one VAB tone at `note`: key on, hold `hold` frames (44.1 kHz), key off, run until the release ends.

    tone: a Tone from vab.programs[p].tones. volume: event volume 0..127 (x program x tone volume); pan: None = the
    tone's and program's pan. pitch: a pitch register value to use instead of note_to_pitch; like the computed one it
    is clamped to 1..3FFFh, and ToneRender.pitch reports the value used. base: where the VB goes in SPU RAM (an
    integer multiple of 8, 0 <= base < 512 KiB, with the whole VB fitting). The render stops when the voice is silent for good
    (release done, or an end+mute block before key off) or at max_frames (capped at MAX_TONE_FRAMES). chunk: frames
    per SPU call (> 0). An unknown program or sample, or a placeholder tone (VAG 0, no sample), raises VabError.
    -> ToneRender (pcm: little-endian stereo PCM16 bytes).
    """
    hold = _int(hold, "hold")
    max_frames = min(_int(max_frames, "max_frames"), MAX_TONE_FRAMES)
    chunk = _int(chunk, "chunk")
    if chunk <= 0:
        raise ValueError("chunk must be at least 1 frame (got %d)" % chunk)
    volume = _int(volume, "volume")
    if not 0 <= volume <= 127:
        raise ValueError("volume must be 0..127 (got %d)" % volume)
    base = _check_base(base)
    prog = vab.program(tone.program)
    if not tone.vag:
        raise VabError("program %d tone %d is a placeholder (VAG 0): it has no sample to render"
                       % (tone.program, tone.slot))
    offset, _size = vab.slice(tone.vag)
    if base + len(vab.body) > RAM_SIZE:
        raise ValueError("the VB (0x%X bytes) does not fit in SPU RAM at base 0x%X" % (len(vab.body), base))
    spu = Spu(vab_ram(vab.body, base))
    p = max(1, min(0x3FFF, _int(pitch, "pitch") if pitch is not None
                   else note_to_pitch(tone.center, tone.fine, note)))
    vol = tone_volume(volume, prog, tone)
    left, right = voice_volumes(vol, (tone.pan + prog.pan - 64) if pan is None else _int(pan, "pan"))
    for reg, value in ((R_MVOLL, main_volume), (R_MVOLR, main_volume), (R_ATTR, 0xC000), (V_VOLL, left),
                       (V_VOLR, right), (V_PITCH, p), (V_SSA, (base + offset) // 8), (V_ADSR1, tone.adsr1),
                       (V_ADSR2, tone.adsr2), (R_KON0, 1)):
        spu.write(reg, value)
    pcm = array("h")
    frames, key_off, ended = 0, None, False
    v = spu.voices[0]
    while frames < max_frames:
        if v.phase == OFF:
            ended = True
            break
        if key_off is None and frames >= hold:
            spu.write(R_KOF0, 1)
            key_off = frames
        m = min(chunk, max_frames - frames, (hold - frames) if key_off is None else chunk)
        pcm.extend(spu.run(m))
        frames += m
    r = ToneRender()
    r.pcm, r.frames, r.pitch, r.key_off, r.ended = _le_bytes(pcm), frames, p, key_off, ended
    r.peak = max((abs(x) for x in pcm), default=0)
    r.voice_left, r.voice_right = left, right
    return r


# ------------------------------------------------------------------------------------------------ finishing

def pcm_peak(pcm_le):
    a = array("h")
    a.frombytes(pcm_le)
    _swap_if_big(a)
    return max((abs(x) for x in a), default=0)


def _swap_if_big(a):
    import sys
    if sys.byteorder != "little":
        a.byteswap()


def trim_render(pcm_le, rate=RATE, threshold=2, keep=None, sound=""):
    """CVHDmods' trim rule: cut after the last stereo frame louder than `threshold`, keeping 20 ms.

    Refuses a silent render and one still sounding in its last quarter second (a loop or an envelope that never ends).
    rate (> 0), threshold and keep (None or >= 0) must be integers. -> (trimmed little-endian PCM16 bytes, frames,
    peak).
    """
    rate, threshold = _int(rate, "rate"), _int(threshold, "threshold")
    if rate <= 0:
        raise ValueError("rate must be positive (got %d)" % rate)
    if keep is not None:
        keep = _int(keep, "keep")
        if keep < 0:
            raise ValueError("keep must be >= 0 frames (got %d)" % keep)
    a = array("h")
    a.frombytes(_bytes(pcm_le, "PCM"))
    _swap_if_big(a)
    if len(a) % 2:
        raise ValueError("stereo PCM has an even number of samples")
    total = len(a) // 2
    last = None
    for i in range(total - 1, -1, -1):
        if abs(a[2 * i]) > threshold or abs(a[2 * i + 1]) > threshold:
            last = i
            break
    if last is None:
        raise ValueError("silent render %s" % sound)
    if last >= total - rate // 4:
        raise ValueError("render %s does not end (still sounding at the end)" % sound)
    frames = min(total, last + 1 + (rate // 50 if keep is None else keep))
    del a[2 * frames:]
    peak = max((abs(x) for x in a), default=0)
    out = array("h", a)
    import sys
    if sys.byteorder != "little":
        out.byteswap()
    return out.tobytes(), frames, peak


def wav_bytes(pcm_le, rate=RATE, channels=2):
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        w.writeframes(pcm_le)
    return bio.getvalue()


def to_big_endian(pcm_le):
    a = array("h")
    a.frombytes(pcm_le)
    import sys
    if sys.byteorder == "little":
        a.byteswap()
    return a.tobytes()


# the game's distance attenuation block every native effect carries (five Distance curves of DHD_Sound.xgs)
DISTANCE_RPC = bytes.fromhex("0017050000021f0000023f0000025f0000027f0000029f")


def effect_banks(name, clips, rate=RATE, channels=2, rpc=DISTANCE_RPC, build_time=(0, 0)):
    """XACT banks for rendered effects: one simple sound and one single-sound cue per clip.

    clips: dicts with cue (name), pcm (little-endian PCM16 bytes, `channels` interleaved), category (9 effects,
    30 voices), volume (XACT volume byte). Cues allow one instance (a replay restarts it), like SotN's sounds.
    -> (xsb bytes, xwb bytes), built with hodlib.xact.
    """
    from . import xact
    try:
        clips = list(clips)
    except TypeError:
        raise ValueError("effect_banks: clips must be a list of dicts, not %s" % type(clips).__name__) from None
    if not clips:
        raise ValueError("effect_banks needs at least one clip")
    rate, channels = _int(rate, "rate"), _int(channels, "channels")
    if rate <= 0 or channels <= 0:
        raise ValueError("effect_banks: rate and channels must be positive (got %d, %d)" % (rate, channels))
    frame = 2 * channels
    for i, c in enumerate(clips):
        if not isinstance(c, dict):
            raise ValueError("effect_banks: clip %d is a %s, not a dict" % (i, type(c).__name__))
        for key in ("cue", "pcm"):
            if key not in c:
                raise ValueError("effect_banks: clip %d has no %r" % (i, key))
        if not isinstance(c["cue"], str):
            raise ValueError("effect_banks: clip %d's cue must be a name (str), not %s" % (i, type(c["cue"]).__name__))
        if not isinstance(c["pcm"], (bytes, bytearray, memoryview)):
            raise ValueError("effect_banks: clip %d (%s): pcm must be bytes, not %s"
                             % (i, c["cue"], type(c["pcm"]).__name__))
        n = len(c["pcm"])
        if n % frame:
            raise ValueError("clip %d (%s): %d bytes of PCM is not a whole number of %d-channel 16-bit frames "
                             "(%s length)" % (i, c.get("cue", "?"), n, channels, "odd" if n % 2 else "uneven"))
    entries, sounds, cues = [], [], []
    for i, c in enumerate(clips):
        data = to_big_endian(c["pcm"])
        frames = len(data) // (2 * channels)
        entries.append(xact.WaveEntry(xact.MiniFormat.pcm(channels, rate), data, frames))
        sounds.append(xact.Sound(0x02 if rpc else 0, c.get("category", 9), c.get("volume", 68), 0, 255,
                                 track=i, wavebank=0, rpc=rpc))
        cues.append(xact.Cue(c["cue"], i, flags=0x04, transition=0xFFFFFFFF, instance_limit=1,
                             instance_flags=0x10))
    xwb = xact.write_wavebank(xact.WaveBank(name, entries, flags=0, build_time=build_time))
    xsb = xact.write_soundbank(xact.SoundBank(name, [name], sounds, cues, build_time=build_time))
    return xsb, xwb
