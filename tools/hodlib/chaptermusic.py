"""Music picks for chapters 33-99 (docs/research/DLC_99_AND_HODPATCH.md section 11.7).

The Mod Loader and the Android app keep the picks in <content root>/hodmods/_chapters/music.json. OpenHoD reads it at each
start (src/hod/ports/chapter_music.h) and keeps the picks in memory: slot by slot they count before the choice of the game's
own music menu, which is in the save. The old HoD proxy read the same file. Only the tools write it, and only while the game is
not running.

  {"format": 1, "chapters": {"33": {"stage": "BGM_3_1", "boss": "", "extra": ""}}}

A value "" (or a missing one) means the level's own music. Cue names are kept, not keys. The proxy's JSON reader is
strict (no backslash escapes), so only names of 1-31 ASCII letters, digits, underscore, hyphen and dot are ever written.
"""
import datetime
import json
import os
import re
import stat

from . import toolcaps

FORMAT = 1
FIRST, LAST = 33, toolcaps.LAST_NUMBER   # (a game that ends at 99 has none above)
SLOTS = ("stage", "boss", "extra")
CUE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,31}$")
FILE = "music.json"


class ChapterMusicError(Exception):
    pass


def path(content_root):
    return os.path.join(content_root, "hodmods", "_chapters", FILE)


def valid_cue(name):
    """"" (the level's own music) or 1-31 ASCII letters, digits, underscore, hyphen, dot."""
    return isinstance(name, str) and (name == "" or bool(CUE_RE.match(name)))


def _is_link(p):
    """A symlink or a junction (any reparse point)."""
    try:
        st = os.lstat(p)
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _clean(chapters):
    """{int chapter: {"stage","boss","extra"}} with only valid chapters, valid cue names and at least one pick."""
    out = {}
    for k, v in (chapters or {}).items():
        try:
            c = int(k)
        except (TypeError, ValueError):
            continue
        if not FIRST <= c <= LAST or not isinstance(v, dict):
            continue
        slots = {s: (v.get(s) if valid_cue(v.get(s, "")) else "") or "" for s in SLOTS}
        if any(slots.values()):
            out[c] = slots
    return out


def read(content_root):
    """-> ({chapter: slots}, problem): a missing file is ({}, ""); an unreadable one is ({}, "why") (the next save sets it
    aside, never over it)."""
    p = path(content_root)
    if not os.path.isfile(p):
        return {}, ""
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("chapters"), dict):
            raise ValueError("not a chapter music file (format %d)" % FORMAT)
    except (OSError, ValueError) as e:
        return {}, "the chapter music file could not be read (%s)" % e
    return _clean(data["chapters"]), ""


def load(content_root):
    return read(content_root)[0]


def _set_aside(p):
    dest = "%s.bad-%s" % (p, datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    n = 1
    while os.path.exists(dest):
        n += 1
        dest = "%s.bad-%s-%d" % (p, datetime.datetime.now().strftime("%Y%m%d-%H%M%S"), n)
    os.replace(p, dest)
    return dest


def _folder(content_root):
    """The _chapters folder, made when missing; refuses a junction or symlink at hodmods or _chapters."""
    d = os.path.join(content_root, "hodmods")
    for p in (d, os.path.join(d, "_chapters")):
        if _is_link(p):
            raise ChapterMusicError("%s is a link, not a folder: the chapter music is not written there" % p)
        os.makedirs(p, exist_ok=True)
        if _is_link(p):   # (made by a race)
            raise ChapterMusicError("%s is a link, not a folder: the chapter music is not written there" % p)
    return p


def save(content_root, picks):
    """Write the picks of chapters 33-99 that have at least one slot. No picks and no file: nothing is written; no picks
    and a file: an empty "chapters". An unreadable file is set aside first (music.json.bad-<time>)."""
    clean = _clean({c: {s: (v or {}).get(s, "") for s in SLOTS} for c, v in (picks or {}).items() if isinstance(v, dict)})
    for c, v in (picks or {}).items():   # (a bad name is the caller's mistake: refused, not quietly dropped)
        for s in SLOTS:
            if isinstance(v, dict) and not valid_cue(v.get(s, "")):
                raise ChapterMusicError("%r is not a music cue name (1-31 letters, digits, _ - .)" % (v.get(s),))
    p = path(content_root)
    exists = os.path.isfile(p)
    if exists and read(content_root)[1]:
        _set_aside(p)
        exists = False
    if not clean and not exists:
        return False
    _folder(content_root)
    body = {"format": FORMAT, "chapters": {str(c): {s: clean[c][s] for s in SLOTS} for c in sorted(clean)}}
    text = json.dumps(body, separators=(",", ":"), ensure_ascii=True)
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="ascii", newline="\n") as f:
            f.write(text)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return True


def prune(content_root, installed_chapters):
    """Drop the picks of chapters no longer installed -> the chapters dropped. An unreadable file is left alone."""
    picks, bad = read(content_root)
    if bad or not picks:
        return []
    keep = {int(c) for c in installed_chapters}
    gone = sorted(c for c in picks if c not in keep)
    if gone:
        save(content_root, {c: v for c, v in picks.items() if c in keep})
    return gone


def set_pick(content_root, chapter, slots):
    """Set one chapter's picks (slots: {"stage","boss","extra"}; a missing slot keeps what it had, "" = the level's own
    music) -> the chapter's slots now."""
    if isinstance(chapter, bool) or not isinstance(chapter, int) or not FIRST <= chapter <= LAST:
        raise ChapterMusicError("chapter music is for chapters %d-%d" % (FIRST, LAST))
    if not isinstance(slots, dict) or set(slots) - set(SLOTS):
        raise ChapterMusicError("the music slots are stage, boss and extra")
    for s, v in slots.items():
        if not valid_cue(v):
            raise ChapterMusicError("%r is not a music cue name (1-31 letters, digits, _ - .)" % (v,))
    picks = load(content_root)
    cur = dict(picks.get(chapter) or {s: "" for s in SLOTS})
    cur.update(slots)
    picks[chapter] = {s: cur.get(s, "") for s in SLOTS}
    save(content_root, picks)
    return picks[chapter]
