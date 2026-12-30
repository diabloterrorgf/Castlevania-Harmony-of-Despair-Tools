"""The items of format 2 mods, made into the game's tables and text (docs: MODS_100_INSTALL_PLAN.md sections 0 D1, 2.3, 2.4).

Pure functions. Nothing here reads a file, keeps a state between calls or installs anything: the caller gives the parsed mods
(hodmod2.Mod, in load order), the numbers other mods already hold, the game's rows and the game's text, and gets bytes back.

  rowsource(read)                     {kind: {index: (file bytes, row)}} of the game's own tables, read(target) -> bytes | None
  build(mods, taken, rows, text, martial_base)
                                      Built: numbers, one table per kind, the shared text bank per language, the martial arts'
                                      table and text, the characters' text indexes, and the problems (a mod that does not fit
                                      is left out whole, with a message)

A row is the source row (copy_of; zeros for blank) with the item's values, then: mask word 0 (who may use the item comes from
the characters' "equips"), chest pool 0, shop class and price only when the item has "shop", the text words the bank index, and
a weapon's art bytes 0xFF when it has art of its own or is blank. Offsets are the table-row layout's (row + 4), as hodmod2's.

Text is one bank per language with 17 groups (the game's own count): items in itemslots.KINDS[kind].groups (name, description),
characters in 6 (title, else name), 7 (bio) and 8 (name). Index 0 of every group is an empty string; a language a text lacks takes
"en". Martial arts are not in the bank: like itemslots.build for a base-only kind, their rows go on the game's base table and
their text on the base banks, from index 12 (index 11, Nathan's pin, gets a placeholder row).
"""
import dataclasses
import struct

from . import hodmod2, itemslots, recipes, txrc

KINDS = itemslots.KINDS
LANGS = itemslots.LANGS
GROUPS = 17                  # (the game's bank: categories 0-16)
CHAR_GROUPS = (6, 7, 8)      # (title or name, bio, name)
MARTIAL_FIRST = 12           # (11 is Nathan's pin: D1)
MAX_STRING = 1023            # (bytes: txrc's 10-bit length)
MAX_STRINGS = 65535          # (u16 first string of a category)
MAX_DATA = 1 << 22           # (txrc's 22-bit string offset)
WEAPON_ART = (0x54, 0x94)    # (a weapon's art path bytes; 0xFF = none of the row's)


class Refused(Exception):
    pass


@dataclasses.dataclass
class Built:
    numbers: dict            # {item uuid: (kind, index, id)}
    first: dict              # {kind: first index of its table} (every kind but martial; only kinds with items)
    tables: dict             # {kind: bytes}: magic, version, count, first, 0, then the rows (no martial)
    banks: dict              # {lang: bytes}: the shared bank
    martial: dict | None     # {"table": base table with the rows appended, "first", "banks": {lang: base bank with the text}}
    char_text: dict          # {character uuid: bank index}: the k of text ids 0x0006 / 0x0007 / 0x0008 << 16 | k
    problems: list           # (messages)
    refused: list            # (uuids of the mods left out)


# ------------------------------------------------------------------ the game's rows
def rowsource(read, packages=range(1, 100)):
    """{kind: {index: (file, row)}} from the base table (data/player/<set>.dat) and each official package's table
    (dlc:NN/data/item/<set>_dlcNN.dat), as the headers number them. read(target): the game's own bytes (Stack.original), not
    an old-form mod's edits; None when there is no such file."""
    out = {}
    for name, k in KINDS.items():
        d = out[name] = {}
        targets = ["data/player/%s.dat" % k.set] + ["dlc:%02d/data/item/%s_dlc%02d.dat" % (n, k.set, n) for n in packages]
        for t in targets:
            b = read(t)
            if b is None or len(b) < 20 or b[:4] != k.magic.encode():
                continue
            ver, count, first = struct.unpack_from(">III", b, 4)
            if ver != k.version or len(b) < 20 + count * k.size:
                continue
            for n in range(count):
                d.setdefault(first + n, (b, n))
    return out


def source_row(rows, kind, index):
    """The row in the table-row layout (size + 4 bytes: the 4 before it are the row before's)."""
    f, n = rows[kind][index]
    k = KINDS[kind]
    return f[16 + n * k.size:20 + (n + 1) * k.size]


# ------------------------------------------------------------------ one row
def item_row(item, rows):
    """The record of an item (its kind's size in bytes: the layout row from +4), text words 0. ValueError: why not."""
    k = KINDS[item.kind]
    if item.copy_of is None:
        row = bytearray(k.size + 4)
    else:
        at = itemslots.index_of_id(item.copy_of.number)
        if at is None or at[0] != item.kind:
            raise ValueError("%s: %s is not a %s of the game" % (item.id, item.copy_of, item.kind))
        if at[1] not in rows.get(item.kind, {}):
            raise ValueError("%s: %s is not in the game's tables here (an official DLC it needs is not installed)" % (
                item.id, item.copy_of))
        row = bytearray(source_row(rows, item.kind, at[1]))
    for v in item.values:
        fmt, size = recipes.TYPES[v.type]
        if v.offset < 4 or v.offset + size > len(row):
            raise ValueError("%s: a value at +0x%X is outside a %s row" % (item.id, v.offset, item.kind))
        new = v.value if v.mask is None else (struct.unpack_from(fmt, row, v.offset)[0] & ~v.mask & ((1 << 8 * size) - 1)) | v.value
        struct.pack_into(fmt, row, v.offset, new)
    if item.icon is not None and item.icon.source == "cell":
        struct.pack_into(">H", row, hodmod2.ICON_AT[item.kind], item.icon.cell)
    if k.mask is not None:
        struct.pack_into(">I", row, k.mask, 0)
    if item.kind in hodmod2.POOL_AT:
        group = _chest_group(item, rows) if item.chests_like else (0, 0)
        struct.pack_into(">HH", row, hodmod2.POOL_AT[item.kind], *group)
    if item.kind in itemslots.SHOP:
        cls, price = itemslots.SHOP[item.kind]
        struct.pack_into(">H", row, cls, item.shop["class"] if item.shop else 0)
        if item.shop:
            struct.pack_into(">I", row, price, item.shop["price"])
    if item.kind == "weapon" and (item.copy_of is None or (item.art is not None and item.art.source != "game")):
        row[WEAPON_ART[0]:WEAPON_ART[1]] = b"\xff" * (WEAPON_ART[1] - WEAPON_ART[0])
    return bytes(row[4:])


def _chest_group(item, rows):
    """The chest pool words (number, flag) of the game item a mod's item names in "chests_like"."""
    kind, index = itemslots.index_of_id(item.chests_like.number)
    if index not in rows.get(kind, {}):   # (of a DLC that isn't installed: no chest has it, mod2check._notes says so)
        return 0, 0
    group, flag = struct.unpack_from(">HH", source_row(rows, kind, index), hodmod2.POOL_AT[kind])
    if not flag or group >= 0x8000:
        raise ValueError("%s: chests_like: %s is in none of the game's chests by chance" % (item.id, item.chests_like))
    return group, flag


def with_text(record, kind, index):
    """The record with its name and description words set to a bank index."""
    r = bytearray(record)
    for off in KINDS[kind].text:
        struct.pack_into(">I", r, off - 4, index)
    return bytes(r)


# ------------------------------------------------------------------ numbering
def first_index(kind, taken):
    """max(taken, official - 1) + 1: the first index of a kind's run (plan 2.3)."""
    return max(max(taken, default=-1), KINDS[kind].official - 1) + 1


def cap(kind, ext=True):
    """The first index a kind can't have: martial arts' 100 places, else the stock range (+ extension ids)."""
    return itemslots.index_cap(kind, False) if kind == "martial" else itemslots.index_cap(kind, ext)


def table_bytes(kind, first, records):
    k = KINDS[kind]
    return k.magic.encode() + struct.pack(">IIII", k.version, len(records), first, 0) + b"".join(records)


def row_of(built, uuid):
    """The record (as written) of a numbered item, read back from the tables."""
    kind, index, _id = built.numbers[uuid]
    k = KINDS[kind]
    if kind == "martial":
        return built.martial["table"][20 + index * k.size:20 + (index + 1) * k.size]
    at = 20 + (index - built.first[kind]) * k.size
    return built.tables[kind][at:at + k.size]


# ------------------------------------------------------------------ the bank
def _bytes(s):
    return len(s.encode("utf-8"))


def _strings(mod_item, lang):
    return mod_item.name.get(lang), mod_item.description.get(lang)


def _own_words(mods, text):
    """The mods with each item's name or description that is a text of the game ("game:text/...") written out in the player's
    languages from the game's own banks ({lang: bytes}; one that isn't given or can't be read: the English one stays)."""
    asked = [t for m in mods for i in m.items for t in (i.name, i.description) if t.game]
    if not asked:
        return mods
    groups = {}
    for lang in LANGS:
        try:
            groups[lang] = txrc.read((text or {})[lang])[1][0]
        except (KeyError, TypeError, ValueError, IndexError, struct.error):
            continue

    def of(t):
        if not t.game:
            return t
        g, n = t.game
        got = {lang: c[g][n] for lang, c in groups.items() if g < len(c) and n < len(c[g]) and c[g][n]}
        return hodmod2.Text(dict(t.langs, **got))
    return [dataclasses.replace(m, items=tuple(dataclasses.replace(i, name=of(i.name), description=of(i.description))
                                               for i in m.items)) for m in mods]


def _base_banks(text, need):
    """{lang: (key, files)} of the base banks (all six, read), or raises Refused."""
    if not text:
        raise Refused("the game's text was not given, and a martial art needs the base banks")
    out = {}
    for lang in LANGS:
        b = text.get(lang)
        if b is None:
            raise Refused("the game's %s text was not given" % lang)
        try:
            key, files = txrc.read(b)
        except (ValueError, struct.error) as e:
            raise Refused("the game's %s text can't be read (%s)" % (lang, e)) from None
        if not files or len(files[0]) <= max(KINDS["martial"].groups):
            raise Refused("the game's %s text has no group %d" % (lang, max(KINDS["martial"].groups)))
        out[lang] = (key, files)
    return out


def _martial_table(martial_base):
    k = KINDS["martial"]
    old = martial_base
    if old is None or len(old) < 20 or old[:4] != k.magic.encode() or struct.unpack_from(">I", old, 4)[0] != k.version:
        raise Refused("the game's %s.dat is not a %s table (not given)" % (k.set, k.magic))
    count, first = struct.unpack_from(">II", old, 8)
    if first != 0 or len(old) != 20 + count * k.size:
        raise Refused("the game's %s.dat has an unknown layout" % k.set)
    return old, count


def build(mods, taken, rows, text=None, martial_base=None, ext=True):
    """Everything this start's format 2 items need (see the module text). mods: [hodmod2.Mod] in load order. taken:
    {kind: numbers already used} (the plan's section 2.3 list; a missing kind has none). rows: rowsource(...). text:
    {lang: the game's base bank bytes as old-form mods leave it} (only martial arts need it; its key is the shared
    bank's too). martial_base: the base martial table's bytes as old-form mods leave it. ext: OpenHoD's extension ids."""
    mods = _own_words(mods, text)
    problems, refused = [], []
    numbers, firsts, used = {}, {}, {}      # (used: how many each kind has taken from its first)
    kind_rows = {k: [] for k in KINDS}
    pair_n = {}                             # {group tuple: next bank index}
    tx = {lang: [[""] for _ in range(GROUPS)] for lang in LANGS}   # (the bank's groups)
    data = dict.fromkeys(LANGS, 0)
    strings = GROUPS
    char_text = {}
    have_martial = any(i.kind == "martial" for m in mods for i in m.items)
    base = mart_old = None
    mart_state = {"count": 0, "first": MARTIAL_FIRST, "rows": [], "top": 0, "data": {}, "strings": 0}
    mart_err = None
    if have_martial:
        try:
            mart_old, mart_state["count"] = _martial_table(martial_base)
            base = _base_banks(text, True)
            mart_state["first"] = max(MARTIAL_FIRST, mart_state["count"], max(taken.get("martial", ()), default=-1) + 1)
            g1, g2 = KINDS["martial"].groups
            mart_state["top"] = max(len(base[lang][1][0][g]) for lang in LANGS for g in (g1, g2))
            mart_state["data"] = {lang: sum(_bytes(s) for c in base[lang][1][0] for s in c) for lang in LANGS}
            mart_state["strings"] = max(sum(len(c) for c in base[lang][1][0]) for lang in LANGS)
        except Refused as e:
            mart_err = str(e)
    for kind in KINDS:
        if kind != "martial":
            firsts[kind] = first_index(kind, taken.get(kind, ()))

    for mod in mods:
        who = "%s: " % (mod.id or mod.title)
        try:
            new_n = {}
            new_rows, new_num, new_text = {k: [] for k in KINDS}, {}, []   # (new_text: (pair, name, desc per lang))
            tcount = dict(pair_n)
            mart_new = []
            for it in mod.items:
                kind = it.kind
                if kind == "martial" and mart_err:
                    raise Refused(mart_err)
                n = new_n[kind] = new_n.get(kind, 0) + 1
                if kind == "martial":
                    index = mart_state["first"] + len(mart_state["rows"]) + n - 1
                else:
                    index = firsts[kind] + used.get(kind, 0) + n - 1
                if index >= cap(kind, ext):
                    raise Refused("its %s items reach index %d, and the game has room for %d (a mod needs fewer, or others off)" % (
                        kind, index, cap(kind, ext) - (mart_state["first"] if kind == "martial" else firsts[kind])))
                try:
                    rec = item_row(it, rows)
                except ValueError as e:
                    raise Refused(str(e)) from None
                for lang in LANGS:
                    for s in _strings(it, lang):
                        if _bytes(s) > MAX_STRING:
                            raise Refused("%s: a %s text of %d bytes (at most %d)" % (it.id, lang, _bytes(s), MAX_STRING))
                if kind == "martial":
                    t = mart_state["top"] + len(mart_state["rows"]) + n - 1
                    mart_new.append((it, with_text(rec, kind, t)))
                else:
                    pair = KINDS[kind].groups
                    t = tcount.setdefault(pair, 1)
                    tcount[pair] = t + 1
                    new_rows[kind].append(with_text(rec, kind, t))
                    new_text.append((pair, it))
                new_num[it.uuid] = (kind, index, itemslots.value(kind, index, "id"))
            chars = []
            for c in mod.characters:
                t = tcount.setdefault(CHAR_GROUPS, 1)
                tcount[CHAR_GROUPS] = t + 1
                chars.append((c, t))
            # limits of the shared bank (items and characters) and of the base banks (martial arts)
            add_strings = sum((tcount[p] - pair_n.get(p, 1)) * len(p) for p in tcount)
            if strings + add_strings > MAX_STRINGS or any(c - 1 > MAX_STRINGS for c in tcount.values()):
                raise Refused("its text would make %d strings in the shared bank (at most %d)" % (
                    strings + add_strings, MAX_STRINGS))
            add_data = {}
            for lang in LANGS:
                add_data[lang] = sum(_bytes(s) for _p, it in new_text for s in _strings(it, lang)) + sum(
                    _bytes(x) for c, _t in chars for x in _char_text(c, lang))
                if data[lang] + add_data[lang] >= MAX_DATA:
                    raise Refused("its %s text would make %d bytes in the shared bank (at most %d)" % (
                        lang, data[lang] + add_data[lang], MAX_DATA))
            if mart_new:
                extra = len(mart_new) + (1 if mart_state["first"] > mart_state["count"] and not mart_state["rows"] else 0)
                if mart_state["strings"] + 2 * extra > MAX_STRINGS:
                    raise Refused("its martial arts' text would make the base banks too long")
                for lang in LANGS:
                    if mart_state["data"][lang] + sum(_bytes(s) for it, _r in mart_new for s in _strings(it, lang)) + \
                            _bytes(itemslots.PLACEHOLDER[0]) + _bytes(itemslots.PLACEHOLDER[1]) >= MAX_DATA:
                        raise Refused("its martial arts' %s text would make the base bank too long" % lang)
        except Refused as e:
            problems.append(who + str(e))
            refused.append(mod.uuid)
            continue
        # commit
        numbers.update(new_num)
        for kind, n in new_n.items():
            if kind != "martial":
                used[kind] = used.get(kind, 0) + n
        for kind, rs in new_rows.items():
            kind_rows[kind] += rs
        for pair, it in new_text:
            for lang in LANGS:
                name, desc = _strings(it, lang)
                tx[lang][pair[0]].append(name)
                tx[lang][pair[1]].append(desc)
        for c, t in chars:
            for lang in LANGS:
                full, bio, short = _char_text(c, lang)
                for g, s in zip(CHAR_GROUPS, (full, bio, short)):
                    tx[lang][g].append(s)
            char_text[c.uuid] = t
        for lang in LANGS:
            data[lang] += add_data[lang]
        strings += add_strings
        pair_n = tcount
        if mart_new:
            mart_state["rows"] += [r for _it, r in mart_new]
            mart_state["pending"] = mart_state.get("pending", []) + [it for it, _r in mart_new]
            mart_state["strings"] += 2 * len(mart_new)
            for lang in LANGS:
                mart_state["data"][lang] += sum(_bytes(s) for it, _r in mart_new for s in _strings(it, lang))

    # the shared bank
    key = text["en"][4:8] if text and text.get("en") and text["en"][:4] == b"TXRC" else b"\xcd\xcf\x71\x3d"
    banks = {}
    if numbers or char_text:
        for lang in LANGS:
            banks[lang] = txrc.write([tx[lang]], key)
    tables = {k: table_bytes(k, firsts[k], rs) for k, rs in kind_rows.items() if rs}
    martial = None
    if mart_state["rows"]:
        martial = _martial(mart_state, mart_old, base)
    return Built(numbers, {k: firsts[k] for k in tables}, tables, banks, martial, char_text, problems, refused)


def _char_text(c, lang):
    """(full name or title, bio, short name) of a character in a language. The bio has line breaks, as the game's own have
    (the game isn't known to make any): the author's, else the ones the Character Builder makes."""
    from charhost import charbuild
    name = c.name.get(lang)
    return (c.title.get(lang) if c.title else None) or name, charbuild.bio_lines(c.bio.get(lang)) if c.bio else "", name


def _martial(st, old, base):
    """The base table with the martial rows appended (and a placeholder for each index below the first), and the base
    banks with their text: itemslots.build's way for a base-only kind."""
    k = KINDS["martial"]
    g1, g2 = k.groups
    banks, items = {}, st.get("pending", [])
    gap = st["first"] - st["count"]
    first_real = st["rows"][0]
    pt = st["top"] + len(st["rows"])        # (the placeholder's text index: after the real ones)
    placeholder = bytearray(first_real)
    struct.pack_into(">I", placeholder, k.mask - 4, 0)
    for off in k.text:
        struct.pack_into(">I", placeholder, off - 4, pt)
    rows = [bytes(placeholder)] * gap + st["rows"]
    table = old[:8] + struct.pack(">I", st["count"] + len(rows)) + old[12:] + b"".join(rows)
    for lang in LANGS:
        key, files = base[lang]
        groups = [list(g) for g in files[0]]
        for g in (g1, g2):
            groups[g] += [""] * (st["top"] - len(groups[g]))
        for it in items:
            name, desc = _strings(it, lang)
            groups[g1].append(name)
            groups[g2].append(desc)
        if gap:
            groups[g1].append(itemslots.PLACEHOLDER[0])
            groups[g2].append(itemslots.PLACEHOLDER[1])
        banks[lang] = txrc.write([groups] + [list(f) for f in files[1:]], key)
    return {"table": table, "first": st["first"], "placeholders": gap, "banks": banks}
