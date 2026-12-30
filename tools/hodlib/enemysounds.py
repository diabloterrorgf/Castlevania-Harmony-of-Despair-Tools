"""A custom enemy's own sounds (the Enemy Maker's Sounds list): imported audio, its voice bank, and the names the
engines play.

Each sound is kept as a WAV file in the project's assets (projects/assets, as the bestiary pictures are): PCM16 mono
22050 Hz, the format of the CotM enemies' banks (hodlib/cotm_enemy_audio.py) and the cheapest the game plays.
import_sound() makes one from any audio file ffmpeg reads (wav, mp3, ogg, flac, m4a...).

At install (customenemies.finalize, once the package and the enemy's game name are known) the enemy's sounds become
one voice bank in its package's data/sound/: VX_ENEMY_<tag>.xsb/.xwb and the Japanese-voice twin VXJ_ENEMY_<tag>
(the game loads VXJ_ when Japanese voices are on, sub_825912B8), each with one cue per sound, VX_<tag>_S00,
VX_<tag>_S01... (VXJ_<tag>_S00... in the twin: the game swaps a cue name's VX_ for VXJ_ as it swaps the bank's,
sub_82239218). Cue names must be unique across all loaded banks (the game plays the first match), so the tag is the
enemy's own:
  clone of a DLC enemy        C_<its 5 letters> (DLL_AB12C -> C_AB12C): its module loads the bank (hodai_engine.cpp,
                              the "HAIS" record in its AI area, enemyclone.write_sounds)
  copy of a base-game enemy   B_<class>_<package><slot> (zombi.190 -> B_zombi_190): the HoD proxy loads it (a
                              "sound" line in hodmods/baseclones.txt)
The script plays them by name: `sound "NAME"` (hodlib/enemyai.py own_sound: the name's place in the list).

Public:
  MAX_SOUNDS, MAX_SECONDS, MAX_BANK_BYTES, RATE, NAME_RE
  import_sound(src, assets_dir, stem)      -> (file name in assets_dir, seconds)
  read_wav(path)                           -> (little-endian PCM16 mono bytes, frames)
  clean_sounds(label, sounds)              -> the checked list [{"name", "file"}] (raises SoundError); a sound may say
                                              "heard": "everywhere" (else it fades with the distance)
  clone_tag(clone_name), copy_tag(game_name), bank_name(tag, jp=False), cue_name(tag, i, jp=False)
  build_bank(tag, clips)                   -> {file name: bytes} (both languages)
  bank_bytes(clips)                        -> the size of one language's pair (for the limits and the estimate)
"""
import json
import os
import re
import struct
import subprocess
import tempfile
import shutil
import wave

from . import cotm_enemy_audio as cea
from . import cotm_nathan_audio as cna

RATE, CHANNELS = 22050, 1
MAX_SOUNDS = 16              # (enemyai.MAX_SOUNDS: the script's own_sound N is 0..15)
MAX_SECONDS = 10.0           # one sound
MAX_BANK_BYTES = 512 * 1024  # one language's .xwb + .xsb (about 11 s in all): all game sound shares one 16 MiB heap
                             # (docs/research/SOUND_HEAP.md; a bank that does not fit loads silently as nothing), so
                             # the sound memory estimate counts it with the level's other banks
CATEGORY = cea.CATEGORY      # (as the CotM enemies' banks and VX_ENEMY_FC_DRACULA's: the game's voice category)
VOLUME = cea.VOLUME
NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_ \-]{0,23}\Z")   # (enemyai.SOUND_NAME_RE)
FILE_RE = re.compile(r"^[A-Za-z0-9_\-]{1,60}\.wav\Z")             # (a sound's file in the assets folder)
TAG_RE = re.compile(r"^[A-Za-z0-9_]{1,24}\Z")
IMPORT_EXT = (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac", ".wma", ".opus", ".aif", ".aiff")


class SoundError(ValueError):
    pass


def _need(ok, msg):
    if not ok:
        raise SoundError(msg)


# ----------------------------------------------------------------------------------------------------- names
def clone_tag(clone_name):
    """DLL_AB12C -> C_AB12C (a clone's name is unique among modules: customenemies.CLONE_NAME_RE)."""
    m = re.match(r"^DLL_([A-Za-z0-9]{5})\Z", str(clone_name))
    _need(m, "bad clone name %r" % str(clone_name)[:20])
    tag = "C_" + m.group(1)
    # (a bank name ending in SEL goes to the game's never-unloaded group with Japanese voices on: hodai_sound.h)
    return tag + "_" if tag.endswith("SEL") else tag


def copy_tag(game_name):
    """zombi.190 -> B_zombi_190 (a base-game copy's game name: customenemies.BASE_GAME_NAME_RE)."""
    m = re.match(r"^([A-Za-z0-9_]{1,6})\.([0-9]{3,9}|[0-9]{3,9}x[0-9]{1,9})\Z", str(game_name))
    _need(m, "bad game name %r" % str(game_name)[:20])
    return "B_%s_%s" % (m.group(1), m.group(2))


def bank_name(tag, jp=False):
    _need(TAG_RE.match(str(tag)), "bad sound tag %r" % str(tag)[:30])
    return ("VXJ_ENEMY_" if jp else "VX_ENEMY_") + tag


def cue_name(tag, i, jp=False):
    _need(TAG_RE.match(str(tag)) and isinstance(i, int) and 0 <= i < MAX_SOUNDS, "bad cue")
    return "%s_%s_S%02d" % ("VXJ" if jp else "VX", tag, i)


# --------------------------------------------------------------------------------------------------- the list
MAX_ROM_SPEC = 2048          # (a sound from a ROM: its romsound source's JSON)


def clean_sounds(label, sounds, rom=False):
    """A custom enemy's "sounds" as a level or the library holds them -> [{"name", "file"}], checked: at most
    MAX_SOUNDS, names as NAME_RE and unique (ignoring case, as the script finds them), files as FILE_RE. rom: (an enemy
    made from scratch, 2026-12-05) a sound may be {"name", "rom": {romsound source}} instead, decoded from the
    player's ROM at install (ownrom.py; its build's ROM block checks it there)."""
    if sounds in (None, []):
        return []
    _need(isinstance(sounds, list), "%s: its sounds are damaged" % label)
    _need(len(sounds) <= MAX_SOUNDS, "%s: at most %d sounds of its own" % (label, MAX_SOUNDS))
    out, seen = [], set()
    for s in sounds:
        _need(isinstance(s, dict), "%s: a sound is damaged" % label)
        name, f = s.get("name"), s.get("file")
        _need(isinstance(name, str) and NAME_RE.match(name),
              "%s: bad sound name %r (1 to 24 letters, digits, spaces, _ or -)" % (label, str(name)[:30]))
        _need(name.lower() not in seen, "%s: two sounds are named %r" % (label, name))
        seen.add(name.lower())
        heard = s.get("heard", "near")
        _need(heard in ("near", "everywhere"), "%s: sound %r: heard is \"near\" or \"everywhere\"" % (label, name))
        far = {"heard": heard} if heard == "everywhere" else {}   # (the default is left out: old lists stay as they are)
        if s.get("rom") is not None:
            _need(rom, "%s: sound %r comes from a ROM: only an enemy made from scratch with a ROM block has those"
                  % (label, name))
            r = s["rom"]
            try:
                ok = isinstance(r, dict) and isinstance(r.get("format"), str) and (
                    len(json.dumps(r, separators=(",", ":"))) <= MAX_ROM_SPEC)
            except (TypeError, ValueError, RecursionError):
                ok = False
            _need(ok and f is None, "%s: sound %r's ROM source is damaged" % (label, name))
            out.append(dict({"name": name, "rom": json.loads(json.dumps(r))}, **far))
            continue
        _need(isinstance(f, str) and FILE_RE.match(f), "%s: sound %r has a bad file name" % (label, name))
        out.append(dict({"name": name, "file": f}, **far))
    return out


def nears(sounds):
    """[bool] a sound of a checked list: it fades with the distance (all but "heard": "everywhere")."""
    return [s.get("heard") != "everywhere" for s in sounds]


def names(sounds):
    """The names, in order (what enemyai.check's `sounds` takes)."""
    return [s["name"] for s in sounds or []]


# -------------------------------------------------------------------------------------------------- the audio
def read_wav(path):
    """A sound's WAV (PCM16 mono 22050 Hz, as import_sound writes it) -> (little-endian PCM16 bytes, frames)."""
    try:
        with wave.open(path, "rb") as w:
            _need(w.getnchannels() == CHANNELS and w.getsampwidth() == 2 and w.getframerate() == RATE,
                  "%s is not 16-bit mono %d Hz (import it again)" % (os.path.basename(path), RATE))
            n = w.getnframes()
            _need(0 < n <= int(MAX_SECONDS * RATE) + 1, "%s is empty or longer than %g s" % (os.path.basename(path), MAX_SECONDS))
            data = w.readframes(n)
    except (OSError, EOFError, wave.Error) as e:
        raise SoundError("%s can't be read (%s)" % (os.path.basename(path), e))
    _need(len(data) == n * 2, "%s is cut short" % os.path.basename(path))
    return data, n


def _ffmpeg():
    from . import xmatracks
    return xmatracks.ffmpeg_path()


def import_sound(src, assets_dir, stem):
    """Any audio file ffmpeg reads -> a WAV of it in assets_dir (PCM16 mono 22050 Hz, cut to MAX_SECONDS, peaks
    kept as they are), named <stem>.wav (stem as FILE_RE without the extension; an existing file of that name is
    replaced). -> (file name, seconds). Raises SoundError (no ffmpeg, not audio, silent)."""
    _need(isinstance(stem, str) and FILE_RE.match(stem + ".wav"), "bad sound file name %r" % str(stem)[:40])
    _need(os.path.isfile(src), "the file %s is not there" % os.path.basename(str(src)))
    ff = _ffmpeg()
    from . import ffmpegtools
    _need(ff, "importing sounds needs ffmpeg: get it from the Music page (it downloads it once)")
    os.makedirs(assets_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="hodesnd_")
    try:
        part = os.path.join(tmp, "out.wav")
        args = [ff, "-v", "error", "-y", *ffmpegtools.input_args(src), "-vn", "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le",
                "-t", "%g" % MAX_SECONDS, "-f", "wav", part]
        try:
            r = subprocess.run(args, capture_output=True, timeout=120,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as e:
            raise SoundError("ffmpeg could not be run (%s)" % e)
        _need(r.returncode == 0 and os.path.isfile(part),
              "%s is not audio ffmpeg can read%s" % (os.path.basename(src), (": " + r.stderr.decode("utf-8", "replace")
                                                                               .strip().splitlines()[-1][:120])
                                                     if r.stderr.strip() else ""))
        # (ffmpeg's WAV may carry extra chunks or an open length: written again plainly)
        try:
            with wave.open(part, "rb") as w:
                data = w.readframes(w.getnframes())
                ok = w.getnchannels() == 1 and w.getsampwidth() == 2 and w.getframerate() == RATE
        except (OSError, EOFError, wave.Error):
            ok, data = False, b""
        _need(ok and len(data) >= 2, "%s holds no sound" % os.path.basename(src))
        data = data[:len(data) // 2 * 2]
        _need(any(data[i:i + 2] != b"\0\0" for i in range(0, len(data), 2)), "%s is silent" % os.path.basename(src))
        name = stem + ".wav"
        out = os.path.join(assets_dir, name)
        with wave.open(out + ".part", "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(data)
        os.replace(out + ".part", out)
        return name, round(len(data) / 2 / RATE, 3)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _big_endian(le):
    """Little-endian PCM16 -> big-endian (the wave bank's, as the 360 reads it)."""
    b = bytearray(le)
    b[0::2], b[1::2] = le[1::2], le[0::2]
    return bytes(b)


def bank_bytes(clips):
    """One language's .xwb + .xsb size for clips [(little-endian PCM16, frames)]."""
    xwb = cna.wavebank("X", [(_big_endian(d), n) for d, n in clips], RATE, CHANNELS)
    return len(xwb) + len(cea.soundbank("X", ["X%d" % i for i in range(len(clips))], near=True))


def build_bank(tag, clips, near=True):
    """The enemy's voice bank in both languages -> {"VX_ENEMY_<tag>.xsb": bytes, ".xwb", "VXJ_ENEMY_<tag>.xsb",
    ".xwb"}. clips: [(little-endian PCM16 mono 22050 Hz, frames)], in the Sounds list's order (cue i = sound i).
    near: the sound fades with the distance as the game's own do; one for all or one a sound (nears())."""
    _need(0 < len(clips) <= MAX_SOUNDS, "an enemy has 1 to %d sounds of its own" % MAX_SOUNDS)
    be = [(_big_endian(d), n) for d, n in clips]
    files = {}
    for jp in (False, True):
        b = bank_name(tag, jp)
        cues = [cue_name(tag, i, jp) for i in range(len(clips))]
        xwb = cna.wavebank(b, be, RATE, CHANNELS)
        xsb = cea.soundbank(b, cues, CATEGORY, VOLUME, near)
        cea.verify(xsb, xwb, cues, CATEGORY, VOLUME, CHANNELS, near)
        files[b + ".xsb"], files[b + ".xwb"] = xsb, xwb
    _need(len(files[bank_name(tag) + ".xsb"]) + len(files[bank_name(tag) + ".xwb"]) <= MAX_BANK_BYTES,
          "its sounds are too long together (at most %d KB; about %d s)" % (MAX_BANK_BYTES // 1024,
                                                                          MAX_BANK_BYTES // (RATE * 2)))
    return files


def bank_from_assets(tag, sounds, assets_dir):
    """build_bank from the WAV files a checked Sounds list names (in assets_dir)."""
    clips = []
    for s in sounds:
        clips.append(read_wav(os.path.join(assets_dir, s["file"])))
    return build_bank(tag, clips, nears(sounds))
