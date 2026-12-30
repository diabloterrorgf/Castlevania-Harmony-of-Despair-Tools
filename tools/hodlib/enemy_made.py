"""What an install makes for an enemy that runs on its description and script (scriptenemies.finalize_one): its sprite files, Compendium picture
and sound bank, kept on this PC so that the next install of any chapter with the same enemy takes them as they are.

  <loader data>/enemy-made/<key>.made      one file for each enemy: a header with every part's size and sha256, then the parts

They are made from the player's own game: they stay in the Mod Loader's data folder beside the tools (as scratch/ownrom.py's files), no
package, chapter, share or log carries them, and they can be deleted at any time. The key is everything the files depend on: the whole
description, the content of its pictures and sounds, the edition of the ROM they are drawn from, and the tools' own code (mark()), so a changed
enemy or changed tools make them anew. A damaged file counts as none. The ones not used for the longest go first once they are over LIMIT.
Not kept: an enemy drawn from Harmony of Despair's own or its DLC's pictures (they lie in the game's folder, where a mod may change them).
On Android (ownrom.KEPT) they lie in the app's modloader folder beside the player's ROMs, never in the save folder a save zip is made of. There
at most PHONE_LIMIT, they go before anything fails for want of space (make_room), and all of them with a ROM the player removes (clear).
"""
import hashlib
import json
import os
import re
import shutil
import time

FOLDER = "enemy-made"
MAGIC = b"hod-enemy-made 1\n"
LIMIT = 256 << 20
PHONE_LIMIT = 64 << 20
FREE = 200 << 20         # (left free on the disk: nothing is kept with less)
EXT = ".made"
GROUPS = ("sprite", "portrait", "sound")
KEY_RE = re.compile(r"[0-9a-f]{40}\Z")
_HERE = os.path.dirname(os.path.abspath(__file__))
_mark = []


def root():
    from .scratch import ownrom
    return os.path.join(os.path.dirname(os.path.abspath(ownrom.KEPT)) if ownrom.KEPT else ownrom.data_dir(), FOLDER)


def limit():
    from .scratch import ownrom
    return PHONE_LIMIT if ownrom.KEPT else LIMIT


def _started():
    """When this process began, as os.stat's times are (ns), or 0 when the system doesn't say. Not when this module was loaded: the ones that
    make the files may have been in memory for hours by then."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            k, t = ctypes.WinDLL("kernel32", use_last_error=True), [wintypes.FILETIME() for _ in range(4)]
            k.GetCurrentProcess.restype = wintypes.HANDLE
            k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
            if not k.GetProcessTimes(k.GetCurrentProcess(), *[ctypes.byref(x) for x in t]):
                return 0
            return ((t[0].dwHighDateTime << 32 | t[0].dwLowDateTime) - 116444736000000000) * 100
        with open("/proc/self/stat", encoding="ascii", errors="replace") as f:
            ticks = int(f.read().rsplit(")", 1)[1].split()[19])
        with open("/proc/stat", encoding="ascii") as f:
            boot = next(int(x.split()[1]) for x in f if x.startswith("btime "))
        return int((boot + ticks / os.sysconf("SC_CLK_TCK") - 1) * 1e9)      # (btime is in whole seconds)
    except (OSError, ValueError, IndexError, StopIteration, AttributeError):
        return 0


def mark():
    """What the tools' code is: any change in hodlib gives another one ("": files changed after this process started, so nobody knows which
    code runs: nothing is kept). The packaged tools: the build."""
    if not _mark:
        import numpy
        import PIL
        from . import enemy_store
        from .scratch import ownrom
        h = hashlib.sha256(("%s %s " % (getattr(numpy, "__version__", ""), getattr(PIL, "__version__", ""))).encode())
        if enemy_store._code("enemysounds") is None:
            h.update(enemy_store._build().encode())
        else:
            start = None if ownrom.KEPT else _started()      # (the app unpacks its tools itself, in this process, before Python starts)
            for d, dirs, files in os.walk(_HERE):
                dirs.sort()
                for f in sorted(files):
                    if f.endswith(".py") and not f.startswith("test_"):
                        p = os.path.join(d, f)
                        st = os.stat(p)
                        if start is not None and max(st.st_mtime_ns, st.st_ctime_ns) >= start:      # (ctime on Windows: when it was put there, whatever its date says)
                            _mark.append("")
                            return ""
                        with open(p, "rb") as fh:
                            h.update(("%s " % os.path.relpath(p, _HERE)).encode() + hashlib.sha256(fh.read()).digest())
        _mark.append(h.hexdigest())
    return _mark[0]


def _edition(own):
    """Which edition of the ROM the enemy is drawn from: a taken one's name, a kept one's own parts (each checked when it was opened)."""
    from .scratch import ownrom
    if not own.get("rom"):
        return None
    if ownrom.KEPT:
        rd = ownrom.kept_reader(own)
        return sorted([k, rd.sha256(k)] for k in rd.names)
    return ownrom.resources_of(own).record()["sources"][ownrom.SOURCE_ID]["variant"]


def key(e, own, pictures, sounds, portrait):
    """The key of an enemy's made files, "" when they aren't kept. own: its section with its stem; pictures, sounds: paths of its files;
    portrait: its author's picture's path or None."""
    from .scratch import ownedit, ownrom
    if ownedit.uses_game_art(own):
        return ""
    try:
        code = mark()
        if not code:
            return ""
        h = hashlib.sha256(json.dumps([code, _edition(own), own, e.get("sounds"), bool(e.get("bestiary")), bool(portrait)], sort_keys=True).encode("utf-8"))
        for p in list(pictures) + list(sounds) + ([portrait] if portrait else []):
            with open(p, "rb") as f:
                h.update(os.path.basename(p).encode("utf-8") + b"\0" + hashlib.sha256(f.read()).digest())
        return h.hexdigest()[:40]
    except (OSError, ValueError, TypeError, KeyError, ownrom.RomError):
        return ""


def load(k):
    """{"sprite": {name: bytes}, "portrait": {...}, "sound": {...}, "frames": [(x, y of its pivot, its hit boxes)]} kept under the key, or None."""
    if not KEY_RE.match(k or ""):
        return None
    p = os.path.join(root(), k + EXT)
    try:
        with open(p, "rb") as f:
            b = f.read()
        if not b.startswith(MAGIC):
            return None
        at = len(MAGIC)
        end = b.index(b"\n", at + 65)
        head = b[at + 65:end]
        if b[at:at + 64].decode("ascii") != hashlib.sha256(head).hexdigest():
            return None
        j, at = json.loads(head), end + 1
        if j["key"] != k:
            return None
        out = {g: {} for g in GROUPS}
        for g, name, size, sha in j["files"]:
            part = b[at:at + size]
            if len(part) != size or hashlib.sha256(part).hexdigest() != sha:
                return None
            out[g][name] = part
            at += size
        if at != len(b):
            return None
        out["frames"] = [(x, y, [tuple(b) for b in boxes]) for x, y, boxes in j["frames"]]
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None
    try:
        os.utime(p)              # (used now: the others go first)
    except OSError:
        pass
    return out


def save(k, made):
    """Keeps them, whole or not at all; a folder that can't be written in only means that nothing is kept."""
    if not KEY_RE.match(k or ""):
        return
    parts = [(g, name, data) for g in GROUPS for name, data in made[g].items()]
    try:
        head = json.dumps({"key": k, "frames": made["frames"], "files": [[g, n, len(d), hashlib.sha256(d).hexdigest()] for g, n, d in parts]}).encode("utf-8")
    except (TypeError, ValueError):
        return
    size = sum(len(d) for _g, _n, d in parts)
    if size > limit() // 4:
        return
    path = os.path.join(root(), k + EXT)
    tmp = "%s.%d-%s.part" % (path, os.getpid(), os.urandom(4).hex())
    try:
        os.makedirs(root(), exist_ok=True)
        if shutil.disk_usage(root()).free < size + FREE:
            return
        with open(tmp, "wb") as f:
            f.write(MAGIC + hashlib.sha256(head).hexdigest().encode() + b"\n" + head + b"\n")
            for _g, _n, d in parts:
                f.write(d)
        os.replace(tmp, path)    # (another program may be reading the one there: then that one stays)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return
    sweep()


def sweep():
    """The oldest go until the rest fits in limit(); and what a program that was ended left half written."""
    _drop_oldest(root(), lambda total, gone: total <= limit())


def make_room(short, folder=None):
    """`short` bytes are missing on the disk for something else: the oldest go until they are free; none when all of them wouldn't do.
    -> the bytes that went. folder: where they lie (None: root()); needs nothing of the tools then (modloader/phone_code.py)."""
    return _drop_oldest(folder or root(), lambda total, gone: gone >= short or gone + total < short) if short > 0 else 0


def clear():
    """All of them go."""
    _drop_oldest(root(), lambda total, gone: False)


def _drop_oldest(folder, enough):
    found, gone = [], 0
    try:
        for f in os.scandir(folder):
            st = f.stat()
            if f.name.endswith(EXT):
                found.append((st.st_mtime_ns, st.st_size, f.path))
            elif f.name.endswith(".part") and time.time() - st.st_mtime > 86400:
                os.remove(f.path)
    except OSError:
        pass
    total = sum(s for _t, s, _p in found)
    for _t, size, p in sorted(found):
        if enough(total, gone):
            break
        try:
            os.remove(p)
            total, gone = total - size, gone + size
        except OSError:
            continue
    return gone
