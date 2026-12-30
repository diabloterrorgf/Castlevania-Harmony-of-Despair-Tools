"""Item slots (hodlib/itemslots.py, docs/research/ITEM_SLOTS_SPEC.md), outside the game: the "item_slots" block and item
references, the registry and each start's numbers, segments and host packages, the loader's tables and text, the
references resolved in recipes, feature settings and behaviour rows, the loader's scan with two mods adding glyphs,
every key an item's UUID (piece C1: v1 registry migration, the seed, legacy pins, owners from the catalog),
and the built glyphs and familiars mods on the older PC build when it is here (read only). Nothing is installed and
the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_itemslots.py"""
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import behaviourmod, hodmod, identity, itemslots, recipes, stage, txrc  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from modloader import hodmods  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", kind=(itemslots.ItemError, hodmod.PatchError)):
    try:
        fn()
    except kind as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- a synthetic game
def glyph_row(mask=0x20, motion=111):
    r = bytearray(62)
    struct.pack_into(">I", r, 0x2E, mask)
    struct.pack_into(">H", r, 0x38, motion)
    return bytes(r)


LUM = b"GLYP" + struct.pack(">III", 1, 1, 7) + glyph_row() + struct.pack(">I", 3)   # (Luminatio; its last word 3)
SOULS = b"SOUL" + struct.pack(">III", 1, 2, 0) + bytes(60) + bytes(60) + struct.pack(">I", 0)
GROUPS = 17


def bank(fill=None):
    g = [[] for _ in range(GROUPS)]
    for grp, strings in (fill or {}).items():
        g[grp] = list(strings)
    return txrc.write([g])


def set_file():
    sf = stage.SetFile()
    sf.players = [(10, 20)]
    sf.gimmicks = [stage.Gimmick(1, 2, "treasureBox", struct.pack(">IIII", 4, 0, 7, 0x6B) + struct.pack(">HHI", 6, 0, 100))]
    return sf.serialize()


PKG = {1: "36DA9EF2CH7", 2: "9CF5200NEWMANY", 7: "E939382FFUMA"}


def tree(tmp, item01=True, text01=None, glyph02=True):
    """Game data (souls table) and official packages 01 (Chapter 7: its text, a chest), 02 (a glyph table: Globus at
    5) and 07 (Luminatio at 7), each with six text banks."""
    gd = os.path.join(tmp, "assets")
    os.makedirs(os.path.join(gd, "data", "player"))
    open(os.path.join(gd, "data", "player", "soulset.dat"), "wb").write(SOULS)
    for lang in itemslots.LANGS:
        os.makedirs(os.path.join(gd, "data", "text"), exist_ok=True)
        open(os.path.join(gd, "data", "text", "textres_%s.txrc" % lang), "wb").write(bank({0: ["Base %s" % lang]}))
    root = os.path.join(tmp, "content")
    for n, folder in PKG.items():
        files = {"data/text/textres%02d_%s.txrc" % (n, lang): bank(text01 if n == 1 else None) for lang in itemslots.LANGS}
        if n == 1:
            files["data/stage/stage00_04_set.dat"] = set_file()
        if n == 2 and glyph02:
            files["data/item/glyphset_dlc02.dat"] = b"GLYP" + struct.pack(">III", 1, 1, 5) + glyph_row() + bytes(4)
        if n == 7:
            files["data/item/glyphset_dlc07.dat"] = LUM
        os.makedirs(os.path.join(root, folder, "000info"))
        open(os.path.join(root, folder, "000info", "package%02d.dat" % n), "wb").write(b"PackageInfo\r\n")
        for rel, b in files.items():
            p = os.path.join(root, folder, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(b)
    if item01:
        os.makedirs(os.path.join(root, PKG[1], "data", "item"), exist_ok=True)
    return gd, root


def glyph(iid, tested=8, name=None, **kw):
    return dict({"id": iid, "kind": "glyph", "tested_index": tested, "from": "dlc:07/data/item/glyphset_dlc07.dat",
                 "from_sha256": sha(LUM), "row": 0, "check": [[0x2E, "u32", 0x20]], "set": [[0x28, "u16", 40]],
                 "text": {"en": [name or iid.title(), "It does things."]}}, **kw)


REFECTIO, ARMA = "b13f8b09-daa8-535d-96e0-7649388a674e", "c58f9173-ee07-5a2e-a167-3384b99ca4fb"   # (stored UUIDs)
GLYPHS_MOD = "9e10c84c-f890-58aa-b863-e1243c9c6b46"


def MU(mid):
    """A test mod's UUID: the built-in glyphs mod's, else the migration UUID of a mod without author (as Patch)."""
    return GLYPHS_MOD if mid == "glyphs" else identity.migrate_hodmod(mid, "")


def IU(mid, iid, kind="glyph"):
    """An item's UUID: the glyphs mod's stored ones, else its migration UUID under MU(mid)."""
    return {("glyphs", "refectio"): REFECTIO, ("glyphs", "arma-custos"): ARMA}.get((mid, iid)) or \
        identity.migrate_item(MU(mid), kind, iid)


def parsed(*items, mod="glyphs"):
    """The block parsed, each item with the uuid hodmod gives it (IU)."""
    out = itemslots.parse_block(list(items))
    for it in out:
        it["uuid"] = IU(mod, it["id"], it["kind"])
    return out


def stamp(m):
    """A .hodmod manifest with the uuids a mod needs: the mod's (MU) and each item_slots entry's (IU), when missing."""
    m = dict(m)
    m.setdefault("uuid", MU(m["id"]))
    if isinstance(m.get("item_slots"), list):
        m["item_slots"] = [dict(it, uuid=IU(m["id"], it["id"], it["kind"])) if "uuid" not in it else it
                           for it in m["item_slots"]]
    return m


def W(mid, items):
    """A wanted entry of assign: (mod uuid, mod id, items)."""
    return MU(mid), mid, items


def test_block():
    print("-- the item_slots block")
    b = parsed(glyph("refectio"), glyph("arma-custos", 9, text={"en": ["Arma Custos", "STR up."],
                                                                 "ja": ["アルマ", "ＳＴＲ"]}))
    check([x["id"] for x in b] == ["refectio", "arma-custos"] and b[1]["text"]["de"] == ["Arma Custos", "STR up."] and
          b[1]["text"]["ja"] == ["アルマ", "ＳＴＲ"], "two glyphs; a language left out takes the English text")
    raises(lambda: parsed(glyph("a", kind="armour")), "an unknown kind", "kind is one of")
    raises(lambda: parsed(glyph("a", tested=7)), "a tested index among the official glyphs", "tested_index")
    check(parsed(glyph("a", tested=100))[0]["tested_index"] == 100,
          "a tested index past the stock glyphs parses (made on OpenHoD with extension ids)")
    raises(lambda: parsed(glyph("a", tested=100 + itemslots.EXT_SPAN)), "a tested index past the extension span",
           "tested_index")
    raises(lambda: parsed(glyph("a", set=[[0x04, "u32", 3]])), "a set on its text", "its text")
    raises(lambda: parsed(glyph("a", set=[[0x00, "u32", 3]])), "a set on the row before's word", "belongs to the row before")
    raises(lambda: parsed(glyph("a", **{"from": "data/player/soulset.dat"})), "from a soul table", "glyph table")
    raises(lambda: parsed(glyph("a", from_sha256="x")), "no from_sha256", "from_sha256")
    raises(lambda: parsed(glyph("a", text={"de": ["A", "B"]})), "no English text", "en required")
    raises(lambda: parsed(glyph("a"), glyph("a")), "an id twice", "used twice")
    check(parsed(glyph("a", set=[[62, "u16", 4]]))[0]["set"] == [[62, "u16", 4]],
          "the word after the row (the record's last u32: rarity) can be set")
    check(parsed({"id": "z", "kind": "soul", "tested_index": 120, "blank": True, "text": {"en": ["Z", "z"]}})[0]["blank"],
          "a blank row (zeros)")


def test_refs():
    print("-- references")
    own = parsed(glyph("refectio"), glyph("arma-custos", 9))
    v = {"add": [[9, {"item": REFECTIO}, 30], [9, {"item": ARMA, "as": "id"}, 5], [9, {"item": ARMA, "as": "ref"}, 5]]}
    check(itemslots.probe(v, "glyphs", own, "t") == {"add": [[9, 8, 30], [9, 0x80D + 9, 5], [9, 9 << 16 | 9, 5]]},
          "own references by uuid probe to the tested index (as index, id, ref)")
    check(itemslots.probe({"item": REFECTIO.upper()}, "glyphs", own, "t") == 8, "a uuid in upper case is read")
    legacy = {"add": [[9, {"item": "refectio"}, 30], [9, {"item": "glyphs/arma-custos"}, 5]]}
    check(itemslots.probe(legacy, "glyphs", own, "t") == {"add": [[9, 8, 30], [9, 9, 5]]},
          "legacy own references by id and by \"<own mod id>/<id>\" (D5)")
    check(itemslots.ref_kinds({"item": "refectio"}, "glyphs", own, "t") == [(REFECTIO, "glyph")],
          "a legacy own reference's key is the item's uuid")
    U = IU("other", "ignis")
    foreign = {"item": U, "name": "Ignis", "kind": "glyph", "tested": 10}
    check(itemslots.probe(foreign, "glyphs", own, "t") == 10 and
          itemslots.ref_kinds(foreign, "glyphs", own, "t") == [(U, "glyph")],
          "another mod's item by uuid probes to its tested; its key is its uuid")
    check(itemslots.ref_kinds({"item": "glyphs/refectio", "kind": "glyph"}, "other", None, "t") ==
          [("glyphs/refectio", "glyph")], "a legacy foreign reference keeps its \"<mod id>/<id>\" (found at resolve)")
    raises(lambda: itemslots.probe({"item": U}, "glyphs", own, "t"), "a foreign reference without kind",
           "names its kind")
    raises(lambda: itemslots.probe({"item": U, "kind": "glyph"}, "glyphs", own, "t", True),
           "a foreign reference in a recipe without tested", "tested")
    raises(lambda: itemslots.probe({"item": "nope"}, "glyphs", own, "t"), "an own item it doesn't add", "adds no item")
    raises(lambda: itemslots.probe({"item": REFECTIO, "kind": "soul"}, "glyphs", own, "t"), "an own item, wrong kind",
           "gives no kind")
    raises(lambda: itemslots.probe({"item": "Bad Name"}, "glyphs", own, "t"), "a bad name", "item's uuid")
    raises(lambda: itemslots.probe({"item": REFECTIO, "as": "hex"}, "glyphs", own, "t"), "a bad as", "as is")
    raises(lambda: itemslots.probe(dict(foreign, name=3), "glyphs", own, "t"), "a name that isn't text", "name is")
    identity.LEGACY_NAMES = False
    try:
        raises(lambda: itemslots.probe({"item": "refectio"}, "glyphs", own, "t"), "legacy names off: an id reference",
               "no longer reads")
        check(itemslots.probe({"item": REFECTIO}, "glyphs", own, "t") == 8, "legacy names off: uuids still work")
    finally:
        identity.LEGACY_NAMES = True


NATHAN_MOD = "bdfa65ec-5776-56e0-aff3-5faf57048e5b"


def nathan_items():
    """Nathan's fixed items as his mod names them (item_slots entries with their stored UUIDs)."""
    out = []
    for path, (u, kind, i) in itemslots.FIXED_IDS.items():
        it = itemslots.parse_block([{"id": path.rsplit("/", 1)[1], "kind": kind, "tested_index": i, "blank": True,
                                     "text": {"en": ["N", "n"]}}])[0]
        it["uuid"] = u
        out.append(it)
    return out


def test_fixed():
    print("-- fixed items (Nathan's cards)")
    n = nathan_items()
    want = {u: (kind, i) for u, (_m, kind, i) in itemslots.FIXED.items()}
    s = itemslots.assign({}, [(NATHAN_MOD, "nathan", n)], {"soul": set(range(90))})
    check(s.at == want and not s.errors and s.changed, "each at its fixed index")
    taken = {"soul": set(range(90)) | set(range(90, 111))}
    s2 = itemslots.assign(s.registry, [(NATHAN_MOD, "nathan", n)], taken)
    check(s2.at == want and not s2.notes and not s2.changed,
          "a table already there (his old package's) never moves them; the same numbers next start")
    other = parsed({"id": "card", "kind": "soul", "tested_index": 95, "blank": True, "text": {"en": ["C", "c"]}},
                   mod="cards")
    reserved = parsed({"id": "card", "kind": "soul", "tested_index": 101, "blank": True, "text": {"en": ["C", "c"]}},
                      mod="cards")
    for off in (False, True):
        wanted = [W("cards", other)] + ([] if off else [(NATHAN_MOD, "nathan", n)])
        s3 = itemslots.assign({}, wanted, {"soul": set(range(90))})
        check(s3.at[IU("cards", "card", "soul")] == ("soul", 119), "another mod's soul tested at 95 gets 119 "
              "(above the fixed and pinned ones), Nathan %s" % ("off" if off else "on"))
    s4 = itemslots.assign({}, [W("cards", reserved)], {"soul": set(range(90))})
    check(s4.at[IU("cards", "card", "soul")] == ("soul", 119), "the reserved 101 is never given")
    stale = itemslots.assign({"soul": {IU("cards", "card", "soul"): 95}}, [(NATHAN_MOD, "nathan", n), W("cards", other)],
                             {"soul": set(range(90))})
    check(stale.at[IU("cards", "card", "soul")] == ("soul", 119) and stale.at[n[5]["uuid"]] == ("soul", 95) and
          list(stale.registry["soul"].values()).count(95) == 1,
          "a registry entry at a fixed index (from before) gives way: that item moves")
    fake = [dict(n[0], tested_index=96)]
    check("fixed index" in itemslots.assign({}, [(NATHAN_MOD, "nathan", fake)], {}).errors.get(NATHAN_MOD, ""),
          "a fixed item's UUID at another index is refused")
    check("fixed index" in itemslots.assign({}, [(MU("thief"), "thief", n[:1])], {}).errors.get(MU("thief"), ""),
          "another mod using a fixed item's UUID is refused")
    st = itemslots.assign({}, [(NATHAN_MOD, "nathan", n)], {"soul": set(range(90))})
    segs = itemslots._segments(st)
    check([(g["kind"], g["first"], g["last"], 101 in g["keys"]) for g in segs] == [("soul", 90, 110, False)] and
          len(n) == 20, "one soul table 90-110 for his 20 cards (101 a placeholder)")


def test_max_index():
    print("-- max_index: an item that must stay at or under an index (Dana's request 5, Shanoa's weapon gate 139-163)")
    def wpn(iid, tested, **kw):
        return dict({"id": iid, "kind": "weapon", "tested_index": tested, "blank": True, "text": {"en": [iid, "x"]}}, **kw)
    gate = parsed(wpn("arcus", 161, max_index=163), wpn("ascia", 162, max_index=163), wpn("scutum", 163, max_index=163),
                  mod="dana")
    check([it["max_index"] for it in gate] == [163] * 3 and parsed(wpn("x", 150))[0]["max_index"] is None,
          "max_index parses (None when left out)")
    raises(lambda: itemslots.parse_block([wpn("low", 161, max_index=160)]), "max_index below tested_index", "max_index")
    raises(lambda: itemslots.parse_block([wpn("big", 161, max_index=500 + itemslots.EXT_SPAN)]),
           "max_index past the extension span", "max_index")
    raises(lambda: itemslots.parse_block([wpn("t", 161, max_index=True)]), "max_index true", "max_index")
    taken = {"weapon": set(range(145))}
    A, B, C = (IU("dana", n, "weapon") for n in ("arcus", "ascia", "scutum"))
    s = itemslots.assign({}, [W("dana", gate)], taken)
    check(s.at[A] == ("weapon", 161) and s.at[B] == ("weapon", 162) and s.at[C] == ("weapon", 163),
          "free: each at its tested_index")
    big = parsed(*[wpn("w%d" % n, 147) for n in range(17)], mod="big")
    s = itemslots.assign({}, [W("big", big), W("dana", gate)], taken)
    got = sorted(s.at[u][1] for u in (A, B, C))
    check(not s.errors and all(i <= 163 for i in got) and len(set(got)) == 3 and
          sorted(v[1] for v in s.at.values()) == sorted(set(v[1] for v in s.at.values())),
          "a mod above with 17 uncapped weapons tested low: the capped ones still get indexes under 164 (%s)" % got)
    s = itemslots.assign({"weapon": {A: 170}}, [W("dana", gate)], taken)
    check(s.at[A][1] <= 163 and any("above its max_index 163" in n for n in s.notes.get(MU("dana"), [])),
          "registered above its max_index (an earlier version without it): moved under it, with a note")
    s2 = itemslots.assign(s.registry, [W("dana", gate)], taken)
    check(s2.at == s.at and not s2.changed, "the same numbers next start")
    full = itemslots.assign({}, [W("dana", gate)], {"weapon": set(range(164))})
    check("max_index" in full.errors.get(MU("dana"), "") and not full.at,
          "every index up to the cap taken: the mod can't be on, and says why (%s)" % full.errors.get(MU("dana")))
    low = itemslots.assign({}, [W("dana", gate)], {"weapon": set(range(145)) | {170}})
    check(sorted(low.at[u][1] for u in (A, B, C)) == [161, 162, 163],
          "a taken index above the cap: capped items still take their tested indexes under it")


def test_cotm_pins():
    """The CotM enemies' scripted build (--cotm-scripted): its souls and spell are item_slots items at the indexes its
    mod pins (itemslots.PINS 116-118, spell 26): each takes exactly its pinned index, as a fixed item does."""
    print("-- own pins (the CotM enemies' scripted items)")
    cotm = itemslots._COTM
    items = []
    for iid, kind, idx in (("poison-worm", "soul", 116), ("cerberus", "soul", 117), ("skeleton-bomber", "soul", 118),
                           ("lightning-orb", "spell", 26)):
        it = itemslots.parse_block([{"id": iid, "kind": kind, "tested_index": idx, "blank": True,
                                     "text": {"en": ["X", "x"]}}])[0]
        it["uuid"] = identity.migrate_item(cotm, kind, iid)
        items.append(it)
    want = {it["uuid"]: (it["kind"], it["tested_index"]) for it in items}
    s = itemslots.assign({}, [(cotm, "cotm-enemies", items)], {"soul": set(range(90))})
    check(s.at == want and not s.errors and s.changed, "an empty registry: each at its pinned index (116-118, 26)")
    s2 = itemslots.assign(s.registry, [(cotm, "cotm-enemies", items)], {"soul": set(range(90)) | {116, 117, 118}})
    check(s2.at == want and not s2.notes and not s2.changed,
          "a table already there (the compiled build's kit package) never moves them; the same numbers next start")
    other = parsed({"id": "soul", "kind": "soul", "tested_index": 116, "blank": True, "text": {"en": ["S", "s"]}},
                   mod="souls")
    ou = IU("souls", "soul", "soul")
    for reg in ({}, {"soul": {ou: 116}}):
        s3 = itemslots.assign(reg, [W("souls", other), (cotm, "cotm-enemies", items)], {"soul": set(range(90))})
        check(s3.at[ou][1] not in (116, 117, 118) and s3.at[items[0]["uuid"]] == ("soul", 116) and
              list(s3.registry["soul"].values()).count(116) == 1,
              "another mod's soul tested at 116%s moves; the pin's item gets 116" % (" (in the registry)" if reg else ""))
    thief = [dict(items[0])]
    s4 = itemslots.assign({}, [W("thief", thief)], {"soul": set(range(90))})
    check(s4.at[items[0]["uuid"]][1] != 116, "another mod's item tested at 116 never takes the pin (not its mod's)")


def test_cotm_switch():
    """Switching the CotM enemies mod between its compiled (pinned) and scripted (own-pin items) builds, back and forth,
    never blocks a start: the registry file keeps the scripted items' entries at 116-118 / 26 while the compiled mod
    runs, and the numbering the save check builds (saveremap.current_numbers) holds each number once."""
    print("-- switching the CotM enemies between the pinned and the own-pin build")
    from hodlib import saveremap
    cotm = itemslots._COTM
    items = []
    for iid, kind, idx in (("poison-worm", "soul", 116), ("cerberus", "soul", 117), ("skeleton-bomber", "soul", 118),
                           ("lightning-orb", "spell", 26)):
        it = itemslots.parse_block([{"id": iid, "kind": kind, "tested_index": idx, "blank": True,
                                     "text": {"en": ["X", "x"]}}])[0]
        it["uuid"] = identity.migrate_item(cotm, kind, iid)
        items.append(it)
    want = {it["uuid"]: (it["kind"], it["tested_index"]) for it in items}
    tmp = tempfile.mkdtemp(prefix="islots_sw_")
    try:
        path = os.path.join(tmp, "item_slots.json")
        taken = {"soul": set(range(90))}
        s = itemslots.assign(itemslots.load_registry(path), [(cotm, "cotm-enemies", items)], taken)
        itemslots.save_registry(path, s.registry)
        check(s.at == want, "scripted build: the items at their pinned numbers")
        for round_no in (1, 2):
            c = itemslots.assign(itemslots.load_registry(path), [(cotm, "cotm-enemies", [])], taken)   # (compiled: no items)
            itemslots.save_registry(path, c.registry)
            try:
                cur = saveremap.current_numbers(c.registry)
                numbers = [n for kind in ("soul", "spell") for n in cur.get(kind, {}).values()]
                once = all(numbers.count(n) == 1 for n in (116, 117, 118, 26))
            except saveremap.RemapError as e:
                cur, once = str(e), False
            check(not c.errors and once, "compiled build again (round %d): no refusal, each pinned number held once (%s)" % (
                round_no, "" if once else cur))
            s = itemslots.assign(itemslots.load_registry(path), [(cotm, "cotm-enemies", items)], taken)
            itemslots.save_registry(path, s.registry)
            cur = saveremap.current_numbers(s.registry)
            check(s.at == want and not s.errors and cur["soul"][items[0]["uuid"]] == 116,
                  "scripted build again (round %d): the items at their pinned numbers" % round_no)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def mart_row(mask=0x10):
    r = bytearray(60)
    struct.pack_into(">I", r, 0x2C - 4, mask)
    return bytes(r)


def mart_table(n):
    return b"MART" + struct.pack(">III", 1, n, 0) + bytes(4) + b"".join(mart_row() for _ in range(n))


def test_martial():
    print("-- martial arts (a base-only kind: appended to the base table)")
    tmp = tempfile.mkdtemp(prefix="islots_")
    try:
        gd, root = tree(tmp)
        open(os.path.join(gd, "data", "player", "martialartsset.dat"), "wb").write(mart_table(11))
        for lang in itemslots.LANGS:
            open(os.path.join(gd, "data", "text", "textres_%s.txrc" % lang), "wb").write(
                bank({13: ["A", "B", "C"], 14: ["a", "b"]}))
        art = parsed({"id": "kick", "kind": "martial", "tested_index": 11, "from": "data/player/martialartsset.dat",
                      "from_sha256": sha(mart_table(11)), "row": 1, "check": [[0x2C, "u32", 0x10]],
                      "set": [[0x2C, "u32", 0x1000]], "text": {"en": ["Kick", "A kick."]}}, mod="kicks")
        KU = IU("kicks", "kick", "martial")
        st = hodmod.Stack(gd, None, root)
        s = itemslots.assign({}, [W("kicks", art)], {})
        check(s.at[KU] == ("martial", 12), "tested at 11 (Nathan's Tackle, pinned): gets 12")
        itemslots.plan_hosts(s, st, (), new_folders=False)
        check([(g["kind"], g["first"], g["host"]) for g in s.segments] == [("martial", 12, itemslots.BASE)] and
              not s.errors, "its host is the base game")
        files = itemslots.build(s, st.get)
        t = files["data/player/martialartsset.dat"]
        check(struct.unpack_from(">III", t, 4) == (1, 13, 0) and len(t) == 20 + 13 * 60 and t[:20 + 11 * 60] ==
              mart_table(11)[:8] + struct.pack(">I", 13) + mart_table(11)[12:],
              "Nathan off: the base table's 11 rows kept, a placeholder at 11, the art at 12 (count 13)")
        rec = lambda i: t[20 + i * 60:20 + (i + 1) * 60]   # noqa: E731
        check(struct.unpack_from(">II", rec(12), 0) == (3, 3) and struct.unpack_from(">I", rec(12), 0x28)[0] == 0x1000
              and struct.unpack_from(">I", rec(11), 0x28)[0] == 0 and struct.unpack_from(">I", rec(11), 0)[0] == 4,
              "the art's text 3 (the base groups' end) and its mask; the placeholder masked 0, text 4")
        g = txrc.read(files["data/text/textres_en.txrc"])[1][0]
        check(g[13] == ["A", "B", "C", "Kick", "Unused slot"] and g[14][2:] == ["", "A kick.", list(itemslots.PLACEHOLDER)[1]],
              "the base bank: the shorter group padded, the art's strings at its end")
        ov = itemslots.step_overlays(files)
        check(all(not o["new"] for o in ov) and itemslots.composes("data/player/martialartsset.dat") and
              not itemslots.composes("dlc:01/data/item/glyphset_dlc01.dat"),
              "the step's base table and banks compose on the mods' files (not new files)")
        st.commit("nathan", {"plan": {"files": {"data/player/martialartsset.dat": mart_table(12)}}})
        s2 = itemslots.assign(s.registry, [W("kicks", art)], {"martial": {11}})
        itemslots.plan_hosts(s2, st, (), new_folders=False)
        t2 = itemslots.build(s2, st.get)["data/player/martialartsset.dat"]
        check(struct.unpack_from(">I", t2, 8)[0] == 13 and t2[:20 + 12 * 60] == mart_table(12)[:8] +
              struct.pack(">I", 13) + mart_table(12)[12:], "Nathan's Tackle appended first: the art follows at 12")
        st.commit("greedy", {"plan": {"files": {"data/player/martialartsset.dat": mart_table(13)}}})
        raises(lambda: itemslots.build(s2, st.get), "a mod that appends a row at 12 itself: the step can't",
               "already has 13 rows")
        s3 = itemslots.assign(s.registry, [W("kicks", art), W("more", parsed(
            {"id": "chop", "kind": "martial", "tested_index": 14, "blank": True, "text": {"en": ["Chop", "c"]}},
            mod="more"))], {"martial": {11, 13}})
        itemslots.plan_hosts(s3, hodmod.Stack(gd, None, root), (), new_folders=False)
        check(s3.at[KU] == ("martial", 12) and "a row another mod fixes" in s3.errors.get(MU("more"), ""),
              "a run split by another mod's fixed row: the second run's mod can't be on")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_assign():
    print("-- the registry and one start's numbers")
    g = parsed(glyph("refectio"), glyph("arma-custos", 9))
    s = itemslots.assign({}, [W("glyphs", g)], {"glyph": set(range(8))})
    check(s.at == {REFECTIO: ("glyph", 8), ARMA: ("glyph", 9)} and s.changed and s.owner[REFECTIO] == GLYPHS_MOD,
          "the glyphs mod gets 8 and 9 (the seed, by its items' uuids); owner the mod's uuid")
    check(s.info(REFECTIO)["uuid"] == REFECTIO and s.info(REFECTIO)["id"] == 0x80D + 8, "info gives the uuid too")
    other = parsed(glyph("ignis-plus", 8), mod="other")
    IG = IU("other", "ignis-plus")
    s = itemslots.assign({}, [W("other", other), W("glyphs", g)], {"glyph": set(range(8))})
    check(s.at[REFECTIO] == ("glyph", 8) and s.at[IG] == ("glyph", 10),
          "a mod above the glyphs mod that was also tested at 8 gets the next free one (the seed keeps 8 and 9)")
    reg = s.registry
    check(set(reg["glyph"]) == {REFECTIO, ARMA, IG}, "the registry is keyed by item uuid")
    s2 = itemslots.assign(reg, [W("glyphs", g), W("other", other)], {"glyph": set(range(8))})
    check(s2.at == s.at and not s2.changed, "the same numbers next start, whatever the order")
    s3 = itemslots.assign(reg, [W("other", other)], {"glyph": set(range(8))})
    check(s3.at == {IG: ("glyph", 10)} and REFECTIO in s3.registry["glyph"],
          "a mod turned off keeps its numbers in the registry")
    s4 = itemslots.assign(reg, [W("other", other)], {"glyph": set(range(8)) | {10}})
    check(s4.at[IG] == ("glyph", 11) and "moved from index 10" in s4.notes[MU("other")][0],
          "a number another table now has: moved, with a note (notes by mod uuid)")
    renamed = parsed(glyph("ignis-plus", 8, name="Ignis Maximus"), mod="other")
    check(itemslots.assign(reg, [(MU("other"), "other-renamed", renamed)], {"glyph": set(range(8))}).at[IG] ==
          ("glyph", 10), "a renamed mod id with the same uuids keeps its numbers (names are display text)")
    souls = parsed({"id": "card", "kind": "soul", "tested_index": 95, "blank": True, "text": {"en": ["C", "c"]}},
                   mod="cards")
    s5 = itemslots.assign({}, [W("cards", souls)], {"soul": set(range(90))})
    check(s5.at[IU("cards", "card", "soul")] == ("soul", 119),
          "souls start above Nathan's and the CotM enemies' pinned ones")
    gone = [identity.migrate_item(MU("gone"), "glyph", "x%d" % i) for i in range(10, 100)]
    full = {"glyph": {u: i for u, i in zip(gone, range(10, 100))}}
    owners = {u: MU("gone") for u in gone}
    s6 = itemslots.assign(full, [W("other", other)], {"glyph": set(range(8))}, live=[GLYPHS_MOD, MU("other")],
                          owners=owners)
    check(s6.at[IG] == ("glyph", 10) and gone[0] not in s6.registry["glyph"],
          "a full kind reuses the entries of items whose mod (the catalog's owner) is no longer in the loader")
    s7 = itemslots.assign(full, [W("other", other)], {"glyph": set(range(8))},
                          live=[MU("gone"), MU("other"), GLYPHS_MOD], owners=owners)
    check("no free glyph index" in s7.errors.get(MU("other"), ""),
          "a full kind with no dead entries: the mod can't be on (errors by mod uuid)")
    s7b = itemslots.assign(full, [W("other", other)], {"glyph": set(range(8))},
                           live=[MU("gone"), MU("other"), GLYPHS_MOD])
    check(s7b.at[IG] == ("glyph", 10), "an item whose owner the catalog doesn't know counts as gone")
    fork = parsed(glyph("ignis-plus", 8), mod="other")   # (a copy of "other" under a new mod UUID: same item UUID)
    for it in fork:
        it["uuid"] = IG
    s9 = itemslots.assign(reg, [W("other", other), W("fork", fork)], {"glyph": set(range(8))})
    check(s9.at[IG] == ("glyph", 10) and s9.owner[IG] == MU("other") and MU("other") not in s9.errors and
          "is also in other (one item, two mods" in s9.errors.get(MU("fork"), ""),
          "two mods with one item UUID: the later one is refused, the first keeps its item and number")
    s9b = itemslots.assign(reg, [W("fork", fork), W("other", other)], {"glyph": set(range(8))})
    check(s9b.owner[IG] == MU("fork") and "is also in fork" in s9b.errors.get(MU("other"), ""),
          "two mods with one item UUID: whichever is first in the loader's order keeps it")
    test_fixed()
    s8 = itemslots.assign({}, [W("cards", souls)], {"soul": set(range(90))})
    check(s8.registry == s5.registry, "assign is the same from the same state (scans don't write)")
    moved = itemslots.assign({"glyph": {REFECTIO: 12, ARMA: 13}}, [W("glyphs", g)], {"glyph": set(range(8))})
    check(moved.at == {REFECTIO: ("glyph", 12), ARMA: ("glyph", 13)} and not moved.changed,
          "a registry that numbers the glyphs elsewhere (12/13) keeps that: a seed never displaces an entry")
    sat = itemslots.assign({"glyph": {IG: 8}}, [W("glyphs", g)], {"glyph": set(range(8))})
    check(sat.at[ARMA] == ("glyph", 9) and sat.at[REFECTIO] == ("glyph", 10) and sat.registry["glyph"][IG] == 8,
          "a seed whose number is held is not added there (Refectio gets a free number; Arma Custos its seed)")


def test_registry():
    print("-- the registry file: v2, v1 migration, pins")
    tmp = tempfile.mkdtemp(prefix="islots_")
    try:
        path = os.path.join(tmp, "item_slots.json")
        check(itemslots.load_registry(path) == {} and not itemslots.load_registry(path).migrated, "no file: empty")
        json.dump({"version": 1, "glyph": {"glyphs/refectio": 12, "glyphs/arma-custos": 13, "other/ignis-plus": 14,
                                           "Bad Key": 15, "dup/x": 12}}, open(path, "w"))
        here = {("glyphs", "glyph", "refectio"): REFECTIO, ("glyphs", "glyph", "arma-custos"): ARMA}
        reg = itemslots.load_registry(path, lambda m, k, i: here.get((m, k, i)) or itemslots.v1_uuid(m, k, i))
        check(reg.migrated and reg["glyph"] == {REFECTIO: 12, ARMA: 13, IU("other", "ignis-plus"): 14},
              "v1 migrates: the loader's stored uuids (bh_proof's 12/13 kept), else v5 of the mod without author; a "
              "bad key and a second key on one index are left out (%s)" % reg)
        s = itemslots.assign(reg, [W("glyphs", parsed(glyph("refectio"), glyph("arma-custos", 9)))],
                             {"glyph": set(range(8))})
        check(s.changed and s.at[REFECTIO] == ("glyph", 12), "a migrated registry is written at the next start")
        itemslots.save_registry(path, s.registry)
        d = json.load(open(path))
        check(d["version"] == 2 and d["glyph"] == {REFECTIO: 12, ARMA: 13, IU("other", "ignis-plus"): 14} and
              d["pins"]["weapon"][itemslots.pin_uuid(itemslots._NATHAN, "weapon", 0x91)] == 0x91,
              "saved as v2 by uuid, with the pins for the record")
        back = itemslots.load_registry(path)
        check(dict(back) == {"glyph": d["glyph"]} and not back.migrated, "v2 reads back (pins come from PINS)")
        d["glyph"]["not-a-uuid"] = 20
        d["glyph"][REFECTIO.upper()] = 21
        json.dump(d, open(path, "w"))
        check(itemslots.load_registry(path)["glyph"] == {REFECTIO: 12, ARMA: 13, IU("other", "ignis-plus"): 14},
              "v2: a key that isn't a uuid is left out; one uuid twice (another case) keeps its first index")
        json.dump({"version": 3, "glyph": {REFECTIO: 12}}, open(path, "w"))
        check(itemslots.load_registry(path) == {}, "a newer version is not read")
        json.dump({"version": 1, "glyph": {"glyphs/refectio": 12}}, open(path, "w"))
        identity.LEGACY_NAMES = False
        try:
            check(itemslots.load_registry(path).get("glyph") == {}, "legacy names off: a v1 key can't migrate by name")
        finally:
            identity.LEGACY_NAMES = True
        pins = itemslots.pins()
        check(sum(len(v) for v in pins.values()) == 3 + 1 + 2 + 1 and set(pins["soul"].values()) == {116, 117, 118}
              and set(pins["spell"].values()) == {26} and set(pins["weapon"].values()) == {0x91, 0x92} and
              set(pins["martial"].values()) == {11},
              "pins: the CotM souls and spell, Nathan's whip rows, Nathan's Tackle (his cards are fixed items; Shield "
              "Rod's weapon is an item now)")
        check(itemslots.pin_uuid(itemslots._SHIELD_ROD, "weapon", 0xA0) == "4b6120db-1d93-5c1e-84a0-19c325bbeaef",
              "a pin's uuid is v5(mod uuid, pin/<kind>/<index>) (value fixed)")
        fixed = {k: {i for _m, kd, i in itemslots.FIXED.values() if kd == k} for k in itemslots.KINDS}
        check(all(itemslots.LEGACY[k] == set(pins.get(k, {}).values()) | fixed[k] for k in itemslots.KINDS) and
              fixed["soul"] == set(range(90, 111)) - {101} and not fixed["weapon"],
              "the pinned and fixed indexes are taken (Nathan's souls 90-110 but the reserved 101)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_former_pins():
    """A mod moved off PINS onto item_slots (audit A3): its item takes over its pin's index and the save follows."""
    print("-- a former pin: the item takes over its index, the save remap renames it")
    from hodlib import saveremap
    tmp = tempfile.mkdtemp(prefix="itemslots_pins_")
    saved = itemslots.PINS, itemslots.LEGACY
    mod, other_mod = itemslots._SHIELD_ROD, "0b0e7a7e-1111-5222-8333-944455556666"
    fp = itemslots.pin_uuid(mod, "weapon", 0xA0)
    rod = {"uuid": "6c1f0e43-2c1d-5a6b-9e0f-0123456789ab", "id": "rod", "kind": "weapon", "tested_index": 0xA0}
    rival = {"uuid": "7d2a1f54-3d2e-5b7c-8f10-123456789abc", "id": "rival", "kind": "weapon", "tested_index": 0xA0}
    try:
        path = os.path.join(tmp, "item_slots.json")
        itemslots.PINS = dict(saved[0], weapon={**saved[0]["weapon"], 0xA0: mod})   # (an older loader's PINS)
        itemslots.save_registry(path, {})   # (the file an older loader wrote: the pin in "pins")
        check(fp in json.load(open(path))["pins"]["weapon"], "the old file lists the pin for the record")
        itemslots.PINS = {k: {i: m for i, m in v.items() if m != mod} for k, v in saved[0].items()}
        itemslots.LEGACY = {k: v - ({0xA0} if k == "weapon" else set()) for k, v in saved[1].items()}
        reg = itemslots.load_registry(path)
        check(reg.former == {"weapon": {fp: 0xA0}} and not reg.get("weapon") and not reg.aliases,
              "a pin PINS no longer has is held (former)")
        nathan_pin = itemslots.pin_uuid(itemslots._NATHAN, "weapon", 0x91)
        clash = dict(json.load(open(path)), version=2)
        clash["pins"] = {"weapon": {fp: 0x91, itemslots.pin_uuid(other_mod, "weapon", 0x93): 0x93}}
        clash["weapon"] = {rival["uuid"]: 0x93}
        json.dump(clash, open(path + ".2", "w"))
        r2 = itemslots.load_registry(path + ".2")
        check(not r2.former and nathan_pin in itemslots.pins()["weapon"],
              "a former pin on an index a pin or a registry entry has now is dropped")
        s0 = itemslots.assign(reg, [(other_mod, "other", [rival])], {}, live=[other_mod])
        check(s0.at[rival["uuid"]] != ("weapon", 0xA0) and s0.registry.former["weapon"][fp] == 0xA0,
              "while its mod is off, another item can't have the former pin's index")
        s1 = itemslots.assign(reg, [(other_mod, "other", [rival]), (mod, "shield-rod", [rod])], {},
                              live=[other_mod, mod])
        check(s1.at[rod["uuid"]] == ("weapon", 0xA0) and not s1.registry.former["weapon"] and s1.changed and
              s1.aliases == {"weapon": {fp: rod["uuid"]}}, "the mod's item takes over its pin (its tested index)")
        stranger = dict(rod, uuid="8e3b2065-4e3f-5c8d-9021-23456789abcd")
        s2 = itemslots.assign(reg, [(other_mod, "other", [stranger])], {}, live=[other_mod])
        check(s2.at[stranger["uuid"]] != ("weapon", 0xA0) and not s2.aliases,
              "another mod's item at the same tested index does not take it over")
        moved = dict(rod, tested_index=0xA1)
        s3 = itemslots.assign(reg, [(mod, "shield-rod", [moved])], {}, live=[mod])
        check(s3.registry.former["weapon"].get(fp) == 0xA0 and not s3.aliases and
              s3.at[moved["uuid"]] != ("weapon", 0xA0),
              "an item made with another index leaves the pin alone")
        full = {i for i in range(itemslots.KINDS["weapon"].official, itemslots.KINDS["weapon"].count) if i != 0xA0}
        s5 = itemslots.assign(reg, [(other_mod, "other", [rival])], {"weapon": full}, live=[other_mod])
        check(rival["uuid"] not in s5.at and s5.registry.former["weapon"][fp] == 0xA0,
              "a full kind does not reuse a held former pin")
        itemslots.save_registry(path, s0.registry)
        check(itemslots.load_registry(path).former == {"weapon": {fp: 0xA0}},
              "a former pin still held is written back (pins) and read again")
        itemslots.save_registry(path, s1.registry)
        back = itemslots.load_registry(path)
        check(back["weapon"] == {rod["uuid"]: 0xA0, rival["uuid"]: s1.at[rival["uuid"]][1]} and
              back.aliases == {"weapon": {fp: rod["uuid"]}}, "the takeover is kept (former_pins) and read back")
        s4 = itemslots.assign(back, [(mod, "shield-rod", [rod])], {}, live=[mod])
        check(s4.at[rod["uuid"]] == ("weapon", 0xA0) and not s4.changed and s4.aliases == back.aliases,
              "the next start keeps it, with the alias")
        old = {"weapon": {fp: 0xA0}, "chapter": {}}
        now = saveremap.current_numbers(back, {})
        renamed = saveremap.rename(old, back.aliases)
        check(renamed["weapon"] == {rod["uuid"]: 0xA0} and old["weapon"] == {fp: 0xA0},
              "rename files the save's pin entry under the item (a copy)")
        check(not saveremap.plan(old, now, saveremap.fixed_numbers()).moves.get("weapon") and
              0xA0 in saveremap.plan(old, now, saveremap.fixed_numbers()).clear.get("weapon", set()),
              "without the alias the save's rod would be cleared")
        p2 = saveremap.plan(renamed, now, saveremap.fixed_numbers())
        check(not p2.moves.get("weapon") and 0xA0 not in p2.clear.get("weapon", set()),
              "with it the save's rod is left as it is")
        check(saveremap.rename({"weapon": {fp: 0xA0, rod["uuid"]: 0xA3}}, back.aliases)["weapon"] ==
              {fp: 0xA0, rod["uuid"]: 0xA3}, "an item the save already has is not overwritten")
    finally:
        itemslots.PINS, itemslots.LEGACY = saved
        shutil.rmtree(tmp, ignore_errors=True)


def stack_of(tmp, **kw):
    gd, root = tree(tmp, **kw)
    return hodmod.Stack(gd, None, root), gd, root


def table(files, kind, host):
    b = files[itemslots.table_target(kind, host)]
    k = itemslots.KINDS[kind]
    _v, count, first, w5 = struct.unpack_from(">IIII", b, 4)
    return first, [b[20 + i * k.size:20 + (i + 1) * k.size] for i in range(count)], w5


def test_files():
    print("-- segments, hosts, tables and text")
    tmp = tempfile.mkdtemp(prefix="islots_")
    try:
        st, gd, root = stack_of(tmp, text01={13: ["Old soul"], 14: ["Old soul.", "Extra desc."]})
        g = parsed(glyph("refectio", name="Refectio"), glyph("arma-custos", 9, name="Arma Custos"))
        cards = parsed({"id": "bat", "kind": "soul", "tested_index": 119, "from": "data/player/soulset.dat",
                        "from_sha256": sha(SOULS), "row": 1, "fill": [[4, 60, 0]],
                        "set": [[0x0C, "u32", 2], [62, "u16", 1]], "text": {"en": ["Bat Card", "A bat."]}}, mod="fam")
        s = itemslots.assign({}, [W("glyphs", g), W("fam", cards)], {"glyph": set(range(8)), "soul": set(range(2))})
        itemslots.plan_hosts(s, st, (), new_folders=False)
        check([(x["kind"], x["first"], x["last"], x["host"]) for x in s.segments] == [("soul", 119, 119, 1),
                                                                                       ("glyph", 8, 9, 1)],
              "one segment a kind; package 01 holds both (02 has a glyph table, 07 too)")
        files = itemslots.build(s, st.get)
        first, rows, w5 = table(files, "glyph", 1)
        check(first == 8 and len(rows) == 2 and w5 == 0, "the glyph table: 8 and 9, the header's fifth word 0")
        g13 = txrc.read(files[itemslots.bank_target(1, "en")])[1][0]
        check(g13[13] == ["Old soul", "", "Bat Card", "Refectio", "Arma Custos"] and
              g13[14] == ["Old soul.", "Extra desc.", "A bat.", "It does things.", "It does things."],
              "the text: the shorter group padded, souls first then glyphs, one index for a name and its description")
        check([struct.unpack_from(">II", r, 0) for r in rows] == [(3, 3), (4, 4)] and
              struct.unpack_from(">I", rows[0], 0x2A)[0] == 0x20 and struct.unpack_from(">H", rows[0], 0x24)[0] == 40,
              "the rows: their text indexes, the mask kept, the set field")
        check(struct.unpack_from(">I", rows[0], 58)[0] == 3, "a record's last word is its source's (Luminatio's 3)")
        _f, srow, _w = table(files, "soul", 1)
        check(struct.unpack_from(">III", srow[0], 0) == (2, 2, 2) and struct.unpack_from(">H", srow[0], 58)[0] == 1,
              "the soul: text 2, mask 2, its rarity in the record's last word")
        de = txrc.read(files[itemslots.bank_target(1, "de")])[1][0]
        check(de[13][-1] == "Arma Custos", "every language's bank gets the strings")
        # placeholders: a mod that is off between two that are on
        reg = {"glyph": {IU("a", "one"): 8, IU("b", "two"): 9, IU("c", "three"): 10}}
        mods = [W("a", parsed(glyph("one"), mod="a")), W("c", parsed(glyph("three", 10), mod="c"))]
        s = itemslots.assign(reg, mods, {"glyph": set(range(8))})
        itemslots.plan_hosts(s, st, ())
        files = itemslots.build(s, st.get)
        first, rows, _w = table(files, "glyph", 1)
        names = txrc.read(files[itemslots.bank_target(1, "en")])[1][0][13]
        mid = struct.unpack_from(">I", rows[1], 0)[0]
        check(first == 8 and len(rows) == 3 and struct.unpack_from(">I", rows[1], 0x2A)[0] == 0 and
              names[mid] == itemslots.PLACEHOLDER[0], "the slot of a mod that is off: a placeholder (mask 0, its text)")
        # hosts
        s = itemslots.assign({}, [W("glyphs", g)], {"glyph": set(range(8))})
        itemslots.plan_hosts(s, st, {"dlc:01/data/item/glyphset_dlc01.dat"})
        check("no installed official DLC package can hold its glyph table" in s.errors.get(GLYPHS_MOD, ""),
              "a host whose table another mod makes is ruled out (and none is left)")
        st2, _g, _r = stack_of(os.path.join(tmp, "b"), item01=False)
        s = itemslots.assign({}, [W("glyphs", g)], {"glyph": set(range(8))})
        itemslots.plan_hosts(s, st2, ())
        check(GLYPHS_MOD in s.errors and "adds new folders" in s.errors[GLYPHS_MOD],
              "package 01 without data/item: no host unless the proxy adds folders")
        s = itemslots.assign({}, [W("glyphs", g)], {"glyph": set(range(8))})
        itemslots.plan_hosts(s, st2, (), new_folders=True)
        check(s.segments[0]["host"] == 1 and not s.errors, "with new folders: package 01")
        # a segment split by a taken index needs two hosts
        reg = {"glyph": {IU("a", "one"): 8, IU("c", "three"): 11}}
        s = itemslots.assign(reg, [W("a", parsed(glyph("one"), mod="a")), W("c", parsed(glyph("three", 11), mod="c"))],
                             {"glyph": set(range(8)) | {10}})
        itemslots.plan_hosts(s, st, ())
        check([(x["first"], x["last"]) for x in s.segments] == [(8, 8), (11, 11)] and MU("c") in s.errors,
              "a taken index between two items splits the table; with one host left the second mod can't be on")
        tables = itemslots.disk_tables(root)
        check(set(tables["glyph"]) == {5, 7}, "the tables on disk: Globus's 5, Luminatio's 7")
        check(itemslots.declared_tables({"overlays": [{"target": "dlc:02/data/item/weaponset_dlc02.dat", "build": {
            "kind": "table-row", "params": {"magic": "WEPN", "first": 160, "rows": [{}]}}}]}, "rod") ==
            [("weapon", 160, 1, "dlc:02/data/item/weaponset_dlc02.dat")], "an old-style mod's own table is taken")

        def host_mod(first, n=1):   # (a package's weapon table, as a parsed host table-row gives it)
            return {"packages": [{"id": "pkg", "make": {"data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": {
                "magic": "WEPN", "first": first, "rows": [{}] * n}}}}]}
        cl = itemslots.table_clashes([("u1", "One", host_mod(200)), ("u2", "Two", host_mod(201)),
                                      ("u3", "Three", host_mod(200)), ("u4", "Four", host_mod(201, 2))])
        check(set(cl) == {"u3", "u4"} and "weapon index 200" in cl["u3"] and "One's" in cl["u3"] and
              "index 201" in cl["u4"] and "Two's" in cl["u4"],
              "two host mods with one weapon index: the lower one in the order can't be on, naming the other (%s)" % cl)
        cl = itemslots.table_clashes([("u1", "One", host_mod(200)), ("u2", "Two", host_mod(200)),
                                      ("u3", "Three", host_mod(200, 2))])
        check(set(cl) == {"u2", "u3"} and "One's" in cl["u3"],
              "a refused mod's indexes are not taken: the next clash names the mod that keeps them")
        check(itemslots.table_clashes([("u1", "One", host_mod(200)), ("u2", "Two", {"overlays": []})]) == {},
              "no clash without a shared index")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def weapon_table(mask=1, shop_class=1, price=500):
    """A base weapon table with one sold row (game record: mask +0x34, price +48, shop class +146)."""
    r = bytearray(150)
    struct.pack_into(">I", r, 0x34, mask)
    struct.pack_into(">I", r, 48, price)
    struct.pack_into(">H", r, 146, shop_class)
    return b"WEPN" + struct.pack(">IIII", 3, 1, 0, 0) + bytes(r)   # (records from +20, as the game's tables)


def sword(iid="sword", tested=200, **kw):
    return dict({"id": iid, "kind": "weapon", "tested_index": tested, "from": "data/player/weaponset.dat",
                 "from_sha256": sha(weapon_table()), "row": 0, "text": {"en": [iid.title(), "Sharp."]}}, **kw)


def rec_shop(rec, kind):
    """(shop class, price) of a game record of the kind (SHOP_RE §2.1: the table-row offsets - 4)."""
    cls, price = itemslots.SHOP[kind]
    return struct.unpack_from(">H", rec, cls - 4)[0], struct.unpack_from(">I", rec, price - 4)[0]


def test_shop():
    print("-- the lobby shop (SHOP_RE §6.1)")
    check(itemslots.SHOP == {"weapon": (150, 52), "armor": (78, 70), "subweapon": (70, 30), "consumable": (58, 48)},
          "the shop fields: SHOP_RE §2.1's game offsets + 4 (the table-row layout)")
    for kind, (cls, price) in itemslots.SHOP.items():
        size = itemslots.KINDS[kind].size
        check(cls + 2 <= size + 4 and price + 4 <= size + 4, "%s: both fields inside the row" % kind)
    read = {"data/player/weaponset.dat": weapon_table()}.get
    b = parsed(sword(shop={"price": 1200}), sword("axe", 201, shop={"price": 9, "unlock": "unlock"}), sword("dirk", 202))
    check(b[0]["shop"] == {"price": 1200, "class": 1} and b[1]["shop"] == {"price": 9, "class": 2} and b[2]["shop"] is None,
          "shop: price, unlock \"always\" (class 1, the default) or \"unlock\" (class 2); none without the key")
    check(rec_shop(itemslots.item_row(read, b[0]), "weapon") == (1, 1200), "a sold weapon: class 1 and its price")
    check(rec_shop(itemslots.item_row(read, b[1]), "weapon") == (2, 9), "an unlock weapon: class 2")
    check(rec_shop(itemslots.item_row(read, b[2]), "weapon") == (0, 500),
          "no shop key: class 0 though its source row is sold (the price is left alone)")
    pot = {"id": "pot", "kind": "consumable", "tested_index": 70, "blank": True, "text": {"en": ["Pot", "p"]}}
    check(rec_shop(itemslots.item_row(read, parsed(dict(pot, shop={"price": 120}))[0]), "consumable") == (1, 120),
          "a blank consumable sold for 120 (no mask field: anyone)")
    for kind, ti in (("armor", 300), ("subweapon", 30)):
        it = {"id": "x", "kind": kind, "tested_index": ti, "blank": True, "text": {"en": ["X", "x"]},
              "shop": {"price": 77}}
        mask = itemslots.KINDS[kind].mask
        raises(lambda: parsed(it), "a sold blank %s with mask 0" % kind, "character mask (+0x%X) is 0" % mask)
        it["set"] = [[mask, "u32", 3]]
        check(rec_shop(itemslots.item_row(read, parsed(it)[0]), kind) == (1, 77), "a sold %s" % kind)
    raises(lambda: parsed(dict(pot, shop={"price": 0})), "a price of 0", "price is a whole number")
    raises(lambda: parsed(dict(pot, shop={"price": 100000000})), "a price over the gold cap", "99999999")
    raises(lambda: parsed(dict(pot, shop={"price": True})), "a price that is a bool", "price")
    raises(lambda: parsed(dict(pot, shop={"price": 5, "unlock": "never"})), "an unknown unlock", "unlock is")
    raises(lambda: parsed(dict(pot, shop={"price": 5, "unlock": []})), "an unlock that isn't text", "unlock is")
    raises(lambda: parsed(dict(pot, shop={"price": 5, "stock": 3})), "an unknown shop key", "shop is {")
    raises(lambda: parsed(dict(pot, shop=120)), "shop that isn't an object", "shop is {")
    raises(lambda: parsed(glyph("g", shop={"price": 5})), "a sold glyph (no price field: free)", "no price field")
    raises(lambda: parsed({"id": "s", "kind": "soul", "tested_index": 120, "blank": True, "text": {"en": ["S", "s"]},
                           "shop": {"price": 5}}), "a sold soul", "never sells souls")
    raises(lambda: parsed({"id": "s", "kind": "special", "tested_index": 20, "blank": True, "text": {"en": ["S", "s"]},
                           "shop": {"price": 5}}), "a sold special item", "never sells special")
    raises(lambda: parsed({"id": "s", "kind": "martial", "tested_index": 20, "blank": True, "text": {"en": ["S", "s"]},
                           "shop": {"price": 5}}), "a sold martial art", "base table only")
    raises(lambda: parsed(dict(pot, set=[[58, "u16", 1]])), "a set on the shop class (no shop key)", "shop class")
    raises(lambda: parsed(dict(pot, set=[[57, "u16", 1]])), "a set overlapping the shop class", "shop class")
    raises(lambda: parsed(dict(pot, set=[[48, "u32", 9]], shop={"price": 5})), "a set on the price with shop",
           "shop price")
    check(parsed(dict(pot, set=[[48, "u32", 9]]))[0]["set"] == [[48, "u32", 9]], "a set on the price without shop")
    raises(lambda: parsed({"id": "a", "kind": "armor", "tested_index": 300, "blank": True, "text": {"en": ["A", "a"]},
                           "shop": {"price": 5}}), "a sold blank armour with mask 0 (refused when read)", "mask")
    raises(lambda: itemslots.item_row({"data/player/weaponset.dat": weapon_table(mask=0)}.get,
                                      parsed(sword(shop={"price": 5}))[0]),
           "a sold weapon copied from a row with mask 0 (refused when made)", "no character can use it")
    tmp = tempfile.mkdtemp(prefix="islots_")
    try:   # (the step's table: a sold item, an unsold one, and the placeholder between them never sold)
        st, gd, _root = stack_of(tmp)
        open(os.path.join(gd, "data", "player", "weaponset.dat"), "wb").write(weapon_table())
        reg = {"weapon": {IU("w", "sword", "weapon"): 200, IU("off", "gone", "weapon"): 201,
                          IU("w", "dirk", "weapon"): 202}}
        s = itemslots.assign(reg, [W("w", parsed(sword(shop={"price": 1200}), sword("dirk", 202), mod="w"))],
                             {"weapon": set(range(145))})
        itemslots.plan_hosts(s, st, (), new_folders=False)
        files = itemslots.build(s, st.get)
        first, rows, _w = table(files, "weapon", 1)
        check(first == 200 and [rec_shop(r, "weapon")[0] for r in rows] == [1, 0, 0] and
              rec_shop(rows[0], "weapon")[1] == 1200 and struct.unpack_from(">I", rows[1], 0x34)[0] == 0,
              "the step's weapon table: sold, placeholder (mask 0, class 0), not sold")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    tmp = tempfile.mkdtemp(prefix="islots_")
    try:   # (a subweapon placeholder, now that its mask is known: the first real row with mask 0, never sold)
        st, gd, _root = stack_of(tmp)
        blade = {"id": "blade", "kind": "subweapon", "tested_index": 30, "blank": True, "shop": {"price": 40},
                 "set": [[0x22, "u32", 0x200], [0x10, "u16", 7]], "text": {"en": ["Blade", "b"]}}
        reg = {"subweapon": {IU("sw", "blade", "subweapon"): 20, IU("off", "gone", "subweapon"): 21,
                             IU("sw", "knife", "subweapon"): 22}}
        knife = dict(blade, id="knife", tested_index=32)
        del knife["shop"]
        s = itemslots.assign(reg, [W("sw", parsed(blade, knife, mod="sw"))],
                             {"subweapon": set(range(20))})
        itemslots.plan_hosts(s, st, (), new_folders=False)
        first, rows, _w = table(itemslots.build(s, st.get), "subweapon", 1)
        m = [struct.unpack_from(">I", r, 0x22 - 4)[0] for r in rows]
        check(first == 20 and m == [0x200, 0, 0x200] and [rec_shop(r, "subweapon")[0] for r in rows] == [1, 0, 0] and
              struct.unpack_from(">H", rows[1], 0x10 - 4)[0] == 7,
              "the step's subweapon table: sold, placeholder (a copy with mask 0, class 0), not sold (%s)" % m)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    swt = os.path.join(gamefiles.DATA, "player", "subweaponset.dat")
    if os.path.exists(swt):   # (the game's own rows: character masks at +0x22, as sub_823C98B0 reads record +30)
        b = open(swt, "rb").read()
        k = itemslots.KINDS["subweapon"]
        n = struct.unpack_from(">I", b, 8)[0]
        ms = {struct.unpack_from(">I", b, 16 + i * k.size + k.mask)[0] for i in range(n)}
        check(k.mask == 0x22 and ms == {0x21C, 0x1C, 0x4}, "the game's subweaponset.dat masks at +0x22: %s" %
              sorted(hex(x) for x in ms))


EXE = gamefiles.TEST_EXE


def mod(mid, items, chest=None, settings=None, behaviour=None, files=None, **kw):
    m = {"format": "hodmod", "format_version": 1, "id": mid, "version": 1, "title": mid.title(),
         "needs": ["item-slots"], "item_slots": items}
    if behaviour:
        m.update(gamefiles.old_builds())
    if chest:
        m["needs"] += ["file-overlay", "table-edit"]
        m["overlays"] = [chest]
    if behaviour:
        m["needs"].append("behaviour")
        m["behaviour"] = behaviour
    m.update(kw)
    return hodmod.Patch(hodmod.build_patch(stamp(m), files or {}))


def chest_overlay(read, add, tested_add):
    tgt = "dlc:01/data/stage/stage00_04_set.dat"
    p = recipes.parse("chest-items", {"style": 4, "expect_chests": 1, "add": tested_add})
    before = read(tgt)
    after = recipes.run("chest-items", p, read, before, before)
    return {"id": "chest", "target": tgt, "expect_sha256": sha(before), "sha256": sha(after),
            "build": {"kind": "chest-items", "params": {"style": 4, "expect_chests": 1, "add": add}}}


def chest_items(b):
    sf = stage.SetFile.parse(b)
    g = [x for x in sf.gimmicks if x.name == "treasureBox"][0]
    return [struct.unpack_from(">HHI", g.params, 16 + k)[:2] for k in range(0, len(g.params) - 16, 8)]


def test_patch():
    print("-- references in a mod's recipes, settings and behaviour rows")
    tmp = tempfile.mkdtemp(prefix="islots_")
    try:
        st, gd, root = stack_of(tmp)
        ov = chest_overlay(st.get, [[9, {"item": REFECTIO}, 30]], [[9, 8, 30]])
        p = mod("glyphs", [glyph("refectio")], chest=ov)
        check(p.m["overlays"][0]["raw_params"]["add"][0][1] == {"item": identity.migrate_item(
            p.uuid, "glyph", "refectio")} and
              p.m["overlays"][0]["build"]["params"]["add"][0][1] == 8, "the recipe keeps its raw params (a legacy reference made the item's uuid); parsed with 8")
        RU = p.m["item_slots"][0]["uuid"]
        check(p.m["overlays"][0]["build"]["params"]["add"][0][1] == 8 and RU == identity.migrate_item(
            p.uuid, "glyph", "refectio"), "a mod without uuid: its item migrates under the mod's uuid")
        s = itemslots.assign({"glyph": {RU: 12}}, [(p.uuid, "glyphs", p.m["item_slots"])], {"glyph": set(range(8))})

        def resolve(v, what):
            return s.resolve(v, "glyphs", p.m["item_slots"], what)
        notes = []
        out, _ = hodmod._overlays(p, p.option_values(None), gd, hodmod.Stack(gd, None, root), None, notes,
                                  resolve=resolve)
        made = out["dlc:01/data/stage/stage00_04_set.dat"]
        check((9, 12) in chest_items(made) and (9, 8) not in chest_items(made) and not notes,
              "the chest gets this start's 12; made with the tested 8 first, it matched: no note (%s)" % notes)
        bad = chest_overlay(st.get, [[9, {"item": REFECTIO}, 30]], [[9, 8, 31]])
        p2 = mod("glyphs", [glyph("refectio")], chest=bad)
        notes = []
        hodmod._overlays(p2, p2.option_values(None), gd, hodmod.Stack(gd, None, root), None, notes, resolve=resolve)
        check(any("different from the file tested" in n for n in notes), "a pin that doesn't match is still told")
        # two overlays of one mod on one file: the second's pins are the tested chain's (made with 8), not the served
        tgt = "dlc:01/data/stage/stage00_04_set.dat"
        mid_tested = recipes.run("chest-items", recipes.parse("chest-items", {"style": 4, "expect_chests": 1,
                                                                            "add": [[9, 8, 30]]}), st.get, st.get(tgt),
                                 st.get(tgt))
        p2nd = recipes.parse("chest-items", {"style": 4, "expect_chests": 1, "add": [[6, 3, 10]]})
        final_tested = recipes.run("chest-items", p2nd, st.get, mid_tested, st.get(tgt))
        second = {"id": "chest2", "target": tgt, "expect_sha256": sha(mid_tested), "sha256": sha(final_tested),
                  "build": {"kind": "chest-items", "params": {"style": 4, "expect_chests": 1, "add": [[6, 3, 10]]}}}
        p3 = hodmod.Patch(hodmod.build_patch(stamp({"format": "hodmod", "format_version": 1, "id": "glyphs", "version": 1,
                                              "needs": ["item-slots", "file-overlay", "table-edit"],
                                              "item_slots": [glyph("refectio")], "overlays": [ov, second]}), {}))
        notes = []
        out, _ = hodmod._overlays(p3, p3.option_values(None), gd, hodmod.Stack(gd, None, root), None, notes,
                                  resolve=resolve)
        got = chest_items(out[tgt])
        check(not notes and (9, 12) in got and (6, 3) in got and (9, 8) not in got,
              "a second overlay on the file checks against the tested chain: no note, 12 served (%s)" % notes)
        raises(lambda: mod("glyphs", [glyph("refectio")], chest=dict(ov, build={"kind": "chest-items", "params": {
            "style": 4, "expect_chests": 1, "add": [[9, {"item": IU("other", "x"), "kind": "glyph"}, 30]]}})),
            "a foreign reference in a recipe without tested", "tested")
        raises(lambda: hodmod.Patch(hodmod.build_patch(stamp({"format": "hodmod", "format_version": 1, "id": "x", "version": 1,
                                                        "needs": ["file-overlay"], "item_slots": [glyph("a")]}), {})),
               "items without item-slots in needs", "item-slots")
        # official items in behaviour.items (the game's own, by fixed number)
        check(itemslots.official_info({"official": 7, "kind": "glyph"}, "t") ==
              {"kind": "glyph", "type": 9, "index": 7, "id": 0x80D + 7, "cast": 6, "uuid": None},
              "official_info: glyph 7, no identity")
        for ref, why in (({"official": 8, "kind": "glyph"}, "0-7"), ({"official": 145, "kind": "weapon"}, "0-144"),
                         ({"official": 101, "kind": "soul"}, "0-89"), ({"official": -1, "kind": "weapon"}, "0-144"),
                         ({"official": True, "kind": "weapon"}, "0-144"), ({"official": "3", "kind": "weapon"}, "0-144"),
                         ({"official": 0, "kind": "money"}, "not inventory"), ({"official": 0, "kind": "hearts"}, "not inventory"),
                         ({"official": 0, "kind": "sword"}, "is one of"), ({"official": 0}, "is one of"),
                         ({"official": 0, "kind": "weapon", "as": "id"}, "takes only"),
                         ({"official": 0, "kind": "weapon", "name": 5}, "80 characters")):
            raises(lambda: itemslots.official_info(ref, "t"), "official refused: %s" % ref, why)
        check(not itemslots.is_ref({"official": 5, "kind": "weapon"}) and
              not itemslots.has_refs({"x": {"official": 5, "kind": "weapon"}}), "an official entry is not a reference")
        taken = [(k, i) for k, d in list(itemslots.PINS.items()) + list(itemslots.SEED.items())
                 for i in (d.values() if k in itemslots.SEED else d)]
        taken += [(k, i) for _m, k, i in itemslots.FIXED.values()] + \
                 [(k, i) for k, s_ in itemslots.RESERVED.items() for i in s_]
        check(all(i >= itemslots.KINDS[k].official for k, i in taken) and
              all(0 < itemslots.BASE_COUNT[k] <= itemslots.KINDS[k].official for k in itemslots.KINDS),
              "no pinned, fixed, reserved or seeded number is official; BASE_COUNT covers every kind")
        # behaviour rows and the items data file
        lua = b"local IT = hod.data('items')\n"
        bh = {"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}], "families": ["harmonyrecomp"],
              "rows": [{"item": REFECTIO, "default": "refuse"}],
              "items": {"refectio": {"item": REFECTIO}, "luminatio": {"item": REFECTIO, "kind": "glyph"}}}
        pb = mod("glyphs", [glyph("refectio")], behaviour=bh, files={"files/behaviour/main.lua": lua})
        check(pb.m["behaviour"]["rows"] == [(6, 8, False)], "a row by item: glyph cast kind 6, probed at 8")
        raises(lambda: mod("glyphs", [glyph("refectio")], behaviour=dict(bh, rows=[{"item": {"bogus": 1}}]),
                           files={"files/behaviour/main.lua": lua}), "a row whose item is not a reference", "item is")
        raises(lambda: mod("glyphs", [glyph("refectio")], behaviour=dict(bh, data={"items": "files/behaviour/i.json"}),
                           files={"files/behaviour/main.lua": lua, "files/behaviour/i.json": b"{}"}),
               "a data file named items", "the Mod Loader's")
        raises(lambda: mod("glyphs", [{"id": "pot", "kind": "consumable", "tested_index": 70, "blank": True,
                                       "text": {"en": ["P", "p"]}}],
                           behaviour=dict(bh, rows=[{"item": IU("glyphs", "pot", "consumable")}], items=None) if False else
                           {k: v for k, v in dict(bh, rows=[{"item": IU("glyphs", "pot", "consumable")}]).items() if k != "items"},
                           files={"files/behaviour/main.lua": lua}), "a row for a consumable", "no cast kind")
        exe = gamefiles.TEST_EXE
        if os.path.isfile(exe):
            res = hodmod.check(pb, exe, gd, None, None, root, hodmod.Stack(gd, None, root), None, s)
            check(res["status"] != "incompatible" and res["plan"]["behaviour"]["rows"] == [(6, 12, False)] and
                  res["plan"]["behaviour"]["items"]["refectio"] == {"kind": "glyph", "type": 9, "index": 12,
                                                                    "id": 0x80D + 12, "cast": 6, "uuid": RU},
                  "check(slots=): the row and the items data with this start's 12 (%s)" % res["reason"])
            res = hodmod.check(pb, exe, gd, None, None, root, hodmod.Stack(gd, None, root), None,
                               itemslots.assign({}, [], {}))
            check(res["status"] == "incompatible" and "is not on this start" in res["reason"],
                  "an item that isn't on this start: incompatible (%s)" % res["reason"])

            def official(entries):
                b = {k: v for k, v in dict(bh, items=entries).items() if k != "rows"}
                m = {"format": "hodmod", "format_version": 1, "id": "giver", "version": 1,
                     "needs": ["behaviour"], "behaviour": b}
                m.update(gamefiles.old_builds())
                return hodmod.Patch(hodmod.build_patch(stamp(m), {"files/behaviour/main.lua": lua}))
            po = official({"sword": {"official": 5, "kind": "weapon"}})
            res = hodmod.check(po, exe, gd, None, None, root, hodmod.Stack(gd, None, root), None,
                               itemslots.assign({}, [], {}))
            check(res["status"] != "incompatible" and res["plan"]["behaviour"]["items"] == {"sword": {
                "kind": "weapon", "type": 3, "index": 5, "id": 0x38, "cast": 1, "uuid": None}},
                "official entries only: fits with no item on this start (%s)" % res["reason"])
            empty = os.path.join(tmp, "nodlc")
            os.makedirs(empty, exist_ok=True)
            res = hodmod.check(official({"s": {"official": 140, "kind": "weapon", "name": "Late"}}), exe, gd, None, None,
                               empty, hodmod.Stack(gd, None, empty), None, itemslots.assign({}, [], {}))
            check(res["status"] == "incompatible" and "official DLC weapon 140 (Late)" in res["reason"],
                  "an official DLC item without its DLC: incompatible (%s)" % res["reason"])
            raises(lambda: official({"s": {"official": 145, "kind": "weapon"}}), "an official number past the table",
                   "0-144")
            raises(lambda: official({"s": {"official": 0, "kind": "money"}}), "money as an item", "not inventory")
            block = dict(pb.m["behaviour"], rows=res["plan"]["behaviour"]["rows"] if res["plan"] else [],
                         items_data={"refectio": {"index": 12}})
            out = os.path.join(tmp, "feat")
            behaviourmod.write_mods(out, [("glyphs", block, pb.files, False)])
            txt = open(os.path.join(out, "behaviour", "glyphs", "behaviour.txt")).read()
            got = json.load(open(os.path.join(out, "behaviour", "glyphs", "items.json")))
            check("data items" in txt and got == {"refectio": {"index": 12}}, "write_mods: items.json and its data line")
        else:
            print("(no older PC build here: check(slots=) was skipped)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_scan():
    print("-- the loader's scan: two mods adding glyphs, the registry")
    exe = gamefiles.TEST_EXE
    if not os.path.isfile(exe):
        print("(no older PC build here: the scan test was skipped)")
        return
    tmp = tempfile.mkdtemp(prefix="islots_")
    try:
        st, gd, root = stack_of(tmp)
        mods_dir = os.path.join(tmp, "mods")
        os.makedirs(mods_dir)
        for mid, items in (("alpha", [glyph("first-glyph", 8)]), ("beta", [glyph("second-glyph", 8),
                                                                           glyph("third-glyph", 9)])):
            m = {"format": "hodmod", "format_version": 1, "id": mid, "version": 1, "title": mid.title(),
                 "needs": ["item-slots"], "item_slots": items}
            open(os.path.join(mods_dir, mid + ".hodmod"), "wb").write(hodmod.build_patch(stamp(m), {}))
        store = {"hodmods.json": {"alpha": {"enabled": True, "order": 0}, "beta": {"enabled": True, "order": 1}}}
        data = os.path.join(tmp, "data")
        m = hodmods.Mods(mods_dir, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                         lambda c: gd, lambda c: root, lambda c: [])
        hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
        hodmods.Mods.redirects_new_folders = classmethod(lambda cls: False)
        mods, stack = m.scan({"exe": exe, "content_root": tmp})
        by = {x["id"]: x for x in mods}
        check(all(by[k]["status"] == "compatible" for k in by), "both mods fit (%s)" % {k: by[k]["reason"] for k in by})
        A1, B2, B3 = IU("alpha", "first-glyph"), IU("beta", "second-glyph"), IU("beta", "third-glyph")
        check(stack.slots.at == {A1: ("glyph", 10), B2: ("glyph", 11), B3: ("glyph", 12)},
              "10, 11, 12: no collision (8 and 9 stay the glyphs mod's, the seed) (%s)" % stack.slots.at)
        b = stack.data.get("dlc:01/data/item/glyphset_dlc01.dat")
        check(b is not None and struct.unpack_from(">II", b, 8) == (3, 10) and stack.by[
            "dlc:01/data/item/glyphset_dlc01.dat"] == [itemslots.STEP_ID], "one table, the loader's step's")
        check(not os.path.exists(m.slots_path), "a scan writes no registry")
        m.save_slots(stack)
        reg = itemslots.load_registry(m.slots_path)
        check(reg["glyph"][B3] == 12 and json.load(open(m.slots_path))["version"] == 2, "the start writes it (v2)")
        store["hodmods.json"] = {"alpha": {"enabled": False, "order": 0}, "beta": {"enabled": True, "order": 1}}
        mods, stack = m.scan({"exe": exe, "content_root": tmp})
        b = stack.data["dlc:01/data/item/glyphset_dlc01.dat"]
        check(stack.slots.at == {B2: ("glyph", 11), B3: ("glyph", 12)} and
              struct.unpack_from(">II", b, 8) == (2, 11), "alpha off: beta keeps 11 and 12")
        store["hodmods.json"] = {"alpha": {"enabled": True, "order": 2}, "beta": {"enabled": True, "order": 0}}
        mods, stack = m.scan({"exe": exe, "content_root": tmp})
        check(stack.slots.at[A1] == ("glyph", 10), "order changed: the numbers stay")
        json.dump({"version": 1, "glyph": {"alpha/first-glyph": 20, "beta/second-glyph": 21, "beta/third-glyph": 22}},
                  open(m.slots_path, "w"))
        mods, stack = m.scan({"exe": exe, "content_root": tmp})
        check(stack.slots.at == {A1: ("glyph", 20), B2: ("glyph", 21), B3: ("glyph", 22)} and stack.slots.changed,
              "a v1 registry: each key migrates to the uuid of that item of the mod here, its number kept (%s)" %
              stack.slots.at)
        m.save_slots(stack)
        check(json.load(open(m.slots_path))["glyph"] == {REFECTIO: 8, ARMA: 9, A1: 20, B2: 21, B3: 22},
              "and is written as v2 (the seed beside them)")
        cat = m.catalog()
        check(cat is not None and cat.owner(A1) == MU("alpha") and cat.owner(B3) == MU("beta"),
              "the catalog knows each item's owner (the scan remembers them)")
        good = open(m.slots_path, "rb").read()
        for text, why in (('{"version": 2, "glyph": {', "damaged"), ('{"version": 3, "glyph": {}}', "newer version"),
                          ('[1, 2]', "not an item numbers file")):
            with open(m.slots_path, "w") as f:
                f.write(text)
            check(why in itemslots.load_registry(m.slots_path).problem, "a registry that %s: Registry.problem" % why)
            mods, stack = m.scan({"exe": exe, "content_root": tmp})
            m.save_slots(stack)
            check(open(m.slots_path).read() == text and all(
                x["status"] == "incompatible" and why in x["reason"] for x in mods),
                "a registry that %s: never written, the mods with items can't be on (%s)" % (
                    why, [x["reason"] for x in mods]))
            raises(lambda: m.before_start({"exe": exe, "content_root": tmp}, False), "a registry that %s: the start "
                   "is refused" % why, "the game was not started: the item numbers file")
            check(open(m.slots_path).read() == text, "a registry that %s: the file is kept" % why)
        with open(m.slots_path, "wb") as f:
            f.write(good)
        check(not itemslots.load_registry(m.slots_path).problem and not itemslots.load_registry(
            os.path.join(tmp, "none.json")).problem, "a good registry, or none: no problem")
        hodmods.Mods.redirects_ready = classmethod(lambda cls: False)
        mods, stack = m.scan({"exe": exe, "content_root": tmp})
        if gamefiles.OLD_BUILD:
            check(all(x["status"] == "incompatible" and "file redirects" in x["reason"] for x in mods),
                  "without the proxy's redirects: a mod with items can't be on")
        else:
            check(mods and all(x["status"] == "compatible" for x in mods), "OpenHoD serves the files itself: no proxy needed")
        hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
        # a mod naming another mod's item, whose mod fails its own check: not on either (no placeholder used)
        broken = {"format": "hodmod", "format_version": 1, "id": "alpha", "version": 1, "title": "Alpha",
                  "needs": ["item-slots", "file-overlay", "table-edit"], "item_slots": [glyph("first-glyph", 8)],
                  "overlays": [{"id": "c", "target": "dlc:01/data/stage/stage99_99_set.dat", "expect_sha256": "0" * 64,
                                "sha256": "1" * 64, "build": {"kind": "chest-items", "params": {
                                    "style": 4, "expect_chests": 1, "add": [[9, {"item": A1}, 5]]}}}]}
        open(os.path.join(mods_dir, "alpha.hodmod"), "wb").write(hodmod.build_patch(stamp(broken), {}))
        user = {"format": "hodmod", "format_version": 1, "id": "delta", "version": 1, "title": "Delta",
                "needs": ["file-overlay", "table-edit"],
                "overlays": [chest_overlay(st.get, [[9, {"item": A1, "kind": "glyph", "tested": 8}, 5]],
                                           [[9, 8, 5]])]}
        open(os.path.join(mods_dir, "delta.hodmod"), "wb").write(hodmod.build_patch(stamp(user), {}))
        store["hodmods.json"] = {"alpha": {"enabled": True, "order": 0}, "beta": {"enabled": True, "order": 1},
                                 "delta": {"enabled": True, "order": 2}}
        mods, stack = m.scan({"exe": exe, "content_root": tmp})
        by = {x["id"]: x for x in mods}
        b = stack.data["dlc:01/data/item/glyphset_dlc01.dat"]
        check(by["alpha"]["status"] == "incompatible" and by["delta"]["status"] == "incompatible" and
              "is not on this start" in by["delta"]["reason"] and by["beta"]["status"] == "compatible" and
              set(stack.slots.at) == {B2, B3} and struct.unpack_from(">II", b, 8) == (2, 21),
              "alpha fails its check: delta, which names alpha's glyph, is not on; beta's table only (%s)" % (
                  by["delta"]["reason"]))
        check("stage99_99" in by["alpha"]["reason"] and "this mod can't add it" not in by["alpha"]["reason"],
              "alpha keeps its own reason in the second pass (%s)" % by["alpha"]["reason"])
        # a mod with uuids naming another mod's item by uuid
        user2 = {"format": "hodmod", "format_version": 1, "id": "echo", "version": 1, "title": "Echo",
                 "uuid": identity.mint(), "needs": ["file-overlay", "table-edit"],
                 "overlays": [chest_overlay(st.get, [[9, {"item": B3, "name": "Third Glyph", "kind": "glyph",
                                                          "tested": 8}, 5]], [[9, 8, 5]])]}
        open(os.path.join(mods_dir, "echo.hodmod"), "wb").write(hodmod.build_patch(user2, {}))
        store["hodmods.json"]["echo"] = {"enabled": True, "order": 3}
        mods, stack = m.scan({"exe": exe, "content_root": tmp})
        by = {x["id"]: x for x in mods}
        check(by["echo"]["status"] == "compatible" and (9, 22) in chest_items(
            stack.data["dlc:01/data/stage/stage00_04_set.dat"]),
            "a reference by uuid to beta's glyph: this start's 22 in the chest (%s)" % by["echo"]["reason"])
        store["hodmods.json"]["beta"] = {"enabled": False, "order": 1}
        mods, stack = m.scan({"exe": exe, "content_root": tmp})
        by = {x["id"]: x for x in mods}
        check(by["echo"]["status"] == "incompatible" and "Third Glyph" in by["echo"]["reason"],
              "beta off: echo can't be on, its reason names the item as the reference does (%s)" % by["echo"]["reason"])
        # an item naming another mod's character that has no seat on this start (HOST_CARDS_RE P1): the scan's
        # seat_bits refuses its mod with the seat registry's reason
        fox = {"format": "hodmod", "format_version": 1, "id": "fox", "version": 1, "title": "Fox",
               "needs": ["item-slots"], "item_slots": [card("fox-card", 125, chars=[
                   {"character": OTHERC, "name": "Other", "tested": 13}])]}
        open(os.path.join(mods_dir, "fox.hodmod"), "wb").write(hodmod.build_patch(stamp(fox), {}))
        store["hodmods.json"]["fox"] = {"enabled": True, "order": 4}
        mods, stack = m.scan({"exe": exe, "content_root": tmp})
        by = {x["id"]: x for x in mods}
        check(by["fox"]["status"] == "incompatible" and
              ("Other has no seat on this start" if gamefiles.OLD_BUILD else "Other is not on this start") in by["fox"]["reason"],
              "a card naming a character without a seat: its mod is not on (%s)" % by["fox"]["reason"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_install_numbers():
    print("-- the Mod Loader's install numbers by uuid (identity.json numbers)")
    from modloader import modloader as ml
    tmp = tempfile.mkdtemp(prefix="islots_")
    old_data = ml.DATA
    try:
        L1, L2, MP, GP = (identity.mint() for _ in range(4))
        f1 = os.path.join(tmp, "HoDMod20")
        os.makedirs(os.path.join(f1, "data", "enemy"))
        json.dump({"enemies": [{"id": "e1"}], "installed": {"enemies": [{"id": "e1", "index": 56 + 19 * 10},
                                                                        {"id": "e2", "index": 56 + 19 * 10 + 1}]}},
                  open(os.path.join(f1, "data", "enemy", "custom_enemies.json"), "w"))
        pk = [{"kind": "mod", "name": "HoDMod20", "folder": f1, "package": 20, "title": "Crypt",
               "stages": [{"chapter": 23}], "mod": {"uuid": L1, "loader_id": "crypt", "installed_chapter": 23}},
              {"kind": "mod", "name": "HoDMod12", "folder": os.path.join(tmp, "none"), "package": 12, "title": "Keep",
               "stages": [{"chapter": 24}], "mod": {"uuid": L2.upper(), "loader_id": "keep"}},
              {"kind": "editor", "name": "HoDEditor31", "folder": tmp, "package": 31, "title": "Play",
               "stages": [{"chapter": 30}], "mod": {"uuid": L1}},
              {"kind": "music", "name": "HoDMusic15", "folder": tmp, "package": 15, "title": "Tunes", "stages": [],
               "mod": {"uuid": MP}},
              {"kind": "hodmod", "name": "HoDGameMod14", "folder": tmp, "package": 14, "title": "Nathan", "stages": [],
               "mod": {"uuid": GP}},
              {"kind": "official", "name": "x", "folder": tmp, "package": 7, "title": "DLC", "stages": [], "mod": None}]
        n = ml.installed_numbers(pk)
        E1, E2 = (identity._v5(L1, ["enemy", e], "t") for e in ("e1", "e2"))
        check(n == {"chapter": {L1: 23, L2: 24}, "package": {L1: 20, L2: 12, MP: 15, GP: 14},
                    "enemy_record": {E1: 246, E2: 247}},
              "chapters, packages and custom enemies' records by uuid; the Play copy and official packages left out")
        check(E1 == identity.migrate_level_enemy(L1, "e1"), "an enemy's uuid is the editor's v5(level, enemy/<id>)")
        gone = identity.mint()
        check(ml.merge_numbers({gone: 30, L1: 22, identity.mint(): 23}, {L1: 23}) == {L1: 23, gone: 30},
              "merge: what is installed wins; a removed thing keeps its number unless that number is taken now")
        ml.DATA = tmp
        ml.record_numbers({}, pk)
        nums = identity.Catalog.load(os.path.join(tmp, "identity.json")).other["numbers"]
        check(nums["chapter"] == {L1: 23, L2: 24} and nums["enemy_record"][E2] == 247, "recorded in identity.json")
        st = os.stat(os.path.join(tmp, "identity.json")).st_mtime_ns
        ml.record_numbers({}, pk)
        check(os.stat(os.path.join(tmp, "identity.json")).st_mtime_ns == st, "unchanged: not written again")
        ml.record_numbers({}, pk[1:2])
        nums = identity.Catalog.load(os.path.join(tmp, "identity.json")).other["numbers"]
        check(nums["chapter"] == {L1: 23, L2: 24} and nums["package"][MP] == 15,
              "taken out: their entries stay (their numbers are free)")
        check(ml.same_level_installed(pk, L1, "other") == {"title": "Crypt", "chapter": 23} and
              ml.same_level_installed(pk, L1, "crypt") is None and ml.same_level_installed(pk, L1, "other",
                                                                                          {"HoDMod20"}) is None and
              ml.same_level_installed(pk, identity.mint(), "other") is None and
              ml.same_level_installed(pk, L2, "other")["title"] == "Keep",
              "one level is installed once: another list entry with its uuid is found (not itself, not one leaving)")
    finally:
        ml.DATA = old_data
        shutil.rmtree(tmp, ignore_errors=True)


def test_package():
    """An item's "package": its table goes in that official package (a weapon's sprite is looked up in the package of
    its row: Shield Rod)."""
    print("-- an item's package")
    tmp = tempfile.mkdtemp(prefix="islots_pkg_")
    try:
        st, _gd, _root = stack_of(tmp)
        soul = {"id": "bat", "kind": "soul", "tested_index": 119, "from": "data/player/soulset.dat",
                "from_sha256": sha(SOULS), "row": 1, "set": [[0x0C, "u32", 2]], "text": {"en": ["Bat", "A bat."]}}
        for bad, part in ((0, "1-99"), (100, "1-99"), (True, "1-99"), ("2", "1-99")):
            raises(lambda: itemslots.parse_block([dict(soul, package=bad)]), "package %r refused" % (bad,), part)
        raises(lambda: itemslots.parse_block([{"id": "m", "kind": "martial", "tested_index": 11, "blank": True,
                                               "package": 2, "text": {"en": ["M", "m"]}}]),
               "a martial art names no package (the base table)", "base table")
        check(itemslots.parse_block([soul])[0]["package"] is None, "no package: None (the loader picks)")
        s = itemslots.assign({}, [W("fam", parsed(dict(soul, package=2), mod="fam"))], {"soul": set(range(2))})
        itemslots.plan_hosts(s, st, ())
        check(s.segments[0]["host"] == 2 and not s.errors, "package 2: its table goes in 02, not the lowest (01)")
        files = itemslots.build(s, st.get)
        check(itemslots.table_target("soul", 2) in files and itemslots.bank_target(2, "en") in files and
              itemslots.table_target("soul", 1) not in files, "the table and text are made in 02")
        s = itemslots.assign({}, [W("glyphs", parsed(glyph("refectio", package=2)))], {"glyph": set(range(8))})
        itemslots.plan_hosts(s, st, ())
        check("must go in official DLC package 2" in s.errors.get(GLYPHS_MOD, ""),
              "a package that has a table of the kind can't hold it (no other host taken)")
        s = itemslots.assign({}, [W("fam", parsed(dict(soul, package=9), mod="fam"))], {"soul": set(range(2))})
        itemslots.plan_hosts(s, st, ())
        check("package 9" in s.errors.get(MU("fam"), ""), "a package that isn't installed: the mod can't be on")
        two = parsed(dict(soul, package=2), dict(soul, id="ghost", tested_index=120, package=1), mod="fam")
        s = itemslots.assign({}, [W("fam", two)], {"soul": set(range(2))})
        itemslots.plan_hosts(s, st, ())
        check("packages 1 and 2 at once" in s.errors.get(MU("fam"), ""),
              "two items of one segment naming two packages: refused")
        mixed = parsed(dict(soul, package=2), dict(soul, id="ghost", tested_index=120), mod="fam")
        s = itemslots.assign({}, [W("fam", mixed)], {"soul": set(range(2))})
        itemslots.plan_hosts(s, st, ())
        check([x["host"] for x in s.segments] == [2] and not s.errors, "an item without one shares its segment's package")
        st2, _g, _r = stack_of(os.path.join(tmp, "b"), item01=False)   # (01 can't hold a table: 02 and 07 can)
        apart = parsed(dict(soul, id="ghost"), dict(soul, id="imp", tested_index=125, package=2), mod="fam")
        reg = {"soul": {IU("fam", "ghost", "soul"): 119, IU("fam", "imp", "soul"): 125}}   # (a table between)
        s = itemslots.assign(reg, [W("fam", apart)], {"soul": set(range(2)) | set(range(120, 125))})
        itemslots.plan_hosts(s, st2, ())
        check([(x["first"], x["host"]) for x in s.segments] == [(119, 7), (125, 2)] and not s.errors,
              "a segment naming a package picks first: the earlier one without takes the next host (07)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_built():
    print("-- the built glyphs, familiars, shield-rod and nathan mods")
    p = hodmod.Patch(os.path.join(os.path.dirname(HERE), "dana_mods", "shield-rod.hodmod"))
    rod = p.m["item_slots"]
    check([(x["id"], x["kind"], x["tested_index"], x["package"]) for x in rod] == [("shield-rod", "weapon", 0xA0, 2)]
          and "item-slots" in p.m["needs"] and not any("/item/" in o["target"] or "/text/" in o["target"]
                                                       for o in p.m["overlays"]),
          "shield-rod: its weapon is an item in package 02 (no table or text overlay of its own)")
    s = itemslots.assign({}, [(p.uuid, p.id, rod)], {"weapon": set(range(145))})
    check(s.at[rod[0]["uuid"]] == ("weapon", 0xA0) and not s.errors and
          [f["id"] for f in p.m["features"]] == ["behaviour"],
          "shield-rod (behaviour form): this start's numbers are Dana's (weapon 0xA0: item 0xD3, the script reads it "
          "from the loader's items file)")
    check(itemslots.pin_uuid(p.uuid, "weapon", 0xA0) not in itemslots.pins()["weapon"],
          "shield-rod: its pin left PINS (a registry's old pin is taken over: test_former_pins)")
    for name, kinds in (("glyphs", {"glyph"}), ("familiars", {"soul"})):
        p = hodmod.Patch(os.path.join(os.path.dirname(HERE), "dana_mods", name + ".hodmod"))
        check(p.m["item_slots"] and {x["kind"] for x in p.m["item_slots"]} == kinds and "item-slots" in p.m["needs"],
              "%s: its items (%s)" % (name, ", ".join(x["id"] for x in p.m["item_slots"])))
        raw = json.dumps([o.get("raw_params") for o in p.m["overlays"]] +
                         [f.get("raw_settings") for f in p.m["features"]])
        check('"item"' in raw and {it["id"] for it in p.m["item_slots"]} <= set(p.m["behaviour"]["items"]),
              "%s: chests name the items and its script gets their numbers (behaviour form)" % name)
        news = [o["target"] for o in p.m["overlays"] if o.get("new") and "/item/" in o["target"]]
        check(not news, "%s: no table of its own" % name)
    p = hodmod.Patch(os.path.join(os.path.dirname(HERE), "dana_mods", "nathan.hodmod"))
    items = p.m["item_slots"]
    check(len(items) == 20 and {(x["uuid"], x["kind"], x["tested_index"]) for x in items} ==
          {(u, kind, i) for u, kind, i in itemslots.FIXED_IDS.values()} and "item-slots" in p.m["needs"],
          "nathan: his 20 cards, each at its fixed index with its stored uuid")
    raw = json.dumps([o.get("raw_params") for o in p.m["overlays"]] + [f.get("raw_settings") for f in p.m["features"]])
    check(sum(o.get("raw_params") is not None for o in p.m["overlays"]) >= 2 and
          all(it["uuid"] in raw for it in items if it["id"] in ("mercury", "salamander", "venus")),
          "nathan: drops and chests name the cards")
    make = p.m["packages"][0]["make"]
    check(not any("soulset" in t for t in make) and any("weaponset" in t for t in make),
          "nathan: his package makes no soul table now (his whip rows' table stays)")
    s = itemslots.assign({}, [(p.uuid, p.id, items)], {"soul": set(range(90))})
    by = {it["id"]: it["uuid"] for it in items}   # (the host-only Nathan names no feature: his cards by reference)
    st = s.resolve([{"item": by[k], "as": "id"} for k in ("mercury", "salamander", "venus")], p.id, items, "his cards")
    check(st == [0x6CD, 0x6CE, 0x6D9] and not s.errors,
          "nathan: this start's numbers are Dana's ids")


# ---------------------------------------------------------------- items naming characters (HOST_CARDS_RE P1)
HOSTC = "a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676"   # (a host character of the card mod; seat 13 preferred)
OTHERC = "00000000-0000-4000-8000-0000000000c1"   # (another mod's character)
OTHERM = "00000000-0000-4000-8000-0000000000c0"


def card(iid="mercury", tested=120, chars=None, **kw):
    it = {"id": iid, "kind": "soul", "tested_index": tested, "blank": True, "set": [[0x0C, "u32", 0], [0x10, "u16", 3]],
          "text": {"en": [iid.title(), "A card."]}}
    if chars is not None:
        it["characters"] = chars
    it.update(kw)
    return it


def card_seats(host_seat=13, other=False, nathan=True):
    """This start's seats: the card mod's compiled Nathan (preferring 12: no pins since 0.7.1) and its host (host_seat
    preferred); another mod's character on 13 when other (the host then moves)."""
    from hodlib import charseats
    own = ([{"uuid": charseats.NATHAN, "name": "Nathan", "seat": 12, "pin": None}] if nathan else []) + \
        [{"uuid": HOSTC, "name": "Nathan (host)", "seat": host_seat, "pin": None}]
    wanted = [(MU("cards"), "cards", own)]
    if other:
        wanted.append((OTHERM, "other", [{"uuid": OTHERC, "name": "Other", "seat": 13, "pin": None}]))
    return charseats.assign(wanted), own


def soul_mask(files, host, i=0):
    _f, rows, _w = table(files, "soul", host)
    return struct.unpack_from(">I", rows[i], 0x08)[0], rows[i]


def test_characters():
    print("-- items naming characters (HOST_CARDS_RE P1)")
    from hodlib import charseats
    both = [{"character": charseats.NATHAN}, {"character": HOSTC}]
    b = parsed(card(chars=both), mod="cards")
    check(b[0]["characters"] == both and parsed(card(), mod="cards")[0]["characters"] is None,
          "the block keeps an item's characters (None without)")
    dagger = parsed({"id": "dagger", "kind": "subweapon", "tested_index": 30, "blank": True,
                     "characters": both, "text": {"en": ["D", "d"]}})
    check(dagger[0]["characters"] == both, "a subweapon naming characters: accepted (its mask +0x22 is known)")
    row = itemslots.item_row(lambda _p: None, dagger[0], bits=0x1800)
    check(struct.unpack_from(">I", row, 0x22 - 4)[0] == 0x1800 and not any(row[:0x1E] + row[0x22:]),
          "its row at the start: the seats' bits at the game's record +30 (row +0x22), nothing else")
    sw = itemslots.item_row(lambda _p: None, parsed({"id": "d2", "kind": "subweapon", "tested_index": 31,
                                                     "blank": True, "set": [[0x22, "u32", 0x4]],
                                                     "characters": both, "text": {"en": ["D", "d"]}})[0], bits=0x800)
    check(struct.unpack_from(">I", sw, 0x22 - 4)[0] == 0x804, "ORed into the mask its set gives (0x4 | 0x800)")
    raises(lambda: parsed({"id": "potion", "kind": "consumable", "tested_index": 70, "blank": True,
                           "characters": both, "text": {"en": ["P", "p"]}}), "a consumable", "not consumable")
    raises(lambda: parsed(card(chars=[])), "an empty list", "a list of 1 to 256")
    raises(lambda: parsed(card(chars=[{"character": HOSTC, "as": "id"}])), "an \"as\" (always the bit)",
           "the bit is always the seat's")
    raises(lambda: parsed(card(chars=[{"character": HOSTC}, {"character": HOSTC.upper()}])), "one character twice",
           "twice")
    raises(lambda: parsed(card(chars=[{"character": "c%d" % n} for n in range(257)])), "257: a broken file", "a list of 1 to 256")
    # this start's bits
    seats, own = card_seats()
    tmp = tempfile.mkdtemp(prefix="islots_")
    try:
        st, _gd, _root = stack_of(tmp)
        items = parsed(card(chars=both), card("salamander", 121, chars=[{"character": HOSTC}]),
                       card("plain", 122, set=[[0x0C, "u32", 0x1]]), mod="cards")
        s = itemslots.assign({}, [W("cards", items)], {"soul": set(range(2))})
        itemslots.plan_hosts(s, st, ())
        raises(lambda: itemslots.build(s, st.get), "built before seat_bits: refused, not a silent mask 0",
               "this start's seats were not given")
        itemslots.seat_bits(s, seats, {MU("cards"): own})
        check(seats.at == {charseats.NATHAN: 12, HOSTC: 13} and not s.errors and
              s.bits == {IU("cards", "mercury", "soul"): 0x1800, IU("cards", "salamander", "soul"): 0x1000},
              "seat_bits: each item's seats ORed (12 and 13: 0x1800; the host only: 0x1000) (%s)" % s.bits)
        files = itemslots.build(s, st.get)
        host = s.segments[0]["host"]
        m0, r0 = soul_mask(files, host, 0)
        m1, _r = soul_mask(files, host, 1)
        m2, _r = soul_mask(files, host, 2)
        check((m0, m1, m2) == (0x1800, 0x1000, 0x1),
              "the made rows: mask set 0 then the seats ORed; an item without characters keeps its set (%s)" % (
                  [hex(x) for x in (m0, m1, m2)]))
        check(struct.unpack_from(">H", r0, 0x0C)[0] == 3, "the item's other sets are kept")
        # a re-seat: another mod's character takes 13, the host moves to 14; only the bit changes
        seats2, _own = card_seats(other=True)
        s2 = itemslots.assign({}, [W("cards", items)], {"soul": set(range(2))})
        itemslots.plan_hosts(s2, st, ())
        itemslots.seat_bits(s2, seats2, {MU("cards"): own})
        f2 = itemslots.build(s2, st.get)
        n0, q0 = soul_mask(f2, host, 0)
        check(seats2.at[HOSTC] == 14 and n0 == 0x2800 and q0[:0x08] + q0[0x0C:] == r0[:0x08] + r0[0x0C:],
              "re-seated to 14: mask 0x2800, every other byte of the row the same (%s)" % hex(n0))
        # another mod's character with no seat this start: the item's mod can't be on (no silent drop)
        ref = [{"character": OTHERC, "name": "Other", "tested": 13}]
        it3 = parsed(card("ghost", 125, chars=ref), mod="third")
        s3 = itemslots.assign({}, [W("third", it3)], {"soul": set(range(2))})
        itemslots.seat_bits(s3, seats, {MU("third"): None})
        check("Other has no seat on this start" in s3.errors.get(MU("third"), "") and not s3.bits,
              "a listed character without a seat: its mod is refused with the seat registry's reason (%s)" %
              s3.errors.get(MU("third")))
        s3 = itemslots.assign({}, [W("third", it3)], {"soul": set(range(2))})
        itemslots.seat_bits(s3, seats2, {MU("third"): None})
        check(s3.bits == {IU("third", "ghost", "soul"): 0x1000} and not s3.errors,
              "with that character seated (13): its bit")
        # a sold item naming characters: no mask in its set is fine (each start gives it a bit)
        w = parsed({"id": "rod", "kind": "weapon", "tested_index": 200, "blank": True, "shop": {"price": 10},
                    "characters": [{"character": HOSTC}], "text": {"en": ["Rod", "r"]}}, mod="cards")
        check(w[0]["shop"]["price"] == 10, "a sold blank weapon with mask 0 but characters: accepted")
        raises(lambda: parsed({"id": "rod", "kind": "weapon", "tested_index": 200, "blank": True,
                               "shop": {"price": 10}, "text": {"en": ["Rod", "r"]}}),
               "the same without characters: refused as before", "character mask")
        row = itemslots.item_row(lambda _p: None, w[0], bits=0x1000)
        check(struct.unpack_from(">I", row, 0x38 - 4)[0] == 0x1000, "its row at the start: the seat's bit")
        raises(lambda: itemslots.item_row(lambda _p: None, w[0], bits=0), "seats given but no bit: refused",
               "no character can use it")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # a seatless OpenHoD start (B-ml-seatless-sold-item): no bits, the sold item is made with mask 0 and goes into its
    # character's equips (the game asks those for the shop's list: sub_82435418 -> sub_823C98B0, chars/equip.h)
    from hodlib import charmodules, identity as ident
    tmp = tempfile.mkdtemp(prefix="islots_")
    try:
        st, gd, _root = stack_of(tmp)
        with open(os.path.join(gd, "data", "player", "weaponset.dat"), "wb") as f:
            f.write(weapon_table())
        who = [{"uuid": HOSTC, "name": "Host"}]
        ball = sword("ball", set=[[0x38, "u32", 0]], characters=[{"character": HOSTC}], shop={"price": 1000})
        seatless = charmodules.seatless_seats([(MU("cards"), "cards", who)], {ident.parse(HOSTC): "simon"})

        def start(*its):
            s = itemslots.assign({}, [W("cards", parsed(*its, mod="cards"))], {"weapon": set(range(145))})
            itemslots.plan_hosts(s, st, (), new_folders=False)
            itemslots.seat_bits(s, seatless, {MU("cards"): who})
            return s
        s = start(ball)
        _f, rows, _w = table(itemslots.build(s, st.get), "weapon", 1)
        key = IU("cards", "ball", "weapon")
        check(not s.errors and struct.unpack_from(">I", rows[0], 0x34)[0] == 0 and rec_shop(rows[0], "weapon") == (1, 1000)
              and seatless.equip_items == {ident.parse(HOSTC): [ident.parse(key)]},
              "seatless: a sold weapon naming its character is made (mask 0, sold), listed in the character's equips")
        src = weapon_table(mask=0)
        with open(os.path.join(gd, "data", "player", "weaponset.dat"), "wb") as f:
            f.write(src)
        lone = sword("lone", 201, from_sha256=sha(src), shop={"price": 5})
        st2 = hodmod.Stack(gd, None, _root)
        s = start(dict(ball, from_sha256=sha(src)), lone)
        raises(lambda: itemslots.build(s, st2.get), "seatless: a sold weapon with mask 0 naming nobody is still refused",
               "item lone: it is sold, but its character mask")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # the manifest: references checked as the seat registry checks them
    raises(lambda: mod("refs", [card(chars=[{"character": OTHERC}])]),
           "another mod's character without tested", "tested")
    raises(lambda: mod("refs", [card(chars=[{"character": OTHERC, "tested": 11}])]), "a tested seat 11", "tested")
    p = mod("refs", [card(chars=[{"character": OTHERC, "tested": 13, "name": "Other"}])])
    check(p.m["item_slots"][0]["characters"][0]["tested"] == 13, "another mod's character with tested 13: accepted")


def main():
    test_block()
    test_refs()
    test_assign()
    test_max_index()
    test_cotm_pins()
    test_cotm_switch()
    test_martial()
    test_registry()
    test_former_pins()
    test_files()
    test_package()
    test_shop()
    test_patch()
    test_characters()
    test_scan()
    test_install_numbers()
    test_built()
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
