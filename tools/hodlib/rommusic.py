"""Soundtracks from ROMs: music tracks rendered from the player's own game files into HoD music banks (recipe kind
"rom-music", docs/research/ROM_ART_RECIPES.md 21; the music pack side: hodlib/musicpack.py "recipe packs").

A soundtrack pack carries no audio: it names the game (a code of romsound.ROMS), and per track the source, the loop
and the gain. The player's tools (the Mod Loader when the pack is added, the Music tab while it is made) open the
player's own ROM, render each track and write a one-track music bank (PCM; XMA needs XACT, which a player may lack)
in the layout the Music tab's imports use (xact.music_soundbank / music_wavebank). The same ROM gives the same bytes:
the pack lists each track's wave bank sha256 as the author rendered it, so the loader can tell a player whose ROM
gives other music.

  parse(p)                  the recipe checked and normalised (RomMusicError)
  open_rom(path, code=None) the player's ROM (a .gba/.nds or a .zip of one, a Steam collection's game.exe, a DxLib
                            game's .exe): Rom with .code, .name, .kind, read_file, read_range
  music_list(rom)           what can be picked: [{source, label, ...}] (m4a songs, SSEQ sequences, streams)
  render_track(rom, t, p)   one track: {"pcm" (int16 numpy (frames, channels)), rate, channels, loop_start,
                            loop_length, seconds, report}
  track_bank(cue, r)        (xsb, xwb) of a rendered track
  render(p, rom, progress=None)   {cue: {"xsb", "xwb", "info"}} for every track

Recipe:
  {"rom": "A2CE", "rate": 22050, "channels": 2,
   "tracks": [{"cue": "BGM_AOS_CORRIDOR", "title": "Castle Corridor", "titles": {"ja": "..."},
               "source": {"format": "m4a-song", "song": 1},
               "loop": "auto" | "none" | {"start": 12.5, "end": 70.25},    (seconds)
               "seconds": 300, "gain_db": 0, "volume_db": 0, "rate": 32000, "channels": 1}]}
  (rate/channels: per track too; gain_db scales the samples after the peak is set to -1 dBFS; volume_db is the cue's
  volume in the game, as the Music tab's Loop & volume sets it: musicpack.apply_edit)

Sources (format: ROMs):
  m4a-song   {song}                 GBA (CotM, HoD, AoS: every m4a game, romsound.ROMS)  gba_m4a's renderer, 44.1 kHz
  sseq       {sdat, seq}            NDS (DoS, PoR, OoE)  hodlib/nds_sseq.py: a sequence on its bank, at the track's rate
  sdat-strm  {sdat, strm}           NDS  a stream (its own loop, when it has one)
  dxlib-wav  {file}                 DxLib games (Rosenkreuzstilette, Freudenstachel)  a .wav (looped whole on "auto")
  j2me-midi  {file}                 Order of Shadows (J2ME .jar)  a MIDI resource ("186") rendered by the tools' synth
                                    (hodlib/j2me.midi_pcm; the phone looped its tunes whole: looped whole on "auto")
Loops ("auto"): a sequenced song's loop is its backward jump (m4a GOTO, SSEQ jump or endless loop end): the loop runs
from the frame the jump's target first played to the jump. The first two seconds after the jump (the second pass,
with the loop end's notes still sounding) are copied over the loop's start, and the 10 ms before the loop start fade
into the loop end's last 10 ms, so the jump back is seamless; only the step from the intro into the loop hears the
loop end's tails instead of the intro's. A song that ends instead plays once; one that neither loops nor ends in its
seconds is refused ("none" or a loop of its own then).
Level: each track's peak is set to -1 dBFS, then gain_db; the cue's volume is the shipped stage music's (90/180).
"""
import hashlib
import math
import re
import struct

from . import romsound

FORMATS = {"m4a-song": ("gba-rom",), "sseq": ("nds-rom",), "sdat-strm": ("nds-rom",), "dxlib-wav": ("dxlib-game",),
           "j2me-midi": ("j2me-jar",)}
RATES = (16000, 22050, 32000, 44100)
CUE_RE = re.compile(r"^BGM_[A-Z0-9_]{1,27}\Z")       # (music.CUE_RE: a music name the Music tab takes)
LANGS = ("de", "en", "es", "fr", "it", "ja")
MAX_TRACKS = 64
MAX_SECONDS = 300.0
LOOP_TAIL = 2.0               # seconds rendered past the loop's jump (copied over the loop start)
FADE = 0.010                  # seconds before the loop start faded into the loop end
PEAK = 29204                  # -1 dBFS
NAME_RE = re.compile(r"[A-Za-z0-9_]{1,64}\Z")
SDAT_PATH_RE = re.compile(r"[A-Za-z0-9_.\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,7}\Z")   # (an NDS file path; the root too)


class RomMusicError(ValueError):
    """A recipe, ROM or track that can't be used (said for the modder or the player)."""


def _need(cond, what):
    if not cond:
        raise RomMusicError(what)


def _num(v, lo, hi):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and lo <= v <= hi


def _whole(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _keys(d, what, need, allow=()):
    _need(isinstance(d, dict), "%s: an object" % what)
    miss = [k for k in need if k not in d]
    _need(not miss, "%s: %s missing" % (what, ", ".join(miss)))
    extra = sorted(str(k) for k in d if k not in need and k not in allow)
    _need(not extra, "%s: unknown key(s) %s" % (what, ", ".join(extra)))


def _text(v, most):
    return str(v).encode("utf-8", "replace").decode("utf-8").replace("\n", " ").strip()[:most]


def rom_kind(code):
    _need(code in romsound.ROMS, "rom: %r is not a game the tools read (%s)" % (code, ", ".join(sorted(romsound.ROMS))))
    return romsound.ROMS[code]["source"]


def _source(s, code, what):
    kind = rom_kind(code)
    _need(isinstance(s, dict) and s.get("format") in FORMATS,
          "%s: source format is one of %s" % (what, ", ".join(FORMATS)))
    f = s["format"]
    _need(kind in FORMATS[f], "%s: %s is not in %s (%s)" % (what, f, romsound.ROMS[code]["name"], kind))
    if f == "m4a-song":
        _keys(s, what + " source", ("format", "song"))
        _need(_whole(s["song"], 0, 4095), "%s: song is an m4a song number 0 to 4095" % what)
        return {"format": f, "song": s["song"]}
    if f == "dxlib-wav":
        from . import dxlib
        _keys(s, what + " source", ("format", "file"))
        v = s["file"]
        _need(isinstance(v, str) and dxlib.PATH_RE.match(v) and not any(x in (".", "..") for x in v.split("/"))
              and v.lower().endswith(".wav"), "%s: file is the path of a .wav in the game's folder or archives" % what)
        return {"format": f, "file": v}
    if f == "j2me-midi":
        from . import j2me
        _keys(s, what + " source", ("format", "file"))
        _need(isinstance(s["file"], str) and j2me.MIDI_RE.match(s["file"]),
              "%s: file is a MIDI resource's number in the .jar (\"186\")" % what)
        return {"format": f, "file": s["file"]}
    key = "seq" if f == "sseq" else "strm"
    _keys(s, what + " source", ("format", "sdat", key))
    _need(isinstance(s["sdat"], str) and SDAT_PATH_RE.match(s["sdat"]) and not any(
        x in (".", "..") for x in s["sdat"].split("/")) and s["sdat"].lower().endswith(".sdat"),
        "%s: sdat is the ROM path of an .sdat file" % what)
    v = s[key]
    _need((isinstance(v, str) and NAME_RE.match(v)) or _whole(v, 0, 65535),
          "%s: %s is a %s's symbol name or number" % (what, key, "sequence" if key == "seq" else "stream"))
    return {"format": f, "sdat": s["sdat"], key: v}


def _loop(v, what):
    if v in (None, "auto"):
        return "auto"
    if v in ("none", False):
        return "none"
    _keys(v, what + " loop", ("start", "end"))
    _need(_num(v["start"], 0, MAX_SECONDS) and _num(v["end"], 0, MAX_SECONDS) and v["end"] - v["start"] >= 0.5,
          "%s: loop start and end in seconds (0 to %g), at least half a second apart" % (what, MAX_SECONDS))
    return {"start": float(v["start"]), "end": float(v["end"])}


def parse(p):
    _keys(p, "the recipe", ("rom", "tracks"), ("rate", "channels"))
    code = p["rom"]
    rom_kind(code) if isinstance(code, str) else _need(False, "rom: a game code")
    rate, ch = p.get("rate", 22050), p.get("channels", 2)
    _need(rate in RATES and ch in (1, 2), "rate is one of %s and channels 1 or 2" % ", ".join(map(str, RATES)))
    tracks = p["tracks"]
    _need(isinstance(tracks, list) and 1 <= len(tracks) <= MAX_TRACKS, "tracks: 1 to %d" % MAX_TRACKS)
    out, seen = [], set()
    for i, t in enumerate(tracks):
        what = "track %d" % (i + 1)
        _keys(t, what, ("cue", "source"), ("title", "titles", "loop", "seconds", "gain_db", "volume_db", "rate",
                                                  "channels"))
        cue = t["cue"]
        _need(isinstance(cue, str) and CUE_RE.match(cue), "%s: cue is BGM_ and 1-27 of A-Z 0-9 _" % what)
        _need(cue.lower() not in seen, "%s: cue %s is in the pack twice" % (what, cue))
        seen.add(cue.lower())
        loop = _loop(t.get("loop"), what)
        secs = t.get("seconds", MAX_SECONDS if loop != "none" else 180.0)
        _need(_num(secs, 1, MAX_SECONDS), "%s: seconds 1 to %g" % (what, MAX_SECONDS))
        if isinstance(loop, dict):
            secs = max(secs, loop["end"])
        g, vol = t.get("gain_db", 0), t.get("volume_db", 0)
        _need(_num(g, -24, 24), "%s: gain_db -24 to 24" % what)
        _need(_num(vol, -40, 24), "%s: volume_db -40 to 24" % what)
        r, c = t.get("rate", rate), t.get("channels", ch)
        _need(r in RATES and c in (1, 2), "%s: rate is one of %s and channels 1 or 2" % (what, ", ".join(map(str, RATES))))
        titles = t.get("titles") or {}
        _need(isinstance(titles, dict) and all(k in LANGS and isinstance(v, str) for k, v in titles.items()),
              "%s: titles is {language: text} (%s)" % (what, ", ".join(LANGS)))
        title = t.get("title", cue)
        _need(isinstance(title, str), "%s: title is text" % what)
        out.append({"cue": cue, "title": _text(title, 80) or cue, "titles": {k: _text(v, 80) for k, v in titles.items()
                                                                               if _text(v, 80)},
                    "source": _source(t["source"], code, what), "loop": loop, "seconds": float(secs),
                    "gain_db": float(g), "volume_db": float(vol), "rate": r, "channels": c})
    return {"rom": code, "rate": rate, "channels": ch, "tracks": out}


def plain(p):
    """A parsed recipe as JSON for a pack (only what differs from the defaults is written per track)."""
    tracks = []
    for t in p["tracks"]:
        d = {"cue": t["cue"], "title": t["title"], "source": dict(t["source"]), "loop": t["loop"]}
        if t["titles"]:
            d["titles"] = dict(t["titles"])
        if t["seconds"] != (MAX_SECONDS if t["loop"] != "none" else 180.0) and not isinstance(t["loop"], dict):
            d["seconds"] = t["seconds"]
        if t["gain_db"]:
            d["gain_db"] = t["gain_db"]
        if t["volume_db"]:
            d["volume_db"] = t["volume_db"]
        if t["rate"] != p["rate"]:
            d["rate"] = t["rate"]
        if t["channels"] != p["channels"]:
            d["channels"] = t["channels"]
        tracks.append(d)
    return {"rom": p["rom"], "rate": p["rate"], "channels": p["channels"], "tracks": tracks}


# ------------------------------------------------------------------------------------------------ the ROM
class Rom:
    """The player's ROM, opened read only: code (romsound.ROMS), name, kind, read_file(path), read_range(off, n)."""

    def __init__(self, dump, code, kind, path):
        self.dump, self.code, self.kind, self.path = dump, code, kind, path
        self.name = romsound.ROMS[code]["name"]
        self._gba = None
        self._sdat = {}

    def close(self):
        try:
            self.dump.close()
        except Exception:  # noqa: BLE001
            pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def read_file(self, path):
        return self.dump.read_file(path)

    def gba(self):
        if self._gba is None:
            self._gba = self.dump.read_range(0, min(self.dump.size, 32 << 20))
        return self._gba

    def sdat(self, path):
        from . import nds_sseq
        if path not in self._sdat:
            try:
                self._sdat[path] = nds_sseq.Sdat(self.read_file(path))
            except nds_sseq.SseqError as e:
                raise RomMusicError("%s: %s" % (path, e)) from None
        return self._sdat[path]


def _code_of(d, kind):
    if kind == "dxlib-game":
        return getattr(d, "game_code", None) or (getattr(d, "ident", None) or {}).get("game_code")
    return getattr(d, "game_code", None)


def open_rom(path, code=None):
    """Open the player's copy as the game `code` (or as whatever game in romsound.ROMS it is)."""
    from . import dumps
    kinds = [rom_kind(code)] if code else [k for k in ("gba-rom", "nds-rom", "dxlib-game", "j2me-jar")
                                           if k in dumps.KINDS]
    last = None
    for kind in kinds:
        try:
            d = dumps.open_dump(path, kind)
        except dumps.DumpError as e:
            last = e
            continue
        if getattr(d, "collection", False):   # (a Steam collection's game.exe: the game asked for, else its first
            # game the tools take music from)
            want = [code] if code else [k for k, v in romsound.ROMS.items() if v["source"] == kind]
            for g in d.candidates(want):
                got = _code_of(g, kind)
                if got in want:
                    return Rom(g, got, kind, path)
                g.close()
            last = RomMusicError("%s holds no %s" % (getattr(d, "label", "that collection"),
                                                     romsound.ROMS[code]["name"] if code else
                                                     "game the tools take music from"))
            continue
        got = _code_of(d, kind)
        if got in romsound.ROMS and romsound.ROMS[got]["source"] == kind and (code is None or got == code):
            return Rom(d, got, kind, path)
        d.close()
        last = RomMusicError("that is %s, not %s" % (getattr(d, "label", got or "another game"),
                                                     romsound.ROMS[code]["name"] if code else
                                                     "a game the tools take music from"))
    if code:
        raise RomMusicError("choose your %s: %s" % (romsound.ROMS[code]["name"], last))
    raise RomMusicError("that is no game the tools take music from (%s)" % last)


def music_list(rom):
    """What can be picked from this ROM: [{source, label, ...}]."""
    out = []
    if rom.kind == "gba-rom":
        from . import gba_m4a
        try:
            eng = gba_m4a.find_engine(rom.gba())
            songs = gba_m4a.list_songs(rom.gba(), eng)
        except gba_m4a.M4AError as e:
            raise RomMusicError("the ROM's m4a engine: %s" % e) from None
        for s in songs:   # (music: several tracks on the first player; effects play on the others)
            if s.get("tracks", 0) >= 2 and s.get("player") == 0:
                out.append({"source": {"format": "m4a-song", "song": s["id"]},
                            "label": "Song %d (%d tracks)" % (s["id"], s["tracks"]), "tracks": s["tracks"]})
    elif rom.kind == "nds-rom":
        for path in sorted(n for n in getattr(rom.dump, "files", {}) if n.lower().endswith(".sdat")):
            try:
                sd = rom.sdat(path)
            except RomMusicError:
                continue
            for s in sd.sequences():
                if s["bytes"] >= 64:
                    out.append({"source": {"format": "sseq", "sdat": path, "seq": s["name"] or s["index"]},
                                "label": "%s (%s)" % (s["name"] or "sequence %d" % s["index"], path)})
            for i, n in enumerate(sd.names("strm")):
                out.append({"source": {"format": "sdat-strm", "sdat": path, "strm": n or i},
                            "label": "%s (stream, %s)" % (n or "stream %d" % i, path)})
    elif rom.kind == "dxlib-game":
        for n in sorted(getattr(rom.dump, "files", {}) or []):
            if str(n).lower().endswith(".wav"):
                out.append({"source": {"format": "dxlib-wav", "file": n}, "label": n})
    elif rom.kind == "j2me-jar":
        from . import j2me
        for n in sorted((k for k in rom.dump.listing() if k.isdigit()), key=int):
            if j2me.is_midi(rom.read_file(n)):
                out.append({"source": {"format": "j2me-midi", "file": n}, "label": "MIDI %s" % n})
    return out


# ------------------------------------------------------------------------------------------------ rendering
def _np():
    import numpy as np
    return np


def _resample(x, src, dst):
    """float32 (n, 2) at src Hz -> dst Hz (linear)."""
    np = _np()
    if src == dst or not len(x):
        return x
    n = int(len(x) * dst // src)
    t = np.arange(n, dtype=np.float64) * (src / dst)
    idx = np.arange(len(x), dtype=np.float64)
    return np.stack([np.interp(t, idx, x[:, c]) for c in range(x.shape[1])], axis=1).astype(np.float32)


def _raw(rom, t, rate, seconds, tail):
    """(float32 (n, 2) at `rate`, ended, marks [(jump pos, target first pos)] in samples, header loop or None, report)."""
    np = _np()
    s = t["source"]
    f = s["format"]
    if f == "m4a-song":
        from . import gba_m4a
        try:
            eng = gba_m4a.find_engine(rom.gba())
            pcm, rep = gba_m4a.render_song(rom.gba(), s["song"], max_seconds=seconds, engine=eng,
                                           loop_tail=None if tail is None else int(tail * 59.7275) + 1)
        except gba_m4a.M4AError as e:
            raise RomMusicError("song %d: %s" % (s["song"], e)) from None
        x = np.frombuffer(pcm, dtype="<i2").astype(np.float32).reshape(-1, 2)
        fs = rep.get("frame_samples", 0) * rate / gba_m4a.OUT_RATE
        marks = [(int(math.ceil(a * fs)), tr, None if b is None else int(math.ceil(b * fs)))
                 for a, tr, b in rep.get("loop_marks", [])]
        return _resample(x, gba_m4a.OUT_RATE, rate), rep["ended"], marks, None, rep
    if f == "sseq":
        from . import nds_sseq
        try:
            x, rep = nds_sseq.render(rom.sdat(s["sdat"]), s["seq"], rate=rate, max_seconds=seconds,
                                     loop_tail=None if tail is None else int(tail * nds_sseq.UPDATE_HZ) + 1)
        except nds_sseq.SseqError as e:
            raise RomMusicError("%s %s: %s" % (s["sdat"], s["seq"], e)) from None
        us = rep.get("update_samples", 0)
        marks = [(int(round(a * us)), tr, None if b is None else int(round(b * us)))
                 for a, tr, b in rep.get("loop_marks", [])]
        return x, rep["ended"], marks, None, rep
    if f == "sdat-strm":
        sd = rom.sdat(s["sdat"])
        from . import nds_sseq
        try:
            i = sd.index("strm", s["strm"])
            at = sd._info("strm", i, 2)
            raw = sd._file(struct.unpack_from("<H", sd.d, at)[0], "stream %s" % s["strm"])
            hdr = struct.unpack_from("<BBBxHHI", raw, 0x18) if len(raw) >= 0x24 else None
            src_rate, ch, smp = romsound.strm(raw, int(seconds * 65536) + 1)
        except (nds_sseq.SseqError, romsound.RomSoundError, struct.error) as e:
            raise RomMusicError("stream %s: %s" % (s["strm"], e)) from None
        x = np.frombuffer(smp.tobytes(), dtype="<i2").astype(np.float32).reshape(-1, ch)
        x = x[:int(seconds * src_rate)]
        if ch == 1:
            x = np.repeat(x, 2, axis=1)
        loop = None
        if hdr and hdr[1] and hdr[5] < len(x):
            loop = int(hdr[5] * rate / src_rate)
        return _resample(x, src_rate, rate), True, [], loop, {"seconds": round(len(x) / src_rate, 3)}
    if f == "j2me-midi":
        from . import j2me
        try:
            smp, src_rate = j2me.midi_pcm(rom.read_file(s["file"]), "resource " + s["file"], seconds)
        except j2me.J2meError as e:
            raise RomMusicError(str(e)) from None
        x = np.frombuffer(smp.tobytes(), dtype="<i2").astype(np.float32).reshape(-1, 2)
        return _resample(x, src_rate, rate), True, [], 0, {"seconds": round(len(x) / src_rate, 3)}
    try:
        smp, ch, src_rate = romsound.wav_pcm(rom.read_file(s["file"]), s["file"], seconds)
    except romsound.RomSoundError as e:
        raise RomMusicError(str(e)) from None
    x = np.frombuffer(smp.tobytes(), dtype="<i2").astype(np.float32).reshape(-1, ch)
    if ch == 1:
        x = np.repeat(x, 2, axis=1)
    return _resample(x, src_rate, rate), True, [], 0, {"seconds": round(len(x) / src_rate, 3)}


def find_loop(marks):
    """(loop start, loop end) in samples from the jumps' marks [(jump, track, target first played)]: the track whose
    first loop jump comes last sets the end, its loop's length the start; None when no track looped."""
    first = {}
    for pos, tr, tgt in marks:
        if tgt is not None and tgt < pos and tr not in first:
            first[tr] = (pos, tgt)
    if not first:
        return None
    pos, tgt = max(first.values())
    return tgt, pos


def render_track(rom, t, p=None):
    np = _np()
    rate, ch = t["rate"], t["channels"]
    loop = t["loop"]
    auto = loop == "auto"
    secs = loop["end"] + 0.05 if isinstance(loop, dict) else t["seconds"]
    x, ended, marks, hdr_loop, rep = _raw(rom, t, rate, secs, LOOP_TAIL if auto else None)
    _need(len(x) >= rate // 4, "%s renders to less than a quarter second" % t["cue"])
    ls = le = None
    if auto:
        lp = find_loop(marks)
        if lp:
            ls, le = lp
            tail = min(int(LOOP_TAIL * rate), le - ls, len(x) - le)
            if tail > 0:
                fade = min(int(FADE * rate), ls)
                if fade:
                    w = np.linspace(0, 1, fade, endpoint=False, dtype=np.float32)[:, None]
                    x[ls - fade:ls] = x[ls - fade:ls] * (1 - w) + x[le - fade:le] * w
                x[ls:ls + tail] = x[le:le + tail]
            x = x[:le]
        elif hdr_loop is not None:
            ls, le = hdr_loop, len(x)
        else:
            _need(ended, "%s neither loops nor ends in %g s: give it a loop (start and end) or \"none\" with its "
                         "seconds" % (t["cue"], t["seconds"]))
    elif isinstance(loop, dict):
        ls, le = int(round(loop["start"] * rate)), int(round(loop["end"] * rate))
        _need(le <= len(x) + rate // 10, "%s: its loop ends at %.2f s, after the song (%.2f s)" % (
            t["cue"], loop["end"], len(x) / rate))
        le = min(le, len(x))
        _need(0 <= ls < le, "%s: its loop is outside the song" % t["cue"])
        x = x[:le]
    if ch == 1:
        x = x.mean(axis=1, keepdims=True)
    peak = float(np.abs(x).max()) if len(x) else 0.0
    _need(peak > 0, "%s is silent" % t["cue"])
    g = PEAK / peak * 10 ** (t["gain_db"] / 20.0)
    pcm = np.clip(np.round(x * g), -32768, 32767).astype(np.int16)
    return {"pcm": pcm, "rate": rate, "channels": ch, "loop_start": ls if ls is not None else 0,
            "loop_length": (le - ls) if ls is not None else 0, "seconds": round(len(pcm) / rate, 3),
            "report": {k: rep[k] for k in ("seconds", "ended", "notes", "warnings") if k in rep}}


def track_bank(cue, r):
    from . import xact
    loop = 255 if r["loop_length"] else 0
    sb = xact.music_soundbank(cue, None, loop_count=loop, build_time=(0, 0))
    wb = xact.music_wavebank(cue, r["pcm"], r["rate"], r["loop_start"], r["loop_length"], build_time=(0, 0))
    return xact.write_soundbank(sb), xact.write_wavebank(wb)


def track_info(r, xwb):
    return {"seconds": r["seconds"], "rate": r["rate"], "channels": r["channels"], "codec": "PCM",
            "loop": bool(r["loop_length"]), "loop_start_s": round(r["loop_start"] / r["rate"], 3),
            "loop_end_s": round((r["loop_start"] + r["loop_length"]) / r["rate"], 3), "bytes": len(xwb), "loop_start": r["loop_start"], "loop_length": r["loop_length"],
            "sha256": hashlib.sha256(xwb).hexdigest()}


def render(p, rom, progress=None, only=None):
    """{cue: {"xsb", "xwb", "info"}} of every track (only: a set of cues). progress(done, total, title)."""
    _need(rom.code == p["rom"], "the recipe is for %s, not %s" % (romsound.ROMS[p["rom"]]["name"], rom.name))
    out = {}
    todo = [t for t in p["tracks"] if only is None or t["cue"] in only]
    for i, t in enumerate(todo):
        if progress:
            progress(i, len(todo), t["title"])
        r = render_track(rom, t, p)
        xsb, xwb = track_bank(t["cue"], r)
        out[t["cue"]] = {"xsb": xsb, "xwb": xwb, "info": track_info(r, xwb), "report": r["report"]}
    if progress:
        progress(len(todo), len(todo), "")
    return out
