"""Clear Save Data Options (the Mod Loader's dialog): what the game save keeps for the tools' content, in groups the
player ticks, and the clear itself. Offline only (the game closed); one backup of savedata.dat and one zip of the mod
save files it touches, before anything changes.

The save (savedata.dat, 15,104 bytes, docs/research/SAVE_NUMBER_KEYED_FIELDS.md) holds things by number. The numbers
of the tools' content are the save's own record (numbers.json next to the save, saveremap.py, UUID piece C2), so every
group reads the save in the numbering it is really in (a chapter moved since the last start is still at its old
number in the save); a save with no record yet is read in this install's numbering.

Groups (keys "<group>:<what>"):
  chapter:N   a custom chapter (numbers above the official ones, 12-32): high scores and best times (Normal, Hard),
              music choices; cleared flags only with "uncleared";
  official:N  a base-game or official DLC chapter (1-11), the same fields: base-game progress, listed apart;
  music:N     a chapter's remembered music choices only (keys and flags, savemusic.py);
  seat:ID     a new character's 290 bytes at id 12-15 (charsave.FIELDS: equipment, play time, counters, mastery,
              colour; the "equipment initialised" flag 0 gives it its default equipment again). Id 16 is the base
              game's hidden Axe Armor: never offered;
  rows:U32:UUID  a character's rows kept in a mod's save folder while it has no seat (character_rows.bin, S6);
  items:OWNER the inventory bytes of a mod's items, the equipped slots holding them, and their mastery points
              (saveremap.apply with a clear plan: the same reset the remap gives a number nobody has);
  kills:OWNER a custom chapter's own enemies' kill counts (enemy records 56+);
  store:U32:XUID[:debug]  a mod's save folder for this profile (modstores: store.json, and its character rows).
An OpenHoD save (the stock block plus its extension area) keeps the mods' things in the area by UUID, so they are read and
taken out there, and at the numbers they had in the stock block (saveparts.py; chapters: CHUU). Its groups: chapter,
  char:UUID   a mod character (whatever its number): progress, equipment, mastery, skill sets, extra slots, chosen look;
  items:OWNER, kills:OWNER  as above, for every mod: on, off or removed;
store and official (with its music). Every other part of the area stays as it is.
Nothing of the base game's own items, characters 1-11 and 16, gold, options or official enemies is ever touched.
"""
import os
import shutil
import struct
import time
import uuid

from . import charsave, identity, itemslots, modstores, saveconvert, saveio, saveparts, saveremap as sr

OFFICIAL_LAST = 11        # (base game 1-6 + the official map DLC chapters 7-11: modloader.RESERVED)
SEATS = charsave.SEATS    # (12-15; 16 is Axe Armor's)
MUSIC_SLOTS = ("stage", "boss", "extra")
FIRST_CUSTOM_RECORD = 56  # (enemy records below are the base game's: SAVE_NUMBER_KEYED_FIELDS §3.4)


class ClearError(ValueError):
    pass


def openhod_parts(data):
    """What an OpenHoD save keeps of mods' items, characters and enemies (saveparts.read) -> (parts or None, note)."""
    try:
        return saveparts.read(data), ""
    except (saveparts.PartsError, saveconvert.ConvertError) as e:
        return None, "mod items, characters and enemy records can't be cleared in this save: %s" % e


# ------------------------------------------------------------------ the save's numbering
def save_numbering(save_path, xuid, data_dir, data, numbers_now):
    """The numbering the save is in -> (numbers, from_record). Read only: the record (or a loader-data record not yet
    moved next to the save), its pending change resolved by the save's sha256; numbers_now when there is none."""
    paths = [sr.snapshot_path(data_dir, xuid, save_path), sr.legacy_snapshot_path(data_dir, xuid, save_path)]
    for p in paths:
        if os.path.isfile(p):
            snap = sr.load_snapshot(p)   # (RemapError: a damaged record; the caller says so)
            nums = sr.resolve_pending(snap, sr.sha256(data))
            if nums is not None:
                try:   # (seats swapped in the game since)
                    live = charsave.load_characters(save_path, xuid) if len(data) == sr.SAVE_SIZE else None
                except charsave.CharSaveError:   # (damaged: the record's holders, as at a start)
                    live = None
                return charsave.seated_in(nums, live) if live and live["seats"] else nums, True
    return numbers_now or {}, False


def pending_change(save_path, xuid, data_dir):
    """Whether the save's record holds an interrupted number change (a start stopped mid-remap): a clear then would
    change the save's sha256, which the next start reads as "the change was written"."""
    for p in (sr.snapshot_path(data_dir, xuid, save_path), sr.legacy_snapshot_path(data_dir, xuid, save_path)):
        if os.path.isfile(p):
            snap = sr.load_snapshot(p)
            return bool(snap and snap.get("pending"))
    return False


# ------------------------------------------------------------------ what each field holds
def _chapter_state(data, n):
    """{"score": [n, h], "time": [n, h], "music": [slot names], "cleared": [n, h]} of chapter n."""
    sc = [struct.unpack_from(">i", data, sr.HIGH_SCORE + 8 * (n - 1) + 4 * h)[0] for h in (0, 1)]
    tm = [struct.unpack_from(">i", data, sr.BEST_TIME + 8 * (n - 1) + 4 * h)[0] for h in (0, 1)]
    mu = [MUSIC_SLOTS[s] for s in range(3) if struct.unpack_from(">I", data, sr.MUSIC + 12 * (n - 1) + 4 * s)[0]
          or data[sr.MUSIC_SET + 3 * (n - 1) + s]]
    cl = [data[sr.CLEARED + 2 * (n - 1) + h] for h in (0, 1)]
    return {"score": sc, "time": tm, "music": mu, "cleared": cl}


def _time_text(t):
    return "%d:%02d.%02d" % (t // 6000, t // 100 % 60, t % 100)


def _records_text(st):
    parts = []
    for h, what in ((0, "Normal"), (1, "Hard")):
        bits = []
        if st["score"][h] != sr.NO_SCORE:
            bits.append("score %d" % st["score"][h])
        if st["time"][h] != sr.NO_TIME:
            bits.append("best time %s" % _time_text(st["time"][h]))
        if bits:
            parts.append("%s: %s" % (what, ", ".join(bits)))
    return parts


def _openhod_states(data, chapters):
    """{chapter number: _chapter_state} of an OpenHoD save's mod chapters, from the area's CHUU entries (chapters:
    {number: uuid}); a chapter it has no entry of has nothing saved."""
    entries = {}
    for tag, _v, _f, d in saveconvert.split_save(bytes(data))[1] or []:
        if tag == saveconvert.CHUU:
            entries.update((e["uuid"], e) for e in saveconvert.decode_chuu(d))
    out = {}
    for n, u in chapters.items():
        if n <= OFFICIAL_LAST:
            continue
        e = entries.get(str(uuid.UUID(u)))
        out[n] = {"score": e["high_score"], "time": e["best_time"], "cleared": e["cleared"],
                  "music": [MUSIC_SLOTS[s] for s in range(3) if e["bgm"][s] or e["bgm_flags"][s]]} if e else \
            {"score": [sr.NO_SCORE] * 2, "time": [sr.NO_TIME] * 2, "cleared": [0, 0], "music": []}
    return out


def _chapter_item(key, label, data, n, group, st=None):
    st = st or _chapter_state(data, n)
    rec = _records_text(st)
    has_records = bool(rec) or bool(st["music"])
    what = rec + (["music choices (%s) back to the stage's own" % ", ".join(st["music"])] if st["music"] else [])
    cleared = [w for h, w in ((0, "Normal"), (1, "Hard")) if st["cleared"][h]]
    return {"key": key, "group": group, "chapter": n, "label": label,
            "change": ["chapter %s: %s" % (label, "; ".join((["records reset (%s)" % "; ".join(rec)] if rec else []) + (
                ["music choices (%s) back to the stage's own" % ", ".join(st["music"])] if st["music"] else [])))]
            if what else [],
            "cleared": cleared, "empty": not has_records and not cleared,
            "detail": "; ".join(what) if what else ("only its cleared marks" if cleared else "nothing saved")}


def _music_item(n, label, data):
    st = _chapter_state(data, n)
    if not st["music"]:
        return None
    return {"key": "music:%d" % n, "chapter": n, "label": label, "empty": False,
            "detail": "remembered music for %s" % ", ".join(st["music"]),
            "change": ["chapter %d's music choices (%s) back to the stage's own" % (n, ", ".join(st["music"]))]}


def _owned_items(data, numbers):
    """[(kind, uuid, index, copies, equipped)] of every numbered (registry, pinned or fixed) item the save has: an
    inventory byte or an equipped slot."""
    equipped = {}
    for i in range(sr.CHARS * sr.EQUIP_WORDS):
        w = struct.unpack_from(">I", data, sr.EQUIP + 4 * i)[0]
        if w:
            equipped[w] = equipped.get(w, 0) + 1
    out = []
    fixed = {}   # (Nathan's cards never move: theirs whether the registry lists them or not)
    for u, (_m, kind, idx) in itemslots.FIXED.items():
        fixed.setdefault(kind, {})[u] = idx
    for kind in sr.ITEM_KINDS:
        k = itemslots.KINDS[kind]
        entries = dict(fixed.get(kind) or {})
        taken = set(entries.values())
        entries.update({u: i for u, i in (numbers.get(kind) or {}).items() if i not in taken})
        for u, idx in sorted(entries.items(), key=lambda kv: kv[1]):
            if not isinstance(idx, int) or not k.official <= idx < k.count:
                continue   # (never an official number)
            iid = k.base + idx
            inv = data[sr.INVENTORY + iid] if iid < sr.INVENTORY_SIZE else 0
            if inv or equipped.get(iid):
                out.append((kind, u, idx, inv >> 4, equipped.get(iid, 0)))
    return out


def item_owner(u, kind, index, owner):
    """The mod that owns an item: a fixed item's or a pin's mod (itemslots), else owner(u) (the catalog's)."""
    if u in itemslots.FIXED:
        return itemslots.FIXED[u][0]
    by = itemslots.PINS.get(kind, {})
    if index in by and itemslots.pin_uuid(by[index], kind, index) == u:
        return by[index]
    return owner(u)


# ------------------------------------------------------------------ the options
def _safe(fn):
    """fn(uuid), None for one the identity rules refuse: a save may hold any 16 bytes."""
    def get(u):
        try:
            return fn(u)
        except identity.IdentityError:
            return None
    return get


def top_owner(owner):
    """owner(), but the mod or level at the top: an enemy of an enemy pack's level is the pack's."""
    owner = _safe(owner)

    def top(u):
        seen, o = {u}, owner(u)
        while o and o not in seen:
            seen.add(o)
            nxt = owner(o)
            if not nxt:
                break
            o = nxt
        return o
    return top


def _count(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else many or one + "s")


def _shown(names, most=6):
    return ", ".join(names[:most]) + (" and %d more" % (len(names) - most) if len(names) > most else "")


def _by_owner(uuids, owner):
    out = {}
    for u in uuids:
        out.setdefault(owner(u) or "", []).append(u)
    return out


def _pinned():
    """{uuid: (mod, kind, index)} of the items the tools keep at one place (itemslots.PINS, FIXED): no catalog has the pins."""
    out = {u: (itemslots.PINS[kind][i], kind, i) for kind, by in itemslots.pins().items() for u, i in by.items()}
    out.update(itemslots.FIXED)
    return out


def _openhod_item_owner(owner):
    """item_owner() for an item known by its UUID alone."""
    pinned = _pinned()
    return lambda u: pinned[u][0] if u in pinned else owner(u)


def _openhod_groups(parts, name, owner):
    """The groups char, items and kills of an OpenHoD save (parts: saveparts.read)."""
    pinned = _pinned()

    def nm(u):
        return name(u) or ("%s %d" % pinned[u][1:] if u in pinned else u[:8])

    def owners(per):   # (by name, what nobody is known to own last)
        return sorted(per, key=lambda o: (not o, nm(o).lower() if o else ""))
    items = []
    for u, c in sorted(parts["characters"].items(), key=lambda kv: nm(kv[0]).lower()):
        o = owner(u)
        who = "Character of seat %d (from the older game version's save)" % c["seat"] if c["seat"] and u == saveparts.seat_uuid(c["seat"]) else \
            nm(u) + (" (from %s)" % nm(o) if o and nm(o) != nm(u) else "")
        items.append({"key": "char:%s" % u, "label": who, "empty": False, "detail": ", ".join(c["what"]),
                      "change": ["%s starts fresh: %s reset (default equipment the next time it is picked)" % (who, ", ".join(c["what"]))]})
    groups = [{"id": "char", "title": "Mod characters", "items": items,
               "about": "Each mod character's own progress: play time, counters, equipment, mastery, skill sets, extra slots and "
                        "chosen look. The items stay yours: see Mod items. Color palettes you made yourself stay too."}]
    per = _by_owner([u for u, i in parts["items"].items() if any(i.values())], _openhod_item_owner(owner))
    items = []
    for o in owners(per):
        us = sorted(per[o], key=lambda u: nm(u).lower())
        names = [nm(u) + (" ×%d" % parts["items"][u]["copies"] if parts["items"][u]["copies"] > 1 else "") for u in us]
        eq, sets = (sum(parts["items"][u][k] for u in us) for k in ("equipped", "sets"))
        label = nm(o) if o else "Items whose mod isn't known"
        more = ([_count(eq, "equipped slot") + " emptied"] if eq else []) + ([_count(sets, "place") + " in skill sets and extra slots emptied"] if sets else [])
        items.append({"key": "items:%s" % (o or "unknown"), "label": label, "empty": False, "detail": "%s: %s" % (_count(len(us), "item"), _shown(names)),
                      "change": ["%s: items taken out of the inventory (%s), %stheir mastery points reset" % (label, _shown(names), "".join(m + ", " for m in more))]})
    groups.append({"id": "items", "title": "Mod items", "items": items,
                   "about": "The items mods add, also of mods that are off or removed: how many you own, where they are equipped and "
                            "their mastery points. The base game's items are never touched."})
    per = _by_owner(parts["enemies"], owner)
    items = []
    for o in owners(per):
        kills, n = sum(parts["enemies"][u]["kills"] for u in per[o]), len(per[o])
        label = nm(o) if o else "Enemies whose mod or level isn't known"
        items.append({"key": "kills:%s" % (o or "unknown"), "label": label, "empty": False,
                      "detail": "%s of %s: %s" % (_count(kills, "kill"), _count(n, "enemy", "enemies"), _shown(sorted((nm(u) for u in per[o]), key=str.lower))),
                      "change": ["%s: records of its %s reset (%s)" % (label, _count(n, "enemy", "enemies"), _count(kills, "kill"))]})
    groups.append({"id": "kills", "title": "Enemy records", "items": items,
                   "about": "The Compendium's records of the enemies mods and levels add: how many you defeated, which you have seen and "
                            "when first. The base game's and official DLC's enemies are never touched."})
    return groups


def options(data, numbers, name, owner, chapter_title=None, rows_files=(), stores=(), xuid="", chapters=None, parts=None):
    """The dialog's groups for one save -> [group]. data: the save's bytes; numbers: save_numbering(); name(uuid) ->
    display name or None; owner(uuid) -> owning mod/level uuid or None; chapter_title(n) -> this install's title of
    chapter n or None; rows_files: [(uuid32 or "_characters", path, {char uuid: entry})] (character_rows.bin of this
    profile); stores: modstores.list_stores entries of this profile; chapters: {chapter number: uuid} of the game's
    identity file for an OpenHoD save (its groups: see the top), None for a stock one; parts: openhod_parts()[0] of it.
    A group: {"id", "title", "about", "items": [{"key", "label", "detail", "change": [lines], "empty"}], ...}."""
    if len(data) != sr.SAVE_SIZE and chapters is None:
        raise ClearError("the save is %d bytes, not %d" % (len(data), sr.SAVE_SIZE))
    openhod = None if chapters is None else _openhod_states(data, chapters)
    chapter_title = chapter_title or (lambda n: None)

    def nm(u, fallback=None):
        return name(u) or fallback or identity.short(u)

    by_number = {}
    for u, n in (numbers.get("chapter") or {}).items():
        if isinstance(n, int) and 1 <= n <= sr.CHAPTERS:
            by_number[n] = u
    if openhod is not None:   # (the numbers are the last start's: identity.txt)
        by_number = dict(chapters)

    def chapter_label(n):
        u = by_number.get(n) if n > OFFICIAL_LAST else None
        t = chapter_title(n)
        if u:
            return "%d. %s" % (n, nm(u, t))
        return "%d. %s" % (n, t or ("Chapter %d" % n))

    groups = []
    # Custom chapters
    items = [_chapter_item("chapter:%d" % n, chapter_label(n), data, n, "chapter")
             for n in range(OFFICIAL_LAST + 1, sr.CHAPTERS + 1)] if openhod is None else \
        [_chapter_item("chapter:%d" % n, chapter_label(n), data, n, "chapter", openhod[n]) for n in sorted(openhod)]
    items = [it for it in items if not it["empty"] or by_number.get(it["chapter"]) or chapter_title(it["chapter"])]
    groups.append({"id": "chapter", "title": "Custom chapters", "items": items, "uncleared_option": True,
                   "about": "High scores and best times (Normal and Hard) and the remembered music of the chapter "
                            "numbers above the official ones, e.g. after a new mod takes a chapter's number. "
                            "Its cleared marks stay unless you tick the option below."})
    # Music remembering
    items = [it for it in (_music_item(n, chapter_label(n), data) for n in range(OFFICIAL_LAST + 1, sr.CHAPTERS + 1))
             if it]
    groups.append({"id": "music", "title": "Music remembering", "items": items,
                   "about": "The music the game remembers choosing for each custom chapter (stage, boss and extra "
                            "track). Cleared, the chapter plays its stage's own music until another is chosen. Scores "
                            "and times are not changed. The base-game chapters' music is in the base-game group."})
    # New characters (ids 12-15)
    holder = {}
    for u, s in (numbers.get(charsave.KIND) or {}).items():
        if s in SEATS:
            holder[s] = u
    items = []
    for s in SEATS:
        rows = charsave.read_rows(data, s)
        if not any(rows):
            continue
        u = holder.get(s)
        if u:
            who = nm(u)
        elif s == 12 and charsave.KIND not in numbers:
            who = "Nathan (from the save's contents)"
        else:
            who = "no character holds it now (left from an earlier one)"
        items.append({"key": "seat:%d" % s, "label": "Id %d: %s" % (s, who), "empty": False,
                      "detail": "equipment, mastery, play time, counters and colour of id %d" % s,
                      "change": ["id %d (%s): equipment, mastery points, play time, counters and colour reset (it "
                                 "gets its default equipment the next time it is picked)" % (s, who)]})
    for owner32, path, entries in rows_files:
        where = "the kept rows file" if owner32 == charsave.FALLBACK else "its mod's save folder"
        for u, e in sorted(entries.items()):
            label = nm(u, e.get("name") if isinstance(e.get("name"), str) else None)
            items.append({"key": "rows:%s:%s" % (owner32, u), "label": "%s (kept while it has no seat)" % label,
                          "empty": False, "detail": "its progress kept in %s" % where,
                          "change": ["%s: the progress kept for it while it has no seat (in %s) is deleted; it starts "
                                     "fresh when it next gets a seat" % (label, where)]})
    groups.append({"id": "seat", "title": "New characters (ids 12-15)", "items": items,
                   "about": "What the save keeps per new character: Nathan and other mods' characters play at ids "
                            "12-15. Id 16 is the base game's hidden Axe Armor (not a mod's), so the list stops at 15 and "
                            "16 is never cleared. Items they own are shared with everyone: see Mod items."})
    # Mod items
    per = {}
    for kind, u, idx, copies, eq in _owned_items(data, numbers):
        o = item_owner(u, kind, idx, owner) or ""
        per.setdefault(o, []).append((kind, u, idx, copies, eq))
    items = []
    for o, its in sorted(per.items(), key=lambda kv: (not kv[0], nm(kv[0]) if kv[0] else "")):
        names = ["%s%s" % (nm(u, "%s %d" % (kind, idx)), " ×%d" % c if c > 1 else "") for kind, u, idx, c, _e in its]
        shown = ", ".join(names[:6]) + (" and %d more" % (len(names) - 6) if len(names) > 6 else "")
        label = nm(o) if o else "Items whose mod isn't known"
        eq = sum(e for *_r, e in its)
        items.append({"key": "items:%s" % (o or "unknown"), "label": label, "empty": False,
                      "detail": "%d item%s: %s" % (len(its), "" if len(its) == 1 else "s", shown),
                      "change": ["%s: items taken out of the inventory (%s)%s, and their mastery points reset" % (
                          label, shown, "; %d equipped slot%s emptied" % (eq, "" if eq == 1 else "s") if eq else "")]})
    groups.append({"id": "items", "title": "Mod items", "items": items,
                   "about": "The items mods add (item slots, Nathan's cards and weapons, the CotM souls...): how many "
                            "you own, the equipment slots holding them and their mastery points. The base game's "
                            "items are never touched."})
    # Custom enemies' kill counts
    per = {}
    for u, r in (numbers.get("enemy_record") or {}).items():
        if not isinstance(r, int) or not FIRST_CUSTOM_RECORD <= r < sr.RECORDS:
            continue
        k = struct.unpack_from(">I", data, sr.KILLS + 4 * r)[0]
        if k:
            per.setdefault(owner(u) or "", []).append((u, r, k))
    items = []
    for o, es in sorted(per.items(), key=lambda kv: (not kv[0], nm(kv[0]) if kv[0] else "")):
        label = nm(o) if o else "Enemies whose chapter isn't known"
        total = sum(k for *_r, k in es)
        items.append({"key": "kills:%s" % (o or "unknown"), "label": label, "empty": False,
                      "detail": "%d kill%s of %d enemy type%s" % (total, "" if total == 1 else "s", len(es),
                                                                   "" if len(es) == 1 else "s"),
                      "change": ["%s: kill counts of its own enemies back to 0 (%d kills)" % (label, total)]})
    groups.append({"id": "kills", "title": "Custom enemies' kill counts", "items": items,
                   "about": "How many of a custom chapter's own enemies you defeated (the enemy list's counts). The "
                            "base game's and official DLC's enemies are never touched."})
    # Mod save data
    items = []
    for e in stores:
        if e.get("kind") not in ("store", "debug") or (xuid and e.get("xuid", "").upper() != xuid.upper()):
            continue
        dbg = e["kind"] == "debug"
        key = "store:%s:%s%s" % (e["uuid32"], e["xuid"], ":debug" if dbg else "")
        what = "%d value%s" % (e.get("keys") or 0, "" if e.get("keys") == 1 else "s") if e.get("status") == "ok" \
            else (e.get("status") or "files")
        label = "%s%s" % (e.get("name") or e["uuid32"][:8], " (debug store)" if dbg else "")
        items.append({"key": key, "label": label, "empty": False,
                      "detail": "its save folder for this profile (%s)%s" % (what, "" if e.get("installed")
                                                                            else ", mod not installed here"),
                      "change": ["%s: its save folder for this profile is deleted (its own progress%s)" % (
                          label, " and the rows it keeps for its characters" if not dbg else "")]})
    groups.append({"id": "store", "title": "Mod save data", "items": items,
                   "about": "Game mods' own progress, kept next to the game save (hodmods\\<mod>-SAVES). A mod's "
                            "folder also holds the progress of its characters while they have no seat."})
    # Base-game progress (last, off by default)
    items = [_chapter_item("official:%d" % n, chapter_label(n), data, n, "official") for n in range(1, OFFICIAL_LAST + 1)]
    items = [it for it in items if not it["empty"]]
    for n in range(1, OFFICIAL_LAST + 1):   # (a base chapter's music on its own, here and never in the music group)
        it = _music_item(n, chapter_label(n) + " (music only)", data)
        if it:
            items.append(it)
    if openhod is not None:
        by = {g["id"]: g for g in groups}
        groups = [by["chapter"]] + (_openhod_groups(parts, _safe(name), owner) if parts else []) + [by["store"]]
    groups.append({"id": "official", "title": "Base-game chapters (your own progress)", "base_game": True,
                   "items": items, "uncleared_option": True,
                   "about": "The base game's and official DLC's chapters 1-11: high scores, best times, music. This is "
                            "your own base-game progress, not mod content: only tick it if you mean it."})
    return groups


# ------------------------------------------------------------------ the clear
def plan_clear(data, numbers, keys, groups, owner, uncleared=False, chapters=None, parts=None):
    """The new save bytes for the ticked keys -> (bytearray, rows {(owner32): {uuids}}, store keys, [change lines]).
    Only keys the groups offer are used (anything else: ClearError)."""
    offered = {it["key"]: it for g in groups for it in g["items"]}
    unknown = [k for k in keys if k not in offered]
    if unknown:
        raise ClearError("not offered for this save (the dialog is out of date: open it again): %s"
                         % ", ".join(unknown[:3]))
    out = bytearray(data)
    p = sr.Plan()
    rows, stores, lines = {}, [], []
    gone = {"items": set(), "characters": set(), "enemies": set()}   # (an OpenHoD save's: by UUID)
    unc = uncleared if isinstance(uncleared, dict) else {"chapter": bool(uncleared), "official": bool(uncleared)}
    for k in keys:
        it = offered[k]
        what, _, rest = k.partition(":")
        if what in ("chapter", "official"):
            n = int(rest)
            if chapters is not None and n in chapters and n > OFFICIAL_LAST:   # (an OpenHoD save: by the chapter's UUID)
                out = bytearray(saveconvert.chuu_reset(out, [chapters[n]], bool(unc.get(what)))[0])
            if n > sr.CHAPTERS:   # (the stock block has no place for it)
                lines += list(it["change"]) + (["chapter %s marked not cleared (%s)" % (it["label"], ", ".join(it["cleared"]))]
                                               if unc.get(what) and it.get("cleared") else [])
                continue
            for h in (0, 1):
                struct.pack_into(">i", out, sr.HIGH_SCORE + 8 * (n - 1) + 4 * h, sr.NO_SCORE)
                struct.pack_into(">i", out, sr.BEST_TIME + 8 * (n - 1) + 4 * h, sr.NO_TIME)
            out[sr.MUSIC + 12 * (n - 1):sr.MUSIC + 12 * n] = bytes(12)
            out[sr.MUSIC_SET + 3 * (n - 1):sr.MUSIC_SET + 3 * n] = bytes(3)
            ln = list(it["change"])
            if unc.get(what) and it.get("cleared"):
                out[sr.CLEARED + 2 * (n - 1):sr.CLEARED + 2 * n] = bytes(2)
                ln.append("chapter %s marked not cleared (%s)" % (it["label"], ", ".join(it["cleared"])))
            lines += ln
        elif what == "music":
            n = int(rest)
            out[sr.MUSIC + 12 * (n - 1):sr.MUSIC + 12 * n] = bytes(12)
            out[sr.MUSIC_SET + 3 * (n - 1):sr.MUSIC_SET + 3 * n] = bytes(3)
            lines += it["change"]
        elif what == "seat":
            s = int(rest)
            if s not in SEATS:
                raise ClearError("id %d is not a new character's" % s)
            charsave.write_rows(out, s, bytes(charsave.ROW_SIZE))
            lines += it["change"]
        elif what == "rows":
            o32, _, u = rest.partition(":")
            rows.setdefault(o32, set()).add(u)
            lines += it["change"]
        elif what == "char":
            gone["characters"].add(rest)
            lines += it["change"]
        elif parts is not None and what in ("items", "kills"):
            o = "" if rest == "unknown" else rest
            kind, own = ("items", _openhod_item_owner(owner)) if what == "items" else ("enemies", owner)
            gone[kind] |= {u for u in parts[kind] if (own(u) or "") == o}
            lines += it["change"]
        elif what == "items":
            o = "" if rest == "unknown" else rest
            for kind, u, idx, _c, _e in _owned_items(data, numbers):
                if (item_owner(u, kind, idx, owner) or "") == o:
                    p.clear.setdefault(kind, set()).add(idx)
            lines += it["change"]
        elif what == "kills":
            o = "" if rest == "unknown" else rest
            for u, r in (numbers.get("enemy_record") or {}).items():
                if isinstance(r, int) and FIRST_CUSTOM_RECORD <= r < sr.RECORDS and (owner(u) or "") == o:
                    p.clear.setdefault("enemy_record", set()).add(r)
            lines += it["change"]
        elif what == "store":
            stores.append(rest)
            lines += it["change"]
    if p:
        out = sr.apply(out, p)
    if any(gone.values()):
        try:
            out = bytearray(saveparts.take_out(bytes(out), **gone))
        except saveparts.PartsError as e:
            raise ClearError(str(e)) from None
    return out, rows, stores, lines


def backup_save(path, data_dir, data):
    """A copy of the save in <loader data>/save_backups (the same folder the old Clear used) -> its path."""
    folder = os.path.join(data_dir, "save_backups")
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, "savedata_%s_%s_clear.dat" % (time.strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:6]))
    sr._write_atomic(dest, bytes(data))
    return dest


def old_characters(data, name):
    """[{"seat", "detail"}] for the dialog: the progress in an OpenHoD save that nobody is named for (saveconvert.unnamed_seats)."""
    try:
        seats = saveconvert.unnamed_seats(data)
    except (saveparts.PartsError, saveconvert.ConvertError):   # (openhod_parts says why)
        return []
    pinned, out = _pinned(), []
    for s in seats:
        m = s["seconds"] // 60
        worn = [name(i) or ("%s %d" % pinned[i][1:] if i in pinned else i[:8]) for i in s["items"] if isinstance(i, str)]
        out.append({"seat": s["seat"], "detail": "played %s%s" % ("%d h %d min" % (m // 60, m % 60) if m >= 60 else _count(m, "minute"),
                                                                 "; wears %s" % _shown(worn) if worn else "")})
    return out


def give_character(save_path, xuid, data_dir, root, seat, character, host=False, write_save=None):
    """The progress at `seat` that nobody is named for becomes the character's (saveconvert.give_character). The caller has checked
    that no game runs; one backup of the save first -> {"backup"}."""
    with modstores.StoreLock(root):
        if os.path.isfile(sr.snapshot_path(data_dir, xuid, save_path)):   # (saveconvert.finish_taken_over names the seats by it at the next start)
            raise ClearError("this save isn't read in completely yet: press Start once, close the game, then try again")
        with open(save_path, "rb") as f:
            data = f.read()
        if not saveconvert.is_openhod(data):
            raise ClearError("this save is still in the older game's format: press Start once, close the game, then try again")
        try:
            new = saveconvert.give_character(data, seat, character, host)
        except (saveparts.PartsError, saveconvert.ConvertError) as e:
            raise ClearError(str(e)) from None
        backup = backup_save(save_path, data_dir, data)
        (write_save or sr._write_atomic)(save_path, new)
        return {"backup": backup}


def kept_changes(save_path, xuid, data_dir, data, keys, uncleared=False, owner=None, rows_files=()):
    """saveconvert.kept_cleared for the ticked keys of a stock save. Whose a number is says the save's own record alone. Only what the
    page names is taken: an item or enemy the save has nothing of (its mod was off at "To stock") stays, and so does a character that
    another place still has progress of, or whose seat has some that isn't ticked."""
    root = sr.content_root_of(save_path, xuid)
    try:
        nums = save_numbering(save_path, xuid, data_dir, data, {})[0]
    except sr.RemapError:
        nums = {}
    named = nums.get("chapter") or {}
    at = {n: u for u, n in named.items() if OFFICIAL_LAST < n <= sr.CHAPTERS}
    marks = bool(uncleared.get("chapter") if isinstance(uncleared, dict) else uncleared)
    per = {w: {at[int(k.split(":")[1])] for k in keys if k.startswith(w + ":") and int(k.split(":")[1]) in at} for w in ("chapter", "music")}
    ticked, items, enemies = set(keys), set(), set()
    if nums and owner:
        items = {u for kind, u, idx, _c, _e in _owned_items(data, nums) if "items:%s" % (item_owner(u, kind, idx, owner) or "unknown") in ticked}
        enemies = {u for u, r in (nums.get("enemy_record") or {}).items() if FIRST_CUSTOM_RECORD <= r < sr.RECORDS and
                   "kills:%s" % (owner(u) or "unknown") in ticked and struct.unpack_from(">I", data, sr.KILLS + 4 * r)[0]}
    seats = {u: s for u, s in (nums.get(charsave.KIND) or {}).items() if s in SEATS}
    chars = {u for u, s in seats.items() if "seat:%d" % s in ticked}
    filed = {}   # ({character without a seat: whether each of its entries goes})
    for o32, _path, entries in rows_files:
        for u in entries:
            filed.setdefault(u, []).append("rows:%s:%s" % (o32, u) in ticked or "store:%s:%s" % (o32, xuid.upper()) in ticked)
    chars |= {u for u, gone in filed.items() if nums and all(gone) and u not in seats}
    return saveconvert.kept_cleared(root, xuid, dict.fromkeys(per["chapter"], marks), per["music"], items, chars, enemies) if root else None


def clear(save_path, xuid, data_dir, root, keys, numbers, groups, owner, uncleared=False, rows_files=(),
          write_save=None, chapters=None, parts=None):
    """Clear the ticked keys of one save. The caller has checked that no game runs; this holds store.lock (the game's
    proxy holds it from boot; numbers.json, the rows files and the stores are next to the save) for the whole change.
    One backup of the save and one zip of the mod files it changes or deletes, before anything is written.
    -> {"backup", "mods_backup", "lines"}."""
    if not keys:
        raise ClearError("tick what to clear")
    with modstores.StoreLock(root):
        try:
            if pending_change(save_path, xuid, data_dir):
                raise ClearError("this save's number update was interrupted: press Start once (it finishes it), then "
                                 "clear")
        except sr.RemapError as e:
            raise ClearError(str(e)) from None
        with open(save_path, "rb") as f:
            data = f.read()
        if (len(data) != sr.SAVE_SIZE) != (chapters is not None):
            raise ClearError("the save changed meanwhile (%d bytes): open the dialog again" % len(data))
        if parts is not None and openhod_parts(data)[0] != parts:
            raise ClearError("the save changed meanwhile: open the dialog again")
        new, rows, store_keys, lines = plan_clear(data, numbers, keys, groups, owner, uncleared, chapters, parts)
        # the mod files: rows files to rewrite, store folders to delete
        if chapters is not None:   # (a cleared character's older progress from the old game is there still, and "To stock" and back
            # would bring it in again)
            for k in (k[5:] for k in keys if k.startswith("char:")):
                for o32, _path, entries in rows_files:
                    if k in entries:
                        rows.setdefault(o32, set()).add(k)
        files = {o32: (path, entries) for o32, path, entries in rows_files}
        dirs = []
        for k in store_keys:
            u32, x, *dbg = k.split(":")
            d = modstores.store_dir(root, u32, x, debug=bool(dbg))
            if os.path.isdir(d) and not modstores._is_reparse(d):
                dirs.append(d)
        rewrite = []
        for o32, us in rows.items():
            path, entries = files[o32]
            if any(os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(os.path.abspath(d)) + os.sep)
                   for d in dirs):
                continue   # (its folder goes whole)
            rewrite.append((path, {u: e for u, e in entries.items() if u not in us}))
        relist = charsave.relisted(save_path, xuid, data, new, {u for us in rows.values() for u in us},
                                   {str(uuid.UUID(k.split(":")[0])) for k in store_keys if not k.endswith(":debug")}) if chapters is None else None
        backup = backup_save(save_path, data_dir, data) if bytes(new) != data else ""
        aside = kept_changes(save_path, xuid, data_dir, data, keys, uncleared, owner, rows_files) if chapters is None else None
        # (the game's list of characters too: it may have the newest progress of one without a seat, and it goes with the save before)
        listing = [charsave.characters_path(save_path, xuid)] if relist else []
        mods_backup = modstores._backup(root, "clear-options", [p for p, _e in rewrite] + dirs + listing + ([aside[0]] if aside else []))
        if bytes(new) != data:
            (write_save or sr._write_atomic)(save_path, bytes(new))
        try:
            if aside:
                saveconvert.write_kept(aside[0], aside[2])
            if relist:
                relist()
        except OSError:   # (without the list two characters could get each other's progress)
            if bytes(new) != data:
                (write_save or sr._write_atomic)(save_path, data)
            if aside:
                saveconvert.write_kept(*aside[:2])
            raise
        for path, left in rewrite:
            if left:
                charsave.write_file(path, left)
            else:
                saveio.remove(path)
                try:   # (its profile folder, when the rows were all it held)
                    os.rmdir(os.path.dirname(path))
                except OSError:
                    pass
        for d in dirs:
            saveio.rmtree(d)
        return {"backup": backup, "mods_backup": mods_backup, "lines": lines}


def rows_files(root, xuid):
    """[(uuid32 or "_characters", path, {char uuid: entry})] of this profile's character_rows.bin files (read only).
    A damaged one is left out and named in the second value: ([...], [problem])."""
    out, bad = [], []
    b = modstores.base(root)
    if not os.path.isdir(b) or modstores._is_reparse(b):
        return out, bad
    cands = []
    for n in sorted(os.listdir(b)):
        m = modstores.SAVES_RE.match(n)
        if m:
            cands.append((m.group(1), os.path.join(b, n, xuid.upper(), charsave.ROWS_FILE)))
    cands.append((charsave.FALLBACK, os.path.join(b, charsave.FALLBACK, xuid.upper(), charsave.ROWS_FILE)))
    for o32, p in cands:
        if not os.path.isfile(p):
            continue
        try:
            entries = charsave.load_file(p)
        except charsave.CharSaveError as e:
            bad.append(str(e))
            continue
        if entries:
            out.append((o32, p, entries))
    return out, bad
