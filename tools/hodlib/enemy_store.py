"""What a game's reader found out about an enemy, kept on this PC (Enemy Import, docs/research/ENEMY_IMPORT.md).

Reading an enemy runs the original's code for 1 to 40 seconds (cotm_enemies.read), so each result is kept:

  <loader data>/enemy-reads/<game>-<the ROM's SHA-1, 12 digits>/<enemy>.json

<loader data> is the Mod Loader's data folder beside the tools, where the taken ROM files are too (scratch/ownrom.py). The files hold
numbers of the player's own game: they stay on this PC, no package, share or level carries them, and they can be deleted at any time.

A kept result counts only for the same ROM and the same reader: `reader_mark` is made from the reader's own compiled code, so a changed
reader reads anew by itself. The packaged tools can't show theirs: there the mark is that of the build, so each new version reads anew. A damaged file is read anew too.
"""
import hashlib
import importlib.util
import json
import os
import re
import threading
import types

FOLDER = "enemy-reads"
FORMAT = "hod-enemy-read"
# game: (reader module, the modules its results come from, the picture table whose ids it names)
READERS = {"cotm": ("cotm_enemies", ("cotm_enemies", "enemy_watch", "cotm_gfx", "gba_art", "arm7"), "cotm.json"),
           "aos": ("aos_enemies", ("aos_enemies", "castle_room", "enemy_parts", "enemy_watch", "gba_art", "arm7"), "aos.json"),
           "hodis": ("hodis_enemies", ("hodis_enemies", "castle_room", "enemy_parts", "enemy_watch", "gba_art", "arm7"), "hodis.json"),
           "por": ("por_enemies", ("por_enemies", "ds_room", "ds_death", "castle_room", "enemy_parts", "enemy_watch", "romart", "arm7", "arm9"), "por.json"),
           "ooe": ("ooe_enemies", ("ooe_enemies", "ds_room", "ds_death", "castle_room", "enemy_parts", "enemy_watch", "romart", "nds_sseq", "arm7", "arm9"), "ooe.json")}
KEY_RE = re.compile(r"([a-z0-9]{1,16}):([a-z0-9_]{1,60})\Z")
_marks = {}
_locks = {}
_guard = threading.Lock()


class StoreError(ValueError):
    pass


def root():
    from .scratch import ownrom
    return os.path.join(ownrom.data_dir(), FOLDER)


def _feed(h, c):
    """A code object without its places in files: the same source gives the same mark in every folder."""
    if isinstance(c, types.CodeType):
        h.update(b"code" + c.co_code)
        for part in (c.co_names, c.co_varnames, c.co_freevars, c.co_consts):
            _feed(h, part)
    elif isinstance(c, (tuple, list)):
        h.update(b"(%d" % len(c))
        for x in c:
            _feed(h, x)
    elif isinstance(c, frozenset):
        _feed(h, sorted(c, key=repr))
    else:
        h.update(repr(c).encode("utf-8") + b";")


def _code(name):
    """A module's compiled code, or None where its loader can't give it (the packaged tools: Nuitka's has no get_code)."""
    get = getattr(importlib.util.find_spec("%s.%s" % (__package__, name)).loader, "get_code", None)
    return get("%s.%s" % (__package__, name)) if get else None


def _build():
    """What the program was built from (built_from.json beside it, tools/build_exe.py); in the shipped package, which has no such file, the program file itself."""
    from . import apprun
    exe = apprun.program()
    try:
        with open(os.path.join(os.path.dirname(exe), "built_from.json"), encoding="utf-8") as f:
            return str(json.load(f)["sources"])
    except (OSError, ValueError, KeyError, TypeError):
        st = os.stat(exe)
        return "%d %d" % (st.st_size, st.st_mtime_ns)


def reader_mark(game):
    if game not in _marks:
        _, modules, table = READERS[game]
        h = hashlib.sha256()
        for name in modules:
            code = _code(name)
            _feed(h, code if code is not None else (name, _build()))
        from .scratch import ownrom
        with open(os.path.join(ownrom.tables_dir(), table), "rb") as f:
            h.update(f.read())
        _marks[game] = h.hexdigest()[:16]
    return _marks[game]


def _path(game, sha1, name):
    return os.path.join(root(), "%s-%s" % (game, sha1[:12]), name + ".json")


def _kept(path, want):
    try:
        with open(path, encoding="utf-8") as f:
            j = json.load(f)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(j, dict) or any(j.get(k) != v for k, v in want.items()) or not isinstance(j.get("data"), dict):
        return None
    text = json.dumps(j["data"], sort_keys=True)
    return j["data"] if hashlib.sha256(text.encode()).hexdigest() == j.get("sum") else None


def _want(game, sha1, key):
    return {"format": FORMAT, "reader": reader_mark(game), "rom": sha1, "key": key}


def _split(key):
    m = KEY_RE.match(key) if isinstance(key, str) else None
    if not m or m[1] not in READERS:
        raise StoreError("no reader for %r" % (key,))
    return m[1], m[2]


def has(rom, key):
    """Is this enemy kept, so that `read` answers at once? rom: the reader's Rom."""
    game, name = _split(key)
    sha1 = hashlib.sha1(rom.data).hexdigest()
    return _kept(_path(game, sha1, name), _want(game, sha1, key)) is not None


def read(rom, key, progress=None):
    """The reader's read(rom, key), kept. progress(done, steps) is called while it reads; what it raises ends the reading and
    nothing is kept. A folder that can't be written in only means that nothing is kept."""
    game, name = _split(key)
    reader = importlib.import_module("." + READERS[game][0], __package__)
    rom = rom if isinstance(rom, reader.Rom) else reader.Rom(rom)
    sha1 = hashlib.sha1(rom.data).hexdigest()
    path, want = _path(game, sha1, name), _want(game, sha1, key)
    with _guard:
        lock = _locks.setdefault(path, threading.Lock())
    with lock:                                   # (two tabs asking for one enemy: read once)
        data = _kept(path, want)
        if data is not None:
            return data
        data = json.loads(json.dumps(reader.read(rom, key, progress)))
        text = json.dumps(data, sort_keys=True)
        tmp = "%s.%d-%d.tmp" % (path, os.getpid(), threading.get_ident())
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(dict(want, sum=hashlib.sha256(text.encode()).hexdigest(), data=data), f)
            os.replace(tmp, path)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return data
