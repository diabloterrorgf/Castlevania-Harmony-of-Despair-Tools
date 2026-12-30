"""Nathan's DSS card / voice sound banks (D10: VX_NATHN, VXJ_NATHN .xsb/.xwb) from the player's own Castlevania: Circle
of the Moon (USA) ROM, for the Nathan port (CVHDmods).

Dana's builder (mods/nathan/tools/nathan_audio_assets.py, read as a reference, never run) takes 22 CotM sounds that
agbplay rendered (core/tools/cotm_extract.py sounds(): `agbplay-cli <rom> render <id>`, float32 -> PCM16, 48 kHz
stereo), trims each and writes two big-endian XACT banks of its own minimal layout. Here the sounds come from our own
m4a renderer (hodlib/gba_m4a.py: no helper program; 44.1 kHz stereo) and the banks are written in Dana's layout field
for field (wavebank(), soundbank(); byte for byte Dana's for the same PCM, rate and channel count:
test_cotm_nathan.py checks it against a transcription of Dana's functions).

Differences from Dana's banks (so their sha256s cannot match):
  - PCM: gba_m4a is a clean m4a implementation, not agbplay (acceptance by ear plus length and loudness: Q3).
  - Rate and channels: Dana's 48 kHz stereo is about 5.1 MB of the game's 16 MB sound heap. The design review
    (NATHAN_PORT.md D10) asked for mono at a lower rate (it suggested about 24 kHz); mono at 22050 Hz is our choice of
    rate: the clean 2:1 from the renderer's 44.1 kHz (a 2-tap average). CotM mixes its DirectSound at 10512 Hz, so
    those voices lose nothing; the PSG overtones of sound 352 (plant/healing summon) above 11 kHz are slightly folded
    back by the 2-tap average, which is not a sharp low-pass. rate=44100, channels=2 keeps the render as it is.
  - The trim keeps Dana's rule (frames louder than 12, 192 frames before the first, 2881 after the last at 48 kHz),
    scaled to the rate.
  - A clip can end on the reverb's residue, still above the threshold, where the render (or the trim) stops; so the
    last FADE_SECONDS (5 ms, 110 frames at 22050 Hz; the whole clip if shorter) fade linearly to 0 (the last frame
    is 0), with no step at the end. Dana's banks have no fade.
Dana's XSB has checksum 0 at 0x08 (the game loads it); kept, as the layout is Dana's.
The ROM is checked as Dana checks it (cotm_nathan.check_rom: the USA release's SHA-1) before any sound is rendered
from it; when every sound comes from `renders`, the ROM is neither checked nor used (any value will do, and an opened
GbaRom is not read).

Public:
  SOUND_IDS, LABELS                      the m4a song numbers (Dana's 22 IDS + DSS_EFFECT_IDS) and what they are
  render_clips(rom, ...)                 -> [clip dicts: id, pcm (big-endian), frames, report]
  dss_sound_banks(rom, ...)              -> ({"VX_NATHN.xsb", "VX_NATHN.xwb", "VXJ_NATHN.xsb", "VXJ_NATHN.xwb": bytes},
                                             report)
  wavebank(name, clips, rate, channels)  Dana's wave bank layout; clips: (big-endian PCM16 bytes, frames)
  soundbank(name, prefix, ids)           Dana's sound bank layout
  verify(xsb, xwb, ids, channels)        Dana's verify(), for any channel count
Standard library only (gba_m4a, cotm_nathan).
"""
import hashlib
import math
import struct
from array import array

from . import cotm_nathan, gba_m4a

__all__ = ["CotmAudioError", "SOUND_IDS", "DANA_IDS", "DSS_EFFECT_IDS", "LABELS", "category", "trim_bounds", "convert", "fade_out",
           "render_clips", "wavebank", "soundbank", "verify", "dss_sound_banks", "BANKS", "RATES", "FADE_SECONDS"]


class CotmAudioError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise CotmAudioError(what)


DANA_IDS = (101, 102, 103, 104, 105, 106, 107, 108, 120, 300, 322, 349, 350, 351, 352, 353, 354, 418, 419, 420, 421,
            422)
# CotM's DSS effect sounds Dana's port left out (2026-11-24, user: "add them"): each found as a call to CotM's sound
# function 0x08005E80 inside a DSS effect's own state code (the effect resource it loads beside it named in the label),
# and, for the Apollo pairs, timed by running the effect actors on cotm_trace's set-up. Notes: NATHAN_DSS_SOUNDS_FOUND.
DSS_EFFECT_IDS = (109, 207, 208, 224, 324, 326, 329, 331, 332)
SOUND_IDS = DANA_IDS + DSS_EFFECT_IDS
LABELS = {322: 'Apollo fire bomb explosion (CotM 080781A4)', 101: 'jump', 102: 'double jump', 103: 'landing',
          104: 'damage', 105: 'dash', 106: 'death', 107: 'whip swing', 108: 'whip spin', 120: 'slide',
          300: 'DSS activation', 349: 'Uranus levitation casting', 350: 'fire/earth/stone summon', 351: 'ice summon',
          352: 'plant/healing summon', 353: 'poison/wind summon', 354: 'lightning/dark summon',
          418: 'attack grunt 1', 419: 'attack grunt 2', 420: 'attack grunt 3', 421: 'knockback grunt 1',
          422: 'knockback grunt 2',
          109: 'Diana+Golem cast (CotM 08076F12, effect 43)', 207: 'Mars+Cockatrice held loop (CotM 080734E8)',
          208: 'Mars+Griffin charge loop (CotM 080735C4)', 224: 'Mars+Golem ground strike (CotM 08073B9C)',
          324: 'Apollo+Serpent burst / Apollo+Black Dog (CotM 080785C4, 0807B6FE)',
          326: 'Apollo+Unicorn (CotM 0807A762)', 329: 'Apollo+Manticore (CotM 08079400, 27 ticks in)',
          331: 'Apollo+Griffin, each gust (CotM 08079EDE)', 332: 'Apollo+Thunderbird, every 30 ticks (CotM 0807A2A0)'}
BANKS = (("VX_NATHN", "VX"), ("VXJ_NATHN", "VXJ"))
VOLUME = 90                                   # Dana's XACT volume byte
DANA_RATE = 48000
RENDER_RATE = gba_m4a.OUT_RATE                # 44100
RATES = {44100: 1, 22050: 2, 11025: 4}        # rate -> decimation of the 44.1 kHz render
THRESHOLD, PRE, POST = 12, 192, 2881          # Dana's trim at 48 kHz
MAX_SECONDS = 20.0
MAX_RATE = (1 << 18) - 1                      # (18 bits of the mini wave format)
FADE_SECONDS = 0.005                          # the linear fade over each clip's end


def category(sid):
    """Dana's XACT category: 23 (voice) for the grunts, damage and death, else 9 (effects)."""
    return 23 if sid >= 418 or sid in (104, 106) else 9


def _align(n, a=2048):
    return (n + a - 1) // a * a


def _as_list(v, what):
    """list(v) for any iterable (a generator too); not str/bytes; anything else is CotmAudioError."""
    _need(not isinstance(v, (str, bytes, bytearray)), "%s must be a list" % what)
    try:
        return list(v)
    except TypeError:
        raise CotmAudioError("%s must be a list, not %s" % (what, type(v).__name__)) from None


def _check_ids(ids):
    _need(isinstance(ids, (list, tuple)) and 0 < len(ids) <= 0xFFFE, "ids must be a non-empty list")
    _need(all(isinstance(i, int) and 0 <= i <= 999 for i in ids), "sound ids are 0..999")
    _need(len(set(ids)) == len(ids), "a sound id is listed twice")


def _check_format(rate, channels):
    _need(isinstance(rate, int) and 0 < rate <= MAX_RATE, "rate %r out of range" % (rate,))
    _need(channels in (1, 2), "channels must be 1 or 2")


def trim_bounds(samples, channels, rate):
    """Dana's pcm() trim on interleaved samples: (first frame kept, end frame), from the frames whose loudest channel
    is above 12, PRE frames before the first and POST after the last, both scaled from 48 kHz to rate."""
    n = len(samples) // channels
    first = last = None
    for i in range(n):
        if max(abs(samples[i * channels + c]) for c in range(channels)) > THRESHOLD:
            if first is None:
                first = i
            last = i
    _need(first is not None, "the sound is silent")
    pre = PRE * rate // DANA_RATE if rate != DANA_RATE else PRE
    post = POST * rate // DANA_RATE if rate != DANA_RATE else POST
    return max(0, first - pre), min(n, last + post)


def convert(pcm, rate, channels):
    """gba_m4a's 44.1 kHz stereo PCM16 (little-endian bytes) -> array('h') of interleaved samples at rate (44100,
    22050 or 11025: box average of 1/2/4 frames, an odd tail dropped) with channels (1: (L + R) / 2)."""
    _need(rate in RATES, "rate must be one of %s" % sorted(RATES))
    _need(channels in (1, 2), "channels must be 1 or 2")
    _need(isinstance(pcm, (bytes, bytearray, memoryview)) and len(pcm) % 4 == 0,
          "render is not whole 16-bit stereo frames")
    src = array("h")
    src.frombytes(bytes(pcm))
    if src.itemsize != 2:
        raise CotmAudioError("16-bit samples needed")
    if array("h", [1]).tobytes()[0] != 1:
        src.byteswap()
    k = RATES[rate]
    frames = len(src) // 2 // k
    out = array("h")
    for i in range(frames):
        at = 2 * i * k
        sl = sum(src[at + 2 * j] for j in range(k))
        sr = sum(src[at + 2 * j + 1] for j in range(k))
        if channels == 2:
            out.append(sl // k)
            out.append(sr // k)
        else:
            out.append((sl + sr) // (2 * k))
    return out


def fade_out(samples, channels, rate):
    """A linear fade over the last FADE_SECONDS of interleaved samples (in place; the whole clip when shorter): frame
    k of the n faded ones (0-based) is scaled by (n - 1 - k) / n, rounded toward 0, so the last frame is 0 and no
    sample grows. -> n, the frames faded."""
    frames = len(samples) // channels
    n = min(frames, max(1, round(rate * FADE_SECONDS)))
    start = frames - n
    for k in range(n):
        g = n - 1 - k
        for c in range(channels):
            i = (start + k) * channels + c
            v = samples[i]
            samples[i] = v * g // n if v >= 0 else -(-v * g // n)
    return n


def _big_endian(samples):
    a = array("h", samples)
    if array("h", [1]).tobytes()[0] == 1:
        a.byteswap()
    return a.tobytes()


def _stats(samples):
    peak = max((abs(v) for v in samples), default=0)
    rms = math.sqrt(sum(v * v for v in samples) / len(samples)) if samples else 0.0
    return (round(20 * math.log10(peak / 32768.0), 2) if peak else None,
            round(20 * math.log10(rms / 32768.0), 2) if rms else None)


def render_clips(rom, ids=SOUND_IDS, rate=22050, channels=1, renders=None, max_seconds=10.0):
    """Each sound rendered (gba_m4a), converted, trimmed (Dana's rule) and faded out (fade_out) -> [dict(id, label,
    cue_index, pcm (big-endian PCM16), frames, report)]. renders: {id: 44.1 kHz stereo little-endian PCM16} to use
    instead of rendering. rom (bytes or an opened GbaRom) is checked (cotm_nathan.check_rom) unless every sound is in
    renders; every key of renders must be one of ids. Report "audio_seconds": the length of the rendered audio (not
    gba_m4a's wall-clock "render_seconds"); "peak_dbfs" / "rms_dbfs": measured on the clip as written (after the
    trim and the fade)."""
    ids = _as_list(ids, "ids")
    _check_ids(ids)
    _need(isinstance(max_seconds, (int, float)) and 0 < max_seconds <= MAX_SECONDS, "max_seconds out of range")
    renders = renders or {}
    _need(isinstance(renders, dict), "renders must be a dict")
    extra = [k for k in renders if k not in ids]
    _need(not extra, "renders has sound(s) that are not in ids: %s" % ", ".join(repr(k) for k in extra[:8]))
    if not all(sid in renders for sid in ids):
        try:
            rom = cotm_nathan.check_rom(rom)
        except cotm_nathan.CotmNathanError as e:
            raise CotmAudioError(str(e)) from None
    clips = []
    for n, sid in enumerate(ids):
        info = {}
        if sid in renders:
            pcm = renders[sid]
            _need(isinstance(pcm, (bytes, bytearray)), "render of sound %d is not bytes" % sid)
            _need(len(pcm) % 4 == 0, "render of sound %d is not whole 16-bit stereo frames (%d bytes)"
                  % (sid, len(pcm)))
        else:
            try:
                pcm, rep = gba_m4a.render_song(rom, sid, max_seconds=max_seconds)
            except gba_m4a.M4AError as e:
                raise CotmAudioError("sound %d: %s" % (sid, e)) from None
            info = {"ended": rep["ended"], "warnings": rep["warnings"], "audio_seconds": rep["seconds"]}
        samples = convert(pcm, rate, channels)
        a, b = trim_bounds(samples, channels, rate)
        kept = samples[a * channels:b * channels]
        faded = fade_out(kept, channels, rate)
        peak, rms = _stats(kept)
        data = _big_endian(kept)
        info.update({"id": sid, "label": LABELS.get(sid, ""), "render_sha256": hashlib.sha256(bytes(pcm)).hexdigest(),
                     "trim_start_samples": a, "frames": b - a, "seconds": round((b - a) / rate, 4),
                     "fade_frames": faded, "peak_dbfs": peak, "rms_dbfs": rms})
        clips.append({"id": sid, "label": info["label"], "cue_index": n, "pcm": data, "frames": b - a,
                      "report": info})
    return clips


def wavebank(name, clips, rate=DANA_RATE, channels=2):
    """nathan_audio_assets.wavebank, for any rate and channel count: clips [(big-endian PCM16 bytes, frames)], or
    (bytes, frames, loop start, loop length) with the wave's loop region in frames (romsound's "loop")."""
    _check_format(rate, channels)
    raw = name.encode("ascii") if isinstance(name, str) else b""
    _need(0 < len(raw) <= 63, "bank name length")
    clips = _as_list(clips, "clips")
    _need(clips, "a bank needs at least one clip")
    block = 2 * channels
    meta, payload = bytearray(), bytearray()
    for clip in clips:
        data, frames = clip[0], clip[1]
        loop_start, loop_len = (clip[2], clip[3]) if len(clip) > 2 else (0, 0)
        _need(isinstance(data, (bytes, bytearray)) and len(data) == frames * block and 0 < frames < (1 << 28),
              "clip size does not match its frames")
        _need(0 <= loop_start and 0 <= loop_len and loop_start + loop_len <= frames, "loop region past the clip")
        offset = _align(len(payload))
        payload.extend(bytes(offset - len(payload)))
        payload.extend(data)
        fmt = (channels << 2) | (rate << 5) | (block << 23) | (1 << 31)
        meta.extend(struct.pack(">6I", frames << 4, fmt, offset, len(data), loop_start, loop_len))
    _need(len(payload) < (1 << 32), "wave bank too large")
    bankdata = struct.pack(">II64sIIIIQ", 0, len(clips), raw, 24, 0, 2048, 0, 0)
    start = _align(52 + 96 + len(meta))
    header = b"DNBW" + struct.pack(">II", 46, 44) + struct.pack(">10I", 52, 96, 148, len(meta), 0, 0, 0, 0, start,
                                                                len(payload))
    return header + bankdata + bytes(meta) + bytes(start - 148 - len(meta)) + bytes(payload)


def soundbank(name, prefix, ids=SOUND_IDS):
    """nathan_audio_assets.soundbank: one simple sound per wave (category by category(), volume 90, wave i of bank 0),
    one simple cue per sound, cue names <prefix>_NAT_S<id>, every hash bucket left 0 with the names chained."""
    ids = _as_list(ids, "ids")
    _check_ids(ids)
    raw = name.encode("ascii") if isinstance(name, str) else b""
    _need(0 < len(raw) <= 63, "bank name length")
    _need(isinstance(prefix, str) and prefix.isalnum() and len(prefix) <= 8, "cue prefix")
    count = len(ids)
    names = [f'{prefix}_NAT_S{sid:03d}'.encode() for sid in ids]
    sound_offset = 202
    cue_offset = sound_offset + count * 12
    hash_offset = cue_offset + count * 5
    index_offset = hash_offset + 32
    name_offset = index_offset + count * 6
    sound, cue, indexes, strings = bytearray(), bytearray(), bytearray(), bytearray()
    for i, (sid, label) in enumerate(zip(ids, names)):
        sound.extend(struct.pack(">BHBhBHHB", 0, category(sid), VOLUME, 0, 255, 12, i, 0))
        cue.extend(struct.pack(">BI", 4, sound_offset + i * 12))
        indexes.extend(struct.pack(">IH", name_offset + len(strings), i + 1 if i < count - 1 else 0xFFFF))
        strings.extend(label + b"\0")
    header = bytearray(b"KBDS" + struct.pack(">HHH", 46, 43, 0) + bytes(8) + b"\x03")
    header.extend(struct.pack(">HHHHBHHH", count, 0, 0, 16, 1, count, 0, len(strings)))
    header.extend(struct.pack(">10I", cue_offset, 0xFFFFFFFF, name_offset, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 138,
                              hash_offset, index_offset, sound_offset))
    header.extend(raw.ljust(64, b"\0"))
    return bytes(header) + raw.ljust(64, b"\0") + bytes(sound) + bytes(cue) + bytes(32) + bytes(indexes) + \
        bytes(strings)


def verify(xsb, xwb, ids=SOUND_IDS, channels=2):
    """nathan_audio_assets.verify (any channel count): raises CotmAudioError on a bank Dana's check would refuse."""
    try:
        _need(xsb[:4] == b"KBDS" and xwb[:4] == b"DNBW", "not an XACT sound/wave bank pair")
        n = struct.unpack_from(">H", xsb, 19)[0]
        cue = struct.unpack_from(">I", xsb, 34)[0]
        ix = struct.unpack_from(">I", xsb, 66)[0]
        _need(n == len(ids), "cue count")
        for i in range(n):
            flags, sound = struct.unpack_from(">BI", xsb, cue + i * 5)
            waveid = struct.unpack_from(">H", xsb, sound + 9)[0]
            _need(flags == 4 and waveid == i and xsb[sound + 3] == VOLUME, "cue %d" % i)
            off, nxt = struct.unpack_from(">IH", xsb, ix + i * 6)
            _need(xsb[off:].split(b"\0")[0].endswith(str(ids[i]).encode()), "cue name %d" % i)
            _need(nxt == (i + 1 if i < n - 1 else 0xFFFF), "name chain %d" % i)
        count = struct.unpack_from(">I", xwb, 56)[0]
        _need(count == n, "wave count")
        waveoff, wavelen = struct.unpack_from(">II", xwb, 44)
        for i in range(n):
            dur, fmt, off, size, loop, loops = struct.unpack_from(">6I", xwb, 148 + i * 24)
            _need(size == (dur >> 4) * 2 * channels and off + size <= wavelen and fmt & 3 == 0 and not loops,
                  "wave %d" % i)
        _need(waveoff + wavelen == len(xwb), "wave data does not end the file")
    except struct.error as e:
        raise CotmAudioError("bank too short (%s)" % e) from None


def dss_sound_banks(rom, rate=22050, channels=1, ids=SOUND_IDS, renders=None, max_seconds=10.0):
    """The two Nathan banks (Dana's VX_NATHN / VXJ_NATHN: same waves, cue names VX_/VXJ_NAT_S<id>) ->
    ({name.xsb/.xwb: bytes}, report). rom: the ROM bytes (or an opened GbaRom); gba_m4a finds the m4a tables."""
    from . import cotm_enemy_audio as cea   # (it imports this module)
    ids = _as_list(ids, "ids")
    _check_ids(ids)
    if hasattr(rom, "read_range") and not (isinstance(renders, dict) and all(sid in renders for sid in ids)):
        rom = rom.read_range(0, rom.size)       # (not read when every sound comes from renders)
    clips = render_clips(rom, ids, rate, channels, renders, max_seconds)
    files = {}
    for name, prefix in BANKS:
        xwb = wavebank(name, [(c["pcm"], c["frames"]) for c in clips], rate, channels)
        cues = ["%s_NAT_S%03d" % (prefix, sid) for sid in ids]   # (soundbank's names; with the game's distance block)
        cats = [category(sid) for sid in ids]
        xsb = cea.soundbank(name, cues, cats, VOLUME, True)
        cea.verify(xsb, xwb, cues, cats, VOLUME, channels, True)
        files[name + ".xsb"], files[name + ".xwb"] = xsb, xwb
    heap = sum(len(b) for n, b in files.items() if n.endswith(".xwb")) // len(BANKS)
    report = {"rate": rate, "channels": channels, "banks": [b for b, _ in BANKS], "volume_byte": VOLUME,
              "cues": [dict(c["report"], cue_index=c["cue_index"], category=category(c["id"])) for c in clips],
              "wave_bank_bytes": heap, "seconds": round(sum(c["frames"] for c in clips) / rate, 3),
              "files": {n: hashlib.sha256(b).hexdigest() for n, b in sorted(files.items())}}
    return files, report
