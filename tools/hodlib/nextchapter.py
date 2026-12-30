"""A chapter that leads straight into another when it is cleared: a level's own choice (T-recomp-fork-next-chapter), OpenHoD only.

A level with "next_chapter": {"uuid", "name"} (Level settings, "Next chapter") doesn't end in the menus: once it is cleared, the game is
saved and the results were shown, the chapter with that UUID starts with the same character and difficulty. A level's script can say
another one for the running stage: hod.next_chapter(uuid), or nil for the menus. Never a chapter number: each player has their own.
The name is for messages only (identity.ref). A chapter that isn't installed gives a notice in the game, and the menus open.

The chapter's manifest and mod.json carry the key, so it is in the level's content hashes and its online fingerprint
(levelsettings: the uuid, not the name). A start writes kinds\\next_chapter.txt (the fork's src/hod/nextchapter/nextchapter.h) for a build
whose stamp lists FEATURE; on another build the level plays as ever and the start notes it (modloader._next_chapters).
"""
import re

from . import identity

KEY = "next_chapter"                 # in the level, the chapter's manifest and mod.json: {"uuid", "name"}, or not there
FEATURE = "next-chapter"             # (openhod.json "features")
FILE = "next_chapter.txt"
HEADER = "next_chapter 1"
OFFICIAL = range(12)                 # (the official chapters' numbers, the DLC's among them: their UUIDs are identity.official)
STAGE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,31}\Z")
SCRIPT_RE = re.compile(r"\bnext_chapter\b")   # (the script's own way: hod.next_chapter)


def clean(v):
    """The value as it is kept: {"uuid", "name"}, or None for anything that names no chapter."""
    if not isinstance(v, dict) or not identity.is_uuid(v.get("uuid")):
        return None
    u = identity.parse(v["uuid"])
    return identity.ref(u, str(v.get("name") or "")[:80]) if u.strip("0-") else None


def of(v):
    """The {"uuid", "name"} a level project, manifest or mod.json asks for, or None."""
    return clean(v.get(KEY)) if isinstance(v, dict) else None


def key(v):
    """{KEY: value} to put into a manifest, {} without one."""
    r = of(v)
    return {KEY: r} if r else {}


def text(rows, again=(), own=None):
    """The kind file for {stage name: uuid}, sorted; "" for none (then no file). again: the stages that lead into their own chapter ("self":
    the game starts that stage again, also in the editor's Play copy, which has no number under the level's uuid). own: {stage name: the level's own uuid} of that copy, for a script that names it."""
    out = sorted("%s %s%s" % (s, identity.parse(u), " self" if s in again else "") for s, u in rows.items() if STAGE_RE.match(s) and identity.is_uuid(u))
    out += sorted("%s %s own" % (s, identity.parse(u)) for s, u in (own or {}).items() if STAGE_RE.match(s) and identity.is_uuid(u))
    return "\n".join([HEADER] + out) + "\n" if out else ""
