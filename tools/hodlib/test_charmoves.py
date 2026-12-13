"""Tests for hodlib/charmoves.py (character moves from the graph / timeline editor) and its place in the move library
(tools/charhost/movelib.py). docs/research/EM_TIMELINE_EDITOR_PLAN.md §12.

The model checks and refusals, the Lua each block makes, movelib's custom entries (slots, motions, input clashes with
library triggers), and a run of a compiled two-node move inside the behaviour engine's own Lua (moves/offline/lua_run.c,
as test_nativemoves.py; skipped with a note when the checkout's clang is not here) with a mock game: the input starts
it, MP is spent, the hit box strikes only inside its window with its own key, the cancel window goes to the next node,
a hold fires once and its button is kept from the game while it charges, the invulnerable window cancels hits, and the
move ends in idle.
    .venv/Scripts/python.exe -I tools/hodlib/test_charmoves.py
"""
import copy
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import bhmodel as B          # noqa: E402
from hodlib import charmoves as C        # noqa: E402
from charhost import movelib as L        # noqa: E402
from charhost import test_nativemoves as TN   # noqa: E402

FAILS = []
N = [0]


def check(cond, name):
    N[0] += 1
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def refused(model, pattern):
    try:
        C.check(model)
    except B.ModelError as e:
        return pattern in str(e) or str(e)
    return False


COMBO = {"nodes": [
    {"name": "slash", "length": 0.6, "mp": 5, "cooldown": 0,
     "tracks": {"anim": [{"at": 0, "len": 0.3, "motion": "windup"}, {"at": 0.3, "len": 0.3, "motion": "swing"}],
                "hit": [{"at": 0.3, "len": 0.15, "ahead": 24, "up": 4, "hw": 18, "hh": 12, "power": 1.5}],
                "move": [{"at": 0, "len": 0.2, "vx": 120}],
                "invuln": [{"at": 0, "len": 0.1}],
                "events": [{"at": 0, "do": "sound", "cue": "SE_SWING"}, {"at": 0.3, "do": "reset_attack"}]}},
    {"name": "slash2", "length": 0.5, "cooldown": 2,
     "tracks": {"anim": [{"at": 0, "len": 0.5, "motion": "swing"}],
                "hit": [{"at": 0.1, "len": 0.2}],
                "move": [{"at": 0, "len": 0.05, "vy": -300, "once": True}]}},
    {"name": "charge", "length": 0.4, "tracks": {"anim": [{"at": 0, "len": 0.4, "motion": "windup"}]}}],
    "edges": [{"from": "*", "to": "slash", "on": {"button": "x", "dir": "forward"}},
              {"from": "slash", "to": "slash2", "on": {"button": "x"}, "window": [0.35, 0.2]},
              {"from": "*", "to": "charge", "on": {"button": "y", "hold": 0.5}}]}


# a second custom move after COMBO (its hook runs after COMBO's: their player vars must stay apart), with a mixed-case
# motion name (the motions file takes a-z only)
OTHER = {"custom": {"id": "other", "name": "Other", "model": {
    "nodes": [{"name": "Poke", "length": 0.3, "tracks": {"anim": [{"at": 0, "len": 0.3, "motion": "WindUp"}]}}],
    "edges": [{"from": "*", "to": "Poke", "on": {"button": "b"}}]}}, "anims": {"WindUp": 7}}


def test_model():
    print("-- the model")
    m = C.check(COMBO)
    check([n["name"] for n in m["nodes"]] == ["slash", "slash2", "charge"], "three nodes, in order")
    check(m["edges"][0]["on"] == {"button": "x", "dir": "forward", "hold": 0.0, "where": "ground"},
          "an input is normalised (hold 0, where ground)")
    check(m["edges"][1]["window"] == [0.35, 0.2], "a cancel edge keeps its window")
    check(m["nodes"][0]["tracks"]["hit"][0]["power"] == 1.5 and m["nodes"][1]["end"] == {"to": "idle"},
          "spans keep their fields; the end defaults to idle")
    x = copy.deepcopy(COMBO)
    x["nodes"][0]["tracks"]["hit"][0]["at"] = 0.32
    check(C.check(x)["nodes"][0]["tracks"]["hit"][0]["at"] == 0.3, "times snap to 0.05 s")
    check(C.compile_move("combo", COMBO)["states"] == 3, "one script state per node")
    check(C.motions(m) == {"windup": "windup", "swing": "swing"}, "the anim track's motion names, once each")
    bad = []
    for why, f, pat in [
        ("a node past 10 s", lambda d: d["nodes"][0].update(length=11), "length"),
        ("a span after its node's end", lambda d: d["nodes"][0]["tracks"]["hit"][0].update(at=0.5), "after the node's end"),
        ("two spans overlapping", lambda d: d["nodes"][0]["tracks"]["hit"].append({"at": 0.35, "len": 0.1}), "overlap"),
        ("no animation at 0", lambda d: d["nodes"][0]["tracks"]["anim"].pop(0), "starts at 0"),
        ("a name used twice", lambda d: d["nodes"][1].update(name="slash"), "used twice"),
        ("a reserved name", lambda d: d["nodes"][2].update(name="idle"), "letters, digits"),
        ("an edge to nowhere", lambda d: d["edges"][0].update(to="nope"), "edge 1.to"),
        ("an unknown button", lambda d: d["edges"][0]["on"].update(button="z"), "button"),
        ("a hold with a direction", lambda d: d["edges"][2]["on"].update(dir="up"), "no direction"),
        ("a window past its node", lambda d: d["edges"][1].update(window=[0.5, 0.2]), "ends after"),
        ("a window on a start edge", lambda d: d["edges"][0].update(window=[0, 0.1]), "no window"),
        ("a node nothing leads to", lambda d: d["edges"].pop(2), "nothing leads to it"),
        ("no start edge", lambda d: [e.update({"from": "slash", "window": [0, 0.1]}) for e in d["edges"] if e["from"] == "*"], "from \"*\""),
        ("two edges on one input from one place", lambda d: d["edges"].append({"from": "*", "to": "charge", "on": {"button": "x", "dir": "forward"}}), "already fires"),
        ("an unknown event", lambda d: d["nodes"][0]["tracks"]["events"].append({"at": 0, "do": "explode"}), "do"),
        ("a bad cue", lambda d: d["nodes"][0]["tracks"]["events"].append({"at": 0, "do": "sound", "cue": "a b"}), "cue"),
        ("a move span with no speed", lambda d: d["nodes"][0]["tracks"]["move"].append({"at": 0.3, "len": 0.1}), "vx"),
        ("a velocity past 3000", lambda d: d["nodes"][0]["tracks"]["move"][0].update(vx=5000), "vx"),
        ("an end to nowhere", lambda d: d["nodes"][0].update(end={"to": "x"}), "end"),
        ("MP past 999", lambda d: d["nodes"][0].update(mp=1000), "mp"),
        ("an unknown field", lambda d: d["nodes"][0].update(colour=1), "{"),
    ]:
        d = copy.deepcopy(COMBO)
        f(d)
        r = refused(d, pat)
        if r is not True:
            bad.append("%s: %s" % (why, r))
    check(not bad, "refusals with the right reason (21): %s" % "; ".join(bad))
    check(refused({"nodes": [], "edges": []}, "nodes: 1 to") is True, "no nodes: refused")
    bad = []
    for why, f, pat in [
        ("a non-ASCII cue", lambda d: d["nodes"][0]["tracks"]["events"].append({"at": 0, "do": "sound", "cue": "SE_\u00e9"}), "cue"),
        ("a cue with a newline", lambda d: d["nodes"][0]["tracks"]["events"].append({"at": 0, "do": "sound", "cue": "SE\n"}), "cue"),
        ("a cue with a dash (hod.sound refuses it)", lambda d: d["nodes"][0]["tracks"]["events"].append({"at": 0, "do": "sound", "cue": "slash-1"}), "cue"),
        ("a node name with a newline", lambda d: d["nodes"][2].update(name="charge\n"), "letters, digits"),
        ("an end to itself", lambda d: d["nodes"][0].update(end={"to": "slash"}), "never gets back to idle"),
        ("a ring of ends", lambda d: (d["nodes"][0].update(end={"to": "slash2"}), d["nodes"][1].update(end={"to": "slash"})),
         "never gets back to idle"),
        ("a node reached only from a node nothing reaches", lambda d: (d["edges"].pop(0), d["edges"].pop(0),
         d["nodes"][2].update(end={"to": "slash2"}), d["edges"].append({"from": "slash", "to": "slash2", "on": {"button": "x"}, "window": [0, 0.1]})),
         "nothing leads to it"),
        ("an air start into a ground node", lambda d: d["edges"][0]["on"].update(where="air"), "make it an air node"),
        ("an \"any\" start into a ground node", lambda d: d["edges"][0]["on"].update(where="any"), "make it an air node"),
        ("a cancel from an air node into a ground one", lambda d: (d["edges"][0]["on"].update(where="air"),
         d["nodes"][0].update(air=True)), "node slash2"),
        ("an end from an air node into a ground one", lambda d: (d["edges"][2]["on"].update(where="air"),
         d["nodes"][2].update(air=True, end={"to": "slash2"})), "node slash2"),
        ("a hold and a tap on one button from one place", lambda d: d["edges"].append(
            {"from": "*", "to": "slash2", "on": {"button": "y"}}), "only one could fire"),
        ("two holds on one button from one place", lambda d: d["edges"].append(
            {"from": "*", "to": "slash2", "on": {"button": "y", "hold": 1}}), "only one could fire"),
    ]:
        d = copy.deepcopy(COMBO)
        f(d)
        r = refused(d, pat)
        if r is not True:
            bad.append("%s: %s" % (why, r))
    check(not bad, "review refusals with the right reason (12): %s" % "; ".join(bad))
    ok_air = copy.deepcopy(COMBO)
    ok_air["edges"][0]["on"]["where"] = "any"
    ok_air["nodes"][0]["air"] = ok_air["nodes"][1]["air"] = True
    check(refused(ok_air, "") is False, "an \"any\" start into air nodes (and their cancel into another air node) is taken")
    two = copy.deepcopy(COMBO)
    two["edges"].insert(0, {"from": "*", "to": "slash2", "on": {"button": "x"}})
    lua2 = C.compile_move("two", two)["lua"]
    check(refused(two, "") is False and lua2.index('dir = "forward"') < lua2.index('{from = "*", to = "slash2"'),
          "a plain X and forward + X from one place: taken, the direction one tested first")
    long = {"nodes": [{"name": "a" * 20 + "_one", "length": 0.2, "tracks": {"anim": [{"at": 0, "len": 0.2, "motion": "m" * 20 + "_one"}]}},
                      {"name": "a" * 20 + "_two", "length": 0.2, "tracks": {"anim": [{"at": 0, "len": 0.2, "motion": "m" * 20 + "_two"}]}}],
            "edges": [{"from": "*", "to": "a" * 20 + "_one", "on": {"button": "x"}},
                      {"from": "*", "to": "a" * 20 + "_two", "on": {"button": "y"}}]}
    ids = __import__("re").findall(r'\{id = "([^"]+)"', C.compile_move("m" * 20, long)["lua"])
    check(len(ids) == 2 and ids[0] != ids[1] and all(len(i) <= 40 for i in ids), "two long node names: two state ids (%s)" % ids)
    import re as _re
    under = {"nodes": [{"name": "Slash_1", "length": 0.2, "tracks": {"anim": [{"at": 0, "len": 0.2, "motion": "a"}]}}],
             "edges": [{"from": "*", "to": "Slash_1", "on": {"button": "x"}}]}
    sids = C.state_ids("my_move", C.check(under))
    check(all(_re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", x) for x in sids + ids), "state ids pass the proxy's rule (%s)" % sids)
    a_back = copy.deepcopy(under)
    a_back["edges"][0]["on"]["button"] = "y"
    ka = C.compile_move("a", under)["lua"].split("local K, KH, KB = ")[1].split("   --")[0]
    kb = C.compile_move("a_back", a_back)["lua"].split("local K, KH, KB = ")[1].split("   --")[0]
    check(not set(ka.split(", ")) & set(kb.split(", ")), "moves a and a_back keep apart player vars (%s / %s)" % (ka, kb))
    lp = L.make("tester", L.check([{"custom": {"id": "m" * 20, "model": long}}], "simon"), "simon", {}, "tester")
    check(len(lp["motions"]) == 2, "two long anim names: two motion names (%s)" % sorted(lp["motions"]))
    big = {"nodes": [{"name": "n%d" % i, "tracks": {"anim": [{"at": 0, "len": 1, "motion": "a"}],
                                                   "hit": [{"at": j * 0.05, "len": 0.05} for j in range(16)]},
                      "length": 1} for i in range(9)],
           "edges": [{"from": "*", "to": "n%d" % i, "on": {"button": B.BUTTONS[i % 6], "dir": [None, "up", "down"][i // 6]}}
                     for i in range(9)]}
    check(refused(big, "at most 127 hit boxes") is True, "more hit boxes than strike keys: refused")


def test_lua_text():
    print("-- the Lua it makes")
    lua = C.compile_move("combo", COMBO)["lua"]
    has = lambda s: s in lua   # noqa: E731
    check(has('states[#states + 1] = {id = "cm-combo-1-slash", motion = M.motion("windup"), mirror = true,'),
          "a node is a mirrored script state named cm-<move>-<i>-<node>, its first motion the state's")
    check(has("hod.spend_mp(p, 5)") and has("if n.mp > 0 then local mp = p.mp"), "MP: checked before, spent at enter")
    check(has('if cross(t0, t, 0.3) then hod.play_motion(p, M.motion("swing")) end'), "a later anim span plays its motion")
    check(has('hod.sound("SE_SWING", p.x, p.y)') and has("if cross(t0, t, 0.3) then if RA then RA(p) end end"),
          "events: a sound, a guarded reset_attack")
    check(has("if inside(t, 0.3, 0.15) then M.hit(p, c.dir, {ahead = 24, up = 4, hw = 18, hh = 12, "
              "power = M.power(p, 1.5), [\"repeat\"] = 0.15, key = 1}) end") and has("key = 2}"),
          "hit spans: M.hit inside the window, each its own key")
    long = copy.deepcopy(COMBO)
    long["nodes"][0]["length"] = 3
    long["nodes"][0]["tracks"]["hit"][0].update(at=0, len=2.5)
    llua = C.compile_move("combo", long)["lua"]
    check('["repeat"] = 2, key = 1}' in llua and "inside(t, 0, 2.5)" in llua,
          "a hit longer than 2 s: repeat capped at hod.strike's 2 s, the span kept")
    check(has("if inside(t, 0, 0.2) then M.vx(p, c.dir * 120) end") and has("if t0 == 0 then M.vy(p, -300) end"),
          "movement: held through a span, or once")
    check(has("if t0 <= 0.2 + 1e-6 and t > 0.2 + 1e-6 then M.vx(p, 0) end"),
          "a held span's speed stops on the first frame after it (T-charmods-custom-move-span-stop)")
    check("M.vy(p, 0)" not in lua, "a once span (an impulse) is not stopped")
    sp = copy.deepcopy(COMBO)
    sp["nodes"][2]["tracks"]["move"] = [{"at": 0, "len": 0.1, "vx": 50, "vy": -10}, {"at": 0.1, "len": 0.1, "vx": 80},
                                        {"at": 0.2, "len": 0.1, "vy": 30, "keep": True},
                                        {"at": 0.3, "len": 0.1, "vx": 40}]
    slua = C.compile_move("combo", sp)["lua"]
    check("if t0 <= 0.1 + 1e-6 and t > 0.1 + 1e-6 then M.vy(p, 0) end" in slua,
          "a span followed right away by one setting vx: only its vy stops there")
    check("t > 0.2 + 1e-6 then M.vx(p, 0) end" in slua and "t > 0.3 + 1e-6" not in slua,
          "the next span's vx stops at its end; a keep span is not stopped")
    check("if t >= 0.4 - 1e-6 then M.vx(p, 0) done(p, nil) end" in slua,
          "a span that runs to the node's end stops on the node's last frame")
    check('STOP["slash"] = function(p, t) if inside(t, 0, 0.2) then M.vx(p, 0) end end' in lua and
          "if e.from ~= '*' and STOP[e.from] then STOP[e.from](p, t_from) end" in lua,
          "a cancel out of a node inside a held span stops its speed")
    on = copy.deepcopy(COMBO)
    on["nodes"][0]["tracks"]["move"].append({"at": 0.2, "len": 0.05, "vx": 400, "once": True})
    check("then M.vx(p, 0) end   --" not in C.compile_move("combo", on)["lua"],
          "a once span starting at a held span's end: no stop there (the impulse wins)")
    check(C.check(sp)["nodes"][2]["tracks"]["move"][2].get("keep") is True and
          "keep" not in C.check(sp)["nodes"][2]["tracks"]["move"][0], "keep is kept in the model only when set")
    check(has('{from = "slash", to = "slash2", button = 32, dir = nil, hold = 0, where = "ground", at = 0.35, len = 0.2}'),
          "a cancel edge with its window")
    check(has('if c.node == "slash" and inside(c.t or 0, 0, 0.1) then return {cancel = true} end'), "invulnerable window")
    check("hod.reset_attack(p)" not in lua and "rawget(hod, 'reset_attack')" in lua, "reset_attack only where the proxy has it")
    calls = set(__import__("re").findall(r"hod\.([a-z_]+)", lua))
    allowed = {"vars", "spend_mp", "sound", "play_motion", "set_state"}
    check(calls <= allowed, "only API calls the reference has (%s)" % ", ".join(sorted(calls)))


def test_movelib():
    print("-- movelib: custom entries")
    entry = {"custom": {"id": "combo", "name": "Combo", "model": COMBO}, "anims": {"windup": 12, "swing": 13}}
    ms = L.check([entry, {"id": "slide"}, OTHER], "simon")
    check(ms[0]["custom"]["id"] == "combo" and ms[0]["custom"]["model"]["nodes"][0]["name"] == "slash",
          "a custom entry is kept with its checked model")
    try:
        L.check([dict(entry, custom=dict(entry["custom"], id="Bad-id"))], "simon")
        check(False, "a bad custom id is refused")
    except L.MoveError as e:
        check("custom.id" in str(e), "a bad custom id is refused")
    clash = copy.deepcopy(entry)
    clash["custom"]["model"]["edges"].append({"from": "*", "to": "charge", "on": {"button": "rb"}})
    clash["custom"]["model"]["edges"].pop(2)
    try:
        L.check([{"id": "slide", "trigger": "rb"}, clash], "simon")
        check(False, "a custom input a library trigger uses (RB) is refused")
    except L.MoveError as e:
        check("same input" in str(e), "a custom input a library trigger uses (RB) is refused (%s)" % e)
    xplain = copy.deepcopy(entry)
    xplain["custom"]["model"]["edges"][0]["on"] = {"button": "x"}
    for why, lst in [("up-x after a plain X custom", [xplain, {"id": "uppercut"}]),
                     ("a plain X custom after up-x", [{"id": "uppercut"}, xplain]),
                     ("x-after-hurt vs a plain X", [{"id": "counter"}, xplain])]:
        try:
            L.check(lst, "simon")
            check(False, "clash refused: " + why)
        except L.MoveError as e:
            check("same input" in str(e) or "trigger" in str(e), "clash refused: %s (%s)" % (why, e))
    two = copy.deepcopy(COMBO)
    two["edges"].insert(0, {"from": "*", "to": "slash2", "on": {"button": "x"}})
    try:
        L.check([{"custom": {"id": "two", "model": two}}], "simon")
        check(True, "one move's own plain X and forward + X: taken by movelib too")
    except L.MoveError as e:
        check(False, "one move's own plain X and forward + X: taken by movelib too (%s)" % e)
    try:
        L.check([entry, {"id": "uppercut"}], "simon")
        check(True, "forward + X custom beside up-x: taken")
    except L.MoveError as e:
        check(False, "forward + X custom beside up-x: taken (%s)" % e)
    many = [dict(entry, custom=dict(entry["custom"], id="c%d" % i)) for i in range(6)]
    for i, m in enumerate(many):   # (each with other inputs, so only the slots are over)
        m["custom"] = copy.deepcopy(m["custom"])
        for e in m["custom"]["model"]["edges"]:
            if e["from"] == "*":
                e["on"] = {"button": B.BUTTONS[i], "dir": "down" if e["to"] == "slash" else "up"}
    try:
        L.check(many, "simon")
        check(False, "more nodes than the frame's slots is refused")
    except L.MoveError as e:
        check("free slots" in str(e), "more nodes than the frame's slots is refused (%s)" % e)
    r = L.custom_check({"custom": dict(entry["custom"], layout={"*": [10, 20], "slash": [200, 20]}), "anims": {"windup": 1}})
    check(r.get("states") == 3 and '"cm-combo-1-slash"' in r.get("lua", ""), "custom_check: states and the Lua (%s)" % str(r)[:120])
    r = L.custom_check({"custom": dict(entry["custom"], model={"nodes": [], "edges": []})})
    check("nodes: 1 to" in r.get("error", ""), "custom_check: a refusal comes back as {error} (%s)" % r)
    r = L.custom_check({"custom": dict(entry["custom"], layout={"nope": [1, 2]})})
    check("layout" in r.get("error", ""), "custom_check: a layout for a missing node is refused (%s)" % r)
    kept = L.check([dict(entry, custom=dict(entry["custom"], layout={"slash": [5, 6]}))], "simon")
    check(kept[0]["custom"]["layout"] == {"slash": [5.0, 6.0]}, "the editor's layout is kept in the checked parts")
    pieces = L.make("tester", ms, "simon", {20: 5}, "tester")
    cfg = json.loads(pieces["files"]["files/behaviour/tester/moves.json"])
    check(cfg["moves"][0] == {"id": "cm_combo", "params": {}, "motions": {"windup": "mv_cm_combo_1_windup",
                                                                        "swing": "mv_cm_combo_2_swing"}},
          "moves.json: the custom move by its id, its motions named")
    check(pieces["motions"]["mv_cm_combo_1_windup"] == {"anim": 12} and pieces["motions"]["mv_cm_combo_2_swing"] == {"anim": 13},
          "the motions file maps them to the picked animations")
    try:
        __import__("hodlib.behaviourmod").behaviourmod.check_motions(pieces["motions"], "simon")
        check(True, "the motions file passes the proxy's rules (a mixed-case motion name made lower case)")
    except Exception as e:   # noqa: BLE001
        check(False, "the motions file passes the proxy's rules (%s)" % e)
    lua = pieces["files"]["files/behaviour/tester/moves.lua"].decode()
    check('LIB["cm_combo"] = (function()' in lua and 'LIB["slide"]' in lua, "moves.lua holds the custom move beside the library one")
    p2 = L.make("tester", L.check([dict(entry, anims={})], "simon"), "simon", {}, "tester")
    check(any("no animation picked" in n for n in p2["notes"]), "an unpicked animation: a note, animation 0")
    return pieces


DRIVER = r"""
local CFG = %s
local SRC = [==[%s]==]
local handlers, declared, log, out = {}, {}, {}, {}
local function ok(name, cond, detail) out[#out + 1] = (cond and "ok   " or "FAIL ") .. name .. (cond and "" or (" (" .. tostring(detail) .. ")")) end
local P = {state = 1, facing = 1, x = 100, y = 200, mp = 20, v = nil, vx = 0, vy = 0}
local cur = nil   -- the script state running (its table), or nil in a native state
local function L(s) log[#log + 1] = s end
hod = {
  data = function(n) if n == "moves" then return CFG end end,
  on = function(ev, fn, filter) handlers[ev] = fn end,
  state = function(t) declared[t.id] = t declared[#declared + 1] = t.id end,
  vars = function(p) p.v = p.v or {} return p.v end,
  get = function(p, k) if k == "state" then return cur and 40 or p.state end if k == "velocity.x" then return p.vx end
                       if k == "velocity.y" then return p.vy end return 0 end,
  set = function(p, k, v) if k == "velocity.x" then p.vx = v elseif k == "velocity.y" then p.vy = v end end,
  set_state = function(p, s)
    if cur and cur.exit then cur.exit(p, s) end
    L("state " .. tostring(s))
    if type(s) == "string" then cur = declared[s] assert(cur, "no state " .. s) if cur.enter then cur.enter(p) end
    else cur = nil p.state = s end
    return true
  end,
  grounded = function() return true end,
  floor_push = function() return nil end,
  spend_mp = function(p, n) if p.mp >= n then p.mp = p.mp - n L("mp " .. n) return true end return false end,
  sound = function(c) L("sound " .. c) return true end,
  play_motion = function(p, n) L("motion " .. tostring(n)) return true end,
  reset_attack = function(p) L("reset_attack") return true end,
  strike = function(t) L(string.format("strike key=%%d power=%%s", t.key, tostring(t.power))) end,
  log = function() end,
  is_replay = function() return REPLAY end,
}
REPLAY = false
assert(load(SRC, "=moves.lua", "t"))()
local function has(s) for _, x in ipairs(log) do if x == s then return true end end return false end
local function count(pfx) local n = 0 for _, x in ipairs(log) do if x:sub(1, #pfx) == pfx then n = n + 1 end end return n end
local DT = 1 / 60
local function frame(held, pressed)   -- one read and one update, as the game does
  local r = handlers.input(P, held or 0, pressed or 0, 0)
  if cur and cur.update then cur.update(P, DT) end
  handlers.after_update(P, DT)
  return r
end
P.atk = 10
ok("the custom move's three states are declared, mirrored", declared["cm-combo-1-slash"] ~= nil and declared["cm-combo-1-slash"].mirror == true and declared["cm-combo-3-charge"] ~= nil)
handlers.character_spawn(P)
frame()
local r = frame(0x20, 0x20)
ok("X alone (no direction): nothing", cur == nil and r == nil, tostring(cur and cur.id))
r = frame(0x2 | 0x20, 0x20)
ok("forward + X standing: enters slash", cur ~= nil and cur.id == "cm-combo-1-slash", tostring(cur and cur.id))
ok("the X is taken from that read", type(r) == "table" and r.pressed & 0x20 == 0)
ok("MP 5 spent; its sound played at 0", P.mp == 15 and has("mp 5") and has("sound SE_SWING"))
ok("moving forward at 120 in its first 0.2 s", P.vx == 120, P.vx)
local hurt = handlers.hurt(P, nil, 5)
ok("invulnerable in its first 0.1 s: the hit is cancelled", type(hurt) == "table" and hurt.cancel == true)
for i = 1, 8 do frame() end
ok("after 0.1 s hits land again", handlers.hurt(P, nil, 5) == nil)
ok("no strike before its window", count("strike") == 0)
for i = 1, 10 do frame() end     -- t = 0.3+
ok("the 0-0.2 s movement stopped at its end (no stop span)", P.vx == 0, P.vx)
ok("at 0.3 s: the swing motion, reset_attack, strikes with key 1", has("motion mv_cm_combo_2_swing") and has("reset_attack") and has("strike key=1 power=15"), table.concat(log, "|"))
local strikes_at_03 = count("strike")
frame(0x20, 0x20)                -- t ~ 0.33: before the cancel window
ok("X before the cancel window: nothing", cur.id == "cm-combo-1-slash")
for i = 1, 2 do frame() end      -- t ~ 0.37: inside it
r = frame(0x20, 0x20)
ok("X inside the cancel window: slash2", cur.id == "cm-combo-2-slash2", cur.id)
ok("slash's strikes stopped at the cancel; slash2 jumps (vy -300 once)", P.vy == -300 and count("strike key=1") == strikes_at_03 + 3, count("strike key=1"))
for i = 1, 10 do frame() end
ok("slash2's hit uses its own key 2", has("strike key=2 power=10"))
P.vy = 0                         -- (the game's gravity: it lands)
for i = 1, 25 do frame() end
ok("slash2 ends (0.5 s) in idle", cur == nil and P.state == 1, tostring(cur and cur.id))
r = frame(0x2 | 0x20, 0x20)
ok("slash again (no cooldown on it)", cur and cur.id == "cm-combo-1-slash")
for i = 1, 40 do frame() end
ok("and back to idle", cur == nil)
-- a hold: Y held 0.5 s fires charge once; the game never sees Y meanwhile
r = frame(0x40, 0x40)
ok("Y pressed (hold 0.5 s): kept from the game, nothing yet", cur == nil and type(r) == "table" and r.pressed & 0x40 == 0 and r.buttons & 0x40 == 0)
for i = 1, 27 do r = frame(0x40, 0) end
ok("Y held 0.45 s: still charging", cur == nil and type(r) == "table" and r.buttons & 0x40 == 0)
for i = 1, 4 do frame(0x40, 0) end
ok("Y held 0.5 s: charge", cur and cur.id == "cm-combo-3-charge")
for i = 1, 30 do frame(0x40, 0) end
ok("still held after charge ended: it does not fire again", cur == nil)
frame(0, 0)
-- MP and the cooldown
P.mp = 3
r = frame(0x2 | 0x20, 0x20)
ok("too little MP: slash refused, X goes to the game", cur == nil and r == nil)
P.mp = 50
frame(0x2 | 0x20, 0x20)
for i = 1, 22 do frame() end
frame(0x20, 0x20)
P.vy = 0
ok("slash2 again", cur and cur.id == "cm-combo-2-slash2")
for i = 1, 31 do frame() end
frame(0x2 | 0x20, 0x20)
for i = 1, 22 do frame() end
frame(0x20, 0x20)
ok("slash2's 2 s cooldown: not again so soon (slash goes on)", cur and cur.id == "cm-combo-1-slash", tostring(cur and cur.id))
-- the direction a read after the button (the game's D-pad lag)
for i = 1, 60 do frame() end
frame(0x20, 0x20)
r = frame(0x2 | 0x20, 0x2)
ok("X then forward a read later: slash", cur and cur.id == "cm-combo-1-slash", tostring(cur and cur.id))
-- a library trigger still fires while a hold charges (the hook narrows the read and the runner goes on)
for i = 1, 60 do frame() end
frame(0x40, 0x40)
for i = 1, 5 do frame(0x40, 0) end
r = frame(0x40 | 0x100, 0x100)
ok("RB while Y charges: the library move's trigger fires", cur and cur.id == "probe", tostring(cur and cur.id))
hod.set_state(P, 1)
frame(0, 0)
-- another machine's copy: update runs as a replay without enter
for i = 1, 60 do frame() end
P.v["cm:combo"].node = nil
REPLAY = true
local sounds = count("sound SE_SWING")
local st = declared["cm-combo-1-slash"]
st.update(P, DT)
ok("a replay copy starts the node's clock in update (no enter there)", P.v["cm:combo"].node == "slash" and P.v["cm:combo"].t > 0)
ok("and plays its time-0 sound there", count("sound SE_SWING") == sounds + 1)
REPLAY = false
hod.set_state(P, 1)
frame(0x80, 0x80)
ok("B: the second custom move's node (its own state id, lower case)", cur and cur.id == "cm-other-1-poke", tostring(cur and cur.id))
handlers.character_spawn(P)
ok("a respawn clears the move's clocks", P.v["cm:combo"] == nil and P.v["cm:combo:hold"] == nil and P.v["cm:other"] == nil)
print(table.concat(out, "\n"))
"""


def test_lua(pieces):
    print("-- the compiled move in the engine's Lua (mock game)")
    exe = TN.lua_runner()
    if exe is None:
        print("-- no clang / Visual Studio here: the Lua run skipped")
        return
    lua = pieces["files"]["files/behaviour/tester/moves.lua"].decode()
    cfg = json.loads(pieces["files"]["files/behaviour/tester/moves.json"])
    cfg["moves"] = [m for m in cfg["moves"] if m["id"] in ("cm_combo", "cm_other")] + [
        {"id": "probe", "params": {}, "trigger": "rb", "motions": {}}]   # (a library move after it: RB enters "probe")
    mark = "\n-- Build the moves in the data file's order"
    assert lua.count(mark) == 1
    lua = lua.replace(mark, '\nLIB["probe"] = function(M) return {states = {{id = "probe"}}} end' + mark)
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "drive.lua")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(DRIVER % (TN.lua_value(cfg), lua))
        r = subprocess.run([exe, f], capture_output=True, text=True, timeout=60)
    lines = [x for x in r.stdout.splitlines() if x.startswith(("ok   ", "FAIL "))]
    check(r.returncode == 0 and len(lines) >= 25, "the driver ran (%s)" % (r.stderr.strip()[-400:] or "%d checks" % len(lines)))
    for x in lines:
        check(x.startswith("ok"), "lua: " + x[5:])


def main():
    test_model()
    test_lua_text()
    pieces = test_movelib()
    test_lua(pieces)
    print("%d of %d passed" % (N[0] - len(FAILS), N[0]))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
