"""Offline test: added item rows (spec v0.27 "item <type> <index>" lines) and the Jump Boots' answers. A behaviour mod's
consumable item_slots rows get one behaviour.txt line each with this start's index (hodmod.check's plan, hodmods
behaviour_mods, behaviourmod.write_mods); the Jump Boots script answers pickup "native" (so boots from a chest reach the
inventory) and does its boost in item_use. No game is started.

  .venv/Scripts/python.exe -I tools/modloader/test_item_rows.py
"""
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

from hodlib import behaviourmod, hodmod, itemslots  # noqa: E402
from hodlib import gamefiles  # noqa: E402
import make_hodmods  # noqa: E402

ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def refused(fn, what, needle):
    try:
        fn()
    except behaviourmod.BehaviourError as e:
        check(needle in str(e), "%s: %r lacks %r" % (what, str(e), needle))
        return
    check(False, "not refused: " + what)


# ---------------------------------------------------------------- behaviour.txt lines
t = behaviourmod.manifest_text(1, [("main", "lua")], item_rows=[(13, 64), (13, 65)])
check(t == "api 1\nlua main\nitem 13 64\nitem 13 65\n", "item lines after the rows: %r" % t)
check(behaviourmod.manifest_text(1, [("main", "lua")]) == "api 1\nlua main\n", "no item rows: no line")
refused(lambda: behaviourmod.manifest_text(1, [("m", "lua")], item_rows=[(13, 1), (13, 1)]), "one row twice", "twice")
refused(lambda: behaviourmod.manifest_text(1, [("m", "lua")], item_rows=[(16, 1)]), "type 16", "1-15")
refused(lambda: behaviourmod.manifest_text(1, [("m", "lua")], item_rows=[(13, 70000)]), "index 70000", "0-65535")
MANY = [(13, i) for i in range(65)]   # (any number since the engine's lists grow; an older engine is told: list_needs)
check(behaviourmod.manifest_text(1, [("m", "lua")], item_rows=MANY).count("item 13 ") == 65, "65 rows are written")
check(behaviourmod.list_needs({"characters": {}}, (), MANY) == ["65 consumable items (64)"], "65 rows: what an older engine can't take")

# ---------------------------------------------------------------- the check's plan and the start's files
BUILDS = [{"name": b, "family": "harmonyrecomp", "tested": True}
          for b in (make_hodmods.V060, make_hodmods.V060_SETUP)]
m = {"format": "hodmod", "format_version": 1, "id": "pots", "version": 1, "needs": ["item-slots", "behaviour"],
     "uuid": "33333333-3333-4333-8333-333333333333", "builds": BUILDS,
     "item_slots": [dict(make_hodmods.JUMP_BOOTS_ITEM, id="pot", uuid="44444444-4444-4444-8444-444444444444"),
                    {"id": "gl", "uuid": "55555555-5555-4555-8555-555555555555", "kind": "glyph", "tested_index": 8, "blank": True, "text": {"en": ["G", "g"]}}],
     "behaviour": {"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}], "families": ["harmonyrecomp"]}}
files = {"files/behaviour/main.lua": b"-- a test script\n"}
p = hodmod.Patch(hodmod.build_patch(m, files))
exe = gamefiles.EXE
if os.path.isfile(exe):
    s = itemslots.assign({}, [(p.uuid, "pots", p.m["item_slots"])], {"consumable": {64}})
    r = hodmod.check(p, exe, None, None, None, slots=s)
    pot = s.at[p.m["item_slots"][0]["uuid"]][1]
    check(r["status"] != "incompatible" and r["plan"]["behaviour"]["item_rows"] == [(13, pot)] and pot != 64,
          "the plan: one item row, the consumable at this start's index (not the glyph) %s" % (
              r["plan"] and r["plan"]["behaviour"], ))
    from modloader import hodmods
    act = [{"id": "pots", "title": "Pots", "patch": p, "chosen": {}, "check": r}]
    mods = hodmods.Mods.behaviour_mods(act)
    tmp = tempfile.mkdtemp()
    try:
        behaviourmod.write_mods(tmp, mods)
        txt = open(os.path.join(tmp, "behaviour", "pots", "behaviour.txt"), encoding="ascii").read()
        check("item 13 %d\n" % pot in txt, "behaviour.txt has the item line:\n" + txt)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    nob = dict(m, item_slots=m["item_slots"][1:])
    r2 = hodmod.check(hodmod.Patch(hodmod.build_patch(nob, files)), exe, None, None, None,
                      slots=itemslots.assign({}, [(p.uuid, "pots", p.m["item_slots"][1:])], {}))
    check(r2["plan"]["behaviour"]["item_rows"] == [], "no consumable: no item row")
else:
    print("(no older PC build here: the check's plan was skipped)")

# ---------------------------------------------------------------- the inventory example's answers (kept for future
# items: chest -> inventory -> item button; the boots no longer use it, they are eaten on touch, below)
EXAMPLE_DIR = os.path.join(make_hodmods.HERE, "modloader", "builtin", "inventory-example")
with open(os.path.join(EXAMPLE_DIR, "inventory_item.lua"), encoding="utf-8") as f:
    lua = f.read()
code = "\n".join(ln.split("--")[0] for ln in lua.splitlines())   # (comments out)
pk = re.search(r'hod\.on\("pickup",(.*?)\nend, \{([^}]*)\}\)', code, re.S)
iu = re.search(r'hod\.on\("item_use",(.*?)\nend, \{([^}]*)\}\)', code, re.S)
check(pk and re.findall(r'return "(\w+)"', pk.group(1)) == ["native"] and "result" not in pk.group(2),
      "inventory example, pickup: always native, so a chest item goes to the inventory (the game's instant byte decides)")
check(iu and 'how == "pickup"' in iu.group(1) and re.search(r'how == "pickup" then\s+boost\(p\)\s+return "handled"',
                                                           iu.group(1)),
      "inventory example, item_use from a field pickup: effect and handled (already taken)")
check(iu and 'return boost(p) and "handled" or "refuse"' in iu.group(1) and 'result = "refuse"' in iu.group(2),
      "inventory example, item_use from the item button: handled once, refused with the effect on (the item is kept)")

# ---------------------------------------------------------------- the Speed Boots: the Jump Boots' twin, "speed" at x2
with open(os.path.join(make_hodmods.SPEED_BOOTS_DIR, "speed_boots.lua"), encoding="utf-8") as f:
    slua = f.read()
scode = "\n".join(ln.split("--")[0] for ln in slua.splitlines())
spk = re.search(r'hod\.on\("pickup",(.*?)\nend, \{([^}]*)\}\)', scode, re.S)
siu = re.search(r'hod\.on\("item_use",(.*?)\nend, \{([^}]*)\}\)', scode, re.S)
check(siu and re.search(r'how == "pickup" then\s+boost\(p\)\s+return "handled"', siu.group(1)) and
      'return boost(p) and "handled" or "refuse"' in siu.group(1) and 'result = "refuse"' in siu.group(2),
      "speed boots, item_use (the safety net): the same answers as the Jump Boots")
check('stat = "speed"' in scode and "scale = SCALE" in scode and re.search(r"local SCALE = 2\b", scode) and
      "seconds = SECONDS" in scode and re.search(r"local SECONDS = 10", scode) and 'hod.item("speed-boots")' in scode and
      '{item = "speed-boots"}' in scode and '"jump"' not in scode and "hod.data(" not in scode,
      "speed boots: the speed modifier at x2 for 10 seconds, its own item by name (api 2: format 2 since version 13)")
with open(os.path.join(make_hodmods.JUMP_BOOTS_DIR, "jump_boots.lua"), encoding="utf-8") as f:
    jcode = "\n".join(ln.split("--")[0] for ln in f.read().splitlines())
for nm, src in (("jump boots", jcode), ("speed boots", scode)):   # (eaten on touch, like a sweet: user 2026-11-30)
    pkk = re.search(r'hod\.on\("pickup", function\(p, e\)(.*?)\nend, \{([^}]*)\}\)', src, re.S)   # (api 2: one table e)
    check(pkk and "boost(p)" in pkk.group(1) and re.findall(r'return "(\w+)"', pkk.group(1)) == ["handled"],
          nm + ": pickup applies the boost and answers handled (nothing reaches the inventory)")
    check('how == "button"' not in src and src.count('hod.on("pickup"') == 1, nm + ": one pickup handler")
for nm, src in (("jump boots", jcode), ("speed boots", scode)):   # (10 seconds and an aura, both)
    check('seconds = SECONDS' in src and re.search(r"local SECONDS = 10", src) and 'hod.on("frame"' in src and
          "pcall(hod.body_override" in src and "hod.draw" not in src and "filter = {player = true}" in src and
          "SECONDS - left" in src and "hod.time" not in src and 'hod.on("tick"' in src, nm + ": 10 seconds, and a palette-pulse aura (generic hod.body_override) from the player's frame handler")
for nm, src in (("jump boots", jcode), ("speed boots", scode)):   # (a new pair while on restarts the 10 s: one modifier)
    bf = re.search(r"local function boost\(p\)(.*?)\nend\n", src, re.S)
    check(bf and re.search(r"if b and now < b\[2\] then hod\.withdraw\(b\[1\]\) end", bf.group(1)) and
          "return false" not in bf.group(1) and bf.group(1).count("hod.modifier{") == 1 and
          "now + SECONDS}" in bf.group(1) and "b[3]" not in bf.group(1),
          nm + ": a second pickup withdraws the old modifier and starts a fresh one with a fresh timer and aura phase")
    check("flash(p, false)" in src and "hod.withdraw(b[1])" in src and 'hod.on("stage_end"' in src,
          nm + ": the clear at the end and at stage_end is kept")
sm = make_hodmods.collision_shapes_manifest_format1({"id": "i", "target": "data/gimmick/icon/icon00_item.dds",
                                             "build": {"kind": "item-icon-art",
                                                       "params": make_hodmods.JUMP_BOOTS_ICON_PARAMS,
                                                       "output": "icon00_item.dds"},
                                             "expect_sha256": "0" * 64, "sha256": "1" * 64})
sids = {it["id"]: it for it in sm["item_slots"]}
check(sids["speed-boots"]["kind"] == "consumable" and sids["speed-boots"]["tested_index"] == 65 and
      sids["jump-boots"]["tested_index"] == 64 and
      sids["speed-boots"]["set"] == [[0x34, "u16", make_hodmods.SPEED_BOOTS_ICON_CELL]] and
      make_hodmods.SPEED_BOOTS_ICON_CELL != make_hodmods.JUMP_BOOTS_ICON_CELL,
      "the ELEF has the Speed Boots as a second consumable with its own icon cell")
check([s["id"] for s in sm["behaviour"]["scripts"]] == ["jump-boots", "speed-boots", "music-zones"] and
      sm["behaviour"]["items"]["speed-boots"] == {"item": "speed-boots"},
      "the behaviour block runs both boots scripts (and the music-zones script, v11) and names the speed item")
sfiles = make_hodmods.jump_boots_files()
check(make_hodmods.SPEED_BOOTS_SCRIPT in sfiles and make_hodmods.SPEED_BOOTS_ICON in sfiles and
      sfiles[make_hodmods.SPEED_BOOTS_ICON][:4] == b"\x89PNG", "the speed script and icon are carried")
check(all(it["text"].keys() == sids["jump-boots"]["text"].keys() for it in sm["item_slots"]),
      "the Speed Boots have text in every language the Jump Boots have")
check('hod.item("jump-boots")' in jcode and '{item = "jump-boots"}' in jcode and "hod.data(" not in jcode and
      'hod.on("item_use", function(p, e)' in jcode and 'e.how == "pickup"' in jcode,
      "jump boots: api 2, the item by name and one event table (format 2 since version 13)")
f2 = make_hodmods.stamp_uuids(make_hodmods.collision_shapes_manifest())   # (what ships: format 2)
f2i = {it["id"]: it for it in f2["items"]}
check(set(f2i) == {"jump-boots", "speed-boots"} and all(it["kind"] == "consumable" and it["blank"] for it in f2i.values()) and
      f2i["jump-boots"]["icon"] == make_hodmods.JUMP_BOOTS_ICON and f2i["speed-boots"]["icon"] == make_hodmods.SPEED_BOOTS_ICON and
      all(f2i[k]["uuid"] == make_hodmods.BUILTIN_UUIDS["collision-shapes"]["item/consumable/" + k] for k in f2i) and
      f2i["speed-boots"]["name"] == {lang: t[0] for lang, t in sids["speed-boots"]["text"].items()} and
      [x["id"] for x in f2["scripts"]] == ["jump-boots", "speed-boots"],
      "format 2: both boots are items with their own icons, texts and stored UUIDs; their two scripts")
speed_uuid = make_hodmods.BUILTIN_UUIDS["collision-shapes"].get("item/consumable/speed-boots")
all_uuids = [u for per_mod in make_hodmods.BUILTIN_UUIDS.values() for u in per_mod.values()]
check(speed_uuid and all_uuids.count(speed_uuid) == 1 and sids["speed-boots"].get("uuid", speed_uuid) == speed_uuid,
      "the Speed Boots have their own stored UUID among the built-in mods' (not the developer's loader_data)")

print("%d passed, %d failed" % (ok, fails))
sys.exit(1 if fails else 0)
