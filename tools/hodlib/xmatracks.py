"""XMA music tracks: the compression the game's own music uses (48 kHz stereo at ~10-20x less than PCM).

The tools don't encode XMA themselves (it is Microsoft's codec); they use Microsoft's encoders: XACT from XNA Game
Studio 4.0 (which the Music tab can fetch from Microsoft when the player asks: hodlib/xnatools.py), or xma2encode
from the Xbox 360 SDK. The ways in:
  1. import_xma(): an XMA wave bank someone built with Microsoft's XNA Game Studio / XACT tools (.xwb, with or
     without its .xsb), or an XMA2 RIFF file (.xma / .wav with format 0x166) as Microsoft's xma2encode writes them.
  2. encode(): a file in any format, encoded with XACT (when it is set up) or else the player's own xma2encode.exe.
  3. older music packs (musicpack.convert): their XMA tracks are copied as they are.
Either way the track becomes a normal music-library track (projects/music/<CUE>.xsb/.xwb/.json), with an MP3 preview
(<CUE>.mp3) decoded by ffmpeg. Its sound bank is made new from a shipped stage track's (as import_music does), and the
wave bank is renamed to the cue: a bank's own names must be unique in the game, and XACT names every bank "Wave Bank".
"""
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile

from . import library, music, saveio, xact

ENCODER_FILE = os.path.join(music.ROOT, "encoder.json")
ENCODER_NAMES = ("xma2encode.exe",)
ENCODER_PLACES = (r"C:\Program Files (x86)\Microsoft Xbox 360 SDK\bin\win32",
                  r"C:\Program Files\Microsoft Xbox 360 SDK\bin\win32")
QUALITY = 60          # xma2encode's quality (1-100): what shipped music sounds like at its sizes
# XACT itself refuses an in-memory XMA wave over 8 MB ("The size of the in-memory XMA-encoded wave file exceeds 8M",
# Xact3.exe / XactBld3.exe), and the game loads music in memory: larger XMA tracks are refused here too.
XMA_MAX = 8 << 20
MAX_SECONDS = 30 * 60   # (a source longer than this is no game music: and its PCM would not fit a WAV)
MAX_INPUT = 64 << 20


class XmaError(ValueError):
    pass


def _import_music():
    """tools/import_music.py (it finds ffmpeg and decodes every kind of audio and MIDI)."""
    import sys
    tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import import_music
    return import_music


def ffmpeg_path():
    from . import ffmpegtools
    return ffmpegtools.path()


def _run(args, timeout=600):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(args, capture_output=True, timeout=timeout, creationflags=flags)


# ---------------------------------------------------------------- RIFF XMA2 <-> wave bank entries
def entry_to_riff(e):
    """An XMA wave bank entry as an XMA2 RIFF WAVE with its seek table (ffmpeg decodes these)."""
    if e.fmt.tag != xact.TAG_XMA:
        raise XmaError("not an XMA entry")
    ch = e.fmt.channels
    blocks = len(e.seek) if e.seek else max(1, (len(e.data) + 0xFFFF) // 0x10000)
    fmt = struct.pack("<HHIIHHH", 0x166, ch, e.fmt.rate, e.fmt.rate * ch * 2, 2 * ch, 16, 34)
    fmt += struct.pack("<HIIIIIIIBBH", (ch + 1) // 2, 3 if ch == 2 else 4, e.duration, 0x10000, 0, e.duration,
                       e.loop_start, e.loop_length, 255 if e.loop_length else 0, 4, blocks)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt
    if e.seek:
        seek = struct.pack(">%dI" % len(e.seek), *e.seek)
        body += b"seek" + struct.pack("<I", len(seek)) + seek
    body += b"data" + struct.pack("<I", len(e.data)) + e.data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def entry_from_riff(riff):
    """The XMA wave bank entry of an XMA2 RIFF file (xma2encode's output, or entry_to_riff's)."""
    if riff[:4] != b"RIFF" or riff[8:12] != b"WAVE":
        raise XmaError("not a RIFF WAVE file")
    chunks, p = {}, 12
    while p + 8 <= len(riff):
        cid, size = riff[p:p + 4], struct.unpack_from("<I", riff, p + 4)[0]
        chunks.setdefault(cid, riff[p + 8:p + 8 + size])
        p += 8 + size + (size & 1)
    fmt = chunks.get(b"fmt ")
    if not fmt or len(fmt) < 18:
        raise XmaError("no format in the file")
    tag, ch, rate = struct.unpack_from("<HHI", fmt, 0)
    if tag != 0x166:
        raise XmaError("this file is not XMA (format %#x): import it as ordinary audio, or encode it to XMA" % tag)
    if len(fmt) < 52:
        raise XmaError("damaged XMA2 format")
    (_streams, _mask, samples, _bpb, _pb, play_len, loop_begin, loop_len, _lc, _ver,
     blocks) = struct.unpack_from("<HIIIIIIIBBH", fmt, 18)
    data = chunks.get(b"data")
    if not data:
        raise XmaError("no audio data in the file")
    seek = None
    if b"seek" in chunks and len(chunks[b"seek"]) >= 4:
        s = chunks[b"seek"]
        if len(s) // 4 > len(data) // BLOCK_BYTES + 1:   # (one entry per 64 KiB block of audio)
            raise XmaError("the XMA file's seek table does not fit its audio (damaged file?)")
        seek = list(struct.unpack_from(">%dI" % (len(s) // 4), s))
    if not seek:
        raise XmaError("the XMA file has no seek table (the game needs one): encode it with xma2encode")
    if not 1 <= ch <= 2 or not 8000 <= rate <= 48000:
        raise XmaError("XMA music must be mono or stereo, 8-48 kHz (this one: %d channels, %d Hz)" % (ch, rate))
    _check_blocks(data, seek, _bpb)
    return xact.WaveEntry(xact.MiniFormat(xact.TAG_XMA, ch, rate, 4, 1), data, play_len or samples,
                          loop_begin, loop_len, seek=seek)


BLOCK_BYTES = 0x10000   # XMA blocks in the game's wave banks: one seek entry per 64 KiB (as every shipped bank)


def _check_blocks(data, seek, block_bytes=BLOCK_BYTES):
    want = max(1, (len(data) + BLOCK_BYTES - 1) // BLOCK_BYTES)
    if block_bytes not in (0, BLOCK_BYTES) or len(seek) != want:
        raise XmaError("this XMA uses %s-byte blocks (%d seek entries for %d bytes); the game's music uses 64 KiB "
                       "blocks: encode it again with the default block size" % (block_bytes or "?", len(seek), len(data)))
    if any(b < a for a, b in zip(seek, seek[1:])):
        raise XmaError("this XMA's seek table is damaged")


# ---------------------------------------------------------------- library tracks from XMA
def _entry_from_upload(data):
    """(entry, what it was) of an uploaded .xwb or XMA2 RIFF."""
    if data[:4] in (xact.WB_MAGIC, b"WBND"):
        try:
            wb = xact.read_wavebank(data)
        except (ValueError, struct.error) as e:
            raise XmaError("this wave bank can't be read (%s)" % e)
        if not wb.entries:
            raise XmaError("this wave bank holds no sound")
        if len(wb.entries) > 1:
            raise XmaError("this wave bank holds %d sounds: a music track's holds one (build one bank per track "
                           "in XACT)" % len(wb.entries))
        e = wb.entries[0]
        if e.fmt.tag != xact.TAG_XMA:
            raise XmaError("this wave bank's sound is %s, not XMA: in XACT, give the wave bank an XMA compression "
                           "preset and build for Xbox 360" % xact.TAG_NAMES.get(e.fmt.tag, "?"))
        if not e.seek:
            raise XmaError("this XMA wave bank has no seek table (build it with XACT's Xbox 360 settings)")
        _check_blocks(e.data, e.seek)
        return e, "XACT wave bank"
    if data[:4] == b"RIFF":
        return entry_from_riff(data), "XMA file"
    if data[:4] == xact.SB_MAGIC:
        raise XmaError("that is the sound bank (.xsb): choose the wave bank (.xwb) built with it")
    raise XmaError("not an XMA wave bank (.xwb) or XMA file (.xma)")


def _template():
    p = os.path.join(library.GAME_DATA, "data", "sound", "BGM_1_1.xsb")
    try:
        return xact.read_soundbank(open(p, "rb").read())
    except (OSError, ValueError):
        return None


def banks_for(cue, e, loop=True):
    """(xsb bytes, xwb bytes) of a music track from an XMA entry, named `cue`."""
    if not loop:
        e = xact.WaveEntry(e.fmt, e.data, e.duration, 0, 0, seek=e.seek)
    bt = xact.filetime_now()
    sb = xact.music_soundbank(cue, _template(), loop_count=255 if loop else 0, build_time=bt)
    wb = xact.WaveBank(cue, [e], flags=xact.WBF_SEEKTABLES, build_time=bt)
    return xact.write_soundbank(sb), xact.write_wavebank(wb)


def preview(cue, xwb, out_dir=None):
    """<cue>.mp3 decoded from an XMA wave bank, for the browser (None without ffmpeg)."""
    ff = ffmpeg_path()
    if not ff:
        return None
    e = xact.read_wavebank(xwb).entries[0]
    out_dir = out_dir or music.ROOT
    os.makedirs(out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="xma_")
    try:
        src = os.path.join(tmp, "in.wav")
        saveio.write_new(src, entry_to_riff(e))
        out = os.path.join(out_dir, cue + ".mp3")
        r = _run([ff, "-v", "error", "-y", "-i", src, "-c:a", "libmp3lame", "-b:a", "160k", out], timeout=300)
        if r.returncode or not os.path.exists(out):
            return None
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def save_track(cue, title, e, filename, source, loop=True, overwrite=False):
    """Write an XMA track into the music library. Returns its metadata (as music.list_tracks gives)."""
    if not music.CUE_RE.match(cue):
        raise XmaError("music names look like BGM_U_MY_SONG (letters, digits, _; at most 31 characters)")
    if cue in _import_music()._shipped_cues():
        raise XmaError("%s is the name of a shipped track; pick another title" % cue)
    if not overwrite and os.path.exists(os.path.join(music.ROOT, cue + ".json")):
        raise FileExistsError(cue)
    xsb, xwb = banks_for(cue, e, loop)
    if len(xwb) > music.max_track():
        raise XmaError(music.heap_note(len(xwb), "this track"))
    if len(e.data) > XMA_MAX:
        raise XmaError("this XMA track is %.1f MB; XMA music plays from memory only up to 8 MB (XACT's own limit): "
                       "make it shorter or encode it at a lower quality" % (len(e.data) / 1e6))
    os.makedirs(music.ROOT, exist_ok=True)
    new = music.new_folder()   # (made whole there first: a full disk leaves a replaced track as it was)
    try:
        _save_in(new, cue, title, e, filename, source, loop, xsb, xwb)
        music.put_in(new, cue)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return music.track(cue)


def _save_in(new, cue, title, e, filename, source, loop, xsb, xwb):
    """save_track's files, written into folder `new`."""
    for ext, data in ((".xsb", xsb), (".xwb", xwb)):
        with open(os.path.join(new, cue + ext), "wb") as f:
            f.write(data)
    try:
        has_preview = bool(preview(cue, xwb, new))
    except Exception:  # noqa: BLE001  (ffmpeg timed out or failed: the track itself is fine)
        has_preview = False
    if not has_preview and os.path.exists(os.path.join(new, cue + ".mp3")):   # (half a preview)
        os.remove(os.path.join(new, cue + ".mp3"))
    rate = e.fmt.rate or 1
    info = {"cue": cue, "title": title[:60], "file": os.path.basename(filename)[:80], "preset": "xma",
            "codec": "XMA", "rate": e.fmt.rate, "channels": e.fmt.channels, "seconds": round(e.duration / rate, 3),
            "loop": bool(loop and e.loop_length), "loop_start_s": round(e.loop_start / rate, 3) if loop else 0,
            "loop_end_s": round((e.loop_start + e.loop_length) / rate, 3) if loop and e.loop_length else 0,
            "bytes": len(xwb), "fits": len(xwb) <= music.STOCK_MUSIC, "source": source, "audio": music.audio_id(xwb),
            "preview": "mp3" if has_preview else "", "warning": "" if has_preview else
            "no preview (ffmpeg is missing or could not decode it): the track still plays in the game"}
    with open(os.path.join(new, cue + ".json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)


def import_xma(data, filename, title="", cue=None, loop=True, overwrite=False):
    """A library track from an XACT-built XMA wave bank (.xwb) or an XMA2 file (.xma)."""
    if len(data) > MAX_INPUT:
        raise XmaError("that file is too large for a music track")
    try:
        e, what = _entry_from_upload(data)
    except (struct.error, IndexError, KeyError) as ex:
        raise XmaError("this file is damaged (%s)" % ex)
    title = (title or os.path.splitext(os.path.basename(filename))[0]).strip()[:60] or "Track"
    cue = (cue or music.import_cue(title)).upper()
    return save_track(cue, title, e, filename, what, loop=loop, overwrite=overwrite)


# ---------------------------------------------------------------- xma2encode (installed by the player)
def encoder():
    """{"path", "found": bool, "how"}: the xma2encode.exe set here, else one found where the Xbox 360 SDK puts it."""
    try:
        with open(ENCODER_FILE, encoding="utf-8") as f:
            p = str(json.load(f).get("path") or "")
        if p and os.path.isfile(p):
            return {"path": p, "found": True, "how": "set"}
    except (OSError, ValueError, AttributeError):
        pass
    for d in ENCODER_PLACES:
        for n in ENCODER_NAMES:
            if os.path.isfile(os.path.join(d, n)):
                return {"path": os.path.join(d, n), "found": True, "how": "found"}
    w = shutil.which("xma2encode")
    if w and os.path.isabs(w) and os.path.dirname(os.path.abspath(w)) != os.getcwd():   # (never one in the working folder)
        return {"path": w, "found": True, "how": "found"}
    return {"path": "", "found": False, "how": ""}


def set_encoder(path):
    path = str(path or "").strip().strip('"')
    if path and (not os.path.isfile(path) or os.path.basename(path).lower() not in ENCODER_NAMES):
        raise XmaError("choose xma2encode.exe (it comes with Microsoft's Xbox 360 SDK; these tools can't get it for you)")
    os.makedirs(music.ROOT, exist_ok=True)
    saveio.write_whole(ENCODER_FILE, json.dumps({"path": path}).encode("utf-8"))
    return encoder()


def _wav_with_loop(pcm, rate, path, loop_start=None, loop_end=None):
    """A 16-bit WAV with a 'smpl' loop (xma2encode keeps its loop points, aligned to XMA's blocks)."""
    import numpy as np
    a = np.ascontiguousarray(pcm, dtype="<i2")
    frames, ch = a.shape
    fmt = struct.pack("<HHIIHH", 1, ch, rate, rate * ch * 2, ch * 2, 16)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt
    if loop_start is not None:
        smpl = struct.pack("<9I", 0, 0, int(1e9 / rate), 60, 0, 0, 0, 1, 0)
        smpl += struct.pack("<6I", 0, 0, int(loop_start), int(loop_end) - 1, 0, 0)
        body += b"smpl" + struct.pack("<I", len(smpl)) + smpl
    raw = a.tobytes()
    body += b"data" + struct.pack("<I", len(raw)) + raw
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(body)) + body)


def any_encoder():
    """The XMA encoder imports use: XACT (XNA Game Studio 4.0, hodlib/xnatools.py) first, else xma2encode.exe."""
    from . import xnatools
    x = xnatools.find()
    if x["found"]:
        return {"found": True, "kind": "xact", "path": x["build"]}
    e = encoder()
    return dict(e, kind="xma2encode" if e["found"] else "")


def encode(data, filename, title="", cue=None, loop=True, loop_start=None, loop_end=None, quality=QUALITY,
           overwrite=False, soundfont=None, volume_db=0):
    """Any audio (or MIDI) file -> an XMA library track, 48 kHz stereo: with XACT (XNA Game Studio 4.0) when it is set
    up here, else with the player's own xma2encode.exe."""
    enc = any_encoder()
    if not enc["found"]:
        raise XmaError("no XMA encoder is set up: Get XACT from Microsoft (in the Music tab), or give the path of "
                       "XactBld3.exe (XNA Game Studio 4.0) or xma2encode.exe (Xbox 360 SDK)")
    if len(data) > MAX_INPUT:
        raise XmaError("that file is too large")
    ext = os.path.splitext(filename)[1].lower()
    if ext not in music.AUDIO_EXT:
        raise XmaError("unsupported file type %s" % ext)
    import_music = _import_music()
    title = (title or os.path.splitext(os.path.basename(filename))[0]).strip()[:60] or "Track"
    cue = (cue or music.import_cue(title)).upper()
    if not music.CUE_RE.match(cue):
        raise XmaError("music names look like BGM_U_MY_SONG (letters, digits, _; at most 31 characters)")
    if cue in import_music._shipped_cues():
        raise XmaError("%s is the name of a shipped track; pick another title" % cue)
    if not overwrite and os.path.exists(os.path.join(music.ROOT, cue + ".json")):
        raise FileExistsError(cue)
    rate = 48000
    tmp = tempfile.mkdtemp(prefix="xmaenc_")
    try:
        src = os.path.join(tmp, "in" + ext)
        saveio.write_new(src, data)
        try:
            pcm, _how, _sf = import_music.load_source(src, rate, 2, soundfont=(False if soundfont == "synth"
                                                                              else soundfont or None))
        except (RuntimeError, ValueError) as e:   # (no ffmpeg, a damaged file)
            raise XmaError(str(e))
        frames = len(pcm)
        if frames > MAX_SECONDS * rate:
            raise XmaError("that track is longer than %d minutes; make it shorter" % (MAX_SECONDS // 60))
        clipped = 0
        if volume_db:   # (the gain set in the Music tab: the game's own music is mastered loud)
            import numpy as np
            volume_db = float(volume_db)
            if not (math.isfinite(volume_db) and -40 <= volume_db <= 40):
                raise XmaError("the volume gain must be between -40 and +40 dB")
            f = pcm.astype(np.float32) * (10 ** (volume_db / 20))
            clipped = int(np.count_nonzero(np.abs(f) > 32767))
            pcm = np.clip(np.round(f), -32768, 32767).astype(np.int16)
            del f
        ls = le = None
        if loop:
            for v in (loop_start, loop_end):
                if v is not None and not math.isfinite(float(v)):
                    raise XmaError("loop points must be numbers of seconds")
            ls = 0 if loop_start is None else int(round(float(loop_start) * rate))
            le = frames if loop_end is None else int(round(float(loop_end) * rate))
            if frames < le <= frames + rate // 10:   # (set on a preview decoded elsewhere: up to 0.1 s past the end is the end)
                le = frames
            if not 0 <= ls < le <= frames:
                raise XmaError("the loop %.2f-%.2f s is outside the %.2f s track" % (ls / rate, le / rate, frames / rate))
            pcm = pcm[:le]
        wav = os.path.join(tmp, "in.wav")
        _wav_with_loop(pcm, rate, wav, ls, le)
        if enc["kind"] == "xact":
            from . import xnatools
            try:
                e = xact.read_wavebank(xnatools.build_xma(wav, quality)).entries[0]
            except xnatools.XnaError as ex:
                raise XmaError(str(ex))
            except (ValueError, IndexError, struct.error) as ex:
                raise XmaError("XACT's wave bank can't be read (%s)" % ex)
            if e.fmt.tag != xact.TAG_XMA:
                raise XmaError("XACT built the track uncompressed, not as XMA: tell the tools' authors")
            if not e.seek:
                raise XmaError("XACT built the track without a seek table (the game needs one)")
            _check_blocks(e.data, e.seek)
        else:
            out = os.path.join(tmp, "out.xma")
            r = _run([enc["path"], wav, "/TargetFile", out, "/Quality", str(int(max(1, min(100, quality))))])
            if r.returncode or not os.path.exists(out):
                msg = (r.stderr or r.stdout or b"").decode("utf-8", "replace").strip().splitlines()
                raise XmaError("xma2encode failed%s" % (": " + msg[-1][:200] if msg else " (exit code %d)" % r.returncode))
            e = entry_from_riff(open(out, "rb").read())
        if loop and not e.loop_length:   # (an encoder build that ignores 'smpl': the loop as asked, on XMA's 128-sample grid)
            start = ((ls or 0) // 128) * 128
            e.loop_start, e.loop_length = start, max(0, ((min(le, e.duration) - start) // 128) * 128)
        t = save_track(cue, title, e, filename, enc["kind"], loop=loop, overwrite=overwrite)
        if clipped:
            t["warning"] = ("%s; " % t["warning"] if t.get("warning") else "") + (
                "%d samples clipped at +%.1f dB: lower the gain for a cleaner sound" % (clipped, volume_db))
        return t
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
