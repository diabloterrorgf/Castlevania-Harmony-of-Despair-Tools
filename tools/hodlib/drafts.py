"""Unsaved levels the Level Editor can't keep in the browser (too large for its storage), kept as files until they are
saved: work/drafts/<key>.draft, one per level (T-le-big-level-crash-draft; the page's side: "drafts" in editor.js).

A file: u32 length, that many bytes of JSON (key, name, id, time in ms, bytes: the size of the rest), then the rest
(the level as the page packs it), zlib-compressed. The page sends the same uncompressed. A file appears whole or not at all."""
import contextlib
import json
import os
import re
import struct
import threading
import time
import urllib.parse
import zlib

from . import library

DIR = os.path.join(library.ROOT, "work", "drafts")   # (with the tools, never in the user's profile)
KEY_RE = re.compile(r"hod-draft:[\w.\-() ]{1,80}(@\d{1,16})?", re.ASCII)
MAX_BYTES = 1 << 30
CHUNK = 1 << 20
LOCK = threading.Lock()
_gone = {}   # key -> time of its last drop: a draft sent before that and arriving after it is not kept


class CutOff(Exception):
    """The page went away (or stopped the upload) in the middle."""


def path_of(key):
    if not isinstance(key, str) or not KEY_RE.fullmatch(key):
        raise ValueError("bad draft key")
    return os.path.join(DIR, urllib.parse.quote(key, safe="") + ".draft")


def _read_head(f):
    n = struct.unpack("<I", f.read(4))[0]
    if n > 1 << 16:
        raise ValueError("damaged draft")
    head = json.loads(f.read(n))
    if not isinstance(head, dict) or not isinstance(head.get("time"), int) or not isinstance(head.get("bytes"), int):
        raise ValueError("damaged draft")
    return head


def listing():
    """The kept drafts: [{key, name, id, time}]. The key is the file's name (a moved draft has another inside)."""
    out = []
    try:
        names = os.listdir(DIR)
    except OSError:
        return out
    for n in names:
        p = os.path.join(DIR, n)
        try:
            if n.endswith(".tmp"):   # (left by a crash of the server; a running upload's is young)
                if time.time() - os.path.getmtime(p) > 86400:
                    os.remove(p)
                continue
            key = urllib.parse.unquote(n[:-6])
            if not n.endswith(".draft") or os.path.normcase(path_of(key)) != os.path.normcase(p):
                continue
            with open(p, "rb") as f:
                h = _read_head(f)
            out.append({"key": key, "name": str(h.get("name") or ""), "id": h.get("id"), "time": h["time"]})
        except (OSError, ValueError, struct.error):
            continue
    return out


def write(stream, size):
    """Keeps the draft read from `stream` (`size` bytes). False when it was dropped meanwhile."""
    if not 4 < size <= MAX_BYTES:
        raise ValueError("bad draft size")

    def take(n):
        b = stream.read(n)
        if len(b) != n:
            raise CutOff
        return b
    n = struct.unpack("<I", take(4))[0]
    if n > 1 << 16 or 4 + n > size:
        raise ValueError("bad draft")
    head = json.loads(take(n))
    if not isinstance(head, dict) or not isinstance(head.get("time"), int):
        raise ValueError("bad draft")
    key, left = head.get("key"), size - 4 - n
    path = path_of(key)
    raw = json.dumps({"key": key, "name": str(head.get("name") or "")[:200], "id": head.get("id"), "time": head["time"], "bytes": left}).encode()
    if len(raw) > 1 << 16:
        raise ValueError("bad draft")
    os.makedirs(DIR, exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    try:
        with open(tmp, "wb") as f:
            f.write(struct.pack("<I", len(raw)) + raw)
            z = zlib.compressobj(1)
            while left:
                b = take(min(CHUNK, left))
                left -= len(b)
                f.write(z.compress(b))
            f.write(z.flush())
        with LOCK:
            if head["time"] <= _gone.get(key, 0):
                return False
            os.replace(tmp, path)
        return True
    finally:
        with contextlib.suppress(OSError):
            os.remove(tmp)


def opened(key):
    """-> (size, the draft's bytes in pieces)"""
    f = open(path_of(key), "rb")
    try:
        size = _read_head(f)["bytes"]
    except BaseException:
        f.close()
        raise

    def pieces():
        with f:
            z = zlib.decompressobj()
            while b := f.read(CHUNK):
                while b:   # (at most 4 MB at a time, however well it was compressed)
                    yield z.decompress(b, 4 * CHUNK)
                    b = z.unconsumed_tail
            yield z.flush()
    return size, pieces()


def move(key, to):
    with LOCK:
        os.replace(path_of(key), path_of(to))


def drop(key, when):
    path = path_of(key)
    with LOCK:
        _gone[key] = max(int(when), _gone.get(key, 0))
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)
