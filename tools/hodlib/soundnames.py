"""The names of the game's sounds, read from the player's own copy of the game.

The game's program has a table of 0x1683 names (0x821091C0, 0x80 bytes a name in title update 2): sound N is the N-th. Each of them is
also the name of a cue in one of the game's sound banks (data/sound/*.xsb), so our tools hold no names: game_sound_marks.txt has a
mark for each place of the table (the first 8 hex digits of the SHA-256 of its name, all different), and a cue of the banks whose mark
is on line N is sound N.

  number(name)     N, or None: no sound of the game has this name (needs no game files)
  names()          the table: names()[N] is sound N's name, "" when the game's files don't say it
  known()          the names as a set for checks: `name in known()` is right without the game's files, too
  names_file(dir)  names() as a file for the enemy runner (tools/enemyrun: `soundnames`)
"""
import glob
import hashlib
import os
import struct
import threading

from . import library, xact

MARKS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "game_sound_marks.txt")
COUNT = 0x1683   # (sub_82591790: cmplwi r3,0x1683)
SOUND_DIR = os.path.join("data", "sound")

_lock = threading.Lock()
_marks = None    # {mark: N}
_names = None    # (what the sound folder looked like, the table read from it)


def mark(name):
    return hashlib.sha256(name.encode("utf-8", "replace")).hexdigest()[:8]


def _numbers():
    global _marks
    if _marks is None:
        with open(MARKS_FILE, encoding="ascii") as f:
            rows = [ln.strip() for ln in f if not ln.startswith("#")]
        _marks = {m: n for n, m in enumerate(rows)}
    return _marks


def number(name):
    """The number of the game's sound of this name, or None."""
    return _numbers().get(mark(name)) if isinstance(name, str) else None


def names(game_data=None):
    """The table, a list of COUNT names: "" for a sound that no bank of the game's sound folder names (or there is no game)."""
    global _names
    banks = []
    for p in sorted(glob.glob(os.path.join(glob.escape(os.path.join(game_data or library.GAME_DATA, SOUND_DIR)), "*.xsb"))):
        try:
            s = os.stat(p)
            banks.append((p, s.st_size, s.st_mtime_ns))
        except OSError:
            continue
    with _lock:
        if _names is None or _names[0] != banks:
            table = [""] * COUNT
            for p, *_ in banks:
                try:
                    with open(p, "rb") as f:
                        cues = xact.read_soundbank(f.read(), check_crc=False).cues
                except (OSError, ValueError, struct.error, LookupError):   # (a damaged bank: its names are not known)
                    continue
                for c in cues:
                    n = number(c.name)
                    if n is not None:
                        table[n] = c.name
            _names = banks, table
        return _names[1]


class Known(set):
    """The game's sound names. A name is in it when the game has it, whether or not the game's files are there."""
    def __contains__(self, name):
        return set.__contains__(self, name) or number(name) is not None


def known():
    return Known(n for n in names() if n)


def names_file(folder):
    """The table as a text file in `folder`, sound 0 on its third line -> its path."""
    path = os.path.join(folder, "game_sounds.txt")
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("# The game's sound names, from this game's own files:\n# sound 0 on the next line\n" + "".join("%s\n" % (n or "?%d" % i) for i, n in enumerate(names())))
    return path
