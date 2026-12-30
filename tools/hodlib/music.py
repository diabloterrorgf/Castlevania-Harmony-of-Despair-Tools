"""The editor's library of imported music tracks (any audio or MIDI file -> HoD XACT banks).

projects/music/<CUE>.xsb / .xwb   the banks a level package ships in data/sound/ (tools/import_music.py)
projects/music/<CUE>.json         title, length, format, loop
projects/music/<CUE>.wav          preview of exactly what the game will play (little-endian copy of the PCM)

A level uses a track by naming its cue as stage or boss music; build_package then copies the banks and lists
the cue in data/sound/bgmNN_def.dat with its title in the package's text (group 12, index 1, 2, ...).
All game sound shares one 16 MiB heap, so the presets trade quality for length: the largest shipped stage
track is ~5.1 MB, which holds the seconds shown below.
"""
import hashlib
import json
import math
import os
import re
import shutil
import sys
import uuid
import zipfile

from . import library, saveio

ROOT = os.path.join(library.ROOT, "projects", "music")
UPLOADS = os.path.join(library.ROOT, "work", "music_upload")
CUE_RE = re.compile(r"^BGM_[A-Z0-9_]{1,27}\Z")
# name: (rate, channels)
PRESETS = {"max": (48000, 2), "hq": (44100, 2), "standard": (22050, 2), "long": (22050, 1), "xlong": (16000, 1)}
BUDGET = 5138432 - 0x800     # bytes of PCM that fit like the largest shipped stage music
# The stock game holds a music bank up to STOCK_MUSIC bytes (the largest shipped one). The "Bigger sound and object memory" game
# mod (sound-heap, tools/make_hodmods.py SOUND_HEAP_MIB: keep these the same) gives the sound memory HEAP_MIB, and
# all the extra goes to music (docs/research/SOUND_HEAP.md section 5).
STOCK_MUSIC = 5138432
HEAP_SAFE_FALLBACK = 32   # (make_hodmods.py SOUND_HEAP_SAFE_MIB, when the mod can't be read)
HEAP_MOD_TITLE = "Bigger sound and object memory"
HEAP_MOD_FILE = os.path.join(library.ROOT, "tools", "modloader", "mods", "sound-heap.hodmod")
_HEAP_FALLBACK = (32, 48, 64, 96, 128, 160, 192)   # (make_hodmods.py SOUND_HEAP_MIB, when the mod can't be read)
_HEAP = {}


def _heap_mod():
    """(sizes, largest size not marked experimental) of the sound-heap game mod, read from the mod itself."""
    try:
        st = os.stat(HEAP_MOD_FILE)
        key = (st.st_mtime, st.st_size)
    except OSError:
        return _HEAP_FALLBACK, HEAP_SAFE_FALLBACK
    if key not in _HEAP:
        try:
            import zipfile
            with zipfile.ZipFile(HEAP_MOD_FILE) as z:
                m = json.loads(z.read("hodmod.json").decode("utf-8"))
            opt = next(o for o in m.get("options") or [] if o.get("id") == "size")
            ch = [(int(c["value"]), str(c.get("label") or "")) for c in opt["choices"] if str(c.get("value", "")).isdigit()]
            sizes = tuple(sorted(v for v, _ in ch)) or _HEAP_FALLBACK
            safe = max([v for v, label in ch if "experimental" not in label.lower()] or [HEAP_SAFE_FALLBACK])
            _HEAP.clear()
            _HEAP[key] = (sizes, safe)
        except (OSError, ValueError, KeyError, StopIteration, TypeError, AttributeError, zipfile.BadZipFile):
            return _HEAP_FALLBACK, HEAP_SAFE_FALLBACK
    return _HEAP[key]


def heap_sizes():
    """The sizes (MiB) the sound-heap game mod offers (its "size" option)."""
    return _heap_mod()[0]


def heap_safe():
    """The largest size the sound-heap game mod does not mark experimental."""
    return _heap_mod()[1]


def music_room(mib):
    """Bytes of music a sound memory of `mib` MiB holds (16: the stock game)."""
    return STOCK_MUSIC + ((mib - 16) << 20)


def grow_room():
    """Bytes of the largest music bank the target game holds when it is an OpenHoD build whose sound memory grows by itself
    ("heap-grow"), else 0: then the sizes are the sound-heap game mod's."""
    from . import enemyproxy, toolcaps
    return enemyproxy.GROW_BANK_MAX if toolcaps.has_feature("heap-grow") else 0


def max_track():
    """Bytes of the largest track the target game (toolcaps.tool_exe) can hold."""
    return grow_room() or music_room(heap_sizes()[-1])


def heap_needed(nbytes):
    """The sound memory (MiB) a music bank of `nbytes` needs: 16 when the stock game holds it, else the smallest size
    the sound-heap mod offers; None when even its largest is too small."""
    if nbytes <= STOCK_MUSIC:
        return 16
    return next((m for m in heap_sizes() if music_room(m) >= nbytes), None)


def heap_note(nbytes, what="this track"):
    """What a too-large music bank needs on the target game, for the player ("" when it holds the bank as it is)."""
    from . import toolcaps
    grow = grow_room()
    if grow:
        return "" if nbytes <= grow else ("%s is %.1f MB, more than %s can hold (%.0f MB): make it shorter or use XMA" % (
            what, nbytes / 1e6, toolcaps.game_name(), grow / 1e6))
    m = heap_needed(nbytes)
    if m == 16:
        return ""
    if m is None:
        return ("%s is %.1f MB, more than %s can hold even with the %s game mod at %d MiB (%.0f MB): make it "
                "shorter or use XMA" % (what, nbytes / 1e6, toolcaps.game_name(), HEAP_MOD_TITLE, heap_sizes()[-1], max_track() / 1e6))
    return ("%s is %.1f MB, more than the stock game holds (%.1f MB): it needs the %s game mod (Mod Loader) set to "
            "%d MiB or more, or it does not play%s" % (what, nbytes / 1e6, STOCK_MUSIC / 1e6, HEAP_MOD_TITLE, m,
                                                       " (sizes above %d MiB are experimental)" % heap_safe()
                                                       if m > heap_safe() else ""))
AUDIO_EXT = {".mp3", ".ogg", ".oga", ".wav", ".ac3", ".flac", ".m4a", ".aac", ".opus", ".wma", ".mid", ".midi"}


def _importer():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import import_music
    return import_music


def preset_seconds():
    return {k: round(BUDGET / (r * c * 2), 1) for k, (r, c) in PRESETS.items()}


def make_preview(cue):
    """Make a library track's preview from its wave bank: <cue>.wav for PCM, <cue>.mp3 (ffmpeg) for XMA. False when
    it can't be made."""
    try:
        from . import xact
        xwb = open(os.path.join(ROOT, cue + ".xwb"), "rb").read()
        e = xact.read_wavebank(xwb).entries[0]
        if e.fmt.tag == xact.TAG_XMA:
            from . import xmatracks
            return bool(xmatracks.preview(cue, xwb))
        _importer().write_wav(os.path.join(ROOT, cue + ".wav"), e.pcm_samples().astype("<i2"), e.fmt.rate)
        return True
    except Exception:  # noqa: BLE001  (no preview: the track itself is fine)
        return False


def creator_id():
    """Five letters this installation adds to the names of the tracks it imports: music names must be unique in the
    game, and two people who both import a "Boss" track could otherwise not have their chapters installed together."""
    p = os.path.join(ROOT, "creator_id.txt")
    try:
        with open(p, encoding="ascii") as f:
            v = f.read().strip().upper()
        if re.fullmatch(r"[0-9A-F]{5}", v):
            return v
    except (OSError, UnicodeDecodeError):
        pass
    v = uuid.uuid4().hex[:5].upper()
    os.makedirs(ROOT, exist_ok=True)
    saveio.write_whole(p, v.encode("ascii"))
    return v


def cue_for(title):
    base = re.sub(r"[^A-Z0-9]+", "_", title.upper()).strip("_")[:19].strip("_") or "TRACK"
    return "BGM_U_%s_%s" % (base, creator_id())


def _same_title(a, b):
    return str(a).strip()[:60].strip().casefold() == str(b).strip()[:60].strip().casefold()


def _title_at(cue):
    """The title of the library track `cue`: None when there is none, "" when its file can't be read."""
    try:
        t = track(cue)
        return t["title"] if t else None
    except (OSError, ValueError, TypeError, KeyError, OverflowError, AttributeError):
        return ""


def import_cue(title):
    """The name a track titled `title` is imported under. cue_for keeps only 19 letters and digits of a title, so two
    long titles, or any two in another script, came out as one name and the second song replaced the first. A title
    that loses something gets a short hash of the whole title in its name instead, and so does one whose short name
    another title has. A track of this very title keeps the name it has, so importing it again still asks to replace."""
    plain = cue_for(title)
    key = title.strip()[:60].strip().casefold()
    base = re.sub(r"[^A-Z0-9]+", "_", title.upper()).strip("_")
    lossy = len(base) > 19 or not base or any(c.isalnum() and not c.isascii() for c in title)
    names = ["BGM_U_%s_%s_%s" % (base[:12].strip("_") or "TRACK", hashlib.sha256(
        (key + "\n" * n).encode("utf-8", "replace")).hexdigest()[:6].upper(), creator_id()) for n in range(20)]
    for cue in [plain] + names:
        if _same_title(_title_at(cue) or "\n", key):
            return cue
    return next((cue for cue in ([] if lossy else [plain]) + names if _title_at(cue) is None), names[0])


def put_in(new, cue):
    """Move a finished track (its files in folder `new`, inside ROOT) into the library, over an older one of that name.
    Everything is written before this, so a full disk leaves the older track whole; a bank or track file that can't be
    replaced puts the older ones back. The previews go last and never stop it (_put_preview)."""
    from . import chapterpack
    old, moved = os.path.join(new, "old"), []
    os.makedirs(old)
    try:
        for f in [cue + ext for ext in (".xwb", ".xsb", ".json")]:
            here = os.path.join(ROOT, f)
            if os.path.exists(here):
                chapterpack.retry(os.replace, here, os.path.join(old, f))
            moved.append(f)
            if os.path.exists(os.path.join(new, f)):
                chapterpack.retry(os.replace, os.path.join(new, f), here)
    except OSError:
        for f in moved:
            if os.path.exists(os.path.join(old, f)):
                chapterpack.retry(os.replace, os.path.join(old, f), os.path.join(ROOT, f))
            elif os.path.exists(os.path.join(ROOT, f)):
                os.remove(os.path.join(ROOT, f))
        raise
    for ext in (".wav", ".mp3"):
        _put_preview(os.path.join(new, cue + ext), os.path.join(ROOT, cue + ext))


def _put_preview(new, here):
    """A preview put in place of the older one, or the older one taken away when there is no new one. Windows refuses to
    move or delete a file the server is still sending (a paused player), but not to write over it."""
    try:
        if os.path.exists(new):
            os.replace(new, here)
        elif os.path.exists(here):
            os.remove(here)
    except OSError:
        try:
            if os.path.exists(new):
                shutil.copyfile(new, here)
            else:
                open(here, "wb").close()   # (empty: no preview, musicpack._library_preview and the server's /music/)
        except OSError:
            pass   # (the older preview stays: the track itself is in)


def new_folder():
    """A folder in ROOT to make a track in, for put_in (the caller deletes it)."""
    p = os.path.join(ROOT, "new_" + uuid.uuid4().hex[:12])
    os.makedirs(p)
    return p


def audio_id(xwb):
    """What a track's sound is (a hash of its audio): a music pack's loop and volume edit belongs to one sound."""
    from . import xact
    return hashlib.sha256(xact.read_wavebank(xwb).entries[0].data).hexdigest()[:16]


def banks_ok(xsb, xwb):
    """Whether a library track's banks can be read (one cut off by a full disk can't)."""
    import struct
    from . import xact
    try:
        return bool(xact.read_wavebank(xwb).entries and xact.read_soundbank(xsb, check_crc=False).sounds)
    except (ValueError, IndexError, KeyError, struct.error):
        return False


# The tracks in the game's own music table (17 rows of name and title at 0x82103E88, put in the stage's list by sub_82599A20; the
# DLC's and the mods' come from their bgmNN_def.dat). A cue in neither isn't found at a stage's start: no music, or the level's own
TABLE_CUES = frozenset("BGM_" + n for n in "1_1 1_2 1_3 1_B1 1_B2 2_1 2_2 2_3 2_B1 2_B2 3_1 3_2 3_3 3_B1 3_B2 3_B3 3_B4".split())


MENU_CUES = frozenset("BGM_%03d" % n for n in range(1, 13))   # (banks of the game's too, but in no table: see game_cues)


def without_menu_music(project):
    """A level that names the menus' music (the editor offered it until 2026-12-29) would be silent in the game: a copy that
    plays BGM_1_1 instead, a boss the stage's music, a music zone nothing of its own -> (project, notes)."""
    out, notes = dict(project), []
    if out.get("bgm") in MENU_CUES:
        notes.append("%s is the game's menu music and no level can play it: this level plays BGM_1_1 instead" % out["bgm"])
        out["bgm"] = "BGM_1_1"
    if out.get("bgm_boss") in MENU_CUES:
        notes.append("%s is the game's menu music and no level can play it: this level's bosses keep the stage's music" % out["bgm_boss"])
        out["bgm_boss"] = ""
    lost = sorted({z["cue"] for z in out.get("music_zones") or [] if z["cue"] in MENU_CUES})
    if lost:
        notes.append("the music zones with %s are left out: that is the game's menu music and no level can play it" % ", ".join(lost))
        out["music_zones"] = [z for z in out["music_zones"] if z["cue"] not in MENU_CUES]
    return out, notes


def game_cues(game_data, official_folders):
    """The game's own music cues a stage can play, sorted: those of the game's table (TABLE_CUES) whose bank is in its data
    folder, and the cue names in the official DLC folders' bgm*_def.dat (the Level Editor's music list, and the Mod
    Loader's chapter music picks). BGM_001 to BGM_012 are banks too, the menus' music: no stage finds them by name."""
    import glob
    cues = set()
    for f in glob.glob(os.path.join(glob.escape(game_data or ""), "data", "sound", "BGM_*.xsb")) if game_data else []:
        name = os.path.splitext(os.path.basename(f))[0]
        if name in TABLE_CUES:
            cues.add(name)
    for f in (g for d in official_folders for g in glob.glob(os.path.join(glob.escape(d), "data", "sound", "bgm*_def.dat"))):
        try:
            b = open(f, "rb").read()
        except OSError:
            continue
        for o in range(0, len(b) - 0x23, 0x24):
            name = b[o + 4:o + 0x24].split(b"\0")[0].decode("ascii", "replace")
            if name:
                cues.add(name)
    return sorted(cues)


def list_tracks():
    os.makedirs(ROOT, exist_ok=True)
    out = []
    for f in sorted(os.listdir(ROOT)):
        if f.endswith(".json"):
            try:
                out.append(_clean(json.load(open(os.path.join(ROOT, f))), f[:-5]))
            except (OSError, ValueError, TypeError, KeyError, OverflowError, AttributeError):
                continue
    return out


def _fin(v):
    """A finite float (JSON allows Infinity and NaN, which the editor's page can't read)."""
    x = float(v)
    if not math.isfinite(x):
        raise ValueError("not a finite number")
    return x


# (heap_note's text at the start of a track file's warning: until 2026-12-16 it was saved there at the import, for the
# game of that day; the note is made again for the target game whenever the track is read)
_OLD_HEAP_NOTE = re.compile(r"[^\n]{1,80}? is [\d.]+ MB, more than [^\n]*?(?:or use XMA|or it does not play"
                            r"(?: \(sizes above \d+ MiB are experimental\))?)(?:\Z|;? ?Also: |; )")


def track_warning(stored, nbytes):
    """A library track's warning for the target game: heap_note for its size, then what its file says besides."""
    rest = _OLD_HEAP_NOTE.sub("", str(stored or ""), count=1) if _OLD_HEAP_NOTE.match(str(stored or "")) else str(stored or "")
    note = heap_note(nbytes)
    return (note + (" Also: " + rest if rest else "") if note else rest)[:400]


def _clean(t, cue):
    """Only well-formed fields reach the editor (track files can come from share packs)."""
    if not isinstance(t, dict) or not CUE_RE.match(cue) or t.get("cue") != cue:
        raise ValueError("track file does not match its name")
    return {"cue": cue, "title": str(t.get("title", cue))[:60], "file": str(t.get("file", ""))[:80],
            "preset": t.get("preset") if t.get("preset") in PRESETS or t.get("preset") == "xma" else "standard",
            "codec": "XMA" if t.get("codec") == "XMA" else "PCM", "preview": "mp3" if t.get("preview") == "mp3" else "wav",
            "rate": int(_fin(t.get("rate", 0))), "channels": int(_fin(t.get("channels", 0))), "seconds": _fin(t.get("seconds", 0)),
            "loop": bool(t.get("loop")), "loop_start_s": _fin(t.get("loop_start_s") or 0),
            "loop_end_s": _fin(t.get("loop_end_s") or 0), "bytes": int(_fin(t.get("bytes", 0))), "fits": bool(t.get("fits")),
            "source": str(t.get("source", ""))[:20], "soundfont": str(t.get("soundfont") or "")[:64],
            "audio": str(t.get("audio") or "")[:16],   # (audio_id; "": imported before it was kept)
            "warning": track_warning(t.get("warning"), int(_fin(t.get("bytes", 0))))}


def track(cue):
    if not CUE_RE.match(cue):
        raise ValueError("bad cue name")
    p = os.path.join(ROOT, cue + ".json")
    return _clean(json.load(open(p)), cue) if os.path.exists(p) else None


def import_upload(data, filename, title, cue=None, preset="standard", loop=True, loop_start=None, loop_end=None,
                  volume_db=0, soundfont=None, overwrite=False):
    """Convert uploaded bytes into a library track. Returns its metadata."""
    im = _importer()
    ext = os.path.splitext(filename)[1].lower()
    if ext not in AUDIO_EXT:
        raise ValueError("unsupported file type %s (mp3, ogg, wav, ac3, flac, m4a, opus, wma, mid)" % ext)
    if preset not in PRESETS:
        raise ValueError("unknown quality preset")
    title = (title or os.path.splitext(os.path.basename(filename))[0]).strip()[:60]
    cue = (cue or import_cue(title)).upper()
    if not CUE_RE.match(cue):
        raise ValueError("cue names look like BGM_U_MY_SONG (letters, digits, _; at most 31 characters)")
    if cue in im._shipped_cues():
        raise ValueError("%s is the name of a shipped track; pick another title" % cue)
    if not overwrite and os.path.exists(os.path.join(ROOT, cue + ".json")):
        raise FileExistsError(cue)
    rate, channels = PRESETS[preset]
    os.makedirs(UPLOADS, exist_ok=True)
    src = os.path.join(UPLOADS, uuid.uuid4().hex + ext)
    new = new_folder()
    try:
        with open(src, "wb") as f:
            f.write(data)
        meta = im.import_track(src, cue, new, loop=loop, loop_start_s=loop_start, loop_end_s=loop_end,
                               volume_db=volume_db, rate=rate, channels=channels,
                               soundfont=(False if soundfont == "synth" else soundfont or None))
        # Preview: the exact PCM the game gets, as a normal WAV for the browser.
        from . import xact
        with open(meta["xwb"], "rb") as f:
            xwb = f.read()
        im.write_wav(os.path.join(new, cue + ".wav"), xact.read_wavebank(xwb).entries[0].pcm_samples().astype("<i2"), rate)
        info = {"cue": cue, "title": title, "file": os.path.basename(filename), "preset": preset, "rate": rate,
                "channels": channels, "seconds": meta["seconds"], "loop": meta["loop"],
                "loop_start_s": meta["loop_start_s"], "loop_end_s": meta["loop_end_s"], "bytes": meta["xwb_bytes"],
                "fits": meta["fits_shipped_budget"], "source": meta["source"], "soundfont": meta["soundfont"],
                "audio": audio_id(xwb),
                "warning": ""}   # (its size's note is made when the track is read, for the game of that moment: _clean)
        with open(os.path.join(new, cue + ".json"), "w") as f:
            json.dump(info, f, indent=1)
        put_in(new, cue)
    finally:
        shutil.rmtree(new, ignore_errors=True)
        if os.path.exists(src):
            os.remove(src)
    return dict(info, warning=track_warning("", info["bytes"]))


def remove(cue):
    if not CUE_RE.match(cue):
        raise ValueError("bad cue name")
    for ext in (".xsb", ".xwb", ".json", ".wav", ".mp3"):
        p = os.path.join(ROOT, cue + ext)
        if os.path.exists(p):
            os.remove(p)


EXAMPLE_CUES = ("BGM_EX_CASTLE",)   # (the package's example levels' music, the same name for everyone)


def personalize_examples(projects_dir):
    """The package ships Example Castle's theme as BGM_EX_CASTLE, a name every player has. Two people's levels made
    from Example Castle could then not be installed together (music names must be unique in the game). At the first
    start the theme becomes a track of this installation's own, BGM_U_EX_CASTLE_<id> (the same sound and loop), and
    the levels here that use it follow. Returns {old: new} for what was renamed; a failure leaves the old track and
    the levels as they were (it is tried again at the next start)."""
    done = {}
    for old in EXAMPLE_CUES:
        meta_p, wav_p = os.path.join(ROOT, old + ".json"), os.path.join(ROOT, old + ".wav")
        if not (os.path.exists(meta_p) and os.path.exists(wav_p)):
            continue
        new = "BGM_U_%s_%s" % (old[4:], creator_id())
        try:
            t = _clean(json.load(open(meta_p, encoding="utf-8")), old)
            if not track(new):   # (the preview WAV is the exact sound the game gets: it goes in as it is)
                whole = abs(t["loop_end_s"] - t["seconds"]) < 0.002
                info = import_upload(open(wav_p, "rb").read(), "example.wav", t["title"], cue=new, preset=t["preset"],
                                     loop=t["loop"], loop_start=(t["loop_start_s"] or None) if t["loop"] else None,
                                     loop_end=None if whole or not t["loop"] else t["loop_end_s"])
                info.update(file=t["file"], source=t["source"], soundfont=t["soundfont"] or None)
                saveio.write_whole(os.path.join(ROOT, new + ".json"), json.dumps(info, indent=1).encode("utf-8"))
            for f in sorted(os.listdir(projects_dir)):
                p = os.path.join(projects_dir, f)
                if not f.endswith(".json") or not os.path.isfile(p):
                    continue
                try:
                    pr = json.load(open(p, encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if not isinstance(pr, dict) or old not in (pr.get("bgm"), pr.get("bgm_boss")):
                    continue
                for k in ("bgm", "bgm_boss"):
                    if pr.get(k) == old:
                        pr[k] = new
                tmp = "%s.%s.tmp" % (p, uuid.uuid4().hex[:8])
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(pr, fh)
                os.replace(tmp, p)
        except Exception as e:  # noqa: BLE001 - never stops the editor: the old name keeps working on this machine
            print("could not give %s a name of its own: %s" % (old, e), flush=True)
            continue
        remove(old)
        done[old] = new
    return done


def current_cue(cue):
    """A level's music name as it is now: the example theme's old shared name (BGM_EX_CASTLE) becomes this
    installation's own (BGM_U_EX_CASTLE_<id>) once that rename has happened (drafts, open tabs and share packs made
    before it still say the old name)."""
    if cue in EXAMPLE_CUES and not track(cue):
        new = "BGM_U_%s_%s" % (cue[4:], creator_id())
        if track(new):
            return new
    return cue


def package_tracks(cues):
    """[(cue, title, xsb path, xwb path)] for the library tracks among `cues` (others are shipped cues)."""
    out = []
    for cue in dict.fromkeys(c for c in cues if c):
        t = track(cue) if CUE_RE.match(cue) else None
        if not t and cue.startswith("BGM_U_"):
            raise ValueError("the level uses imported music %s, which is no longer in your music library: "
                             "import it again or pick other music in Level settings" % cue)
        if t:
            xsb, xwb = os.path.join(ROOT, cue + ".xsb"), os.path.join(ROOT, cue + ".xwb")
            if not (os.path.exists(xsb) and os.path.exists(xwb)):
                raise ValueError("music %s is missing its banks; import it again" % cue)
            with open(xsb, "rb") as a, open(xwb, "rb") as b:
                if not banks_ok(a.read(), b.read()):
                    raise ValueError("music %s is damaged; import it again" % cue)
            out.append((cue, t["title"], xsb, xwb))
    return out
