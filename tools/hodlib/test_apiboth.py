"""Offline suite for apiboth.py: which scripts a format 2 mod may bring to an OpenHoD build without "script-values".

Both rule sets are run for real: the engine's own Lua runs the Builder's scripts over a mock `hod` as api 1 and as api 2 (where a
character is a value, and every call and field api 2 changes raises), and what the two do is compared line by line.

    py -3 tools/hodlib/test_apiboth.py
"""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

from charhost import charbuild, charvoice, movelib      # noqa: E402
from charhost import test_nativemoves as TN              # noqa: E402
from hodlib import apiboth as A, luanames                # noqa: E402
from hodlib import test_charmoves as TC                  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + str(what))
    if not ok:
        FAILS.append(what)


def why(src, *more):
    return A.check([("main", "lua", src.encode())] + [("more%d" % n, "lua", x.encode()) for n, x in enumerate(more)])


def test_lists():
    print("-- every name of the engine has been looked at")
    known = {k for k, v in luanames.names().items() if v != "table"}
    lists = (A.SAME, A.CHANGED, A.PARTIAL)
    check(set().union(*lists) == known, "each name is on a list, and no other (%s)" % sorted(known ^ set().union(*lists)))
    check(sum(map(len, lists)) == len(known), "on one list only")
    with open(os.path.join(HERE, "luals", "index.json"), encoding="utf-8") as f:
        events = json.load(f)["events"]
    check(A.EVENTS | A.EVENTS_CHANGED == set(events) and not A.EVENTS & A.EVENTS_CHANGED, "each event is on one list (%s)" % sorted(
        (A.EVENTS | A.EVENTS_CHANGED) ^ set(events)))


GOOD = {
    "plain calls": 'hod.on("stage_start", function() hod.log("info", "hi") end)',
    "a character filter": 'hod.on("input", function(p, held) return {buttons = held} end, {filter = {character = "vlad"}, order = 3})',
    "the options in a local": 'local BY = {filter = {character = "vlad"}}\nhod.on("input", function(p) end, BY)',
    "a death filter": 'hod.on("death", function(p) end, {filter = {kind = "player"}})',
    "a modifier": 'hod.on("character_spawn", function(p) hod.modifier{player = p, stat = "kick", scale = 1.5} end)',
    "own tables by a computed name": 'local T = {a = 1}\nhod.on("tick", function(p) local k = p.facing == 1 and "a" or "b"; T[k] = 2 end)',
    "lists by number": 'local L = {1, 2}\nfor i = 1, #L do hod.log("info", L[i]) end\nfor i, v in ipairs(L) do L[i + 1] = v end',
    "data by a computed name": 'local D = hod.data("moves")\nlocal function f(e, n) return (e.motions or {})[n] end\nf(D, "x")',
    "hod.vars by a computed name": 'hod.on("tick", function(p) local v = hod.vars(p); local k = tostring(p.hp); v[k] = 1 end)',
    "a word in a comment or a text": '-- hod.equip(p, 1, 5)\nhod.log("info", "hod.equip p.character")',
    "hod.get by a fixed name": 'local F = "velocity.x"\nhod.on("tick", function(p) hod.get(p, F) hod.get(p, "state") end)',
    "a loop, goto and const": 'local n <const> = 3\nfor i = 1, n do if i == 2 then goto on end hod.log("info", i) ::on:: end\nrepeat local x = 1 until x',
    "the same name in two scopes": 'do local k = tostring(1); local t = {}; t[k] = 1 end\nhod.on("tick", function(p) local k = "hp"; return p[k] end)',
    "400 names in a row": "a0 = {}\n" + "".join("a%d = a%d\n" % (i + 1, i) for i in range(400)) + "a400[tostring(1)] = 1",
    "a long chain": "local x = " + " .. ".join(['"a"'] * 60) + "\nlocal y = " + " + ".join(["1"] * 150),
    "numbers under computed names": 'local cool = {}\nhod.on("tick", function(p) local k = tostring(p.index); cool[k] = p.hp; cool[k] = (cool.x or 0) + 1 end)',
    "players by number": 'local L = {}\nhod.on("character_spawn", function(p) L[p.index + 0] = p; L[#L + 1] = p; table.insert(L, p) end)',
    "comments and texts of every form": '--[==[ hod.equip() ]] ]==] local s = [[\n]] .. "\\x41\\u{42}\\z\n   \\065" --[[ x ]] hod.log("info", s)',
    "a class": 'local C = {}\nC.__index = C\nfunction C.new(a) return setmetatable({a = a}, C) end\nfunction C:go() return self.a end\nC.new(1):go()',
    # review round 2 of 852a7827: per-player state and copies
    "state by p.index": 'local st = {}\nhod.on("tick", function(p) local i = p.index; local s = st[i] or {t = 0}; st[i] = s; s.who = p end)',
    "state by p.index, made when missing": 'local st = {}\nhod.on("tick", function(p) local i = p.index; local s = st[i]; if not s then s = {}; st[i] = s end end)',
    "state by the player": 'local st = {}\nhod.on("tick", function(p) local s = st[p] or {t = 0}; st[p] = s; s.t = s.t + 1; s.who = p end)',
    "state in a helper": (
        'local st = {}\nlocal function of(p) local i = p.index; local s = st[i]; if not s then s = {last = p}; st[i] = s end; return s end\n'
        'hod.on("tick", function(p) of(p).t = 1 end)\nhod.on("hurt", function(p) of(p).t = 2 end)'),
    "state in a handler with a name": 'local st = {}\nlocal function tick(p) local s = st[p.index] or {}; st[p.index] = s end\nhod.on("tick", tick)',
    "state for each of hod.players()": 'local st = {}\nhod.on("stage_start", function() for _, p in ipairs(hod.players()) do st[p] = st[p] or {who = p} end end)',
    "state by a key of any kind": 'local st = {}\nfunction get(i) local s = st[i] or {}; st[i] = s; return s end\nget("a").n = 1',
    "a copy": 'local function copy(t) local c = {}; for k, v in pairs(t) do c[k] = v end; return c end\ncopy({a = 1, b = {2}})',
    "a copy of the mod's data": 'local c = {}\nfor k, v in pairs(hod.data("moves")) do c[k] = v end',
    "a filter in a local with its text": 'local c <const> = "vlad"\nhod.on("tick", function(p) end, {filter = {character = c}})',
}

# (what each of these could hide: `print(x.left[tostring(1)])` would read a field of a player by a computed name)
LEFT = '\nhod.on("tick", function() print(st.left[tostring(1)]) end)'

BAD = {
    "an item call": ('hod.equip(p, 1, 5)', "main:1 uses hod.equip"),
    "a constant of item numbers": ('local k = hod.item_kinds.weapon', "hod.item_kinds.weapon"),
    "a whole table of them": ('local k = hod.cast_kinds', "hod.cast_kinds"),
    "a call api 1 doesn't have": ('local w = hod.item("whip")', "hod.item, which isn't the same in api 2"),
    "a call nobody knows": ('hod.histroy()', "hod.histroy"),
    "hod in a local": ('local h = hod\nh.equip()', "passes hod on"),
    "hod by a computed name": ('local n = "equip"\nhod[n]()', "passes hod on"),
    "hod given to a call": ('for k in pairs(hod) do end', "passes hod on"),
    "rawget of a changed call": ('rawget(hod, "equip")', "hod.equip"),
    "rawget of something else": ('local t = {}\nrawget(t, "character")', "rawget"),
    "hod.on in a local": ('local on = hod.on\non("cast", print)', "without calling it"),
    "a changed event": ('\nhod.on("cast", function() end)', "main:2 hears the event cast"),
    "an event nobody knows": ('hod.on("explode", function() end)', "isn't known"),
    "a computed event": ('for _, e in ipairs({"cast"}) do hod.on(e, print) end', "can't read"),
    "an index filter": ('hod.on("death", print, {filter = {index = 3}})', "index"),
    "a number as a filter's kind": ('hod.on("death", print, {filter = {kind = 3}})', "not one fixed name"),
    "a filter made elsewhere": ('local f = {}\nhod.on("death", print, {filter = f})', "filter"),
    "a filter in brackets": ('hod.on("death", print, {["filter"] = {["index"] = 1}})', "index"),
    "a filter changed later": ('local o = {filter = {kind = "player"}}\no.filter.index = 3\nhod.on("death", print, o)', "another line uses"),
    "options from a call": ('local function o() return {} end\nhod.on("death", print, o())', "options"),
    "p.character": ('hod.on("tick", function(p) if p.character == 3 then end end)', "field character"),
    'p["character"]': ('hod.on("tick", function(p) return p["character"] end)', "field character"),
    "p[k], k a fixed name": ('local k = "character"\nhod.on("tick", function(p) return p[k] end)', "field character"),
    "p[k], k computed": ('hod.on("tick", function(p) return p["char" .. "acter"] end)', "computed name"),
    "p[k] of a player in a local": ('hod.on("tick", function(p) local q = p; for _, k in ipairs({"character"}) do print(q[k]) end end)', "computed name"),
    "p[k] of a player in an own field": ('local T = {}\nhod.on("tick", function(p) T.who = p; local k = T.x; print(T.who[k]) end)', "computed name"),
    "a key with a backslash": ('hod.on("tick", function(p) return p["\\99haracter"] end)', "field character"),
    "p.seat": ('hod.on("tick", function(p) return p.seat end)', "field seat"),
    "p.equip": ('hod.on("tick", function(p) return p.equip end)', "field equip"),
    "hod.get of the character": ('hod.on("tick", function(p) return hod.get(p, "character") end)', "field character"),
    "hod.get of equipment": ('hod.on("tick", function(p) return hod.get(p, "equip.0") end)', "field equip.0"),
    "hod.get by a computed name": ('hod.on("tick", function(p, dt) return hod.get(p, "equip." .. dt) end)', "can't read"),
    "hod.data items": ('local i = hod.data("items")', 'hod.data("items")'),
    "hod.data without brackets": ('local i = hod.data"items"', "hod.data"),
    "a modifier of one weapon": ('hod.modifier{stat = "atk", weapon = 5, add = 1}', "weapon, which carries a number"),
    "a modifier of one item": ('hod.modifier({stat = "subweapon_cost", item = 5})', "item, which carries a number"),
    "a modifier made elsewhere": ('local m = {stat = "atk"}\nm.weapon = 5\nhod.modifier(m)', "hod.modifier"),
    "a modifier with a computed key": ('local k = tostring(1)\nhod.modifier{stat = "atk", [k] = 5}', "key the check can't read"),
    "load": ('load("hod.equip()")()', "load"),
    "_G": ('_G["hod"].log("info", "x")', "_G"),
    "_ENV": ('local e = _ENV', "_ENV"),
    "require": ('local x = require("x")', "require"),
    "a metatable": ('hod.on("tick", function(p) getmetatable(p).__index(p, "character") end)', "getmetatable"),
    "a name from nowhere": ('io2.open("x")', "io2"),
    "its own hod": ('local hod = {}\nhod.equip()', "hod of its own"),
    "a name put into hod": ('hod.log = print', "into hod"),
    # review round 1 of b08006dc
    "a comment that ends at CR": ('hod.log("info", "a") -- note\rhod.equip(nil, 1, 5)', "main:2 uses hod.equip"),
    "a whole file with CR": ('-- header\rhod.on("tick", function(p) return p.character end)\r', "main:2 uses the field character"),
    "an option of no event": ('hod.on("hurt", function(p) end, {bogus = 1})', "the option bogus"),
    'the option character = "any"': ('hod.on("hurt", function(p) end, {character = "any"})', "the option character"),
    "an answer option": ('hod.on("hurt", function(p) end, {miss = "refuse"})', "the option miss"),
    "a filter the event doesn't read": ('hod.on("death", function(p) end, {filter = {character = "vlad"}})', "doesn't read"),
    "a character by number": ('hod.on("hurt", function(p) end, {filter = {character = 3}})', "not one fixed name"),
    "a player under a computed name": (
        'local seats = {}\nhod.on("character_spawn", function(p)\n  local side = p.index == 0 and "left" or "right"\n  seats[side] = p\nend)\n'
        'hod.on("tick", function()\n  for _, f in ipairs({"hp", "character"}) do print(seats.left[f]) end\nend)',
        "main:4 puts a value under a computed name"),
    "the same in a constructor": ('local k = tostring(1)\nhod.on("tick", function(p) local t = {[k] = p} end)', "computed name"),
    # found while the check was moved to a parser
    "a metatable that reads a player": ('local T = {}\nhod.on("tick", function(p) setmetatable(T, {__index = p}); print(T[tostring(1)]) end)', "__index"),
    "a metatable with a function": ('local P\nlocal T = setmetatable({}, {__index = function(t, k) return P end})', "__index"),
    "a sum that isn't a number": ('local M = {}\nfunction M.__add(a, b) return "character" end\nlocal t = setmetatable({}, M)\n'
                                  'hod.on("tick", function(p) return p[t + 1] end)', "__add"),
    "a metamethod under a computed name": ('local M = {}\nM["__" .. "add"] = function() return "character" end\nsetmetatable({}, M)', "setmetatable"),
    "Lua's own function replaced": ('function tostring(x) return x end', "Lua's tostring"),
    "Lua's math changed": ('math.floor = function() return "character" end', "Lua's math"),
    "Lua's math in a local": ('local m = math\nm.floor = print', "passes math on"),
    "a player's method": ('hod.on("tick", function(p) return p:character() end)', "field character"),
    "a second scope's variable": ('local k = "hp"\ndo local k = tostring(1); hod.on("tick", function(p) return p[k] end) end', "computed name"),
    "options from a call's second answer": ('local function f() return print, {filter = {index = 1}} end\nhod.on("tick", f())', "one answer"),
    "options another line changes": ('local o = {}\no.bogus = 1\nhod.on("tick", print, o)', "another line uses"),
    "options given to a call": ('local o = {}\nlocal function f(x) x.bogus = 1 end\nf(o)\nhod.on("tick", print, o)', "another line uses"),
    "a player from a call's second answer": ('hod.on("tick", function(p) local a, b = (function() return 1, p end)(); print(b[tostring(1)]) end)', "computed name"),
    "a player through three names, last line first": (
        'local a, b, c\nlocal function f() print(c[tostring(1)]); c = b; b = a end\nhod.on("tick", function(p) a = p; f() end)', "computed name"),
    "a nesting no check can read": ("local x = " + "(" * 400 + "1" + ")" * 400, "nested"),
    "what isn't Lua": ('hod.log("info", "x") ?', "can't be read"),
    "an escape Lua doesn't have": ('hod.log("info", "\\q")', "can't be read"),
    "an open bracket": ('hod.log("info"', "can't be read"),
    # review round 2 of 852a7827
    "a filter that is still nil": ('local c\nhod.on("tick", function(p) end, {filter = {character = c}})\nc = "vlad"', "main:2 has a filter whose character"),
    "a kind that is still nil": ('local k\nhod.on("death", function(p) end, {filter = {kind = k}})\nk = "enemy"', "main:2 has a filter whose kind"),
    "a filter from a global": ('hod.on("tick", function(p) end, {filter = {character = C}})\nC = "vlad"', "main:1 has a filter whose character"),
    "options that are still nil": ('local O\nhod.on("tick", function(p) end, O)\nO = {filter = {character = "vlad"}}', "main:2 calls hod.on with options"),
    "options with a filter that is still nil": ('local c\nlocal O = {filter = {character = c}}\nhod.on("tick", function(p) end, O)\nc = "vlad"', "whose character"),
    "state by a key of any kind, one a player": (
        'local st = {}\nfunction get(i) local s = st[i]; st[i] = s end\nhod.on("tick", function(p) st[1] = p; get("left") end)' + LEFT, "main:2 puts a value"),
    "the same through table.insert": (
        'local st, L = {}, {}\nfunction get(i) st[i] = L[1] end\nhod.on("tick", function(p) table.insert(L, p); get("left") end)' + LEFT, "main:2 puts a value"),
    "the same with table.insert in a local": (
        'local st, L, add = {}, {}, table.insert\nfunction get(i) st[i] = L[1] end\nhod.on("tick", function(p) add(L, p); get("left") end)' + LEFT, "main:2 puts a value"),
    "the same through pcall": (
        'local st, L = {}, {}\nfunction get(i) st[i] = L[1] end\nhod.on("tick", function(p) pcall(table.insert, L, p); get("left") end)' + LEFT, "main:2 puts a value"),
    "the same through table.move": (
        'local st, L = {}, {}\nfunction get(i) st[i] = L[1] end\nhod.on("stage_start", function() table.move(hod.players(), 1, 1, 1, L); get("left") end)' + LEFT,
        "main:2 puts a value"),
    "the same from a constructor": ('local st = {}\nhod.on("tick", function(p) local L = {p}; st[tostring("left")] = L[1] end)' + LEFT, "main:2 puts a value"),
    "the same from {...}": ('local st = {}\nlocal function f(...) local L = {1, ...}; st[tostring("left")] = L[2] end\nhod.on("tick", function(p) f(1, p) end)' + LEFT,
                            "main:2 puts a value"),
    "the same from a named field": ('local st, T = {}, {}\nhod.on("tick", function(p) T.who = p; st[tostring("left")] = T[tostring("who")] end)' + LEFT, "main:2 puts a value"),
    "a copy of a table with a player": ('local st = {}\nhod.on("tick", function(p) for k, v in pairs({left = p}) do st[k] = v end end)' + LEFT, "main:2 puts a value"),
    "a copy of hod.players()": ('local st = {}\nlocal function copy(t) for k, v in pairs(t) do st[k] = v end end\nhod.on("tick", function() copy(hod.players()) end)' + LEFT,
                                "main:2 puts a value"),
    "ipairs' step over another table": (
        'local st = {}\nhod.on("tick", function(p) local own = {}; for i, v in ipairs(own), hod.players(), 0 do st[tostring("left")] = v end end)' + LEFT, "main:2 puts a value"),
    "a list in a table of the engine's": (
        'local st = {}\nhod.on("tick", function(p) local t = hod.enemy_info(p); st[tostring("left")] = t.list[1] end)' + LEFT, "main:2 puts a value"),
    "the same list, stored first": (
        'local st, T = {}, {}\nhod.on("tick", function(p) local t = hod.enemy_info(p); T[tostring("a")] = t.list; st[tostring("left")] = T.a[1] end)' + LEFT, "main:2 puts a value"),
    "index of a table of its own": ('local st = {}\nlocal function put(t, p) st[t.index] = p end\nhod.on("tick", function(p) put({index = "left"}, p) end)' + LEFT,
                                    "main:2 puts a value"),
    "index of a parameter of a shared function": ('local st = {}\nfunction put(t, p) st[t.index] = p end\nhod.on("tick", function(p) put({index = "left"}, p) end)' + LEFT,
                                                  "main:2 puts a value"),
    "index, the function passed on": (
        'local st = {}\nlocal function put(t, p) st[t.index] = p end\nhod.on("tick", function(p) put(p, p); pcall(put, {index = "left"}, p) end)' + LEFT, "main:2 puts a value"),
    "index, a parameter given something else": (
        'local st = {}\nhod.on("tick", function(t) local p = t; t = {index = "left"}; st[t.index] = p end)' + LEFT, "main:2 puts a value"),
    "a player as a key that may be a text": ('local st = {}\nhod.on("tick", function(p) local k = p; if p.hp == 1 then k = "left" end; st[k] = p end)' + LEFT, "main:2 puts a value"),
    "a player from a function of its own": (
        'local st = {}\nlocal function me(p) if p then return p end; return "x" end\nhod.on("tick", function(p) st[tostring("left")] = me(p) end)' + LEFT, "main:3 puts a value"),
    "a text's function as a metamethod": (
        'local M = {}\nM[tostring("__add")] = ("").format\nlocal t = setmetatable({}, M)\nhod.on("tick", function(p) return p["character" + t] end)', "main:2 puts a function"),
}


def test_owners():
    print("-- a character's script: player events need the filter of a character that lists it")

    def of(src, names=("vlad",)):
        return A.check([("main", "lua", src.encode())], {"main": list(names)}) or ""

    f = 'hod.on("%s", function(p) end, {filter = {%s}})'
    for e in sorted(A.EVENTS - A.NO_PLAYER):
        bare, named = of('hod.on("%s", function(p) end)' % e), of(f % (e, 'character = "vlad"'))
        if "character" in A.FILTERS.get(e, ()):
            check("without the character filter" in bare and 'character = "vlad"' in bare and not named, "%s: with the filter only" % e)
        else:
            check("has no character filter" in bare and named, "%s: refused, there is no such filter" % e)
    for e in sorted(A.NO_PLAYER):
        check(not of('hod.on("%s", function() end)' % e), "%s is about no player" % e)
    check("has no character filter" in of(f % ("death", 'kind = "player"')) and not of(f % ("death", 'kind = "enemy"')),
          "a death of an enemy, not of a player")
    check("without the character filter" in of(f % ("tick", "player = true")), "every player isn't the character")
    check("doesn't list this script" in of(f % ("tick", 'character = "mina"')), "another character's name")
    check(not of(f % ("tick", 'character = "mina"'), ("vlad", "mina")), "two characters with one script")
    check(of('hod.on("tick", function(p) end)', ()) != "", "a script that a character of the game lists")
    check(why('hod.on("tick", function(p) end)') is None, "a script no character lists may hear every player")

    def two(lib, main="reg()", owners=None):
        return A.check([("lib", "lua", lib.encode()), ("main", "lua", main.encode())], owners or {"main": ["vlad"]}) or ""

    reg = 'function reg() hod.on("%s", function(p) end%s) end'
    got = two(reg % ("input", ""))
    check(got.startswith("lib:1 ") and "inside a function" in got and "no character lists" in got and "character filter" in got, "a helper no character lists: " + got)
    check("lib:1 " in two('hod.on("stage_start", function() hod.on("input", print) end)'), "also inside a handler")
    check("lib:1 " in two(reg % ("death", "")) and "lib:1 " in two(reg % ("revive", "")), "and for the events without a character filter")
    check(not two(reg % ("input", ', {filter = {character = "vlad"}}')), "with the character's filter it passes")
    check("lib:1 " in two(reg % ("input", ', {filter = {character = "mina"}}')), "not with another character's")
    check(not two(reg % ("stage_start", "")) and not two(reg % ("death", ', {filter = {kind = "enemy"}}')), "events about no player pass")
    check(not two('hod.on("input", function(p) end)', ""), "outside a function it is the script's own")
    pair = {"main": ["vlad"], "lib": ["mina"]}
    check("inside a function" in two(reg % ("input", ', {filter = {character = "mina"}}'), "reg()", pair), "a function of another character's script")
    check(not two('hod.on("input", print, {filter = {character = "mina"}})', "", pair), "each character's own script, outside a function")
    both_ = {"main": ["vlad"], "lib": ["mina", "vlad"]}
    check(not two(reg % ("input", ', {filter = {character = "vlad"}}'), "reg()", both_), "a character that lists all of them")
    with open(os.path.join(TOOLS, "hodproxy", "behaviour", "bh_api.h"), encoding="utf-8") as fh:
        body = fh.read().split("static bool filter_key_ok(uint8_t ev, const char* k) {", 1)[1].split("default: return false", 1)[0]
    engine, names, keys = {}, [], False
    for case, key in re.findall(r'case EV_(\w+):|!strcmp\(k, "(\w+)"\)', body):
        if case:
            names, keys = (names if not keys else []) + [case.lower()], False
        else:
            keys = True
            for n in names:
                engine.setdefault(n, set()).add(key)
    check({k: v for k, v in engine.items() if k in A.EVENTS} == {k: set(v) for k, v in A.FILTERS.items()}, "the filters are the engine's")


def test_rules():
    print("-- what passes")
    for what, src in GOOD.items():
        got = why(src)
        check(got is None, "%s%s" % (what, ": " + got if got else ""))
    print("-- what is refused, and why")
    for what, (src, want) in BAD.items():
        got = why(src)
        check(got is not None and want in got, "%s: %s" % (what, got))
    check("WebAssembly" in A.check([("w", "wasm", b"\0asm")]), "WebAssembly")
    check("UTF-8" in A.check([("main", "lua", b"\xff")]), "a script that isn't text")
    check(A.check([]) is None, "no scripts")
    put = 'hod.on("spawn", function(p) hod.vars(p).who = p end)'
    read = 'hod.on("tick", function(p) local k = tostring(1); print(hod.vars(p).who[k]) end)'
    check(why(read) is None and why(read, put) is not None, "a field another script of the mod gives a player")
    get = 'FIELD = "hp"\nhod.on("tick", function(p) return hod.get(p, FIELD) end)'
    check(why(get) is None and "can't read" in (why(get, 'FIELD = "character"') or ""), "a global that another script gives another text")
    check(why("local " + get, 'FIELD = "character"') is None, "a local of that name is its own")
    check(why("shout()", "function shout() end") is None and why("shout()") is not None, "a global another script makes")


# ------------------------------------------------------------------ both rule sets, run
MOCK = r"""
local MODE, DATA, CHANGED, SAME, SRC = %s, %s, %s, %s, {%s}
local out, handlers = {}, {}
local function show(v, deep)
  if type(v) == "function" then return "fn" end
  if type(v) ~= "table" then return tostring(v) end
  if rawget(v, "#") then return v["#"] end
  if deep then return "{}" end
  local keys = {}
  for k in pairs(v) do keys[#keys + 1] = tostring(k) end
  table.sort(keys)
  for i, k in ipairs(keys) do keys[i] = k .. "=" .. show(v[k] == nil and v[tonumber(k)] or v[k], true) end
  return "{" .. table.concat(keys, ",") .. "}"
end
local function say(what, ...)
  local a = table.pack(...)
  for i = 1, a.n do a[i] = show(a[i]) end
  out[#out + 1] = what .. "(" .. table.concat(a, ", ") .. ")"
end
local function changed(what) error("api 2 changes " .. what, 0) end
local function value() return MODE == 2 and setmetatable({["#"] = "a character"}, {__index = function(_, k) changed("." .. k) end}) or 70 end
local function player(f)
  f["#"] = "player"
  return setmetatable(f, {__index = function(_, k)
    if k == "character" then return value() end
    if (k == "seat" or k == "equip") and MODE == 2 then changed(k) end
  end})
end
hod = {
  data = function(n)
    if MODE == 2 and (n == "characters" or n == "items") then changed("hod.data " .. n) end
    return DATA[n]
  end,
  on = function(ev, fn, o)
    local f = o and o.filter or {}
    if MODE == 2 and f.index then changed("the filter index") end
    say("on", ev, f)
    handlers[#handlers + 1] = {ev, fn}
  end,
  vars = function(p) local v = rawget(p, "v") or {} rawset(p, "v", v) return v end,
  get = function(p, k)
    say("get", k)
    if k == "character" then return value() end
    if k == "state" then return rawget(p, "state") end
    if k:sub(1, 6) == "equip." and MODE == 2 then changed(k) end
    return 120
  end,
  modifier = function(t)
    if MODE == 2 and (t.weapon or t.item) then changed("a modifier's number") end
    say("modifier", t)
  end,
  set_state = function(p, s) say("set_state", s) return true end,
  state = function(t) say("state", t) end,
}
local answers = {rand_int = 1, grounded = true, sound = 1, strike = 1, floor_push = -1, dist = 10, facing = 1, rand = 0.5}
local nested = {}
for name in SAME:gmatch("%%S+") do
  local a, b = name:match("^([^.]+)%%.(.+)$")
  local t = hod
  if a then nested[a] = nested[a] or {} hod[a] = nested[a] t = nested[a] end
  if not t[b or name] then t[b or name] = function(...) say(name, ...) return answers[name] end end
end
for name in CHANGED:gmatch("%%S+") do
  local a, b = name:match("^([^.]+)%%.(.+)$")
  if not a then hod[name] = function(...) if MODE == 2 then changed("hod." .. name) end say(name, ...) end end
end
local ok, err = pcall(function()
  for i, s in ipairs(SRC) do assert(load(s, "=script" .. i, "t"))() end
  local function send(ev, ...)
    for _, h in ipairs(handlers) do
      if h[1] == ev then
        local got = show(h[2](...))
        out[#out + 1] = ev .. " -> " .. got
      end
    end
  end
  send("stage_start")
  for _, hp in ipairs({100, 5}) do
    local p = player{state = 1, facing = 1, x = 10, y = 20, feet_x = 10, feet_y = 40, hp = hp, hp_max = 100, atk = 12}
    send("spawn", p)
    send("character_spawn", p)
    for _, st in ipairs({1, 2, 5, 14, 15, 27, 33}) do
      p.state = st
      for _, press in ipairs({0, 0x2, 0x10, 0x20, 0x40, 0x80, 0x100, 0x200}) do
        for _, dir in ipairs({0, 0x2, 0x4, 0x8}) do
          send("tick", nil, 1 / 60)
          send("before_update", p, 1 / 60)
          send("input", p, dir | press, press, 0)
          send("after_update", p, 0.1)
        end
      end
      for _ = 1, 20 do send("tick", nil, 1 / 60) end
      send("attack", p, 1)
      send("hurt", p, nil, 9, 0, 0)
      send("input", p, 0x20, 0x20, 0)
    end
    p.hp = 0
    send("after_update", p, 0.1)
    send("after_update", p, 0.1)
    send("death", p)
  end
end)
print(table.concat(out, "\n"))
print(ok and "END" or "ERROR " .. tostring(err))
"""


def run(exe, scripts, data, mode):
    """The lines one rule set prints for the scripts."""
    long = ["[====[\n%s]====]" % s for s in scripts]
    names = [json.dumps(" ".join(sorted(x))) for x in (A.CHANGED, A.SAME)]
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "both.lua")
        with open(f, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(MOCK % (mode, TN.lua_value(data), names[0], names[1], ", ".join(long)))
        r = subprocess.run([exe, f], capture_output=True, text=True, timeout=120)
    return r.stdout.splitlines() or [r.stderr.strip()]


def both(exe, what, scripts, data, same=True):
    """The scripts pass the check and do the same under both rule sets (same=False: they are refused, and they don't)."""
    got = A.check([("s%d" % n, "lua", s.encode()) for n, s in enumerate(scripts)], {"s%d" % n: ["vlad"] for n in range(len(scripts))})
    check((got is None) == same, "%s: the check %s" % (what, "lets it through" if got is None else "refuses: " + got))
    if exe is None:
        return None
    one, two = run(exe, scripts, data, 1), run(exe, scripts, data, 2)
    if same:
        bad = next((x for x in zip(one, two) if x[0] != x[1]), None)
        check(one[-1] == "END" and one == two, "%s: the same %d lines in both (%s)" % (what, len(one), bad or one[-1]))
    else:
        check(one[-1] == "END" and one != two, "%s: they differ (api 1: %s; api 2: %s)" % (what, one[-1], two[-1]))
    return one


def voices():
    lines = ["ATK1", "ATK2", "DAM1", "OUT1"]
    return charvoice.lua({"name": "abcd", "script": lines, "select": None}, "vlad", ["SAY1"])


def test_both():
    print("-- the Builder's scripts under both rule sets")
    exe = TN.lua_runner()
    if exe is None:
        print("-- no clang / Visual Studio here: the Lua runs skipped")
    parts = {"name": "Vlad", "frame": "simon", "body": {"from": "simon"}, "voice": {"from": None}}
    parts["abilities"] = {"kick": False, "kick_speed": 150, "backdash": 80, "air_backdash": 1, "slide": 1, "run": 1}
    voice = voices()
    main = charbuild._lua("charparts-vlad", "vlad", parts, voice).decode()
    data = {"assets": {"sounds": {"voice": {"xsb": "VX_abcd.xsb", "xwb": "VX_abcd.xwb"}}}, "characters": {"vlad": {"id": 70}}}
    got = both(exe, "the entry script with move settings and voices", [main], data)
    if got:
        text = "\n".join(got)
        check(text.count("sound(VX_abcd_OUT1") == 2, "the death line speaks once for each of the character's deaths")
        check("sound(VX_abcd_ATK1" in text and "sound(VX_abcd_DAM1" in text, "and the attack and hurt lines")
    triggers = {}
    for m in movelib.catalog():
        triggers.setdefault(m.get("trigger"), []).append(m["id"])
    for m in movelib.catalog():
        mv = movelib.make("vlad", movelib.check([{"id": m["id"]}], "simon"), "simon", {}, "vlad")
        got = both(exe, "the library move " + m["id"], [mv["files"][mv["scripts"][0]["lua"]].decode()],
                   dict(data, moves=json.loads(mv["files"][mv["data"]["moves"]])))
        if got and m["id"] != "backdash_triple":
            check(any(x.startswith("set_state(") for x in got), "and the run really started it")
    one = [x[0] for t, x in triggers.items()]
    mv = movelib.make("vlad", movelib.check([{"id": x} for x in one], "simon"), "simon", {}, "vlad")
    both(exe, "the entry script and %d moves" % len(one), [main, mv["files"][mv["scripts"][0]["lua"]].decode()],
         dict(data, moves=json.loads(mv["files"][mv["data"]["moves"]])))
    for what, entry in (("a move of the move editor", {"custom": {"id": "combo", "name": "Combo", "model": copy.deepcopy(TC.COMBO)}}),
                        ("a move on every input", TC.OTHER),
                        ("a borrowed native move", TN.SIMON)):
        mv = movelib.make("vlad", movelib.check([copy.deepcopy(entry)], "soma"), "soma", {187: 21, 239: 30, 34: 3}, "vlad")
        both(exe, what, [main, mv["files"][mv["scripts"][0]["lua"]].decode()],
             dict(data, moves=json.loads(mv["files"][mv["data"]["moves"]])))
    print("-- scripts that must differ")
    old = ('local me = (hod.data("characters") or {})["vlad"]\nhod.on("death", function(p)\n'
           '  if me and p.character == me.id then hod.sound("OUT", p.x, p.y) end\nend, {filter = {kind = "player"}})\n')
    both(exe, "the death line as it was", [old], data, False)
    both(exe, "a compared character", ['hod.on("tick", function() end)\nhod.on("death", function(p) if p.character == 70 then hod.log("info", "me") end end)'],
         data, False)
    both(exe, "an item by number", ['hod.on("character_spawn", function(p) hod.equip(p, 1, 5) end)'], data, False)


def main():
    test_lists()
    test_rules()
    test_owners()
    test_both()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
