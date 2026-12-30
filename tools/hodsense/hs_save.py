"""hodsense part 7: save and equipment by item name, with a before/after diff. Reads only.

  hodsense.py save [--char N] [--items NAME ...] [--out F.json]   gold, equipped (15 slots per character, by name),
                                                                  owned copies; --items prints just those
  hodsense.py save --diff BEFORE.json [AFTER.json]                what changed (AFTER defaults to the game now)
  hodsense.py save --selftest

Facts:
- save model 0x829345A0 (= GameData 0x82933588 + 4120) [docs SAVE_NUMBER_KEYED_FIELDS + data saveeq.py]
- equipped: 15 u32 item ids per character at +0x28 + (id - 1) * 60 [docs + data, CLAUDE.local.md game-checked]
- inventory: u8 at +0x3E8 + item id, high nibble = copies, low nibble = flags (0x13 = 1 copy, owned); ids < 8331
  [docs SAVE_NUMBER_KEYED_FIELDS (code 82224DD0)]
- mastery: 50 u32 per character at +0x2638 + (id - 1) * 200 + 4 * index (the skill's index within its item kind:
  sub-weapon, glyph, spirit or beast), capped at 99,999; only the award 8245D008 raises it [docs SAVE_NUMBER_KEYED_FIELDS
  + code; the proxy's hod.mastery reads the same words]
- selected character: u8 save +0x32C8 [docs]; the lobby's character GameData+0xFC1 [proxy roster.h]
- gold: u32 GameData+13452 (= save + 9332), cap 99,999,999 [docs SHOP_RE, code]
- global item id = base[type] + index (the item catalogue's rows) [docs ITEM_SLOTS_SPEC §3, file-checked]
"""
import json
import os
import struct
import sys

import hodsense as hs

SAVE = 0x829345A0
EQUIP = SAVE + 0x28
INVENTORY = SAVE + 0x3E8
INV_SIZE = 8331
MASTERY = SAVE + 0x2638
MASTERY_WORDS = 50
SELECTED = SAVE + 0x32C8
GOLD = hs.GAME_STATE + 13452
CHAR_ID = hs.GAME_STATE + 0xFC1
BASES = {3: 0x33, 4: 0x227, 5: 0x60F, 6: 0x673, 7: 0x73B, 8: 0x745, 9: 0x80D, 10: 0x871, 11: 0x8A3, 12: 0x8AD,
         13: 0x911, 14: 0x1C99}
KINDS = {3: "weapon", 4: "armor", 5: "subweapon", 6: "soul", 7: "dark magic", 8: "spell", 9: "glyph", 10: "spirit",
         11: "beast", 12: "martial art", 13: "consumable", 14: "special"}
NAMES_CACHE = os.path.join(hs.NOTES, "item_names.json")
_names = None


def names():
    """{global id: "Name"} from tools/hodlib items.catalog() (base game rows), cached in the notes folder."""
    global _names
    if _names is not None:
        return _names
    try:
        _names = {int(k): v for k, v in json.load(open(NAMES_CACHE)).items()}
        return _names
    except (OSError, ValueError):
        pass
    _names = {}
    try:
        sys.path.insert(0, os.path.join(hs.REPO, "tools"))
        from hodlib import items
        for r in items.catalog():
            if r["type"] in BASES and not r.get("package"):
                _names[BASES[r["type"]] + r["index"]] = r["name"]
        os.makedirs(hs.NOTES, exist_ok=True)
        json.dump({str(k): v for k, v in sorted(_names.items())}, open(NAMES_CACHE, "w"), indent=0)
    except Exception as e:  # noqa: BLE001  (no game data: ids print as kind#index)
        print("item names unavailable (%s); ids print as kind#index" % e, file=sys.stderr)
    return _names


def kind_of(gid):
    best = None
    for t, b in sorted(BASES.items(), key=lambda kv: kv[1]):
        if gid >= b:
            best = (t, gid - b)
    return best


def item_name(gid):
    if not gid:
        return "-"
    n = names().get(gid)
    k = kind_of(gid)
    tag = "%s#%d" % (KINDS[k[0]], k[1]) if k else "id 0x%X" % gid
    return "%s (%s)" % (n, tag) if n else tag


def find_item(name):
    """Global id of an item by name (exact, then unique part), or by 'kind#index' / '0x..' / a number."""
    s = str(name).strip()
    if "#" in s:
        k, _, i = s.partition("#")
        for t, kn in KINDS.items():
            if kn == k.strip().lower():
                return BASES[t] + int(i)
    try:
        return int(s, 0)
    except ValueError:
        pass
    low = s.lower()
    exact = [g for g, n in names().items() if n.lower() == low]
    if exact:
        return min(exact)
    part = sorted(g for g, n in names().items() if low in n.lower())
    if len(part) == 1:
        return part[0]
    raise SystemExit("item %r: %s" % (name, "no match" if not part else "several: " + ", ".join(
        names()[g] for g in part[:12])))


def snapshot(mem, chars=None):
    """{"gold", "char", "selected", "equipped": {char id: [15 ids]}, "owned": {id: (copies, flags)},
    "mastery": {char id: [50 points]} (characters with any point, or every one asked for; {} when unreadable)}"""
    if getattr(mem, "api_sense", None) is not None:   # (OpenHoD with setup.api_access: the game API's save reads)
        return mem.api_sense.save_snapshot(chars)
    inv = mem.raw(INVENTORY, INV_SIZE)
    eq = mem.raw(EQUIP, 16 * 60)
    if inv is None or eq is None:
        raise SystemExit("FAIL save: the save model at 0x%08X is not readable (game not running, wrong --base?)" % SAVE)
    out = dict(gold=mem.u32(GOLD), char=mem.u8(CHAR_ID), selected=mem.u8(SELECTED), equipped={}, owned={})
    for c in (chars or range(1, 17)):
        if 60 * c <= len(eq):
            ids = list(struct.unpack_from(">15I", eq, 60 * (c - 1)))
            if any(ids) or chars:
                out["equipped"][c] = ids
    for i, b in enumerate(inv):
        if b:
            out["owned"][i] = (b >> 4, b & 15)
    ma = mem.raw(MASTERY, 16 * MASTERY_WORDS * 4)
    out["mastery"] = {}
    for c in (chars or range(1, 17)) if ma else ():
        if 1 <= c <= 16:
            pts = list(struct.unpack_from(">%dI" % MASTERY_WORDS, ma, MASTERY_WORDS * 4 * (c - 1)))
            if any(pts) or chars:
                out["mastery"][c] = pts
    return out


def to_json(s):
    return dict(gold=s["gold"], char=s["char"], selected=s["selected"],
                equipped={str(k): v for k, v in s["equipped"].items()},
                owned={str(k): list(v) for k, v in s["owned"].items()},
                **({"mastery": {str(k): v for k, v in s["mastery"].items()}} if "mastery" in s else {}))


def from_json(d):
    return dict(gold=d["gold"], char=d["char"], selected=d["selected"],
                equipped={int(k): v for k, v in d["equipped"].items()},
                owned={int(k): tuple(v) for k, v in d["owned"].items()},   # (no "mastery": not readable, not 0)
                **({"mastery": {int(k): v for k, v in d["mastery"].items()}} if d.get("mastery") is not None else {}))


def show(s, char=None, items=None):
    lines = ["gold %d  lobby character %d  save selected %d" % (s["gold"], s["char"], s["selected"])]
    for c, ids in sorted(s["equipped"].items()):
        if char and c != char:
            continue
        lines.append("char %d equipped: %s" % (c, ", ".join("%d:%s" % (i, item_name(g)) for i, g in enumerate(ids)
                                                             if g)))
    for c, pts in sorted(s.get("mastery", {}).items()):
        if char and c != char:
            continue
        lines.append("char %d mastery: %s" % (c, ", ".join("%d:%d" % (i, v) for i, v in enumerate(pts) if v) or "none"))
    if items:
        for n in items:
            g = find_item(n)
            cp, fl = s["owned"].get(g, (0, 0))
            on = [c for c, ids in s["equipped"].items() if g in ids]
            lines.append("item %s: owned %d (flags %X)%s" % (item_name(g), cp, fl,
                                                           " equipped by char %s" % on if on else ""))
    else:
        lines.append("owned: %d items, %s" % (len(s["owned"]), ", ".join(
            "%s x%d" % (item_name(g), cp) for g, (cp, _) in sorted(s["owned"].items()) if cp)[:2000]))
    return "\n".join(lines)


def diff(a, b):
    out = []
    if a["gold"] != b["gold"]:
        out.append("gold %d -> %d (%+d)" % (a["gold"], b["gold"], b["gold"] - a["gold"]))
    for k in ("char", "selected"):
        if a[k] != b[k]:
            out.append("%s %d -> %d" % (k, a[k], b[k]))
    for c in sorted(set(a["equipped"]) | set(b["equipped"])):
        x, y = a["equipped"].get(c, [0] * 15), b["equipped"].get(c, [0] * 15)
        for i in range(15):
            if x[i] != y[i]:
                out.append("char %d slot %d: %s -> %s" % (c, i, item_name(x[i]), item_name(y[i])))
    for g in sorted(set(a["owned"]) | set(b["owned"])):
        x, y = a["owned"].get(g, (0, 0)), b["owned"].get(g, (0, 0))
        if x != y:
            out.append("owned %s: %d -> %d%s" % (item_name(g), x[0], y[0],
                                                 " (flags %X -> %X)" % (x[1], y[1]) if x[1] != y[1] else ""))
    ma, mb = a.get("mastery", {}), b.get("mastery", {})
    for c in sorted(set(ma) | set(mb)):
        x, y = ma.get(c, [0] * MASTERY_WORDS), mb.get(c, [0] * MASTERY_WORDS)
        for i in range(MASTERY_WORDS):
            if x[i] != y[i]:
                out.append("char %d mastery %d: %d -> %d (%+d)" % (c, i, x[i], y[i], y[i] - x[i]))
    return out or ["no change"]


def cmd(args, sn):
    if args.diff:
        a = from_json(json.load(open(args.diff)))
        b = from_json(json.load(open(args.after))) if args.after else snapshot(sn.mem)
        print("\n".join(diff(a, b)))
        return 0
    s = snapshot(sn.mem)
    print(show(s, args.char, args.items))
    if args.out:
        json.dump(to_json(s), open(args.out, "w"), indent=0)
        print("saved", args.out)
    return 0


def selftest():
    m, _ = hs.synth()
    m.blocks[SAVE] = bytes(0x2638 + 16 * MASTERY_WORDS * 4)
    m.blocks[hs.GAME_STATE] = bytes(14000)
    global _names
    keep = _names
    _names = {0x33: "Death Scythe", 0x34: "Golden Axe", 0x911: "High Potion", 0x912: "Potion"}
    try:
        mem = hs.Mem(m)
        m.put(GOLD, ">I", 1500)
        m.put(CHAR_ID, ">B", 7)
        m.put(EQUIP + 60 * 6, ">I", 0x33)            # char 7 slot 0: Death Scythe
        m.put(INVENTORY + 0x912, ">B", 0x23)         # 2 potions
        m.put(MASTERY + 200 * 9 + 4 * 5, ">I", 40)     # char 10 (Simon) sub-weapon 5: 40 points
        a = snapshot(mem)
        assert a["equipped"] == {7: [0x33] + [0] * 14} and a["owned"] == {0x912: (2, 3)}, a
        assert a["mastery"] == {10: [0] * 5 + [40] + [0] * 44}, a["mastery"]
        assert find_item("potion") == 0x912 and find_item("golden") == 0x34 and find_item("weapon#1") == 0x34
        assert item_name(0x34) == "Golden Axe (weapon#1)" and item_name(0x913) == "consumable#2"
        m.put(EQUIP + 60 * 6, ">I", 0x34)
        m.put(INVENTORY + 0x912, ">B", 0x13)
        m.put(GOLD, ">I", 1200)
        m.put(MASTERY + 200 * 9 + 4 * 5, ">I", 43)
        b = from_json(json.loads(json.dumps(to_json(snapshot(mem)))))
        d = diff(a, b)
        assert d == ["gold 1500 -> 1200 (-300)", "char 7 slot 0: Death Scythe (weapon#0) -> Golden Axe (weapon#1)",
                     "owned Potion (consumable#1): 2 -> 1", "char 10 mastery 5: 40 -> 43 (+3)"], d
        txt = show(b, 7, ["golden axe"])
        assert "equipped by char [7]" in txt, txt
        assert "char 10 mastery: 5:43" in show(b), show(b)
        assert snapshot(mem, [3])["mastery"] == {3: [0] * MASTERY_WORDS}
        m.blocks[SAVE] = bytes(0x3E8 + INV_SIZE + 0x100)   # (a save block too short for the mastery words: none)
        assert snapshot(mem)["mastery"] == {}
    finally:
        _names = keep
    print("save: ok (equipped/owned by name, mastery, diff)")
    return 0
