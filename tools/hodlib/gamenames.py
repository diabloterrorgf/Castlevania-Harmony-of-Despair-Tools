"""The game's own things by name: "game:<kind>/<name>" (docs/research/OPENHOD_100_CHAR_MODS.md section 1).

The list is tools/hodlib/game_names.json, written by gen_game_names.py and frozen: a name that is in it never changes,
new ones may be added. A name is the English name in lower case with dashes; the second thing of a kind with the same
name gets "-2". Each name stands for one official thing, the (kind word, number) that identity.official() takes.

  find("weapon", "confodere")  -> GameName or None
  by_uuid(uuid)                -> GameName or None
  near("weapon", "confoder")   -> up to 3 "game:..." names like it
  search("vampire killer")     -> [GameName]
  find_text("enter")           -> (group, line) of a "game:text/" name (game_texts.json), or None

  hodtools names <text> [--kind weapon] [--uuid] [--json]     searches the list
"""
import argparse
import collections
import difflib
import functools
import json
import os
import re
import sys
import unicodedata

from . import identity

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "game_names.json")
PREFIX = "game:"
FORK_FILE = "game_names.txt"   # (in kinds\\, for an OpenHoD build with FORK_FEATURE: fork_text)
FORK_FEATURE = "script-values"
ITEM_KINDS = ("weapon", "armor", "subweapon", "soul", "darkmagic", "spell", "glyph", "spirit", "beast", "martial",
              "consumable", "special")   # (itemslots.KINDS, in its order)
# kind of a game: name -> the kind word identity.official() takes (a stage is an official chapter: one stage each)
OFFICIAL = dict({k: "item" for k in ITEM_KINDS}, character="character", enemy="enemy", stage="chapter",
                difficulty="difficulty")
KINDS = tuple(OFFICIAL)


class GameName(collections.namedtuple("GameName", "kind name number title key")):
    """One official thing. number: what identity.official() takes (an item's id, an enemy's record index, a stage's
    chapter); title: the English name; key: the game's own file or record name ("" when it has none)."""
    __slots__ = ()

    @property
    def ref(self):
        return "%s%s/%s" % (PREFIX, self.kind, self.name)

    @property
    def uuid(self):
        return identity.official(OFFICIAL[self.kind], self.number)


def slug(title):
    """An English name as a game: name: lower case, accents and apostrophes dropped, anything else a dash."""
    s = unicodedata.normalize("NFKD", title)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


@functools.lru_cache(maxsize=1)
def names():
    """{kind: {name: GameName}}, in the file's order."""
    with open(FILE, encoding="utf-8") as f:
        d = json.load(f)["names"]
    return {k: {r[0]: GameName(k, r[0], r[1], r[2], r[3] if len(r) > 3 else "") for r in d[k]} for k in KINDS}


@functools.lru_cache(maxsize=1)
def _uuids():
    return {g.uuid: g for d in names().values() for g in d.values()}


def find(kind, name):
    return names().get(kind, {}).get(name)


def by_uuid(u):
    return _uuids().get(identity.parse(u))


def near(kind, name, most=3):
    """The "game:..." names an unknown one may have meant: the same name of another kind, then names like it."""
    s = slug(name)
    out = [g.ref for k, d in names().items() if k != kind for g in [d.get(s)] if g]
    mine = names().get(kind, {})
    words = [w for w in s.split("-") if len(w) > 2]
    like = difflib.get_close_matches(s, list(mine), most, 0.6)
    like += [n for n in mine if s and (s in n or any(w in n.split("-") for w in words))]
    return list(dict.fromkeys([mine[n].ref for n in like] + out))[:most]


def search(text, kind=None):
    """Every name whose English name or game: name has each word of `text`."""
    words = [slug(w) for w in text.split()]
    return [g for k, d in names().items() if kind in (None, k) for g in d.values()
            if all(w in g.name or w in slug(g.title) for w in words)]


# The game's texts a format 2 mod may name, "game:text/<name>" (a mirror tag's prompt_text,
# OPENHOD_FORMAT2_STAGE_KEYS.md D9): a small frozen list of its own, game_texts.json (gen_game_texts.py). A text has no
# UUID and the fork never needs its name, so it is not a kind of game_names.json.
TEXT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "game_texts.json")
TEXT_KIND, CELL_KIND = "text", "cell"   # (the extra kinds `hodtools names --kind` lists: texts, and kinds.ALIAS_NAMES)
# The game's item icons that none of its items shows, as an item's "icon": "game:icon/<name>": {name: (icon sheet, picture)}.
# FROZEN like the names. (An icon that an item has is named by that item.)
ICON_KIND = "icon"
ICONS = {"shield-rod": ("weapon", 66)}


@functools.lru_cache(maxsize=1)
def texts():
    """{name: (group, line, English text)}, in the file's order."""
    with open(TEXT_FILE, encoding="utf-8") as f:
        return {r[0]: (r[1], r[2], r[3]) for r in json.load(f)["texts"]}


def find_text(name):
    """(group, line) of a game:text/ name ("game:text/" left off), or None."""
    t = texts().get(name)
    return None if t is None else t[:2]


def text_name(group, line):
    """The game:text/ name of the game's text (group, line) ("game:text/" left off), or None."""
    return next((n for n, t in texts().items() if t[:2] == (group, line)), None)


def near_text(name, most=3):
    """The "game:text/..." names an unknown one may have meant."""
    s = slug(name)
    return ["%stext/%s" % (PREFIX, n) for n in difflib.get_close_matches(s, list(texts()), most, 0.5)]


def _extra_rows(kind, words):
    """[(ref, title)] of `hodtools names --kind text|cell` whose name or title has each word."""
    if kind == TEXT_KIND:
        rows = [("%stext/%s" % (PREFIX, n), t[2]) for n, t in texts().items()]
    elif kind == ICON_KIND:
        rows = [("%sicon/%s" % (PREFIX, n), "a picture of the %s icons" % sheet) for n, (sheet, _at) in ICONS.items()]
    else:
        from . import kinds
        title = {s["alias"]: s["name"] for s in kinds.ELEF_SHAPES if s.get("alias") is not None}
        rows = [("%scell/%s" % (PREFIX, n), title.get(c, "").replace("Player-only ", "")) for n, c in kinds.ALIAS_NAMES.items()]
    return [r for r in rows if all(w in r[0] or w in slug(r[1]) for w in words)]


def fork_text():
    """kinds\\game_names.txt: the names for hod.item and hod.character on an OpenHoD build that has script values
    (src/hod/behaviour/bh_values.h reads it): "gamenames 1", then "<kind>/<name> <uuid>" sorted by name."""
    rows = sorted("%s/%s" % (k, n) for k, d in names().items() for n in d)
    return "".join(["gamenames 1\n"] + ["%s %s\n" % (r, find(*r.split("/", 1)).uuid) for r in rows])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hodtools names", description="Searches the game: names a mod can use.")
    ap.add_argument("text", nargs="*", help="words of the name (none: the whole list)")
    ap.add_argument("--kind", choices=KINDS + (TEXT_KIND, CELL_KIND, ICON_KIND),
                    help="only this kind (text: the game's texts a mod may name; icon: its icons no item shows; cell: the one-way "
                         "floors and stairs pieces a player-only collision shape's alias names)")
    ap.add_argument("--uuid", action="store_true", help="print each thing's uuid too")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    a = ap.parse_args(argv)
    if a.kind in (TEXT_KIND, CELL_KIND, ICON_KIND):   # (no UUID: names only)
        rows = _extra_rows(a.kind, [slug(w) for w in a.text])
        if a.json:
            print(json.dumps([{"name": r, "title": t} for r, t in rows], indent=1))
        elif rows:
            wide = max(len(r) for r, _t in rows)
            for r, t in rows:
                print("%-*s  %s" % (wide, r, t if _printable(t) else ascii(t)[1:-1]))
        else:
            print("no game name has %r (kind %s)" % (" ".join(a.text), a.kind))
        return 0 if rows else 1
    got = search(" ".join(a.text), a.kind)
    if a.json:
        print(json.dumps([{"name": g.ref, "title": g.title, "uuid": g.uuid} for g in got], indent=1))
    elif got:
        wide = max(len(g.ref) for g in got)
        for g in got:
            print("%-*s  %s%s" % (wide, g.ref, g.uuid + "  " if a.uuid else "", ascii(g.title)[1:-1]
                                  if not _printable(g.title) else g.title))
    else:
        print("no game name has %r%s" % (" ".join(a.text), " (kind %s)" % a.kind if a.kind else ""))
    return 0 if got else 1


def _printable(s):
    try:
        s.encode(sys.stdout.encoding or "ascii")
        return True
    except (UnicodeEncodeError, LookupError):
        return False


if __name__ == "__main__":
    sys.exit(main())
