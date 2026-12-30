"""OpenHoD starts with the mods of its last start (docs/research/OPENHOD_LAUNCHER_SPEC.md 4b): the Mod Loader's side.

Started without HoD Tools (its exe, a shortcut, Steam, Discord's Join), the game runs what the Mod Loader's last start
handed it: <exe folder>\\hodmods\\last_start.json names the six mod variables and what the set is made of. The game
(the fork's src/hod/laststart.h) uses it only when every part is still as it was; else it says so and offers HoD Tools.

{"format": 1, "id", "tools", "mods": how many, "env": {name: value}, "save_root", "game_root", "update_root", "id_file",
 "absent": [path], "texts": [{"path", "sha256"}], "files": [{"path", "size", "time"}],
 "trees": [{"path", "content": bool, "skip": [file name prefix], "count", "sha256"}]}
  texts   small files by their content; "" = not there
  files   by size and time; size -1 = not there. time: decimal text, 100 ns since 1601 (Windows), ns since 1970 (others)
  trees   every file below a folder: the SHA-256 of the lines "<path with />|<size>|<time, or SHA-256 with content>\\n",
          sorted by the path's UTF-8 bytes. Links to folders are not followed.
{"format": 1, "changed": true, "mods": how many the last start had}: a start was being set up, or a start that is no "last start" (the editor's Play, a test)
has changed the set since.

begin()    before anything of a start is written: from here on the old record counts no more. Two marks: the record says
           "changed", and the file id_file names, beside the set, is gone (so also where the game's folder can't be written).
prepare()  the record of this start, put together before the game runs; what the start wrote goes to the disk for good.
write()    the record, right after the game was started.
"""
import hashlib
import json
import os
import time
import uuid

FOLDER = "hodmods"
FILE = "last_start.json"
ID_FILE = "last_start.id"          # (in the feature data folder)
FEATURE = "last-start"             # (the build's stamp: it reads the record)
SETTING = "last_mods"              # (config.json; on unless it is false)
VARS = ("HOD_FEATURES", "HOD_FEATURE_DATA", "HOD_BEHAVIOUR", "HOD_REDIRECTS", "HOD_WASM_AOT_DIR", "HOD_OVERLAY_STYLE")
UNREAD = ("HOD_KINDS", "HOD_COLLSHAPES")   # (the HoD proxy's: no OpenHoD build reads them)
PATH_VARS = ("HOD_FEATURE_DATA", "HOD_REDIRECTS", "HOD_WASM_AOT_DIR")
OPT_OUT = "HOD_NO_LAST_START"      # (in a game's environment: that start goes without the record)
HODMODS_TEXTS = ("identity.txt", "items.json", "characters.json", "modules.txt", "baseclones.txt")
STAMPS = ("openhod.json", "hodfork.json")
LIBRARIES = (".dll", ".so")
_1601 = 116444736000000000         # (1970 in 100 ns since 1601)


class NotRecorded(Exception):
    """Why this start can't be the one the game goes by later (a sentence's end: "...: <why>")."""


def path_for(exe):
    return os.path.join(os.path.dirname(os.path.abspath(exe)), FOLDER, FILE)


def _time(st):
    return st.st_mtime_ns // 100 + _1601 if os.name == "nt" else st.st_mtime_ns


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def text_sha(path):
    return _sha(path) if os.path.isfile(path) else ""


def file_mark(path):
    if not os.path.isfile(path):
        return {"path": path, "size": -1, "time": "0"}
    st = os.stat(path)
    return {"path": path, "size": st.st_size, "time": str(_time(st))}


def _walk(folder, rel=""):
    for e in os.scandir(os.path.join(folder, *rel.split("/")) if rel else folder):
        name = rel + "/" + e.name if rel else e.name
        if e.is_dir():
            if not e.is_symlink() and not getattr(e, "is_junction", lambda: False)():
                yield from _walk(folder, name)
        elif e.is_file():
            yield name


def listing(folder, content=False, skip=()):
    """{path below the folder: "size|time or SHA-256"}; {} for no folder. Raises OSError, or UnicodeEncodeError for a
    name UTF-8 has no form for."""
    out = {}
    for name in _walk(folder) if os.path.isdir(folder) else ():
        if any(name.rsplit("/", 1)[-1].startswith(s) for s in skip):
            continue
        name.encode("utf-8")
        p = os.path.join(folder, *name.split("/"))
        st = os.stat(p)
        out[name] = "%d|%s" % (st.st_size, _sha(p) if content else _time(st))
    return out


def tree(folder, content=False, skip=(), files=None):
    files = listing(folder, content, skip) if files is None else files
    h = hashlib.sha256()
    for name in sorted(files, key=lambda n: n.encode("utf-8")):
        h.update(("%s|%s\n" % (name, files[name])).encode("utf-8"))
    return {"path": folder, "content": bool(content), "skip": list(skip), "count": len(files), "sha256": h.hexdigest()}


def _put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:6])
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _gone(path):
    try:
        os.remove(path)
    except OSError:
        return not os.path.exists(path)
    return True


def begin(exe, feature_root=None, mods=None):
    """A start is being set up (or the game's program files change): the record there was counts no more. mods: how many game
    mods of the player's it has, when that is known. Never raises."""
    if feature_root:
        _gone(os.path.join(feature_root, ID_FILE))
    path = path_for(exe)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                mods = json.load(f)["mods"] if mods is None else mods
        except (OSError, ValueError, KeyError, TypeError):
            mods = 1
        try:
            _put(path, json.dumps({"format": 1, "changed": True, "mods": mods}) + "\n")
        except OSError:
            _gone(path)


def forget(exe):
    """No last start to go by (the setting is off): the game starts without mods, and says nothing. -> it is gone."""
    return _gone(path_for(exe))


def _absolute(path):
    """The path as the record keeps it: whole, on this PC."""
    p = os.path.abspath(path)
    if p.startswith("\\\\"):
        raise NotRecorded("%s is on another PC" % p)
    return p


def prepare(exe, env, save_root, content, feature_root, absent=(), texts=(), files=(), game_root="", update_root="", tools="", packages=None,
            mods=0, since=None):
    """The record of a start with `env` (start_setup's), a dict for write(). mods: how many game mods of the player's it has
    (with none the game says nothing). since: when the start began to write. content: the packages' folder; packages:
    its listing when it was made already. files: more files, by size and time (the mods' own: one updated in HoD Tools and not started
    since). Raises NotRecorded."""
    folder = os.path.dirname(os.path.abspath(exe))
    strange = sorted(k for k in env if k not in VARS + UNREAD)
    if strange:
        raise NotRecorded("it sets %s, which only a start from HoD Tools can" % ", ".join(strange))
    env = {k: _absolute(v) if k in PATH_VARS else v for k, v in env.items() if v and k in VARS}
    hodmods = os.path.join(folder, FOLDER)
    try:
        texts = [os.path.join(folder, n) for n in STAMPS] + [os.path.join(hodmods, n) for n in HODMODS_TEXTS] + list(texts)
        trees = [tree(os.path.join(hodmods, "modules")), tree(_absolute(content), files=packages)]
        if env.get("HOD_FEATURE_DATA"):
            trees.append(tree(env["HOD_FEATURE_DATA"], content=True, skip=[ID_FILE]))
        if env.get("HOD_REDIRECTS"):
            texts.append(env["HOD_REDIRECTS"])
            trees.append(tree(os.path.dirname(env["HOD_REDIRECTS"]), skip=["redirects-instance"]))
        libs = [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.lower().endswith(LIBRARIES)]
        rec = {"format": 1, "id": uuid.uuid4().hex, "tools": tools, "mods": mods, "env": env, "save_root": _absolute(save_root),
               "game_root": _absolute(game_root) if game_root else "",
               "update_root": _absolute(update_root) if update_root else "",
               "id_file": os.path.join(_absolute(feature_root), ID_FILE), "absent": [_absolute(p) for p in absent],
               "texts": [{"path": _absolute(p), "sha256": text_sha(p)} for p in texts],
               "files": [file_mark(p) for p in [os.path.abspath(exe)] + libs + [_absolute(p) for p in files]], "trees": trees}
        json.dumps(rec, ensure_ascii=False).encode("utf-8")
        for t in trees if since is not None else ():
            if not t["content"]:
                _to_disk(t["path"], since)
    except UnicodeError:
        raise NotRecorded("a file's name has letters no text can hold") from None
    except OSError as e:
        raise NotRecorded("its files could not be read (%s)" % e) from None
    return rec


def _to_disk(folder, since):
    """The files of a folder written since then, for good: after a power cut a file can have its size and time and
    nothing in it. Before the game runs: it opens no file that somebody has open for writing."""
    for name in _walk(folder) if os.path.isdir(folder) else ():
        p = os.path.join(folder, *name.split("/"))
        if os.stat(p).st_mtime < since:
            continue
        for k in range(3):
            try:
                with open(p, "r+b") as f:
                    os.fsync(f.fileno())
                break
            except OSError:   # (another program looks at it: the system writes it by itself within seconds)
                time.sleep(0.2)


def write(exe, rec):
    """Writes the record, once the game was started. -> "" or why not. Never raises."""
    try:
        _put(rec["id_file"], rec["id"] + "\n")
        try:
            _put(path_for(exe), json.dumps(rec, ensure_ascii=False, indent=1) + "\n")
        except OSError:
            _gone(rec["id_file"])
            raise
        return ""
    except (OSError, ValueError) as e:
        return str(e)


def writable(exe):
    """Whether the record can be written beside the game."""
    folder = os.path.dirname(path_for(exe))
    probe = os.path.join(folder, ".last_start_%s.tmp" % uuid.uuid4().hex[:6])
    try:
        os.makedirs(folder, exist_ok=True)
        with open(probe, "wb"):
            pass
        os.remove(probe)
        return True
    except OSError:
        return False


def only_setup_wrote(before, after):
    """Whether the packages' folder changed between two listings only by what a start itself writes there: the packages'
    openhod_ids.json and the titles package. Else something was installed meanwhile that this start knows nothing of."""
    from hodlib import titlepack

    def rest(files):
        return {n: v for n, v in files.items()
                if n.rsplit("/", 1)[-1] != "openhod_ids.json" and not titlepack.FOLDER_RE.match(n.split("/", 1)[0])}
    return rest(before) == rest(after)
