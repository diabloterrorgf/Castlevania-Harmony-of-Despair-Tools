"""Part of `hodtools modernize` (modernize.py): the items of a format 1 mod, wherever they come from, as format 2 items, and
its chests and enemy drops.

Items come from "item_slots", from the weapon table of a character made on a host, and from rows a mod appends to one of
the game's own tables. Each goes through _item(): the bytes format 1 writes are laid over the row it copies and said again by
format 2's names (hodmod2.VALUES), or by their offset. prove() then builds both rows with the Mod Loader's own code, when the
game's files are here, and asks about every byte that differs."""
import dataclasses
import re
import struct

from . import gamenames, hodmod2, identity, itemslots, mod2check, recipes, resrecipes, sharedloot, stage
from .modernize import js, plain_text, slug, unique

KINDS = itemslots.KINDS
SHEET = hodmod2.ICON_SHEET
NAMES_HINT = "(hodtools names <text> finds a game: name)"


@dataclasses.dataclass
class Made:
    """One item of the new mod. out: its format 2 entry; index: the one it had when the mod was made; where: its place in the
    format 1 manifest; row: () -> its format 1 record (None: not to be had without the game)."""
    id: str
    uuid: str
    kind: str
    index: int
    where: tuple
    out: dict
    base: bytes = None       # (the row it copies, in the table-row layout; None: not known)
    row: object = None
    art_said: bool = False   # (a question about its art is open: prove() doesn't ask again)
    facts: dict = dataclasses.field(default_factory=dict)


# ------------------------------------------------------------------ ids
def name_items(job):
    """The format 2 id of each item_slots item: the name scripts find it by, when there is exactly one good one."""
    names = {}
    for n, v in ((job.parsed["behaviour"] or {}).get("items") or {}).items():
        if itemslots.is_ref(v):
            names.setdefault(identity.parse(v["item"]) if identity.is_uuid(v["item"]) else v["item"], []).append(n)
    items = job.parsed["item_slots"] or []
    used = job.used_ids["items"]
    want = {}
    from .modernize import legal_id
    for it in items:
        mine = names.get(it["uuid"], [])
        want[it["uuid"]] = mine[0] if len(mine) == 1 and legal_id(mine[0]) else it["id"]
    for it in items:   # (two items may not want one name)
        n = want[it["uuid"]]
        if list(want.values()).count(n) > 1 or not legal_id(n):
            n = it["id"] if legal_id(it["id"]) else slug(it["id"], "item")
        job.item_ids[it["uuid"]] = unique(n, used)
        if job.item_ids[it["uuid"]] != it["id"]:
            job.note("The item %s is called \"%s\" now, the name your scripts know it by." % (it["id"], job.item_ids[it["uuid"]]))


def _source(it):
    """(kind, index) of the game's row an item is copied from."""
    kind = KINDS[it["kind"]]
    m = re.match(r"dlc:(\d\d)/", it["from"])
    first = mod2check.ITEM_DLC.get(kind.name, {}).get(int(m.group(1)), (None, None)) if m else (0, kind.official - 1)
    i = None if first[0] is None else first[0] + it["row"]
    return (kind.name, i) if i is not None and i <= first[1] else None


def _game_name(kind, index):
    return next((g.ref for g in gamenames.names()[kind].values() if g.number == KINDS[kind].base + index), None)


# ------------------------------------------------------------------ the items of "item_slots"
def convert_items(job):
    top = job.raw.get("item_slots")
    if top is None:
        return
    for i, it in enumerate(job.parsed["item_slots"]):   # (first: one item's reference may name any other)
        job.items.append(Made(job.item_ids[it["uuid"]], it["uuid"], it["kind"], it["tested_index"], ("item_slots", i), {}))
    for m, it, raw in zip(list(job.items), job.parsed["item_slots"], top):
        w = m.where
        job.mark("converted", w + ("id",), w + ("uuid",), w + ("kind",), w + ("text",))
        job.left_out("The items' numbers, checksums and checks (tested_index, max_index, package, from_sha256, check): the Mod Loader picks "
                     "the numbers at each start.", *[w + (k,) for k in ("tested_index", "max_index", "package", "from_sha256", "check")
                                                     if k in raw])
        src = None
        if not it["blank"]:
            src = _source(it)
            if src is None or _game_name(*src) is None:
                job.decide([w], "The item %s is copied from row %d of %s, which is none of the game's items this tool knows." % (
                    m.id, it["row"], it["from"]), "Write \"copy_of\" with the game's item it should start from %s." % NAMES_HINT)
                job.items.remove(m)
                continue
        m.row = lambda it=it: itemslots.item_row(job.game.read, it, by_equips=True) if job.game else None
        _item(job, m, src, it["check"], it["fill"], it["set"], raw.get("set", []), w)
        _text(job, m, it["text"], w + ("text",))
        for k in ("slot", "motion", "menu_category", "glyph", "shop"):
            if k in raw:
                m.out[k] = raw[k]
                job.mark("converted", w + (k,))
        for n, ref in enumerate(raw.get("characters") or []):
            u = identity.parse(ref["character"]) if identity.is_uuid(ref["character"]) else None
            g = gamenames.by_uuid(u) if u else None
            if u in job.char_ids or g:
                job.use(job.char_ids.get(u) or g.ref, m.id)
                job.mark("converted", w + ("characters", n))
            else:
                job.decide([w + ("characters", n)], "The item %s is for a character of another mod, and format 2 only says what the mod's "
                           "own characters and the game's may use." % m.id,
                           "Leave it out, and have that mod list the item in its character's \"equips\": {\"items\": [{\"uuid\": \"%s\"}]}" % m.uuid)
        if "characters" in raw and not raw["characters"]:
            job.mark("left", w + ("characters",))
        for k in ("from", "row", "blank", "fill", "set"):
            if k in raw and w + (k,) not in job.said and not any(p[:len(w) + 1] == w + (k,) for p in job.said):
                job.mark("converted", w + (k,))
    if job.items:
        job.converted("%d item%s, with the UUIDs saves know them by." % (len(job.items), "s" * (len(job.items) != 1)), )


def _text(job, m, text, path):
    """text: {lang: [name, description]}."""
    games, named = [], {}
    for k, key in enumerate(("name", "description")):
        own = [v[k] for v in text.values()]
        if any(isinstance(x, dict) for x in own):
            at = {tuple(x["game"]) if isinstance(x, dict) else None for x in own}
            name = gamenames.text_name(*next(iter(at))) if len(at) == 1 and None not in at else None
            if name:   # (one text of the game in every language)
                named[key] = "%stext/%s" % (gamenames.PREFIX, name)
            else:
                games.append(key)
    if games:
        job.decide([path], "The %s of %s %s the game's own text, and format 2 has no words for that." % (
            " and the ".join(games), m.id, "are" if len(games) > 1 else "is"), "Write your own: %s (or one per language: {\"en\": \"...\", \"ja\": \"...\"})" %
            ", ".join("\"%s\": \"...\"" % key for key in games))
    for k, key in enumerate(("name", "description")):
        langs = {lang: v[k] for lang, v in text.items()}
        if key in named:
            m.out[key] = named[key]
        elif key in games:
            m.out[key] = m.id if key == "name" else ""
        elif key == "name" and not langs["en"]:
            job.decide([path], "The item %s has no English name." % m.id, "Write \"name\": \"...\"")
            m.out[key] = m.id
        else:
            m.out[key] = plain_text({k2: v or langs["en"] for k2, v in langs.items()} if key == "name" else langs)


# ------------------------------------------------------------------ one row
def _item(job, m, src, checks, fills, sets, raw_sets, where):
    """The row of an item: m.out gets copy_of or blank, set and icon; what format 2 can't say becomes a question. With the
    game's files the bytes come from format 1's own row (m.row), else from what the mod writes."""
    kind = KINDS[m.kind]
    size = kind.size + 4
    m.out.update(id=m.id, uuid=m.uuid, kind=m.kind)
    if src is None:
        base = bytes(size)
    else:
        base = bytes(job.game.row(*src)) if job.game and job.game.has(*src) else None
    known = list(base) if base is not None else [None] * size
    if base is None:   # (what the format 1 mod checked is what the row has)
        for off, t, v in checks:
            known[off:off + recipes.TYPES[t][1]] = v.to_bytes(recipes.TYPES[t][1], "big")
    put = [None] * size
    for off, n, b in fills:
        put[off:off + n] = [b] * n
    for off, t, v in sets:
        put[off:off + recipes.TYPES[t][1]] = v.to_bytes(recipes.TYPES[t][1], "big")
    mine = hodmod2._reserved(m.kind)
    loaders = {o for a, b, _w in mine for o in range(a, b)}
    record = None
    if base is not None and m.row:
        try:
            record = m.row()
        except (ValueError, struct.error) as e:
            m.facts["asked"] = True
            job.decide([where], "The row of %s can't be made from your game's files: %s." % (m.id, e),
                       "Check that the item copies the one you mean, and set its values again.")
    if record is not None:   # (a table's last row has another end than the row it copies, which no "set" shows)
        for o in range(4, size):
            if o not in loaders and record[o - 4] != base[o]:
                for x in {o, o ^ 1} - loaders:   # (a row's values are 2 bytes at least)
                    put[x] = record[x - 4]
    if src is not None and all(put[o] is not None or o in loaders for o in range(4, size)):
        src, known = None, [0] * size   # (every byte of the copy is written over: it is a blank row)
    if src is None:
        m.out["blank"] = True
    else:
        m.out["copy_of"] = _game_name(*src)
    m.base = None if src is None else base
    final = [k if p is None else p for k, p in zip(known, put)]
    if record is not None:
        final[4:] = record

    def u16(row, off):
        return None if row[off] is None or row[off + 1] is None else row[off] << 8 | row[off + 1]

    def u32(row, off):
        return None if None in row[off:off + 4] else int.from_bytes(bytes(row[off:off + 4]), "big")
    out, taken = {}, set(loaders)
    named = hodmod2.VALUES[m.kind]
    for name, (off, t) in named.items():
        taken |= {off, off + 1}
        if put[off] is None and put[off + 1] is None:
            continue
        v, old = u16(final, off), u16(known, off)
        if v is None:
            m.facts["asked"] = True
            job.decide([where], "The item %s sets only half of its %s, and the other half is in the game's own row." % (m.id, name),
                       "Write the whole value: \"set\": {\"%s\": <number>}" % name)
        elif v != old:
            _named(job, m, name, t, v, old, out, where)
    for name in ("attack", "power"):   # (alone it would set the value at full mastery too)
        top = name + "_max"
        if name in out and top in named and top not in out:
            v = u16(final, named[top][0])
            if v is None:
                m.facts["asked"] = True
                job.decide([where], "The item %s sets its %s but not its %s, which stays that of %s. Format 2 sets both when only one is "
                           "written." % (m.id, name, top, m.out["copy_of"]),
                           "Write both: \"set\": {\"%s\": %s, \"%s\": <number>}. (With the game's files here this tool fills it in.)" % (
                               name, js(out[name]), top))
            else:
                out[top] = v - 0x10000 if v > 0x7FFF else v
    new = {o for o in range(4, size) if put[o] is not None and put[o] != known[o]}
    rest = [o for o in range(4, size) if put[o] is not None and o not in taken and (o in new or o ^ 1 in new)]
    while rest:
        o = rest[0]
        t = next((t for off, t, _v in sets if off == o and all(x in rest for x in range(o, o + recipes.TYPES[t][1]))), None) or next(
            t for t in ("u32", "u16", "u8") if all(x in rest for x in range(o, o + recipes.TYPES[t][1])))
        n = recipes.TYPES[t][1]
        out["+0x%X" % o] = [t, int.from_bytes(bytes(put[o:o + n]), "big")]
        rest = rest[n:]
    if out:
        m.out["set"] = out
    _reserved(job, m, src, put, known, final, u16, u32, sets, raw_sets, where)


def _named(job, m, name, t, v, old, out, where):
    if t == "element":
        more = v & ~hodmod2._ELEMENT_MASK
        if more != (0 if old is None else old & ~hodmod2._ELEMENT_MASK):
            m.facts["asked"] = True
            job.decide([where], "The item %s sets element bits format 2 has no name for (0x%X)." % (m.id, more),
                       "Write the elements it should have: \"set\": {\"element\": [\"fire\"]} (%s)." % ", ".join(hodmod2.ELEMENTS))
        names = [n for n, b in hodmod2.ELEMENTS.items() if v & b]
        out[name] = names[0] if len(names) == 1 else names
    elif t == "rarity":
        if 1 <= v <= 5:
            out[name] = v
        else:
            m.facts["asked"] = True
            job.decide([where], "The item %s has the rarity %d, and format 2 takes 1 to 5." % (m.id, v),
                       "Write \"set\": {\"rarity\": 1} (or 2 to 5), or leave it as it is now.")
    else:
        out[name] = v - 0x10000 if t == hodmod2._S16 and v > 0x7FFF else v


def _reserved(job, m, src, put, known, final, u16, u32, sets, raw_sets, where):
    """The bytes only the Mod Loader writes: icon, users, chest pool, shop, a weapon's art."""
    kind = KINDS[m.kind]
    # ---- the icon
    off = hodmod2.ICON_AT[m.kind]
    if put[off] is not None or put[off + 1] is not None:
        v = u16(final, off)
        ref = next((r[2]["icon"] for s, r in zip(sets, raw_sets) if s[0] == off and isinstance(r, (list, tuple)) and isinstance(r[2], dict) and
                    "icon" in r[2]), None)
        sheet = job.parsed["icons"][ref]["sheet"] if ref else SHEET.get(m.kind)
        if (sheet, v) in job.drawings or v != u16(known, off):
            m.facts["icon"] = (sheet, v)
    # ---- who may use it
    if kind.mask is not None:
        mask = u32(final, kind.mask)
        if mask is None:
            job.group("mask", where, "Who may use %s is in the game's own rows they are copied from, and the game's files aren't here to "
                      "read it.", "List each item in \"characters\" for every character that may use it: {\"id\": \"game:character/simon\", "
                      "\"equips\": {\"items\": [\"%s\"]}}. (Where the game is installed this tool fills it in.)" % m.id, what=m.id)
        else:
            for bit in range(32):
                if mask >> bit & 1:
                    who = job.character_name(bit + 1)
                    if who:
                        job.use(who, m.id)
                    else:
                        job.group(("seat", bit), where, "Character number %d may use %%s, and that is neither a character of the game nor one "
                                  "of this mod's." % (bit + 1), "Leave it out, or list the items in \"equips\" of the character you mean.",
                                  what=m.id)
    # ---- the chests of the game it turns up in by itself
    if m.kind in hodmod2.POOL_AT:   # (an s16 pool number, then a flag: in pool N when the flag isn't 0. Pool 0 is a pool too)
        pool, flag = (u16(final, hodmod2.POOL_AT[m.kind] + n) for n in (0, 2))
        if flag != 0 and (pool is None or pool < 0x8000):
            like = _same_chests(job, m, src, pool, flag)
            if like:
                m.out["chests_like"] = like
                job.converted("The chests of the game an item turns up in by chance: those of an item of the game (\"chests_like\").")
            else:
                _pool(job, m, where, sure=None not in (pool, flag))
    # ---- the shop
    if m.kind in itemslots.SHOP:
        _cls, price = itemslots.SHOP[m.kind]
        if put[price] is not None and u32(final, price) != u32(known, price):
            if "shop" not in at_raw(job, where):
                m.out["shop"] = {"price": u32(final, price), "unlock": "never"}
                job.converted("The price of an item that is not on sale, which counts when a player sells it (\"unlock\": \"never\").")
    # ---- a weapon's art
    if m.kind == "weapon" and any(put[o] is not None for o in range(0x54, 0x94)):
        ids = [b for b in final[0x54:0x94] if b not in (None, 0xFF)]
        if ids and [final[o] for o in range(0x54, 0x94)] != known[0x54:0x94]:
            m.facts["sprites"] = sorted({b for b in put[0x54:0x94] if b not in (None, 0xFF, 0)})
        elif not ids:
            m.facts["no_art"] = True


def at_raw(job, where):
    v = job.raw
    for k in where:
        v = v[k]
    return v if isinstance(v, dict) else {}


def _same_chests(job, m, src, pool, flag):
    """The game's item (its game: name) that is in the same chest group: the one the item copies, else the first of the game's
    own tables, a DLC's last. None: none, or the game isn't here."""
    if not job.game or None in (pool, flag):
        return None
    found = []
    for kind, at in hodmod2.POOL_AT.items():
        for i in sorted(job.game.rows.get(kind, {})):
            if struct.unpack_from(">HH", job.game.row(kind, i), at) == (pool, flag) and _game_name(kind, i):
                name, base = _game_name(kind, i), i < itemslots.BASE_COUNT.get(kind, 0)
                found.append((name != m.out.get("copy_of"), not base, kind != m.kind, len(found), name))
    return min(found)[4] if found else None


def _pool(job, m, where, sure):
    job.group("pool" if sure else "pool?", where, (
        "The rows of %s are in a chest group of the game, so in format 1 they can turn up in the game's own chests by chance. "
        if sure else "The rows of %s may be in a chest group of the game, which can only be seen in the game's files: in format 1 they can then "
        "turn up in the game's own chests by chance. ") + "A format 2 item never does.",
              ["Leave it, if that was not meant.", "Or name the chests: \"loot\": {\"chests\": [{\"stage\": \"game:stage/00-01\", \"chest\": "
               "\"boss\", \"item\": \"%s\", \"chance\": 3}]} (hodtools list-chests shows them)." % m.id], what=m.id)


# ------------------------------------------------------------------ icons
def gather_drawings(job):
    """job.drawings {(sheet, cell): {"png": the mod's file} or {"rom": kind}, "path"}: every icon the mod draws itself."""
    job.drawings = {}
    for i, o in enumerate(job.parsed["overlays"]):
        b = o["build"] or {}
        kind, p = b.get("kind"), b.get("params") or {}
        path = ("overlays", i)
        if kind == "item-icon-art":
            for f, c in zip(resrecipes.ITEM_DRAWINGS, resrecipes.ITEM_CELLS):
                if f in p["files"]:
                    job.drawings[(p["sheet"], p[c])] = {"png": p["files"][f], "path": path, "if": o["if"]}
        elif kind == "rom-icon" or kind in resrecipes.CANNED_ICON:
            p = resrecipes.canned(kind) if kind in resrecipes.CANNED_ICON else p
            for ic in p["icons"]:
                job.drawings[(p["sheet"], ic["cell"])] = {"rom": kind, "path": path, "if": o["if"], "params": {
                    "rom": p["rom"], "icons": [{k: v for k, v in ic.items() if k not in ("cell", "id")}]}}


def _list(items):
    return ", ".join(m.id for m in items[:12]) + (" and %d more" % (len(items) - 12) if len(items) > 12 else "")


def finish_icons(job):
    need = {}
    for m in job.items:
        if "icon" in m.facts:
            need.setdefault(m.facts["icon"], []).append(m)
    used, made = {}, {}
    for (sheet, cell), items in need.items():   # (one question for all icons one recipe draws)
        d = job.drawings.get((sheet, cell))
        if d and "rom" in d:
            from .modernize_chars import add_art   # (it imports this module)
            try:
                icon = {"art": add_art(job, "rom-icon", d["params"], "icon-" + items[0].id)}
            except ValueError as e:
                d["why"] = str(e)
                made.setdefault(d["path"], []).extend(items)
                continue
            used.setdefault(d["path"], []).append(True)
            for m in items:
                m.out["icon"] = icon
    for path, items in made.items():
        used[path] = [False]
        why = next(d["why"] for d in job.drawings.values() if d["path"] == path and "why" in d)
        job.decide([path] + [m.where for m in items], "The icon%s of %s %s made from the files of another game, and that recipe can't be converted "
                   "(%s)." % ("s" * (len(items) > 1), _list(items), "are" if len(items) > 1 else "is", why),
                   ["Draw a picture of your own, 16x16 pixels, and write \"icon\": \"files/icons/<name>.png\" in the item.",
                    "Or show the icon of one of the game's items: \"icon\": \"game:%s/<name>\" %s." % (items[0].kind, NAMES_HINT),
                    "Or leave \"icon\" out: a copied item then shows the icon of the item it copies, a blank one the first icon of the game's "
                    "sheet."], cant=True, was=at_raw(job, path))
    for (sheet, cell), items in need.items():
        names, d = _list(items), job.drawings.get((sheet, cell))
        if d:
            used.setdefault(d["path"], []).append(True)
            for m in items if "png" in d else ():
                m.out["icon"] = d["png"]
            continue
        like = _icon_like(job, sheet, cell)
        if like:
            for m in items:
                m.out["icon"] = like
            job.converted("Icons that are one of the game's own now name an item of the game that shows it.")
            continue
        job.decide([m.where for m in items], "The icon of %s is picture number %s of the game's %s sheet, and this tool can't tell which of "
                   "the game's items shows it%s." % (names, cell, sheet, "" if job.game else " without the game's files"),
                   ["Name an item of the game with that icon: \"icon\": \"game:%s/<name>\" %s." % (items[0].kind, NAMES_HINT),
                    "Or use your own 16x16 picture: \"icon\": \"files/icons/<name>.png\""], was={"icon": cell, "sheet": sheet})
    for key, d in job.drawings.items():
        if key not in need and d["path"] not in used:
            job.decide([d["path"]], "The mod draws an icon (picture %d of the game's %s sheet), and none of its items shows it." % (key[1], key[0]),
                       ["Leave it out, if nothing uses it." ] + (["Or give it to the item it belongs to: \"icon\": \"%s\"" % d["png"]]
                                                                 if "png" in d else []))
            used[d["path"]] = [False]
    for path, how in used.items():
        if path not in job.said:
            job.converted("The icons the mod draws itself, as the pictures of its items.", path)


def _icon_like(job, sheet, cell):
    free = next((n for n, at in gamenames.ICONS.items() if at == (sheet, cell)), None)
    if free:   # (a picture none of the game's items shows)
        return "%s%s/%s" % (gamenames.PREFIX, gamenames.ICON_KIND, free)
    if not job.game or sheet is None:
        return None
    for kind, s in SHEET.items():
        if s == sheet:
            for i in sorted(job.game.rows[kind]):
                if struct.unpack_from(">H", job.game.row(kind, i), hodmod2.ICON_AT[kind])[0] == cell and _game_name(kind, i):
                    return _game_name(kind, i)
    return None


# ------------------------------------------------------------------ the weapon table of a character on a host
def host_weapons(job, path, params, texts, who):
    """The items of a "table-row" from a host: its starting weapon and its utility rows. texts(group, k) -> {lang: text} or
    None. who: the character's format 2 id, char_uuid its UUID in job.char_ids."""
    from . import behaviourmod
    uuid = next(u for u, n in job.char_ids.items() if n == who)
    t = behaviourmod.host_template(params["host"])
    weapon = behaviourmod.charhost_template().equipment(t)["weapon"]
    index = weapon["index"]
    made = []
    for k in range(params.get("utility", 0) + 1):
        name, desc = texts(0, k), texts(1, k)
        nid = unique(slug((name or {}).get("en", ""), "weapon" if k == 0 else "extra"), job.used_ids["items"])
        u = identity.host_item(uuid, k)
        job.item_ids[u] = nid
        m = Made(nid, u, "weapon", params["first"] + k, path, {"id": nid, "uuid": u, "kind": "weapon",
                                                               "copy_of": _game_name("weapon", index)})
        if name is None:
            job.decide([path], "The name of %s's weapon %d isn't in the texts of its package." % (who, k + 1), "Write \"name\": \"...\" in the "
                       "item \"%s\"." % nid)
        m.out["name"] = plain_text(name) if name else nid
        m.out["description"] = plain_text(desc) if desc else ""
        m.row = lambda k=k: _host_row(job, params, k)
        # (recipes.HOST_UTILITY_FILL: no attack, no stats, no art; and a table ends with 4 zero bytes)
        fills = [f for f in recipes.HOST_UTILITY_FILL if f[0] != 0x54] if k else []
        # (who may use it: the character alone, below)
        _item(job, m, ("weapon", index), [], fills + ([[0x98, 2, 0]] if k == params.get("utility", 0) else []), [[KINDS["weapon"].mask, "u32", 0]], [],
              path)
        if k:
            _no_art(job, m, path)
        rec = m.row()
        if rec and struct.unpack_from(">H", rec, itemslots.SHOP["weapon"][0] - 4)[0]:
            job.group("host-shop", path, "The rows of %s keep the shop entry of the game's weapon they are copied from, so in format 1 the shop "
                      "sells them. A format 2 item is on sale only when it says so.",
                      ["Leave it, if it should not be sold.", "Or write \"shop\": {\"price\": <gold>} in the item."], what=nid)
        job.use(who, nid)
        job.items.append(m)
        made.append(m)
    job.converted("The starting weapon of %s, and the rows beside it, as items of their own. They keep the UUIDs OpenHoD's saves know them by."
                  % who, path)
    return made


def _host_row(job, params, k):
    if not job.game:
        return None
    b = recipes.run("table-row", params, job.game.read, pkg=1)
    n = KINDS["weapon"].size
    return b[20 + k * n:20 + (k + 1) * n]


def no_art_weapon(job):
    """A weapon of the game that none of its 11 characters has art for, or None (also without the game's files)."""
    for i in sorted(job.game.rows["weapon"]) if job.game else ():
        if _game_name("weapon", i) and job.game.row("weapon", i)[0x54:0x80] == b"\xff" * 0x2C:
            return _game_name("weapon", i)
    return None


def _no_art(job, m, path):
    """An item that draws nothing in the hand: the art of a weapon of the game that has none."""
    empty = no_art_weapon(job)
    if empty:
        m.out["art"] = empty
        job.converted("Items that draw nothing in the hand use the art of %s, a weapon of the game without any." % empty)
        return
    m.art_said = True
    job.decide([path], "The item %s draws nothing in the character's hand in format 1. A copy of %s would show that weapon." % (
        m.id, m.out.get("copy_of", "a game weapon")), "Use the art of a game weapon that has none: \"art\": \"game:weapon/<name>\". (With the game's "
        "files here this tool finds one.)")


# ------------------------------------------------------------------ rows added to the game's own tables, and bits set in them
def _added_texts(job):
    """({(group, index): {lang: text}}, {(group, index): [paths]}) of the mod's "text-add" overlays on the base text."""
    out, paths = {}, {}
    for i, o in enumerate(job.parsed["overlays"]):
        b = o["build"] or {}
        m = re.fullmatch(r"data/text/textres_([a-z]{2})\.txrc", o["target"])
        if b.get("kind") != "text-add" or not m:
            continue
        for n, (g, k, s) in enumerate(b["params"]["strings"]):
            out.setdefault((g, k), {})[m.group(1)] = s
            paths.setdefault((g, k), []).append(("overlays", i, "build", "params", "strings", n))
    return out, paths


def convert_tables(job):
    texts, text_paths = _added_texts(job)
    used = set()
    users, unread = {}, []
    for i, o in enumerate(job.parsed["overlays"]):
        b, path = o["build"] or {}, ("overlays", i)
        p = b.get("params")
        if b.get("kind") == "table-row" and p.get("mode") == "append":
            used |= _appended(job, o, p, path, texts)
        elif b.get("kind") == "table-bits":
            _bits(job, o, p, path, users, unread)
        elif b.get("kind") == "def-field":
            _def_field(job, p, o, path)
    for i, o in enumerate(job.parsed["overlays"]):
        if (o["build"] or {}).get("kind") == "text-add":
            if ("overlays", i) in job.said:
                continue
            keys = [(g, k) for g, k, _s in o["build"]["params"]["strings"]]
            if set(keys) <= used and re.fullmatch(r"data/text/textres_[a-z]{2}\.txrc", o["target"]):
                job.mark("converted", ("overlays", i))
            else:
                job.group("text-add", ("overlays", i), "The mod adds texts to the game's text files (%s) that none of its items uses.",
                          "Give each text a name, \"text_keys\": {\"my-text\": {\"en\": \"...\", \"ja\": \"...\"}}, and use it in a script as "
                          "hod.text(\"my-text\").", what=o["id"])
    _game_items(job, users, unread)


def _appended(job, o, p, path, texts):
    """A row the mod adds to one of the game's own tables, as an item. -> the texts it uses."""
    kind = itemslots._source_kind(o["target"])
    if kind is None:
        job.decide([path], "The mod adds rows to %s, which is no item table of the game." % o["target"],
                   "Format 2 has no words for it: leave it out, or keep the format 1 mod.", cant=True)
        return set()
    used = set()
    for k, r in enumerate(p.get("rows") or [p]):
        index = p["first"] + k
        at = {off: v & 0xFFFFFF for off, t, v in r["set"] if t == "u32" and off in kind.text}
        text = {}
        for part, (off, g) in enumerate(zip(kind.text, kind.groups)):
            got = texts.get((g, at.get(off)))
            if got:
                used.add((g, at[off]))
                for lang in itemslots.LANGS:
                    text.setdefault(lang, [None, None])[part] = got.get(lang, got.get("en"))
        pinned = itemslots.PINS.get(kind.name, {}).get(index) == job.parsed["uuid"]
        uuid = itemslots.pin_uuid(job.parsed["uuid"], kind.name, index)
        en = text.get("en", [None, None])
        nid = unique(slug(en[0] if isinstance(en[0], str) else "", kind.name), job.used_ids["items"])
        job.item_ids[uuid] = nid
        m = Made(nid, uuid, kind.name, index, path, {})
        src = None if r.get("blank") else (kind.name, r["row"])
        if src and _game_name(*src) is None:
            job.decide([path], "The row the mod adds to %s is a copy of row %d, which is none of the game's items." % (o["target"], r["row"]),
                       "Write the item yourself, with the \"copy_of\" you mean %s." % NAMES_HINT)
            continue
        job.items.append(m)
        m.row = lambda r=r, p=p: _appended_row(job, o["target"], p, r)
        hide = {(off, off + 4) for off in kind.text}
        _item(job, m, src, r["check"], r["fill"], [s for s in r["set"] if (s[0], s[0] + 4) not in hide], [], path)
        if en[0] is None:
            job.decide([path], "The name of the %s the mod adds to %s isn't among the mod's own texts." % (kind.name, o["target"]),
                       "Write \"name\": \"...\" in the item \"%s\"." % nid)
            m.out.update(name=nid, description="")
        else:
            _text(job, m, {lang: [v[0], v[1] or ""] for lang, v in text.items()}, path)
        if pinned:
            job.converted("The %s %s, which the mod added to the game's own table, as an item. It keeps the UUID saves know it by." % (
                kind.name, nid), path)
        else:
            job.converted("The %s %s, which the mod added to the game's own table, as an item." % (kind.name, nid), path)
            job.note("%s had no UUID in format 1, so a save made with the old mod doesn't know it by one: players may have to get it again. Its new "
                     "UUID always comes out the same from this tool." % nid)
    return used


def _appended_row(job, target, p, r):
    """The record of a row the mod appends. Its last word is the copied row's: in the table that word counts the rows (the next row's
    number), which is the Mod Loader's to write."""
    if not job.game:
        return None
    src = job.game.read(target)
    k = (p.get("rows") or [p]).index(r)
    row = recipes._table_rows(src, target, p, 0)[k]
    end = 16 + ((r["row"] if not r.get("blank") else 0) + 1) * p["size"]
    return row[4:] + (b"\0" * 4 if r.get("blank") else src[end:end + 4])


def _bits(job, o, p, path, users, unread):
    """A table-bits overlay: the rows of one of the game's tables that a character may use from now on."""
    kind = itemslots._source_kind(o["target"])
    raw = job.raw["overlays"][path[1]]["build"]["params"]["set"]
    who = None
    if isinstance(raw, dict) and "character" in raw:
        who = job.char_ids.get(identity.parse(raw["character"])) if identity.is_uuid(raw["character"]) else None
    elif bin(p["set"]).count("1") == 1:
        who = job.character_name(p["set"].bit_length())
    if kind is None or p["offset"] != kind.mask or p["type"] != "u32" or who is None or "copy" in p and kind.name != "weapon":
        job.decide([path], "The mod sets a bit in rows of %s, and this tool can't tell what it means." % o["target"],
                   "If it lets a character use the game's items, list them: \"equips\": {\"items\": [\"game:armor/<name>\"]}. Otherwise leave it out.")
        return
    own = next((c for c in job.parsed["characters"] or [] if job.char_ids[c["uuid"]] == who), None)
    if own and own.get("equips") is not None:
        job.left_out("Bits set in the game's item tables for %s: its \"equips\" says what it may use." % who, path)
        return
    b = job.game.read(o["target"]) if job.game else None
    if b is None:
        unread.append((who, kind.name, p["test"], path))
        return
    first = struct.unpack_from(">I", b, 12)[0]
    count = struct.unpack_from(">I", b, 8)[0]
    skip = set(p.get("skip") or ())
    rows = [k for k in range(count) if k not in skip and struct.unpack_from(">I", b, 16 + k * kind.size + kind.mask)[0] & p["test"]]
    if "expect_rows" in p and len(rows) != p["expect_rows"]:
        job.decide([path], "The mod expects %d rows of %s here, and this game has %d: it was made for another version of the file." % (
            p["expect_rows"], o["target"], len(rows)), "List the items yourself in \"equips\" of %s." % who)
        return
    users.setdefault(who, {"items": [], "paths": []})
    users[who]["items"] += [(kind.name, first + k) for k in rows]
    users[who]["paths"].append(path)


def _game_items(job, users, unread):
    """The game's items a character may use by table-bits: "like" when it is exactly that, else the list."""
    for who, u in users.items():
        items = set(u["items"])
        like = None
        for g in gamenames.names()["character"].values():
            bit = 1 << (g.number - 1)
            every = {(k, i) for k, rows in job.game.rows.items() if KINDS[k].mask is not None for i in rows
                     if struct.unpack_from(">I", job.game.row(k, i), KINDS[k].mask)[0] & bit}
            if every == items:
                like = g.ref
        names = [_game_name(k, i) for k, i in sorted(items, key=lambda x: (list(KINDS).index(x[0]), x[1]))]
        if like:
            job.like[who] = like
        else:
            for n in names:
                if n:
                    job.use(who, n)
            near = [g.ref for g in gamenames.names()["character"].values() if all(struct.unpack_from(">I", job.game.row(k, i), KINDS[k].mask)[
                0] >> g.number - 1 & 1 for k, i in items)]
            job.note("\"equips\" of %s lists the %d items of the game it could use in format 1, one by one.%s" % (who, len(names), " %s can use all of them "
                     "and more: if %s may have those too, \"equips\": {\"like\": \"%s\", \"items\": [<your own>]} is shorter." % (
                         near[0], who, near[0]) if near else ""))
        job.converted("What %s may use of the game's items (the bits it had in the game's tables), as its \"equips\"." % who, *u["paths"])
    asked = {}
    for who, kind, test, path in unread:
        asked.setdefault((who, test), []).append((kind, path))
    for (who, test), rows in asked.items():
        likes = [job.character_name(b + 1) for b in range(32) if test >> b & 1]
        likes = [x for x in likes if x and x.startswith(gamenames.PREFIX)]
        job.decide([p for _k, p in rows], "%s may use every %s of the game that %s can, and the game's files aren't here to list them." % (
            who, " and ".join(sorted({k for k, _p in rows})), " or ".join(likes) or "some character"),
            ["Run this tool where the game is installed: it then writes the exact list."] + [
                "Or let it use everything %s can: \"equips\": {\"like\": \"%s\", ...}" % (x, x) for x in likes[:1]])


def _def_field(job, p, o, path):
    """One field of a game character's record changed: format 2 can only show more equipment rows."""
    from . import behaviourmod, charmodules, sharedchars
    num = behaviourmod.charhost_template().num
    off = p["header"] + p["record"] * p["size"] + p["offset"]
    for n in charmodules.TEMPLATES:
        t = sharedchars._by_name(n)
        f = t["def"]["fields"].get("permission_bits")
        if f is None or t["def"]["path"].lower() != o["target"]:
            continue
        if num(t["def"].get("record") or 4) - 4 + num(f["offset"]) == off and p["type"] == "u16" and p["expect"] == num(f["stock"]):
            more = [s for k, s in enumerate(hodmod2.SLOTS) if (p["value"] & ~p["expect"]) >> k & 1]
            if more and not p["expect"] & ~p["value"] and (p["value"] & ~p["expect"]) < 1 << len(hodmod2.SLOTS):
                who = job.character_name(t["module"]["character_id"])
                job.rows.setdefault(who, []).extend(more)
                job.converted("The equipment rows of %s the mod makes visible (%s)." % (who, ", ".join(more)), path)
                return
    job.decide([path], "The mod changes a value in %s, the game's own character record, and format 2 can only show more equipment rows there."
               % o["target"], "Do it with a script if one can (hod.modifier), or leave it out.", cant=True)


# ------------------------------------------------------------------ loot
def convert_loot(job):
    chests, drops = [], []
    for i, o in enumerate(job.parsed["overlays"]):
        kind = (o["build"] or {}).get("kind")
        if kind == "chest-items":
            chests += _chests(job, o, ("overlays", i))
        elif kind == "enemy-drops":
            drops += _drops(job, o, ("overlays", i))
    seen = []
    for d in drops:   # (the later entry of one item and enemy wins, as in the game's table)
        seen = [x for x in seen if (x["enemy"], js(x["item"])) != (d["enemy"], js(d["item"]))] + [d]
    loot = {k: v for k, v in (("chests", chests), ("drops", seen)) if v}
    if loot:
        job.out["loot"] = loot
    if chests:
        job.converted("%d item%s put in or taken out of the game's chests, each chest by its place in the stage." % (
            len(chests), "s" * (len(chests) != 1)))
    if drops:
        job.converted("%d enemy drops." % len(seen))
        job.note("Enemy drops are rolled differently now. Format 1 put an item in one of an enemy's two drop slots. In format 2 the game's own two "
                 "rolls come first, unchanged; if they drop nothing, one more roll picks from all mods' items with your percentages. So a drop "
                 "can come a little less often than before, and it never pushes out one of the game's.")


def _chests(job, o, path):
    p = o["build"]["params"]
    m = re.search(r"data/stage/(stage\d\d_\d\d)_set(_hard)?\.dat\Z", o["target"])
    st = next((g for g in gamenames.names()["stage"].values() if m and g.key == m.group(1)), None)
    if st is None:
        job.decide([path], "The mod changes chests in %s, which is no stage format 2 has a name for." % o["target"],
                   "Put the items in a chest of another stage (hodtools list-chests), or leave them out.")
        return []
    hard = bool(m.group(2))
    places = None
    data = job.game.read(o["target"]) if job.game else None
    if data is not None:
        boxes = [g for g in stage.SetFile.parse(data).gimmicks if g.name == "treasureBox" and len(g.params) >= 4]
        found = sharedloot.chests_of(data, st.key, hard)
        places = []
        for g, c in zip(boxes, found):
            w = struct.unpack_from(">IIII", g.params, 0) if len(g.params) >= 16 else (c.style, 0, None, None)
            if c.style == p["style"] and ("pools" not in p or list(w[2:]) == p["pools"]):
                places.append(c.place)
        if not places or "expect_chests" in p and len(places) != p["expect_chests"]:
            job.decide([path], "The mod expects %s of this kind in %s, and your game has %d: it was made for another version of the stage." % (
                "%d chests" % p["expect_chests"] if "expect_chests" in p else "chests", st.ref, len(places)),
                "Pick the chests yourself: hodtools list-chests --stage %s" % st.name)
            return []
    elif p["style"] == sharedloot.BOSS_STYLE and "pools" not in p and p.get("expect_chests") == 1:
        places = ["boss"]
    if places is None:
        job.group("chest-file", path, "Which chests of these stages get the mod's items can only be seen in the stages' files, which aren't here: %s.",
                  ["Run this tool where the game (and the stages' DLC) is installed: it then writes the entries.",
                   "Or pick the chests yourself (hodtools list-chests --stage %s) and write each as \"loot\": {\"chests\": [{\"stage\": \"%s\", \"difficulty\": \"%s\", "
                   "\"chest\": \"boss\", \"item\": \"<item>\", \"chance\": 3}]}" % (st.name, st.ref, "hard" if hard else "normal")],
                  what="%s (%s)" % (st.ref, "hard" if hard else "normal"))
        return []
    out = []
    raw = job.raw["overlays"][path[1]]["build"]["params"]
    bad = False
    for key in ("add", "remove"):
        for n, e in enumerate(p.get(key) or []):
            r = raw[key][n]
            if isinstance(r[1], dict):
                item, why = job.item_name(r[1])
            else:
                kind = next((k.name for k in KINDS.values() if k.type == e[0]), None)
                item, why = job.known((kind, e[1]), "chest item %d of type %d" % (e[1], e[0])) if kind else (
                    None, "type %d (money, hearts or such) is no item" % e[0])
            if item is None:
                bad = True
                job.decide([path + ("build", "params", key, n)], "An item in a chest of %s can't be named: %s." % (st.ref, why),
                           "Write the entry in \"loot\": {\"chests\": [{\"stage\": \"%s\", \"difficulty\": \"%s\", \"chest\": %s, \"item\": \"<item>\", "
                           "\"chance\": %s}]}" % (st.ref, "hard" if hard else "normal", js(places[0]), _percent(e[2]) if key == "add" else 3))
                continue
            job.mark("converted", path + ("build", "params", key, n))
            for c in places:
                if c == "mimic":
                    bad = True
                    job.decide([path + ("build", "params", key, n)], "The chest is a mimic, and format 2 only names real chests.",
                               "Pick another chest: hodtools list-chests --stage %s" % st.name)
                    continue
                if key == "add" and not 0 < e[2] <= 1000:
                    job.decide([path + ("build", "params", key, n)], "A weight of %s in a chest of %s is no chance between 0 and 100 percent." % (
                        e[2], st.ref), "Write the entry with the \"chance\" you want.")
                    bad = True
                    continue
                out.append(dict({"stage": st.ref, "difficulty": "hard" if hard else "normal", "chest": c, "item": item},
                                **({"chance": _percent(e[2])} if key == "add" else {"remove": True})))
    _rest(job, path, bad, ("add", "remove"))
    return out


def _rest(job, path, bad, lists):
    """The other keys of an overlay whose lists were spoken for one by one."""
    if not bad:
        job.mark("converted", path)
        return
    o = at_raw(job, path)
    job.mark("converted", *[path + (k,) for k in o if k != "build"], *[path + ("build", k) for k in o["build"] if k != "params"],
             *[path + ("build", "params", k) for k in o["build"]["params"] if k not in lists])


def _percent(weight):
    v = round(weight / 10, 4)
    return int(v) if v == int(v) else v


def _drops(job, o, path):
    raw = job.raw["overlays"][path[1]]["build"]["params"]["drops"]
    out, bad = [], False
    for n, (enemy, code, rate) in enumerate(o["build"]["params"]["drops"]):
        p = path + ("build", "params", "drops", n)
        r = raw[n][1]
        if not isinstance(r, dict) and not any(k.type == code >> 16 for k in KINDS.values()) and code >> 16 > 15:
            job.left_out("Drop entries that only filled an enemy's first slot with nothing (%s): format 2 has a list for each enemy, so no slot "
                         "has to be kept busy." % "type %d" % (code >> 16), p)
            continue
        g = next((x for x in gamenames.names()["enemy"].values() if x.key and x.key.lower() == enemy.lower()), None)
        if g is None:
            bad = True
            job.group("enemy", p, "Format 2 has no name for the enemy %s, so its drop can't be written.",
                      "Give the item to another enemy %s, or leave the drop out." % NAMES_HINT, what=enemy)
            continue
        kind = next((k.name for k in KINDS.values() if k.type == code >> 16), None)
        item, why = job.item_name(r) if isinstance(r, dict) else job.known((kind, code & 0xFFFF), "drop 0x%X" % code) if kind else (
            None, "type %d is no item (money or hearts)" % (code >> 16))
        if item is None:
            bad = True
            job.decide([p], "What %s drops can't be named: %s." % (g.ref, why), "Write \"loot\": {\"drops\": [{\"enemy\": \"%s\", \"item\": "
                       "\"<item>\", \"chance\": %s}]}" % (g.ref, _percent(rate)))
            continue
        job.mark("converted", p)
        out.append({"enemy": g.ref, "item": item, "chance": _percent(rate)})
    _rest(job, path, bad, ("drops",))
    return out


# ------------------------------------------------------------------ the end
def finish_items(job):
    for m in job.items:
        if "no_art" in m.facts and "copy_of" in m.out and "art" not in m.out:
            _no_art(job, m, m.where)
    finish_icons(job)
    if job.items:
        order = ("id", "uuid", "kind", "copy_of", "blank", "name", "description", "icon", "art", "set")
        job.out["items"] = [dict({k: m.out[k] for k in order if k in m.out}, **{k: v for k, v in m.out.items() if k not in order})
                            for m in job.items]


def prove(job, mod):
    """Both rows of every item, made by the Mod Loader's own code, compared byte by byte."""
    from . import shareditems
    if not job.game:
        return
    same = 0
    for m in job.items:
        item = mod.item(m.uuid)
        if item is None or m.row is None:
            continue
        try:
            old, new = m.row(), shareditems.item_row(item, job.game.rows)
        except (ValueError, struct.error) as e:
            if "asked" not in m.facts:
                job.decide([m.where], "The row of %s can't be made from your game's files: %s." % (m.id, e),
                           "Check that the item copies the one you mean, and set its values again.")
            continue
        kind = KINDS[m.kind]
        skip = {o for a, b, _w in hodmod2._reserved(m.kind) for o in range(a, b)}
        icon = range(hodmod2.ICON_AT[m.kind], hodmod2.ICON_AT[m.kind] + 2)
        if "icon" not in m.facts:
            skip -= set(icon)
        if m.kind == "weapon" and item.art is None and not m.art_said:
            skip -= set(range(0x54, 0x94))
            if item.copy_of is not None:   # (the seats' own slots, 12-16, are nobody's art in format 2)
                skip |= set(range(0x80, 0x94))
        bad = [o for o in range(4, kind.size + 4) if o not in skip and old[o - 4] != new[o - 4]]
        if bad and "asked" not in m.facts:
            job.decide([m.where], "The row of %s would differ from format 1's at %s." % (m.id, ", ".join("+0x%X" % o for o in bad[:12])),
                       "Set those bytes in \"set\" (\"+0x10\": [\"u16\", <number>]), or leave them if the item works.")
        same += not bad
    if same:
        job.note("Compared with your game: the rows of %d of %d items come out byte for byte as format 1 made them (numbers, texts, users, icons "
                 "and shop entries aside, which the Mod Loader writes)." % (same, len(job.items)))
