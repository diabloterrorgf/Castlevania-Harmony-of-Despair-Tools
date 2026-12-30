"""Item catalog: every item a chest, placed pickup or enemy drop can reference.

Item references in stage data are `type << 16 | index`. The game turns them into a global id with the
per-type base table at 0x821D4878 (base[type] + index) and resolves them through the item set files:

  type  base    set file / meaning
  0     0x000   header / special marker
  1     0x001   money (gold drop sizes)
  2     0x029   (unused by shipped stages)
  3     0x033   weaponset         names: text category 0   (record +0x3C = text index)
  4     0x227   guardset          names: text category 2   (record +0 = text index)
  5     0x60F   subweaponset      names: text category 13  (record +0x26 = text index)
  6     0x673   soulset           names: text category 13  (record +0 = text index)
  7     0x73B   darkmagicset      ″
  8     0x745   learningset       ″
  9     0x80D   glyphset          ″
  10    0x871   spiritset         ″
  11    0x8A3   beast4set         ″
  12    0x8AD   martialartsset    ″
  13    0x911   useset            names: text category 4   (record +0 = text index)
  14    0x1C99  specialset        names: text category 13  (record +0 = text index)

DLC packages append records to these sets (data/item/<set>_dlcNN.dat); their text indices point into the
package's own textresNN file. Appended records are numbered after the base ones in package order.
"""
import glob
import os
import struct

from . import library, txrc, ziputil

TYPES = {
    1: ("money", None, None), 3: ("weapon", "weaponset", 0), 4: ("armor", "guardset", 2),
    5: ("subweapon", "subweaponset", 13), 6: ("soul", "soulset", 13), 7: ("dark magic", "darkmagicset", 13),
    8: ("spell", "learningset", 13), 9: ("glyph", "glyphset", 13), 10: ("spirit", "spiritset", 13),
    11: ("beast", "beast4set", 13), 12: ("martial art", "martialartsset", 13), 13: ("consumable", "useset", 4),
    14: ("special", "specialset", 13),
}
# Where each set's row keeps its name's text index (a u32; docs/research/ITEM_SLOTS_SPEC.md): never the row number, the
# rows are not in text order (weapon row 65 is text 69 "Mace", row 105 is 107 "Cinquedea").
NAME_AT = {"weaponset": 0x3C, "subweaponset": 0x26}
NAME_AT_DEFAULT = 0
MONEY = {0: "Coin", 1: "Coin", 2: "Coin bag", 3: "Money bag", 4: "Big money bag", 5: "Gold bar", 6: "Treasure"}


def _records(path):
    b = open(path, "rb").read()
    n = struct.unpack_from(">I", b, 8)[0]
    if not n:
        return []
    size = (len(b) - 0x14) // n
    return [b[0x14 + size * i:0x14 + size * (i + 1)] for i in range(n)]


def _text(path):
    try:
        return txrc.read(open(path, "rb").read())[1][0]
    except (OSError, ValueError, IndexError):
        return None


def _first(path, setname):
    """A DLC item table's first index (its header's, as the game and the Mod Loader read it: hodlib/itemslots.py), or
    None when the header isn't one of that set's (the rows then follow the ones before, in package order)."""
    from . import itemslots
    k = itemslots.BY_SET.get(setname)
    try:
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError:
        return None
    if not k or len(head) < 16 or head[:4] != k.magic.encode():
        return None
    return struct.unpack_from(">I", head, 12)[0]


def catalog(lang="en"):
    """[{type, index, id, kind, name, package}] for every item in the base game and installed DLC."""
    base_text = _text(os.path.join(library.GAME_DATA, "data", "text", "textres_%s.txrc" % lang))
    out = []
    for t, idx in sorted(MONEY.items()):
        out.append({"type": 1, "index": t, "id": 1 << 16 | t, "kind": "money", "name": idx, "package": 0})
    dlc = sorted((library.package_number(f), f) for f in library.official_folders())
    for t, (kind, setname, cat) in TYPES.items():
        if not setname:
            continue
        sources = [(0, os.path.join(library.GAME_DATA, "data", "player", setname + ".dat"), base_text)]
        for pkg, folder in dlc:
            p = os.path.join(folder, "data", "item", "%s_dlc%02d.dat" % (setname, pkg))
            if os.path.exists(p):
                sources.append((pkg, p, _text(os.path.join(folder, "data", "text", "textres%02d_%s.txrc" % (pkg, lang)))))
        index = 0
        for pkg, path, text in sources:
            names = text[cat] if text and cat < len(text) else []
            first = _first(path, setname) if pkg else None   # (a DLC table's rows from its own first index: §10b)
            if first is not None:
                index = first
            for rec in _records(path):
                off = NAME_AT.get(setname, NAME_AT_DEFAULT)
                ti = struct.unpack_from(">I", rec, off)[0] if len(rec) >= off + 4 else -1
                name = names[ti] if 0 <= ti < len(names) and names[ti] not in ("", "NO_DATA") else "%s #%d" % (kind, index)
                out.append({"type": t, "index": index, "id": t << 16 | index, "kind": kind,
                            "name": name.replace("\n", " "), "package": pkg})
                index += 1
    return out


# Chest drop pools (treasureBox words 2 and 3): no file of their own. Each record of these sets carries a pool number
# and a flag (s16 each, at these offsets); a chest's pool N is every flagged record with that number, from the base
# game's set and every installed package's <set>_dlcNN.dat (checked in the game code: 823A9CD0 builds the list,
# 823AA6D8 picks one evenly when none of the chest's own items comes up; docs/research/CHEST_POOLS.md).
POOL_FIELDS = {3: 0, 4: 8, 5: 0x3C, 6: 0x36, 7: 0x34, 12: 0x32, 13: 8}   # item type -> pool offset (the flag follows)


def pools():
    """{pool number: [item id (type << 16 | index)]} of the base game and the installed official DLC."""
    out = {}
    dlc = sorted((library.package_number(f), f) for f in library.official_folders())
    for t, off in POOL_FIELDS.items():
        setname = TYPES[t][1]
        sources = [os.path.join(library.GAME_DATA, "data", "player", setname + ".dat")]
        sources += [p for p in (os.path.join(folder, "data", "item", "%s_dlc%02d.dat" % (setname, pkg)) for pkg, folder in dlc)
                    if os.path.exists(p)]
        index = 0
        for path in sources:
            try:
                recs = _records(path)
            except (OSError, struct.error):
                recs = []
            for rec in recs:
                if len(rec) >= off + 4:
                    pool, flag = struct.unpack_from(">hh", rec, off)
                    if pool >= 0 and flag:
                        out.setdefault(pool, []).append(t << 16 | index)
                index += 1
    return out


def parse_chest(params_hex):
    """treasureBox params -> (style, flag, kind, chest_id, [(item, weight)])."""
    w = [int(params_hex[i:i + 8], 16) for i in range(0, len(params_hex) - 7, 8)]
    if len(w) < 4:
        return None
    return w[0], w[1], w[2], w[3], [(w[i], w[i + 1]) for i in range(4, len(w) - 1, 2)]


def build_chest(style, flag, kind, chest_id, loot):
    words = [style, flag, kind, chest_id] + [v for pair in loot for v in pair]
    return "".join("%08x" % (v & 0xFFFFFFFF) for v in words)


def enemy_drops():
    """{enemy name: {common, common_chance, rare, rare_chance}} from every EnemyParam file.

    EnemyParam records are 0x60 bytes after a 12-byte header: +0x1C common item, +0x20 rare item
    (type << 16 | index; 0 = none), u16 +0x46 / +0x48 their chances in 1/1000,
    +0x50 the enemy name. The game uses these for every stage (drops can't differ per level without
    changing game code, so the editor only shows them).
    """
    files = [os.path.join(library.GAME_DATA, "data", "enemy", "EnemyParam.dat")]
    for f in library.official_folders():
        files.append(os.path.join(f, "data", "enemy", "EnemyParam%02d.dat" % library.package_number(f)))
    out = {}
    for path in files:
        if not os.path.exists(path):
            continue
        b = open(path, "rb").read()
        n = struct.unpack_from(">I", b, 8)[0]
        for i in range(n):
            r = b[12 + 0x60 * i:12 + 0x60 * (i + 1)]
            if len(r) < 0x60:
                break
            name = r[0x50:0x60].split(b"\0")[0].decode("ascii", "replace")
            common, rare = struct.unpack_from(">II", r, 0x1C)
            cc, rc = struct.unpack_from(">HH", r, 0x46)
            out.setdefault(name, {"common": common, "common_chance": cc, "rare": rare, "rare_chance": rc})
    return out



# Items a game mod adds (CATACOMBS_PORT.md L5: the souls and spells of a mod's own package, e.g. the CotM enemies'
# souls 116-118 and spell 26): chest pickers and inspectors list them by name while the mod is installed, else they show
# as "Unknown item" as before. A mod says which, by global index as chests name them, in either place (both optional;
# read only, never applied to the game):
#   * its hodmod.json (a mod that comes with the tools): "items": [{"type": 6, "index": 117, "name": "..."
#     or {"en": "...", ...}}, ...]  (hodmod.parse_manifest ignores the key);
#   * its build's kit on this PC: <tools root>/work/mod_enemies/<mod id>/items.json  {"items": [...]} (same entries).
MOD_ITEM_TYPES = (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14)
MOD_ITEMS_MAX = 64   # (per mod)
BUILTIN_MODS = os.path.join(library.ROOT, "tools", "modloader", "mods")
MOD_KITS = os.path.join(library.ROOT, "work", "mod_enemies")


def _clean_mod_items(raw, lang="en"):
    """A mod's item entries checked -> [(type, index, name)] (bad entries are left out)."""
    out = []
    for e in (raw if isinstance(raw, list) else [])[:MOD_ITEMS_MAX]:
        if not isinstance(e, dict):
            continue
        t, i, n = e.get("type"), e.get("index"), e.get("name")
        if not (isinstance(t, int) and not isinstance(t, bool) and t in MOD_ITEM_TYPES and
                isinstance(i, int) and not isinstance(i, bool) and 0 <= i <= 0xFFFF):
            continue
        if isinstance(n, dict):
            n = n.get(lang) or n.get("en") or next((v for v in n.values() if isinstance(v, str)), "")
        n = " ".join(str(n or "").split())[:60] if isinstance(n, str) else ""
        out.append((t, i, n or "%s #%d" % (TYPES[t][0], i)))
    return out


def _mod_manifest_items(path, lang="en"):
    import json
    try:
        with ziputil.SafeZip(path) as z, z.open("hodmod.json") as f:
            m = json.loads(f.read(4 << 20).decode("utf-8"))
        return _clean_mod_items(m.get("items") if isinstance(m, dict) else None, lang)
    except Exception:  # noqa: BLE001  (a damaged mod file lists nothing)
        return []


def _mod_kit_items(mod_id, kits=None, lang="en"):
    import json
    p = os.path.join(kits or MOD_KITS, mod_id, "items.json")
    try:
        with open(p, encoding="utf-8") as f:
            m = json.load(f)
        return _clean_mod_items(m.get("items") if isinstance(m, dict) else None, lang)
    except (OSError, ValueError, AttributeError):
        return []


def _declared(mod_id, path, kits=None, lang="en"):
    seen, out = set(), []
    for t, i, n in _mod_manifest_items(path, lang) + _mod_kit_items(mod_id, kits, lang):
        if (t, i) not in seen:
            seen.add((t, i))
            out.append((t, i, n))
    return out


def mod_items(mods, have=(), kits=None, lang="en"):
    """Catalog entries (as catalog()'s, plus "mod" and "mod_title") of the items the installed game mods add. mods:
    {mod id: {"title", "on", "path" (its .hodmod)}}; a mod counts as installed when it is on, or its build's kit on this
    PC lists items. Ids already in `have` (the game's and the DLC's own) keep those names."""
    taken = {it["id"] for it in have if isinstance(it, dict)}
    out = []
    for mid, m in sorted((mods or {}).items()):
        kit = _mod_kit_items(mid, kits, lang)
        if not (m.get("on") or kit):
            continue
        for t, i, n in _declared(mid, m.get("path") or "", kits, lang):
            iid = t << 16 | i
            if iid in taken:
                continue
            taken.add(iid)
            out.append({"type": t, "index": i, "id": iid, "kind": TYPES[t][0], "name": n, "package": 0,
                        "mod": mid, "mod_title": str(m.get("title") or mid)})
    return out


def _manifest_id(path):
    """The mod id its hodmod.json gives (None when it can't be read): the mod's identity, not its file's name."""
    import json
    import re
    try:
        with ziputil.SafeZip(path) as z, z.open("hodmod.json") as f:
            m = json.loads(f.read(4 << 20).decode("utf-8"))
        mid = m.get("id") if isinstance(m, dict) else None
        return mid if isinstance(mid, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", mid) else None
    except Exception:  # noqa: BLE001  (a damaged mod file owns nothing)
        return None


def mod_item_owners(builtin=None, kits=None, have=()):
    """{item id: mod id} of every item the tools' own game mods say they add (on or not; an id two mods claim is left
    out, and so is one the game or an official DLC already has, `have`: catalog() entries or ids, as mod_items keeps
    those names): a level whose chests give one needs that mod (build_package.needed_game_mods). The mod id is the
    one its manifest gives."""
    d = builtin or BUILTIN_MODS
    taken = {it["id"] if isinstance(it, dict) else it for it in have or ()}
    owners, clash = {}, set()
    try:
        files = [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(".hodmod")]
    except OSError:
        files = []
    if builtin is None:   # (Dana's mods the tools no longer ship, added in the Mod Loader: shippedmods.FORMER, as the
        from . import shippedmods
        files += shippedmods.added_copies()   # tools' own)
    seen = set()
    for path in files:
        mid = _manifest_id(path)
        if not mid or mid in seen:
            continue
        seen.add(mid)
        for t, i, _n in _declared(mid, path, kits):
            iid = t << 16 | i
            if iid in taken:
                continue
            if owners.get(iid, mid) != mid:
                clash.add(iid)
            owners[iid] = mid
    for iid in clash:
        owners.pop(iid, None)
    return owners


# Gimmicks with one item word (the editor's gimmick fields of kind "item"): name -> word index. Plain candles drop only
# money and refills (no item word); candleRebirth's word 3 is its drop.
ITEM_WORDS = {"searchSwitch": 4, "attackBreakWall": 2, "candleRebirth": 3, "survivalItem": 0, "piano": 0}


def gimmick_items(g):
    """The item ids a placed gimmick gives: a chest's (treasureBox) items, a setItem's pickups, the item word of a
    search switch, breakable wall, candleRebirth, survivalItem or piano (ITEM_WORDS); [] for the rest."""
    if not isinstance(g, dict):
        return []
    name = str(g.get("name") or "").lstrip("+")
    try:
        w = [int(g.get("params", "")[k:k + 8], 16) for k in range(0, len(g.get("params") or "") - 7, 8)]
    except (TypeError, ValueError):
        return []
    if name == "treasureBox":
        return [w[k] for k in range(4, len(w) - 1, 2)]
    if name == "setItem":
        return [w[k] for k in range(2, len(w), 3)]
    if name in ITEM_WORDS and ITEM_WORDS[name] < len(w) and w[ITEM_WORDS[name]]:
        return [w[ITEM_WORDS[name]]]
    return []


def enemy_items(c):
    """The item ids a level's custom enemy drops: its common and rare drops and its soul, when set (0: none)."""
    if not isinstance(c, dict):
        return []
    return [c[k] for k in ("common", "rare", "soul") if isinstance(c.get(k), int) and not isinstance(c.get(k), bool)
            and c[k]]
