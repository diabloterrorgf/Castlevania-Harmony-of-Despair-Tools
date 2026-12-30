"""OpenHoD move slots, the tools' side (T-recomp-fork-moveslots-tools; docs/research/OPENHOD_MOVE_SLOTS.md §3, §4.1,
§4.2, §5, §8 row 8), outside the game: extension ids as the fork's codec gives them (src/hod/items/items.h), numbering
with no per-kind cap on an OpenHoD build with "item-ext-ids" (and the stock cap everywhere else), the items' slot /
shot / motion declarations, hodmods\\items.json, "character_layout" (hodlib/charlayout.py) in a .hodmod, in the Mod
Loader's scan and in the Character Builder. Nothing is installed and the game is never started.
  py -3 -I tools/modloader/test_moveslots_tools.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import charlayout, hodmod, itemslots  # noqa: E402
from modloader import hodmods  # noqa: E402
from modloader import test_itemslots as T  # noqa: E402

FAILS = []
check = T.check
raises = T.raises

# (the fork's static type table at 0x821D4878: items.h's comment, the game's own numbers)
TYPE_TABLE = (0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331)


def fork_id_of(t, index):
    """items.h IdOf, written out again: T[t] + index in the stock range, else 0x10000 + (t << 20) + (index - range)."""
    rng = TYPE_TABLE[t + 1] - TYPE_TABLE[t]
    return TYPE_TABLE[t] + index if index < rng else 0x10000 + (t << 20) + (index - rng)


def test_ids():
    ok = True
    for k in itemslots.KINDS.values():
        n = itemslots.stock_range(k.name)
        ok &= TYPE_TABLE[k.type] == k.base and TYPE_TABLE[k.type + 1] - TYPE_TABLE[k.type] == n
        for i in (0, k.official, n - 1, n, n + 1, n + 12345, n + itemslots.EXT_SPAN - 1):
            v = itemslots.value(k.name, i, "id")
            ok &= v == fork_id_of(k.type, i) and itemslots.index_of_id(v) == (k.name, i)
    check(ok, "ids: every kind's stock and extension ids are the fork codec's, and index_of_id gives them back")
    check(itemslots.value("glyph", 100, "index") == 100, "value: an index past the range as an index is itself")
    check(itemslots.value("glyph", 120, "ref") == 9 << 16 | 120, "value: ref form up to 0xFFFF")
    raises(lambda: itemslots.value("consumable", 0x10000, "ref"), "value: an index past 0xFFFF has no ref form", "ref")
    check(itemslots.index_of_id(8331) is None and itemslots.index_of_id(0x10000 + (2 << 20)) is None,
          "index_of_id: no kind for the end of the stock ids or an extension id of type 2")
    check(itemslots.index_cap("glyph") == 100 and itemslots.index_cap("glyph", True) == 100 + itemslots.EXT_SPAN,
          "index_cap: the stock range, or that plus the extension span")


def full_glyphs():
    """Every glyph index 8-99 taken by another table: the stock range is full."""
    return {"glyph": set(range(8, 100))}


def test_assign():
    items = T.parsed(T.glyph("a", tested=8), T.glyph("b", tested=9), mod="ext")
    s = itemslots.assign({}, [T.W("ext", items)], full_glyphs())
    check(all("no free glyph index" in s.errors.get(T.MU("ext"), "") for _ in (0,)),
          "assign: the stock range full, no extension ids: no index (as before)")
    s = itemslots.assign({}, [T.W("ext", items)], full_glyphs(), ext=True)
    at = sorted(i for _k, i in s.at.values())
    check(not s.errors and at == [100, 101], "assign ext: the stock range full, the items go on past it (%s)" % at)
    info = s.info(T.IU("ext", "a"))
    check(info["id"] == 0x10000 + (9 << 20) and info["index"] == 100, "assign ext: info's id is the extension id")
    s2 = itemslots.assign({}, [T.W("ext", items)], {"glyph": {8}}, ext=True)
    check(sorted(i for _k, i in s2.at.values()) == [10, 11],
          "assign ext: stock indexes first while any is free (8, 9: the glyphs mod's seeds)")
    late = T.parsed(T.glyph("c", tested=130), mod="ext")
    s3 = itemslots.assign({}, [T.W("ext", late)], {}, ext=True)
    check(list(s3.at.values()) == [("glyph", 10)],
          "assign ext: a tested index past the range takes a stock index while one is free (%s)" % list(s3.at.values()))
    s4 = itemslots.assign({}, [T.W("ext", late)], full_glyphs(), ext=True)
    check(list(s4.at.values()) == [("glyph", 130)], "assign ext: the stock range full, it takes its tested index")
    s5 = itemslots.assign(s.registry, [T.W("ext", items)], full_glyphs())
    notes = " ".join(s5.notes.get(T.MU("ext"), []))
    check("no free glyph index" in s5.errors.get(T.MU("ext"), "") and "only an OpenHoD build has" in notes,
          "assign on a game without extension ids: a registry index past the range moves (a note), none is free")
    s6 = itemslots.assign(s.registry, [T.W("ext", items)], {"glyph": {8}})
    check(sorted(i for _k, i in s6.at.values()) == [10, 11] and "OpenHoD" in " ".join(s6.notes.get(T.MU("ext"), [])),
          "assign on the older PC build: extension indexes come back into the stock range when it has room")
    capped = T.parsed(dict(T.glyph("d", tested=50), max_index=60), mod="ext")
    s7 = itemslots.assign({}, [T.W("ext", capped)], full_glyphs(), ext=True)
    check("max_index" in s7.errors.get(T.MU("ext"), ""), "assign ext: a max_index still caps (no extension id past it)")


def test_decls():
    g = T.glyph("a", slot="special", shot={"type": 3, "module": T.MU("shotmod")}, motion="cast")
    b = itemslots.parse_block([g])[0]
    check(b["slot"] == "special" and b["shot"] == {"type": 3, "module": T.MU("shotmod")} and b["motion"] == "cast",
          "decls: slot, shot and motion parse")
    check("slot" not in itemslots.parse_block([T.glyph("a")])[0], "decls: left out, no key")
    check(itemslots.parse_block([T.glyph("a", motion=239)])[0]["motion"] == 239, "decls: a motion id")
    raises(lambda: itemslots.parse_block([T.glyph("a", slot="hands")]), "decls: an unknown slot", "slot is one of")
    raises(lambda: itemslots.parse_block([T.glyph("a", shot={"type": 300, "module": T.MU("m")})]),
           "decls: a shot type past 255", "shot.type")
    raises(lambda: itemslots.parse_block([T.glyph("a", shot={"type": 3, "module": "not-a-uuid"})]),
           "decls: a shot module that is no uuid", "shot.module")
    raises(lambda: itemslots.parse_block([T.glyph("a", shot={"type": 9, "module": T.MU("m")})]),
           "decls: a glyph's shot type is 3 (the factory type), not its item type 9", "shot.type for a glyph is 3")
    check(all(itemslots.parse_block([dict(T.glyph("a"), kind=k, tested_index=60, shot={"type": t, "module": T.MU("m")})]
                                    )[0]["shot"]["type"] == t
              for k, t in itemslots.SHOT_TYPE.items() if k == "glyph"),
          "decls: the kind's own shot type is taken")
    m = dict(T.glyph("a"), kind="martial", tested_index=60, **{"from": "data/player/martialartsset.dat"})
    raises(lambda: itemslots.parse_block([dict(m, shot={"type": 3, "module": T.MU("m")})]),
           "decls: martial arts declare no shot (no launcher)", "no shot launcher")
    raises(lambda: itemslots.parse_block([T.glyph("a", motion="spin")]), "decls: an unknown motion", "motion")
    raises(lambda: itemslots.parse_block([T.glyph("a", motion=True)]), "decls: motion true", "motion")
    w = dict(T.glyph("a"), kind="weapon", tested_index=150, **{"from": "data/player/weaponset.dat"})
    raises(lambda: itemslots.parse_block([dict(w, slot="special")]), "decls: a weapon's slot comes from its row",
           "comes from its row")
    items = T.parsed(T.glyph("a", slot="special", motion="throw"), T.glyph("b", tested=9), mod="ext")
    s = itemslots.assign({}, [T.W("ext", items)], full_glyphs(), ext=True)
    d = itemslots.items_decls(s, [{"character": T.MU("c"), "sets": 3}])
    want = {"version": 1, "items": [
        {"uuid": T.IU("ext", "a"), "id": 0x10000 + (9 << 20), "kind": "glyph", "slot": "special", "motion": "throw"},
        {"uuid": T.IU("ext", "b"), "id": 0x10000 + (9 << 20) + 1, "kind": "glyph"}],
        "layouts": [{"character": T.MU("c"), "sets": 3}]}
    check(d == want, "items_decls: items in kind/index order with their declarations, and the layouts")
    # menu_category (weapons): a stock category with a page or a new category's name; the names are listed once
    raises(lambda: itemslots.parse_block([T.glyph("a", menu_category=4)]), "decls: menu_category on a glyph",
           "for weapons")
    raises(lambda: itemslots.parse_block([dict(w, menu_category=3)]), "decls: category 3 has no page", "menu_category")
    raises(lambda: itemslots.parse_block([dict(w, menu_category="")]), "decls: an empty category name", "menu_category")
    raises(lambda: itemslots.parse_block([dict(w, menu_category=True)]), "decls: menu_category true", "menu_category")
    ws = T.parsed(dict(w, id="w1", menu_category="Scythes"), dict(w, id="w2", tested_index=151, menu_category=4),
                  dict(w, id="w3", tested_index=152, menu_category="Scythes"), mod="wc")
    s2 = itemslots.assign({}, [T.W("wc", ws)], {})
    d2 = itemslots.items_decls(s2)
    check([e.get("menu_category") for e in d2["items"]] == ["Scythes", 4, "Scythes"] and
          d2.get("weapon_categories") == [{"name": "Scythes"}], "items_decls: menu categories and the new names once")
    check("weapon_categories" not in d, "items_decls: no weapon_categories without a named category")
    # glyph (weapons): true or false, written only when it is given
    raises(lambda: itemslots.parse_block([T.glyph("a", glyph=True)]), "decls: glyph on a glyph", "glyph is for weapons")
    for bad in (1, "yes", None):
        raises(lambda: itemslots.parse_block([dict(w, glyph=bad)]), "decls: glyph %r" % (bad,), "true or false")
    gs = T.parsed(dict(w, id="w1", glyph=True), dict(w, id="w2", tested_index=151, glyph=False),
                  dict(w, id="w3", tested_index=152), mod="wg")
    d3 = itemslots.items_decls(itemslots.assign({}, [T.W("wg", gs)], {}))
    check([e.get("glyph", "none") for e in d3["items"]] == [True, False, "none"], "items_decls: a weapon's glyph, both ways")


C1, C2 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
GROUP = {"name": "familiar", "slots": 1, "accepts": ["soul:enchant"], "title": {"en": "Familiar"}}


def test_layout():
    e = charlayout.parse([{"character": C1, "sets": 3}])
    check(e == [{"character": C1, "sets": 3, "groups": []}], "layout: one line raises a character's sets")
    g = charlayout.parse([{"character": C2, "groups": [GROUP]}], [C2])
    many = [dict(GROUP, name="g%d" % k, slots=20) for k in range(20)]
    big = charlayout.parse([{"character": C2, "sets": 30, "groups": many}], [C2])[0]
    check(big["sets"] == 30 and len(big["groups"]) == 20 and big["groups"][19]["slots"] == 20,
          "layout: 30 skill sets and 20 groups of 20 slots")
    check(len(charlayout.parse([{"character": T.MU("many%d" % k), "sets": 2} for k in range(100)])) == 100,
          "layout: one mod for 100 characters")
    raises(lambda: charlayout.parse([{"character": C2, "groups": [dict(GROUP, slots=65536)]}], [C2]),
           "layout: 65536 slots in a group", "slots", charlayout.LayoutError)
    old = [dict(GROUP, name="g%d" % k, slots=16) for k in range(8)]
    check(not charlayout.past_old_builds(charlayout.parse([{"character": C2, "sets": 16, "groups": old}], [C2])) and
          all(what in charlayout.past_old_builds(charlayout.parse([e], [C2])) for what, e in (
              ("17 skill sets", {"character": C1, "sets": 17}),
              ("9 slot groups", {"character": C2, "groups": old + [dict(GROUP, name="g8")]}),
              ("17 slots", {"character": C2, "groups": [dict(GROUP, slots=17)]}))),
          "layout: what an OpenHoD build without the feature leaves out is named, the old limits are not")
    check(g[0]["groups"][0]["title"]["ja"] == "Familiar" and g[0]["sets"] == 1, "layout: own character's groups")
    raises(lambda: charlayout.parse([{"character": C1, "groups": [GROUP]}], [C2]),
           "layout: groups for a character the mod doesn't add", "only for a character this mod adds",
           charlayout.LayoutError)
    raises(lambda: charlayout.parse([{"character": C1, "sets": 65536}]), "layout: 65536 sets", "sets", charlayout.LayoutError)
    raises(lambda: charlayout.parse([{"character": C1}]), "layout: the stock layout", "stock layout",
           charlayout.LayoutError)
    raises(lambda: charlayout.parse([{"character": C2, "groups": [dict(GROUP, name="skills")]}], [C2]),
           "layout: a stock group's name", "stock group", charlayout.LayoutError)
    for a in (["subweapon"], ["soul"], ["glyph:skill"], ["glyph", "glyph:special"]):   # (groups.cpp HostOf: no stock slot)
        raises(lambda: charlayout.parse([{"character": C2, "groups": [dict(GROUP, accepts=a)]}], [C2]),
               "layout: a group the game would leave out (%s)" % a, "leaves out", charlayout.LayoutError)
    for a in (["weapon"], ["armor"], ["subweapon:special"], ["glyph:enchant"]):
        check(charlayout.parse([{"character": C2, "groups": [dict(GROUP, accepts=a)]}], [C2])[0]["groups"][0]["accepts"] == a,
              "layout: a group the game takes (%s)" % a)
    raises(lambda: charlayout.parse([{"character": C2, "groups": [dict(GROUP, accepts=["weapon:special"])]}], [C2]),
           "layout: a slot on a kind without one", "slot", charlayout.LayoutError)
    raises(lambda: charlayout.parse([{"character": C1, "sets": 2}, {"character": C1, "sets": 3}]),
           "layout: one character twice", "twice", charlayout.LayoutError)
    w = charlayout.parse([{"character": C1, "pages": "weapon_categories"}])
    check(w == [{"character": C1, "sets": 1, "groups": [], "pages": "weapon_categories"}],
          "layout: pages alone, on a character the mod need not add")
    for bad in ("soul_categories", None, True):
        raises(lambda: charlayout.parse([{"character": C1, "pages": bad}]), "layout: pages %r" % bad, "pages",
               charlayout.LayoutError)
    s3 = charlayout.parse([{"character": C1, "sets": 3}])
    for order in ([("m1", "Pages", w), ("m2", "Sets", s3)], [("m1", "Sets", s3), ("m2", "Pages", w)]):
        out, notes, errors = charlayout.merged(order)
        check(out == [{"character": C1, "sets": 3, "pages": "weapon_categories"}] and not notes and not errors,
              "layout: one mod's pages and another's sets both hold (%s first)" % order[0][1])
    check(itemslots.items_decls(itemslots.assign({}, [], {}, ext=True), charlayout.merged([("m1", "P", w)])[0])
          ["layouts"] == [{"character": C1, "sets": 1, "pages": "weapon_categories"}],
          "layout: pages reach items.json's layouts")
    a, b = charlayout.parse([{"character": C1, "sets": 3}]), charlayout.parse([{"character": C1, "sets": 2}])
    out, notes, errors = charlayout.merged([("m1", "Two", b), ("m2", "Three", a)])
    check(out == [{"character": C1, "sets": 3}] and "m1" in notes and not errors,
          "merged: the highest sets wins, the lower one's mod gets a note")
    g2 = charlayout.parse([{"character": C2, "groups": [GROUP]}], [C2])
    out, notes, errors = charlayout.merged([("m1", "One", g), ("m2", "Two", g2)])
    check("m2" in errors and out == [{"character": C2, "sets": 1, "groups": g[0]["groups"]}],
          "merged: a second mod's groups for one character: an error, the first keeps them")


def test_hodmod():
    m = T.stamp({"format": "hodmod", "format_version": 1, "id": "sets", "version": 1, "title": "Three sets",
                 "needs": [charlayout.CAPABILITY], "character_layout": [{"character": C1, "sets": 3}]})
    p = hodmod.parse_manifest(m) if hasattr(hodmod, "parse_manifest") else None
    if p is None:
        print("skip hodmod: no parse_manifest")
        return
    check(p["character_layout"] == [{"character": C1, "sets": 3, "groups": []}],
          "hodmod: a mod with only character_layout parses (no groups needed)")
    raises(lambda: hodmod.parse_manifest(dict(m, character_layout=[{"character": C1, "sets": 0}])),
           "hodmod: a bad character_layout", "sets")
    raises(lambda: hodmod.parse_manifest(dict(m, needs=["file-overlay"])), "hodmod: character_layout without its need",
           charlayout.CAPABILITY)
    raises(lambda: hodmod.parse_manifest({k: v for k, v in m.items() if k != "character_layout"}),
           "hodmod: the need without character_layout", charlayout.CAPABILITY)


def test_scan_layouts():
    class P:
        def __init__(self, u, title, cl):
            self.uuid, self.id, self.m = u, title.lower(), {"title": title, "character_layout": cl}
    a = P("u1", "One", charlayout.parse([{"character": C2, "groups": [GROUP]}], [C2]))
    b = P("u2", "Two", charlayout.parse([{"character": C2, "groups": [GROUP]}], [C2]))
    c = P("u3", "Off", charlayout.parse([{"character": C1, "sets": 4}]))
    found = [(None, False, (a,)), (None, False, (b,)), (None, False, (c,))]
    saved = {"one": {"enabled": True}, "two": {"enabled": True}, "off": {"enabled": False}}
    s = itemslots.Slots()
    lay = hodmods.Mods.char_layouts(found, saved, s)
    sets = P("u4", "Sets", charlayout.parse([{"character": C1, "sets": 3}]))
    act = [{"patch": a}, {"patch": sets}, {"patch": None}]
    check(hodmods.Mods.start_layouts(act) == [{"character": C1, "sets": 3}, lay[0]] and
          hodmods.Mods.start_layouts([{"patch": a}]) == lay and hodmods.Mods.start_layouts([]) == [],
          "start_layouts: only the mods that go in (a mod that is on but left out gives no sets)")
    check("u2" in s.errors and lay == [{"character": C2, "sets": 1, "groups": a.m["character_layout"][0]["groups"]}],
          "scan: a clash makes the later mod incompatible; a mod that is off gives nothing (%s)" % lay)


def test_scan_big_layouts():
    """A layout past the old limits: on for an OpenHoD build with the feature, the mod incompatible on one without."""
    class P:
        def __init__(self, u, title, cl):
            self.uuid, self.id, self.m = u, title.lower(), {"title": title, "character_layout": cl}
    big = P("u1", "Big", charlayout.parse([{"character": C1, "sets": 30}]))
    small = P("u2", "Small", charlayout.parse([{"character": C1, "sets": 4}]))
    found = [(None, False, (big,)), (None, False, (small,))]
    saved = {"big": {"enabled": True}, "small": {"enabled": True}}
    s = itemslots.Slots()
    check(hodmods.Mods.char_layouts(found, saved, s, True) == [{"character": C1, "sets": 30}] and not s.errors,
          "scan: 30 skill sets on a build that reads them")
    s = itemslots.Slots()
    lay = hodmods.Mods.char_layouts(found, saved, s, False)
    check(lay == [{"character": C1, "sets": 4}] and list(s.errors) == ["u1"] and "30 skill sets" in str(s.errors["u1"]),
          "scan: on an older build that mod is incompatible and says why, the other still counts (%s, %s)" % (lay, s.errors))
    s = itemslots.Slots()
    check(hodmods.Mods.char_layouts(found[:1], saved, s, False) == [] and "u1" in s.errors,
          "scan: no layout left")


def test_charbuild():
    try:
        from charhost import charbuild
    except ImportError as e:
        print("skip charbuild: %s" % e)
        return
    base = {"schema": charbuild.SCHEMA, "name": "Tester", "frame": "shanoa",
            "uuids": [T.MU("cb1"), C1, T.MU("cb3")]}
    try:
        p = charbuild.check(dict(base, slots={"sets": 3}))
    except charbuild.BuildError as e:
        check(False, "charbuild: slots parse (%s)" % e)
        return
    check(p["slots"] == {"sets": 3, "groups": []}, "charbuild: the slots part")
    check(charbuild.check(dict(base, slots={"sets": 1}))["slots"] is None and charbuild.check(base)["slots"] is None,
          "charbuild: one set and no groups is the stock layout (none)")
    raises(lambda: charbuild.check(dict(base, slots={"sets": 65536})), "charbuild: 65536 sets", "sets", charbuild.BuildError)
    raises(lambda: charbuild.check(dict(base, slots={"pages": 2})), "charbuild: an unknown slots key", "slots",
           charbuild.BuildError)
    g = charbuild.check(dict(base, slots={"sets": 2, "groups": [GROUP]}))
    check(g["slots"]["groups"][0]["name"] == "familiar", "charbuild: extra groups for the built character")


def test_shot_files():
    bm, SM = T.MU("shotmod"), T.MU("twoshots")
    one = {"enemies": [{"id": "a", "slot": 0x87A00000, "shot": True}, {"id": "e", "slot": 0x86000000, "shot": False}]}
    two = {"enemies": [{"id": "x", "slot": 0x87A00000, "shot": True}, {"id": "y", "slot": 0x87B00000, "shot": True}]}
    mods = {bm: ("One", one, {"dllshotAbc": 0x87A00000}), SM: ("Two", two, {"dllshotXyz": 0x87A00000,
                                                                          "dllshotYyy": 0x87B00000})}

    def shot_of(**sh):
        items = T.parsed(T.glyph("a", shot=dict({"type": 3}, **sh)), mod="ext")
        s = itemslots.assign({}, [T.W("ext", items)], full_glyphs(), ext=True)
        itemslots.shot_files(s, mods)
        return s, itemslots.items_decls(s)["items"][0].get("shot")
    s, sh = shot_of(module=bm)
    check(sh == {"type": 3, "module": bm, "file": "dllshotAbc.dll"} and not s.notes,
          "shot_files: a mod's only shot line gives its kit module's file, a bare name")
    s, sh = shot_of(module=SM, line="y")
    check(sh["file"] == "dllshotYyy.dll" and "line" not in sh, "shot_files: the line named picks its module")
    s, sh = shot_of(module="dllshotGlyphGlobus")
    check(sh["file"] == "dllshotGlyphGlobus.dll", "shot_files: a named shot module is its own file")
    for why, kw, text in (("several lines, none named", {"module": SM}, "2 shot lines"),
                          ("a line the mod lacks", {"module": SM, "line": "z"}, "no such shot line"),
                          ("a mod that is not on", {"module": T.MU("gone")}, "is not on")):
        s, sh = shot_of(**kw)
        check("file" not in sh and text in " ".join(s.notes.get(T.MU("ext"), [])),
              "shot_files: %s: no file, a note on the item's mod" % why)
    mods[bm] = ("One", one, {})
    s, sh = shot_of(module=bm)
    check("file" not in sh and "no shot module" in " ".join(s.notes.get(T.MU("ext"), [])),
          "shot_files: a shot line with no kit module: no file, a note")
    raises(lambda: itemslots.parse_block([T.glyph("a", shot={"type": 3, "module": "dllshotAb", "line": "x"})]),
           "decls: a line with a named module", "shot.line")


def main():
    for t in (test_ids, test_assign, test_decls, test_shot_files, test_layout, test_hodmod, test_scan_layouts,
              test_scan_big_layouts,
              test_charbuild):
        t()
    fails = T.FAILS
    print("\n%s" % ("all passed" if not fails else "%d failed" % len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
