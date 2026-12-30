"""Character slot layouts for OpenHoD (docs/research/OPENHOD_MOVE_SLOTS.md §4.1, user answers §9 Q2).

A .hodmod may raise a character's skill sets, and a mod's own characters may add slot groups, in a top-level
"character_layout" list:

    "character_layout": [{"character": "<character uuid>", "sets": 3},
                         {"character": "<own character uuid>", "sets": 2,
                          "groups": [{"name": "familiar", "slots": 1, "accepts": ["soul:enchant"],
                                      "title": {"en": "Familiar"}}]},
                         {"character": "<character uuid>", "pages": "weapon_categories"}]

- "sets": the character's skill sets (pages of 4 skill slots the player switches with the "Next skill set" action),
  1 and up. Official characters have 1 (the stock game); a mod for one raises it with one line. With two mods setting one
  character the highest wins (merged; the mod list says so).
- "groups": extra slot groups after the stock 15 slots (numbered 15 and up, after the extra sets' slots), only for a
  character the mod adds itself (its "characters" block). Each: "name" (a-z, 0-9, -), "slots" 1 and up, "accepts" the
  items it holds ("<kind>" or "<kind>:<slot>", itemslots.KINDS and itemslots.SLOT_VALUES), "title" {lang: text}.
  One mod gives one character's groups: a second mod's groups for the same character are refused at the start.
- "pages": "weapon_categories" (the only value): the character's two hand rows in the equipment menu get the weapon
  category pages, the stock ones and the mods' ("menu_category"), as characters 1-2 have them in the stock game (who
  have them anyway: there it changes nothing). Any character, the mod's own or not; any mod asking is enough.

A mod may give as many characters, groups, slots and sets as it wants: a set's and a slot's number is 16 bits in the save
(MAX_SETS, MAX_GROUP_SLOTS), nothing else counts them. An OpenHoD build without FEATURE in its stamp leaves out a layout
past 16 sets, 8 groups or 16 slots a group: the Mod Loader keeps such a mod off there (past_old_builds).

Only an OpenHoD build reads them (hodmods\\items.json "layouts", itemslots.items_decls); the older PC build and the HoD proxy
play every character with the stock layout. The Character Builder writes the "slots" part of a built character here.
"""
import re

from . import identity, itemslots

CAPABILITY = "character-layout"   # (a .hodmod with "character_layout" names it in "needs": hodmod.CAPABILITIES)
MAX_SETS = 0xFFFF          # (the fork's src/hod/chars/sets.h kMaxSets)
MAX_GROUP_SLOTS = 0xFFFF   # (groups.h kMaxGroupSlots)
FEATURE = "char-layouts-any"   # (the stamp feature of an OpenHoD build that reads a layout of any size)
OLD_SETS, OLD_GROUPS, OLD_GROUP_SLOTS = 16, 8, 16   # (what a build without it reads)
PAGES = "weapon_categories"   # (the one value of "pages": items/wcat.cpp in the fork)
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,23}\Z")
# (the stock groups, slots 0-14 in the stock order: a mod's groups never take these names)
STOCK_GROUPS = ("hands", "head", "body", "legs", "feet", "acc", "skills", "special", "enchant", "item")
LANGS = itemslots.LANGS


class LayoutError(ValueError):
    pass


def _accept(v, what):
    if not isinstance(v, str):
        raise LayoutError("%s: \"<kind>\" or \"<kind>:<slot>\"" % what)
    kind, _, slot = v.partition(":")
    if kind not in itemslots.KINDS:
        raise LayoutError("%s: %s is not an item kind (%s)" % (what, kind, ", ".join(itemslots.KINDS)))
    if slot and (slot not in itemslots.SLOT_VALUES or kind not in itemslots.SLOT_KINDS):
        raise LayoutError("%s: %s's slot is one of %s, for %s only" % (
            what, v, ", ".join(itemslots.SLOT_VALUES), ", ".join(sorted(itemslots.SLOT_KINDS))))
    return v


def shares_stock_slot(accept):
    """Whether an "accepts" entry names items a stock slot takes that a group can share (the fork's groups.cpp HostOf):
    the game leaves out a group whose first entry has none, so its slots would be missing without a word to the player."""
    kind, _, slot = accept.partition(":")
    return accept in ("weapon", "armor") or (kind in itemslots.SLOT_KINDS and slot in ("special", "enchant"))


def _group(g, what):
    if not isinstance(g, dict) or set(g) - {"name", "slots", "accepts", "title"}:
        raise LayoutError("%s: {\"name\", \"slots\", \"accepts\", \"title\"}" % what)
    name = g.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name) or name in STOCK_GROUPS:
        raise LayoutError("%s.name: a-z, 0-9 and - (up to 24), not a stock group's (%s)" % (what, ", ".join(STOCK_GROUPS)))
    n = g.get("slots")
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MAX_GROUP_SLOTS:
        raise LayoutError("%s.slots: 1-%d" % (what, MAX_GROUP_SLOTS))
    acc = g.get("accepts")
    if not isinstance(acc, list) or not acc:
        raise LayoutError("%s.accepts: a list of item kinds" % what)
    acc = [_accept(a, "%s.accepts[%d]" % (what, i)) for i, a in enumerate(acc)]
    if len(set(acc)) != len(acc):
        raise LayoutError("%s.accepts: each kind once" % what)
    if not shares_stock_slot(acc[0]):
        raise LayoutError("%s.accepts: the first is weapon, armor, \"<kind>:special\" or \"<kind>:enchant\" (%s): the game "
                          "leaves out a group that starts with %s; skill items use the skill sets" % (
                              what, ", ".join(sorted(itemslots.SLOT_KINDS)), acc[0]))
    title = g.get("title")
    if not isinstance(title, dict) or "en" not in title or set(title) - set(LANGS) or any(
            not isinstance(t, str) or not 1 <= len(t) <= 40 for t in title.values()):
        raise LayoutError("%s.title: {lang: text up to 40} for %s, en required" % (what, ", ".join(LANGS)))
    return {"name": name, "slots": n, "accepts": acc, "title": {lang: title.get(lang, title["en"]) for lang in LANGS}}


def parse(v, own_characters=(), what="character_layout"):
    """A .hodmod's "character_layout" -> [{"character": uuid, "sets": n, "groups": [...], "pages"?}] (sets 1 and no
    groups when left out, "pages" only when given). own_characters: the UUIDs of the characters the mod adds (only those take "groups"). Raises
    LayoutError."""
    if not isinstance(v, list) or not v:
        raise LayoutError("%s: a list of characters" % what)
    own = {str(identity.parse(u)) for u in own_characters if identity.is_uuid(u)}
    out, seen = [], set()
    for n, e in enumerate(v):
        w = "%s[%d]" % (what, n)
        if not isinstance(e, dict) or set(e) - {"character", "sets", "groups", "pages"}:
            raise LayoutError("%s: {\"character\": uuid, \"sets\", \"groups\", \"pages\"}" % w)
        c = e.get("character")
        if not identity.is_uuid(c):
            raise LayoutError("%s.character: the character's uuid" % w)
        c = str(identity.parse(c))
        if c in seen:
            raise LayoutError("%s: character %s twice" % (w, c))
        seen.add(c)
        sets = e.get("sets", 1)
        if isinstance(sets, bool) or not isinstance(sets, int) or not 1 <= sets <= MAX_SETS:
            raise LayoutError("%s.sets: 1-%d skill sets" % (w, MAX_SETS))
        groups = e.get("groups", [])
        if groups and c not in own:
            raise LayoutError("%s.groups: only for a character this mod adds (its \"characters\")" % w)
        if not isinstance(groups, list):
            raise LayoutError("%s.groups: a list of groups" % w)
        gs = [_group(g, "%s.groups[%d]" % (w, i)) for i, g in enumerate(groups)]
        if len({g["name"] for g in gs}) != len(gs):
            raise LayoutError("%s.groups: each name once" % w)
        if "pages" in e and e["pages"] != PAGES:
            raise LayoutError("%s.pages: \"%s\"" % (w, PAGES))
        if sets == 1 and not gs and "pages" not in e:
            raise LayoutError("%s: sets 1, no groups and no pages is the stock layout (leave the character out)" % w)
        out.append(dict({"character": c, "sets": sets, "groups": gs}, **({"pages": PAGES} if "pages" in e else {})))
    return out


def past_old_builds(entries):
    """Why an OpenHoD build without FEATURE would leave out a layout of entries (parse's), or ""."""
    for e in entries or ():
        for n, most, what in [(e["sets"], OLD_SETS, "skill sets"), (len(e["groups"]), OLD_GROUPS, "slot groups")] + [
                (g["slots"], OLD_GROUP_SLOTS, "slots in the group " + g["name"]) for g in e["groups"]]:
            if n > most:
                return "it gives character %s %d %s, and this OpenHoD reads up to %d: update OpenHoD" % (
                    identity.short(e["character"]), n, what, most)
    return ""


def merged(mods):
    """This start's layouts from the mods that are on, in the loader's order: mods [(mod uuid, title, [entry])] (parse's
    entries). -> (layouts [{"character", "sets", "groups"?, "pages"?}], notes {mod uuid: [text]}, errors {mod uuid: why}): the
    highest sets per character wins (a note names the mod whose lower count is passed over); a character's groups come
    from one mod (a second mod giving groups to it gets an error: it can't be on); "pages" holds if any mod asks."""
    by, notes, errors, who = {}, {}, {}, {}
    for mu, title, entries in mods:
        for e in entries or ():
            c = e["character"]
            if not e.get("groups"):
                continue
            if c not in who:
                who[c] = (mu, title)
            elif who[c][0] != mu:
                errors.setdefault(mu, "it gives character %s slot groups, which %s already gives" % (
                    identity.short(c), who[c][1]))
    for mu, title, entries in mods:
        if mu in errors:
            continue
        for e in entries or ():
            c = e["character"]
            cur = by.setdefault(c, {"character": c, "sets": 1, "_by": None})
            if e["sets"] > cur["sets"]:
                if cur["_by"]:
                    notes.setdefault(cur["_by"][0], []).append(
                        "its %d skill sets for character %s are passed over: %s gives %d" % (
                            cur["sets"], identity.short(c), title, e["sets"]))
                cur["sets"], cur["_by"] = e["sets"], (mu, title)
            elif e["sets"] < cur["sets"] and e["sets"] > 1:
                notes.setdefault(mu, []).append("its %d skill sets for character %s are passed over: %s gives %d" % (
                    e["sets"], identity.short(c), cur["_by"][1], cur["sets"]))
            if e.get("groups") and "groups" not in cur:
                cur["groups"] = [dict(g) for g in e["groups"]]
            if e.get("pages"):
                cur["pages"] = e["pages"]
    out = []
    for c in sorted(by):
        x = {k: v for k, v in by[c].items() if k != "_by"}
        out.append(x)
    return out, notes, errors
