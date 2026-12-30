"""A level's references by UUID (hodlib/levelrefs.py, UUID_IDENTITY_DESIGN C5, ITEM_SLOTS_SPEC 10b): needs by UUID and
back to this PC's ids (a renamed mod id still matches), legacy needs_hodmods (D5), mod enemies' bases from their UUIDs,
item-slot words rewritten when a number moved (swaps too), the item map, this PC's numbers without writing the
registry, the pickers, the build and the .hodchapter. Nothing is installed.
  .venv/Scripts/python.exe -I tools/hodlib/test_levelrefs.py"""
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import build_package, chapterpack, identity, itemslots, levelrefs, library, version  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def raises(fn, text=""):
    try:
        fn()
    except ValueError as e:
        return text in str(e)
    return False


CS, TL, GL, CO = (identity.mint() for _ in range(4))
MODS = {CS: {"id": "collision-shapes", "title": "Enhanced Level Editor Features", "features": ["collision-shapes", "hidden-warp"]},
        TL: {"id": "time-limit", "title": "Custom time limit", "features": ["stage-time"]},
        GL: {"id": "glyphs", "title": "Glyphs", "features": ["refectio"]},
        CO: {"id": "cotm-enemies", "title": "CotM enemies", "features": []}}

# ---- needs
refs, unknown = levelrefs.needs_refs(["collision-shapes", "time-limit"], MODS)
ok("whole mods by uuid", sorted((r["uuid"], "features" in r) for r in refs) == sorted([(CS, False), (TL, False)]) and not unknown, refs)
refs, _ = levelrefs.needs_refs(["hidden-warp"], MODS)
ok("a feature only: its mod with features", refs == [{"uuid": CS, "name": MODS[CS]["title"], "features": ["hidden-warp"]}], refs)
ok("... back to the feature id only (no Extended collision need)", levelrefs.needs_ids(refs, MODS) == ["hidden-warp"])
refs, _ = levelrefs.needs_refs(["collision-shapes", "hidden-warp"], MODS)
ok("whole and a feature of one mod: one entry", len(refs) == 1 and refs[0].get("whole") is True and refs[0]["features"] == ["hidden-warp"], refs)
ok("... back to both ids", levelrefs.needs_ids(refs, MODS) == ["collision-shapes", "hidden-warp"])
refs, unknown = levelrefs.needs_refs(["zz-nobody"], MODS)
ok("an id no mod has: left out, said", refs == [] and unknown == ["zz-nobody"])
renamed = dict(MODS, **{TL: dict(MODS[TL], id="stage-timer")})
refs, _ = levelrefs.needs_refs(["time-limit"], MODS)
ok("a renamed mod id still matches (by uuid)", levelrefs.needs_ids(refs, renamed) == ["stage-timer"])
gone = {k: v for k, v in MODS.items() if k != TL}
ids = levelrefs.needs_ids(refs, gone)
ok("a mod this PC lacks: an id no mod has", ids == [levelrefs.unknown_id(TL)] and itemslots.ID_RE.match(ids[0]), ids)
refs, _ = levelrefs.needs_refs([], MODS, more=[{"uuid": GL.upper(), "name": "Glyphs"}])
ok("an item's mod added from the map", refs == [{"uuid": GL, "name": "Glyphs"}], refs)
X = identity.mint()
refs, _ = levelrefs.needs_refs([], MODS, more=[{"uuid": X, "name": "A player's mod"}])
ok("an item's mod the player adds: in needs_mods, marked added", refs == [{"uuid": X, "name": "A player's mod", "added": True}], refs)
ok("... never in needs_hodmods (the loader matches only its own mods by id)", levelrefs.needs_ids(refs, MODS) == [])
ok("... kept through a file", levelrefs.clean_needs(refs) == refs)
lvl_added = {"item_slots": {identity.mint(): {"kind": "glyph", "index": 40, "name": "Z", "mod": {"uuid": X, "name": "P"}}},
             "normal": {"gimmicks": [{"name": "treasureBox", "params": "%08x" % 0 * 4 + "%08x%08x%08x" % (9 << 16 | 40, 1000, 0)}]}}
ok("... and Play's needs leave it out (no 'update the tools' for a mod that is there)",
   not any(h.startswith("uuid-") for h in build_package.needed_game_mods(lvl_added)), build_package.needed_game_mods(lvl_added))
cn = levelrefs.clean_needs([{"uuid": CS.upper(), "name": " a  b ", "features": ["hidden-warp", "BAD ID", 3]},
                            {"uuid": "nope"}, "x", {"uuid": CS}])
ok("needs_mods cleaned (bad entries and repeats out)", cn == [{"uuid": CS, "name": "a b", "features": ["hidden-warp"]}], cn)
ok("no needs_mods: None (a file from before UUIDs)", levelrefs.clean_needs(None) is None)
# (Custom time limit and Music zones, folded into Enhanced Level Editor Features 2026-12-06: old ids and uuids mean it)
from hodlib import musiczones, stagetime  # noqa: E402
NOW = {k: v for k, v in MODS.items() if k != TL}   # (no time-limit mod here any more)
refs, unknown = levelrefs.needs_refs(["time-limit", "music-zones"], NOW)
ok("folded: old ids are Enhanced Level Editor Features, whole", refs == [{"uuid": CS, "name": MODS[CS]["title"]}]
   and not unknown, (refs, unknown))
refs, _ = levelrefs.needs_refs(["hidden-warp", "time-limit"], NOW)
ok("... with a feature of it too: whole and the feature", refs[0].get("whole") is True and refs[0]["features"] == ["hidden-warp"]
   and levelrefs.needs_ids(refs, NOW) == ["collision-shapes", "hidden-warp"], refs)
ok("... a mod that still has the id keeps it (an older tools folder)", levelrefs.needs_refs(["time-limit"], MODS)[0][0]["uuid"] == TL)
E = levelrefs.ELEF_UUID
cn = levelrefs.clean_needs([{"uuid": stagetime.LEGACY_UUID, "name": "Custom time limit"},
                            {"uuid": musiczones.LEGACY_UUID.upper(), "name": "Music zones"}])
ok("folded: old uuids are Enhanced Level Editor Features, once", cn == [{"uuid": E, "name": "Enhanced Level Editor Features"}], cn)
cn = levelrefs.clean_needs([{"uuid": E, "name": "ELEF", "features": ["hidden-warp"]}, {"uuid": stagetime.LEGACY_UUID}])
ok("... beside a features-only entry of it: that entry is whole", cn == [{"uuid": E, "name": "ELEF", "features": ["hidden-warp"],
                                                                         "whole": True}], cn)
real = levelrefs.builtin_mods()
if E in real:
    ok("... the ids this loader matches", levelrefs.needs_ids(levelrefs.clean_needs([{"uuid": stagetime.LEGACY_UUID}])) ==
       ["collision-shapes"])
ok("the old mods' files are gone from the tools", not ({"time-limit", "music-zones"} & {v["id"] for v in real.values()}), real)

p = {"needs_hodmods": ["collision-shapes", "zz-nobody"]}
ok("legacy needs_hodmods on a saved level: upgraded", levelrefs.upgrade_needs(p, MODS) and
   p["needs_mods"] == [{"uuid": CS, "name": MODS[CS]["title"]}] and p["needs_hodmods"] == ["zz-nobody"], p)
p = {"needs_hodmods": ["time-limit"]}
levelrefs.upgrade_needs(p, MODS)
ok("... all known: the ids go", "needs_hodmods" not in p and p["needs_mods"][0]["uuid"] == TL, p)
ok("nothing to upgrade: unchanged", not levelrefs.upgrade_needs({"needs_mods": []}, MODS))
identity.LEGACY_NAMES = False
try:
    p = {"needs_hodmods": ["time-limit"]}
    levelrefs.upgrade_needs(p, MODS)
    ok("legacy off: ids are dropped, not read", "needs_hodmods" not in p and "needs_mods" not in p, p)
finally:
    identity.LEGACY_NAMES = True

# ---- mod enemies
def names(mod_id):
    return {"cotm-enemies": ["DLL_SKBMB", "DLL_WJAGR"], "cotm-enemies-2": ["DLL_WJAGR"]}.get(mod_id, [])


EU = levelrefs.enemy_uuid(CO, "DLL_WJAGR")
ok("a mod enemy's uuid is the editor's (v5 under the mod, enemy/<name>)",
   EU == identity.migrate_mod_enemy(CO, "DLL_WJAGR"))
proj = {"custom_enemies": [
    {"id": "a", "base": "mod:old-name/DLL_WJAGR", "mod": {"uuid": CO, "name": "CotM"}, "enemy": {"uuid": EU, "name": "Jag"}},
    {"id": "b", "base": "mod:cotm-enemies/DLL_SKBMB"},   # (legacy: no uuids yet)
    {"id": "c", "base": "DLL_AAAAA"}]}
ch = levelrefs.resolve_mod_enemies(proj, MODS, names)
ok("a mod enemy's base from its uuids", proj["custom_enemies"][0]["base"] == "mod:cotm-enemies/DLL_WJAGR" and
   ch == [("a", "mod:old-name/DLL_WJAGR", "mod:cotm-enemies/DLL_WJAGR")], ch)
ok("... legacy base and other bases kept", proj["custom_enemies"][1]["base"] == "mod:cotm-enemies/DLL_SKBMB" and
   proj["custom_enemies"][2]["base"] == "DLL_AAAAA")
ren = dict(MODS, **{CO: dict(MODS[CO], id="cotm-enemies-2")})
levelrefs.resolve_mod_enemies(proj, ren, names)
ok("the mod's id renamed: the base follows", proj["custom_enemies"][0]["base"] == "mod:cotm-enemies-2/DLL_WJAGR")
bad = {"custom_enemies": [{"id": "a", "name": "Jag", "base": "mod:x/Y", "mod": {"uuid": TL, "name": "M"}, "enemy": {"uuid": EU}}]}
ok("an enemy its mod doesn't have: refused (Play, Install, Export)",
   raises(lambda: levelrefs.resolve_mod_enemies(copy.deepcopy(bad), MODS, names), "has no enemy"))
gone_mod = {"custom_enemies": [{"id": "a", "name": "Jag", "base": "mod:x/Y", "mod": {"uuid": identity.mint(), "name": "Lost mod"}, "enemy": {"uuid": EU}}]}
ok("a mod this PC lacks: refused, named", raises(lambda: levelrefs.resolve_mod_enemies(copy.deepcopy(gone_mod), MODS, names), "Lost mod"))
unplaced = dict(copy.deepcopy(gone_mod), normal={"enemies": []})
ok("a build: a mod enemy only in the palette (not placed) that can't be resolved doesn't stop it",
   levelrefs.prepare(unplaced, {}, MODS, names)[0]["custom_enemies"][0]["base"] == "mod:x/Y")
placed = dict(copy.deepcopy(gone_mod), normal={"enemies": [{"name": "@a", "x": 0, "y": 0}]})
ok("... a placed one does", raises(lambda: levelrefs.prepare(placed, {}, MODS, names), "Lost mod"))
keep = copy.deepcopy(gone_mod)
ok("... on open (strict off): kept as it is", levelrefs.resolve_mod_enemies(keep, MODS, names, strict=False) == [] and
   keep == gone_mod)
identity.LEGACY_NAMES = False
try:
    ok("legacy off: a mod enemy by id only is refused",
       raises(lambda: levelrefs.resolve_mod_enemies({"custom_enemies": [{"id": "b", "base": "mod:cotm-enemies/DLL_SKBMB"}]}, MODS, names),
              "older version"))
finally:
    identity.LEGACY_NAMES = True

# ---- items
A, B, C = (identity.mint() for _ in range(3))   # (glyph 40 and 41 when saved; C a spell)


def w(kind, index):
    return itemslots.value(kind, index, "ref")


def words(*vals):
    return "".join("%08x" % v for v in vals)


def level():
    return {
        "normal": {"gimmicks": [
            {"name": "treasureBox", "params": words(0, 0, 0, 0, w("glyph", 40), 500, w("glyph", 41), 500, 0)},
            {"name": "setItem", "params": words(0, 0, w("glyph", 41), 0, 0, w("weapon", 3))},
            {"name": "searchSwitch", "params": words(0, 0, 0, 0, w("glyph", 40))},
            {"name": "candle", "params": words(w("glyph", 40))}]},   # (no item word: never touched)
        "hard": {"gimmicks": [{"name": "+treasureBox", "params": words(0, 0, 0, 0, w("spell", 30), 1000, 0)}]},
        "custom_enemies": [{"id": "e", "common": w("glyph", 40), "rare": 0, "soul": w("glyph", 41)}],
        "chest_pools": [{"id": "p", "items": [w("glyph", 41), w("weapon", 3)]}],
        "item_slots": {A: {"kind": "glyph", "index": 40, "name": "A", "mod": {"uuid": GL, "name": "Glyphs"}},
                       B: {"kind": "glyph", "index": 41, "name": "B"}}}


nums = {"at": {A: ("glyph", 41), B: ("glyph", 40), C: ("spell", 30)},
        "items": {A: {"kind": "glyph", "index": 41, "name": "Alpha", "mod_uuid": GL, "mod_title": "Glyphs", "on": True},
                  B: {"kind": "glyph", "index": 40, "name": "Beta", "mod_uuid": GL, "mod_title": "Glyphs", "on": True},
                  C: {"kind": "spell", "index": 30, "name": "Gamma", "mod_uuid": TL, "mod_title": "Spells", "on": False}}}
lv = level()
moved = levelrefs.remap_items(lv, nums)
g = lv["normal"]["gimmicks"]
ok("two items that swapped numbers: both moved", sorted(m[0] for m in moved) == ["Alpha", "Beta"], moved)
ok("... a chest's items swapped", g[0]["params"] == words(0, 0, 0, 0, w("glyph", 41), 500, w("glyph", 40), 500, 0), g[0]["params"])
ok("... setItem, search switch", g[1]["params"] == words(0, 0, w("glyph", 40), 0, 0, w("weapon", 3)) and
   g[2]["params"] == words(0, 0, 0, 0, w("glyph", 41)))
ok("... a gimmick without an item word untouched", g[3]["params"] == words(w("glyph", 40)))
ok("... enemy drops and chest pools", lv["custom_enemies"][0]["common"] == w("glyph", 41) and
   lv["custom_enemies"][0]["soul"] == w("glyph", 40) and lv["chest_pools"][0]["items"] == [w("glyph", 40), w("weapon", 3)])
ok("... the map moved with them", lv["item_slots"][A]["index"] == 41 and lv["item_slots"][B]["index"] == 40)
again = copy.deepcopy(lv)
ok("remapping again: nothing moves", levelrefs.remap_items(again, nums) == [] and again == lv)
ok("no numbers here: nothing moves", levelrefs.remap_items(level(), {}) == [])

m = levelrefs.item_map(lv, nums)
ok("the map made again: the level's slot items, the new one too (C, from this PC's numbers)",
   sorted(m) == sorted([A, B, C]) and m[C] == {"kind": "spell", "index": 30, "name": "Gamma", "mod": {"uuid": TL, "name": "Spells"}}, m)
ok("... names and mods as this PC has them", m[A]["name"] == "Alpha" and m[B]["mod"]["uuid"] == GL)
stale = level()   # (not remapped: its words and map in the old numbering)
m2 = levelrefs.item_map(stale, nums)
ok("a word the map already has keeps its item (not this PC's other item at that number)",
   m2[A]["index"] == 40 and m2[B]["index"] == 41, m2)
none = {"normal": {"gimmicks": [{"name": "treasureBox", "params": words(0, 0, 0, 0, w("weapon", 3), 1000, 0)}]},
        "item_slots": {A: {"kind": "glyph", "index": 40, "name": "A"}}}
ok("an item the level no longer gives leaves the map", levelrefs.item_map(none, nums) == {})
cm = levelrefs.clean_map({A: {"kind": "glyph", "index": 40}, "x": {"kind": "glyph", "index": 1},
                          B: {"kind": "nope", "index": 1}, C: {"kind": "spell", "index": 99999}})
ok("item map cleaned", list(cm) == [A], cm)
ok("item_mods: one per mod", levelrefs.item_mods(m) == [{"uuid": GL, "name": "Glyphs"}, {"uuid": TL, "name": "Spells"}]
   or sorted(r["uuid"] for r in levelrefs.item_mods(m)) == sorted([GL, TL]))

orig = level()
snap = copy.deepcopy(orig)
p2, notes = levelrefs.prepare(orig, nums, MODS, names)
ok("prepare works on a copy", orig == snap and p2["item_slots"][A]["index"] == 41 and len(notes) == 2, notes)
p3, notes = levelrefs.prepare(orig, None, MODS, names)
ok("prepare without numbers: words and map kept", p3["item_slots"] == orig["item_slots"] and not notes)

pick = levelrefs.picker_items(nums, have=[{"id": w("glyph", 40)}])
ok("pickers: the on mods' slot items, marked with their uuid and mod", [x["uuid"] for x in pick] == [A] and
   pick[0]["mod_title"] == "Glyphs" and pick[0]["id"] == w("glyph", 41) and pick[0]["slot"], pick)


# ---- this PC's numbers, the registry left as it is
class FakePatch:
    def __init__(self, mid, items, uuid_=None, title=None):
        self.id, self.uuid = mid, uuid_ or identity.mint()
        self.m = {"title": title or mid, "item_slots": items, "overlays": []}


def it(kind, iid, tested, name):
    return {"uuid": identity.mint(), "id": iid, "kind": kind, "tested_index": tested, "text": {"en": [name, "..."]}}


tmp = tempfile.mkdtemp(prefix="levelrefs_")
try:
    i1, i2, i3 = it("glyph", "one", 40, "One"), it("glyph", "two", 40, "Two"), it("spell", "off", 40, "Off one")
    pa, pb = FakePatch("mod-a", [i1, i2]), FakePatch("mod-b", [i3])
    reg = os.path.join(tmp, itemslots.REGISTRY_FILE)
    itemslots.save_registry(reg, {"glyph": {i2["uuid"]: 50}, "spell": {i3["uuid"]: 31}})
    before = open(reg, "rb").read()
    n = levelrefs.slot_numbers([pa, pb], {"mod-a": {"enabled": True}}, reg)
    ok("registered numbers kept; a new item (not in the registry yet) gets no guessed number",
       n["at"][i2["uuid"]] == ("glyph", 50) and i1["uuid"] not in n["at"] and not n["items"][i1["uuid"]]["on"], n["at"])
    ok("the registry's seeds count (Refectio at glyph 8)", n["at"].get("b13f8b09-daa8-535d-96e0-7649388a674e") == ("glyph", 8))
    ok("an off mod's item keeps its registry number (words of it stay)", n["at"][i3["uuid"]] == ("spell", 31) and not n["items"][i3["uuid"]]["on"])
    ok("names and mods", n["items"][i1["uuid"]]["name"] == "One" and n["items"][i1["uuid"]]["mod_uuid"] == pa.uuid)
    ok("the registry file is not written", open(reg, "rb").read() == before)
    gi = {"uuid": identity.mint(), "id": "gm", "kind": "glyph", "tested_index": 41, "text": {"en": [{"game": [0, 69]}, "..."]}}
    ng = levelrefs.slot_numbers([FakePatch("mod-g", [gi])], {}, reg)["items"][gi["uuid"]]["name"]
    ok("a game-text name ({'game': [group, index]}) shows the game's string, not the raw ref",
       isinstance(ng, str) and "game" not in ng and "{" not in ng and (ng == "Mace" or not os.path.exists(library.GAME_DATA)), ng)
    gb = dict(gi, uuid=identity.mint(), text={"en": [{"game": [99, 99]}, "..."]})
    nb = levelrefs.slot_numbers([FakePatch("mod-h", [gb])], {}, reg)["items"][gb["uuid"]]["name"]
    ok("an unresolvable game-text name falls back to the item id", nb == "gm", nb)
    pk = levelrefs.picker_items(n)
    ok("pickers list only the on mod's numbered items", [x["uuid"] for x in pk] == [i2["uuid"]], pk)
    dup = FakePatch("mod-a", [it("glyph", "x", 60, "X")])
    n2 = levelrefs.slot_numbers([pa, dup, pb], {"mod-a": {"enabled": True}}, reg)
    ok("one id twice: the first listed wins, as the loader's scan", all(v["mod_uuid"] != dup.uuid for v in n2["items"].values()))

    # (format 2 items: the last start's numbers, never the registry's. Enhanced Level Editor Features moved to format 2
    # with its boots' UUIDs; their format 1 numbers (64, 65) stay taken in the registry, the format 2 start gives others)
    from hodlib import hodmod
    JUMP, SPEED = "baba0f77-e5ec-4b96-bbc5-0a0252485b81", "dc63a87a-cf30-4920-bee4-ded3f0825280"
    PLOD = "720107c8-089b-402a-b53c-8de7863aa85a"
    elef = hodmod.Patch(os.path.join(ROOT, "tools", "modloader", "mods", "collision-shapes.hodmod"))
    plod = hodmod.Patch(os.path.join(ROOT, "examples", "silly_soma_item", "example-prismatic-plodders.hodmod"))
    ok("the shipped collision-shapes is format 2, with the boots", elef.m.get("mod2") and
       {i.uuid for i in elef.m["mod2"].items} == {JUMP, SPEED})
    reg2 = os.path.join(tmp, "reg2.json")
    itemslots.save_registry(reg2, {"consumable": {JUMP: 64, SPEED: 65}})
    on2 = {"collision-shapes": {"enabled": True}, "example-prismatic-plodders": {"enabled": True}}
    given = {JUMP: ("consumable", 66, 0), SPEED: ("consumable", 67, 0), PLOD: ("armor", 120, 0)}
    n5 = levelrefs.slot_numbers([elef, plod], on2, reg2, given=given)
    ok("format 2 items: the last start's numbers, not the registry's format 1 ones",
       n5["at"].get(JUMP) == ("consumable", 66) and n5["at"].get(SPEED) == ("consumable", 67) and
       n5["at"].get(PLOD) == ("armor", 120), {k[:8]: v for k, v in n5["at"].items() if k in given})
    ok("... named and owned as their mods say", n5["items"][JUMP]["name"] == "Jump Boots" and
       n5["items"][JUMP]["mod_uuid"] == elef.uuid and n5["items"][PLOD]["name"] == "Prismatic Plodders" and
       n5["items"][PLOD]["on"], n5["items"].get(JUMP))
    n6 = levelrefs.slot_numbers([elef], on2, reg2, given={})
    ok("a format 2 item the last start didn't number: no number (its old registry one isn't used), not offered",
       JUMP not in n6["at"] and not n6["items"][JUMP]["on"] and not levelrefs.picker_items(n6))
    boots = {"normal": {"gimmicks": [{"name": "setItem", "params": words(0, 0, w("consumable", 64), 0, 0, w("weapon", 3))}]},
             "chest_pools": [{"id": "p", "items": [w("consumable", 65), w("armor", 120)]}],
             "item_slots": {JUMP: {"kind": "consumable", "index": 64, "name": "Jump Boots",
                                   "mod": {"uuid": elef.uuid, "name": "Enhanced Level Editor Features"}},
                            SPEED: {"kind": "consumable", "index": 65, "name": "Speed Boots"}}}
    pb2, notes = levelrefs.prepare(boots, n5, MODS, names)
    ok("a level placing the boots at their format 1 numbers gives them at the format 2 start's",
       pb2["normal"]["gimmicks"][0]["params"] == words(0, 0, w("consumable", 66), 0, 0, w("weapon", 3)) and
       pb2["chest_pools"][0]["items"] == [w("consumable", 67), w("armor", 120)] and len(notes) == 2, (pb2, notes))
    ok("... its map: the boots at their new numbers, and the format 2 armour it gives by number now named by UUID",
       pb2["item_slots"][JUMP]["index"] == 66 and pb2["item_slots"][SPEED]["index"] == 67 and
       pb2["item_slots"].get(PLOD, {}).get("index") == 120, pb2["item_slots"])
    pk5 = levelrefs.picker_items(n5)
    ok("pickers list the format 2 items with this start's numbers",
       {x["uuid"]: x["id"] for x in pk5} == {JUMP: w("consumable", 66), SPEED: w("consumable", 67), PLOD: w("armor", 120)}, pk5)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---- the tools' own mods by uuid; the build and its chapter
# (glyphs no longer ships, 2026-12-02: a player's added copy counts as the tools' own, shippedmods.added_copies; the
# one built for Dana's pull requests stands in for it)
from hodlib import shippedmods  # noqa: E402
shippedmods.added_copies = lambda added_dir=None: [os.path.join(ROOT, "tools", "dana_mods", "glyphs.hodmod")]
bm = levelrefs.builtin_mods()
by = {v["id"]: u for u, v in bm.items()}
ok("built-in mods by their stored uuids", by.get("collision-shapes") == "0269e513-dc78-5ec0-896b-21ec5404af07" and
   "hidden-warp" in bm[by["collision-shapes"]]["features"], sorted(by))
ok("glyphs is the seed's owner", by.get("glyphs") == itemslots.SEED_OWNER["b13f8b09-daa8-535d-96e0-7649388a674e"])
lvl0 = {"item_slots": {A: {"kind": "glyph", "index": 40, "name": "A", "mod": {"uuid": by["glyphs"], "name": "Glyphs"}}},
        "normal": {"gimmicks": [{"name": "treasureBox", "params": words(0, 0, 0, 0, w("glyph", 40), 1000, 0)}]}}
ok("a level giving a slot item needs its mod (by id on this PC)", "glyphs" in build_package.needed_game_mods(lvl0))

scratch = tempfile.mkdtemp(prefix="levelrefs_build_")
saved_numbers = levelrefs.NUMBERS
try:
    lvl = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    lvl.update(package=31, chapter=31, stage="stage31_99", name="zz_levelrefs_test", id="zzlevelrefs")
    gim = lvl["normal"].setdefault("gimmicks", [])
    chest = dict(next(x for x in gim if str(x.get("name")).lstrip("+") == "treasureBox"), params=words(0, 0, 0, 0, w("glyph", 40), 1000, 0)) \
        if any(str(x.get("name")).lstrip("+") == "treasureBox" for x in gim) else None
    if chest is None:
        chest = {"name": "treasureBox", "x": 64, "y": 64, "params": words(0, 0, 0, 0, w("glyph", 40), 1000, 0)}
    gim.append(chest)
    U = identity.mint()
    lvl["item_slots"] = {U: {"kind": "glyph", "index": 40, "name": "Old name", "mod": {"uuid": by["glyphs"], "name": "Glyphs"}}}
    levelrefs.NUMBERS = lambda: {"at": {U: ("glyph", 44)}, "items": {U: {"kind": "glyph", "index": 44, "name": "New name",
                                                                          "mod_uuid": by["glyphs"], "mod_title": "Glyphs", "on": True}}}
    r = build_package.build(dict(lvl, custom_time_limit=True, time_limit_minutes=12), install=False, out_dir=os.path.join(scratch, "a"))
    ok("the build moves the word to this PC's number and says so", r["item_slots"][U]["index"] == 44 and
       any("New name" in x for x in r["warnings"]), (r["item_slots"], r["warnings"]))
    built = json.load(open(os.path.join(r["path"], "editor_project.json"), encoding="utf-8"))
    ok("... the built level holds the new word", any(x.get("params") == words(0, 0, 0, 0, w("glyph", 44), 1000, 0)
                                                     for x in built["normal"]["gimmicks"]))
    ok("... the caller's level is not changed", chest["params"] == words(0, 0, 0, 0, w("glyph", 40), 1000, 0))
    ok("... needs: ids for this loader, uuids beside them", "glyphs" in r["needs_hodmods"] and "collision-shapes" in r["needs_hodmods"]
       and {by["glyphs"], by["collision-shapes"]} <= {x["uuid"] for x in r["needs_mods"]}, (r["needs_hodmods"], r["needs_mods"]))
    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzlevelrefs", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "needs_mods": r["needs_mods"], "item_slots": r["item_slots"],
           "time_limit": r["time_limit"], "made_with": version.made_with(version.EDITOR, level_format=8)}
    pk = os.path.join(scratch, "t" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk, man)
    info = chapterpack.read_manifest(pk)
    ok("the .hodchapter: needs by uuid, ids worked out here, the item map", sorted(info["needs_hodmods"]) == sorted(r["needs_hodmods"])
       and {x["uuid"] for x in info["needs_mods"]} == {x["uuid"] for x in r["needs_mods"]} and U in info["item_slots"], info)
    chapterpack.export_package(r["path"], hdr, pk, dict(man, needs_hodmods=["glyphs-old-name", "time-limit"]))
    info = chapterpack.read_manifest(pk)
    ok("... a stale id beside the uuids is not used (the uuid's id here is)", "glyphs-old-name" not in info["needs_hodmods"]
       and "glyphs" in info["needs_hodmods"], info["needs_hodmods"])
    chapterpack.export_package(r["path"], hdr, pk, dict(man, needs_mods=None, needs_hodmods=["glyphs"]))
    info = chapterpack.read_manifest(pk)
    ok("... a pack from before uuids: its ids read (legacy) and given uuids", "glyphs" in info["needs_hodmods"] and
       by["glyphs"] in {x["uuid"] for x in info["needs_mods"]}, info)
    identity.LEGACY_NAMES = False
    try:
        try:
            chapterpack.read_manifest(pk)
            ok("... legacy off: refused", False)
        except chapterpack.PackError as e:
            ok("... legacy off: refused", "older version" in str(e), str(e))
    finally:
        identity.LEGACY_NAMES = True
    chapterpack.export_package(r["path"], hdr, pk, man)
    empty = os.path.join(scratch, "no_mods")
    os.makedirs(empty)
    levelrefs.BUILTIN_DIR = empty
    try:
        info = chapterpack.read_manifest(pk)
        ok("no built-in mods readable here: the pack's own ids are kept (no fake 'uuid-' needs)",
           sorted(info["needs_hodmods"]) == sorted(r["needs_hodmods"]), info["needs_hodmods"])
    finally:
        levelrefs.BUILTIN_DIR = None
finally:
    levelrefs.NUMBERS = saved_numbers
    shutil.rmtree(scratch, ignore_errors=True)

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print(("ok   " if good else "FAIL ") + what + ("" if good else "  -> %r" % (detail,)))
print("%d checks, %d failed" % (len(out), len(bad)))
sys.exit(1 if bad else 0)
