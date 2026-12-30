"""OpenHoD's hodmods\\identity.txt: the numbers the tools gave things this start, by UUID
(docs/research/OPENHOD_UUID_CONTENT.md §2.3).

The fork reads <exe folder>\\hodmods\\identity.txt at boot (src/hod/ids/ids_game.cpp; parsed by registry.cpp
ParseIdentity) as the third layer of its identity registry, after the official table and the packages' declarations
(mod.json, openhod_ids.json). One line per number: "kind number uuid name", '#' comments; the name is the rest of
the line and may be empty. The Mod Loader writes it at each start of an OpenHoD build (modloader.start_setup), from
the same numbering the save remap uses (saveremap.current_numbers: item_slots.json with the legacy pins, identity.json
"numbers"), so the registry, the item tables and the save agree. hodlib/saveconvert.py reads its chapter lines
(`to-openhod`: which chapter from 12 on is which level).

What it holds:
  item     the global item id (the kind's base + index, or past the kind's stock range its extension id:
           itemslots.value(kind, index, "id")) of every item of the mods that are on that the item slots' registry or a
           legacy pin gives an index past the kind's official ones (one whose mod is off has no line: entries)
  chapter  each chapter number from 12 on a level of the Mod Loader's holds (identity.json numbers.chapter)
  package  each package number that is not an official DLC's (identity.json numbers.package)
Characters are the registry's own run ids (OPENHOD_UUID_CONTENT §4a.2) and enemies come from the packages'
declarations or the derived UUID, so neither is written here. A number an official thing has is never written (the
fork keeps the official UUID and logs the line). Things no longer installed keep their lines while nothing installed
has their number (identity.json keeps them for the save: merge_numbers), so a save's dormant content still has its
UUID. The items of the format 2 mods' package have their numbers from its own openhod_ids.json, not from the registry:
a registry line that says otherwise (an item the mod had in its format 1 form, or a number the package now uses) is
left out, or the fork would tell the player of an ID conflict that isn't one.
"""
import json
import os

from . import identity, itemslots

FOLDER = "hodmods"
FILE = "identity.txt"
# (src/hod/ids/official.inc: kOfficialChapterLast, kOfficialPackages; items: itemslots.KINDS[kind].official)
OFFICIAL_CHAPTER_LAST = 11
OFFICIAL_PACKAGES = frozenset((1, 2, 3, 4, 7, 11, 12, 13, 14, 15, 16, 28, 29))
MAX_NUMBER = 999999999   # (the fork's parser: at most 9 digits)
HEADER = ("# OpenHoD identity: the numbers the tools gave things this start (written by the Mod Loader at each start;\n"
          "# read by the game at boot). kind number uuid name\n")


def path_for(exe):
    """<exe folder>\\hodmods\\identity.txt."""
    return os.path.join(os.path.dirname(os.path.abspath(exe)), FOLDER, FILE)


def _name(v):
    """A name on one line: no line breaks or other control characters, spaces collapsed."""
    if not isinstance(v, str):
        return ""
    return " ".join("".join(c if c >= " " and c != "\x7f" else " " for c in v).split())


def entries(numbers, declared=None, only=None):
    """[(kind word, number, uuid)] of a numbering ({kind: {uuid: number}}: saveremap.current_numbers), sorted by kind
    and number. Item kinds become "item" with the global item id; official numbers and out-of-range ones are left
    out; a number twice in one kind word keeps the first (current_numbers never gives one). declared: {uuid: global item
    id} of this start's items: a line that gives one of them another number, or its number to another item, is left out. only: the item UUIDs that are in
    the game this start; the line of any other item is left out (None: every line). An item whose mod is off has no row in any
    table: with a number the game would put it where it was worn, find no row and empty the slot for good. Without one the
    game keeps it aside, worn slot included, until the mod is on again."""
    out = {}
    only = None if only is None else {str(identity.parse(u)) for u in only}
    declared = {str(identity.parse(u)): n for u, n in (declared or {}).items()}
    holder = {n: u for u, n in declared.items()}
    for kind, nums in (numbers or {}).items():
        if not isinstance(nums, dict):
            continue
        for u, n in nums.items():
            if isinstance(n, bool) or not isinstance(n, int) or n < 0 or not identity.is_uuid(u):
                continue
            if kind in itemslots.KINDS:
                k = itemslots.KINDS[kind]
                if n < k.official or n >= itemslots.index_cap(kind, True):   # (past the stock range: the extension
                    continue   # id, itemslots.EXT_BASE, numbered on an OpenHoD build with extension ids)
                word, num = "item", itemslots.value(kind, n, "id")
            elif kind == "chapter":
                if not OFFICIAL_CHAPTER_LAST < n:
                    continue
                word, num = "chapter", n
            elif kind == "package":
                if n < 1 or n in OFFICIAL_PACKAGES:
                    continue
                word, num = "package", n
            else:
                continue
            u = str(identity.parse(u))
            if num > MAX_NUMBER or word == "item" and (only is not None and u not in only or declared.get(u, num) != num or holder.get(num, u) != u):
                continue
            out.setdefault((word, num), u)
    order = {"package": 0, "chapter": 1, "item": 2}
    return sorted(((w, n, u) for (w, n), u in out.items()), key=lambda e: (order[e[0]], e[1]))


def text(numbers, name=None, declared=None, only=None):
    """The file's text. name(uuid) -> a display name or None (the catalog's). declared, only: see entries."""
    lines = [HEADER]
    for w, n, u in entries(numbers, declared, only):
        nm = _name(name(u) if name else None)
        lines.append("%s %d %s%s\n" % (w, n, u, (" " + nm) if nm else ""))
    return "".join(lines)


def write(exe, numbers, name=None, declared=None, only=None):
    """Writes <exe folder>\\hodmods\\identity.txt (UTF-8, LF) when its text changed -> True when written. The folder
    is made. Raises OSError."""
    p = path_for(exe)
    want = text(numbers, name, declared, only)
    try:
        with open(p, encoding="utf-8", newline="") as f:
            if f.read() == want:
                return False
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        pass
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(want)
    os.replace(tmp, p)
    return True


ITEMS_FILE = "items.json"   # (OPENHOD_MOVE_SLOTS.md §4.1, §4.2, §5: itemslots.items_decls)


def items_path_for(exe):
    """<exe folder>\\hodmods\\items.json."""
    return os.path.join(os.path.dirname(os.path.abspath(exe)), FOLDER, ITEMS_FILE)


def write_items(exe, decls):
    """Writes <exe folder>\\hodmods\\items.json (UTF-8, LF; itemslots.items_decls: this start's items of the mods that
    are on with their slot, shot and motion declarations, and the character layouts) when its text changed -> True
    when written. decls None or with nothing in it: the file is removed (a build never reads another start's). The
    folder is made. Raises OSError."""
    p = items_path_for(exe)
    if not decls or not (decls.get("items") or decls.get("layouts")):
        try:
            os.remove(p)
            return True
        except FileNotFoundError:
            return False
    want = json.dumps(decls, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    try:
        with open(p, encoding="utf-8", newline="") as f:
            if f.read() == want:
                return False
    except (OSError, ValueError):
        pass
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(want)
    os.replace(tmp, p)
    return True


def find(exe, content_root=None):
    """The identity file the fork reads (<exe folder>\\hodmods\\identity.txt), else one in the content folder's
    hodmods (a copy put there by hand), else None."""
    for p in ([path_for(exe)] if exe else []) + ([os.path.join(content_root, FOLDER, FILE)] if content_root else []):
        if os.path.isfile(p):
            return p
    return None
