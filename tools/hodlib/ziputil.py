"""Reading zips from other people (share packs, music packs) without letting a small file use gigabytes of memory.

zipfile's ZipFile.read() inflates an entry's whole compressed stream before cutting it to the size the entry declares,
so a few-MB zip can claim tiny entries and still make Python hold gigabytes. bounded_read() reads through a stream,
never past the declared size (and an optional limit), and only takes stored and deflated entries (bzip2 and lzma
chunks have no such bound). SafeZip is a ZipFile whose read() does exactly that and whose open() streams the same way:
every reader of a file somebody else made uses it. BoundedZip also keeps what it read and has a budget for all of it.
"""
import re
import zipfile
import zlib

CHUNK = 1 << 20
MAX_DIRECTORY = 16 << 20   # (bytes of central directory: about 200,000 short names)
ENTRY_BYTES = 46 + 300     # (one directory entry with a long name and some extra data)


DEVICE_RE = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9]|conin\$|conout\$)(\..*)?\Z", re.I)


def odd_part(part):
    """Whether a file or folder name of a path is one Windows makes something else of: a device (CON, nul.png), or a
    name whose last dot or space it drops."""
    return part != part.rstrip(" .") or bool(DEVICE_RE.match(part))


class ZipLimitError(zipfile.BadZipFile, ValueError):
    """(A BadZipFile too: readers that say "damaged" for one say it for these.)"""


def check_directory(src, max_entries):
    """Refuse a zip (bytes, a path or a seekable file) whose central directory could list more than about
    `max_entries` entries, judged by its size in bytes from the end record zipfile itself reads (zipfile reads entries
    until that many bytes are used, whatever the record's counts say): ZipFile() builds an object for every entry
    before anything else can look, so a few-MB zip of empty entries costs gigabytes and minutes. A file zipfile would
    not open as a zip: nothing is said (zipfile reports that)."""
    import io
    import os
    if isinstance(src, os.PathLike):
        src = os.fspath(src)
    if isinstance(src, (bytes, bytearray)):
        f, close = io.BytesIO(src), True
    elif isinstance(src, str):
        f, close = open(src, "rb"), True
    else:
        f, close, at = src, False, src.tell()
    try:
        try:
            end = zipfile._EndRecData(f)   # (the very function ZipFile() uses: what it reads, this judges)
        except (OSError, zipfile.BadZipFile, ValueError, OverflowError):
            return
        if end is None:
            return
        cd_size = end[zipfile._ECD_SIZE]
        if cd_size > min(MAX_DIRECTORY, max_entries * ENTRY_BYTES):
            raise ZipLimitError("that zip's file list is %d bytes: far more than these tools read from one file" % cd_size)
    finally:
        if close:
            f.close()
        else:
            src.seek(at)


def bounded_read(z, name, limit=None):
    """Bytes of entry `name` (a name or ZipInfo) of ZipFile `z`, read through a bounded stream."""
    try:
        info = z.getinfo(name) if isinstance(name, str) else name
    except KeyError as e:
        raise ZipLimitError("the zip has no %s" % e)
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ZipLimitError("%s uses a compression these tools don't read (re-pack the zip)" % info.filename)
    if limit is not None and info.file_size > limit:
        raise ZipLimitError("%s is too large" % info.filename)
    want = info.file_size
    out = bytearray()
    try:
        with zipfile.ZipFile.open(z, info) as f:
            while len(out) < want:
                b = f.read(min(CHUNK, want - len(out)))
                if not b:
                    break
                out += b
            f.read(1)   # (to the end of the entry: zipfile checks its CRC there)
    except ZipLimitError:
        raise
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError, zlib.error, ValueError) as e:
        raise ZipLimitError("the zip can't be read (%s)" % e)   # (ValueError: a bad name's encoding, a negative seek)
    if len(out) != want:
        raise ZipLimitError("%s is damaged (cut short)" % info.filename)
    return bytes(out)


class _Stream(zipfile.ZipExtFile):
    """SafeZip.open's stream: ZipExtFile.read inflates all it was given at once when asked for everything."""

    def read(self, n=-1):
        out = bytearray()
        while n is None or n < 0 or len(out) < n:
            b = super().read(CHUNK if n is None or n < 0 else min(CHUNK, n - len(out)))
            if not b:
                break
            out += b
        return bytes(out)


class SafeZip(zipfile.ZipFile):
    """A ZipFile (reading only) for files from other people: a file list too long to be real is refused before it is
    read, read() never inflates past an entry's declared size (bounded_read), nor past `max_read` bytes, and open()
    gives a stream that inflates at most CHUNK bytes at a time and only takes stored and deflated entries."""

    def __init__(self, file, *, max_entries=20000, max_read=1024 << 20):
        check_directory(file, max_entries)
        self._max_read = max_read
        super().__init__(file)

    def read(self, name, pwd=None):
        if pwd is not None:
            raise ZipLimitError("password-protected zips are not read")
        if isinstance(name, str):
            self.getinfo(name)   # (KeyError for a missing one, as ZipFile.read)
        return bounded_read(self, name, self._max_read)

    def open(self, name, mode="r", pwd=None, **kw):
        if mode != "r":
            raise ValueError("a SafeZip is only read")
        info = self.getinfo(name) if isinstance(name, str) else name
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ZipLimitError("%s uses a compression these tools don't read (re-pack the zip)" % info.filename)
        f = super().open(info, "r", pwd, **kw)
        f.__class__ = _Stream
        return f


class BoundedZip(SafeZip):
    """A ZipFile whose read() never inflates past an entry's declared size (see bounded_read), inflates each entry
    once (a pack that names one entry many times costs it once), and stops past `budget` bytes in all."""

    def __init__(self, file, budget=None, **kw):
        super().__init__(file, **kw)
        self._cache, self._spent, self._budget = {}, 0, budget

    def read(self, name, pwd=None):
        if pwd is not None:
            raise ZipLimitError("password-protected zips are not read")
        key = name if isinstance(name, str) else name.filename
        if key not in self._cache:
            left = None if self._budget is None else max(0, self._budget - self._spent)
            data = bounded_read(self, name, left)
            self._spent += len(data)
            if self._budget is not None and self._spent > self._budget:
                raise ZipLimitError("the zip holds more than these tools read from one file")
            self._cache[key] = data
        return self._cache[key]
