"""The Hitbox overlay built-in mod (tools/make_hodmods.py hitbox_overlay, HITBOX_OVERLAY_DESIGN.md): the shipped
.hodmod parses, its art overlays come from the debug-font-art recipe, and the behaviour data "options" ({"computed":
"options"}, hodmod.BEHAVIOUR_COMPUTED) carries the player's chosen options without the Debug switch.
Run: .venv/Scripts/python.exe -I tools/modloader/test_hitbox_overlay.py"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from hodlib import behaviourmod, debug_font_art, hodmod, resrecipes  # noqa: E402
import hodmods  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    with open(os.path.join(HERE, "mods", "hitbox-overlay.hodmod"), "rb") as f:
        p = hodmod.Patch(f.read())
    m = p.m
    check(m["id"] == "hitbox-overlay" and set(m["needs"]) == {"behaviour", "file-overlay", "sprite-edit"},
          "manifest: id and needs")
    check(sorted(o["target"] for o in m["overlays"]) ==
          sorted("data/opd/skill/dbg/" + n for n in debug_font_art.OUTPUTS) and len(m["overlays"]) == 6 and
          all(o.get("new") and o["build"]["kind"] == "debug-font-art" for o in m["overlays"]),
          "manifest: the art is six new files (two sprites) made by debug-font-art")
    check({o["id"] for o in m["options"]} - {behaviourmod.DEBUG_OPTION} == {"key_all", "key_hit", "key_hurt", "key_cells", "key_ai", "ai", "start", "colors", "line", "fill"},
          "manifest: the key, AI view, start, colour, line and fill options")
    with open(os.path.join(os.path.dirname(HERE), "modloader", "builtin", "hitbox-overlay", "overlay.json")) as f:
        cfg = json.load(f)
    colors = next(o for o in m["options"] if o["id"] == "colors")
    check({c["value"] for c in colors["choices"]} == set(cfg["schemes"]) and
          all(set(v) == set(cfg["schemes"]["standard"]) for v in cfg["schemes"].values()),
          "data: every colour set the option offers is in overlay.json, each naming every colour")
    check(any(d.get("computed") == "options" for d in m["behaviour"]["data"]), "manifest: options data computed")
    check("options" in hodmod.BEHAVIOUR_COMPUTED, "hodmod: options is a behaviour computed id")
    check(resrecipes.CAPABILITY["debug-font-art"] in m["needs"], "manifest: names the recipe's capability")
    with open(os.path.join(HERE, "builtin", "hitbox-overlay", "hitbox_overlay.lua"), encoding="utf-8") as f:
        lua = f.read()
    adv = re.search(r'^local B_ADV = "([^"]*)"$', lua, re.M)
    check(adv and adv.group(1) == debug_font_art.bold_advances(),
          "lua: B_ADV holds the art's bold font advances (debug_font_art.bold_advances)")
    check('hod.sprite("data/opd/skill/dbg/p_%s.opd")' % debug_font_art.BOLD_NAME in lua and
          "hod.draw(BOLD, b," in lua, "lua: the legend's text draws the bold outlined font's frames (the ASCII code)")
    check(lua.count('space = "screen"') == 2, "lua: the legend's quads and text are screen-space (spec v0.66)")
    b5 = re.search(r"^local BOLD5_ADV = (\d+)$", lua, re.M)
    check(b5 and int(b5.group(1)) > debug_font_art.BOLD5_W and
          "hod.draw(ART, b + %d," % debug_font_art.BOLD5_BASE in lua and "AA_ADV" not in lua,
          "lua: the AI view's labels draw the bold 5x7 font (frames ASCII + 96), a free column between glyphs")
    check(lua.count("s * .6, c)") == 4 and lua.count("s * .7, C.") == 2,
          "lua: the labels about the first font's sizes (.6, ROOM and AREA .7: one back buffer pixel a texel at 1280)")
    check("snap = true, pivot_x = 0}" in lua and "o.pivot_x = -(i - 1) * BOLD5_ADV" in lua and
          "hod.draw(ART, b + 96, x, y, o)" in lua,
          "lua: the labels snap (spec v0.67), each glyph placed from the label's start by pivot_x")
    line = re.search(r"^local B_LINE = (\d+)", lua, re.M)
    check(line and debug_font_art.bold.LINE - 1 <= int(line.group(1)) <= debug_font_art.bold.LINE,
          "lua: B_LINE fits the bold font's line (rings of two lines may touch)")
    chosen = dict(p.option_values({"key_all": "INSERT", "start": "hidden_pad", "fill": "outline"}), **{behaviourmod.DEBUG_OPTION: "on"})
    act = [{"id": m["id"], "title": m["title"], "patch": p, "chosen": chosen,
            "check": {"plan": {"features": ["behaviour"]}}}]
    mods = hodmods.Mods.behaviour_mods(act)
    (mid, block, _files, debug), = mods
    data = block["built"]["data"]
    opts = json.loads(data["options"])
    check(mid == "hitbox-overlay" and debug, "start: the mod is a behaviour mod of this start (debug on)")
    check(opts == {"key_all": "INSERT", "key_hit": "F5", "key_hurt": "F9", "key_cells": "F1", "key_ai": "END", "ai": "on", "start": "hidden_pad",
                   "colors": "standard", "line": "2", "fill": "outline"}, "start: options data holds the chosen values, the Debug switch left out")
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
