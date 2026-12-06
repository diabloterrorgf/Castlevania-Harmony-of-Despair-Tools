"""The item icon merge as built (spec v0.21 G, "Item icon merge, as built"): icons with an id move to the next free cell
when theirs is taken (item_icons.place_icons), and a mod's {"icon": id} references in table-edit params and item_slots
"set" values take the cell this start gave them. Synthetic sheets and files; no game is started.

  python tools/hodlib/test_icon_merge.py
"""
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import hodmod, item_icons as ii, resrecipes  # noqa: E402

FAILS = []
SUB = "data/gimmick/icon/icon00_sub.dds"
DEF = "data/player/test.def"


def check(ok, what):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        FAILS.append(what)


def raises(fn, exc, text, what):
    try:
        fn()
    except exc as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (nothing raised)")


def sheet(taken=()):
    """A 256x128 A1R5G5B5 sheet: cells 0-36 drawn (the game's) and `taken`, the rest empty."""
    h = bytearray(128)
    h[:4] = b"DDS "
    struct.pack_into("<II", h, 12, 128, 256)
    struct.pack_into("<I", h, 88, 16)
    struct.pack_into("<4I", h, 92, 0x7C00, 0x3E0, 0x1F, 0x8000)
    out = bytearray(h) + bytearray(256 * 128 * 2)
    for c in list(range(37)) + list(taken):
        x0, y0 = c % 16 * 16, c // 16 * 16
        struct.pack_into(">H", out, 128 + ((y0 + 5) * 256 + x0 + 5) * 2, 0xFFFF)
    return bytes(out)


def png(rgb):
    from PIL import Image
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y in range(3, 13):
        for x in range(3, 13):
            im.putpixel((x, y), rgb + (255,))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def sha(b):
    return hashlib.sha256(b).hexdigest()


RED, BLUE = png((255, 0, 0)), png((0, 0, 255))
PX_RED, PX_BLUE = ii.icon_pixels(ii.png_icon(RED)), ii.icon_pixels(ii.png_icon(BLUE))


# ------------------------------------------------------------------------------------------------ place_icons
def place_tests():
    s = sheet(taken=(60,))
    out, got = ii.place_icons(s, [(61, PX_RED, "a")])
    check(got == {"a": 61} and ii.cell_pixels(out, 61) == PX_RED, "a free cell: the icon stays in it")
    out, got = ii.place_icons(s, [(60, PX_RED, "a")])
    check(got == {"a": 61} and ii.cell_pixels(out, 61) == PX_RED and ii.cell_pixels(out, 60) == ii.cell_pixels(s, 60),
          "a taken cell, with an id: the next free cell after it, the other drawing kept")
    out, got = ii.place_icons(s, [(60, PX_RED, "a"), (61, PX_BLUE, None)])
    check(got == {"a": 62} and ii.cell_pixels(out, 61) == PX_BLUE, "a moving icon skips the cells the recipe names")
    raises(lambda: ii.place_icons(s, [(60, PX_RED, None)]), ii.IconError, "taken", "no id: a taken cell is refused")
    full = sheet(taken=range(37, 128))
    raises(lambda: ii.place_icons(full, [(100, PX_RED, "a")]), ii.IconError, "no cell after it is free",
           "no free cell after it: refused")
    first, _ = ii.place_icons(s, [(61, PX_RED, "a")])
    again, got = ii.place_icons(first, [(61, PX_RED, "a")])
    check(again == first and got == {"a": 61}, "its own icon already in the cell: kept there, the same sheet")


# ------------------------------------------------------------------------------------------------ the two kinds' params
def params_tests():
    p = resrecipes.parse("item-icon-art", {"files": {"item_icon.png": "files/a.png", "item_icon2.png": "files/b.png"},
                                           "sheet": "sub", "cell": 60, "cell2": 61, "id": "card", "id2": "orb"})
    check(p["id"] == "card" and p["id2"] == "orb", "item-icon-art takes id and id2")
    check(resrecipes.output("item-icon-art", p, "icon00_sub.cells.json") == ("cells", "sub"),
          "item-icon-art with ids: the cells output")
    plain = resrecipes.parse("item-icon-art", {"files": {"item_icon.png": "files/a.png"}, "sheet": "sub", "cell": 60})
    raises(lambda: resrecipes.output("item-icon-art", plain, "icon00_sub.cells.json"), resrecipes.RecipeError,
           "does not make", "without ids: no cells output")
    for what, bad in (("an id twice", {"id": "a", "id2": "a"}), ("an id with capitals", {"id": "Card"}),
                      ("id2 without its drawing", {"id2": "b"})):
        prm = dict({"files": {"item_icon.png": "files/a.png", "item_icon2.png": "files/b.png"}, "sheet": "sub",
                    "cell": 60, "cell2": 61}, **bad)
        if what == "id2 without its drawing":
            prm = dict({"files": {"item_icon.png": "files/a.png"}, "sheet": "sub", "cell": 60}, **bad)
        raises(lambda: resrecipes.parse("item-icon-art", prm), resrecipes.RecipeError, "", "item-icon-art refused: " +
               what)
    r = ii.parse({"rom": "SLUS_00067", "sheet": "sub", "icons": [{"cell": 81, "relic": 18, "id": "card"},
                                                                 {"cell": 82, "relic": 19}]})
    check(r["icons"][0].get("id") == "card" and "id" not in r["icons"][1], "rom-icon: an icon may have an id")
    check(ii.cells_name("sub") in ii.outputs(r), "rom-icon with an id: the cells output")
    raises(lambda: ii.parse({"rom": "SLUS_00067", "sheet": "sub", "icons": [{"cell": 81, "relic": 18, "id": "a"},
                                                                            {"cell": 82, "relic": 19, "id": "a"}]}),
           ii.IconError, "twice", "rom-icon: an id twice refused")
    s = sheet(taken=(60,))
    out = resrecipes.run("item-icon-art", p, None, lambda rel: s, {"item_icon.png": RED, "item_icon2.png": BLUE})
    cells = json.loads(out["icon00_sub.cells.json"])
    check(cells == {"card": 62, "orb": 61} and ii.cell_pixels(out["icon00_sub.dds"], 62) == PX_RED,
          "item-icon-art run: card moves past the cells it names (61 is orb's), orb stays: %s" % cells)
    check(hodmod.declared_icons([{"build": {"kind": "item-icon-art", "params": dict(p)}}]) ==
          {"card": ("sub", 60), "orb": ("sub", 61)}, "declared_icons: the ids and their tested cells")
    raises(lambda: hodmod.declared_icons([{"build": {"kind": "item-icon-art", "params": dict(p)}}] * 2),
           hodmod.PatchError, "twice", "declared_icons: one id in two overlays refused")


# ------------------------------------------------------------------------------------------------ two mods, rows follow
def merge_tests(tmp):
    """Acceptance 1 as built: mod A and mod B both put an icon in sub cell 60 (on top of another mod's sheet that took
    cell 62). A keeps 60, B moves to 61; B's def-field row names {"icon": "card"} and gets 61 while it is checked with
    the tested 60; a second build gives the same numbers."""
    game = os.path.join(tmp, "game")
    os.makedirs(os.path.join(game, "data", "gimmick", "icon"))
    os.makedirs(os.path.join(game, "data", "player"))
    base = sheet()
    with open(os.path.join(game, *SUB.split("/")), "wb") as f:
        f.write(base)
    with open(os.path.join(game, *DEF.split("/")), "wb") as f:
        f.write(bytes(16))
    pa = {"files": {"item_icon.png": "files/a.png"}, "sheet": "sub", "cell": 60, "id": "blade"}
    pb = {"files": {"item_icon.png": "files/b.png"}, "sheet": "sub", "cell": 60, "id": "card"}
    a_sheet = resrecipes.run("item-icon-art", pa, None, lambda rel: base, {"item_icon.png": RED})["icon00_sub.dds"]
    b_tested = resrecipes.run("item-icon-art", pb, None, lambda rel: base, {"item_icon.png": BLUE})["icon00_sub.dds"]
    raw_def = {"record": 0, "size": 8, "offset": 2, "type": "u16", "expect": 0, "value": {"icon": "card"}}
    from hodlib import recipes
    tested_def = recipes.parse("def-field", dict(raw_def, value=60))
    def_tested = bytearray(16)
    struct.pack_into(">H", def_tested, 2, 60)

    def ov(i, kind, p, target, expect, made, raw=None, output=None):
        o = {"id": i, "target": target, "if": [], "new": False, "file": None, "expect_sha256": expect,
             "sha256": made, "build": {"kind": kind, "params": p}}
        if output:
            o["build"]["output"] = output
        if raw is not None:
            o["raw_params"] = raw
        return o
    a_ovs = [ov("a-icon", "item-icon-art", resrecipes.parse("item-icon-art", pa), SUB, sha(base), sha(a_sheet),
                output="icon00_sub.dds")]
    b_ovs = [ov("b-icon", "item-icon-art", resrecipes.parse("item-icon-art", pb), SUB, sha(base), sha(b_tested),
                output="icon00_sub.dds"),
             ov("b-row", "def-field", tested_def, DEF, sha(bytes(16)), sha(bytes(def_tested)), raw=raw_def)]

    def mod(name, ovs, files):
        return types.SimpleNamespace(id=name, m={"overlays": ovs, "features": [], "packages": [], "resources": None,
                                                 "characters": None, "item_slots": None}, files=files)
    A = mod("a", a_ovs, {"files/a.png": RED})
    B = mod("b", b_ovs, {"files/b.png": BLUE})

    def build(resolve):
        st = hodmod.Stack(game)
        other = resrecipes.run("item-icon-art", {"files": {"item_icon.png": "files/c.png"}, "sheet": "sub",
                                                 "cell": 62}, None, lambda rel: base,
                               {"item_icon.png": png((0, 255, 0))})["icon00_sub.dds"]
        st.data[SUB], st.by[SUB], st.titles["pkg"], st._layered[SUB] = other, ["pkg"], "Sheet Mod", True
        cells_a, cells_b, notes = {}, {}, []
        got_a, _ = hodmod._overlays(A, {}, game, st, None, notes, runs={}, resolve=resolve, icells=cells_a)
        st.data[SUB], st.by[SUB] = got_a[SUB], ["pkg", "a"]
        st.titles["a"] = "Mod A"
        got_b, _ = hodmod._overlays(B, {}, game, st, None, notes, runs={}, resolve=resolve, icells=cells_b)
        return got_b, cells_a, cells_b, notes, other
    for label, resolve in (("with the start's resolve", lambda v, what: v), ("without one", None)):
        got, ca, cb, notes, other = build(resolve)
        s = got[SUB]
        check(ca == {"blade": 60} and cb == {"card": 61}, "%s: A keeps 60, B moves to 61 (%s, %s)" % (label, ca, cb))
        check(ii.cell_pixels(s, 60) == PX_RED and ii.cell_pixels(s, 61) == PX_BLUE and
              ii.cell_pixels(s, 62) == ii.cell_pixels(other, 62),
              "%s: one sheet with both icons in distinct cells, the sheet mod's icon kept" % label)
        check(struct.unpack_from(">H", got[DEF], 2)[0] == 61, "%s: B's row names the cell its icon got (61)" % label)
        check(not any("tested" in n and DEF in n for n in notes), "%s: the row's tested file still matches (%s)" % (
            label, notes))
    again = build(lambda v, what: v)
    check(again[1:3] == ({"blade": 60}, {"card": 61}) and again[0][SUB] == got[SUB],
          "a second build: the same numbers and sheet")
    # a reference to an icon no overlay before it placed
    C = mod("c", [b_ovs[1]], {})
    raises(lambda: hodmod._overlays(C, {}, game, hodmod.Stack(game), None, [], runs={}, icells={}), hodmod.PatchError,
           "no overlay before it", "a row naming an icon not placed before it: refused")


# ------------------------------------------------------------------------------------------------ the manifest
def manifest_tests():
    m = {"format": "hodmod", "format_version": 1, "id": "icons", "uuid": "11111111-1111-4111-8111-111111111111", "version": 1,
         "needs": ["item-slots", "file-overlay", "sprite-edit", "table-edit"],
         "item_slots": [{"id": "pot", "uuid": "22222222-2222-4222-8222-222222222222", "kind": "consumable", "tested_index": 64, "blank": True,
                         "set": [[0x34, "u16", {"icon": "card"}]], "text": {"en": ["Pot", "A pot."]}}],
         "overlays": [{"id": "card-icon", "target": SUB, "expect_sha256": "0" * 64, "sha256": "1" * 64,
                       "build": {"kind": "item-icon-art", "output": "icon00_sub.dds",
                                 "params": {"files": {"item_icon.png": "files/card.png"}, "sheet": "sub",
                                            "cell": 90, "id": "card"}}},
                      {"id": "row", "target": DEF, "expect_sha256": "2" * 64, "sha256": "3" * 64,
                       "build": {"kind": "def-field", "params": {"record": 0, "size": 8, "offset": 2, "type": "u16",
                                                                 "expect": 0, "value": {"icon": "card"}}}}]}
    try:
        p = hodmod.Patch(hodmod.build_patch(m, {"files/card.png": BLUE}))
    except hodmod.PatchError as e:
        check(False, "the manifest parses (%s)" % e)
        return
    it = p.m["item_slots"][0]
    check(it["set"] == [[0x34, "u16", 90]] and it.get("icon_sets") == [(0, "card")],
          "item_slots: the set holds the tested cell, icon_sets the reference: %s %s" % (it["set"], it.get("icon_sets")))
    row = next(o for o in p.m["overlays"] if o["id"] == "row")
    check(row["build"]["params"]["value"] == 90 and row["raw_params"]["value"] == {"icon": "card"},
          "a def-field row: checked with the tested cell, the reference kept")
    check(p.m["icons"] == {"card": {"sheet": "sub", "cell": 90}}, "the manifest lists its icons with an id")
    bad = json.loads(json.dumps(m))
    bad["overlays"][1]["build"]["params"]["value"] = {"icon": "nope"}
    raises(lambda: hodmod.build_patch(bad, {"files/card.png": BLUE}), hodmod.PatchError, "nope",
           "an unknown icon id refused")
    for junk in (["a"], {"a": 1}, 5):
        bad["overlays"][1]["build"]["params"]["value"] = {"icon": junk}
        raises(lambda: hodmod.build_patch(bad, {"files/card.png": BLUE}), hodmod.PatchError, "as text",
               "an icon reference that is not text refused (%r)" % (junk,))
    bad = json.loads(json.dumps(m))
    bad["item_slots"][0]["set"][0][2] = {"icon": ["a"]}
    raises(lambda: hodmod.build_patch(bad, {"files/card.png": BLUE}), hodmod.PatchError, "as text",
           "an item set icon reference that is not text refused")
    # the loader's item step puts this start's cell in the row
    from modloader import hodmods
    from hodlib import itemslots
    key = it["uuid"]
    slots = types.SimpleNamespace(items={key: it}, owner={key: p.uuid}, at={key: ("consumable", 70)}, segments=[])
    seen = {}
    real = itemslots.build
    itemslots.build = lambda s, read: seen.update(s.items) or {}
    try:
        stack = types.SimpleNamespace(get=lambda rel: None, by={}, titles={}, commit=lambda *a: None)
        hodmods.Mods.item_step(stack, slots, {p.uuid}, {p.uuid: {"card": 93}})
        check(stack.item_error is None and seen[key]["set"] == [[0x34, "u16", 93]] and it["set"] == [[0x34, "u16", 90]],
              "item step: the row gets this start's cell (93), the manifest keeps 90")
        slots.items = {key: it}
        hodmods.Mods.item_step(stack, slots, {p.uuid}, {p.uuid: {}})
        check(stack.item_error and "card" in stack.item_error, "item step: an icon not placed stops the start (%s)" %
              stack.item_error)
    finally:
        itemslots.build = real


if __name__ == "__main__":
    place_tests()
    params_tests()
    tmp = tempfile.mkdtemp()
    try:
        merge_tests(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    manifest_tests()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
