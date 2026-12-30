"""The example levels (examples/levels, made by examples/build_*_example.py on examples/example_level_kit.py): what ships,
what the editor copies into projects/, that each level is whole and can be finished, and its script played through offline
against a stand-in for the engine's `hod`.
  py -3 tools/test_example_levels.py"""
import base64
import importlib
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
LEVELS = os.path.join(ROOT, "examples", "levels")
sys.path[:0] = [TOOLS, os.path.join(TOOLS, "charhost"), os.path.join(ROOT, "examples")]
from hodlib import gamepieces, identity, levelscript, music, scriptenemies   # noqa: E402
from hodlib.stage import g_px, x_px, y_px   # noqa: E402
import make_package   # noqa: E402

FAILS = []
BUILT = {"Twenty Foes Example": "build_twenty_foes_example", "Long Rampart Example": "build_long_rampart_example",
         "Lever House Example": "build_lever_house_example", "Crumbling Well Example": "build_crumbling_well_example",
         "Castle Brawl Example": "build_castle_brawl_example", "Exploding Barrels Example": "build_exploding_barrels_example"}   # level: its build script


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else "  %r" % (detail,)))
    if not ok:
        FAILS.append(what)


def load(name):
    """The file as it ships: its parts of the game are only named."""
    with open(os.path.join(LEVELS, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def library():
    return os.path.isdir(os.path.join(ROOT, "library", "stage00_00"))


def files():
    have = {f for f in os.listdir(LEVELS) if f.endswith(".json")}
    check(have == set(make_package.EXAMPLE_LEVELS), "the package ships every example level", have ^ set(make_package.EXAMPLE_LEVELS))
    pics = set(os.listdir(os.path.join(LEVELS, "assets")))
    check(pics == set(make_package.EXAMPLE_PICTURES), "… and every picture", pics ^ set(make_package.EXAMPLE_PICTURES))
    levels = [load(f[:-5]) for f in have]
    used = {os.path.basename(p.get("far_image") or "") for p in levels} - {""} | {q for p in levels for e in p.get("custom_enemies") or [] for q in scriptenemies.pictures(e["own"]["def"])}
    check(pics == used, "… each of which a level uses", pics ^ used)
    tracks = set(os.listdir(os.path.join(LEVELS, "music")))
    check(tracks == set(make_package.EXAMPLE_MUSIC), "… and every track of their own", tracks ^ set(make_package.EXAMPLE_MUSIC))
    check(tracks == {p["bgm"] + e for p in levels if p["bgm"].startswith("BGM_U_") for e in (".json", ".xsb", ".xwb")}, "… each of which a level uses", tracks)
    uuids = [load(f[:-5])["uuid"] for f in have]
    check(all(identity.is_uuid(u) for u in uuids) and len(set(uuids)) == len(uuids), "each has a UUID of its own")
    with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
        ignored = f.read().split("\n")
    check(all("/projects/" + f in ignored for f in have), "git leaves out the editor's copies")


def copies():
    """The editor's first start: each level and its picture once; nothing of the player's is written over."""
    from editor import server
    if not library():
        print("skip: the editor's first start (no library here)")
        return
    keep = server.PROJECTS, server.EXAMPLES_ADDED, music.ROOT
    with tempfile.TemporaryDirectory(prefix="examplelevels_") as d:
        try:
            server.PROJECTS, server.EXAMPLES_ADDED, music.ROOT = d, os.path.join(d, "examples_added.txt"), os.path.join(d, "music")
            check(set(server.add_example_levels()) == set(make_package.EXAMPLE_LEVELS), "the editor copies them all in")
            opened = [json.load(open(os.path.join(d, f), encoding="utf-8")) for f in make_package.EXAMPLE_LEVELS]
            check(all({"fg", "bg", "hit"} <= set(p) and not gamepieces.has_pieces(p) for p in opened), "… whole, with their parts of the game")
            lib, gamepieces.LIB = gamepieces.LIB, os.path.join(d, "no library")
            try:
                os.remove(os.path.join(d, "examples_added.txt"))
                os.remove(os.path.join(d, "Twenty Foes Example.json"))
                none = server.add_example_levels()
                said = open(os.path.join(d, "examples_added.txt"), encoding="utf-8").read()
                check(none == [] and "Twenty Foes" not in said and not os.path.exists(os.path.join(d, "Twenty Foes Example.json")),
                      "… without the game's data none is made, and it is tried again at the next start")
            finally:
                gamepieces.LIB = lib
            check(server.add_example_levels() == ["Twenty Foes Example.json"], "… then it comes")
            pic = os.path.join(d, "assets", make_package.EXAMPLE_PICTURES[0])
            check(all(os.path.isfile(os.path.join(d, "assets", q)) for q in make_package.EXAMPLE_PICTURES), "… with the pictures")
            cues = [t["cue"] for t in music.list_tracks()]
            check(cues == ["BGM_U_BONES_HURRY"] and len(music.package_tracks(cues)) == 1 and os.path.getsize(os.path.join(d, "music", cues[0] + ".wav")) > 3000000,
                  "… and the music, which can be installed and heard in the editor", cues)
            check(server.add_example_levels() == [], "… once")
            os.remove(os.path.join(d, "examples_added.txt"))
            os.remove(os.path.join(d, "Long Rampart Example.json"))
            os.remove(os.path.join(d, "Castle Brawl Example.json"))
            tune = os.path.join(d, "music", cues[0] + ".xwb")
            with open(tune, "wb") as f:
                f.write(b"mine")
            os.remove(os.path.join(d, "music", cues[0] + ".json"))   # (also when the rest of the track is gone)
            with open(pic, "wb") as f:
                f.write(b"mine")
            server.add_example_levels()
            check(open(pic, "rb").read() == b"mine" and open(tune, "rb").read() == b"mine", "… never over a picture or a track of that name")
        finally:
            server.PROJECTS, server.EXAMPLES_ADDED, music.ROOT = keep


def whole(name):
    if not library():
        print("skip: %s as the editor opens it (no library here)" % name)
        return
    p = gamepieces.fill(load(name))
    n = p["width"] * p["height"]
    fg, bg = (np.frombuffer(base64.b64decode(p[k]), "<u4") for k in ("fg", "bg"))
    hit = np.frombuffer(base64.b64decode(p["hit"]), "<u2") & 255
    check(len(fg) == len(bg) == len(hit) == n, name + ": the layers have the level's size")
    check(p["width"] >= 120 and p["height"] >= 68, "… not smaller than the game's view")
    check(not ((hit > 0) & (fg == 0) & (bg == 0)).any(), "… every cell with collision has a tile")
    grid = hit.reshape(p["height"], p["width"])
    for mode in ("normal", "hard"):
        q = p[mode]
        spots = [("a player", x_px(x), y_px(y)) for x, y in q["players"]] + [(e["name"], x_px(e["x"]), y_px(e["y"])) for e in q["enemies"] if not e["name"].startswith("@")]   # (an enemy of the level's own may hang in the air)
        inside = [s for s in spots if grid[s[2] // 16, s[1] // 16]]
        floats = [s for s in spots if not grid[s[2] // 16 + 1, s[1] // 16]]
        check(len(q["players"]) == 6 and not inside and not floats, "… %s: six starts, and all stand on a floor" % mode, inside + floats)
        chests = [g for g in q["gimmicks"] if g["name"].lstrip("+") == "treasureBox" and g["params"].startswith("00000004")]
        ends = "hod.clear_stage" in p.get("level_script", "") or any(e.get("boss_need") for e in q["enemies"])
        check(len(chests) == 1 and ends, "… %s: one boss chest, and something that brings it" % mode)
        cx, cy = g_px(chests[0]["x"]) // 16, g_px(chests[0]["y"]) // 16
        check(grid[cy, cx] and not grid[cy - 1, cx], "… %s: the chest stands on a floor" % mode)
        for g in q["gimmicks"]:   # (as Chapter 1's: the opening starts 8 px under the door's spot and is 64 px high)
            if g["name"].lstrip("+") == "shutterV":
                gx, gy = g_px(g["x"]) // 16, g_px(g["y"])
                check(gy % 16 == 8 and grid[gy // 16, gx] and not grid[gy // 16 + 1:gy // 16 + 5, gx].any() and grid[gy // 16 + 5, gx],
                      "… %s: the door fills its opening" % mode, (gx, gy))
    text = p.get("level_script", "")
    check(p.get("format") == (22 if p.get("pick_up_things") else 19 if p.get("skeletons_go_on") else 14 if text else 2), "… it says which editor format it is (else the editor takes it for an old level and warns)", p.get("format"))
    kinds, bad = levelscript.spawn_kinds(text)
    names = kinds + [e["name"] for m in ("normal", "hard") for e in p[m]["enemies"]]
    own = ["@" + e["id"] for e in p.get("custom_enemies") or []] + [str(identity.migrate_level_enemy(p["uuid"], e["id"])) for e in p.get("custom_enemies") or []]
    names, kinds = [k for k in names if k not in own], [k for k in kinds if k not in own]
    check(not bad and not any(k.startswith("DLL_") for k in names) and p["tilesets"] == ["stage00_00"], "… no official DLC in it", names)
    check(set(re.findall(r'\{ "(\w+)", \d+, \d+ \}', text)) == set(kinds), "… the script lists the enemies it calls in", kinds)
    check("WHAT TO LOOK AT" in text, "… its script says what to look at")
    check(all(ord(c) < 127 for c in text), "… in letters the game's text can show")
    named = {o[3] for o in levelscript.project_objects(p)} if hasattr(levelscript, "project_objects") else set()   # (without the script orders: no names)
    said = set(re.findall(r'hod\.switch\("([^"]+)"', text)) | set(re.findall(r'name == "([^"]+)"', text))
    check(said == named, "… the script's names are the level's", said ^ named)
    if p.get("far_image"):
        from PIL import Image
        with Image.open(os.path.join(LEVELS, "assets", os.path.basename(p["far_image"]))) as im:
            check(im.size == (1920, 1080), "… its picture is as large as the screen", im.size)


def rebuilt(name):
    if not library():
        print("skip: the build script makes the same level (no library here)")
        return
    check(importlib.import_module(BUILT[name]).lv.project() == gamepieces.fill(load(name)), name + ": the build script makes the same level")


# The engine's stand-in: a clock of 60 frames a second, timers, events, players, spawns, named objects and blocks.
MOCK = r"""
local T = { now = 0, timers = {}, on = {}, players = {}, spawned = {}, cleared = 0, host = true, sw = {}, log = {}, blocks = {}, texts = {} }
hod = { overlay = {} }
function hod.after(s, f) T.timers[#T.timers + 1] = { at = T.now + s, f = f } return #T.timers end
function hod.every(s, f) T.timers[#T.timers + 1] = { at = T.now + s, f = f, every = s } return #T.timers end
function hod.on(e, f, o) T.on[e] = T.on[e] or {} table.insert(T.on[e], f) end
function hod.is_host() return T.host end
function hod.players() return T.players end
function hod.clear_stage() T.cleared = T.cleared + 1 return true end
function hod.spawn_enemy(k, x, y, o)
  if not T.host then return nil, "online: only the host spawns" end
  T.spawned[#T.spawned + 1] = { kind = k, x = x, y = y, alive = true }
  return #T.spawned
end
function hod.spawned(t) return T.spawned[t] end
function hod.switch(n, on)
  if not T.host then return nil, "online" end
  if on == nil then on = not T.sw[n] end
  if T.sw[n] ~= on then T.sw[n] = on T.log[#T.log + 1] = n .. (on and " on" or " off") if T.levers and T.levers[n] then T.fire("switched", n, on) end end
  return true
end
local function cells(x0, y0, x1, y1, f)
  assert(x0 % 16 == 0 and y0 % 16 == 0 and x1 % 16 == 0 and y1 % 16 == 0 and x1 > x0 and y1 > y0, "not whole cells")
  for y = y0, y1 - 16, 16 do for x = x0, x1 - 16, 16 do f(x // 16 .. "," .. y // 16, x, y) end end
end
function hod.clear_blocks(x0, y0, x1, y1) cells(x0, y0, x1, y1, function(k) T.blocks[k] = "air" end) return true end
function hod.restore_blocks(x0, y0, x1, y1) cells(x0, y0, x1, y1, function(k) T.blocks[k] = nil end) return true end
function hod.copy_blocks(x0, y0, x1, y1, x, y)
  cells(x0, y0, x1, y1, function(_, cx, cy) T.blocks[(x + cx - x0) // 16 .. "," .. (y + cy - y0) // 16] = cx // 16 .. "," .. cy // 16 end)
  return true
end
function hod.overlay.ready() return true end
function hod.overlay.text_width(s, o) return #s * 6 * o.size, 8 * o.size end
function hod.overlay.text(x, y, s) assert(#s <= 128 and x >= 0 and x < 1280, s) T.texts[s] = true return true end
function T.fire(e, ...) for _, f in ipairs(T.on[e] or {}) do f(...) end end
function T.pull(n) T.sw[n] = true T.fire("switched", n, true) end
function T.run(s)
  for _ = 1, math.floor(s * 60 + 0.5) do
    T.now = T.now + 1 / 60
    for i = 1, #T.timers do
      local t = T.timers[i]
      if t.at and T.now >= t.at - 1e-6 then t.at = t.every and t.at + t.every or nil t.f() end
    end
    T.fire("frame")
  end
end
function T.at(x, y) T.players = { { is_local = true, alive = true, feet_x = x, feet_y = y } } end
function T.kill() for _, e in ipairs(T.spawned) do if e.alive then e.alive = false T.fire("death", e) end end end
function T.eq(a, b, what) if a ~= b then error(what .. ": " .. tostring(a) .. ", wanted " .. tostring(b), 2) end end
"""
# How each script is played: Lua after the script's own text
PLAYS = {
    "Exploding Barrels Example": r"""
function hod.enemy_info(e) return e.info end
local function dies(o) T.fire("death", { info = { object = o } }) end
T.at(300, 991) T.run(0.1) T.eq(T.texts["Stand beside the table and press RT to pick it up."], true, "the first sign")
for _ = 1, 6 do dies(true) end dies(nil) T.run(5) T.eq(T.cleared, 0, "barrels don't count, and one Axe Armor is left")
dies(nil) T.run(1) T.eq(T.cleared, 0, "a moment later") T.run(2) T.eq(T.cleared, 1, "both are beaten: the chest comes")
dies(true) T.run(5) T.eq(T.cleared, 1, "once")
""",
    "Twenty Foes Example": r"""
T.at(860, 990)
T.run(7.5) T.eq(#T.spawned, 0, "nobody comes while the stage opens (four seconds)")
T.eq(next(T.texts), "Every enemy here is called in by the level's script", "the first text stands meanwhile")
T.run(1) T.eq(#T.spawned, 3, "the first wave")
T.run(10) T.eq(#T.spawned, 3, "no second wave while the first one lives")
T.run(36) T.eq(#T.spawned, 7, "but one that nobody finds doesn't hold the others up")
for _ = 1, 9 do T.kill() T.run(4) end
T.eq(T.cleared, 1, "the stage is cleared once")
T.eq(T.texts["Left: 20"] and T.texts["Left: 13"], true, "the number left is shown")
local n = #T.spawned T.run(20) T.eq(#T.spawned, n, "nobody comes after the end")
for _, e in ipairs(T.spawned) do T.eq(e.x > 96 and e.x < 1824 and e.y > 272 and e.y < 992, true, "comes inside the hall") end
""",
    "Long Rampart Example": r"""
T.at(200, 799) T.run(0.1) T.eq(T.texts["This level is 640 cells wide."], true, "the first sign")
T.at(9400, 799) T.run(0.1) T.eq(T.texts["Beat the Axe Knight. Then the chest comes."], true, "the last sign")
T.at(1000, 799) T.texts = {} T.run(0.1) T.eq(next(T.texts), nil, "no sign between them")
""",
    "Lever House Example": r"""
T.levers = { ["timed lever"] = true, sun = true, moon = true, star = true, ["last lever"] = true }
T.at(300, 959) T.run(1) T.eq(#T.log, 0, "nothing moves by itself")
T.pull("timed lever") T.eq(T.sw["timed door"], true, "the lever opens the first door")
T.run(8) T.eq(T.sw["timed door"], true, "it is open for eight seconds")
T.run(2) T.eq(T.sw["timed door"], false, "it shuts") T.eq(T.sw["timed lever"], false, "and the lever is back")
T.pull("timed lever") T.run(5) T.at(900, 959) T.run(30) T.eq(T.sw["timed door"], true, "open for good once somebody is through")
T.at(1300, 959)
T.pull("sun") T.run(1) T.eq(T.sw.sun, false, "a wrong lever goes back")
T.pull("moon") T.pull("star") T.run(1) T.eq(T.sw.moon == false and T.sw.star == false, true, "a wrong second one: all go back")
T.eq(T.sw["puzzle door"], nil, "the door is still shut")
T.pull("moon") T.run(1) T.pull("sun") T.run(1) T.pull("star") T.run(1)
T.eq(T.sw["puzzle door"], true, "the right order opens it") T.eq(T.sw.moon and T.sw.sun and T.sw.star, true, "and the levers stay")
T.texts = {} T.at(1250, 480) T.run(0.1) T.eq(next(T.texts), nil, "the halls' signs don't show in the gallery")
T.at(960, 480) T.run(0.1) T.eq(T.texts["The last lever ends the level: the chest comes."], true, "the last lever's does")
T.pull("plate") T.eq(T.sw.lift, true, "the plate starts the lift")
T.eq(T.cleared, 0, "not cleared yet") T.pull("last lever") T.run(1) T.eq(T.cleared, 1, "the last lever clears the stage")
T.host = false T.pull("last lever") T.run(1) T.eq(T.cleared, 2, "a guest's PC clears its stage too")
""",
    "Crumbling Well Example": r"""
local SPARE = {}
for k = 0, 3 do SPARE[k] = (6 + k) .. ",6" end
T.at(200, 640) T.run(1) T.eq(T.blocks["24,40"], nil, "the bridge stands")
T.at(420, 640) T.run(1.2) T.eq(T.blocks["24,40"], "72,40", "its first piece falls a second after a step on it")
T.eq(T.blocks["28,40"], nil, "the next ones a little later")
T.at(420, 863) T.run(7.5) for x = 24, 55 do T.eq(T.blocks[x .. ",40"], (x + 48) .. ",40", "all of it is gone") end
T.run(10) for x = 24, 55 do T.eq(T.blocks[x .. ",40"], nil, "and back") end
T.at(1060, 640) T.pull("plate") T.run(3)
for x = 72, 103 do T.eq(T.blocks[x .. ",40"], SPARE[(x - 72) % 4], "the second bridge is whole") end
T.eq(T.blocks["104,40"], nil, "and no longer than the gap")
local seen, both = {}, 0
for _ = 1, 24 do
  T.run(0.5)
  local n = 0
  for i, k in ipairs({ "125,37", "130,34", "135,31" }) do if T.blocks[k] == "6,6" then seen[i] = true n = n + 1 end end
  if n >= 2 then both = both + 1 end
end
T.eq(seen[1] and seen[2] and seen[3], true, "each step is there at times") T.eq(both > 3, true, "two at once, so that one can go on")
for k, v in pairs(T.blocks) do T.eq(v ~= "air", true, "nowhere is the wall behind taken away") end
T.pull("last lever") T.run(1) T.eq(T.cleared, 1, "the last lever clears the stage")
""",
}


def played(name):
    try:
        from test_nativemoves import lua_runner
        exe = lua_runner()
    except Exception as e:   # (no compiler here)
        exe = print("no Lua host: %s" % e)
    ready = os.path.join(tempfile.gettempdir(), "hod_native_lua", "lua_run.exe")   # (a worktree without the compiler: the one built before)
    exe = exe or (ready if os.path.isfile(ready) else None)
    if not exe:
        print("skip: %s's script played through (no Lua host here)" % name)
        return
    text = MOCK + "do\n" + load(name)["level_script"] + "\nend\n" + PLAYS[name]
    with tempfile.TemporaryDirectory(prefix="examplelevels_") as d:
        path = os.path.join(d, "play.lua")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        r = subprocess.run([exe, path], capture_output=True, text=True, timeout=60)
    check(r.returncode == 0, name + ": its script, played through", (r.stdout + r.stderr)[-400:])


if __name__ == "__main__":
    files()
    copies()
    for level in BUILT:
        whole(level)
        rebuilt(level)
        if level in PLAYS:   # (Castle Brawl's: tools/test_castle_brawl.py)
            played(level)
    print("%d failed: %s" % (len(FAILS), ", ".join(FAILS)) if FAILS else "all ok")
    sys.exit(bool(FAILS))
