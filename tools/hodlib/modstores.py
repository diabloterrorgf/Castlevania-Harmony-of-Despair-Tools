"""Mod save data, the Mod Loader's side (docs/research/behaviour_api/MOD_SAVE_DATA_DESIGN.md): each behaviour mod's
key-value store per game save, kept next to the game save under the content root:

    <content root>\\hodmods\\
        store.lock, store.lock.info            held by a running game's HoD proxy (§1.6); the info is the proxy's
        <uuid32>-SAVES\\owner.json              {"uuid", "name", "id"}: display only (written here)
        <uuid32>-SAVES\\<XUID>\\store.json        the store (+ .bak, save_id.json, *.bad-<date>); the proxy writes them
        <uuid32>-SAVES\\<XUID>.old-<date>\\       a store set aside when the game made a new save (§1.4)
        <uuid32>-SAVES\\debug\\<XUID>\\           debug mode's test store (§4.5)
        _profiles\\<XUID>\\numbers.json           the save's numbering (UUID_IDENTITY §6; written by the save remap)
        _backups\\*.zip                          copies made before anything here deletes or replaces a store

The HoD proxy is the only writer of store.json while the game runs; everything here holds store.lock for its whole
length and refuses while any OpenHoD.exe runs (any install). Nothing here, and nothing in install, update,
sweep or a mod's remove, deletes a store, except the player's own Clear / Delete / "also delete its save data", and
each of those first copies what goes into _backups.

The file (§3.1): two LF lines of UTF-8 JSON, a header then the data exactly as written:
    {"format":1,"mod":"shield-rod","mod_version":3,"data_version":2,"written":"...Z","tools":"...","data_bytes":71,"crc32":"8c1d2a0f"}
    {"rod_level":4,...}
crc32 = zlib CRC-32 of b"<format>:<data_version>:" + the data line's bytes (data_bytes long, without its LF), as 8
lower-case hex digits. Export and Import move the files byte for byte; nothing here rewrites a data line.

The start (start_stores) writes <feature root>\\behaviour\\stores.txt (UTF-8, LF: format, root, tools) for the proxy
and gives behaviourmod.write_mods the per-mod lines (uuid, store_from, debug_store), only when the placed proxy
carries PROXY_MARK (an older proxy refuses unknown behaviour.txt lines).
"""
import datetime
import io
import json
import os
import re
import shutil
import stat
import sys
import time
import uuid as _uuid
import zipfile
import zlib

from . import ziputil  # (zips from other people: bounded reads)
from hodlib import buildtarget, saveio

FORMAT = 1
FOLDER = "hodmods"                       # in the content root (§9 item 7: the same name as the game folder's, never the
#                                          same folder: a root that is the game folder is refused)
LOCK, LOCK_INFO = "store.lock", "store.lock.info"
BACKUPS, PROFILES = "_backups", "_profiles"
SAVES_SUFFIX = "-SAVES"
STORE, BAK, SAVE_ID, OWNER = "store.json", "store.json.bak", "save_id.json", "owner.json"
DEBUG = "debug"
STORES_TXT = "stores.txt"                # <feature root>\behaviour\stores.txt
PROXY_MARK = b"hodstores 1"              # in a HoD proxy build that keeps mod stores (reads stores.txt and the lines)
PROXY_MARK2 = b"hodstores 2"             # ... and guards the version (reads behaviour.txt's mod_version, MOD_SAVE_DATA §3.4)
PROXY_MARK3 = b"hodstores 3"             # ... and takes 1 MB / 16,384 keys per store (CHARACTER_ROSTER_DESIGN §4)
MOD_VERSION_MAX = 1000000
UUID32_RE = re.compile(r"^[0-9a-f]{32}\Z")
XUID_RE = re.compile(r"^[0-9A-Fa-f]{16}\Z")
SAVES_RE = re.compile(r"^([0-9a-f]{32})-SAVES\Z")
OLD_RE = re.compile(r"^([0-9A-Fa-f]{16})\.old-(\d{8}-\d{6})\Z")
BAD_RE = re.compile(r"^store\.json(?:\.bak)?\.bad-\d{8}-\d{6}\Z")
DATA_MAX = 1024 * 1024                   # serialized data per store (§3.2: 64 KB; 1 MB with PROXY_MARK3; a
#                                          proxy without it never writes more than 64 KB, so reading takes the larger cap)
OLD_DATA_MAX = 64 * 1024                 # (a proxy without PROXY_MARK3 refuses a store past this: Import checks it)
FILE_MAX = DATA_MAX + 4096               # a whole store.json (the header is small)
MAX_STORE_FROM = 4
TITLE_ID = "58410A7A"
SAVE_SIZE = 15104
NO_OWNER = "0000000000000000"
GAME_IMAGES = {n.lower() for n in buildtarget.exe_names()}   # (OpenHoD.exe, and its name before 1.0.0)
BACKUP_DAYS = 90
REPARSE = 0x400                          # FILE_ATTRIBUTE_REPARSE_POINT


class StoreError(ValueError):
    pass


class StoreBusy(StoreError):
    """The lock is held (a game from some install, or another Mod Loader) or a game process runs."""


# ---------------------------------------------------------------- names and paths
def uuid32(u):
    """The store key of a mod's UUID (any form identity.parse takes): 32 lower-case hex digits."""
    try:
        h = _uuid.UUID(str(u).strip().strip("{}")).hex
    except (ValueError, AttributeError):
        raise StoreError("not a UUID: %r" % (str(u)[:40],)) from None
    if h in ("0" * 32, "f" * 32):
        raise StoreError("not a mod's UUID")
    return h


def xuid_ok(x):
    return isinstance(x, str) and bool(XUID_RE.match(x)) and x != NO_OWNER


def _xuid(x):
    if not xuid_ok(x):
        raise StoreError("not a game profile: %r" % (str(x)[:20],))
    return x.upper()


def _u32(u):
    if isinstance(u, str) and UUID32_RE.match(u):
        return u
    return uuid32(u)


def base(root):
    return os.path.join(root, FOLDER)


def saves_dir(root, u):
    return os.path.join(base(root), _u32(u) + SAVES_SUFFIX)


def store_dir(root, u, xuid, debug=False):
    return os.path.join(saves_dir(root, u), *((DEBUG, _xuid(xuid)) if debug else (_xuid(xuid),)))


def _is_reparse(p):
    try:
        st = os.lstat(p)
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & REPARSE)


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def check_root(root, game_dir=None):
    """Why this content root can't hold stores, or "" (§1.5): absolute (a drive or UNC path), no "..", an existing
    folder, not the game's own folder, and no junction or link at <root>\\hodmods or its -SAVES folders."""
    if not root or not isinstance(root, str):
        return "no content folder is set"
    if not os.path.isabs(root) or not (re.match(r"^[A-Za-z]:[\\/]", root) or root[:2] in ("\\\\", "//")) \
            and sys.platform == "win32":
        return "the content folder %s is not a full path" % root
    if ".." in re.split(r"[\\/]", root):
        return "the content folder %s has .. in it" % root
    if not os.path.isdir(root):
        return "the content folder %s does not exist" % root
    if game_dir and _norm(root) == _norm(game_dir):
        return "the content folder is the game's own folder (its hodmods folder is the HoD proxy's)"
    b = base(root)
    if _is_reparse(b):
        return "%s is a junction or link (mod saves are never kept through one)" % b
    if os.path.isdir(b):
        for n in os.listdir(b):
            if SAVES_RE.match(n) and _is_reparse(os.path.join(b, n)):
                return "%s is a junction or link (mod saves are never kept through one)" % os.path.join(b, n)
    return ""


# ---------------------------------------------------------------- the file
def crc(fmt, data_version, data):
    return "%08x" % (zlib.crc32(b"%d:%d:" % (fmt, data_version) + data) & 0xFFFFFFFF)


def encode(data, mod="", mod_version=0, data_version=0, tools="", written=None):
    """A store.json's bytes for data (a dict) as the proxy writes it (tests and test stores; the proxy is the writer)."""
    raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    if not isinstance(data, dict) or len(raw) > DATA_MAX:
        raise StoreError("a store is an object of at most %d bytes" % DATA_MAX)
    head = {"format": FORMAT, "mod": mod, "mod_version": mod_version, "data_version": data_version,
            "written": written or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tools": tools,
            "data_bytes": len(raw), "crc32": crc(FORMAT, data_version, raw)}
    return json.dumps(head, separators=(",", ":")).encode("ascii") + b"\n" + raw + b"\n"


def _whole(v, lo=0):
    return isinstance(v, int) and not isinstance(v, bool) and v >= lo


def decode(raw):
    """A store.json's bytes -> {"header", "data" (the exact bytes), "value" (the object), "newer"}. A file with a newer
    format is not read further ("newer": True, no data); one whose check is good as format 1 has only its number damaged,
    and is read. Raises StoreError for anything the proxy would not load."""
    if len(raw) > FILE_MAX:
        raise StoreError("too big for a store (%d bytes)" % len(raw))
    nl = raw.find(b"\n")
    if nl < 0:
        raise StoreError("no header line")
    try:
        head = json.loads(raw[:nl].decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise StoreError("the header is not JSON") from None
    if not isinstance(head, dict) or not _whole(head.get("format"), 1):
        raise StoreError("the header has no format")
    if head["format"] > FORMAT:
        try:
            return decode_1(raw, nl, dict(head, format=FORMAT))
        except StoreError:
            return {"header": head, "data": b"", "value": None, "newer": True}
    return decode_1(raw, nl, head)


def decode_1(raw, nl, head):
    """decode of a file with this header, its line's end at raw[nl]."""
    n, dv, c = head.get("data_bytes"), head.get("data_version"), head.get("crc32")
    if not _whole(n) or not _whole(dv) or not isinstance(c, str) or n > DATA_MAX:
        raise StoreError("the header is incomplete")
    rest = raw[nl + 1:]
    data = rest[:n]
    if len(data) != n or rest[n:] not in (b"", b"\n"):
        raise StoreError("the data is not %d bytes" % n)
    if crc(head["format"], dv, data) != c.lower():
        raise StoreError("the check (CRC) does not match: the file is damaged")
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise StoreError("the data is not JSON") from None
    if not isinstance(value, dict):
        raise StoreError("the data is not an object")
    return {"header": head, "data": data, "value": value, "newer": False}


def _read(p):
    try:
        with open(p, "rb") as f:
            raw = f.read(FILE_MAX + 1)
    except FileNotFoundError:
        return None, "missing"
    except OSError as e:
        return None, "unreadable (%s)" % e.strerror
    try:
        return decode(raw), ""
    except StoreError as e:
        return None, str(e)


def load(folder):
    """What the proxy would load from a store folder -> (status, decoded or None, notes): status "ok" (store.json),
    "backup" (store.json bad, .bak good), "newer", "new" (no file), "bad" (files there, none readable)."""
    got, why = _read(os.path.join(folder, STORE))
    if got:
        return ("newer" if got["newer"] else "ok"), got, []
    bak, bwhy = _read(os.path.join(folder, BAK))
    if bak:
        return ("newer" if bak["newer"] else "backup"), bak, ([] if why == "missing" else ["store.json: " + why])
    if why == "missing" and bwhy == "missing":
        return "new", None, []
    return "bad", None, [n + ": " + w for n, w in ((STORE, why), (BAK, bwhy)) if w != "missing"]


# ---------------------------------------------------------------- the lock (§1.6)
class StoreLock:
    """<root>\\hodmods\\store.lock, opened with no sharing for as long as the `with` lasts: the same lock the running
    game's proxy holds from boot. Refuses (StoreBusy) while it is held, or while any OpenHoD.exe runs (any
    install: a game without the lock still rewrites the save). store.lock.info is the proxy's; it is never written
    here. The lock is always released before a game is launched (a `with` around a store action only)."""

    def __init__(self, root, wait=1.0, check_game=True, running=None):
        self.root, self.wait, self.check_game = root, wait, check_game
        self.running = running
        self.h = None

    def __enter__(self):
        if self.check_game and game_running(self.running) and not (
                self.running is None and only_other_test_copies(self.root)):
            raise StoreBusy("close the game first: a game is running (maybe from another HoD Tools install), and it "
                            "may be using these mod saves")
        if not self.root or not os.path.isabs(self.root) or not os.path.isdir(self.root):
            raise StoreError("the game's content folder %s is not there" % (self.root or "(not set)"))
        b = base(self.root)
        if _is_reparse(b):
            raise StoreError("%s is a junction or link: mod saves are never kept through one" % b)
        os.makedirs(b, exist_ok=True)
        p = os.path.join(b, LOCK)
        end = time.time() + self.wait
        while True:
            self.h = _lock_open(p)
            if self.h is not None:
                return self
            if time.time() >= end:
                break
            time.sleep(0.1)
        who = lock_info(self.root).get("exe")
        raise StoreBusy("a game using this save folder is running, maybe from another HoD Tools install%s: close it "
                        "first" % (" (%s)" % who if who else ""))

    def __exit__(self, *exc):
        if self.h is not None:
            _lock_close(self.h)
            self.h = None
        return False


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateFileW.restype = wintypes.HANDLE
    _k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                 wintypes.DWORD, wintypes.HANDLE]
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _INVALID = wintypes.HANDLE(-1).value

    def _lock_open(p):
        for _ in range(2):
            h = _k32.CreateFileW(p, 0x80000000 | 0x40000000, 0, None, 4, 0x80, None)   # (read+write, share 0, OPEN_ALWAYS)
            if h not in (None, 0, _INVALID):
                break
            err = ctypes.get_last_error()
            if err != 5 or saveio._unmark(p) is None:   # (a read-only lock file, of a save folder from a CD or a backup, is no game)
                break
        if h in (None, 0, _INVALID):
            if err in (32, 33, 5):   # (sharing violation, lock violation, access denied: held)
                return None
            raise OSError(err, "store.lock could not be opened", p)
        return h

    def _lock_close(h):
        _k32.CloseHandle(h)
else:
    import fcntl

    def _lock_open(p):
        try:
            fd = os.open(p, os.O_RDWR | os.O_CREAT, 0o644)
        except PermissionError:   # (as on Windows, above)
            if saveio._unmark(p) is None:
                raise
            fd = os.open(p, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return None
        return fd

    def _lock_close(fd):
        os.close(fd)


def game_running(running=None):
    """Whether any OpenHoD.exe runs (any install; procs.running). running: a stand-in for tests."""
    if running is not None:
        return bool(running())
    from hodlib import procs
    try:
        return procs.running(GAME_IMAGES)
    except OSError:
        return True   # (can't tell: err on the safe side)


TEST_COPIES = "HODSENSE_COPIES"   # (the game copy folders of Game-sense's test runs, os.pathsep between them)


def only_other_test_copies(root):
    """Whether every OpenHoD.exe that runs belongs to a Game-sense test copy (TEST_COPIES) other than the one the
    save folder `root` is inside of: two test runs at once (hs_slots.py), each copy with its saves in its own folder. False
    for a save folder outside the test copies (the player's own), and for a process whose path can't be read. The save
    folder's own store.lock is asked for as always."""
    from hodlib import procs
    dirs = [procs.norm_path(d) for d in (os.environ.get(TEST_COPIES) or "").split(os.pathsep) if os.path.isabs(d)]

    def copy_of(p):
        return next((d for d in dirs if procs.norm_path(p).startswith(d.rstrip("\\/") + os.sep)), None)
    mine = copy_of(root) if dirs and root and os.path.isabs(root) else None
    if not mine:
        return False
    try:
        for pid, name in procs.processes():
            if name.lower() in GAME_IMAGES:
                path = procs.image_path(pid)
                if not path or copy_of(path) in (None, mine):
                    return False
        return True
    except OSError:
        return False


def lock_held(root):
    """Whether a game (or another Mod Loader) holds store.lock now; no game-process check, no wait."""
    p = os.path.join(base(root), LOCK)
    if not os.path.isfile(p):
        return False
    try:
        h = _lock_open(p)
    except OSError:
        return True
    if h is None:
        return True
    _lock_close(h)
    return False


def lock_info(root):
    """store.lock.info, the proxy's note of the last game that took the lock ({"exe", "pid", "time", "tools"}; lines
    "<key> <value>", UTF-8). Information only, never trusted as the lock."""
    out = {}
    try:
        with open(os.path.join(base(root), LOCK_INFO), "rb") as f:
            text = f.read(8192).decode("utf-8", "replace")
    except OSError:
        return out
    for ln in text.splitlines():
        k, _, v = ln.strip().partition(" ")
        if k in ("exe", "pid", "time", "tools") and v.strip():
            out[k] = v.strip()[:400]
    return out


# ---------------------------------------------------------------- the start (§1.5)
def stores_text(root, tools):
    """stores.txt's text: format 1, root <absolute path>, tools <version>. The game compares the root with its own save folder and turns every
    store off when they differ. On Android its folder has links resolved (SDL: /data/user/0 is /data/data), so there here too; on a PC it is as written."""
    if "\n" in root or "\r" in root or "\n" in tools or "\r" in tools:
        raise StoreError("bad stores.txt value")
    return "format %d\nroot %s\ntools %s\n" % (FORMAT, os.path.realpath(root) if hasattr(sys, "getandroidapilevel") else os.path.abspath(root), tools)


def newer_notes(content_root, mods):
    """Start's summary lines (§3.4): mods [(uuid32 or UUID, title, installed version, debug_store)] -> one line per mod
    whose live store (debug store with debug_store) in any profile was written by a newer version. Read only."""
    out = []
    for u, title, ver, dbg in mods:
        try:
            u = uuid32(u)
        except (ValueError, StoreError):
            continue
        d = saves_dir(content_root, u)
        if not os.path.isdir(d) or _is_reparse(d):
            continue
        top = 0
        where = os.path.join(d, DEBUG) if dbg else d   # (a debug start reads only the test store)
        if not os.path.isdir(where) or _is_reparse(where):
            continue
        for x in os.listdir(where):
            q = os.path.join(where, x)
            if xuid_ok(x) and os.path.isdir(q) and not _is_reparse(q):
                top = max(top, newer_stamp(load(q)[1], ver) or 0)
        if top:
            out.append("%s: its save data is from version %d; version %d only reads it. Update the mod, or Clear the "
                       "data in Mod save data" % (title, top, ver))
    return out


def newer_stamp(got, installed):
    """The header's mod_version of a decoded store when it is above the installed version (else None)."""
    v = got["header"].get("mod_version") if got and not got["newer"] else None
    return v if _whole(v) and installed is not None and v > installed else None


def start_stores(feature_root, content_root, game_dir, mods, tools, proxy_ok, running=None, proxy_v2=False):
    """The start's part (before the game is launched; no lock held after it): writes or removes
    <feature root>\\behaviour\\stores.txt and refreshes owner.json of the mods' existing -SAVES folders.
    mods: [(mod id, uuid, name, store_from [uuids], debug_store[, mod version])] for this start's behaviour mods.
    proxy_ok: the placed proxy carries PROXY_MARK. proxy_v2: and PROXY_MARK2: the lines get "mod_version" (the sixth
    item of a mod, 1-1,000,000) for the proxy's version guard (§3.4). -> (store lines {mod id: {"uuid", "store_from", "debug_store"}} or
    None when stores are off this start, note or "")."""
    folder = os.path.join(feature_root, "behaviour")
    txt = os.path.join(folder, STORES_TXT)
    why = check_root(content_root, game_dir) if proxy_ok else ""
    if not proxy_ok or why:   # (a proxy without stores: off without a note, nothing the player can do about it)
        try:
            os.remove(txt)
        except FileNotFoundError:
            pass
        return None, ("mod saves are off this start: %s" % why) if mods and why else ""
    lines = {}
    for mid, u, _name, frm, dbg, *ver in mods:
        own = uuid32(u)
        sf = []
        for f in frm or []:
            x = uuid32(f)
            if x != own and x not in sf:
                sf.append(x)
        lines[mid] = {"uuid": own, "store_from": sf[:MAX_STORE_FROM], "debug_store": bool(dbg)}
        if proxy_v2 and ver and ver[0] is not None:
            if not _whole(ver[0], 1) or ver[0] > MOD_VERSION_MAX:
                raise StoreError("%s: bad mod version %r" % (mid, ver[0]))
            lines[mid]["mod_version"] = ver[0]
    os.makedirs(folder, exist_ok=True)
    _write_if_changed(txt, stores_text(content_root, tools).encode("utf-8"))
    note = ""
    try:
        if not lock_held(content_root):   # (display names only: skipped while a game holds the lock)
            for mid, u, name, *_r in mods:
                d = saves_dir(content_root, u)
                if os.path.isdir(d) and not _is_reparse(d):
                    write_owner(d, u, name, mid)
    except OSError as e:
        note = "the mod saves' names could not be updated (%s)" % e
    return lines, note


def write_owner(saves, u, name, mod_id):
    """<uuid32>-SAVES\\owner.json (display only; UUID_IDENTITY §8), written when it changed."""
    b = json.dumps({"uuid": str(_uuid.UUID(hex=_u32(u))), "name": str(name or "")[:120], "id": str(mod_id or "")[:40]},
                   ensure_ascii=False, sort_keys=True).encode("utf-8") + b"\n"
    _write_if_changed(os.path.join(saves, OWNER), b)


def _write_if_changed(p, b):
    try:
        with open(p, "rb") as f:
            if f.read(len(b) + 1) == b:
                return
    except OSError:
        pass
    tmp = p + ".%s.tmp" % _uuid.uuid4().hex[:6]
    with open(tmp, "wb") as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    saveio.replace(tmp, p)


# ---------------------------------------------------------------- what is there (§6)
def game_save(root, xuid):
    return os.path.join(root, _xuid(xuid), TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")


def save_note(root, xuid, folder):
    """"" when save_id.json fits the game save the Mod Loader sees, else why the store may belong to another save
    (§1.4; information only: the player decides, the proxy keeps using it). Decided 2026-11-30 (design §9 item 9)."""
    try:
        with open(os.path.join(folder, SAVE_ID), "rb") as f:
            sid = json.loads(f.read(4096).decode("utf-8"))
    except FileNotFoundError:
        sid = None
    except (OSError, ValueError, UnicodeDecodeError):
        return "its save_id.json can't be read"
    gs = game_save(root, xuid)
    if not os.path.isfile(gs):
        return "this profile has no game save now"
    if not isinstance(sid, dict):
        return ""
    if str(sid.get("xuid", xuid)).upper() != xuid.upper():
        return "it was made for profile %s" % str(sid.get("xuid"))[:16]
    sm = sid.get("save_mtime")
    if isinstance(sm, (int, float)) and not isinstance(sm, bool) and os.path.getmtime(gs) < sm - 2:
        return "the game save is older than the one this store last saw (a restored or copied save?)"
    return ""


def _owner(saves):
    try:
        with open(os.path.join(saves, OWNER), "rb") as f:
            v = json.loads(f.read(4096).decode("utf-8"))
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError, UnicodeDecodeError):
        return {}


def _entry(root, u, xuid, folder, kind, name, installed, date="", version=None):
    status, got, notes = load(folder)
    h = got["header"] if got else {}
    bad = sorted(n for n in os.listdir(folder) if BAD_RE.match(n)) if os.path.isdir(folder) else []
    return {"uuid32": u, "uuid": str(_uuid.UUID(hex=u)), "name": name, "installed": installed, "xuid": xuid,
            "kind": kind, "date": date, "status": status, "notes": notes, "bad_files": bad,
            "size": len(got["data"]) if got else 0, "keys": len(got["value"]) if got and got["value"] else 0,
            "data_version": h.get("data_version"), "mod_version": h.get("mod_version"),
            "installed_version": version,   # (newer_mod: written by a newer version than the installed one: read-only)
            "newer_mod": kind != "set_aside" and version is not None and newer_stamp(got, version) is not None,
            "written": h.get("written", ""), "tools": h.get("tools", ""),
            "save_note": save_note(root, xuid, folder) if kind == "store" else ""}


def list_stores(root, installed=None, xuid=None, versions=None):
    """Every store under the content root -> [entry] (mod by owner.json's name, else installed's, else the UUID):
    kind "store" (a profile's), "set_aside" (<XUID>.old-<date>) or "debug". installed: {uuid32: name} of this
    install's mods ("not installed here" otherwise, never "orphan"). versions: {uuid32: installed version}. xuid: one profile only. Read only, no lock."""
    installed = installed or {}
    out = []
    b = base(root)
    if not os.path.isdir(b) or _is_reparse(b):
        return out
    want = xuid.upper() if xuid else None
    for n in sorted(os.listdir(b)):
        m = SAVES_RE.match(n)
        d = os.path.join(b, n)
        if not m or not os.path.isdir(d) or _is_reparse(d):
            continue
        u = m.group(1)
        name = installed.get(u) or _owner(d).get("name") or u[:8]
        here = u in installed
        ver = (versions or {}).get(u)
        for sub in sorted(os.listdir(d)):
            p = os.path.join(d, sub)
            if not os.path.isdir(p) or _is_reparse(p):
                continue
            if xuid_ok(sub):
                if not want or sub.upper() == want:
                    out.append(_entry(root, u, sub.upper(), p, "store", name, here, "", ver))
            elif OLD_RE.match(sub):
                x, date = OLD_RE.match(sub).groups()
                if x != NO_OWNER and (not want or x.upper() == want):
                    out.append(_entry(root, u, x.upper(), p, "set_aside", name, here, date))
            elif sub == DEBUG:
                for x in sorted(os.listdir(p)):
                    q = os.path.join(p, x)
                    if xuid_ok(x) and os.path.isdir(q) and not _is_reparse(q) and (not want or x.upper() == want):
                        out.append(_entry(root, u, x.upper(), q, "debug", name, here, "", ver))
    return out


def view(root, u, xuid, kind="store", date=""):
    """A store's data, pretty-printed (read only): -> (status, text)."""
    status, got, notes = load(_folder(root, u, xuid, kind, date))
    if not got or got["newer"]:
        return status, "\n".join(notes) or ("written by newer tools" if got else "empty")
    return status, json.dumps(got["value"], indent=2, sort_keys=True, ensure_ascii=False)


def _folder(root, u, xuid, kind="store", date=""):
    if kind == "store":
        return store_dir(root, u, xuid)
    if kind == "debug":
        return store_dir(root, u, xuid, debug=True)
    if kind == "set_aside" and re.match(r"^\d{8}-\d{6}\Z", date or ""):
        return os.path.join(saves_dir(root, u), "%s.old-%s" % (_xuid(xuid), date))
    raise StoreError("not a store")


def known_installs(root):
    """What the Mod Loader knows of installs that use these stores (§6): the last game's exe (store.lock.info) and the
    HoD Tools versions that wrote stores here. -> {"exe": path or "", "tools": [versions]}."""
    tools = sorted({e["tools"] for e in list_stores(root) if e["tools"]})
    return {"exe": lock_info(root).get("exe", ""), "tools": tools}


def remove_note(root, own_exe=""):
    """The remove dialog's sentence about the "Also delete its save data" tick (§6)."""
    s = ("Its save data is kept with your game save in %s. Every HoD Tools install that plays this game save uses it"
         % base(root))
    exe = known_installs(root)["exe"]
    if exe and (not own_exe or _norm(exe) != _norm(own_exe)):
        s += ", including the install in %s" % os.path.dirname(exe)
    return s + "."


# ---------------------------------------------------------------- backups
def _stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def _backup(root, what, paths):
    """A zip in <root>\\hodmods\\_backups\\<what>-<date>.zip of these files and folders (paths relative to hodmods\\
    inside it). One with a profile's store in it is an export too (MANIFEST): Import takes it back.
    -> its path, or "" when there was nothing to copy."""
    b = base(root)
    files = []
    for p in paths:
        if os.path.isfile(p) and not _is_reparse(p):
            files.append(p)
        elif os.path.isdir(p) and not _is_reparse(p):
            for dp, dns, fns in os.walk(p):
                dns[:] = [d for d in dns if not _is_reparse(os.path.join(dp, d))]
                files.extend(os.path.join(dp, f) for f in fns if not _is_reparse(os.path.join(dp, f)))
    if not files:
        return ""
    out = os.path.join(b, BACKUPS)
    os.makedirs(out, exist_ok=True)
    dest = os.path.join(out, "%s-%s.zip" % (what, _stamp()))
    i = 1
    while os.path.exists(dest):
        i += 1
        dest = os.path.join(out, "%s-%s-%d.zip" % (what, _stamp(), i))
    tmp = dest + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        names = {f: os.path.relpath(f, b).replace(os.sep, "/") for f in files}
        held = {(m[1], m[2].upper()) for m in map(_BACKUP_RE.match, names.values()) if m}
        if held:
            z.writestr(MANIFEST, json.dumps({"format": FORMAT, "backup": True, "stores": [
                {"uuid32": u, "xuid": x, "name": str(_owner(saves_dir(root, u)).get("name") or "")} for u, x in sorted(held)]}, indent=1, ensure_ascii=False))
        for f, n in names.items():
            z.write(f, n)
    os.replace(tmp, dest)
    return dest


def backups(root):
    """[{"name", "size", "date" (time), "old" (over 90 days)}] of _backups, and nothing else."""
    d = os.path.join(base(root), BACKUPS)
    out = []
    if os.path.isdir(d) and not _is_reparse(d):
        now = time.time()
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            if n.endswith(".zip") and os.path.isfile(p):
                t = os.path.getmtime(p)
                out.append({"name": n, "size": os.path.getsize(p), "date": t, "old": now - t > BACKUP_DAYS * 86400})
    return out


def delete_old_backups(root, running=None):
    """The player's choice (never automatic): delete the backups older than 90 days. -> how many went."""
    with StoreLock(root, running=running):
        n = 0
        for e in backups(root):
            if e["old"]:
                saveio.remove(os.path.join(base(root), BACKUPS, e["name"]))
                n += 1
        return n


# ---------------------------------------------------------------- Clear, Restore, Delete, the remove dialog
def _matching(root, u=None, xuid=None, kinds=("store",)):
    return [e for e in list_stores(root, xuid=xuid) if (u is None or e["uuid32"] == _u32(u)) and e["kind"] in kinds]


def clear(root, u=None, xuid=None, running=None):
    """Clear one store (u and xuid), all of a mod's (u) or all of a profile's (xuid): the profile store folders (and
    their debug stores) go, after a copy in _backups. Set-aside stores have their own Delete. -> (cleared, backup)."""
    if u is None and xuid is None:
        raise StoreError("pick a mod or a profile")
    with StoreLock(root, running=running):
        es = _matching(root, u, xuid, ("store", "debug"))
        dirs = [_folder(root, e["uuid32"], e["xuid"], e["kind"]) for e in es]
        bk = _backup(root, "clear", dirs)
        for d in dirs:
            saveio.rmtree(d)
        return len(dirs), bk


def restore_set_aside(root, u, xuid, date, running=None):
    """A set-aside store (<XUID>.old-<date>) back in use; the profile's current store, if any, goes to _backups first.
    -> backup path or ""."""
    with StoreLock(root, running=running):
        old = _folder(root, u, xuid, "set_aside", date)
        if not os.path.isdir(old) or _is_reparse(old):
            raise StoreError("that set-aside store is not there")
        cur = store_dir(root, u, xuid)
        if _is_reparse(cur) or _is_reparse(saves_dir(root, u)):
            raise StoreError("%s is a junction or link: not changed" % cur)
        bk = ""
        if os.path.isdir(cur):
            bk = _backup(root, "restore", [cur])
            saveio.rmtree(cur)
        os.rename(old, cur)
        return bk


def delete_set_aside(root, u, xuid, date, running=None):
    """Delete a set-aside store (copied to _backups first). -> backup path."""
    with StoreLock(root, running=running):
        old = _folder(root, u, xuid, "set_aside", date)
        if not os.path.isdir(old) or _is_reparse(old):
            raise StoreError("that set-aside store is not there")
        bk = _backup(root, "delete", [old])
        saveio.rmtree(old)
        return bk


def delete_bad(root, u, xuid, name, kind="store", date="", running=None):
    """Delete one *.bad-<date> file the proxy set aside (copied to _backups first). -> backup path."""
    if not BAD_RE.match(name or ""):
        raise StoreError("not a damaged store file")
    with StoreLock(root, running=running):
        p = os.path.join(_folder(root, u, xuid, kind, date), name)
        if not os.path.isfile(p):
            raise StoreError("that file is not there")
        bk = _backup(root, "delete", [p])
        saveio.remove(p)
        return bk


def delete_mod_saves(root, u, running=None):
    """The remove dialog's "Also delete its save data" (§6): the whole <uuid32>-SAVES folder, after a copy in
    _backups\\<uuid32>-SAVES-<date>.zip. -> backup path, or "" when the mod had none."""
    with StoreLock(root, running=running):
        d = saves_dir(root, u)
        if not os.path.isdir(d):
            return ""
        if _is_reparse(d):
            raise StoreError("%s is a junction or link: not deleted" % d)
        bk = _backup(root, _u32(u) + SAVES_SUFFIX, [d])
        saveio.rmtree(d)
        return bk


# ---------------------------------------------------------------- Export / Import (§6)
MANIFEST = "hodstores.json"


def export(root, dest, u=None, xuid=None, running=None):
    """A .zip of one store (u and xuid), all of a mod's (u), a profile's (xuid; with its _profiles numbers.json) or
    every store (neither), for another PC or content root. Each store goes as the proxy would load it (store.json,
    or a good .bak in its place), byte for byte. -> {"stores": n, "skipped": [why]}."""
    with StoreLock(root, running=running):
        es = _matching(root, u, xuid)
        items, skipped = [], []
        for e in es:
            folder = store_dir(root, e["uuid32"], e["xuid"])
            raw = None
            for n in (STORE, BAK):
                try:
                    with open(os.path.join(folder, n), "rb") as f:
                        r = f.read(FILE_MAX + 1)
                    decode(r)
                    raw = r
                    break
                except (OSError, StoreError):
                    continue
            if raw is None:
                if e["status"] != "new":
                    skipped.append("%s (%s): no readable store" % (e["name"], e["xuid"]))
                continue
            items.append((e, raw))
        numbers = []
        if xuid is not None and u is None:
            p = os.path.join(base(root), PROFILES, _xuid(xuid), "numbers.json")
            if os.path.isfile(p):
                numbers.append((_xuid(xuid), p))
        if not items:
            raise StoreError("nothing to export" + (": " + "; ".join(skipped) if skipped else ""))
        from hodlib import version
        man = {"format": FORMAT, "tools": version.VERSION, "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "stores": [{"uuid32": e["uuid32"], "xuid": e["xuid"], "name": e["name"]} for e, _ in items],
               "numbers": [x for x, _ in numbers]}
        tmp = dest + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, json.dumps(man, indent=1, ensure_ascii=False))
            owners = set()
            for e, raw in items:
                z.writestr("%s-SAVES/%s/%s" % (e["uuid32"], e["xuid"], STORE), raw)
                if e["uuid32"] not in owners:
                    owners.add(e["uuid32"])
                    op = os.path.join(saves_dir(root, e["uuid32"]), OWNER)
                    if os.path.isfile(op):
                        z.write(op, "%s-SAVES/%s" % (e["uuid32"], OWNER))
            for x, p in numbers:
                z.write(p, "%s/%s/numbers.json" % (PROFILES, x))
        os.replace(tmp, dest)
        return {"stores": len(items), "skipped": skipped}


_MEMBER_RE = re.compile(r"^([0-9a-f]{32})-SAVES/([0-9A-Fa-f]{16})/store\.json\Z")
_BACKUP_RE = re.compile(_MEMBER_RE.pattern.replace(r"\Z", r"(?:\.bak)?\Z"))   # (in a backup: every file as it was)


def _backed_up(z):
    """The stores in a backup (_backup) as the proxy would load them, as export() writes them: {member: its bytes}. One that can't be read
    is no reason to refuse the others."""
    out, names = {}, set(z.namelist())
    for n in sorted(names):
        m = _BACKUP_RE.match(n)
        n = m and n.removesuffix(".bak")
        for part in (n, n + ".bak") if n and n not in out else ():
            try:
                if part in names and z.getinfo(part).file_size <= FILE_MAX:
                    raw = z.read(part)
                    decode(raw)
                    out[n] = raw
                    break
            except StoreError:
                continue
    return out


def _read_import(src, u=None, xuid=None, big=True):
    """An exported .zip or a bare store.json -> [(uuid32, xuid, raw, name)], each checked (format, CRC). A bare
    store.json needs u and xuid (the mod and profile to put it in). big False (the placed proxy lacks PROXY_MARK3):
    a store past OLD_DATA_MAX is refused, since that proxy could not read it."""
    with open(src, "rb") as f:
        head = f.read(4)
    if head != b"PK\x03\x04":
        if u is None or xuid is None:
            raise StoreError("a single store.json: pick the mod and the profile it goes to")
        with open(src, "rb") as f:
            raw = f.read(FILE_MAX + 1)
        got = decode(raw)
        if got["newer"]:
            raise StoreError("the store was written by newer tools: update the tools first")
        _fits(got, big, "the store")
        return [(_u32(u), _xuid(xuid), raw, "")]
    out, names = [], {}
    try:
        z = ziputil.SafeZip(src)
    except zipfile.BadZipFile:
        raise StoreError("not a mod save export (.zip)") from None
    with z:
        if MANIFEST not in z.namelist():
            raise StoreError("not a mod save export (no %s)" % MANIFEST)
        try:
            man = json.loads(z.read(MANIFEST).decode("utf-8"))
            names = {s["uuid32"]: s.get("name", "") for s in man.get("stores", []) if isinstance(s, dict)}
        except (ValueError, UnicodeDecodeError, KeyError, TypeError, AttributeError):
            raise StoreError("its %s can't be read" % MANIFEST) from None
        if not isinstance(man.get("format"), int) or man["format"] > FORMAT:
            raise StoreError("made by newer tools: update the tools first")
        kept = _backed_up(z) if man.get("backup") is True else None
        sizes = {i.filename: i.file_size for i in z.infolist()}
        for name in sizes if kept is None else kept:
            m = _MEMBER_RE.match(name)
            if not m:
                continue
            if kept is None and sizes[name] > FILE_MAX:
                raise StoreError("%s is too big for a store" % name)
            raw = z.read(name) if kept is None else kept[name]
            try:
                got = decode(raw)
            except StoreError as e:
                raise StoreError("%s: %s" % (name, e)) from None
            if got["newer"]:
                raise StoreError("%s was written by newer tools: update the tools first" % name)
            _fits(got, big, name)
            out.append((m.group(1), m.group(2).upper(), raw, names.get(m.group(1), "")))
    if not out:
        raise StoreError("the export holds no store")
    if xuid is not None:
        if len({x for _, x, _, _ in out}) > 1 and len(out) != len({k for k, _, _, _ in out}):
            raise StoreError("the export holds several profiles of one mod: import it without picking a profile")
        out = [(k, _xuid(xuid), r, n) for k, _, r, n in out]
    if u is not None:
        out = [e for e in out if e[0] == _u32(u)]
        if not out:
            raise StoreError("the export holds no store of that mod")
    return out


def _fits(got, big, what):
    if not big and len(got["data"]) > OLD_DATA_MAX:
        raise StoreError("%s holds more than 64 KB, which this HoD proxy can't read: update the tools' proxy first" % what)


def import_plan(root, src, u=None, xuid=None, versions=None, big=True):
    """What Import would do, for the "replace?" question: [{"uuid32", "xuid", "name", "replaces" (a store is there),
    "mod_version" (its stamp), "newer_mod" (above versions[uuid32], the installed version: the game only reads it)}].
    The export's numbers.json is not imported (decided 2026-11-30, design §9 item 10: the save's numbering travels
    with the save's own export)."""
    return [{"uuid32": k, "xuid": x, "name": n, "replaces": os.path.isdir(store_dir(root, k, x)),
             "mod_version": decode(r)["header"].get("mod_version"),
             "newer_mod": newer_stamp(decode(r), (versions or {}).get(k)) is not None}
            for k, x, r, n in _read_import(src, u, xuid, big)]


def import_stores(root, src, u=None, xuid=None, replace=False, running=None, big=True):
    """Import an export (or a bare store.json into mod u, profile xuid): each store.json byte for byte; a store that is
    there is replaced only with `replace`, after a copy in _backups (its .bak and save_id.json go: they belonged to
    the old data; the proxy writes a new save_id.json). -> {"imported": n, "backup": path or ""}."""
    items = _read_import(src, u, xuid, big)
    with StoreLock(root, running=running):
        there = [store_dir(root, k, x) for k, x, _r, _n in items if os.path.isdir(store_dir(root, k, x))]
        if there and not replace:
            raise StoreError("%d of these stores are there already: replace them?" % len(there))
        bk = _backup(root, "import", there) if there else ""
        for k, x, raw, name in items:
            d = store_dir(root, k, x)
            sv = saves_dir(root, k)
            if _is_reparse(sv) or _is_reparse(d):
                raise StoreError("%s is a junction or link: not written" % d)
            os.makedirs(d, exist_ok=True)
            for n in (BAK, SAVE_ID):
                try:
                    saveio.remove(os.path.join(d, n))
                except FileNotFoundError:
                    pass
            _write_if_changed(os.path.join(d, STORE), raw)
            if name and not os.path.isfile(os.path.join(sv, OWNER)):
                write_owner(sv, k, name, "")
        return {"imported": len(items), "backup": bk}
