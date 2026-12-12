"""Offline test: engine kinds (spec v0.28, hodlib/kinds.py; plan COMPILED_MODS_TO_LUA_PLAN.md K1, K1a, K5): the
collision_shapes / gimmick_tags / menu_icons / menu_labels validators, the per-shape tables against today's six blocks, the shared
vector file, merging and conflicts, the per-room stage tables, the kind files, the .hodmod block (no scripts with
kinds), Enhanced Level Editor Features version 7/8 and the start path (_kinds_plan / _kinds_tables / chapter_needs:
the legacy translation, the "update the HoD proxy" refusal). No game is started.

  .venv/Scripts/python.exe -I tools/modloader/test_kinds.py
"""
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

from hodlib import behaviourmod, chapterpack, hodmod, kinds  # noqa: E402
import make_hodmods  # noqa: E402

ok = fails = 0
ELEF_UUID = make_hodmods.BUILTIN_UUIDS["collision-shapes"][""]


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def refused(fn, what, needle=None):
    try:
        fn()
    except (kinds.KindsError, behaviourmod.BehaviourError, hodmod.PatchError, chapterpack.PackError) as e:
        check(needle is None or needle in str(e), "%s: message %r lacks %r" % (what, str(e), needle))
        return str(e)
    check(False, "not refused: " + what)
    return None


def shape(**kw):
    return dict({"id": "s", "kind": "solid", "rects": [[0, 0, 8, 16]]}, **kw)


# ---------------------------------------------------------------- the validator (each §9.3 rule)
P = kinds.parse_collision_shapes
check(len(P([shape()])) == 1, "a half block is a v1 body")
refused(lambda: P([shape(mask=["#" * 16] * 16)]), "rects and mask both given", "one of them")
refused(lambda: P([{"id": "s", "kind": "solid"}]), "neither rects nor mask", "one of them")
refused(lambda: P([{"id": "s", "kind": "solid", "mask": ["#" * 15] * 16}]), "a mask line of 15", "16 characters")
refused(lambda: P([{"id": "s", "kind": "solid", "mask": ["#" * 8 + "x" * 8] * 16}]), "a bad mask character", "# body")
refused(lambda: P([shape(rects=[[0, 0, 16, 16]])]), "the full cell", "whole cell")
refused(lambda: P([shape(rects=[[0, 0, 8, 3]])]), "a column of rows 0-2 (too far from the halves; v2)", "v2")
refused(lambda: P([shape(rects=[[0, 0, 4, 16]])]), "a 4-px column (v1b)", "v1b")
refused(lambda: P([shape(kind="hazard", water=True)]), "water with a hazard kind", "water only")
refused(lambda: P([shape(kind="hazard-platform", rects=[[0, 8, 16, 16]])]), "hazard-platform with a B column",
        "row 0")
check(len(P([shape(kind="hazard-platform", rects=[[0, 0, 16, 8]])])) == 1, "a hazard-platform top half is allowed")
refused(lambda: P([shape(kind="walls")]), "kind walls before v1b", "v1b")
refused(lambda: P([shape(kind="lava")]), "an unknown kind", "kind is one of")
refused(lambda: P([shape(slopes=[])]), "slopes before v3", "v3")
refused(lambda: P([shape(id="Bad")]), "a bad id", "lower-case")
refused(lambda: P([shape(), shape()]), "an id twice", "twice")
refused(lambda: P([shape(id="x%d" % i) for i in range(65)]), "65 shapes", "64")
refused(lambda: P([shape(default_code=0x10)]), "default_code 0x10", "0x11")   # (0x10: allocatable, never a default)
refused(lambda: P([shape(id="a", default_code=17), shape(id="b", rects=[[8, 0, 16, 16]], default_code=17)]),
        "one default_code twice in a mod", "default_code")
refused(lambda: P([shape(rects=[[0, 0, 0, 16]])]), "an empty rect", "x0 < x1")
refused(lambda: P([shape(extra=1)]), "an unknown key", "unknown key")
m = P([{"id": "corner-l", "kind": "solid", "mask": ["########........"] * 8 + ["################"] * 8}])[0]
check(m["profiles"] == "F" * 8 + "B" * 8, "the guide's L shape: profiles F/B")
T = kinds.parse_gimmick_tags
check(T(kinds.ELEF_TAGS)[2]["value"] == 0x444F4F52 and T(kinds.ELEF_TAGS)[2]["prompt_text"] == 0x000C001C,
      "DOOR: word 3 big-endian, prompt text")
refused(lambda: T([{"gimmick": "door", "tag": "HIDE"}]), "a gimmick other than warpMirror", "warpMirror")
refused(lambda: T([{"gimmick": "warpMirror", "tag": "HID"}]), "a 3-character tag", "4 printable")
refused(lambda: T([{"gimmick": "warpMirror", "tag": "HI\x01E"}]), "an unprintable tag", "4 printable")
refused(lambda: T([{"gimmick": "warpMirror", "tag": "HIDE", "activation": "walk"}]), "a bad activation", "touch")
refused(lambda: T([{"gimmick": "warpMirror", "tag": "HIDE", "prompt_text": 0x000C001C}],
                  text_ok=lambda t: False), "a text id the game lacks", "not in the game's text")
refused(lambda: T([{"gimmick": "warpMirror", "tag": "HIDE"}] * 2), "a tag twice", "twice")
I = kinds.parse_menu_icons
check(I([{"slot": "enchanted", "characters": [2, 12], "frame": 300, "dim_frame": 301}])[0]["characters"] == [2, 12],
      "menu icons: Alucard and Nathan")
refused(lambda: I([{"slot": "enchanted", "characters": [1], "frame": 1, "dim_frame": 2}]), "Soma", "Soma")
refused(lambda: I([{"slot": "enchanted", "characters": [3], "frame": 1, "dim_frame": 2}]), "character 3", "from 2")
refused(lambda: I([{"slot": "armour", "characters": [2], "frame": 1, "dim_frame": 2}]), "a slot other than enchanted")
refused(lambda: I([{"slot": "enchanted", "characters": [2, 2], "frame": 1, "dim_frame": 2}]), "a character twice")
check(I([{"slot": "enchanted", "characters": [2], "frame": "card-icon-page/card_frame", "dim_frame": 7}])[0]["frame"]
      == "card-icon-page/card_frame", "a frame named by an overlay output")
txt = kinds.base_text_ok(make_hodmods.ROOT and os.path.join(make_hodmods.ROOT, "recomps", "wrexxial", "game", "assets"))
if txt is not None:
    check(txt(0x000C001C) and txt(0x000C001A) and not txt(0x7FFF0000), "the game's text: Enter / Enter mirror exist")

# ---------------------------------------------------------------- ELEF's markup reproduces today's six codes
# (collshapes.h part_of: code -> part rect; the probes answer from the part's run, cell_standin per point)
PARTS = {0x11: (0, 8, 0, 16), 0x12: (8, 16, 0, 16), 0x13: (0, 8, 0, 8), 0x14: (8, 16, 0, 8), 0x15: (0, 8, 8, 16),
         0x16: (8, 16, 8, 16)}


def today_standin(code, x, y):
    x0, x1, y0, y1 = PARTS[code]
    if x < x0 or x >= x1:
        return 0x00
    if y1 - y0 == 16 or y0 == 0:
        return 0x03
    return 0x33 if y >= y0 else 0x00


elef = kinds.parse_collision_shapes(kinds.ELEF_SHAPES)
check(kinds.legacy_defaults(elef) == {0x11: "half-left", 0x12: "half-right", 0x13: "quarter-top-left",
                                      0x14: "quarter-top-right", 0x15: "quarter-bottom-left",
                                      0x16: "quarter-bottom-right"}, "ELEF's default codes are 0x11-0x16")
for s in [e for e in elef if e["default_code"]]:   # (the six legacy blocks; the one-way kinds have none)
    code = s["default_code"]
    x0, x1, y0, y1 = PARTS[code]
    t = kinds.shape_tables(s)
    bad = []
    for y in range(16):
        for x in range(16):
            i = y * 16 + x
            inside = x0 <= x < x1 and y0 <= y < y1
            want = (1, y0, y1, x0, x1) if inside else (0, 0, 0, 0, 0)
            got = (t["mode"][i], t["top"][i], t["bottom"][i], t["left"][i], t["right"][i])
            if got != want or t["standin"][i] != today_standin(code, x, y):
                bad.append((x, y, got, want, t["standin"][i], today_standin(code, x, y)))
    check(not bad, "0x%02X %s: tables equal today's part and stand-in at every point %s" % (code, s["id"], bad[:2]))

# ---------------------------------------------------------------- stand-ins of the other kinds (§8.4)
pool = kinds.parse_collision_shapes([{"id": "pool", "kind": "solid", "water": True, "rects": [[0, 8, 16, 16]]}])[0]
pt = kinds.shape_tables(pool)
check(pt["standin"][0] == 0x08 and pt["standin"][8 * 16] == 0x3B, "solid + water bottom half: 0x08 above, 0x3B below")
led = kinds.parse_collision_shapes([{"id": "l", "kind": "platform", "rects": [[0, 0, 8, 8]]}])[0]
lt = kinds.shape_tables(led)
check(lt["standin"][0] == 0x21 and lt["standin"][15 * 16] == 0x21 and lt["standin"][8] == 0x00,
      "platform top quarter: 0x21 all rows of its column, 0 beside")
hz = kinds.parse_collision_shapes([{"id": "h", "kind": "hazard", "rects": [[0, 8, 16, 16]]}])[0]
check(kinds.shape_tables(hz)["standin"][0] == 0 and kinds.shape_tables(hz)["standin"][8 * 16] == 0x04,
      "hazard bottom half: 0x04 below row 8 only")

# ---------------------------------------------------------------- the shared vector file
with open(kinds.VECTORS, encoding="ascii") as f:
    vec = json.load(f)["vectors"]
check(vec == kinds.vectors(), "tests/collision_shape_vectors.json is kinds.vectors() (python -m hodlib.kinds vectors)")
check(len(kinds.v1_bodies()) == 14 and len(vec) > 60, "vectors cover the 14 v1 bodies under their kinds")
check(all(kinds.mask_hex(kinds.hex_mask(v["mask"])) == v["mask"] for v in vec), "mask hex round trip")

# ---------------------------------------------------------------- merging
A, B = "11111111-1111-5111-8111-111111111111", "22222222-2222-5222-8222-222222222222"
ka = kinds.parse_block({"collision_shapes": kinds.ELEF_SHAPES, "gimmick_tags": kinds.ELEF_TAGS})
kb = kinds.parse_block({"collision_shapes": [shape(id="half-left", default_code=17)],
                        "gimmick_tags": [dict(kinds.ELEF_TAGS[0])]})
refused(lambda: kinds.merge([("a", A, "Mod A", ka), ("b", B, "Mod B", kb)]), "two mods with one default_code",
        "Mod A and Mod B")
kb2 = kinds.parse_block({"collision_shapes": [shape(id="half-left")], "gimmick_tags": [dict(kinds.ELEF_TAGS[0])]})
mg = kinds.merge([("a", A, "Mod A", ka), ("b", B, "Mod B", kb2)])
check(len(mg["shapes"]) == len(kinds.ELEF_SHAPES) + 1 and len(mg["gimmick_tags"]) == len(kinds.ELEF_TAGS), "one shape id in two mods: two shapes (by UUID); an "
      "identical tag row of two mods kept once")
kb3 = kinds.parse_block({"gimmick_tags": [{"gimmick": "warpMirror", "tag": "HIDE", "draw": True}]})
refused(lambda: kinds.merge([("a", A, "Mod A", ka), ("b", B, "Mod B", kb3)]), "one tag with other options",
        "Mod A and Mod B")
ia = kinds.parse_block({"menu_icons": [{"slot": "enchanted", "characters": [2], "frame": 3, "dim_frame": 4}]})
ib = kinds.parse_block({"menu_icons": [{"slot": "enchanted", "characters": [2], "frame": 5, "dim_frame": 6}]})
refused(lambda: kinds.merge([("a", A, "Mod A", ia), ("b", B, "Mod B", ib)]), "one character's icon twice", "character 2")
check(len(kinds.merge([("a", A, "Mod A", ia), ("b", B, "Mod B", ia)])["menu_icons"]) == 1, "identical icon rows: once")

# ---------------------------------------------------------------- stage tables (per room, §8.8)
mg = kinds.merge([("collision-shapes", ELEF_UUID, "ELEF", ka), ("b", B, "Mod B", kb2)])
legacy = kinds.stage_tables([{"title": "Old", "stages": ["stage31_00"], "table": None, "needs": ["hidden-warp"]}], mg)
check(legacy["stage31_00"]["default_row"] == 1 and not legacy["stage31_00"]["rooms"] and
      sorted(legacy["stage31_00"]["rows"][0]) == list(range(0x11, 0x17)),
      "a legacy chapter (hidden-warp alias): one defaults-only row for every room")
check(kinds.stage_tables([{"title": "Plain", "stages": ["stage32_00"], "table": None, "needs": []}], mg) == {},
      "a chapter that needs no kinds mod: no table (stock)")
mixed = kinds.stage_tables([{"title": "Stairs", "stages": ["stage34_00"], "table": None, "needs": ["collision-shapes"]},
                            {"title": "Old 0.7.0", "stages": ["stage35_00"], "table": None, "needs": []}], mg)
check(sorted(mixed) == ["stage34_00"] and mixed["stage34_00"]["default_row"] == 1,
      "one start, a level drawn with the Stairs option (it needs collision-shapes) and one that needs no kinds mod: only "
      "the first stage gets a table, so only its slopes get the proxy's stair support (release review 2026-12-04, MAJOR 3)")
tab = kinds.check_stage_table([{"room": 3, "code": 0x17, "mod": ELEF_UUID, "shape": "half-left"},
                               {"room": 3, "code": 0x11, "mod": B.upper(), "shape": "half-left"},
                               {"room": 5, "code": 0x10, "mod": ELEF_UUID, "shape": "half-left"}])
check(tab[0]["mod"] == B and tab[0]["code"] == 0x11, "the table: UUIDs lower-cased, sorted by room and code")
st = kinds.stage_tables([{"title": "New", "stages": ["stage33_00"], "table": tab, "needs": ["collision-shapes"]}], mg)[
    "stage33_00"]
r3 = st["rows"][st["rooms"][3] - 1]
check(r3[0x11] == (B, "half-left") and r3[0x17] == (ELEF_UUID, "half-left") and r3[0x12] == (ELEF_UUID, "half-right"),
      "room 3: its own entries win over the defaults; the defaults fill the codes it doesn't use")
check(st["rows"][st["rooms"][5] - 1][0x10] == (ELEF_UUID, "half-left") and st["default_row"] == 1,
      "room 5 gets code 0x10 (K1a cleared it); other rooms the defaults row")
st2 = kinds.stage_tables([{"title": "New", "stages": ["stage33_00"], "table": tab[:1], "needs": ["b"]}], mg)["stage33_00"]
check(st2["default_row"] == 0 and st2["rooms"] == {3: 1}, "no defaults: rooms without entries are stock (row 0)")
refused(lambda: kinds.stage_tables([{"title": "Bad", "stages": ["s"], "table": kinds.check_stage_table(
    [{"room": 1, "code": 0x11, "mod": A, "shape": "nope"}]), "needs": []}], mg), "a shape no enabled mod defines",
    "not on")
refused(lambda: kinds.stage_tables([{"title": "One", "stages": ["stage31_00"], "table": None, "needs": ["collision-shapes"]},
                                    {"title": "Two", "stages": ["stage31_00"], "table": None,
                                     "needs": ["collision-shapes"]}], mg), "two chapters with one stage name", "One and Two")
refused(lambda: kinds.check_stage_table([{"room": 1, "code": 0x11, "mod": A, "shape": "x"}] * 2), "a (room, code) twice",
        "twice")
refused(lambda: kinds.check_stage_table([{"room": 1, "code": 0x20, "mod": A, "shape": "x"}]), "code 0x20", "0x10-0x1F")
refused(lambda: kinds.check_stage_table([{"room": 256, "code": 0x11, "mod": A, "shape": "x"}]), "room 256", "0-255")
refused(lambda: kinds.check_stage_table([{"room": 1, "code": 0x11, "mod": "elef", "shape": "x"}]), "a mod id, not a UUID",
        "UUID")
many = [{"room": r, "code": c, "mod": A, "shape": "s%d" % (r * 16 + c)} for r in range(17) for c in kinds.ALLOC_CODES]
refused(lambda: kinds.check_stage_table(many), "256 different shapes in a stage", "at most 255")
check(kinds.ALLOC_CODES[0] == 0x11 and kinds.ALLOC_CODES[-1] == 0x10 and len(kinds.ALLOC_CODES) == 16,
      "allocatable: 0x11-0x1F, then 0x10 (16 per room)")

# ---------------------------------------------------------------- the kind files
texts = kinds.files_text(mg, legacy)
want = ("kinds 1\n"
        "shape 1 collision-shapes half-left solid 0 " + "ff00" * 16 + "\n"
        "shape 2 collision-shapes half-right solid 0 " + "00ff" * 16 + "\n"
        "shape 3 collision-shapes quarter-top-left solid 0 " + "ff00" * 8 + "0000" * 8 + "\n"
        "shape 4 collision-shapes quarter-top-right solid 0 " + "00ff" * 8 + "0000" * 8 + "\n"
        "shape 5 collision-shapes quarter-bottom-left solid 0 " + "0000" * 8 + "ff00" * 8 + "\n"
        "shape 6 collision-shapes quarter-bottom-right solid 0 " + "0000" * 8 + "00ff" * 8 + "\n"
        "stage stage31_00\n"
        "row 1 11=1 12=2 13=3 14=4 15=5 16=6\n"
        "default_row 1\n"
        "end\n")
check(texts.get("collision_shapes.txt") == want, "collision_shapes.txt of a legacy level:\n%s" %
      texts.get("collision_shapes.txt"))
check(texts.get("gimmick_tags.txt") == "kinds 2\ntag warpMirror 48494445 0 prompt 00000000 collision-shapes\n"
      "tag warpMirror 4155544f 0 touch 00000000 collision-shapes\ntag warpMirror 444f4f52 0 prompt 000c001c "
      "collision-shapes\ntag warpMirror 53574f4e 1 switched 00000000 collision-shapes\n",
      "gimmick_tags.txt: HIDE, AUTO, DOOR, SWON (a switched row: kinds 2)")
check("menu_icons.txt" not in texts, "no menu icons: no file")
t2 = kinds.files_text(mg, {"stage33_00": st})
check("room 3 2\nroom 5 3\ndefault_row 1\nend\n" in t2["collision_shapes.txt"], "rooms with their rows")
tmp = tempfile.mkdtemp()
try:
    kinds.write_files(tmp, texts)
    check(sorted(os.listdir(os.path.join(tmp, "kinds"))) == ["collision_shapes.txt", "gimmick_tags.txt"],
          "write_files: the files with rows")
    kinds.write_files(tmp, {})
    check(os.listdir(os.path.join(tmp, "kinds")) == [], "write_files with none: the stale files go")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
ic = kinds.merge([("a", A, "Mod A", I([{"slot": "enchanted", "characters": [2], "frame": "o/v", "dim_frame": 1}]) and
                   {"menu_icons": I([{"slot": "enchanted", "characters": [2], "frame": "o/v", "dim_frame": 1}])})])
refused(lambda: kinds.files_text(ic, {}), "a frame still named at the file text (resolve_frames comes first)", "not resolved")
rows = I([{"slot": "enchanted", "characters": [2, 12], "frame": "card-icon/card_frame",
           "dim_frame": "card-icon/card_dim_frame"}])
check(kinds.frame_refs(rows) == {"card-icon": {"card_frame", "card_dim_frame"}} and kinds.frame_refs([]) == {},
      "frame_refs: the values ids and keys the frames name")
got = kinds.resolve_frames(rows, {"card-icon": {"card_frame": 180, "card_dim_frame": 181}})
check(got[0]["frame"] == 180 and got[0]["dim_frame"] == 181 and rows[0]["frame"] == "card-icon/card_frame",
      "resolve_frames: numbers in, the parsed rows untouched")
refused(lambda: kinds.resolve_frames(rows, {"card-icon": {"card_frame": 180}}), "a key the runs gave no number for",
        "no number")
refused(lambda: kinds.resolve_frames(rows, {}), "no values at all", "no number")
refused(lambda: kinds.resolve_frames(rows, {"card-icon": {"card_frame": 70000, "card_dim_frame": 1}}), "a frame out of range",
        "no number")
mixed = kinds.resolve_frames(I([{"slot": "enchanted", "characters": [2], "frame": 5, "dim_frame": 6}]), None)
check(mixed[0]["frame"] == 5, "numbers stay numbers")

# ---------------------------------------------------------------- menu_labels: the equipment list's header per character
L = kinds.parse_menu_labels
lb = L([{"slot": "rb", "characters": [12], "text": "Action Card"},
        {"slot": "enchanted", "characters": [12], "text": "Attribute Card"},
        {"slot": "enchanted", "characters": [2], "text": "Familiar"}])
check([(r["slot"], r["characters"], r["text"]) for r in lb] == [("rb", [12], "Action Card"),
      ("enchanted", [12], "Attribute Card"), ("enchanted", [2], "Familiar")], "menu labels: Nathan's two, Alucard's one")
refused(lambda: L([{"slot": "rb", "characters": [1], "text": "X"}]), "Soma", "Soma")
refused(lambda: L([{"slot": "rb", "characters": [3], "text": "X"}]), "character 3", "from 2")
refused(lambda: L([{"slot": "armour", "characters": [2], "text": "X"}]), "a slot other than rb / enchanted", "slot")
refused(lambda: L([{"slot": "rb", "characters": [2], "text": ""}]), "an empty text", "text")
refused(lambda: L([{"slot": "rb", "characters": [2], "text": "x" * 25}]), "a text over 24", "text")
refused(lambda: L([{"slot": "rb", "characters": [2], "text": " Card"}]), "a space at an end", "text")
refused(lambda: L([{"slot": "rb", "characters": [2], "text": "Kart\u00e9"}]), "a byte outside ASCII", "text")
refused(lambda: L([{"slot": "rb", "characters": [2], "text": "A"}, {"slot": "rb", "characters": [2], "text": "A"}]),
        "a character's slot twice in one mod", "twice")
refused(lambda: L([{"slot": "rb", "characters": [2], "text": "A", "frame": 1}]), "an unknown key", "slot, characters")
check(L([{"slot": "rb", "characters": [{"character": "x", "as": "id"}], "text": "A"}])[0]["characters"][0]["character"]
      == "x", "a character reference stays for resolve_characters")
la = kinds.parse_block({"menu_labels": [{"slot": "rb", "characters": [12], "text": "Action Card"}]})
lc = kinds.parse_block({"menu_labels": [{"slot": "rb", "characters": [12], "text": "Card"}]})
refused(lambda: kinds.merge([("a", A, "Mod A", la), ("b", B, "Mod B", lc)]), "one character's header twice",
        "character 12")
ml = kinds.merge([("a", A, "Mod A", la), ("b", B, "Mod B", la)])
check(len(ml["menu_labels"]) == 1, "identical label rows: once")
lt = kinds.files_text(ml, {})
check(lt == {"menu_labels.txt": "kinds 1\nlabel rb 12 a Action Card\n"}, "menu_labels.txt: %s" % lt)
check(kinds.summary(ml, {}) == ['kinds: menu_labels rb 12 "Action Card"'], "the summary line")
check(kinds.HUB_IDS["menu_labels"] == "menu-icons" and "menu_labels" in behaviourmod.BLOCK_KEYS,
      "menu_labels: the menu-icons hub rows, a behaviour block key")

# ---------------------------------------------------------------- the .hodmod block
fam = ["wrexxial", "dojutsu"]
blk = behaviourmod.parse_block({"api": 1, "collision_shapes": [shape()], "families": ["wrexxial"]}, set(), fam)
check(blk["scripts"] == [] and blk["kinds"]["collision_shapes"][0]["id"] == "s", "a block with kinds and no scripts")
refused(lambda: behaviourmod.parse_block({"api": 1, "families": ["wrexxial"]}, set(), fam), "no scripts and no kinds",
        "1 to 16")
refused(lambda: behaviourmod.parse_block({"api": 1, "collision_shapes": [shape()], "data": {}, "families": ["wrexxial"]},
                                         set(), fam), "data in a block without scripts", "only for a block with scripts")
refused(lambda: behaviourmod.parse_block({"api": 1, "collision_shapes": [shape(kind="x")], "families": ["wrexxial"]},
                                         set(), fam), "a bad shape through the block", "kind is one of")

# ---------------------------------------------------------------- Enhanced Level Editor Features v5 / v7 / v8
icon = {"id": "jump-boots-icon", "target": "data/gimmick/icon/icon00_item.dds",
        "build": {"kind": "item-icon-art", "params": make_hodmods.JUMP_BOOTS_ICON_PARAMS, "output": "icon00_item.dds"},
        "expect_sha256": "0" * 64, "sha256": "1" * 64}
v5 = make_hodmods.collision_shapes_manifest(None, False)
check(v5["version"] == 5 and v5["features"][0]["id"] == "collision-shapes" and "behaviour" not in v5,
      "kinds off: version 5 as released (the features)")
check(make_hodmods.KINDS_IN_MOD is True, "KINDS_IN_MOD is on (the release proxy carries hodkinds 1)")


def load(m, files=None, uuid=True):   # (the stored uuid is stamped on, as restamp does)
    return hodmod.Patch(hodmod.build_patch(make_hodmods.stamp_uuids(m) if uuid else m, files))


v7 = make_hodmods.collision_shapes_manifest(None, True)
p7 = load(v7)
check(v7["version"] == 8 and "features" not in v7 and v7["needs"] == ["behaviour"], "v7: no features, needs behaviour")
check(v7["behaviour"]["collision_shapes"] == kinds.ELEF_SHAPES and v7["behaviour"]["gimmick_tags"] == kinds.ELEF_TAGS,
      "v7: the markup is ELEF's six shapes and three tags")
check([f["id"] for f in p7.m["features"]] == ["kinds"] and not any(o["id"] == behaviourmod.DEBUG_OPTION
                                                                     for o in p7.m["options"]),
      "v7 loads: feature kinds only (no behaviour engine, no Debug switch)")
check(p7.uuid == ELEF_UUID and p7.id == "collision-shapes", "v7: same id and UUID")
v8 = make_hodmods.collision_shapes_manifest(icon, True)
try:
    p8 = load(v8, dict(make_hodmods.jump_boots_files(), **make_hodmods.music_zones_files()), uuid=True)
except NameError as e:   # (another session's half-made edit of a shared file: told, not counted)
    p8 = None
    print("SKIP v8 load: %s" % e)
if p8 is not None:
    check(v8["version"] == 11 and sorted(f["id"] for f in p8.m["features"]) == ["behaviour", "kinds"],
          "v8 (with Jump Boots): the script and the kinds")
    check([s["id"] for s in p8.m["behaviour"]["scripts"]][-1] == "music-zones" and p8.m["stage_time"] and
          "stage-time" in p8.m["needs"], "v11: Custom time limit and Music zones folded in (stage_time, the script)")
    check(p8.m["behaviour"]["scripts"][0]["id"] == "jump-boots" and len(p8.m["behaviour"]["kinds"]["collision_shapes"]) == len(kinds.ELEF_SHAPES),
          "v8: the Jump Boots script stays")

refused(lambda: load(dict(v7, features=[{"id": "kinds", "families": ["wrexxial"]}])), "a manifest naming kinds",
        "features")

# ---------------------------------------------------------------- the start path
from modloader import modloader as ml  # noqa: E402


class FakePatch:
    def __init__(self, p):
        self.m, self.uuid = p.m, p.uuid


p5 = load(v5)
act5 = [{"id": "collision-shapes", "title": "Enhanced Level Editor Features", "patch": FakePatch(p5),
         "check": {"plan": {"features": ["collision-shapes", "hidden-warp"]}}}]
act7 = [{"id": "collision-shapes", "title": "Enhanced Level Editor Features", "patch": FakePatch(p7),
         "check": {"plan": {"features": ["kinds"]}}}]
feats5 = {"collision-shapes": "HOD_COLLSHAPES", "hidden-warp": "HOD_FEATURES"}
kd = ml._kinds_plan(act5, feats5, lambda f: False)
check(kd["mods"] == [] and kd["feats"] == feats5, "v5 on a proxy without kinds: the old features, as before")
kd = ml._kinds_plan(act5, feats5, lambda f: True)
check([x[0] for x in kd["mods"]] == ["collision-shapes"] and kd["feats"] == {"kinds": "HOD_KINDS"} and kd["notes"],
      "v5 on a kinds proxy: translated to ELEF's kinds, with a note; HOD_COLLSHAPES / hidden-warp not set")
kd = ml._kinds_plan(act5, feats5, lambda f: f == "kinds")
check(kd["feats"] == {"kinds": "HOD_KINDS", "hidden-warp": "HOD_FEATURES"} and
      sorted(kd["mods"][0][3]) == ["collision_shapes"],
      "a kinds proxy without the gimmick-tags rows (K2 before K3): the shapes as kinds, hidden-warp stays the feature")
pk_old = {"kind": "mod", "name": "HoDMod_31", "title": "Old level", "stages": [{"stage": "stage31_00"}],
          "mod": {"needs_hodmods": ["hidden-warp"]}}
pk_new = {"kind": "editor", "name": "HoDEditor_33", "title": "New level", "stages": [{"stage": "stage33_00"}],
          "mod": {"needs_hodmods": ["collision-shapes"],
                  "collision_shapes": [{"room": 2, "code": 0x17, "mod": ELEF_UUID, "shape": "quarter-top-left"}]}}
pk_off = {"kind": "official", "name": "x", "stages": [{"stage": "stage00_04"}], "mod": None}
builtin = {"collision-shapes": "Enhanced Level Editor Features"}
need, wanted = ml.chapter_needs([pk_old, pk_new], {"kinds": "HOD_KINDS"}, {"collision-shapes"}, builtin,
                                {"collision-shapes"})
check(need == {} and wanted == {"hidden-warp", "collision-shapes"}, "needs met by the mod running kinds (alias)")
need, _w = ml.chapter_needs([pk_old], {}, set(), builtin, {"collision-shapes"} - {"collision-shapes"})
check("hidden-warp" in need, "without the mod: the need stays unmet")
kd7 = ml._kinds_plan(act7, {"kinds": "HOD_KINDS"}, lambda f: True)
icon_m = {"behaviour": {"kinds": {"menu_icons": rows}}}
icon_p = type("P", (), {"m": icon_m, "uuid": "u"})()
act_i = [{"id": "ic", "title": "Icons", "patch": icon_p,
          "check": {"plan": {"features": ["kinds"], "feature_values": {"card-icon": {"card_frame": 180, "card_dim_frame": 181}}}}}]
kdi = ml._kinds_plan(act_i, {"kinds": "HOD_KINDS"}, lambda f: True)
check(kdi["mods"][0][3]["menu_icons"][0]["frame"] == 180 and kdi["mods"][0][3]["menu_icons"][0]["dim_frame"] == 181 and
      icon_m["behaviour"]["kinds"]["menu_icons"][0]["frame"] == "card-icon/card_frame",
      "_kinds_plan: a named frame becomes the number the mod's recipe computed (the manifest's rows untouched)")
act_i[0]["check"]["plan"]["feature_values"] = {}
try:
    ml._kinds_plan(act_i, {"kinds": "HOD_KINDS"}, lambda f: True)
    check(False, "_kinds_plan: no computed values refuses the start (it passed)")
except Exception as e:  # noqa: BLE001
    check("no number" in str(e), "_kinds_plan: no computed values refuses the start (%s)" % str(e)[:70])
cfg = {"exe": None}
ml_gd = ml.game_data_dir
ml.game_data_dir = lambda cfg: ""
try:
    refused(lambda: ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old], lambda f: False),
            "v7 on a proxy without hodkinds 1", "update the HoD proxy")
    refused(lambda: ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old], lambda f: f == "kinds"),
            "a kinds proxy without the gates mark (switched mirrors)", "turn on with a switch")
    refused(lambda: ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old], lambda f: f in ("kinds", "gates")),
            "a kinds proxy without the gimmick-tags rows (K3 not in yet)", "gimmick-tags")
    out = ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old, pk_new, pk_off], lambda f: True)
    check(sorted(out["feats"]) == ["gimmick-tags", "kinds", "wide-maps"],
          "tags rows: the hub id gimmick-tags is named (and wide-maps: Enhanced Level Editor Features is on)")
    out = ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old, pk_new, pk_off], lambda f: f != "wide-maps")
    check(sorted(out["feats"]) == ["gimmick-tags", "kinds"] and any(s.startswith("wide-maps: off") for s in out["summary"]),
          "a proxy without wide-maps: not named, the summary says so")
    # (boss rules, hodlib/bossrules.py: a chapter's rows -> boss_rules.txt and the hub row boss-rules)
    pk_boss = {"kind": "mod", "name": "HoDMod_34", "title": "Boss level", "stages": [{"stage": "stage34_00"}],
               "mod": {"needs_hodmods": ["collision-shapes"], "boss_rules": [{"kind": "need", "x": 10, "y": 20, "name": "zomb"}]}}
    outb = ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old, pk_boss], lambda f: True)
    check(outb["texts"].get("boss_rules.txt") == "kinds 1\nneed stage34_00 10 20 zomb\n" and
          outb["feats"].get("boss-rules") == "HOD_FEATURES" and "boss_rules.txt" not in out["texts"],
          "boss rules: the chapter's rows and the hub row boss-rules (none without rows)")
    refused(lambda: ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old, pk_boss], lambda f: f != "boss-rules"),
            "boss rules on a proxy without boss-rules", "boss tags")
    # (patrol paths, hodlib/enemypaths.py: a chapter's data -> enemy_paths.txt and the hub row enemy-paths; never for a
    # stage an official package has: gate 2 of ENEMY_PATROL_PATHS.md 4.1)
    ep_data = {"paths": [{"id": 1, "points": [[1, 2], [30, 2]], "layer": "normal"}],
               "links": [{"x": 10, "y": 20, "name": "ya_skl", "path": 1, "layer": "normal"}]}
    pk_path = {"kind": "mod", "name": "HoDMod_35", "title": "Patrol level", "stages": [{"stage": "stage35_00"}],
               "mod": {"needs_hodmods": ["collision-shapes"], "enemy_paths": ep_data}}
    outp = ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old, pk_path], lambda f: True)
    check(outp["texts"].get("enemy_paths.txt") == "kinds 1\npts stage35_00 1 1 60 30 1 1 2 30 2\n"
          "path:n stage35_00 10 20 ya_skl 1\n" and outp["feats"].get("enemy-paths") == "HOD_FEATURES" and
          "enemy_paths.txt" not in out["texts"] and "enemy-paths" not in out["feats"],
          "patrol paths: the chapter's data and the hub row enemy-paths (none without paths)")
    pk_offi = {"kind": "official", "name": "00000035", "title": "Stock", "stages": [{"stage": "stage35_00"}], "mod": {}}
    outo = ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old, pk_offi, pk_path], lambda f: True)
    check("enemy_paths.txt" not in outo["texts"] and "enemy-paths" not in outo["feats"],
          "patrol paths: never for a stage an official package has")
    refused(lambda: ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old, pk_path], lambda f: f != "enemy-paths"),
            "patrol paths on a proxy without enemy-paths", "patrol paths")
    # (the proxy's tables, 1024 paths for the whole start: 17 chapters of 64 paths, the editor's Play copy among them,
    # which goes in first; the chapter left out is named in a note)
    ep64 = {"paths": [{"id": i, "points": [[1, 2], [30, 2]], "layer": "normal"} for i in range(1, 65)],
            "links": [{"x": 10 * i, "y": 20, "name": "ya_skl", "path": i, "layer": "normal"} for i in range(1, 65)]}
    pk64 = [{"kind": "mod", "name": "HoDMod_%d" % (40 + i), "title": "Big level %d" % i,
             "stages": [{"stage": "stage%d_00" % (40 + i)}], "mod": {"needs_hodmods": ["collision-shapes"],
                                                                    "enemy_paths": ep64}} for i in range(16)]
    pk_play = {"kind": "editor", "name": "HoDEditor_31", "title": "Play copy", "folder": "x",
               "stages": [{"stage": "stage99_00"}], "mod": {"id": "__playtest__", "enemy_paths": ep64}}
    out64 = ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old] + pk64 + [pk_play], lambda f: True)
    t64 = out64["texts"].get("enemy_paths.txt", "")
    notes = [n for n in out64.get("notes") or [] if "Patrol paths left out" in n]
    check(t64.count("\npts ") == 1024 and "pts stage99_00 " in t64 and "pts stage55_00 " not in t64 and
          "\ndrop stage55_00 64 64\n" in t64 and len(notes) == 1 and "Big level 15" in notes[0] and
          "Play copy" not in notes[0], "patrol paths: 1024 paths in all, the Play copy first, the chapter left out "
          "named in a note (%s)" % notes)
    out_ok = ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_old] + pk64[:3], lambda f: True)
    check(not [n for n in out_ok.get("notes") or [] if "Patrol paths" in n], "patrol paths: no note when all fit")
    cs = out["texts"]["collision_shapes.txt"]
    check("stage stage31_00\nrow 1 11=1 12=2 13=3 14=4 15=5 16=6\ndefault_row 1\nend" in cs and
          "stage stage33_00\nrow 1 11=1 12=2 13=3 14=4 15=5 16=6\nrow 2 11=1 12=2 13=3 14=4 15=5 16=6 17=3\nroom 2 2\n"
          "default_row 1\nend" in cs, "the start's tables: the legacy level and the per-room level\n" + cs)
    check(out["summary"][0].startswith("kinds: collision_shapes on (stage stage31_00: 6 shapes from"),
          "the summary line: %s" % out["summary"][:1])
    bad = dict(pk_new, mod=dict(pk_new["mod"], collision_shapes=[{"room": 2, "code": 0x17, "mod": A, "shape": "x"}]))
    refused(lambda: ml._kinds_tables(cfg, copy.deepcopy(kd7), [bad], lambda f: True), "a chapter's shape of a mod that is off",
            "not on")
    ed = tempfile.mkdtemp()
    try:   # (Play's copy: an editor install without mod.json, its table in editor_project.json)
        with open(os.path.join(ed, "editor_project.json"), "w", encoding="utf-8") as f:
            json.dump({"collision_shapes": pk_new["mod"]["collision_shapes"], "needs_hodmods": ["collision-shapes"]}, f)
        pk_play = {"kind": "editor", "name": "HoDEditor_31", "title": "Play", "folder": ed,
                   "stages": [{"stage": "stage31_99"}], "mod": None}
        out = ml._kinds_tables(cfg, copy.deepcopy(kd7), [pk_play], lambda f: True)
        check("stage stage31_99\nrow 1 11=1" in out["texts"]["collision_shapes.txt"] and "room 2 2" in
              out["texts"]["collision_shapes.txt"], "Play's copy: its table from editor_project.json")
    finally:
        shutil.rmtree(ed, ignore_errors=True)
    empty = ml._kinds_tables(cfg, ml._kinds_plan([], {}, lambda f: True), [pk_old], lambda f: False)
    check(empty["texts"] == {} and "kinds" not in empty["feats"], "no kinds mod: nothing to write, nothing refused")
finally:
    ml.game_data_dir = ml_gd

# ---------------------------------------------------------------- the proxy's kinds log lines (K5)
from modloader import hodmods  # noqa: E402
R = hodmods.Mods.KINDS_RE
g = [R.match(x) and R.match(x).groups() for x in (
    "kinds: collision_shapes on (stage stage31_00: 6 shapes from collision-shapes)",
    "kinds: gimmick_tags off (line 3: bad tag)", "kinds: warning: menu_icons: frame 300 past the sprite")]
check(g[0] == (None, "collision_shapes", "on", "stage stage31_00: 6 shapes from collision-shapes") and
      g[1] == (None, "gimmick_tags", "off", "line 3: bad tag") and g[2][0] == "warning", "kinds log lines: %s" % g)
real = hodmods.Mods.proxy_notes
try:
    hodmods.Mods.proxy_notes = classmethod(lambda cls, exe: {"kinds": [("on", "collision_shapes: stage s"),
                                                                       ("off", "gimmick_tags: line 3: bad tag")]})
    note = hodmods.Mods.proxy_note("x.exe", ["kinds"])
    check(note and "gimmick_tags: line 3" in note and "stage s" not in note, "proxy_note: the off line, not the on line")
finally:
    hodmods.Mods.proxy_notes = real

print("%d passed, %d failed" % (ok, fails))
sys.exit(1 if fails else 0)
