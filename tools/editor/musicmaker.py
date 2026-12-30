"""The Music tab (/music): music packs (.hodmusic) made from the music library, from new imports and from older packs.

GET  /music                              the page
GET  /api/musicpacks                     {drafts, library, exports, budget}
GET  /musicpack-preview/<id>/<cue>.wav   a converted track's preview
GET  /musicexports/<file>                an exported .hodmusic (download)
POST /api/musicpacks/<op>                new, save, delete, add_library, convert, export (JSON, as every editor POST)
POST /api/musicpacks/source_preview      {filename, data} -> WAV: a file the browser can't play (MIDI, WMA, ...), decoded
                                         for the import box's loop editor (static/loopedit.js)
POST /api/musicpacks/rom_open            {path} -> {code, name, kind, items}: a game's music to pick (hodlib/rommusic.py)
POST /api/musicpacks/rom_browse          {} -> {path}: the system's file dialog for a copy of a game
POST /api/musicpacks/rom_listen          {path, source} -> WAV: its first 30 seconds
POST /api/musicpacks/rom_add             {id, path, source, title, loop, rate, channels} -> {draft}: a track of the game
                                         rendered into a soundtrack pack (its export carries only the recipe)
The packs are installed by the Mod Loader (hodlib/musicpack.py has the format).
"""
import base64
import io
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import urllib.parse

from hodlib import ffmpegtools, identity, library, music, musicpack, xmatracks, xnatools

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_PACK_UPLOAD = 200 << 20        # an older pack sent by the page (the largest shared ones are ~60 MB)


def _data(url):
    """Bytes of a data: URL (or plain base64)."""
    s = str(url or "")
    if s.startswith("data:"):
        s = s.split(",", 1)[1] if "," in s else ""
    if len(s) > MAX_PACK_UPLOAD * 4 // 3 + 16:
        raise musicpack.MusicPackError("that file is too large for a music pack")
    try:
        return base64.b64decode(s, validate=False)
    except ValueError:
        raise musicpack.MusicPackError("the file arrived damaged: try again")


def state():
    exports = []
    if os.path.isdir(musicpack.EXPORTS):
        for f in sorted(os.listdir(musicpack.EXPORTS)):
            if f.endswith(musicpack.EXT):
                p = os.path.join(musicpack.EXPORTS, f)
                exports.append({"file": f, "bytes": os.path.getsize(p), "url": "/musicexports/" + urllib.parse.quote(f)})
                # (made before uuids: still loads, legacy; the list warns, user 2026-12-06 "Warn for now")
                if musicpack.lacks_uuid(p):
                    exports[-1]["no_uuid"] = identity.no_uuid_note('The music pack "%s"' % f)
    return {"drafts": musicpack.list_drafts(), "library": music.list_tracks(), "exports": exports,
            "budget": musicpack.TRACK_BUDGET, "max_tracks": musicpack.MAX_TRACKS, "encoder": xmatracks.any_encoder(),
            "xact": dict(xnatools.find(), job=xnatools.job(), plan=xnatools.plan()),
            "ffmpeg": dict(ffmpegtools.find(), job=ffmpegtools.job(), plan=ffmpegtools.plan()),
            "reference": reference_tracks(), "convert": {k: v for k, v in convert_job().items() if k != "draft"},
            "roms": _known_roms()}


def _known_roms():
    """The copies of games this PC's Music tab was given (soundtrack packs): [{code, name, path}]."""
    from hodlib import romsound
    return [{"code": k, "name": romsound.ROMS[k]["name"], "path": v} for k, v in sorted(musicpack.rom_paths(single=True).items())
            if k in romsound.ROMS and os.path.isfile(v)]


LISTEN_SECONDS = 30.0


def rom_open(path):
    from hodlib import rommusic
    try:
        with rommusic.open_rom(path) as rom:
            items = rommusic.music_list(rom)
            musicpack.remember_rom(rom.code, os.path.abspath(path))
            return {"code": rom.code, "name": rom.name, "kind": rom.kind, "path": os.path.abspath(path), "items": items}
    except rommusic.RomMusicError as e:
        raise musicpack.MusicPackError(str(e))


def rom_listen(path, source):
    """WAV bytes of a game track's first seconds (22 kHz stereo, its peak at -1 dBFS)."""
    from hodlib import rommusic
    try:
        with rommusic.open_rom(path) as rom:
            p = rommusic.parse({"rom": rom.code, "rate": 22050, "channels": 2, "tracks": [
                {"cue": "BGM_LISTEN", "source": source, "loop": "none", "seconds": LISTEN_SECONDS}]})
            r = rommusic.render_track(rom, p["tracks"][0], p)
    except rommusic.RomMusicError as e:
        raise musicpack.MusicPackError(str(e))
    pcm = r["pcm"]
    out = bytearray(struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + pcm.nbytes, b"WAVE", b"fmt ", 16, 1, 2, 22050,
                                22050 * 4, 4, 16, b"data", pcm.nbytes))
    out += pcm.astype("<i2").tobytes()
    return out


# ---------------------------------------------------------------- the game's own music, to master imports against
REFERENCES = (("BGM_1_1", "Chapter 1: stage music"), ("BGM_1_B1", "Chapter 1: boss music"))
TEMPLATE_CUE = "BGM_1_1"   # (imports copy this cue's settings: hodlib/xact.py music_soundbank)
REF_CACHE = os.path.join(musicpack.DRAFTS, "reference")   # (decoded once; not a draft: drafts are 12-hex folders)
_REF_LOCK = __import__("threading").Lock()


def _cue_db(vol_byte):
    """An XACT sound bank volume byte in dB (the conversion FAudio and Mednafen use)."""
    import math
    return round((3969.0 * math.log10(max(1, vol_byte) / 28240.0) + 8715.0) / 100.0, 2)


def _game_bank(cue):
    d = os.path.join(library.GAME_DATA, "data", "sound")
    with open(os.path.join(d, cue + ".xwb"), "rb") as f:
        xwb = f.read()
    with open(os.path.join(d, cue + ".xsb"), "rb") as f:
        xsb = f.read()
    return xwb, xsb


_REF_INFO = {}


def reference_tracks():
    """Chapter 1's music as the game has it: its loop and its cue volume (the in-game setting on top of the music's own
    loudness). Imports use the stage music's cue settings, so a track as loud as it sounds as loud in the game.
    (Read once per game file: the page asks for it at every load.)"""
    stamp = []
    for cue, _label in REFERENCES:
        for ext in (".xwb", ".xsb"):   # (the cue volume is in the .xsb)
            try:
                st = os.stat(os.path.join(library.GAME_DATA, "data", "sound", cue + ext))
                stamp.append((cue + ext, st.st_size, st.st_mtime_ns))
            except OSError:
                stamp.append((cue + ext, None, None))
    stamp = tuple(stamp)
    if _REF_INFO.get("stamp") != stamp:
        _REF_INFO.update(stamp=stamp, tracks=_reference_tracks())
    return [dict(t) for t in _REF_INFO["tracks"]]


def _reference_tracks():
    from hodlib import xact
    out, base = [], None
    for cue, label in REFERENCES:
        try:
            xwb, xsb = _game_bank(cue)
            e = xact.read_wavebank(xwb).entries[0]
            snd = xact.read_soundbank(xsb).sounds[0]
            db = _cue_db(snd.volume) + (_cue_db(snd.clips[0].volume) if snd.clips else 0)
            rate = e.fmt.rate or 48000
            out.append({"cue": cue, "label": label, "codec": xact.TAG_NAMES[e.fmt.tag], "rate": rate,
                        "seconds": round(e.duration / rate, 2), "loop": bool(e.loop_length),
                        "loop_start_s": round(e.loop_start / rate, 4),
                        "loop_end_s": round((e.loop_start + e.loop_length) / rate, 4), "cue_db": round(db, 2),
                        "url": "/musicpack-reference/%s.wav" % cue})
            if cue == TEMPLATE_CUE:
                base = db
        except (OSError, ValueError, IndexError, KeyError, AttributeError, struct.error):
            continue   # (a game folder without it: no reference)
    for r in out:   # (how much louder the game plays it than an import, from the cue settings alone; a modded
        # bank's odd byte never makes the reference blast: at most 20 dB either way)
        r["vs_import_db"] = round(max(-20.0, min(20.0, r["cue_db"] - base)), 2) if base is not None else 0
    return out


def reference_wav(cue):
    """Chapter 1's track decoded to a WAV (cached): XMA needs ffmpeg."""
    if cue not in dict(REFERENCES):
        raise ValueError("not a reference track")
    from hodlib import xact
    with _REF_LOCK:
        return _reference_wav(cue, xact)


def _ok_wav(path, seconds):
    """A cached decode that is whole: a RIFF WAV about as long as the track."""
    try:
        with open(path, "rb") as f:
            head = f.read(44)
        size = os.path.getsize(path)
    except OSError:
        return False
    if len(head) < 44 or head[:4] != b"RIFF" or head[8:12] != b"WAVE":
        return False
    rate, block = struct.unpack_from("<I", head, 24)[0], struct.unpack_from("<H", head, 32)[0]
    return rate > 0 and block > 0 and (size - 44) / block / rate >= seconds * 0.98


def _reference_wav(cue, xact):
    d = os.path.join(library.GAME_DATA, "data", "sound", cue + ".xwb")
    st = os.stat(d)
    os.makedirs(REF_CACHE, exist_ok=True)
    out = os.path.join(REF_CACHE, "%s_%d_%d.wav" % (cue, st.st_size, int(st.st_mtime)))   # (another game: another file)
    xwb, _xsb = _game_bank(cue)
    e = xact.read_wavebank(xwb).entries[0]
    seconds = e.duration / (e.fmt.rate or 48000)
    if os.path.isfile(out) and _ok_wav(out, seconds):
        return out
    tmp = tempfile.mkdtemp(prefix="ref_")
    try:
        part = os.path.join(tmp, "out.wav")
        if e.fmt.tag == xact.TAG_XMA:
            ff = ffmpegtools.path()
            if not ff:
                raise ValueError("playing the game's music needs ffmpeg (it is XMA): Get ffmpeg in the Music tab")
            src = os.path.join(tmp, "in.wav")
            with open(src, "wb") as f:
                f.write(xmatracks.entry_to_riff(e))
            try:
                r = xmatracks._run([ff, "-v", "error", "-y", "-i", src, "-acodec", "pcm_s16le", part], timeout=300)
            except subprocess.SubprocessError:
                raise ValueError("ffmpeg took too long to decode %s" % cue)
            if r.returncode or not os.path.isfile(part) or not _ok_wav(part, seconds):
                raise ValueError("ffmpeg could not decode %s" % cue)
        else:
            xmatracks._import_music().write_wav(part, e.pcm_samples().astype("<i2"), e.fmt.rate)
        os.replace(part, out)
        for old in os.listdir(REF_CACHE):   # (older decodes of this track: only now that the new one is in place)
            if old != os.path.basename(out) and (old == cue + ".wav" or old.startswith(cue + "_")) and old.endswith(".wav"):
                try:
                    os.remove(os.path.join(REF_CACHE, old))
                except OSError:
                    pass
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- converting an older pack (a background job)
_CONV = {"state": "idle", "step": "", "done": 0, "total": 0, "error": "", "name": "", "draft": None}
_CONV_LOCK = __import__("threading").Lock()


def convert_job():
    with _CONV_LOCK:
        return dict(_CONV)


def _start_convert(work, name, into=False):
    """Run work(progress) in the background; the page polls convert_job() for its progress and the new draft."""
    import threading
    with _CONV_LOCK:
        if _CONV["state"] == "running":
            raise musicpack.MusicPackError("a pack is being converted already: wait for it to finish")
        _CONV.update(state="running", step="Starting", done=0, total=0, error="", name=name[:80], draft=None)

    def progress(text, done, total):
        with _CONV_LOCK:
            _CONV.update(step=str(text)[:200], done=int(done), total=int(total))

    def run():
        try:
            d = work(progress)
            with _CONV_LOCK:
                _CONV.update(state="done", step="Done", done=_CONV["total"], draft=d)
        except Exception as e:  # noqa: BLE001  (the page shows why)
            msg = str(e) or type(e).__name__
            if isinstance(e, FileNotFoundError) and into:
                msg = "that pack no longer exists (deleted?): reload the page"
            with _CONV_LOCK:
                _CONV.update(state="error", error=msg)
    threading.Thread(target=run, daemon=True).start()
    return convert_job()


PREVIEW_RATE = 22050   # (the loop editor's preview: stereo, half the game's rate; the loop points are in seconds)
MAX_PREVIEW_UPLOAD = 40 << 20   # (as the import box takes)


def source_preview(data, filename, soundfont=None):
    """A file to import, decoded for listening (WAV bytes): what the browser can't decode itself. `soundfont`: for MIDI,
    the sound its import will use (an installed .sf2 name, "synth", or None for the best installed)."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in music.AUDIO_EXT:
        raise ValueError("unsupported file type %s" % ext)
    if len(data) > MAX_PREVIEW_UPLOAD:
        raise ValueError("files up to 40 MB")
    im = xmatracks._import_music()
    work = os.path.join(library.ROOT, "work")
    tmp = tempfile.mkdtemp(prefix="preview_", dir=work if os.path.isdir(work) else None)
    try:
        src = os.path.join(tmp, "source" + ext)
        with open(src, "wb") as f:
            f.write(data)
        try:
            pcm, _how, _sf = im.load_source(src, PREVIEW_RATE, 2,
                                            soundfont=(False if soundfont == "synth" else soundfont or None))
        except (RuntimeError, struct.error, ArithmeticError, IndexError, KeyError, MemoryError,
                subprocess.SubprocessError) as e:   # (no ffmpeg, a file it can't read, a render that never ends)
            raise ValueError("that file can't be read for a preview (%s)" % (str(e) or type(e).__name__))
        if not len(pcm):
            raise ValueError("that file holds no audio")
        if len(pcm) > 30 * 60 * PREVIEW_RATE:   # (as the importers refuse)
            raise ValueError("that file is longer than 30 minutes: game music is at most 30 minutes")
        out = bytearray(struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + pcm.nbytes, b"WAVE", b"fmt ", 16, 1, 2,
                                    PREVIEW_RATE, PREVIEW_RATE * 4, 4, 16, b"data", pcm.nbytes))
        out += memoryview(pcm.astype("<i2", copy=False)).cast("B")   # (int16 already: one copy, into the reply)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def handle_get(h, url, q):
    if url.path in ("/music", "/music.html"):
        h.send_file(os.path.join(HERE, "static", "music.html"))
        return True
    if url.path == "/api/musicpacks":
        h.send_json(state())
        return True
    m = re.match(r"^/musicpack-preview/([0-9a-f]{12})/([A-Za-z0-9_]{1,31})\.(wav|mp3)\Z", url.path)
    if m:
        base = os.path.join(musicpack.DRAFTS, m.group(1), "preview", m.group(2))
        p = next((base + x for x in (".wav", ".mp3") if os.path.isfile(base + x)), None)
        if p:
            h.send_file(p, cache=False)
        else:
            h.send_error(404)
        return True
    if url.path == "/api/musicpacks/track":   # ?id=&cue=: a pack track's loop, length and volume (its editor)
        try:
            d = musicpack.load_draft(str((q.get("id") or [""])[0]))
            cue = (q.get("cue") or [""])[0]
            out = musicpack.bank_info(*musicpack.track_banks(d, cue))
            # (which sound this is: an edit made with it is saved for it, however old the page's own copy is)
            out["audio"] = next((t.get("audio") for t in d["tracks"] if t["cue"].lower() == cue.lower()), None)
            h.send_json(out)
        except (FileNotFoundError, musicpack.MusicPackError, ValueError, IndexError, KeyError, struct.error) as e:
            h.send_json({"error": str(e) or "that track can't be read"}, 404)
        return True
    m = re.match(r"^/musicpack-reference/([A-Za-z0-9_]{1,31})\.wav\Z", url.path)
    if m:
        try:
            h.send_file(reference_wav(m.group(1)), cache=False)
        except (ValueError, OSError, IndexError, KeyError, struct.error) as e:   # (no game file, a damaged bank)
            h.send_json({"error": str(e) or "the game's track can't be read"}, 404)
        return True
    if url.path.startswith("/musicexports/"):
        p = h.safe_join(musicpack.EXPORTS, urllib.parse.unquote(url.path[len("/musicexports/"):]))
        if not p or not os.path.isfile(p) or not p.endswith(musicpack.EXT):
            h.send_error(404)
            return True
        data = open(p, "rb").read()
        h.send_response(200)
        h.send_header("Content-Type", "application/zip")
        h.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(p))
        h.send_header("Content-Length", str(len(data)))
        h.end_headers()
        h.wfile.write(data)
        return True
    return False


def _folder_files(req):
    """{path: bytes} of a folder the page sent (its files, with paths as the browser gives them)."""
    files, total = {}, 0
    for f in req.get("files") or []:
        if not isinstance(f, dict):
            continue
        b = _data(f.get("data"))
        total += len(b)
        if total > MAX_PACK_UPLOAD:
            raise musicpack.MusicPackError("that folder is too large for a music pack")
        files[musicpack._norm(str(f.get("path") or ""))] = b
    tree = musicpack._from_tree(files)
    if tree is None:
        raise musicpack.MusicPackError("that folder is not an unpacked pack (no 000info/packageNN.dat in it)")
    return tree


def _into_pack(pid, cue, out):
    """Add a library track to a pack draft; one already in it (a replaced import) stays where it is. The import itself
    worked either way: a failure here goes into out["warning"], not an error."""
    try:
        d = musicpack.load_draft(pid)
        if any(t["cue"].lower() == cue.lower() for t in d["tracks"]):
            return d
        return musicpack.add_library_track(pid, cue)
    except (musicpack.MusicPackError, OSError, ValueError) as e:
        why = "the pack no longer exists" if isinstance(e, FileNotFoundError) else str(e)
        out["warning"] = "it is in your music library, but could not go into this pack (%s)" % why
        return None


def handle_post(h, url, q):
    if not url.path.startswith("/api/musicpacks/"):
        return False
    req = json.loads(h.body() or b"{}")
    op = url.path[len("/api/musicpacks/"):]
    pid = str(req.get("id") or "")
    if op == "rom_listen":   # (audio, not JSON)
        try:
            src = req.get("source")
            if not isinstance(src, dict):
                raise ValueError("choose a track")
            wav = rom_listen(str(req.get("path") or ""), src)
        except (musicpack.MusicPackError, ValueError, TypeError, OSError) as e:
            h.send_json({"error": str(e)}, 400)
            return True
        h.send_response(200)
        h.send_header("Content-Type", "audio/wav")
        h.send_header("Content-Length", str(len(wav)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(wav)
        return True
    if op == "source_preview":   # (audio, not JSON)
        try:
            if len(str(req.get("data") or "")) > MAX_PREVIEW_UPLOAD * 4 // 3 + 256:   # (before decoding it)
                raise ValueError("files up to 40 MB")
            wav = source_preview(_data(req.get("data")), os.path.basename(str(req.get("filename") or "track")),
                                 str(req.get("soundfont") or "") or None)
        except (musicpack.MusicPackError, ValueError, TypeError, OSError) as e:
            h.send_json({"error": str(e)}, 400)
            return True
        h.send_response(200)
        h.send_header("Content-Type", "audio/wav")
        h.send_header("Content-Length", str(len(wav)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(wav)
        return True
    try:
        if op == "new":
            out = {"draft": musicpack.new_draft(str(req.get("title") or "My music pack")[:60])}
        elif op == "save":
            out = {"draft": musicpack.save_draft(pid, req.get("draft") or {})}
        elif op == "delete":
            musicpack.delete_draft(pid)
            out = {"ok": True}
        elif op == "add_library":
            out = {"draft": musicpack.add_library_track(pid, str(req.get("cue") or ""))}
        elif op == "rom_open":
            out = rom_open(str(req.get("path") or ""))
        elif op == "rom_browse":   # (this PC's own dialog: the editor's server runs here)
            from hodlib import dialogs
            out = {"path": dialogs.open_file("Choose your copy of the game", [
                ("Games (GBA, DS ROMs, a J2ME .jar, a .zip of one, a Steam collection's or a PC game's .exe)",
                 "*.gba;*.nds;*.jar;*.zip;*.exe"), ("All files", "*.*")], str(req.get("initial") or ""))}
        elif op == "rom_add":
            src = req.get("source")
            if not isinstance(src, dict):
                raise ValueError("choose a track")
            loop = req.get("loop") if req.get("loop") in ("auto", "none") else "auto"
            num = lambda k: None if req.get(k) in (None, "") else int(req[k])  # noqa: E731
            out = {"draft": musicpack.add_rom_track(pid, str(req.get("path") or ""), src, str(req.get("title") or ""),
                                                   loop=loop, rate=num("rate"), channels=num("channels"))}
        elif op == "convert":   # runs in the background: the page follows it with convert_job (its progress bar)
            name = os.path.basename(str(req.get("filename") or req.get("name") or "pack").replace("\\", "/").rstrip("/"))
            if req.get("files"):   # an unpacked folder
                tree = _folder_files(req)
                out = {"job": _start_convert(lambda p: musicpack.convert_files(tree, name, into=pid or None, progress=p), name, bool(pid))}
            else:
                data = _data(req.get("data"))
                out = {"job": _start_convert(lambda p: musicpack.convert(data, name, into=pid or None, progress=p), name, bool(pid))}
        elif op == "convert_job":
            out = {"job": convert_job()}
        elif op == "import_xma":   # an XACT-built XMA wave bank or an XMA2 file -> library (and the pack)
            t = xmatracks.import_xma(_data(req.get("data")), str(req.get("filename") or "track.xwb"),
                                     str(req.get("title") or ""), loop=bool(req.get("loop", True)),
                                     overwrite=bool(req.get("overwrite")))
            out = {"track": t}
            if pid:
                out["draft"] = _into_pack(pid, t["cue"], out)
        elif op == "encode":   # any audio -> XMA with the player's own xma2encode.exe -> library (and the pack)
            num = lambda k: None if req.get(k) in (None, "") else float(req[k])  # noqa: E731
            t = xmatracks.encode(_data(req.get("data")), str(req.get("filename") or "track"), str(req.get("title") or ""),
                                 loop=bool(req.get("loop", True)), loop_start=num("loop_start"), loop_end=num("loop_end"),
                                 overwrite=bool(req.get("overwrite")), volume_db=num("volume_db") or 0,
                                 soundfont=str(req.get("soundfont") or "") or None)
            out = {"track": t}
            if pid:
                out["draft"] = _into_pack(pid, t["cue"], out)
        elif op == "xact_path":   # {path}: the player's own XACT (its folder or XactBld3.exe; "" forgets it)
            out = {"xact": xnatools.set_path(req.get("path")), "encoder": xmatracks.any_encoder()}
        elif op == "xact_get":   # {agreed: true}: download XNA Game Studio 4.0 from Microsoft, unpack only XACT
            out = {"job": xnatools.start(req.get("agreed") is True)}
        elif op == "xact_job":
            out = {"job": xnatools.job(), "xact": xnatools.find(), "encoder": xmatracks.any_encoder()}
        elif op == "xact_open":
            out = {"ok": xnatools.open_gui()}
        elif op == "ffmpeg_path":   # {path}: the player's own ffmpeg.exe (or its folder; "" forgets it)
            out = {"ffmpeg": ffmpegtools.set_path(req.get("path"))}
            if out["ffmpeg"].get("found"):   # (previews missing from before are made now, in the background)
                threading.Thread(target=musicpack.build_missing_previews, daemon=True).start()
        elif op == "ffmpeg_get":   # {agreed: true}: download a fixed ffmpeg build from GitHub, unpack only ffmpeg.exe
            out = {"job": ffmpegtools.start(req.get("agreed") is True)}
        elif op == "ffmpeg_job":
            out = {"job": ffmpegtools.job(), "ffmpeg": ffmpegtools.find()}
        elif op == "encoder":   # {path}: where xma2encode.exe is ("" forgets it)
            xmatracks.set_encoder(req.get("path"))
            out = {"encoder": xmatracks.any_encoder()}
        elif op == "export":
            path, man = musicpack.export(pid)
            f = os.path.basename(path)
            out = {"file": f, "url": "/musicexports/" + urllib.parse.quote(f), "tracks": len(man["tracks"]),
                   "bytes": os.path.getsize(path)}
        else:
            h.send_json({"error": "unknown request"}, 404)
            return True
    except FileNotFoundError:
        h.send_json({"error": "that pack no longer exists (deleted?): reload the page"}, 404)
        return True
    except FileExistsError as e:
        h.send_json({"error": "exists", "message": "a track named %s is already in your music library" % e}, 409)
        return True
    except (musicpack.MusicPackError, xmatracks.XmaError, xnatools.XnaError, ffmpegtools.FfmpegError) as e:
        h.send_json({"error": str(e)}, 400)
        return True
    except (ValueError, TypeError, OverflowError) as e:   # (a request with a wrong value, e.g. a loop point that is no number)
        h.send_json({"error": "the request was not understood (%s)" % e}, 400)
        return True
    h.send_json(out)
    return True
