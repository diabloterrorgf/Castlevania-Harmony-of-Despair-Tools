"""The game's own sound effects, for the Enemy Maker's sound picker (`sound N` in an enemy's AI).

A number N is what the AI's `sound N` and the enemies' own code pass to the game's sound call (sub_82250AD8 ->
sub_82591790): the game looks N up in its table of 0x1683 names (soundnames.py) and plays
the cue of that name from its loaded sound banks. The sound effects are the cues of data/sound/SE_Presets.xsb, whose
waves are in SE_Enemy / SE_Gimmik / SE_Player / SE_System / VX_Enemy _Preset.xwb (XMA). Numbers whose name has no cue
there play nothing (most of the table: the banks hold 538 cues).

  catalog()        [{"id", "name", "group"}] of the numbers that play something, sorted by number
  preview(n)       the path of an MP3 of sound n's first wave (made once with ffmpeg, kept in library/gamesounds),
                   or None (no such sound, no ffmpeg, the game's files missing)
  name_of(n)       its name ("" for a number out of range)

Nothing of the game is copied into the tools: the names are read from the player's own game files, and the previews are
made from them into the player's own library folder.
"""
import os
import re
import shutil
import struct
import subprocess
import tempfile
import threading

from . import library, soundnames, xact
from .soundnames import SOUND_DIR

BANK = "SE_Presets.xsb"
CACHE = os.path.join(library.ROOT, "library", "gamesounds")
# a name's group, by its prefix (the game's own naming: SE_EN_ enemies, SE_PL_ players, ...)
GROUPS = (("SE_EN_", "enemy"), ("SE_BOSS_", "boss"), ("SE_BS_", "boss"), ("SE_GM_", "gimmick"), ("SE_GIM_", "gimmick"),
          ("SE_PL_", "player"), ("SE_SY_", "system"), ("SE_SYS_", "system"), ("VX_", "voice"))

_lock = threading.Lock()
_bank = None   # (soundbank, {wave bank name: path}, {cue name: cue}) for the game data read last


def names():
    """The table: index n = sound n's name ("": the game's files don't say it)."""
    return soundnames.names()


def name_of(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    t = names()
    return t[n] if 0 <= n < len(t) else ""


def group_of(name):
    for p, g in GROUPS:
        if name.startswith(p):
            return g
    return "other"


def _sound_dir(game_data=None):
    return os.path.join(game_data or library.GAME_DATA, SOUND_DIR)


def _load(game_data=None):
    """The sound bank and its cues (cached per folder); None when the game's files are not there."""
    global _bank
    d = _sound_dir(game_data)
    with _lock:
        if _bank and _bank[0] == d:
            return _bank[1]
        p = os.path.join(d, BANK)
        try:
            with open(p, "rb") as f:
                sb = xact.read_soundbank(f.read(), check_crc=False)
        except (OSError, ValueError, struct.error, LookupError):   # (missing, or a damaged bank: no sounds, no crash)
            return None
        cues = {c.name: c for c in sb.cues}
        _bank = (d, (sb, cues))
        return _bank[1]


def catalog(game_data=None):
    """[{"id", "name", "group"}] of the numbers whose name is a cue of the sound bank (empty without the game's files)."""
    got = _load(game_data)
    if not got:
        return []
    _, cues = got
    return [{"id": i, "name": n, "group": group_of(n)} for i, n in enumerate(names()) if n and n in cues]


def _first_wave(sb, cue):
    """(wave bank name, track) of a cue's first wave, or None."""
    def of_sound(i):
        if not isinstance(i, int) or not 0 <= i < len(sb.sounds):
            return None
        s = sb.sounds[i]
        if not s.complex:
            return s.wavebank, s.track
        for c in s.clips:
            for e in c.events or ():
                # PlayWave (1), and the game's usual type 4 (PlayWave with a random pitch / volume: its first 10 bytes
                # are PlayWave's, unknown, flags, track u16, wave bank u8, ...; the variation's ranges after them)
                if e.type in (1, 4) and len(e.payload) >= 5:
                    return e.payload[4], int.from_bytes(e.payload[2:4], "big")
        return None
    if cue.sound is not None:
        w = of_sound(cue.sound)
    else:
        w = None
        v = sb.variations[cue.variation] if isinstance(cue.variation, int) and 0 <= cue.variation < len(sb.variations) else None
        for ent in (v.entries if v else ()):
            if v.type in (0, 4):     # (a wave: track, wave bank)
                w = (ent[1], ent[0])
            elif v.type in (1, 3):   # (a sound)
                w = of_sound(ent[0])
            if w:
                break
    if not w or not 0 <= w[0] < len(sb.wavebank_names):
        return None
    return sb.wavebank_names[w[0]], w[1]


_SAFE = re.compile(r"^[A-Za-z0-9_]{1,64}$")


def preview(n, game_data=None):
    """An MP3 of sound n's first wave (made once), or None."""
    name = name_of(n)
    got = _load(game_data)
    if not name or not _SAFE.match(name) or not got:
        return None
    sb, cues = got
    cue = cues.get(name)
    if cue is None:
        return None
    out = os.path.join(CACHE, name + ".mp3")
    if os.path.isfile(out):
        return out
    w = _first_wave(sb, cue)
    if not w or not _SAFE.match(w[0]):
        return None
    from . import xmatracks
    ff = xmatracks.ffmpeg_path()
    if not ff:
        return None
    try:
        with open(os.path.join(_sound_dir(game_data), w[0] + ".xwb"), "rb") as f:
            wb = xact.read_wavebank(f.read())
    except (OSError, ValueError, struct.error, LookupError):
        return None
    if not 0 <= w[1] < len(wb.entries):
        return None
    e = wb.entries[w[1]]
    os.makedirs(CACHE, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="hodsnd_")
    try:
        src = os.path.join(tmp, "in.wav")
        if e.fmt.tag == xact.TAG_XMA:
            data = xmatracks.entry_to_riff(e)
        else:
            return None
        with open(src, "wb") as f:
            f.write(data)
        part = out + ".part"
        r = xmatracks._run([ff, "-v", "error", "-y", "-i", src, "-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3", part],
                           timeout=60)
        if r.returncode or not os.path.isfile(part):
            return None
        os.replace(part, out)
        return out
    except (OSError, ValueError, struct.error, LookupError, subprocess.SubprocessError):
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
