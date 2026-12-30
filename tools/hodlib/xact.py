"""XACT3 content version 46 banks as HoD ships them (Xbox 360, big-endian): .xwb wave banks and .xsb sound banks.

Wave bank (.xwb), header version 44:
  0x00 'DNBW' (WBND read big-endian)   0x04 u32 content version 46   0x08 u32 header version 44
  0x0C 5 x (u32 offset, u32 length) segments: bank data, entry metadata, seek tables, entry names, wave data
       (an absent segment is offset 0, length 0 for names; offset=end of the previous one, length 0 otherwise)
  bank data (0x60): u32 flags (type 0 in-memory / 1 streaming | 0x10000 entry names | 0x20000 compact |
       0x40000 sync disabled | 0x80000 seek tables), u32 entry count, char name[64], u32 metadata element size (0x18),
       u32 name element size (0x40), u32 alignment (0x800), u32 compact format, FILETIME build time (u32 lo, u32 hi)
  entry (0x18): u32 flags:4 (low bits) | duration in samples:28 (high bits), u32 miniformat,
       u32 play offset, u32 play length (bytes, relative to the wave data segment),
       u32 loop start, u32 loop length (samples; length 0 = loop the whole wave)
  miniformat (bitfields from the least significant bit): tag:2 (0 PCM, 1 XMA, 2 ADPCM, 3 xWMA), channels:3,
       sample rate:18, block align:8, bits:1 (PCM: 1 = 16-bit, 0 = 8-bit)
  seek tables (XMA): u32 offset per entry (into the table body), then per entry u32 count + count x u32
       cumulative decoded samples at the end of each 64 KiB XMA block
  wave data starts at a multiple of the alignment; each wave starts aligned and the segment is padded to it.

Sound bank (.xsb), header version 43:
  0x00 'KBDS'  0x04 u16 content version 46  0x06 u16 header version 43
  0x08 u16 FCS-16 of bytes 0x12..end (init/xor 0xFFFF), stored little-endian
  0x0A FILETIME (u32 lo, u32 hi)   0x12 u8 platform (3 = Xbox 360)
  0x13 u16 simple cues  0x15 u16 complex cues  0x17 u16 ?  0x19 u16 cue hash buckets (max(16, cues) as shipped)
  0x1B u8 wave banks  0x1C u16 sounds  0x1E u16 ?  0x20 u16 cue name bytes
  0x22 u32 offsets (-1 = none): simple cues, complex cues, cue names, ?, variation tables, ?, wave bank names,
       cue hash table, cue hash entries, sounds;  0x4A char name[64]
  Shipped section order: header, wave bank names (64 bytes each), sounds, simple cues, complex cues, variation tables,
  hash table, hash entries, cue names.
  simple cue (5): u8 flags, u32 sound offset
  complex cue (15): u8 flags (4 = single sound), u32 sound offset or variation table offset, u32 transition table
       offset (0 / -1), u8 instance limit, u16 fade in, u16 fade out, u8 instance flags
  hash: u16 bucket heads (cue index, 0xFFFF = empty), then per cue u32 name offset + u16 next cue in the bucket.
       The hash function is not identified (it is not FNV, CRC or a plain polynomial); banks built here point every
       bucket at one chain through all cues, so any bucket a lookup lands on still finds the name by comparison.
  sound: u8 flags (1 complex, 0x0E RPC, 0x10 DSP), u16 category, u8 volume, s16 pitch, u8 priority, u16 record size;
       simple: u16 track, u8 wave bank;  complex: u8 clip count;  then u16-length RPC / DSP blocks;
       clip (9): u8 volume, u32 absolute event list offset, u16 filter, u16 filter frequency
       event list: u8 count, events of u32 info (type:5 from the LSB, timestamp ms:16, rest), u16 random offset,
       payload; PlayWave (type 1, 10 bytes): u8 ?, u8 flags, u16 track, u8 wave bank, u8 loop count (255 = forever),
       u16 pan angle, u16 pan arc.  Event lists live inside the sound record.
  variation table: u16 flags (entry type = flags >> 3 & 7), u16 count, u8, u16, u8, entries
       (type 0: u16 track, u8 bank, u8 wmin, u8 wmax; 1: u32 sound, u8 wmin, u8 wmax; 3: u32 sound, f32, f32, u32;
       4: u16 track, u8 bank).

Engine facts (static RE of the statically linked XACT, see sub_825D50B0): tag 1 builds an XMA2 voice, tag 3 xWMA,
tags 0 and 2 both build a WAVE_FORMAT_PCM voice (8/16-bit from the bits flag), so ADPCM is not decoded on this build.
"""
import struct

WB_MAGIC = b"DNBW"
SB_MAGIC = b"KBDS"
VERSION = 46
TAG_PCM, TAG_XMA, TAG_ADPCM, TAG_WMA = 0, 1, 2, 3
TAG_NAMES = {0: "PCM", 1: "XMA", 2: "ADPCM", 3: "xWMA"}
WBF_STREAMING, WBF_ENTRYNAMES, WBF_COMPACT, WBF_SYNC_DISABLED, WBF_SEEKTABLES = 1, 0x10000, 0x20000, 0x40000, 0x80000
NONE = 0xFFFFFFFF


def _align(n, a):
    return (n + a - 1) // a * a


def _cstr(b, o, n=None):
    raw = b[o:o + n] if n else b[o:b.index(b"\0", o)]
    return raw.split(b"\0", 1)[0].decode("ascii")


def fcs16(data):
    h = 0xFFFF
    for c in data:
        h ^= c
        for _ in range(8):
            h = (h >> 1) ^ 0x8408 if h & 1 else h >> 1
    return h ^ 0xFFFF


# ---------------------------------------------------------------------------------------------- wave banks

class MiniFormat:
    def __init__(self, tag, channels, rate, align, bits16):
        self.tag, self.channels, self.rate, self.align, self.bits16 = tag, channels, rate, align, bits16

    @classmethod
    def from_u32(cls, v):
        return cls(v & 3, v >> 2 & 7, v >> 5 & 0x3FFFF, v >> 23 & 0xFF, v >> 31 & 1)

    @classmethod
    def pcm(cls, channels, rate, bits=16):
        return cls(TAG_PCM, channels, rate, channels * bits // 8, 1 if bits == 16 else 0)

    def to_u32(self):
        if not (0 <= self.channels < 8 and 0 <= self.rate < 1 << 18 and 0 <= self.align < 256):
            raise ValueError("format out of miniformat range: %r" % self)
        return self.tag | self.channels << 2 | self.rate << 5 | self.align << 23 | self.bits16 << 31

    def __repr__(self):
        return "%s %dch %dHz align %d%s" % (TAG_NAMES[self.tag], self.channels, self.rate, self.align,
                                           (" %d-bit" % (16 if self.bits16 else 8)) if self.tag == TAG_PCM else "")


class WaveEntry:
    def __init__(self, fmt, data, duration, loop_start=0, loop_length=0, flags=0, play_offset=None, seek=None,
                 name=None):
        self.fmt, self.data, self.duration = fmt, data, duration
        self.loop_start, self.loop_length, self.flags = loop_start, loop_length, flags
        self.play_offset = play_offset      # as read; recomputed on write
        self.seek = seek                    # XMA seek table (list of cumulative samples) or None
        self.name = name

    def pcm_samples(self):
        """PCM entry -> numpy int16/uint8 array shaped (frames, channels) (big-endian 16-bit on the 360)."""
        import numpy as np
        if self.fmt.tag != TAG_PCM:
            raise ValueError("entry is %s, not PCM" % TAG_NAMES[self.fmt.tag])
        if not self.fmt.channels:
            raise ValueError("damaged PCM entry (no channels)")
        dt = np.dtype(">i2") if self.fmt.bits16 else np.uint8
        a = np.frombuffer(self.data, dt)
        return a[:a.size - a.size % self.fmt.channels].reshape(-1, self.fmt.channels)


class WaveBank:
    def __init__(self, name, entries, flags=0, alignment=0x800, build_time=(0, 0), compact_format=0,
                 header_version=44, meta_size=0x18, name_size=0x40, version=VERSION):
        self.name, self.entries, self.flags, self.alignment = name, entries, flags, alignment
        self.build_time, self.compact_format = build_time, compact_format
        self.header_version, self.meta_size, self.name_size, self.version = header_version, meta_size, name_size, version


MAX_ENTRIES = 4096   # (HoD's banks hold 1 to a few hundred waves)


def read_wavebank(blob):
    if blob[:4] != WB_MAGIC:
        raise ValueError("not an XACT wave bank (magic %r)" % blob[:4])
    version, header_version = struct.unpack_from(">II", blob, 4)
    if version != VERSION:
        raise ValueError("wave bank content version %d, expected %d" % (version, VERSION))
    segs = [struct.unpack_from(">II", blob, 0x0C + 8 * i) for i in range(5)]
    o = segs[0][0]
    flags, count = struct.unpack_from(">II", blob, o)
    name = _cstr(blob, o + 8, 64)
    meta_size, name_size, alignment, compact = struct.unpack_from(">IIII", blob, o + 0x48)
    build_time = struct.unpack_from(">II", blob, o + 0x58)
    if flags & WBF_COMPACT:
        raise ValueError("compact wave banks are not used by HoD")
    # (a bank from elsewhere: its counts and offsets must fit the file, or a tiny bank could make this hold gigabytes)
    if meta_size < 0x18 or count > MAX_ENTRIES or segs[1][1] < meta_size * count:
        raise ValueError("damaged wave bank (%d entries)" % count)
    data_off, data_len = segs[4]
    if data_off + data_len > len(blob):
        raise ValueError("damaged wave bank (its data runs past the file)")
    if flags & WBF_ENTRYNAMES and not (1 <= name_size <= 0x100 and segs[3][0] + name_size * count <= len(blob)):
        raise ValueError("damaged wave bank (its entry names)")
    entries, total = [], 0
    for i in range(count):
        fd, fmt, poff, plen, lstart, llen = struct.unpack_from(">6I", blob, segs[1][0] + meta_size * i)
        total += plen
        if poff + plen > data_len or total > data_len:
            raise ValueError("damaged wave bank (entry %d lies outside its data)" % i)
        e = WaveEntry(MiniFormat.from_u32(fmt), blob[data_off + poff:data_off + poff + plen], fd >> 4,
                      lstart, llen, fd & 0xF, poff)
        if flags & WBF_ENTRYNAMES:
            e.name = _cstr(blob, segs[3][0] + name_size * i, name_size)
        entries.append(e)
    if flags & WBF_SEEKTABLES and segs[2][1]:   # (XACT writes the flag with an empty table for PCM banks)
        base, seg_len = segs[2]
        body = base + 4 * count
        seen = 0
        if 4 * count > seg_len or base + seg_len > len(blob):
            raise ValueError("damaged wave bank (its seek tables)")
        for i, e in enumerate(entries):
            off = struct.unpack_from(">I", blob, base + 4 * i)[0]
            if off == NONE:
                continue
            if body + off + 4 > base + seg_len:
                raise ValueError("damaged wave bank (a seek table lies outside its segment)")
            n = struct.unpack_from(">I", blob, body + off)[0]
            seen += n
            if body + off + 4 + 4 * n > base + seg_len or seen * 4 > seg_len:
                raise ValueError("damaged wave bank (seek tables larger than their segment)")
            e.seek = list(struct.unpack_from(">%dI" % n, blob, body + off + 4))
    return WaveBank(name, entries, flags, alignment, build_time, compact, header_version, meta_size, name_size,
                    version)


def write_wavebank(wb):
    n = len(wb.entries)
    seek = b""
    if wb.flags & WBF_SEEKTABLES:
        offs, body = [], b""
        for e in wb.entries:
            if e.seek is None:
                offs.append(NONE)
                continue
            offs.append(len(body))
            body += struct.pack(">I%dI" % len(e.seek), len(e.seek), *e.seek)
        seek = struct.pack(">%dI" % n, *offs) + body
    names = b""
    if wb.flags & WBF_ENTRYNAMES:
        names = b"".join(e.name.encode("ascii").ljust(wb.name_size, b"\0")[:wb.name_size] for e in wb.entries)

    # wave data: every wave starts on the alignment, the segment is padded to it
    data = bytearray()
    poffs = []
    for e in wb.entries:
        data += b"\0" * (_align(len(data), wb.alignment) - len(data))
        poffs.append(len(data))
        data += e.data
    data += b"\0" * (_align(len(data), wb.alignment) - len(data))

    bank = struct.pack(">II", wb.flags, n) + wb.name.encode("ascii").ljust(64, b"\0")[:64]
    bank += struct.pack(">IIII", wb.meta_size, wb.name_size, wb.alignment, wb.compact_format)
    bank += struct.pack(">II", *wb.build_time)
    meta = b"".join(struct.pack(">6I", (e.duration << 4) | e.flags, e.fmt.to_u32(), po, len(e.data),
                                e.loop_start, e.loop_length) for e, po in zip(wb.entries, poffs))
    hdr_len = 0x0C + 5 * 8
    segs = [(hdr_len, len(bank))]
    segs.append((segs[-1][0] + segs[-1][1], len(meta)))
    segs.append((segs[-1][0] + segs[-1][1], len(seek)))
    end = segs[-1][0] + segs[-1][1]
    segs.append((end, len(names)) if names else (0, 0))
    end += len(names)
    data_off = _align(end, wb.alignment)
    segs.append((data_off, len(data)))
    out = bytearray(WB_MAGIC + struct.pack(">II", wb.version, wb.header_version))
    for s in segs:
        out += struct.pack(">II", *s)
    out += bank + meta + seek + names
    out += b"\0" * (data_off - len(out))
    out += data
    return bytes(out)


# ---------------------------------------------------------------------------------------------- sound banks

class Event:
    """One clip event. `payload` is the type-specific tail; PlayWave (type 1) fields are decoded on demand."""
    PLAY_WAVE = 1
    _PW = struct.Struct(">BBHBBHH")

    def __init__(self, info, random_offset, payload):
        self.info, self.random_offset, self.payload = info, random_offset, payload

    @property
    def type(self):
        return self.info & 0x1F

    @property
    def timestamp_ms(self):
        return self.info >> 5 & 0xFFFF

    def play_wave(self):
        """-> dict(unknown, flags, track, wavebank, loop_count, pan_angle, pan_arc) for a PlayWave event."""
        if self.type != self.PLAY_WAVE:
            raise ValueError("event type %d is not PlayWave" % self.type)
        k = ("unknown", "flags", "track", "wavebank", "loop_count", "pan_angle", "pan_arc")
        return dict(zip(k, self._PW.unpack(self.payload)))

    @classmethod
    def new_play_wave(cls, track, wavebank=0, loop_count=255, flags=0x0C, unknown=0xFF, info_high=0x100,
                      timestamp_ms=0):
        info = info_high << 21 | (timestamp_ms & 0xFFFF) << 5 | cls.PLAY_WAVE
        return cls(info, 0, cls._PW.pack(unknown, flags, track, wavebank, loop_count, 0, 0))

    def to_bytes(self):
        return struct.pack(">IH", self.info, self.random_offset) + self.payload


# payload sizes of event types whose length is known (others are only accepted as the last event of a list)
_EVENT_SIZES = {0: 2, 1: 10}


class Clip:
    def __init__(self, volume, filter_q, filter_freq, events=None, raw_events=None):
        self.volume, self.filter_q, self.filter_freq = volume, filter_q, filter_freq
        self.events = events            # list of Event, or None when the list could not be decoded
        self.raw_events = raw_events    # undecoded event list bytes (count byte included)

    def events_bytes(self):
        if self.events is None:
            return self.raw_events
        return bytes([len(self.events)]) + b"".join(e.to_bytes() for e in self.events)


def _parse_events(b):
    """Event list bytes -> list of Event, or None if a type of unknown size sits in the middle."""
    n, p, out = b[0], 1, []
    for i in range(n):
        info, rnd = struct.unpack_from(">IH", b, p)
        p += 6
        size = _EVENT_SIZES.get(info & 0x1F)
        if size is None:
            if i != n - 1:
                return None
            size = len(b) - p
        out.append(Event(info, rnd, bytes(b[p:p + size])))
        p += size
    return out if p == len(b) else None


class Sound:
    def __init__(self, flags, category, volume, pitch, priority, track=0, wavebank=0, clips=None, rpc=b"", dsp=b"",
                 trailer=b""):
        self.flags, self.category, self.volume, self.pitch, self.priority = flags, category, volume, pitch, priority
        self.track, self.wavebank = track, wavebank      # simple sounds
        self.clips = clips or []                         # complex sounds
        self.rpc, self.dsp = rpc, dsp                    # raw blocks including their u16 length
        self.trailer = trailer                           # bytes after the last event list (normally empty)

    @property
    def complex(self):
        return bool(self.flags & 1)

    def to_bytes(self, at):
        """Serialise for absolute file offset `at` (clip event offsets are absolute)."""
        head_len = 9 + (1 if self.complex else 3) + len(self.rpc) + len(self.dsp)
        body = b""
        if self.complex:
            lists = [c.events_bytes() for c in self.clips]
            pos = at + head_len + 9 * len(self.clips)
            for c, lb in zip(self.clips, lists):
                body += struct.pack(">BIHH", c.volume, pos, c.filter_q, c.filter_freq)
                pos += len(lb)
            body += b"".join(lists)
        size = head_len + len(body) + len(self.trailer)
        out = struct.pack(">BHBhBH", self.flags, self.category, self.volume, self.pitch, self.priority, size)
        out += bytes([len(self.clips)]) if self.complex else struct.pack(">HB", self.track, self.wavebank)
        return out + self.rpc + self.dsp + body + self.trailer


def _parse_sound(b, o):
    flags, cat, vol, pitch, prio, size = struct.unpack_from(">BHBhBH", b, o)
    s = Sound(flags, cat, vol, pitch, prio)
    p = o + 9
    if flags & 1:
        nclips = b[p]
        p += 1
    else:
        s.track, s.wavebank = struct.unpack_from(">HB", b, p)
        p += 3
    if flags & 0x0E:
        n = struct.unpack_from(">H", b, p)[0]
        s.rpc, p = b[p:p + n], p + n
    if flags & 0x10:
        n = struct.unpack_from(">H", b, p)[0]
        s.dsp, p = b[p:p + n], p + n
    end = o + size
    if flags & 1:
        heads = [struct.unpack_from(">BIHH", b, p + 9 * i) for i in range(nclips)]
        p += 9 * nclips
        starts = [h[1] for h in heads]
        if sorted(starts) != starts or (starts and starts[0] != p):
            raise ValueError("sound at 0x%X: event lists out of order" % o)
        bounds = starts[1:] + [end]
        for (vol_c, eo, fq, ff), stop in zip(heads, bounds):
            raw = b[eo:stop]
            evs = _parse_events(raw)
            s.clips.append(Clip(vol_c, fq, ff, evs, None if evs is not None else bytes(raw)))
        p = end
    s.trailer = bytes(b[p:end])
    return s, size


class Cue:
    def __init__(self, name, sound=None, variation=None, flags=0x04, transition=0, instance_limit=1, fade_in=0,
                 fade_out=0, instance_flags=0, simple=False):
        self.name, self.sound, self.variation, self.flags = name, sound, variation, flags
        self.transition, self.instance_limit, self.fade_in, self.fade_out = transition, instance_limit, fade_in, fade_out
        self.instance_flags, self.simple = instance_flags, simple


class VariationTable:
    _ENTRY = {0: ">HBBB", 1: ">IBB", 3: ">IffI", 4: ">HB"}

    def __init__(self, flags, u1, u2, u3, entries):
        self.flags, self.u1, self.u2, self.u3, self.entries = flags, u1, u2, u3, entries   # entries: lists

    @property
    def type(self):
        return self.flags >> 3 & 7

    def size(self):
        return 8 + struct.calcsize(self._ENTRY[self.type]) * len(self.entries)


def forget_hash(sb):
    """After a cue of a read bank was renamed, added or taken out: its cue hash table was made for the old names (the
    game looks a cue up by its name's bucket, so a renamed cue would not be found). write_soundbank then makes one
    whose every bucket visits every cue."""
    sb.hash_buckets = sb.hash_heads = sb.hash_next = None


class SoundBank:
    def __init__(self, name, wavebank_names, sounds, cues, variations=(), platform=3, build_time=(0, 0),
                 unk17=0, unk1e=0, hash_buckets=None, hash_heads=None, hash_next=None, header_version=43,
                 version=VERSION, off_unk=(NONE, NONE)):
        self.name, self.wavebank_names, self.sounds, self.cues = name, list(wavebank_names), sounds, cues
        self.variations = list(variations)
        self.platform, self.build_time, self.unk17, self.unk1e = platform, build_time, unk17, unk1e
        self.hash_buckets, self.hash_heads, self.hash_next = hash_buckets, hash_heads, hash_next
        self.header_version, self.version, self.off_unk = header_version, version, off_unk


_SB_HEAD = struct.Struct(">4sHHHII B HHHH B HHH 10I 64s")
SB_HEADER_SIZE = _SB_HEAD.size     # 0x8A


def read_soundbank(blob, check_crc=True):
    """check_crc=False: banks from older music packs whose checksum was never set (the game plays them; a bank written
    back by write_soundbank gets a correct one)."""
    if blob[:4] != SB_MAGIC:
        raise ValueError("not an XACT sound bank (magic %r)" % blob[:4])
    (_, version, hver, crc, t_lo, t_hi, platform, n_simple, n_complex, unk17, n_buckets, n_wb, n_sounds, unk1e,
     names_len, o_simple, o_complex, o_names, o_unk1, o_var, o_unk2, o_wbnames, o_hash, o_hvals, o_sounds,
     name) = _SB_HEAD.unpack_from(blob, 0)
    if version != VERSION:
        raise ValueError("sound bank content version %d, expected %d" % (version, VERSION))
    stored = crc >> 8 | (crc & 0xFF) << 8
    if check_crc and fcs16(blob[0x12:]) != stored:
        raise ValueError("sound bank checksum mismatch")
    wb_names = [_cstr(blob, o_wbnames + 64 * i, 64) for i in range(n_wb)]

    # sounds are packed back to back from o_sounds
    sounds, by_off, p = [], {}, o_sounds
    for _ in range(n_sounds):
        s, size = _parse_sound(blob, p)
        by_off[p] = len(sounds)
        sounds.append(s)
        p += size

    n_cues = n_simple + n_complex
    hvals = [struct.unpack_from(">IH", blob, o_hvals + 6 * i) for i in range(n_cues)]
    names = [_cstr(blob, off) for off, _ in hvals]
    heads = list(struct.unpack_from(">%dH" % n_buckets, blob, o_hash))

    variations, var_by_off = [], {}
    cues = []
    for i in range(n_simple):
        flags, so = struct.unpack_from(">BI", blob, o_simple + 5 * i)
        cues.append(Cue(names[i], by_off[so], flags=flags, simple=True))
    var_offs = []
    for i in range(n_complex):
        flags, a, tr, lim, fi, fo, inf = struct.unpack_from(">BIIBHHB", blob, o_complex + 15 * i)
        c = Cue(names[n_simple + i], flags=flags, transition=tr, instance_limit=lim, fade_in=fi, fade_out=fo,
                instance_flags=inf)
        if flags & 4:
            c.sound = by_off[a]
        else:
            c.variation = a
            var_offs.append(a)
        cues.append(c)
    # variation tables are packed back to back in first-use order
    p = o_var
    for vo in sorted(set(var_offs)):
        if vo != p:
            raise ValueError("variation table at 0x%X not contiguous" % vo)
        vflags, count, u1, u2, u3 = struct.unpack_from(">HHBHB", blob, vo)
        fmt = VariationTable._ENTRY.get(vflags >> 3 & 7)
        if fmt is None:
            raise ValueError("variation table type %d not supported" % (vflags >> 3 & 7))
        es = [list(struct.unpack_from(fmt, blob, vo + 8 + struct.calcsize(fmt) * k)) for k in range(count)]
        vt = VariationTable(vflags, u1, u2, u3, es)
        if vt.type in (1, 3):
            for e in vt.entries:
                e[0] = by_off[e[0]]          # sound offsets -> sound indices
        var_by_off[vo] = len(variations)
        variations.append(vt)
        p += vt.size()
    for c in cues:
        if c.variation is not None:
            c.variation = var_by_off[c.variation]
    return SoundBank(name.split(b"\0", 1)[0].decode("ascii"), wb_names, sounds, cues, variations, platform,
                     (t_lo, t_hi), unk17, unk1e, n_buckets, heads, [nx for _, nx in hvals], hver, version,
                     (o_unk1, o_unk2))


def write_soundbank(sb):
    simple = [c for c in sb.cues if c.simple]
    complex_ = [c for c in sb.cues if not c.simple]
    if sb.cues[:len(simple)] != simple:
        raise ValueError("simple cues must come before complex cues")
    n_cues = len(sb.cues)

    o_wbnames = SB_HEADER_SIZE
    o_sounds = o_wbnames + 64 * len(sb.wavebank_names)
    sound_offs, sounds_blob = [], b""
    for s in sb.sounds:
        sound_offs.append(o_sounds + len(sounds_blob))
        sounds_blob += s.to_bytes(sound_offs[-1])
    o_simple = o_sounds + len(sounds_blob)
    o_complex = o_simple + 5 * len(simple)
    o_var = o_complex + 15 * len(complex_)
    var_offs, var_blob = [], b""
    for vt in sb.variations:
        var_offs.append(o_var + len(var_blob))
        var_blob += struct.pack(">HHBHB", vt.flags, len(vt.entries), vt.u1, vt.u2, vt.u3)
        fmt = VariationTable._ENTRY[vt.type]
        for e in vt.entries:
            e = list(e)
            if vt.type in (1, 3):
                e[0] = sound_offs[e[0]]
            var_blob += struct.pack(fmt, *e)
    o_hash = o_var + len(var_blob)

    if sb.hash_heads is not None:
        buckets, heads, nexts = len(sb.hash_heads), sb.hash_heads, sb.hash_next
    else:
        # hash function unknown: every bucket starts one chain that visits every cue (lookups compare names)
        buckets = max(16, n_cues)
        heads = [0] * buckets
        nexts = list(range(1, n_cues)) + [0xFFFF]
    o_hvals = o_hash + 2 * buckets
    o_names = o_hvals + 6 * n_cues
    names_blob, name_offs = b"", []
    for c in sb.cues:
        name_offs.append(o_names + len(names_blob))
        names_blob += c.name.encode("ascii") + b"\0"

    body = b"".join(n.encode("ascii").ljust(64, b"\0")[:64] for n in sb.wavebank_names) + sounds_blob
    for c in simple:
        body += struct.pack(">BI", c.flags, sound_offs[c.sound])
    for c in complex_:
        target = sound_offs[c.sound] if c.flags & 4 else var_offs[c.variation]
        body += struct.pack(">BIIBHHB", c.flags, target, c.transition, c.instance_limit, c.fade_in, c.fade_out,
                            c.instance_flags)
    body += var_blob
    body += struct.pack(">%dH" % buckets, *heads)
    for off, nx in zip(name_offs, nexts):
        body += struct.pack(">IH", off, nx)
    body += names_blob

    head = _SB_HEAD.pack(SB_MAGIC, sb.version, sb.header_version, 0, sb.build_time[0], sb.build_time[1], sb.platform,
                         len(simple), len(complex_), sb.unk17, buckets, len(sb.wavebank_names), len(sb.sounds),
                         sb.unk1e, len(names_blob),
                         o_simple if simple else NONE, o_complex if complex_ else NONE, o_names, sb.off_unk[0],
                         o_var if sb.variations else NONE, sb.off_unk[1], o_wbnames, o_hash, o_hvals,
                         o_sounds if sb.sounds else NONE, sb.name.encode("ascii").ljust(64, b"\0")[:64])
    out = bytearray(head + body)
    crc = fcs16(out[0x12:])
    out[8:10] = bytes([crc & 0xFF, crc >> 8])
    return bytes(out)


# ---------------------------------------------------------------------------------------------- music banks

def music_soundbank(cue_name, template=None, loop_count=255, category=3, volume=None, build_time=None):
    """A one-cue BGM sound bank shaped like the shipped stage music (complex sound, one PlayWave event).

    `template`: a parsed shipped BGM SoundBank to copy category/volume/clip settings from.
    loop_count 255 loops forever (the wave entry's loop region, or the whole wave when that region is empty).
    """
    if template is not None:
        t = template.sounds[0]
        tc = t.clips[0]
        pw = tc.events[0].play_wave()
        snd = Sound(t.flags, t.category, t.volume if volume is None else volume, t.pitch, t.priority,
                    clips=[Clip(tc.volume, tc.filter_q, tc.filter_freq,
                                [Event.new_play_wave(0, 0, loop_count, pw["flags"], pw["unknown"],
                                                     tc.events[0].info >> 21)])])
        cue = template.cues[0]
        c = Cue(cue_name, 0, flags=cue.flags, transition=cue.transition, instance_limit=cue.instance_limit,
                fade_in=cue.fade_in, fade_out=cue.fade_out, instance_flags=cue.instance_flags)
        bt = build_time or template.build_time
        return SoundBank(cue_name, [cue_name], [snd], [c], platform=template.platform, build_time=bt,
                         unk17=template.unk17, unk1e=template.unk1e, header_version=template.header_version)
    snd = Sound(1, category, 0x5A if volume is None else volume, 0, 0,
                clips=[Clip(0xB4, 0x5DC0, 0x03E8, [Event.new_play_wave(0, 0, loop_count)])])
    return SoundBank(cue_name, [cue_name], [snd], [Cue(cue_name, 0)], build_time=build_time or (0, 0))


def music_wavebank(cue_name, pcm, rate, loop_start=0, loop_length=0, build_time=(0, 0)):
    """In-memory one-entry PCM wave bank. `pcm`: int16 array (frames, channels), written big-endian."""
    import numpy as np
    a = np.ascontiguousarray(pcm, dtype=">i2")
    frames, ch = a.shape
    e = WaveEntry(MiniFormat.pcm(ch, rate), a.tobytes(), frames, loop_start, loop_length)
    return WaveBank(cue_name, [e], flags=0, build_time=build_time)


def filetime_now():
    import time
    t = int(time.time() * 10_000_000) + 116444736000000000
    return (t & 0xFFFFFFFF, t >> 32)


def xma_to_riff(wb, i):
    """Wrap XMA entry `i` as an XMA2 RIFF WAVE (ffmpeg decodes these) for checking shipped music."""
    e = wb.entries[i]
    if e.fmt.tag != TAG_XMA:
        raise ValueError("entry is not XMA")
    ch = e.fmt.channels
    streams = (ch + 1) // 2
    blocks = len(e.seek) if e.seek else max(1, (len(e.data) + 0xFFFF) // 0x10000)
    fmt = struct.pack("<HHIIHHH", 0x166, ch, e.fmt.rate, e.fmt.rate * ch * 2, 2 * ch, 16, 34)
    fmt += struct.pack("<HIIIIIIIBBH", streams, 3 if ch == 2 else 4, e.duration, 0x10000, 0, e.duration,
                       e.loop_start, e.loop_length, 255 if e.loop_length else 0, 4, blocks)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(e.data)) + e.data
    return b"RIFF" + struct.pack("<I", len(body)) + body
