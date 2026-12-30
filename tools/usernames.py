"""Account user names of people we thank or quote, which nothing we publish or package may hold (the user, 2026-12-26: "Remove
everywhere"; only the names people go by stay). They stand here as hashes only. make_package.py, make_linux_package.py,
make_github_release.py and publish/publish_snapshot.py refuse a file with one; tools/test_usernames.py looks through the tracked files.

  python tools/usernames.py FOLDER...    the files that hold one
  python tools/usernames.py --hash       reads a name from the keyboard and prints its line for HASHES

Looked at: every file's bytes and its path, and what is inside zip files (.hodmod, .hodchapter, .docx). Not: text drawn in pictures, and
PDFs, whose text is packed (the two changelog PDFs and the guide are made from files that are looked at)."""
import hashlib
import io
import os
import re
import sys
import zipfile
import zlib

HASHES = frozenset()   # (ours is not published)
SHOWN = frozenset()
WORD = re.compile(rb"(?<![A-Za-z0-9_.])[A-Za-z0-9_.]{4,64}(?![A-Za-z0-9_.])")   # (a longer run is no name)


def digest(word):
    return hashlib.sha256(b"HoD Tools: a user name\0" + word.encode("ascii")).hexdigest()[:32]


def held(data, seen=None):
    """Whether these bytes hold one of the names, as a word of its own in any capitals. seen: {word: answer}, kept between calls."""
    seen = {} if seen is None else seen
    words = set(WORD.findall(data))
    if b"\0" in data:   # (UTF-16 text in a program)
        words.update(WORD.findall(data.replace(b"\0", b"")))
    for raw in words:
        hit = seen.get(raw)
        if hit is None:
            w = raw.decode("ascii")
            forms = {w, w.strip("."), w.lstrip("."), *w.split(".")} - SHOWN   # (a file name's parts too)
            hit = seen[raw] = any(digest(x.lower()) in HASHES for x in forms if x)
        if hit:
            return True
    return False


def holds(data, seen, deep=0):
    if held(data, seen):
        return True
    if data[:4] == b"PK\x03\x04" and deep < 3:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                return any(held(n.filename.encode("utf-8"), seen) or holds(z.read(n), seen, deep + 1) for n in z.infolist())
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, ValueError, EOFError, zlib.error):
            return False   # (damaged or locked: its bytes were looked at)
    return False


def scan(paths, root=None):
    """The files among `paths` (files or folders, walked; a .git folder is passed over) that hold a name."""
    seen, hits = {}, []
    for p in paths:
        if os.path.isdir(p):
            files = []
            for base, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if d != ".git"]
                files += [os.path.join(base, n) for n in names]
        else:
            files = [p]
        for f in files:
            try:
                with open(f, "rb") as h:
                    data = h.read()
            except OSError:
                continue
            if holds(os.path.relpath(f, root or (p if os.path.isdir(p) else os.path.dirname(p))).encode("utf-8", "replace") + b"\n", seen) \
                    or holds(data, seen):
                hits.append(f)
    return hits


if __name__ == "__main__":
    if sys.argv[1:] == ["--hash"]:
        print('    "%s",' % digest(input("name: ").strip().lower()))
        sys.exit()
    found = scan(sys.argv[1:])
    print("\n".join(found) if found else "no account user name")
    sys.exit(1 if found else 0)
