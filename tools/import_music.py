"""Import any audio (or MIDI) file as HoD stage music: a one-cue XACT sound bank + PCM wave bank pair.

  python tools/import_music.py SRC CUE OUT_DIR [--no-loop] [--loop-start S] [--loop-end S] [--volume-db DB]
                               [--rate 44100] [--mono] [--soundfont FILE.sf2 | --synth] [--def-pkg NN]

Writes OUT_DIR/<CUE>.xsb and OUT_DIR/<CUE>.xwb (and with --def-pkg, OUT_DIR/bgmNN_def.dat listing CUE).
A content package plays them when it contains (NN = its package number):
  data/sound/<CUE>.xsb, data/sound/<CUE>.xwb    cue <CUE> inside bank <CUE>; the name must start with "BGM_"
  data/sound/bgmNN_def.dat                      registers the cue (write_bgm_def); the stage def names it as bgm
  data/text/textresNN_<lang>.txrc               group 12, entry <text index>: the track title
How the game uses these (static RE of the guest code; formats in tools/hodlib/xact.py):
  sub_82599A20 reads <pkg>:\\data\\sound\\bgmNN_def.dat for every package with a data\\sound folder;
  each 0x24-byte record is u32 text id ((NN*4) << 24 | 0x0C << 16 | title index) + char cue[32].
  sub_82599FD8 keys the cue by FNV-1 hash and builds the bank path <pkg>:\\data\\sound\\<cue>;
  sub_825912B8 loads <path>.xsb + <path>.xwb as in-memory banks into a 16 MiB sound heap shared with the
  sound effects and voices, so keep music banks near the shipped size (largest stage BGM: 5,138,432 bytes).
Audio is PCM 16-bit big-endian (miniformat tag 0); XACT loops the wave entry's loop region (in samples)
as many times as the PlayWave event's loop count says (255 = forever).
MIDI renders through a SoundFont in toolchain/soundfonts (hodlib.soundfonts, VLC + FluidSynth) when one is
installed, else through the small built-in synthesizer below.
"""
import argparse
import json
import math
import os
import struct
import subprocess
import sys
import shutil
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hodlib import ffmpegtools, library, saveio, soundfonts, xact  # noqa: E402

ROOT = library.ROOT
# ffmpeg decodes mp3/ogg/flac/...: the player's set path, the tools' own copy (the Music tab's "Get ffmpeg"), the
# development toolchain's, one placed next to these tools, or one on PATH (hodlib/ffmpegtools.py). Looked up at each
# decode: one fetched while the editor runs is used at once.
FFMPEG = ffmpegtools.path() or os.path.join(ROOT, "ffmpeg.exe")   # (as found at start; ffmpeg_exe() looks again)


def ffmpeg_exe():
    return ffmpegtools.path()
TEMPLATE_XSB = os.path.join(library.GAME_DATA, "data", "sound", "BGM_1_1.xsb")
SOUND_HEAP = 0x1000000              # XPhysicalAlloc'd in sub_82221030, handed to sub_82590ED0
SHIPPED_BGM_MAX = 5138432           # Music_Pack_1 BGM_DLC01_05.xwb, playable on any stage
MAX_DECODE_SECONDS = 31 * 60        # (decoding stops here: no game track is near it)
SF_PREFERENCE = ("GeneralUser-GS.sf2", "FluidR3_GM.sf2", "TimGM6mb.sf2")
SHIPPED_CUES = None


def _shipped_cues():
    """Names already used by the base game and installed official DLC (cue lookups are by name hash)."""
    global SHIPPED_CUES
    if SHIPPED_CUES is None:
        names = {"BGM_%03d" % i for i in range(1, 13)}
        for d in (os.path.join(library.GAME_DATA, "data", "sound"),) + tuple(
                os.path.join(f, "data", "sound") for f in library.official_folders()):
            if os.path.isdir(d):
                names.update(os.path.splitext(f)[0].upper() for f in os.listdir(d) if f.lower().endswith(".xsb"))
        SHIPPED_CUES = names
    return SHIPPED_CUES


def check_cue_name(cue):
    if not (5 <= len(cue) <= 31) or not cue.startswith("BGM_") or not all(
            c.isascii() and (c.isalnum() or c == "_") for c in cue):
        raise ValueError("cue name must be BGM_ + letters/digits/_ , at most 31 characters (got %r)" % cue)
    if cue.upper() in _shipped_cues():
        raise ValueError("cue name %s belongs to shipped music; pick another (e.g. BGM_ED20_01)" % cue)


# ---------------------------------------------------------------------------------------------- decoding

def decode_audio(path, rate, channels):
    """Any ffmpeg-readable file -> int16 array (frames, channels). Without ffmpeg: PCM WAV only."""
    ff = ffmpeg_exe()
    if not ff:
        if path.lower().endswith(".wav"):
            return wav_without_ffmpeg(path, rate, channels)
        raise RuntimeError("importing this kind of file needs ffmpeg: get it in the Music tab (Get ffmpeg…), or put "
                           "ffmpeg.exe into %s (WAV and MIDI files work without it)" % ROOT)
    # (-t: a source longer than any game music is cut while decoding, never held whole in memory first;
    # the importers refuse what is longer than 30 minutes)
    cmd = [ff, "-hide_banner", "-v", "error", *ffmpegtools.input_args(path), "-vn", "-t", str(MAX_DECODE_SECONDS), "-f", "s16le",
           "-acodec", "pcm_s16le", "-ac", str(channels), "-ar", str(rate), "-"]
    r = subprocess.run(cmd, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("ffmpeg could not decode %s: %s" % (os.path.basename(path),
                                                              r.stderr.decode(errors="replace").strip()[-400:]))
    a = np.frombuffer(r.stdout, "<i2")
    return a[:a.size - a.size % channels].reshape(-1, channels)


def read_wav(path):
    """Minimal RIFF WAVE reader (PCM 8/16/24/32-bit and float) -> (int16 array (frames, channels), rate)."""
    with open(path, "rb") as f:
        b = f.read()
    if b[:4] != b"RIFF" or b[8:12] != b"WAVE":
        raise ValueError("not a WAV file")
    p, fmt, data = 12, None, None
    while p + 8 <= len(b):
        cid, n = b[p:p + 4], struct.unpack_from("<I", b, p + 4)[0]
        if cid == b"fmt ":
            if n < 16 or p + 24 > len(b):
                raise ValueError("that WAV file is damaged (its format is cut off)")
            fmt = struct.unpack_from("<HHIIHH", b, p + 8)
            if fmt[0] == 0xFFFE and n >= 26 and p + 34 <= len(b):   # ("extensible": the real format is in its GUID)
                fmt = struct.unpack_from("<H", b, p + 32) + fmt[1:]
        elif cid == b"data":
            data = b[p + 8:p + 8 + n]
        p += 8 + n + (n & 1)
    if fmt is None or data is None:
        raise ValueError("that WAV file is damaged (it has no %s)" % ("format" if fmt is None else "audio"))
    tag, ch, rate, _, _, bits = fmt
    if not ch or not rate:
        raise ValueError("that WAV file is damaged (%d channels at %d Hz)" % (ch, rate))
    if (tag, bits) not in ((1, 8), (1, 16), (1, 24), (1, 32), (3, 32), (3, 64)):
        raise ValueError("that kind of WAV file (format %d, %d-bit) needs ffmpeg: get it in the Music tab (Get ffmpeg…)"
                         % (tag, bits))
    data = data[:len(data) - len(data) % (bits // 8)]   # (a cut-off file: its last whole sample)
    if tag == 3:
        f = np.nan_to_num(np.frombuffer(data, "<f%d" % (bits // 8)).astype(np.float64))
        a = np.clip(np.round(f * 32768), -32768, 32767).astype(np.int16)
    elif bits == 8:
        a = (np.frombuffer(data, np.uint8).astype(np.int16) - 128) << 8
    elif bits == 16:
        a = np.frombuffer(data, "<i2")
    else:   # (24 and 32-bit: the top 16 bits, the last two bytes of each sample)
        a = np.frombuffer(np.frombuffer(data, np.uint8).reshape(-1, bits // 8)[:, -2:].tobytes(), "<i2")
    if a.size < ch:
        raise ValueError("that WAV file holds no audio")
    return a[:a.size - a.size % ch].reshape(-1, ch), rate


def wav_without_ffmpeg(path, rate, channels):
    """A PCM WAV at the wanted rate and channel count (linear resampling)."""
    a, src_rate = read_wav(path)
    a = a.astype(np.float32)
    if channels == 1 and a.shape[1] > 1:
        a = a.mean(axis=1, keepdims=True)
    elif channels == 2 and a.shape[1] == 1:
        a = np.repeat(a, 2, axis=1)
    else:
        a = a[:, :channels]
    if src_rate != rate and len(a):
        n = max(1, int(round(len(a) * rate / src_rate)))
        t = np.linspace(0, len(a) - 1, n)
        a = np.stack([np.interp(t, np.arange(len(a)), a[:, c]) for c in range(a.shape[1])], axis=1)
    return np.clip(np.round(a), -32768, 32767).astype(np.int16)


def write_wav(path, pcm, rate):
    a = np.ascontiguousarray(pcm, "<i2")
    frames, ch = a.shape
    hdr = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + a.nbytes, b"WAVE", b"fmt ", 16, 1, ch, rate,
                      rate * ch * 2, ch * 2, 16, b"data", a.nbytes)
    saveio.write_new(path, hdr + a.tobytes())


# ---------------------------------------------------------------------------------------------- MIDI

def parse_midi(blob):
    """Standard MIDI file -> [(start_s, end_s, channel, note, velocity, program, volume, pan)] sorted by start."""
    if blob[:4] != b"MThd":
        raise ValueError("not a MIDI file")
    hlen, fmt, ntrk, div = struct.unpack_from(">IHHH", blob, 4)
    if (div & 0x7FFF) == 0 or (div & 0x8000 and not div & 0xFF):
        raise ValueError("damaged MIDI file (its timing is 0)")
    p = 8 + hlen
    events = []                                  # (tick, order, kind, data...)
    for t in range(ntrk):
        while blob[p:p + 4] != b"MTrk":          # skip unknown chunks
            p += 8 + struct.unpack_from(">I", blob, p + 4)[0]
        n = struct.unpack_from(">I", blob, p + 4)[0]
        q, end, tick, status = p + 8, p + 8 + n, 0, 0
        p = end

        def vlq():
            nonlocal q
            v = 0
            while True:
                c = blob[q]
                q += 1
                v = v << 7 | c & 0x7F
                if not c & 0x80:
                    return v
        while q < end:
            tick += vlq()
            c = blob[q]
            if c & 0x80:
                status, q = c, q + 1
            if status == 0xFF:
                typ = blob[q]
                q += 1
                ln = vlq()
                if typ == 0x51 and ln == 3:
                    events.append((tick, len(events), "tempo", int.from_bytes(blob[q:q + 3], "big")))
                q += ln
                if typ == 0x2F:
                    break
            elif status in (0xF0, 0xF7):
                q += vlq()
            else:
                kind, ch = status & 0xF0, status & 0x0F
                if kind in (0xC0, 0xD0):
                    d = (blob[q],)
                    q += 1
                else:
                    d = (blob[q], blob[q + 1])
                    q += 2
                events.append((tick, len(events), kind, ch) + d)
    events.sort(key=lambda e: (e[0], e[1]))

    # ticks -> seconds through the tempo map
    if div & 0x8000:
        fps = 256 - (div >> 8)
        tick_s = lambda dt, tempo: dt / (fps * (div & 0xFF))   # noqa: E731
    else:
        tick_s = lambda dt, tempo: dt * tempo / 1e6 / div      # noqa: E731
    tempo, last_tick, now = 500000, 0, 0.0
    program, volume, pan = [0] * 16, [100] * 16, [64] * 16
    active, notes = {}, []
    for e in events:
        now += tick_s(e[0] - last_tick, tempo)
        last_tick = e[0]
        if e[2] == "tempo":
            tempo = e[3]
            continue
        kind, ch = e[2], e[3]
        if kind == 0xC0:
            program[ch] = e[4]
        elif kind == 0xB0 and e[4] == 7:
            volume[ch] = e[5]
        elif kind == 0xB0 and e[4] == 10:
            pan[ch] = e[5]
        elif kind == 0x90 and e[5] > 0:
            active.setdefault((ch, e[4]), []).append((now, e[5], program[ch], volume[ch], pan[ch]))
        elif kind == 0x80 or (kind == 0x90 and e[5] == 0):
            stack = active.get((ch, e[4]))
            if stack:
                t0, vel, prog, vol, pn = stack.pop(0)
                notes.append((t0, now, ch, e[4], vel, prog, vol, pn))
    for (ch, nt), stack in active.items():      # notes never released
        for t0, vel, prog, vol, pn in stack:
            notes.append((t0, max(now, t0 + 0.5), ch, nt, vel, prog, vol, pn))
    notes.sort()
    return notes


MAX_NOTE_SECONDS = 60


def synth_midi(blob, rate=44100, notes=None):
    """Tiny General-MIDI-ish synthesizer: square / triangle / sine voices by program, noise drums on channel 10.
    `notes`: checked_notes(blob) when the caller has them."""
    notes = notes if notes is not None else checked_notes(blob)
    release = 0.12
    total = int((max(n[1] for n in notes) + release + 0.5) * rate)
    out = np.zeros((total, 2), np.float32)
    rng = np.random.default_rng(1234)
    for t0, t1, ch, note, vel, prog, vol, pan in notes:
        i0 = int(t0 * rate)
        drum = ch == 9
        if drum:
            dur = 0.25 if note in (35, 36) else 0.06 if note in (42, 44) else 0.18
        else:
            dur = min(max(t1 - t0, 0.02), MAX_NOTE_SECONDS)   # (a held note fades long before: never gigabytes of one note)
        n = int((dur + (0 if drum else release)) * rate)
        if n <= 0 or i0 >= total:
            continue
        n = min(n, total - i0)
        t = np.arange(n, dtype=np.float32) / rate
        amp = (vel / 127.0) * (vol / 127.0) * 0.18
        if drum:
            if note in (35, 36):                                     # kick: falling sine
                f = 50 + 110 * np.exp(-t * 30)
                w = np.sin(2 * np.pi * np.cumsum(f) / rate) * 1.6
            else:
                w = rng.uniform(-1, 1, n).astype(np.float32)
                if note in (42, 44, 46, 49, 51, 57):                 # cymbals/hats: crude high-pass
                    w = np.diff(w, prepend=0) * 0.6
                elif note in (38, 40):                               # snare: noise + body
                    w = w * 0.8 + np.sin(2 * np.pi * 190 * t) * 0.5
            env = np.exp(-t * (25 if note in (42, 44) else 12))
        else:
            f = 440.0 * 2 ** ((note - 69) / 12)
            ph = (f * t) % 1.0
            if 32 <= prog <= 39 or (prog < 8 and note < 48):         # bass: triangle
                w = 4 * np.abs(ph - 0.5) - 1
            elif 40 <= prog <= 55 or 88 <= prog <= 103:              # strings / pads: soft sine
                w = np.sin(2 * np.pi * ph) + 0.25 * np.sin(4 * np.pi * ph)
            else:                                                    # leads, keys, others: square
                w = np.where(ph < 0.5, 0.6, -0.6)
            on = min(max(t1 - t0, 0.02), MAX_NOTE_SECONDS)   # (as dur above: a capped note still fades out)
            env = np.minimum(t / 0.005, 1.0) * np.where(t < on, 0.7 + 0.3 * np.exp(-t * 12),
                                                         (0.7 + 0.3 * np.exp(-on * 12))
                                                         * np.exp(-np.maximum(t - on, 0) / release * 5))
        sig = (w * env * amp).astype(np.float32)
        a = (pan / 127.0) * np.pi / 2
        out[i0:i0 + n, 0] += sig * np.cos(a)
        out[i0:i0 + n, 1] += sig * np.sin(a)
    peak = float(np.abs(out).max()) or 1.0
    out *= 0.89 / peak
    return (out * 32767).astype(np.int16)


def pick_soundfont(soundfont):
    """None: best installed SoundFont (or None); False: none; a file name: that one."""
    if soundfont is False:
        return None
    if soundfont:
        return os.path.basename(soundfont)
    have = soundfonts.installed()
    for name in SF_PREFERENCE:
        if name in have:
            return name
    return have[0] if have else None


MAX_MIDI_NOTES = 50000
MAX_NOTE_TIME = 30 * 60 * 16   # (seconds of notes in all: 30 minutes of 16 voices; about a minute to render at worst)


def checked_notes(blob):
    """parse_midi(blob), refused when it is no game music: over 30 minutes, or more notes than the built-in synth can
    render in reasonable time (a few bytes of MIDI can hold a note of hours, or tens of thousands of held notes).
    Checked before anything is rendered or allocated."""
    try:
        notes = parse_midi(blob)
    except (IndexError, struct.error, ZeroDivisionError, OverflowError) as e:
        raise ValueError("damaged MIDI file (%s)" % e)
    if not notes:
        raise ValueError("MIDI file has no notes")
    end = max(n[1] for n in notes)
    if end > 30 * 60:
        raise ValueError("that MIDI file plays for %d minutes; game music is at most 30 minutes" % (end // 60))
    if len(notes) > MAX_MIDI_NOTES or sum(min(n[1] - n[0], MAX_NOTE_SECONDS) + 0.12 for n in notes) > MAX_NOTE_TIME:
        raise ValueError("that MIDI file holds far more notes (or notes held far longer) than any game music: %d notes" % len(notes))
    return notes


def midi_seconds(blob):
    """How long a MIDI file plays (its last note's end), refused as checked_notes refuses."""
    return max(n[1] for n in checked_notes(blob))


def load_source(src_path, rate, channels, soundfont=None):
    """-> (int16 (frames, channels), how, soundfont used)."""
    if os.path.splitext(src_path)[1].lower() in (".mid", ".midi"):
        with open(src_path, "rb") as f:
            blob = f.read()
        notes = checked_notes(blob)
        sf = pick_soundfont(soundfont)
        if sf:
            with tempfile.TemporaryDirectory() as tmp:
                wav = os.path.join(tmp, "render.wav")
                soundfonts.render(os.path.abspath(src_path), sf, wav, rate=rate)
                return decode_audio(wav, rate, channels), "soundfont", sf
        pcm = synth_midi(blob, rate, notes)
        return (pcm if channels == 2 else pcm.mean(axis=1, keepdims=True).astype(np.int16)), "synth", None
    return decode_audio(src_path, rate, channels), "ffmpeg", None


# ---------------------------------------------------------------------------------------------- import

def import_track(src_path, cue_name, out_dir, loop=True, loop_start_s=None, loop_end_s=None, volume_db=0,
                 rate=44100, channels=2, soundfont=None):
    """Convert `src_path` into out_dir/<cue_name>.xsb + .xwb. Returns metadata (dict).

    loop: loop forever; the region is [loop_start_s, loop_end_s) (defaults: whole track). Audio after the loop
    end is never heard, so it is cut off. rate/channels: PCM output (lower them to fit longer music).
    soundfont: for MIDI, an installed .sf2 name, None = best installed, False = built-in synth.
    """
    check_cue_name(cue_name)
    if channels not in (1, 2) or not 8000 <= rate <= 48000:
        raise ValueError("channels must be 1 or 2 and rate 8000..48000 Hz")
    pcm, how, sf = load_source(src_path, rate, channels, soundfont)
    if not len(pcm):
        raise ValueError("%s decoded to no audio" % src_path)
    peak_in = int(np.abs(pcm.astype(np.int32)).max())
    if len(pcm) > 30 * 60 * rate:   # (decode_audio stops at 31 minutes: longer is no game music)
        raise ValueError("that track is longer than 30 minutes; make it shorter")
    clipped = 0
    if volume_db:
        volume_db = float(volume_db)
        if not (math.isfinite(volume_db) and -40 <= volume_db <= 40):
            raise ValueError("the volume gain must be between -40 and +40 dB")
        f = pcm.astype(np.float32) * (10 ** (volume_db / 20))
        clipped = int(np.count_nonzero(np.abs(f) > 32767))
        pcm = np.clip(np.round(f), -32768, 32767).astype(np.int16)

    frames = len(pcm)
    if loop:
        ls = 0 if loop_start_s is None else int(round(loop_start_s * rate))
        le = frames if loop_end_s is None else int(round(loop_end_s * rate))
        if frames < le <= frames + rate // 10:   # (set on a preview decoded elsewhere: up to 0.1 s past the end is the end)
            le = frames
        if not 0 <= ls < le <= frames:
            raise ValueError("loop region %.3f..%.3f s is outside the %.3f s track"
                             % (ls / rate, le / rate, frames / rate))
        pcm = pcm[:le]
        loop_start, loop_length, loop_count = ls, le - ls, 255
    else:
        if loop_start_s is not None or loop_end_s is not None:
            raise ValueError("loop points given with loop=False")
        loop_start, loop_length, loop_count = 0, 0, 0

    bt = xact.filetime_now()
    template = xact.read_soundbank(open(TEMPLATE_XSB, "rb").read()) if os.path.exists(TEMPLATE_XSB) else None
    sb = xact.music_soundbank(cue_name, template, loop_count=loop_count, build_time=bt)
    wb = xact.music_wavebank(cue_name, pcm, rate, loop_start, loop_length, build_time=bt)
    xsb, xwb = xact.write_soundbank(sb), xact.write_wavebank(wb)
    from hodlib import music as _music
    if len(xwb) > _music.max_track():
        raise ValueError(_music.heap_note(len(xwb), cue_name) + "; shorten the loop, lower the rate or use mono")
    os.makedirs(out_dir, exist_ok=True)
    xsb_path, xwb_path = os.path.join(out_dir, cue_name + ".xsb"), os.path.join(out_dir, cue_name + ".xwb")
    saveio.write_new(xsb_path, xsb)
    saveio.write_new(xwb_path, xwb)
    meta = {
        "cue": cue_name, "xsb": xsb_path, "xwb": xwb_path, "xsb_bytes": len(xsb), "xwb_bytes": len(xwb),
        "source": how, "soundfont": sf, "rate": rate, "channels": channels, "frames": len(pcm),
        "seconds": round(len(pcm) / rate, 3), "loop": bool(loop), "loop_start": loop_start,
        "loop_length": loop_length, "loop_start_s": round(loop_start / rate, 3),
        "loop_end_s": round((loop_start + loop_length) / rate, 3), "volume_db": volume_db,
        "peak_in": peak_in, "clipped_samples": clipped,
        "fits_shipped_budget": len(xwb) <= SHIPPED_BGM_MAX,
        "max_seconds_in_budget": round((SHIPPED_BGM_MAX - 0x800) / (rate * channels * 2), 1),
    }
    if not meta["fits_shipped_budget"]:
        meta["warning"] = _music.heap_note(len(xwb))
        meta["needs_heap_mib"] = _music.heap_needed(len(xwb))
    return meta


def write_bgm_def(names, pkg):
    """bgmNN_def.dat for package `pkg`: names = cue names, or (cue, title index) pairs.

    Each 0x24-byte record is u32 text id + char cue[32]; the text id is (pkg*4) << 24 | 0x0C << 16 | index and
    names string `index` of group 12 in the package's textresNN_<lang>.txrc (index 0 is the stage title in
    editor packages, so plain names get indices 1, 2, ...).
    """
    if not 1 <= pkg <= 63:
        raise ValueError("package number must be 1..63")
    out = b""
    for i, n in enumerate(names):
        cue, idx = (n, i + 1) if isinstance(n, str) else n
        if len(cue) > 31:
            raise ValueError("cue name %s is longer than 31 characters" % cue)
        out += struct.pack(">I32s", (pkg * 4) << 24 | 0x0C << 16 | idx, cue.encode("ascii"))
    return out


def read_bgm_def(blob):
    """-> [(pkg, text group, title index, cue)]"""
    out = []
    for o in range(0, len(blob) - 0x23, 0x24):
        tid, name = struct.unpack_from(">I32s", blob, o)
        out.append((tid >> 26, tid >> 16 & 0xFF, tid & 0xFFFF, name.split(b"\0", 1)[0].decode("ascii")))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("src")
    ap.add_argument("cue")
    ap.add_argument("out_dir")
    ap.add_argument("--no-loop", action="store_true")
    ap.add_argument("--loop-start", type=float)
    ap.add_argument("--loop-end", type=float)
    ap.add_argument("--volume-db", type=float, default=0)
    ap.add_argument("--rate", type=int, default=44100)
    ap.add_argument("--mono", action="store_true")
    ap.add_argument("--soundfont")
    ap.add_argument("--synth", action="store_true", help="MIDI: use the built-in synthesizer")
    ap.add_argument("--def-pkg", type=int, help="also write bgmNN_def.dat for this package number")
    a = ap.parse_args()
    meta = import_track(a.src, a.cue, a.out_dir, not a.no_loop, a.loop_start, a.loop_end, a.volume_db,
                        a.rate, 1 if a.mono else 2, False if a.synth else a.soundfont)
    if a.def_pkg:
        p = os.path.join(a.out_dir, "bgm%02d_def.dat" % a.def_pkg)
        saveio.write_new(p, write_bgm_def([a.cue], a.def_pkg))
        meta["bgm_def"] = p
    print(json.dumps(meta, indent=1))
    if meta.get("warning"):
        print("warning:", meta["warning"], file=sys.stderr)


if __name__ == "__main__":
    main()
