"""Does a file name this PC's user folder? Used by make_package.py and make_repo_upload.py so nothing that ships
names the person who built it (scratch paths in notes and logs, debug paths built into a DLL or exe).

Every file is checked for the user folder itself (wherever it is: the real path, such as C:\\Users\\<name> on every
language of Windows, either slash, its 8.3 short form) and for the user name right after a path separator
(\\<name>, /<name>, also at the end of a path), in UTF-8, UTF-16 (as Windows keeps paths in programs) and this PC's ANSI code page (cp1252,
cp932…), case-insensitive also for letters such as É/é. Never the bare user name on its own: a name that is also a
word (User, Engine, April) or initials would turn up by chance in any text or program."""
import os
import re


def _short(path):
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, 1024)
        return buf.value if 0 < n < 1024 else None
    except (AttributeError, OSError):
        return None


def _encodings():
    # UTF-8, UTF-16 (Windows' own) and this PC's ANSI code page: programs built here keep paths in it too (a French
    # name with é in cp1252, a Japanese one in cp932, Shift-JIS).
    encs = ["utf-8", "utf-16-le"]
    try:
        import locale
        encs.append(locale.getpreferredencoding(False))
    except Exception:
        pass
    if os.name == "nt":
        encs.append("mbcs")
    return encs


def _enc(strings):
    out = set()
    for s in strings:
        if not s:
            continue
        for v in {s, s.lower(), s.upper()}:   # (bytes.lower below folds only A-Z: É and é need both spellings)
            for e in _encodings():
                try:
                    out.add(v.encode(e).lower())
                except (UnicodeError, LookupError):
                    pass   # (a name this code page can't write can't be in it)
    return out


def marks(folders=()):
    """The byte strings that give the user folder away. `folders`: more folders nothing may name (a build's own)."""
    home = os.path.expanduser("~").rstrip("\\/")
    user = os.path.basename(home)
    if os.name != "nt" and user == "root":   # (names nobody, and "/root" stands in many programs)
        home = user = ""
    # (a Windows path given to a check that runs on Linux: abspath would take it for a relative one)
    drive = {f.replace("/", "\\").rstrip("\\") for f in folders if f and os.name != "nt" and re.match(r"[A-Za-z]:[\\/]", f)}
    folders = drive | {os.path.abspath(f).rstrip("\\/") for f in folders if f and (os.name == "nt" or not re.match(r"[A-Za-z]:[\\/]", f))}
    if not user and not folders:
        return []
    paths = {home, _short(home) if home else None} | folders | {_short(f) for f in folders}   # (the whole folder: always safe to look for)
    paths |= {p.replace("\\", "/") for p in paths if p}
    paths |= {p.replace("\\", "\\\\") for p in paths if p and "\\" in p}   # (as escaped in JSON or source text)
    found = [re.compile(re.escape(m)) for m in _enc(paths)]
    # The name as a folder in any path (D:\Builds\<name>, ...\<name>\x, "...\\<name>"), only when it can't match by
    # chance: ASCII initials (2 letters) can, a Japanese or Chinese name of 2 characters (田中) is distinctive enough.
    if len(user) >= 3 or not user.isascii():
        for sep in ("\\", "/", "\\\\"):
            found += [re.compile(re.escape(m) + rb"(?![a-z0-9_.\-])") for m in _enc({sep + user})]
    return found


def names_user(data, ms=None):
    low = data.lower()   # (bytes.lower only folds ASCII letters, so UTF-16 marks match too)
    return any(m.search(low) for m in (marks() if ms is None else ms))


def scan(paths, folders=()):
    """The files among `paths` (files or folders, walked) that name the user folder (or one of `folders`)."""
    ms, hits = marks(folders), []
    if not ms:
        return hits
    for p in paths:
        files = [os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs] if os.path.isdir(p) else [p]
        for f in files:
            try:
                with open(f, "rb") as fh:
                    data = fh.read()
            except OSError:
                continue
            if names_user(data, ms):
                hits.append(f)
    return hits


if __name__ == "__main__":
    import sys
    found = scan(sys.argv[1:])
    print("\n".join(found) if found else "nothing names the user folder")
    sys.exit(1 if found else 0)
